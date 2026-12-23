"""Isolated synthetic users. No cloud, payment, real patient, or production writes."""

import argparse
import asyncio
import json
import math
import random
import time
import uuid
from collections import defaultdict
from pathlib import Path

import httpx

base = "http://127.0.0.1:18017/api/v1"
triage = "http://127.0.0.1:18000/api/triage/guide"


async def run(args, bases=(base,), guides=(triage,)):
    series, errors = defaultdict(list), defaultdict(int)
    retried = 0
    sessions = [
        httpx.AsyncClient(trust_env=False, timeout=30, headers={"X-Zhiwen": "1"})
        for _ in range(args.users)
    ]

    async def visit(client, index):
        base = bases[index % len(bases)]
        triage = guides[index % len(guides)]
        nonlocal retried
        for _ in range(args.rounds):
            stage = "bootstrap"
            try:
                start = time.perf_counter()
                response = await client.get(base + "/bootstrap")
                response.raise_for_status()
                series[stage].append(time.perf_counter() - start)
                path = base + "/chats/" + str(uuid.uuid4())
                stage = "turn"
                start = time.perf_counter()
                body = {
                    "request_id": str(uuid.uuid4()),
                    "version": 0,
                    "text": "教我如何记录血压，给我图解",
                    "sources": ["text"],
                    "consent": True,
                }
                for attempt in range(2):
                    response = await client.post(
                        path + "/turns", headers={"Accept": "text/event-stream"}, json=body
                    )
                    if (
                        attempt == 0
                        and args.retry
                        and response.status_code == 503
                        and response.headers.get("X-Zhiwen-Admission") == "rejected"
                    ):
                        retried += 1
                        await asyncio.sleep(
                            float(response.headers["Retry-After"]) + random.random() * 0.4
                        )
                        continue
                    response.raise_for_status()
                    done = "event: done" in response.text and "event: error" not in response.text
                    break
                assert done
                series[stage].append(time.perf_counter() - start)
                stage = "read"
                start = time.perf_counter()
                r = await client.get(path)
                r.raise_for_status()
                assert r.json()["turns"][0]["text"] == body["text"]
                series[stage].append(time.perf_counter() - start)
                stage = "guide"
                start = time.perf_counter()
                r = await client.post(
                    triage, json={"text": "咳嗽两天，挂什么科", "hospital_type": "general"}
                )
                r.raise_for_status()
                assert "emergency" in r.json()
                series[stage].append(time.perf_counter() - start)
                stage = "delete"
                start = time.perf_counter()
                r = await client.delete(path)
                r.raise_for_status()
                series[stage].append(time.perf_counter() - start)
            except Exception as e:  # noqa: BLE001 - report all failed iterations
                errors[
                    stage
                    + ":"
                    + str(
                        e.response.status_code
                        if isinstance(e, httpx.HTTPStatusError)
                        else type(e).__name__
                    )
                ] += 1

    try:
        for url in [bases[0] + "/health", guides[0].split("/triage/")[0] + "/health"]:
            (await sessions[0].get(url)).raise_for_status()
        start = time.perf_counter()
        await asyncio.gather(*(visit(c, i) for i, c in enumerate(sessions)))
        seconds = time.perf_counter() - start
    finally:
        await asyncio.gather(*(c.aclose() for c in sessions))

    def stats(values):
        return {
            "n": len(values),
            **{
                str(p): round(sorted(values)[math.ceil(len(values) * p / 100) - 1] * 1000, 1)
                for p in (50, 95, 99)
            },
        }

    results = {
        "users": args.users,
        "retried": retried,
        "rounds": args.rounds,
        "seconds": round(seconds, 2),
        "successful_rps": round(sum(map(len, series.values())) / seconds, 2),
        "failed_iterations": dict(errors),
        "ms": {k: stats(v) for k, v in series.items()},
    }
    print(json.dumps(results))
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--users", type=int, default=40)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--out")
    p.add_argument("--retry", action="store_true")
    asyncio.run(run(p.parse_args()))
