"""Opt-in real model check against the isolated TestPair. Never read patient history or print content."""

import argparse
import json
import time
from uuid import uuid4

import httpx

CASES = (
    "想看懂体检报告，应该先看什么？",
    "如果下周要复查，我该带哪些资料？",
    "请帮我简短总结一下。",
)


def measure(client, path, model_id, version, case):
    data = {
        "version": version,
        "request_id": str(uuid4()),
        "text": case,
        "sources": ["text"],
        "consent": True,
        "model_id": model_id,
        "cloud": True,
    }
    start = time.monotonic()
    first = None
    event = None
    with client.stream("POST", path, headers={"Accept": "text/event-stream"}, json=data) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            if not line.startswith("data:"):
                continue
            elapsed = round(1000 * (time.monotonic() - start))
            if event == "delta" and first is None and json.loads(line[5:]).strip():
                first = elapsed
            if event == "done":
                saved = json.loads(line[5:])
                turn = saved["turns"][-1]
                if turn["engine"] != "glm" or turn["model_id"] != model_id:
                    raise RuntimeError("No model response. Excluding fallback from timing.")
                print(f"turn={version + 1} first_delta_ms={first} done_ms={elapsed}", flush=True)
                return saved["version"]
    raise RuntimeError("No completed reply")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Send three synthetic turns. May incur charges."
    )
    if not parser.parse_args().live:
        parser.error("Use --live to call the configured GLM-5.3-Flash model.")
    host = "http://127.0.0.1:18017"
    with httpx.Client(base_url=host, trust_env=False, timeout=90, headers={"X-Zhiwen": "1"}) as client:
        print("version", client.get("/openapi.json").raise_for_status().json()["info"]["version"])
        models = client.get("/api/v1/bootstrap").raise_for_status().json()["models"]
        model = next(
            m for m in models if m["name"] == "glm-5.3-flash" and m["host"] == "open.bigmodel.cn"
        )
        path = f"/api/v1/chats/{uuid4()}"
        version = 0
        try:
            for text in CASES:
                version = measure(client, path + "/turns", model["id"], version, text)
        finally:
            if version:
                client.delete(path).raise_for_status()


if __name__ == "__main__":
    main()
