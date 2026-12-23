import io
import time
import uuid
import wave

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend import cloud, consult, media, settings, store
from backend.main import API, app


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = create_engine("sqlite:///" + (tmp_path / "isolated.db").as_posix())
    monkeypatch.setattr(store, "engine", db)
    monkeypatch.setattr(settings, "CLOUD", False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"x-zhiwen": "1"}) as c:
        assert c.get(API + "/bootstrap").json()["history"] == []
        yield c
    db.dispose()


def session():
    return API + "/chats/" + str(uuid.uuid4())


def payload(text="咳嗽三天，没有发烧", version=0, **kwargs):
    return {
        "text": text,
        "version": version,
        "request_id": str(uuid.uuid4()),
        "sources": ["text"],
        "consent": True,
    } | kwargs


def test_consent_and_isolation(client):
    path = session()
    assert client.post(path + "/turns", json=payload(consent=False)).status_code == 422
    assert client.post(path + "/turns", json=payload(), headers={"X-Zhiwen": "0"}).status_code == 403
    assert client.post(path + "/turns", json=payload(text=" ")).status_code == 422
    assert client.post(path + "/turns", json=payload()).status_code == 200
    client.cookies.clear()
    assert client.get(path).status_code == 401
    assert not client.get(API + "/bootstrap").json()["history"]
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404
    assert client.post(path + "/turns", json=payload()).status_code == 404


def test_dialogue(client):
    path = session()
    data = payload()
    first = client.post(path + "/turns", json=data).json()
    assert first["version"] == 1
    assert "没有发烧" in [f["value"] for f in first["facts"]]
    assert client.post(path + "/turns", json=data).json() == first
    assert client.post(path + "/turns", json=payload()).status_code == 409
    second = client.post(path + "/turns", json=payload("体温正常", 1, sources=["voice"])).json()
    assert second["version"] == 2
    assert second["turns"][1]["question"] != first["turns"][0]["question"]
    assert len(client.get(API + "/bootstrap").json()["history"]) == 1
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    "prompt",
    [
        "突然胸痛",
        "我喘不过气",
        "我喘不上来气",
        "突然胸闷",
        "呼吸停止",
        "家人昏迷了",
        "正在呕血",
        "胸口很疼",
        "我想自杀",
        "他没有呼吸了",
        "家人没有意识",
    ],
)
def test_emergency_before_cloud(client, monkeypatch, prompt):
    monkeypatch.setattr(settings, "CLOUD", True)
    monkeypatch.setattr(cloud, "ask", lambda *args: pytest.fail("unexpected network call"))
    path = session()
    result = client.post(path + "/turns", json=payload(prompt, cloud=True)).json()
    assert result["urgent"] and "120" in result["turns"][0]["answer"]
    assert client.post(path + "/turns", json=payload("继续", 1)).status_code == 409
    assert (
        client.post(
            path + "/triage", json={"text": "咳嗽", "version": 1, "share_consent": True}
        ).status_code
        == 409
    )


def test_privacy_and_fallback(client, monkeypatch):
    assert not consult.emergency("否认胸痛，没有呼吸困难")
    assert "18600000000" not in cloud.redact("手机号 18600000000")
    monkeypatch.setattr(settings, "CLOUD", True)

    def broken(*_):
        raise httpx.ReadTimeout("sensitive")

    monkeypatch.setattr(cloud, "ask", broken)
    path = session()
    result = client.post(path + "/turns", json=payload(cloud=True))
    assert "sensitive" not in result.text and result.json()["turns"][0]["engine"] == "fallback"
    monkeypatch.setattr(
        cloud,
        "ask",
        lambda *_: cloud.Reply(answer="建议服用药品两片", question="", choices=[], urgent=False),
    )
    result = client.post(path + "/turns", json=payload("怎么办", 1, cloud=True))
    assert "两片" not in result.text and result.json()["turns"][1]["engine"] == "fallback"


def test_transfer_contract(client, monkeypatch):
    called = []

    def deliver(url, **kw):
        called.append(kw["json"])
        return httpx.Response(
            200, json={"session_id": "0123456789abcdef"}, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(app.state.guide, "post", deliver)
    path = session()
    client.post(path + "/turns", json=payload())
    share = {"version": 1, "text": "核对后的主诉"}
    assert client.post(path + "/triage", json=share).status_code == 422
    share.update(share_consent=True)
    for _ in range(2):
        assert (
            client.post(path + "/triage", json=share)
            .json()["link"]
            .endswith("#consult=0123456789abcdef")
        )
    assert called == [{"hospital_type": "general", "text": "核对后的主诉"}]


def test_expiry(client):
    path = session()
    client.post(path + "/turns", json=payload())
    with Session(store.engine) as db:
        db.get(store.Chat, path.split("/")[-1]).updated = int(time.time()) - settings.RETENTION - 1
        db.commit()
    assert client.get(path).status_code == 404
    store.purge()
    with Session(store.engine) as db:
        assert db.get(store.Chat, path.split("/")[-1]) is None


def test_upload_guards(client):
    for t, code in [("text/html", 415), ("image/png", 422)]:
        r = client.post(
            API + "/media/report", content=b"bad", headers={"content-type": t, "x-media-consent": "1"}
        )
        assert r.status_code == code
    assert client.post(API + "/media/voice", content=b"bad").status_code == 403


def test_real_local_models(client):
    if not (media.MODELS / "0.wav").is_file():
        pytest.skip("run scripts/prepare_asr.py first")
    headers = {"x-media-consent": "1", "content-type": "audio/pcm"}
    with wave.open(str(media.MODELS / "0.wav")) as f:
        data = f.readframes(f.getnframes())
    assert "介绍" in client.post(API + "/media/voice", content=data, headers=headers).json()["text"]
    image = Image.new("RGB", (640, 160), "white")
    ImageDraw.Draw(image).text((40, 30), "TEST 136 g/L", fill="black", font_size=64)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    headers.update({"content-type": "image/png"})
    res = client.post(API + "/media/report", content=buf.getvalue(), headers=headers)
    assert "136" in res.json()["text"]


def test_cloud_payload_and_retry(client, monkeypatch):
    import json

    calls = []
    monkeypatch.setattr(settings, "CLOUD", True)

    def provider(url, **kw):
        calls.append(kw["json"])
        if len(calls) == 1:
            raise httpx.ConnectTimeout("connect")
        content = json.dumps(
            {"answer": "请核对原件和单位。", "question": "", "choices": [], "urgent": False}
        )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", provider)
    path = session() + "/turns"
    client.post(path, json=payload("仅本地的私密信息"))
    assert not calls
    result = client.post(
        path, json=payload("测试报告，电话 18600000000", 1, cloud=True, sources=["report"])
    )
    assert result.json()["turns"][-1]["engine"] == "glm" and len(calls) == 2
    client.post(path, json=payload("如何记录", 2, cloud=True))
    messages = calls[-1]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "测试报告" in messages[1]["content"]
    for call in calls:
        raw = json.dumps(call, ensure_ascii=False)
        assert "18600000000" not in raw and "仅本地的私密信息" not in raw
        assert all(isinstance(m["content"], str) for m in call["messages"])


def test_transfer_failure_and_stale_revision(client, monkeypatch):
    path = session()
    first = payload()
    client.post(path + "/turns", json=first)
    assert client.post(path + "/turns", json=first | {"cloud": True}).status_code == 409
    form = {"text": "测试主诉", "version": 0, "share_consent": True}
    assert client.post(path + "/triage", json=form).status_code == 409

    def offline(*args, **kwargs):
        raise httpx.ConnectError("unavailable")

    monkeypatch.setattr(app.state.guide, "post", offline)
    assert client.post(path + "/triage", json=form | {"version": 1}).status_code == 502
    assert client.get(path).json()["link"] is None


def test_model_urgent_overrides_response(client, monkeypatch):
    monkeypatch.setattr(settings, "CLOUD", True)
    monkeypatch.setattr(
        cloud,
        "ask",
        lambda *_: cloud.Reply(answer="不应展示的回答", question="追问", choices=["继续"], urgent=True),
    )
    response = client.post(session() + "/turns", json=payload(cloud=True))
    assert "不应展示" not in response.text and response.json()["urgent"]


@pytest.mark.parametrize(
    "texts,expected",
    [
        (["想看懂体检报告"], None),
        (["要挂哪个科"], "department"),
        (["体检单指标是什么意思，还要去看哪个科？"], "department"),
        (["假如咳嗽，我该挂什么科"], None),
        (["胃疼，但不要去医院"], None),
        (["头疼，用不用看医生"], "visit"),
        (["咳嗽，需不需要去医院"], "visit"),
        (["帮我推荐一个科室"], "department"),
        (["咳嗽两周一直不好"], "progression"),
        (["最近有点咳嗽", "这两天并没有反复"], None),
        (["血检报告异常，去看什么科"], "department"),
        (["我想转到智慧导诊"], "department"),
        (["胃疼，要不要去医院"], "visit"),
        (["最近有点咳嗽", "这几天越来越严重"], "progression"),
        (["鼻塞", "没有加重"], None),
        (["无咳嗽", "加重了"], None),
        (["咳嗽反复加重", "不用推荐科室了", "这次更明显"], None),
        (["一直咳嗽", "我不想挂号", "我现在应该去看哪个科室？"], "department"),
        (["咳嗽", "我想了解挂号费"], None),
        (["咳嗽", "看报告的时候，指标越来越高是什么意思"], None),
        (["喘不过气，应该挂什么科"], None),
    ],
)
def test_route_triggers(client, texts, expected, monkeypatch):
    monkeypatch.setattr(app.state.guide, "post", lambda *a, **k: pytest.fail("no automatic transfer"))
    path = session() + "/turns"
    for index, text in enumerate(texts):
        reply = client.post(path, json=payload(text, index)).json()
    assert reply["triage_offer"] == expected


def collect_stream(client, path, data):
    import json

    response = client.post(path, json=data, headers={"accept": "text/event-stream"})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    events = []
    for block in response.text.strip().split("\n\n"):
        name, value = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(value.removeprefix("data: "))))
    return events


def test_stream_guard_replay_and_privacy(client, monkeypatch):
    monkeypatch.setattr(settings, "CLOUD", True)
    calls = []

    async def fake(turns, text):
        calls.append(text)
        yield '{"urgent":false,"answer":"请核'
        yield "对单位。"
        yield '可以对照原件。","question":"还有问题吗？",'
        yield '"choices":[]}'

    monkeypatch.setattr(cloud, "deltas", fake)
    path = session() + "/turns"
    data = payload("报告上 136", cloud=True)
    events = collect_stream(client, path, data)
    assert [value for name, value in events if name == "delta"] == ["请核对单位。", "可以对照原件。"]
    assert events[-1][0] == "done" and events[-1][1]["turns"][-1]["engine"] == "glm"
    assert collect_stream(client, path, data) == [events[-1]]
    assert len(calls) == 1
    urgent = collect_stream(client, path, payload("突然胸痛，想知道挂什么科", 1, cloud=True))
    assert urgent[-1][1]["urgent"] and not urgent[-1][1]["triage_offer"] and len(calls) == 1
    assert (
        client.post(path, json=payload("继续", 2), headers={"accept": "text/event-stream"}).status_code
        == 409
    )


@pytest.mark.parametrize(
    "fragments,expected",
    [
        (['{"urgent":true,"answer":"不应展示的回复。","question":"","choices":[]}'], "safety"),
        (['{"urgent":false,"answer":"建议服', '用三片。","question":"","choices":[]}'], "fallback"),
        (['{"urgent":false,"answer":"建议服用药品', "两片"], "fallback"),
        (['{"answer":"不应展示的回复。","urgent":true,"question":"","choices":[]}'], "safety"),
    ],
)
def test_stream_no_unsafe_previews(client, monkeypatch, fragments, expected):
    monkeypatch.setattr(settings, "CLOUD", True)

    async def fake(*args):
        for fragment in fragments:
            yield fragment

    monkeypatch.setattr(cloud, "deltas", fake)
    events = collect_stream(client, session() + "/turns", payload(cloud=True))
    assert "delta" not in [event[0] for event in events]
    assert events[-1][1]["turns"][0]["engine"] == expected


def test_stream_provider_reasoning_never_forwarded(client, monkeypatch):
    import json
    from contextlib import asynccontextmanager

    captured = []

    class Response:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"reasoning_content":"内部内容"}}]}'
            for part in ['{"urgent":false,"answer":"正确核对报告。', '","question":"","choices":[]}']:
                yield "data: " + json.dumps({"choices": [{"delta": {"content": part}}]})
            yield "data: [DONE]"

    @asynccontextmanager
    async def stub(self, *args, **kwargs):
        captured.append(kwargs["json"])
        yield Response()

    monkeypatch.setattr(settings, "CLOUD", True)
    monkeypatch.setattr(httpx.AsyncClient, "stream", stub)
    path = session() + "/turns"
    collect_stream(client, path, payload("本机文字"))
    events = collect_stream(client, path, payload("想看报告，电话 18600000000", 1, cloud=True))
    assert events[-1][1]["turns"][-1]["engine"] == "glm"
    assert len(captured) == 1 and captured[0]["stream"]
    assert "内部内容" not in str(events)
    assert "本机文字" not in str(captured) and "18600000000" not in str(captured)


def test_stream_cancel_closes_source():
    import asyncio
    from contextlib import aclosing

    from backend.streaming import with_heartbeats

    async def check():
        closed = asyncio.Event()

        async def pending():
            try:
                yield "status", "test"
                await asyncio.Event().wait()
            finally:
                closed.set()

        async with aclosing(with_heartbeats(pending())) as stream:
            assert await anext(stream) == ("status", "test")
        assert closed.is_set()

    asyncio.run(asyncio.wait_for(check(), 2))


def test_stream_rejects_truncated_model_and_does_not_save_preview(client, monkeypatch):
    monkeypatch.setattr(settings, "CLOUD", True)

    async def truncated(*args):
        yield '{"urgent":false,"answer":"不完整预览。'
        raise httpx.ReadError("closed")

    monkeypatch.setattr(cloud, "deltas", truncated)
    path = session()
    events = collect_stream(client, path + "/turns", payload("你好", cloud=True))
    assert ("delta", "不完整预览。") in events
    assert events[-1][1]["turns"][-1]["engine"] == "fallback"
    assert "不完整预览" not in client.get(path).text


def test_stream_failed_commit_only_emits_error(client, monkeypatch):
    def reject(*args):
        raise ValueError("private error detail")

    monkeypatch.setattr("backend.main.finish", reject)
    path = session()
    events = collect_stream(client, path + "/turns", payload())
    assert [name for name, _ in events] == ["status", "error"]
    assert "private error detail" not in str(events)
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("source", ["report", "voice"])
def test_stream_confirmed_sources_route_only_on_request(client, source):
    path = session() + "/turns"
    events = collect_stream(client, path, payload("体检报告指标有变化", sources=[source]))
    assert events[-1][1]["triage_offer"] is None
    more = collect_stream(client, path, payload("请问我应该挂哪个科室？", 1, sources=[source]))
    assert more[-1][1]["triage_offer"] == "department"
    assert more[-1][1]["link"] is None


def jpeg(color="red"):
    import base64

    buf = io.BytesIO()
    Image.new("RGB", (28, 28), color).save(buf, "JPEG", comment=b"metadata-to-remove")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def configure_models(monkeypatch):
    from backend import providers

    models = [
        providers.Provider(n, "https://test.invalid/v1/chat/completions", "test-secret", v)
        for n, v in [("vision", True), ("text", False)]
    ]
    monkeypatch.setattr(providers, "catalog", lambda: {m.id: m for m in models})
    return models


def test_visual_consent_validation_and_privacy(client, monkeypatch):
    import base64
    import json

    models = configure_models(monkeypatch)
    sid = session()
    path = sid + "/turns"
    headers = {"X-Visual-Consent": "1"}
    image = jpeg()
    data = payload("解释这张图", cloud=True, model_id=models[0].id, frames=[image], sources=["image"])
    assert client.post(path, json=data).status_code == 403
    for updates, code in [
        ({"cloud": False}, 422),
        ({"model_id": "unknown"}, 409),
        ({"model_id": models[1].id}, 422),
        ({"sources": ["text"]}, 422),
        ({"sources": ["video"]}, 422),
        ({"sources": ["image", "video"]}, 422),
        ({"sources": ["image", "image"]}, 422),
        ({"frames": ["data:image/jpeg;base64,Zm9v"]}, 422),
        ({"frames": [image] * 5}, 422),
        ({"frames": []}, 422),
        ({"model_id": None}, 422),
        ({"web": True}, 403),
    ]:
        result = client.post(path, json=data | updates, headers=headers)
        assert result.status_code == code and "base64" not in result.text
    calls = []

    def model(turns, call):
        calls.append(cloud.payload(turns, call))
        return cloud.Reply(answer="请补充清晰的描述。", question="", choices=[], urgent=False)

    monkeypatch.setattr(cloud, "ask", model)
    result = client.post(path, json=data, headers=headers)
    assert result.json()["turns"][0]["model"] == "vision"
    raw = calls[0]["messages"][-1]["content"][0]["image_url"]["url"]
    assert b"metadata-to-remove" not in base64.b64decode(raw.split(",")[1])
    assert client.post(path, json=data, headers=headers).json() == result.json() and len(calls) == 1
    assert client.post(path, json=data | {"frames": [jpeg("blue")]}, headers=headers).status_code == 409
    assert "media_digest" not in result.text and "base64" not in result.text
    with Session(store.engine) as db:
        saved = db.get(store.Chat, sid.rsplit("/", 1)[-1]).turns
        assert "frames" not in saved[0] and "base64" not in json.dumps(saved)
    client.post(path, json=payload("只想继续了解", 1, cloud=True, model_id=models[0].id))
    assert "base64" not in str(calls[-1]) and len(calls[-1]["messages"]) == 4
    client.post(path, json=payload("另一个问题", 2, cloud=True, model_id=models[1].id))
    assert len(calls[-1]["messages"]) == 2


def test_emergency_blocks_search_and_frames(client, monkeypatch):
    from backend import knowledge

    model = configure_models(monkeypatch)[0]

    def forbidden(*args):
        pytest.fail("unexpected external data transfer")

    monkeypatch.setattr(cloud, "ask", forbidden)
    monkeypatch.setattr(knowledge, "search", forbidden)
    data = payload(
        "突然胸痛，测血压给我视频",
        web=True,
        cloud=True,
        model_id=model.id,
        sources=["video"],
        frames=[jpeg()] * 4,
    )
    result = client.post(
        session() + "/turns", json=data, headers={"X-Visual-Consent": "1", "X-Search-Consent": "1"}
    ).json()
    assert result["urgent"] and result["turns"][0]["resource"] is None


def test_stream_video_and_search(client, monkeypatch):
    from backend import knowledge

    model = configure_models(monkeypatch)[0]
    capture = []

    async def generate(turns, call):
        capture.append(len(call.frames))
        yield '{"urgent":false,"answer":"可以参考资料卡。","question":"","choices":[]}'

    monkeypatch.setattr(cloud, "deltas", generate)
    monkeypatch.setattr(knowledge, "search", lambda topic: ([], "offline"))
    data = payload(
        "我想看懂体检报告，给我视频",
        web=True,
        cloud=True,
        model_id=model.id,
        sources=["video"],
        frames=[jpeg()] * 4,
    )
    headers = {"X-Visual-Consent": "1", "X-Search-Consent": "1", "Accept": "text/event-stream"}
    sid = session()
    response = client.post(sid + "/turns", json=data, headers=headers)
    assert "event: delta" in response.text and "event: done" in response.text
    assert "base64" not in response.text and "media_digest" not in response.text and capture == [4]
    ref = client.get(sid).json()["turns"][0]["resource"]
    assert ref["video"] and ref["key"] == "report-v1" and ref["web"] == "offline"


def test_resource_recall_and_revocation(client, monkeypatch):
    from datetime import date

    from backend import knowledge

    sid = session()
    result = client.post(sid + "/turns", json=payload("在家测血压")).json()
    ref = result["turns"][0]["resource"]
    path = API + "/library/" + ref["key"]
    assert ref["web"] == "off" and not ref["video"]
    assert client.get(path + "/image").headers["content-type"] == "image/png"
    part = client.get(path + "/video", headers={"Range": "bytes=0-31"})
    assert part.status_code == 206 and len(part.content) == 32
    assert client.get(path + "/other").status_code == 422
    assert client.get(API + "/library/missing/video").status_code == 404
    result = client.post(sid + "/turns", json=payload("有视频吗", 1)).json()
    assert result["turns"][-1]["resource"]["video"]
    data = knowledge.load()
    monkeypatch.setattr(knowledge, "load", lambda: data)
    topic = next(t for t in data.topics if t.id == "pressure")
    topic.enabled = False
    assert client.get(sid).json()["turns"][0]["resource"] is None
    assert client.get(path + "/video").status_code == 404
    topic.enabled = True
    topic.reviewBy = date(2000, 1, 1)
    assert client.get(path + "/image").status_code == 404
    assert knowledge.rank("在家测血压", []) is None


def test_model_catalog_and_discovery(client, monkeypatch, tmp_path):
    import json

    from backend import providers

    monkeypatch.setattr(settings, "ROOT", tmp_path)
    monkeypatch.setattr(providers, "_discovered", {})
    monkeypatch.setenv("MODEL_OTHER_KEY", "do-not-expose")
    p = tmp_path / "providers.json"
    entry = {
        "name": "custom",
        "key_env": "MODEL_OTHER_KEY",
        "endpoint": "https://test.invalid/v1/chat/completions",
    }
    p.write_text(json.dumps([entry]), encoding="utf8")
    response = client.get(API + "/bootstrap")
    assert (
        response.json()["models"][0]["host"] == "test.invalid" and "do-not-expose" not in response.text
    )
    p.write_text(
        json.dumps([entry | {"endpoint": "http://test.invalid/v1/chat/completions"}]), encoding="utf8"
    )
    assert not providers.catalog()

    class Discovery:
        def __init__(self, base_url, **kwargs):
            assert base_url == "http://127.0.0.1:11434" and not kwargs["trust_env"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url):
            assert url == "/api/tags"
            return httpx.Response(
                200,
                json={"models": [{"name": n} for n in ["chat", "vl", "emb", "remote", "a-cloud"]]},
                request=httpx.Request("GET", url),
            )

        def post(self, url, json):
            assert url == "/api/show"
            name = json["model"]
            assert name != "a-cloud"
            data = {
                "capabilities": {
                    "chat": ["completion"],
                    "vl": ["vision", "completion"],
                    "emb": ["embedding"],
                    "remote": ["completion"],
                }[name]
            }
            if name == "remote":
                data["remote_host"] = "https://test.invalid"
            return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(providers.httpx, "Client", Discovery)
    result = client.post(API + "/models/discover", json={}).json()
    assert result["detected"] == 2 and [(m["name"], m["vision"]) for m in result["models"]] == [
        ("chat", False),
        ("vl", True),
    ]


def test_search_scope_and_cache(client, monkeypatch):
    from collections import deque
    from contextlib import contextmanager

    from backend import knowledge

    calls = []

    @contextmanager
    def request(method, url, params, **_):
        calls.append(params)
        yield httpx.Response(
            200,
            content=b"""<root><list>
        <document url="https://medlineplus.gov/cough.html"><content name="title">Cough</content><content name="FullSummary">&lt;p&gt;This is a synthetic test excerpt. Next sentence.&lt;/p&gt;</content></document>
        <document url="https://medlineplus.gov.other.invalid/a"><content name="title">Cough</content></document>
        <document url="https://medlineplus.gov/foo.html"><content name="title">Wrong</content></document>
        </list></root>""",
            request=httpx.Request(method, url),
        )

    monkeypatch.setattr(knowledge, "_cache", {})
    monkeypatch.setattr(knowledge, "_recent", deque())
    monkeypatch.setattr(httpx, "stream", request)
    path = session() + "/turns"
    headers = {"X-Search-Consent": "1"}
    client.post(path, json=payload("怎么记录咳嗽"))
    assert not calls
    assert not client.post(path, json=payload("有视频吗", 1, web=True), headers=headers).json()["turns"][
        -1
    ]["resource"]
    assert not calls
    for i in [2, 3]:
        result = client.post(
            path, json=payload("怎么记录咳嗽，测试编号99", i, web=True), headers=headers
        ).json()
        ref = result["turns"][-1]["resource"]
        assert ref["web"] == "found" and len(ref["links"]) == 1
        assert ref["links"][0]["excerpt"] == "This is a synthetic test excerpt."
    assert calls == [{"db": "healthTopics", "retmax": 5, "term": "cough"}]


def test_inline_guide_privacy_and_replay(client, monkeypatch):
    path = session()
    monkeypatch.setattr(settings, "CLOUD", True)
    monkeypatch.setattr(cloud, "ask", lambda *_: pytest.fail("Simple navigation should be local"))
    visits = []

    def deliver(url, **kw):
        visits.append((url, kw))
        if url.endswith("handoffs"):
            data = {"session_id": "1234567890abcdef"}
        else:
            data = {
                "signals": ["咳嗽"],
                "department": "呼吸内科",
                "emergency": False,
                "question": None
                if len(visits) > 1
                else {"text": "流涕吗？", "symptom_id": "runny_nose"},
            }
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(app.state.guide, "post", deliver)
    result = client.post(path + "/turns", json=payload("咳嗽应该挂什么科", cloud=True)).json()
    assert result["turns"][0]["engine"] == "local"
    data = {"text": "咳嗽", "version": 1, "share_consent": True}
    assert client.post(path + "/guide", json=data | {"share_consent": False}).status_code == 422
    assert client.post(path + "/guide", json=data | {"frames": []}).status_code == 422
    assert not visits
    result = client.post(path + "/guide", json=data).json()
    assert result["link"] is None and result["version"] == 2
    assert visits[0][1]["json"] == {"text": "咳嗽", "hospital_type": "general"}
    assert client.post(path + "/guide", json=data).status_code == 409
    ans = {"version": 2, "share_consent": True, "answer": "no", "symptom_id": "runny_nose"}
    assert client.post(path + "/guide/answer", json=ans | {"symptom_id": "other"}).status_code == 409
    result = client.post(path + "/guide/answer", json=ans).json()
    assert result["turns"][-1]["guide"]["answers"][0]["answer"] == "no"
    assert client.post(path + "/triage", json=data | {"version": 3, "text": "未核对"}).status_code == 409
    result = client.post(path + "/triage", json=data | {"version": 3}).json()
    assert result["link"].endswith("1234567890abcdef")
    assert len(visits) == 3 and visits[2][0].endswith("/handoffs")
    assert len(visits[2][1]["headers"]["Idempotency-Key"]) == 64
    assert (
        visits[1][1]["json"]
        == visits[2][1]["json"]
        == {
            "text": "咳嗽",
            "hospital_type": "general",
            "answers": [{"symptom_id": "runny_nose", "answer": "no"}],
        }
    )
    assert "handoff_digest" not in result["turns"][-1]


def test_guide_error_and_emergency(client, monkeypatch):
    path = session()
    client.post(path + "/turns", json=payload())
    body = {"text": "咳嗽", "version": 1, "share_consent": True}

    def broken(*args, **kw):
        raise httpx.ReadTimeout("do not leak")

    monkeypatch.setattr(app.state.guide, "post", broken)
    res = client.post(path + "/guide", json=body)
    assert res.status_code == 502 and "leak" not in res.text
    assert client.get(path).json()["version"] == 1
    local = client.post(path + "/guide", json=body | {"text": "胸痛，喘不过气"}).json()
    assert local["urgent"] and not local["turns"][-1]["guide"]
    assert client.post(path + "/triage", json=body | {"version": 2}).status_code == 409
    other = session()
    client.post(other + "/turns", json=payload())

    def remote(url, **kw):
        return httpx.Response(
            200,
            json={"emergency": True, "signals": ["晕厥"], "department": None, "question": None},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(app.state.guide, "post", remote)
    result = client.post(other + "/guide", json=body).json()
    assert result["urgent"] and not result["triage_offer"]
    assert client.post(other + "/turns", json=payload("你好", 2)).status_code == 409


def test_sync_owned_handoff_only(client, monkeypatch):
    path = session()
    client.post(path + "/turns", json=payload())
    share = {"version": 1, "text": "咳嗽", "share_consent": True}
    sync = {"version": 3, "share_consent": True}

    def deliver(url, **kw):
        data = {"emergency": False, "signals": ["咳嗽"], "question": None, "department": "呼吸内科"}
        if url.endswith("handoffs"):
            data = {"session_id": "abc0123456789def"}
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(app.state.guide, "post", deliver)
    assert client.post(path + "/guide/sync", json=sync).status_code == 409
    client.post(path + "/guide", json=share)
    client.post(path + "/triage", json=share | {"version": 2})

    def status(url, **kw):
        assert url.endswith("/handoffs/abc0123456789def/status")
        return httpx.Response(
            200,
            json={"department": "全科医学科", "emergency": False, "private": "NEVER_FORWARD"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(app.state.guide, "get", status)
    assert client.post(path + "/guide/sync", json=sync | {"session_id": "other"}).status_code == 422
    result = client.post(path + "/guide/sync", json=sync)
    assert "NEVER_FORWARD" not in result.text
    assert result.json()["turns"][0]["guide"]["department"] == "全科医学科"
    follow = client.post(path + "/turns", json=payload("继续问诊", 4)).json()
    assert not follow["link"] and follow["turns"][0]["saved_link"].endswith("abc0123456789def")
    assert "saved_handoff" not in follow["turns"][0]


def test_json_parallel_lookup_and_deadline(client, monkeypatch):
    import threading

    from backend import knowledge

    started, release = threading.Event(), threading.Event()
    monkeypatch.setattr(settings, "CLOUD", True)
    monkeypatch.setattr(knowledge, "WEB_TAIL_SECONDS", 0.03)

    def search(selection):
        started.set()
        release.wait(3)
        return {**knowledge.links(selection, False), "web": "found"}

    def ask(*_):
        assert started.wait(1), "retrieval should start concurrently"
        return cloud.Reply(answer="请记录出现时间。", question="", choices=[], urgent=False)

    monkeypatch.setattr(knowledge, "optional_links", search)
    monkeypatch.setattr(cloud, "ask", ask)
    try:
        result = client.post(
            session() + "/turns",
            json=payload("怎么记录咳嗽", cloud=True, web=True),
            headers={"X-Search-Consent": "1"},
        ).json()["turns"][-1]
        assert result["engine"] == "glm"
        assert result["resource"]["web"] == "offline"
        assert result["resource"]["links"] == [] and result["resource"]["title"]
    finally:
        release.set()
