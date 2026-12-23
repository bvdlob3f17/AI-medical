"""Patient inference policy, history boundaries and the optional search deadline."""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from backend import cloud, gateway, knowledge, providers, settings, streaming

URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"


@pytest.mark.parametrize(
    "name,url,options",
    [
        ("glm-5.3-flash", URL, {"reasoning_effort": "low"}),
        ("glm-4.6v-flash", URL, {"thinking": {"type": "disabled"}}),
        ("unregistered", URL, {}),
        ("glm-5.3-flash", "https://other.invalid/v1/chat/completions", {}),
        ("glm-4.6v-flash", "http://127.0.0.1:11434/v1/chat/completions", {}),
    ],
)
def test_direct_and_gateway_profiles(monkeypatch, name, url, options):
    monkeypatch.setattr(settings, "FAST_REPLY", True)
    provider = providers.Provider(name, url, "")
    call = cloud.Call("虚构问题", provider, [], None)
    fields = {"thinking", "reasoning_effort"}

    def picked(body):
        return {k: body[k] for k in fields if k in body}

    assert picked(cloud.payload([], call)) == options
    # Routed requests use a local model id; apply vendor options only after resolving the endpoint.
    routed = providers.Routed(name, "http://127.0.0.1:8017/v1/chat/completions", "", identity="model")
    raw = cloud.payload([], cloud.Call(call.text, routed, [], None))
    assert picked(raw) == {}
    m = {"name": name, "endpoint": url, "protocol": "chat", "local": False}
    monkeypatch.setattr(gateway, "available", lambda *_: m)
    monkeypatch.setattr(gateway.g, "guard", lambda *_: None)
    monkeypatch.setattr(gateway, "Meter", lambda *_: None)
    for scope in ("consult", "triage", "key_client", "ops"):
        _, body, _ = gateway.prepare({**raw, "external": True, "reasoning_effort": "max"}, scope)
        assert picked(gateway.upstream(m, body, True)) == (
            options if scope in ("consult", "triage") else {}
        )
    monkeypatch.setattr(settings, "FAST_REPLY", False)
    assert picked(cloud.payload([], call)) == {}
    assert picked(gateway.prepare(raw, "consult")[1]) == {}


def test_same_prefix_across_modalities_and_private_history():
    model = providers.Provider("glm-5.3-flash", URL, "", True)
    history = [
        {"cloud": False, "text": "本地私密"},
        {"cloud": True, "model_id": "other", "text": "跨模型私密"},
        *[
            {
                "cloud": True,
                "model_id": model.id,
                "text": f"第{i}轮",
                "answer": "已回答。",
                "question": "",
            }
            for i in range(7)
        ],
    ]
    history[-1]["text"] = "问" * 1196 + "18600000000"
    topic = SimpleNamespace(title="虚构图解", steps=[("步骤", "参考一")])
    plain = cloud.payload(history, cloud.Call("继续", model, [], None))["messages"]
    visual = cloud.payload(history, cloud.Call("继续", model, ["data:frame"], (topic, 1, False)))[
        "messages"
    ]
    assert len(plain) == 14 and plain[:-1] == visual[:-1]
    prefix = json.dumps(plain[:-1], ensure_ascii=False)
    assert all(x not in prefix for x in ["第0轮", "私密", "1860", "虚构图解", "data:frame"])
    assert "虚构图解" in visual[-1]["content"][-1]["text"]
    assert plain[-1]["content"] == "继续"


def test_preview_accepts_json_fences_but_preserves_checks():
    for wrapper in ("", "```json\n"):
        raw = wrapper + '{"urgent":false,"answer":"请先核对原件。稍后'
        assert streaming.preview(raw) == "请先核对原件。"
        assert not streaming.preview(raw.replace("false", "true"))
        assert not streaming.preview(raw.replace("请先核对原件", "联系电话 18600000000"))
        assert not streaming.preview(raw.replace("。", ""))
        assert not streaming.preview("推理过程" + raw)


@pytest.mark.parametrize("state", ["slow", "error", "found"])
def test_optional_search_never_blocks_or_discards_reply(monkeypatch, state):
    topic = SimpleNamespace(base=lambda: "demo-v1")
    call = cloud.Call("怎么核对报告", object(), [], (topic, 0.8, False))
    body = SimpleNamespace(web=True, text=call.text)

    async def fake(*_):
        yield '{"urgent":false,"answer":"请核对报告原件。","question":"","choices":[]}'

    release = threading.Event()
    local = knowledge.links

    def lookup(selection, web):
        if not web:
            return local(selection, False)
        if state == "error":
            raise OSError("unavailable")
        if state == "slow":
            release.wait(2)
        return {**local(selection, False), "web": "found"}

    async def check(pool):
        events = [event async for event in streaming.generate([], body, call, pool)]
        assert ("delta", "请核对报告原件。") in events
        kind, result = events[-1]
        assert kind == "result" and result["engine"] == "glm"
        assert result["resource"]["key"] == "demo-v1"
        assert result["resource"]["web"] == ("found" if state == "found" else "offline")

    monkeypatch.setattr(knowledge, "links", lookup)
    monkeypatch.setattr(knowledge, "WEB_TAIL_SECONDS", 0.1)
    monkeypatch.setattr(cloud, "deltas", fake)
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            asyncio.run(asyncio.wait_for(check(pool), 1))
        finally:
            release.set()
