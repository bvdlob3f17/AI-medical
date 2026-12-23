"""Synthetic local upstream. No external credentials, DNS or model billing."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import governance as g
from backend import store
from backend.main import app

ROOT = "/api/maas/"


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/messages"):
            assert self.headers["x-api-key"] == "fixture-only"
            assert "anthropic-version" in self.headers and "max_tokens" in data
        else:
            assert self.headers["Authorization"] == "Bearer fixture-only"
        if self.path.endswith("/responses"):
            assert data["input"] and "messages" not in data and "max_output_tokens" in data
        self.send_response(200)
        examples = {
            "/v1/embeddings": {"data": [{"embedding": [0.25, 0.5]}]},
            "/v1/rerank": {"results": [{"index": 0, "relevance_score": 0.98}]},
            "/v1/responses": {"output": [{"content": [{"text": "连接成功"}]}]},
            "/v1/messages": {"content": [{"type": "text", "text": "连接成功"}]},
        }
        if self.path in examples and not data.get("stream"):
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(examples[self.path]).encode())
            return
        if data.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            events = {
                "/v1/responses": [
                    {"type": "response.output_text.delta", "delta": "连接成功"},
                    {"type": "response.completed"},
                ],
                "/v1/messages": [
                    {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "连接成功"}},
                    {"type": "message_stop"},
                ],
            }
            if self.path in events:
                for item in events[self.path]:
                    self.wfile.write(("data: " + json.dumps(item) + "\n\n").encode())
                return
            for s in ["连接", "成功"]:
                self.wfile.write(
                    ("data: " + json.dumps({"choices": [{"delta": {"content": s}}]}) + "\n\n").encode()
                )
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "choices": [{"message": {"role": "assistant", "content": "连接成功"}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 2},
                    }
                ).encode()
            )


@pytest.fixture
def ops(tmp_path, monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host = "127.0.0.1:" + str(server.server_port)
    monkeypatch.setenv("MAAS_TRUSTED_HOSTS", host)
    monkeypatch.setenv("MAAS_HOME", str(tmp_path / "home"))
    engine = create_engine("sqlite:///" + (tmp_path / "test.sqlite").as_posix())
    monkeypatch.setattr(store, "engine", engine)
    try:
        with TestClient(app, base_url="http://127.0.0.1") as c:

            def post(path, code=200, **body):
                response = c.post(ROOT + path, headers={"x-zhiwen": "1"}, json=body)
                assert response.status_code == code, (path, response.text[:200])
                return response.json()

            post("login", token=(g.home() / "admin.key").read_text())
            provider = post(
                "providers",
                name="medical-local",
                endpoint="http://" + host + "/v1",
                token="fixture-only",
                vision=True,
            )
            assert "secret" not in provider
            mid = provider["id"]
            p = post("providers/" + mid, action="start", rev=provider["rev"])
            assert p["enabled"], p
            post("routes", model=mid, targets=["api"])
            key = post("keys", name="test", models=[mid], days=1)
            yield c, post, mid, key
    finally:
        server.shutdown()
        server.server_close()
        engine.dispose()


def test_adapters_and_access(ops):
    c, post, mid, key = ops
    headers = {"Authorization": "Bearer " + key["value"]}
    body = {"model": mid, "messages": [{"role": "user", "content": "你好"}]}
    assert c.post("/v1/chat/completions", json=body).status_code == 401
    assert c.get("/v1/models", headers=headers).json()["data"][0]["id"] == mid
    for path, pattern in [
        ("/v2/chat/completions", "[DONE]"),
        ("/v1/responses", "response.completed"),
        ("/anthropic/v1/messages", "message_stop"),
    ]:
        payload = {"model": mid, "input": "你好"} if "responses" in path else body
        res = c.post(path, headers=headers, json=payload)
        assert res.status_code == 200 and "连接成功" in res.text, res.text
        res = c.post(path, headers=headers, json={**payload, "stream": True})
        assert res.status_code == 200 and pattern in res.text, res.text
    assert (
        c.post(
            "/v1/chat/completions",
            headers=headers,
            json={
                "model": mid,
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "image_url", "image_url": {"url": "https://example.org"}}],
                    }
                ],
            },
        ).status_code
        == 422
    )
    state = c.get(ROOT + "console")
    assert "fixture-only" not in state.text and key["value"] not in state.text
    assert sum(r["tokens"] == 12 for r in state.json()["usage"]) == 4
    new = post("keys/" + key["id"] + "/rotate")
    assert c.get("/v1/models", headers=headers).status_code == 401
    post("keys/" + key["id"] + "/revoke")
    assert c.get("/v1/models", headers={"x-api-key": new["value"]}).status_code == 401


def test_batch_and_budget(ops):
    c, post, mid, key = ops
    headers = {"x-api-key": key["value"]}
    body = {"model": mid, "messages": [{"role": "user", "content": "你好"}]}
    line = json.dumps({"custom_id": "row_1", "body": body})
    assert (
        c.post("/v1/files", headers=headers, files={"file": ("a.jsonl", line + "\n" + line)}).status_code
        == 422
    )
    upload = c.post("/v1/files", headers=headers, files={"file": ("a.jsonl", line)}).json()
    job = c.post("/v1/batches", headers=headers, json={"input_file_id": upload["id"]}).json()
    for _ in range(80):
        item = c.get("/v1/batches/" + job["id"], headers=headers).json()
        if item["output_file_id"]:
            break
        time.sleep(0.05)
    assert item["request_counts"]["completed"] == 1
    path = "/v1/files/" + item["output_file_id"] + "/content"
    assert c.get(path, headers=headers).json()["custom_id"] == "row_1"
    other = post("keys", name="second", models=[mid], rpm=1)
    limited = {"x-api-key": other["value"]}
    assert c.get(path, headers=limited).status_code == 404
    assert c.post("/v1/chat/completions", headers=limited, json=body).status_code == 200
    assert c.post("/v1/chat/completions", headers=limited, json=body).status_code == 429
    post("billing", budget=1, alert=80, prices={mid: [1000000, 1000000]})
    assert c.post("/v1/chat/completions", headers=headers, json=body).status_code == 429


def test_evaluation_and_publication(ops):
    c, post, mid, _key = ops
    post("providers", 422, name="invalid", endpoint="http://192.168.42.1/v1")
    post("providers", 422, name="invalid", endpoint="http://127.0.0.1:8017/v1")
    post("routes", 404, model=mid, targets=["consult"], evaluation="missing", confirm=True)
    data = post(
        "datasets",
        name="独立测试",
        rows=[["虚构问题" + str(i), "连接成功"] for i in range(5)],
        synthetic=True,
    )
    j = post("jobs", name="服务测试", dataset=data["id"], task="eval", model=mid)
    for _ in range(80):
        result = c.get(ROOT + "jobs/" + j["id"]).json()
        if result["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert result["status"] == "done" and result["accuracy"] == 1, result
    post("review/" + j["id"], score=4, index=0, note="可用")
    post("routes", model=mid, targets=["consult", "triage"], evaluation=j["id"], confirm=True)
    assert mid in [m["id"] for m in c.get("/api/v1/bootstrap").json()["models"]]
    assert json.loads((g.home() / "policy.json").read_text(encoding="utf8"))["triageRoute"] == mid
    provider = c.get(ROOT + "console").json()["providers"][0]
    edited = post(
        "providers", id=mid, rev=provider["rev"], name="changed", endpoint=provider["endpoint"]
    )
    state = json.loads((g.home() / "policy.json").read_text(encoding="utf-8"))
    assert state["triageManaged"] and not state["triageRoute"]
    post("providers/" + mid, action="start", rev=edited["rev"])
    post("routes", 409, model=mid, targets=["consult"], evaluation=j["id"], confirm=True)
    assert mid not in [m["id"] for m in c.get("/api/v1/bootstrap").json()["models"]]
    for i in (1, 2):
        row = post("prompts", name="模板", content="解释{{主题}}", published=True)
        assert row["version"] == i
    assert sum(r["published"] for r in c.get(ROOT + "console").json()["prompts"]) == 1
    uploaded = c.post(
        ROOT + "import?name=test.jsonl",
        content=b'{"instruction":"a","input":"b","output":"c"}',
        headers={"X-Zhiwen": "1"},
    )
    assert uploaded.json()["rows"] == [["ab", "c"]]


def test_direct_provider_metering_and_withdrawal(ops, monkeypatch):
    import asyncio

    from backend import cloud, providers

    c, post, *_ = ops
    legacy = providers.Provider("legacy", "http://127.0.0.1:1234/v1/chat/completions", "")
    monkeypatch.setattr(providers, "inventory", lambda: {legacy.id: legacy})
    assert legacy.id in providers.catalog()
    call = cloud.Call("虚构", legacy, [], None)
    with cloud.metered(call, cloud.payload([], call)) as usage:
        usage.usage({"prompt_tokens": 17, "completion_tokens": 2})
        usage.receive("样例")

    async def stream():
        with cloud.metered(call, cloud.payload([], call)) as timer:
            timer.receive("示例")
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(stream())
    rows = [r for r in c.get(ROOT + "console").json()["usage"] if r["model"] == legacy.id]
    assert {r["status"] for r in rows} == {"ok", "interrupted"}
    assert next(r["tokens"] for r in rows if not r["estimated"]) == 19
    post("routes", model=legacy.id, targets=[])
    assert legacy.id not in providers.catalog()


@pytest.mark.parametrize("protocol", ["embedding", "rerank", "responses", "messages"])
def test_native_upstreams(ops, protocol):
    c, post, _, _ = ops
    host = c.get(ROOT + "console").json()["providers"][0]["host"]
    p = post(
        "providers",
        name="example",
        protocol=protocol,
        endpoint="http://" + host + "/v1",
        token="fixture-only",
    )
    mid = p["id"]
    assert post("providers/" + mid, action="start", rev=p["rev"])["enabled"]
    post("routes", model=mid, targets=["api"])
    headers = {"x-api-key": post("keys", name="scoped", models=[mid])["value"]}
    if protocol == "embedding":
        result = c.post("/v1/embeddings", json={"model": mid, "input": "样本"}, headers=headers)
        assert result.json()["data"][0]["embedding"] == [0.25, 0.5]
    elif protocol == "rerank":
        result = c.post(
            "/v1/rerank", json={"model": mid, "query": "文本", "documents": ["样本"]}, headers=headers
        )
        assert result.json()["results"][0]["relevance_score"] == 0.98
    else:
        result = c.post(
            "/v1/chat/completions",
            json={"model": mid, "stream": True, "messages": [{"role": "user", "content": "虚构"}]},
            headers=headers,
        )
        assert result.status_code == 200 and "连接成功" in result.text and "[DONE]" in result.text
