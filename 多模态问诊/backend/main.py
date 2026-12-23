import asyncio
import logging
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import aclosing, asynccontextmanager, suppress
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import (
    cloud,
    console,
    consult,
    contracts,
    gateway,
    knowledge,
    maas,
    media,
    providers,
    routing,
    settings,
    store,
    streaming,
)
from . import governance as gov
from . import reliability as rt
from .store import Chat, audit, digest

API = "/api/v1"
COOKIE = "zhiwen_guest"


def maintenance():
    store.purge()
    with store.engine.begin() as conn:
        gateway.retire(conn)


async def cleanup():
    while True:
        await asyncio.sleep(3600)
        try:
            await run_in_threadpool(maintenance)
        except SQLAlchemyError as exc:
            logging.getLogger(__name__).error("purge.failed type=%s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_):
    (settings.ROOT / "var").mkdir(exist_ok=True)
    if settings.REPLICA:
        if store.engine.dialect.name != "postgresql":
            raise RuntimeError("Replica needs shared PostgreSQL")
        gov.refresh()
        gateway.INTERNAL = (gov.home() / "bridge.key").read_text(encoding="ascii").strip()
        if not gateway.INTERNAL:
            raise RuntimeError("Missing bridge")
    else:
        if store.engine.dialect.name == "sqlite":
            with store.engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        store.Base.metadata.create_all(store.engine)
        store.history_index.create(store.engine, checkfirst=True)
        store.purge()
        gov.init()
        rt.prepare(store.engine)
        gateway.init()
        console.recover()
    app.state.search_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="topics")
    app.state.guide = httpx.Client(
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=48, max_keepalive_connections=16),
        event_hooks={"request": [lambda request: request.headers.pop("cookie", None)]},
    )
    task = None if settings.REPLICA else asyncio.create_task(cleanup())
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        app.state.search_pool.shutdown(wait=False, cancel_futures=True)
        app.state.guide.close()
        await rt.close()


app = FastAPI(
    title="知问 · 多模态健康咨询",
    version="1.1.1",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    responses={422: {"model": contracts.Error, "description": "输入校验失败"}},
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.setting("CONSULT_HOSTS", "localhost,127.0.0.1").split(","),
)


def check_ready():
    if settings.REPLICA:
        gov.refresh()
    if not gov._state or not gateway.INTERNAL:
        raise RuntimeError("not initialized")
    knowledge.load()


rt.install(app, lambda: store.engine, API, check_ready)
app.include_router(maas.router)
app.include_router(gateway.router)
app.include_router(console.router)


@app.middleware("http")
async def boundary(request: Request, call_next):
    if settings.REPLICA:
        if request.url.path.startswith("/api/maas"):
            return JSONResponse({"detail": "请使用管理节点"}, 404)
        if request.url.path.startswith(
            ("/api/", "/v1/", "/v2/", "/anthropic/")
        ) and request.url.path not in (API + "/live", API + "/ready"):
            try:
                await run_in_threadpool(gov.refresh)
            except (OSError, ValueError, SQLAlchemyError):
                return JSONResponse({"detail": "策略同步暂不可用"}, 503)
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        if (
            request.headers.get("x-zhiwen") != "1"
            and not request.url.path.startswith(("/v1/", "/v2/", "/anthropic/"))
        ) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "请从问诊页面操作。"}, 403)
        size = request.headers.get("content-length", "0" if request.method == "DELETE" else "")
        limit = 8 * 1024 * 1024 if "/media/" in request.url.path else 32768
        if request.url.path.startswith(
            (
                "/v1/",
                "/v2/",
                "/anthropic/",
                "/api/maas/play",
                "/api/maas/import",
                "/api/maas/batches",
                "/api/maas/assets",
            )
        ):
            limit = 16 * 1024 * 1024
        if request.url.path == "/api/maas/datasets":
            limit = 1024 * 1024
        if request.url.path.endswith("/turns") and request.headers.get("x-visual-consent") == "1":
            limit = 5 * 1024 * 1024
        if not size.isdigit() or len(size) > 9 or int(size) > limit:
            return JSONResponse({"detail": "内容过大或缺少长度。"}, 413)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store"
            if request.url.path.startswith(("/api", "/v1/", "/v2/", "/anthropic/"))
            else "no-cache",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(self), geolocation=()",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        }
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "输入或同意项不完整，请核对后重试。"}, 422)


@app.exception_handler(StaleDataError)
@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse({"detail": "当前问诊已更新，请重新打开后再操作。"}, 409)


def visitor(request: Request) -> str:
    raw = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", raw):
        raise HTTPException(401, "访客凭证失效，请刷新页面。")
    return digest(raw)


Owner = Annotated[str, Depends(visitor)]


@app.get(API + "/health", response_model=contracts.Health)
def health():
    with Session(store.engine) as db:
        db.execute(text("SELECT 1"))
    return {"ok": True, "voice": media.speech_ready(), "cloud": settings.CLOUD}


DEVICE = "zhiwen_device"


def guide_owner(request):
    raw = request.cookies.get(DEVICE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", raw):
        raise HTTPException(401, "请刷新问诊页面后重试。")
    return digest(raw)


@app.get(API + "/bootstrap", response_model=contracts.Bootstrap)
def bootstrap(request: Request, response: Response):
    device = request.cookies.get(DEVICE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", device):
        device = secrets.token_urlsafe(32)
    response.set_cookie(
        DEVICE,
        device,
        path="/api",
        max_age=settings.RETENTION,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    raw = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", raw):
        raw = secrets.token_urlsafe(32)
    response.set_cookie(
        COOKIE,
        raw,
        max_age=settings.RETENTION,
        path=API,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    with Session(store.engine) as db:
        history = store.history(db, digest(raw))
    return {
        "history": history,
        "cloud": settings.CLOUD,
        "models": [m.public() for m in providers.catalog().values()],
        "model": settings.MODEL if settings.CLOUD else "",
        "triage": settings.TRIAGE_WEB,
    }


@app.post(
    API + "/models/discover",
    response_model=contracts.Discovery,
    openapi_extra=contracts.metadata(write=True),
)
def discover(owner: Owner):
    count = providers.discover()
    return {"models": [m.public() for m in providers.catalog().values()], "detected": count}


@app.get(
    API + "/library/{key}/{asset}",
    response_class=FileResponse,
    openapi_extra=contracts.metadata(),
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ["image/png", "video/webm"]
            }
        },
        206: {"description": "视频分段"},
    },
)
def library(key: str, asset: Literal["image", "video"], owner: Owner):
    topic = next((t for t in knowledge.available()[1] if t.base() == key), None)
    if not topic or not knowledge.path(topic, asset):
        raise HTTPException(404, "该资料已下架。")
    return FileResponse(
        knowledge.path(topic, asset),
        media_type="image/png" if asset == "image" else "video/webm",
    )


class Turn(BaseModel):
    model_id: str | None = Field(default=None, max_length=32)
    frames: list[str] = Field(default_factory=list, max_length=4, repr=False, exclude=True)
    web: bool = Field(default=False, strict=True)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=3000)
    version: int = Field(ge=0)
    request_id: UUID
    sources: list[Literal["voice", "report", "text", "image", "video"]] = Field(
        min_length=1, max_length=4
    )
    consent: Literal[True]
    cloud: bool = Field(default=False, strict=True)


@app.get(API + "/chats/{sid}", response_model=contracts.Conversation, openapi_extra=contracts.metadata())
def read(sid: UUID, owner: Owner):
    with Session(store.engine) as db:
        return store.get(db, owner, sid).public()


@app.delete(
    API + "/chats/{sid}", response_model=contracts.Deleted, openapi_extra=contracts.metadata(write=True)
)
def remove(sid: UUID, owner: Owner):
    with Session(store.engine) as db:
        chat = store.get(db, owner, sid)
        audit(db, chat, "delete")
        db.delete(chat)
        db.commit()
        return {"deleted": True}


@app.post(
    API + "/chats/{sid}/turns",
    response_model=contracts.Conversation,
    responses={
        200: {
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                    "example": streaming.frame("status", "正在分析"),
                }
            }
        }
    },
    openapi_extra=contracts.metadata(write=True, turn=True),
)
def send(sid: UUID, body: Turn, owner: Owner, request: Request):
    visual = {"image", "video"}.intersection(body.sources)
    if (
        bool(visual) != bool(body.frames)
        or len(visual) > 1
        or ("image" in visual and len(body.frames) != 1)
        or ("video" in visual and len(body.frames) != 4)
        or len(set(body.sources)) != len(body.sources)
    ):
        raise HTTPException(422, "附件与画面数量不一致，请重新选择。")
    if visual and request.headers.get("x-visual-consent") != "1":
        raise HTTPException(403, "请核对并授权本次图片或视频画面。")
    if body.web and request.headers.get("x-search-consent") != "1":
        raise HTTPException(403, "请确认联网检索授权。")
    urgent = consult.emergency(body.text)
    if gov.PII.search(body.text):
        gov.incident("pii")
        body.text = gov.PII.sub("[已隐藏]", body.text)
    if not urgent:
        gov.guard(body.text)
        if body.frames:
            gov.allow("visual")
        if body.web:
            gov.allow("search")
    provider = None if urgent else providers.choose(body)
    if provider:
        body.model_id = provider.id
    if visual and not urgent and (not provider or not provider.vision):
        raise HTTPException(422, "当前模型不支持图像，请切换视觉模型。")
    media_digest = sha256("".join(body.frames).encode()).hexdigest() if visual else None
    live = "text/event-stream" in request.headers.get("accept", "").lower()
    with Session(store.engine, expire_on_commit=False) as db:
        chat = db.get(Chat, str(sid))
        if chat is None and not body.version:
            chat = Chat(id=str(sid), turns=[], owner=owner)
        else:
            chat = store.get(db, owner, sid)
            for turn in chat.turns:
                if turn["request_id"] == str(body.request_id):
                    if (
                        turn["text"] != body.text
                        or turn["cloud"] != body.cloud
                        or turn["sources"] != body.sources
                        or turn.get("model_id") != body.model_id
                        or turn.get("web", False) != body.web
                        or turn.get("media_digest") != media_digest
                    ):
                        raise HTTPException(409, "请勿复用请求号。")
                    return stream_turn(chat, body, replay=True) if live else chat.public()
            if body.version != chat.version or chat.turns[-1]["urgent"]:
                raise HTTPException(409, "请刷新记录，或重新发起问诊。")
            if len(chat.turns) >= 30:
                raise HTTPException(409, "本次已达 30 轮，请发起新问诊。")
            db.expunge(chat)
    # No database connection is held while the model runs.
    # A short follow-up may only reuse a topic within the same authorization scope.
    previous = chat.turns[-1:]
    if previous and (
        previous[0].get("model_id") != body.model_id or (body.web and not previous[0].get("web"))
    ):
        previous = []
    started = time.monotonic()
    selection = None if urgent else knowledge.rank(body.text, previous)
    rt.timing("retrieval", started)
    if not visual and "report" not in body.sources and routing.only_navigation(body.text):
        provider = None
    call = cloud.Call(
        body.text, provider, [] if urgent else media.visual_frames(body.frames), selection, urgent
    )
    if live:
        return stream_turn(chat, body, call=call, media_digest=media_digest)
    # Keep optional I/O off the patient request pool. A queued search can be cancelled.
    lookup = (
        app.state.search_pool.submit(knowledge.optional_links, selection)
        if not urgent and selection and body.web
        else None
    )
    try:
        result = consult.respond(chat.turns, body, call)
        if not result["urgent"]:
            if lookup is None:
                result["resource"] = knowledge.links(selection, False)
            else:
                try:
                    result["resource"] = lookup.result(timeout=knowledge.search_budget(provider))
                except TimeoutError:
                    result["resource"] = knowledge.unavailable(selection, "search_late")
    finally:
        if lookup is not None:
            lookup.cancel()
    return finish(chat, body, result, call, media_digest)


def stream_turn(chat, body, replay=False, call=None, media_digest=None):
    async def events():
        try:
            if replay:
                saved = chat.public()
            else:
                yield streaming.frame("status", "正在整理描述…")
                result = None
                async with aclosing(
                    streaming.with_heartbeats(
                        streaming.generate(chat.turns, body, call, app.state.search_pool)
                    )
                ) as updates:
                    async for name, data in updates:
                        if name == "result":
                            result = data
                            break
                        yield streaming.frame(name, data)
                if not result:
                    raise ValueError("no answer")
                saved = await run_in_threadpool(finish, chat, body, result, call, media_digest)
            conversation = contracts.Conversation.model_validate(saved)
            yield streaming.frame("done", conversation.model_dump(mode="json"))
        except (IntegrityError, StaleDataError):
            yield streaming.frame("error", "问诊已更新，请从问诊记录重新打开。")
        except Exception as exc:  # noqa: BLE001 - the stream has already sent its headers
            logging.getLogger(__name__).warning("stream.failed type=%s", type(exc).__name__)
            yield streaming.frame("error", "本轮未能确认，请检查问诊记录或重试。")

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Vary": "Accept"},
    )


def finish(chat, body, result, call, media_digest):
    with Session(store.engine, expire_on_commit=False) as db:
        db.add(chat)
        chat.updated = int(time.time())
        if chat.handoff:
            chat.turns = [*chat.turns[:-1], {**chat.turns[-1], "saved_handoff": chat.handoff}]
        chat.handoff = None
        chat.turns = [
            *chat.turns,
            {
                **body.model_dump(mode="json", exclude={"version", "consent"}),
                **result,
                "model": call.provider.name if call.provider else None,
                "media_digest": media_digest,
                "time": chat.updated,
            },
        ]
        audit(db, chat, "consent-v1:" + ("cloud:" if body.cloud else "local:") + result["engine"])
        if body.frames:
            audit(db, chat, "consent-visual-v1")
        if body.web:
            audit(db, chat, "consent-search-v1")
        db.commit()
        return chat.public()


@app.post(
    API + "/media/{kind}",
    response_model=contracts.Recognition,
    openapi_extra=contracts.metadata(write=True, media=True),
)
async def parse_media(request: Request, kind: Literal["voice", "report"], owner: Owner):
    if request.headers.get("x-media-consent") != "1":
        raise HTTPException(403, "请先同意本地识别。")
    types = {"voice": ("audio/pcm",), "report": ("image/png", "image/jpeg")}
    if request.headers.get("content-type") not in types[kind]:
        raise HTTPException(415, "不支持该文件类型。")
    return await run_in_threadpool(media.recognize, kind, await request.body())


class Transfer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1000)
    version: int
    share_consent: Literal[True]


class GuidePick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    share_consent: Literal[True]
    symptom_id: str = Field(min_length=1, max_length=64)
    answer: Literal["yes", "no", "unknown"]


def load_chat(sid, owner):
    with Session(store.engine) as db:
        chat = store.get(db, owner, sid)
        if chat.turns[-1]["urgent"]:
            raise HTTPException(409, consult.URGENT_TEXT)
        db.expunge(chat)
        return chat


def request_triage(text, answers, key=None, device=None):
    gov.guard(text, "智慧导诊")
    data = {"text": text, "hospital_type": "general"}
    if answers:
        data["answers"] = [{"symptom_id": a["symptom_id"], "answer": a["answer"]} for a in answers]
    try:
        result = rt.request(
            "guide",
            app.state.guide.post,
            settings.TRIAGE + "/api/triage/" + ("handoffs" if key else "guide"),
            idempotent=True,
            json=data,
            headers={"Idempotency-Key": key, "X-Guide-Owner": device} if key else {},
            timeout=httpx.Timeout(3, connect=1, pool=1),
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            raise HTTPException(409, "导诊信息已变化，请重新核对描述。如有紧急情况请立即拨打 120。")
        raise HTTPException(502, "导诊服务暂时不可用，请稍后再试。") from None
    except httpx.HTTPError:
        raise HTTPException(502, "导诊服务暂时无法连接，已保留问诊。可以重试或继续提问。") from None
    try:
        if not key:
            return contracts.Preview.model_validate(result.json())
        session_id = result.json()["session_id"]
        if not re.fullmatch("[a-f0-9]{16}", session_id):
            raise ValueError()
        return session_id
    except (httpx.HTTPError, TypeError, KeyError, ValueError):
        raise HTTPException(502, "导诊服务暂时无法连接，已保留问诊。可以重试或继续提问。") from None


def save_guide(chat, last, action):
    with Session(store.engine, expire_on_commit=False) as db:
        chat.turns = [*chat.turns[:-1], last]
        chat.updated = int(time.time())
        db.add(chat)
        audit(db, chat, action)
        db.commit()
        return chat.public()


def preview(chat, version, text, answers):
    if chat.handoff or chat.version != version:
        raise HTTPException(409, "请从问诊记录重新打开，核对最新内容。")
    last = chat.turns[-1]
    result = None if consult.emergency(text) else request_triage(text, answers)
    if not result or result.emergency:
        return save_guide(
            chat, {**last, **consult.urgent(), "resource": None, "guide": None}, "guide-safety"
        )
    guide = contracts.Guide(**result.model_dump(), text=text, answers=answers)
    return save_guide(chat, {**last, "guide": guide.model_dump()}, "consent-guide-v1")


@app.post(
    API + "/chats/{sid}/guide",
    response_model=contracts.Conversation,
    openapi_extra=contracts.metadata(write=True),
)
def start_guide(sid: UUID, body: Transfer, owner: Owner):
    return preview(load_chat(sid, owner), body.version, body.text, [])


@app.post(
    API + "/chats/{sid}/guide/answer",
    response_model=contracts.Conversation,
    openapi_extra=contracts.metadata(write=True),
)
def answer_guide(sid: UUID, body: GuidePick, owner: Owner):
    chat = load_chat(sid, owner)
    guide = chat.turns[-1].get("guide") or {}
    question = guide.get("question")
    if not question or question["symptom_id"] != body.symptom_id or len(guide["answers"]) >= 2:
        raise HTTPException(409, "追问已更新，请重新核对描述。")
    pick = {"symptom_id": body.symptom_id, "answer": body.answer, "question": question["text"]}
    return preview(chat, body.version, guide["text"], [*guide["answers"], pick])


@app.post(
    API + "/chats/{sid}/triage",
    response_model=contracts.Conversation,
    openapi_extra=contracts.metadata(write=True),
)
def transfer(sid: UUID, body: Transfer, owner: Owner, request: Request):
    chat = load_chat(sid, owner)
    last = chat.turns[-1]
    guide = last.get("guide") or {}
    if consult.emergency(body.text):
        raise HTTPException(409, consult.URGENT_TEXT)
    if guide.get("text", body.text) != body.text or last.get(
        "handoff_digest", digest(body.text)
    ) != digest(body.text):
        raise HTTPException(409, "请重新核对选科描述。")
    if chat.handoff:
        return chat.public()
    if chat.version != body.version:
        raise HTTPException(409, "请重新核对最新问诊内容。")
    key = digest(f"{owner}:{sid}:{chat.version}")
    chat.handoff = request_triage(body.text, guide.get("answers"), key, guide_owner(request))
    return save_guide(chat, {**last, "handoff_digest": digest(body.text)}, "consent-triage-v2")


class SyncGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    share_consent: Literal[True]


@app.post(
    API + "/chats/{sid}/guide/sync",
    response_model=contracts.Conversation,
    openapi_extra=contracts.metadata(write=True),
)
def sync_guide(sid: UUID, body: SyncGuide, owner: Owner, request: Request):
    chat = load_chat(sid, owner)
    last = chat.turns[-1]
    if not chat.handoff or not last.get("guide") or chat.version != body.version:
        raise HTTPException(409, "请从问诊记录重新打开最新的导诊卡片。")
    try:
        response = rt.request(
            "guide",
            app.state.guide.get,
            settings.TRIAGE + f"/api/triage/handoffs/{chat.handoff}/status",
            idempotent=True,
            headers={"X-Guide-Owner": guide_owner(request)},
            timeout=httpx.Timeout(3, connect=1, pool=1),
        )
        response.raise_for_status()
        status = contracts.GuideUpdate.model_validate(response.json())
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "暂时无法更新科室，已保留上一次结果。") from None
    if status.emergency:
        chat.handoff = None
        return save_guide(
            chat, {**last, **consult.urgent(), "resource": None, "guide": None}, "guide-safety"
        )
    guide = {
        **last["guide"],
        "department": status.department,
        "synced_at": int(time.time()),
        "signals": [],
        "question": None,
    }
    return save_guide(chat, {**last, "guide": guide}, "consent-guide-sync-v1")


dist = settings.ROOT / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="web")
