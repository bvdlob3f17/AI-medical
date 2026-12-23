"""One-way HTTP event stream. Only server-checked prose is eligible for previews."""

import asyncio
import json
import logging
import re
import time
from contextlib import aclosing, suppress

import httpx

from . import cloud, consult, knowledge
from . import reliability as rt

log = logging.getLogger(__name__)
# If the provider changes field order, wait for final validation instead of guessing.
PREFIX = re.compile(r'^\s*(?:\x60{3}(?:json)?\s*)?\{\s*"urgent"\s*:\s*false\s*,\s*"answer"\s*:\s*"')
ANSWER = re.compile(r'(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*')
END = re.compile(r"[。！？；\n]")


def preview(raw: str) -> str:
    match = PREFIX.match(raw)
    if not match:
        return ""
    encoded = ANSWER.match(raw, match.end()).group()
    value = json.loads('"' + encoded + '"').lstrip()
    if len(value) > 650 or consult.UNSAFE.search(value) or rt.PII.search(value):
        return ""
    # Do not stream partial sentences, incomplete escapes or split surrogate pairs.
    cutoff = max((m.end() for m in END.finditer(value)), default=0)
    value = value[:cutoff]
    value.encode("utf-8")
    return value


async def generate(turns, body, call, search_pool):
    # Only editorial topics reach the search pool. Never enqueue an urgent message.
    lookup = None
    if not call.urgent and not consult.emergency(body.text) and call.selection and body.web:
        yield "status", "正在检索本地与联网资料…"
        lookup = asyncio.get_running_loop().run_in_executor(
            search_pool, knowledge.optional_links, call.selection
        )
    try:
        async with aclosing(answer(turns, body, call)) as events:
            async for name, data in events:
                if name == "result" and not data["urgent"]:
                    if lookup is None:
                        data["resource"] = knowledge.links(call.selection, False)
                    else:
                        try:
                            data["resource"] = await asyncio.wait_for(
                                lookup, timeout=knowledge.search_budget(call.provider)
                            )
                        except TimeoutError:
                            data["resource"] = knowledge.unavailable(call.selection, "search_late")
                yield name, data
    finally:
        # Queued work can be cancelled. Running workers only warm the public topic cache.
        if lookup is not None:
            lookup.cancel()


async def answer(turns, body, call):
    if call.urgent or consult.emergency(body.text):
        yield "result", consult.urgent()
        return
    if call.provider:
        yield "status", "正在分析你的问题…"
        started = time.monotonic()
        raw, sent = "", ""
        try:
            async with asyncio.timeout(75), aclosing(cloud.deltas(turns, call)) as upstream:
                async for part in upstream:
                    raw += part
                    if len(raw) > 12000:
                        raise ValueError("oversized answer")
                    if END.search(part) or "\\" in raw:
                        value = preview(raw)
                        if value.startswith(sent) and len(value) > len(sent):
                            if not sent:
                                rt.timing("model_sentence", started)
                            yield "delta", value[len(sent) :]
                            sent = value
                result = consult.checked(cloud.parse_reply(raw.strip()))
                if result:
                    if result["engine"] == "glm":
                        rt.timing("model_answer", started)
                        if not sent:
                            rt.count("model_no_preview")
                    yield "result", result
                    return
                from .governance import incident

                await asyncio.to_thread(incident, "output")
                log.warning("consult.stream policy")
        except (
            httpx.HTTPError,
            TimeoutError,
            ValueError,
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
        ) as exc:
            log.warning("consult.stream fallback=%s", type(exc).__name__)
    if call.provider:
        rt.count("model_fallback")
    yield "result", consult.fallback(turns, body, call)


def frame(name, data):
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def with_heartbeats(events):
    """Keep idle connections open during reasoning and cancel the upstream read on disconnect."""
    queue = asyncio.Queue(maxsize=16)

    async def produce():
        async with aclosing(events):
            async for event in events:
                await queue.put(event)
                if event[0] == "result":
                    return

    task = asyncio.create_task(produce())
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=8)
            except TimeoutError:
                if task.done() and queue.empty():
                    task.result()
                    raise ValueError("stream ended early") from None
                yield "ping", None
                continue
            yield event
            if event[0] == "result":
                return
    finally:
        if not task.done():
            task.cancel()
        with suppress(asyncio.CancelledError):
            await task
