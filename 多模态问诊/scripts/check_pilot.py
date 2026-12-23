"""Synthetic failover drill. Requires two disposable, empty local PostgreSQL databases."""

import json
import os
import secrets
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from pilot import address, boot, start, stop
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

PORTS = (19417, 19418, 19517, 19518)


def checked(r):
    r.raise_for_status()
    return r.json()


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        usage = {
            "prompt_tokens": 100,
            "completion_tokens": 10,
            "prompt_tokens_details": {"cached_tokens": 40},
        }
        if not request.get("stream"):
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps({"choices": [{"message": {"content": "连接成功"}}], "usage": usage}).encode()
            )
            return
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for part in [
            '{"urgent":false,"answer":"这是测试回复。',
            '请补充描述。","question":"","choices":[]}',
        ]:
            packet = {"choices": [{"delta": {"content": part}}]}
            self.wfile.write(("data: " + json.dumps(packet) + "\n\n").encode())
            self.wfile.flush()
            if part.startswith("{"):
                time.sleep(0.5)
        self.wfile.write(
            ("data: " + json.dumps({"choices": [], "usage": usage}) + "\n\ndata: [DONE]\n\n").encode()
        )


def model_drill(c, a, x, tmp, host):
    admin = a.replace("/v1", "/maas/")

    def ops(path, **data):
        return checked(c.post(admin + path, json=data))

    ops("login", token=(Path(tmp) / "admin.key").read_text())
    model = ops("providers", name="synthetic", endpoint="http://" + host + "/v1")
    mid = model["id"]
    ops("providers/" + mid, action="start", rev=model["rev"])
    ds = ops(
        "datasets",
        name="测试集",
        synthetic=True,
        rows=[["虚构问题" + str(i), "连接成功"] for i in range(5)],
    )
    job = ops("jobs", task="eval", dataset=ds["id"], name="合成测评", model=mid)
    for _ in range(150):
        result = checked(c.get(admin + "jobs/" + job["id"]))
        if result["status"] not in ("queued", "running"):
            break
        time.sleep(0.15)
    assert result["status"] == "done" and result["accuracy"] == 1
    ops("routes", model=mid, targets=["api", "consult"], evaluation=job["id"], confirm=True)
    ops("billing", prices={mid: [10, 20, 1, 15]}, budget=2, alert=80)
    key = ops("keys", name="合成调用", models=[mid], days=1, rpm=1)
    for node, expected in [(a, 200), (x, 429)]:
        r = c.post(
            node.removesuffix("/api/v1") + "/v1/chat/completions",
            json={"model": mid, "messages": [{"role": "user", "content": "测试"}]},
            headers={"Authorization": "Bearer " + key["value"]},
        )
        assert r.status_code == expected, r.status_code
    path = "/chats/" + str(uuid.uuid4()) + "/turns"
    q = {
        "model_id": mid,
        "text": "虚构问题",
        "version": 0,
        "request_id": str(uuid.uuid4()),
        "cloud": True,
        "consent": True,
        "sources": ["text"],
    }
    first = None
    start = time.perf_counter()
    with c.stream("POST", x + path, json=q, headers={"Accept": "text/event-stream"}) as r:
        r.raise_for_status()
        done = False
        for line in r.iter_lines():
            if line == "event: delta" and first is None:
                first = time.perf_counter() - start
                assert c.post(a + path, json=q).status_code == 409
            if line == "event: done":
                done = True
        assert done and first is not None
    total = time.perf_counter() - start
    assert total - first > 0.25
    rows = checked(c.get(admin + "console"))["usage"]
    paid = [r for r in rows if r["model"] == mid and r["caller"] == "consult"]
    assert len(paid) == 1 and paid[0]["cost"] == 0.00084 and paid[0]["cached"] == 40
    print(
        f"Shared RPM, stream lock, cache cost OK. Synthetic SSE delta {first * 1000:.1f}ms done {total * 1000:.1f}ms",
        flush=True,
    )


def disposable_env():
    if not __debug__:
        raise RuntimeError("Do not disable test assertions")
    env = os.environ.copy()
    for key in ("CONSULT_DATABASE_URL", "DATABASE_URL"):
        url = make_url(env["VERIFY_" + key])
        assert url.host == "127.0.0.1" and url.drivername == "postgresql+psycopg"
        engine = create_engine(url)
        assert not inspect(engine).get_table_names(), "Use fresh disposable databases"
        engine.dispose()
        env[key] = env["VERIFY_" + key]
    assert make_url(env["DATABASE_URL"]).database != make_url(env["CONSULT_DATABASE_URL"]).database
    return env


def verify():
    processes = []
    env = disposable_env()
    with (
        tempfile.TemporaryDirectory() as tmp,
        httpx.Client(trust_env=False, timeout=10, headers={"X-Zhiwen": "1"}) as c,
    ):
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        host = "127.0.0.1:" + str(upstream.server_port)
        env["MAAS_TRUSTED_HOSTS"] = host
        token = secrets.token_urlsafe(40)
        env.update(
            MAAS_HOME=tmp, PILOT_METRICS_TOKEN=token, LLM_API_KEY="", LLM_MODEL="", LLM_API_BASE=""
        )
        try:
            for i in range(4):
                processes.append(start(i, env, PORTS, True))
                boot(i, processes[i], c, PORTS)
            a, b, x, y = [
                address(port) + ("/api" if i % 2 else "/api/v1") for i, port in enumerate(PORTS)
            ]
            checked(c.get(a + "/bootstrap"))
            model_drill(c, a, x, tmp, host)
            path = "/chats/" + str(uuid.uuid4())
            body = {
                "text": "怎样准备检查，电话 138 0000 0000",
                "consent": True,
                "version": 0,
                "request_id": str(uuid.uuid4()),
                "sources": ["text"],
            }
            result = checked(c.post(a + path + "/turns", json=body))
            assert (
                "138 0000 0000" not in str(result)
                and "13800000000" not in str(result)
                and result["version"] == 1
            )
            print("PII and initial write OK", flush=True)
            session = checked(
                c.post(b + "/triage/sessions", json={"text": "咳嗽挂什么科", "hospital_type": "general"})
            )
            guide = "/triage/sessions/" + session["session_id"]
            with httpx.Client(trust_env=False) as outsider:
                checked(outsider.get(x + "/bootstrap"))
                assert outsider.get(x + path).status_code in (403, 404)
                assert outsider.get(y + guide).status_code in (403, 404)
            print("Cross-browser isolation OK", flush=True)
            import asyncio
            from argparse import Namespace

            from load_pilot import run

            asyncio.run(
                run(
                    Namespace(users=100, rounds=5, retry=True, out=None),
                    bases=(a, x),
                    guides=(b + "/triage/guide", y + "/triage/guide"),
                )
            )
            stop(processes[0])
            stop(processes[1])
            history = checked(c.get(x + "/bootstrap"))["history"]
            assert len(history) == 2 and path.split("/")[-1] in {row["id"] for row in history}
            assert checked(c.post(x + path + "/turns", json=body))["version"] == 1
            body.update(text="还有什么准备事项", version=1, request_id=str(uuid.uuid4()))
            assert checked(c.post(x + path + "/turns", json=body))["version"] == 2
            checked(c.get(y + guide))
            print(
                "Two primary processes stopped, both sessions recovered; replay + follow-up OK",
                flush=True,
            )
            for api in [x, y]:
                assert c.get(api + "/metrics").status_code == 404
                r = c.get(api + "/metrics", headers={"Authorization": "Bearer " + token})
                assert (
                    r.status_code == 200
                    and "zhiwen_capacity" in r.text
                    and "138 0000 0000" not in r.text
                )
            assert c.get(x.replace("/v1", "/maas/console")).status_code == 404
            print("Metrics and replica isolation OK", flush=True)
        finally:
            upstream.shutdown()
            upstream.server_close()
            for p in reversed(processes):
                stop(p)


if __name__ == "__main__":
    verify()
