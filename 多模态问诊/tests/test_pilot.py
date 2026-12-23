"""Synthetic reliability, privacy, admission and accounting regressions."""

import asyncio
import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend import cloud, store, streaming
from backend import gateway as gw
from backend import governance as g
from backend import reliability as rt
from backend.main import app


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    engine = store.make_engine("sqlite:///" + (tmp_path / "pilot.sqlite").as_posix())
    monkeypatch.setattr(store, "engine", engine)
    monkeypatch.setenv("MAAS_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PILOT_METRICS_TOKEN", "test-metrics")
    with TestClient(app, base_url="http://127.0.0.1", headers={"x-zhiwen": "1"}) as c:
        with Session(engine) as db:
            g.put(db, "billing", {"prices": {"m": [10, 20, 1, 15]}, "budget": 1, "alert": 80}, "billing")
            g.put(
                db,
                "apikey",
                {
                    "enabled": True,
                    "until": g.now() + 600,
                    "models": ["m"],
                    "tpm": 100,
                    "rpm": 2,
                    "quota": 100,
                    "parallel": 1,
                },
                "key_a",
            )
            db.commit()
        yield c
    engine.dispose()


@pytest.mark.parametrize(
    "usage,cost",
    [
        (
            {
                "prompt_tokens": 100,
                "completion_tokens": 10,
                "prompt_tokens_details": {"cached_tokens": 40},
                "completion_tokens_details": {"reasoning_tokens": 3},
            },
            0.00084,
        ),
        (
            {
                "input_tokens": 50,
                "output_tokens": 10,
                "cache_read_input_tokens": 40,
                "cache_creation_input_tokens": 10,
            },
            0.00089,
        ),
        (
            {"input_tokens": 100, "output_tokens": 10, "input_tokens_details": {"cached_tokens": 40}},
            0.00084,
        ),
    ],
)
def test_usage_cache_and_no_double_charge(pilot, usage, cost):
    timer = gw.Meter("m", "consult", {})
    timer.usage(usage)
    timer.receive("示例。")
    timer.finish("ok")
    timer.finish("error")
    with Session(store.engine) as db:
        (row,) = gw.ledger_rows(db, gw.month())
        assert row["tokens"] == 110 and row["cached"] == 40 and not row["estimated"]
        assert row["status"] == "ok" and row["cost"] == cost
        assert row["reasoning"] == usage.get("completion_tokens_details", {}).get("reasoning_tokens")
        assert gw.summary(db, gw.month())["m"] == {"calls": 1, "tokens": 110, "cached": 40, "cost": cost}


def test_bootstrap_old_monthly_usage(pilot):
    with store.engine.begin() as conn:
        for mid in ("m", "n"):
            conn.execute(
                gw.ledger.insert().values(
                    id=mid,
                    model=mid,
                    caller="consult",
                    stamp=g.now(),
                    detail={"tokens": 7, "status": "ok", "cost": 0.012},
                )
            )
    gw.init()
    gw.init()
    with Session(store.engine) as db:
        assert set(gw.summary(db, gw.month())) == {"m", "n"}
        assert db.get(gw.Account, f"{gw.month()}/all").balance == {
            "cost": 0.024,
            "calls": 2,
            "tokens": 14,
            "cached": 0,
        }


def test_pilot_catalog_requires_publication(pilot, monkeypatch):
    from backend import providers

    monkeypatch.setenv("PILOT_REQUIRE_GATEWAY", "1")
    monkeypatch.setattr(providers, "inventory", lambda: pytest.fail("must not use direct keys"))
    assert providers.catalog() == {}


def test_atomic_bucket_parallel_and_refund(pilot):
    def reserve(_):
        try:
            return gw.Meter("m", "key_a", {"max_tokens": 70})
        except HTTPException as e:
            assert e.status_code == 429 and int(e.headers["Retry-After"]) > 0
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        (one,) = [m for m in pool.map(reserve, range(8)) if m]
    one.usage({"input_tokens": 5, "output_tokens": 3})
    one.finish("ok")
    second = reserve(0)
    assert second
    second.finish("error")
    assert reserve(0) is None
    assert rt.refill(0, 3, 60, 2) == 2
    assert rt.refill(1, -3, 60, 2) == 1


def test_monthly_reservation(pilot):
    with Session(store.engine) as db:
        item = db.get(g.Record, "billing")
        item.body = {**item.body, "budget": 0.002}
        db.commit()
    timer = gw.Meter("m", "triage", {"max_tokens": 80})
    with pytest.raises(HTTPException, match="预算"):
        gw.Meter("m", "consult", {"max_tokens": 80})
    timer.finish("interrupted")
    gw.Meter("m", "consult", {"max_tokens": 80}).finish("ok")


@pytest.mark.parametrize(
    "sample",
    [
        "138 0000 0000",
        "11010119900101001X",
        "病案号：TEST-078",
        "a.test@example.org",
        "住址：虚构路20号",
        "医保卡号ABC12345",
        "Bearer abcdefghijklmnop",
        "姓名：测试员",
    ],
)
def test_sensitive(sample):
    assert sample not in cloud.redact(sample)
    assert streaming.preview('{"urgent":false,"answer":"' + sample + "。") == ""
    assert not rt.PII.search("体温37.8，咳嗽2天。")


def test_stream_block_split_and_no_retry(pilot, monkeypatch):
    hits = []

    def pieces(*args):
        hits.append(1)
        yield "测试。手机 138"
        yield "00000000。"

    monkeypatch.setattr(gw, "fragments", pieces)
    stream = gw.tokens({}, {}, gw.Meter("m", "consult", {}), True)
    assert next(stream) == "测试。"
    with pytest.raises(HTTPException, match="安全"):
        next(stream)
    assert hits == [1]

    def broken(*args):
        hits.append(1)
        yield "示例。"
        raise httpx.ConnectError("disconnect")

    monkeypatch.setattr(gw, "fragments", broken)
    with pytest.raises(HTTPException):
        list(gw.tokens({}, {}, gw.Meter("m", "consult", {}), True))
    assert len(hits) == 2


def test_circuit_half_open_and_retry():
    k = uuid4().hex
    for _ in range(3):
        with pytest.raises(httpx.ReadTimeout), rt.circuit(k):
            raise httpx.ReadTimeout("unavailable")
    with pytest.raises(httpx.ConnectError), rt.circuit(k):
        pytest.fail("open")
    rt.breakers[k][1] = time.monotonic() - 1
    with rt.circuit(k), pytest.raises(httpx.ConnectError), rt.circuit(k):
        pytest.fail("second half-open")
    assert rt.breakers[k][:2] == [0, 0]
    with pytest.raises(httpx.ReadTimeout):
        rt.backoff(httpx.ReadTimeout("no replay"), 0)
    assert 0 < rt.backoff(httpx.ReadTimeout("safe"), 0, True) < 0.2
    with pytest.raises(httpx.ConnectError):
        rt.backoff(httpx.ConnectError("stop"), 1)


def test_probes_and_duplicate(pilot, monkeypatch):
    assert pilot.get("/api/v1/live").status_code == pilot.get("/api/v1/ready").status_code == 200
    assert pilot.get("/api/v1/metrics").status_code == 404
    path = "/api/v1/chats/"
    sid = uuid4()
    key = hashlib.sha256(sid.hex.encode()).hexdigest()
    assert rt.lease(store.engine, key, "test")
    try:
        assert pilot.post(path + str(sid) + "/turns", json={}).status_code == 409
    finally:
        rt.lease(store.engine, key, "test", True)
    r = pilot.get("/api/v1/metrics", headers={"Authorization": "Bearer test-metrics"})
    assert "write_conflicts" in r.text and "test-metrics" not in r.text
    monkeypatch.setattr(rt, "BURST", 1)
    pilot.get("/api/v1/bootstrap")
    assert pilot.post(path + str(sid) + "/turns", json={}).status_code == 422
    assert pilot.post(path + str(sid) + "/turns", json={}).status_code == 429


def test_sse_timing_excludes_heartbeat():
    async def run():
        events = []

        async def send(v):
            events.append(v)

        async def mock(scope, receive, send):
            await send({"type": "http.response.start", "status": 200})
            for body in [b"event: status\n", b": ping\n", b"event: delta\n", b"event: done\n"]:
                await send({"type": "http.response.body", "body": body})
                if len(events) < 4:
                    assert not rt.samples["visible_ttft"]

        await rt.Traffic(mock, lambda: None)(
            {"type": "http", "method": "GET", "path": "/api/mock/turns"}, None, send
        )

    rt.samples["visible_ttft"].clear()
    asyncio.run(run())
    assert len(rt.samples["visible_ttft"]) == 1
