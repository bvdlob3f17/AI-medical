"""Local-first administrative API. Session credential is separate from patient cookies."""

import io
import json
import re
import secrets
import subprocess
import tempfile
import time
from collections import deque
from pathlib import Path
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import consult, knowledge, providers, settings, store, studio
from . import governance as g

router = APIRouter(prefix="/api/maas", tags=["MaaS"])
COOKIE = "zhiwen_ops"
failures = deque()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Strict):
    token: str = Field(min_length=1, max_length=160)


def dbsession():
    with Session(store.engine, expire_on_commit=False) as db:
        yield db


DB = Depends(dbsession)


def auth(request: Request, db: Session = DB):
    k = store.digest(request.cookies.get(COOKIE, ""))
    who = g._sessions.get(k)
    if who and who["until"] > g.now():
        if who["id"] == "root":
            if secrets.compare_digest(
                who["digest"], store.digest((g.home() / "admin.key").read_text().strip())
            ):
                return who
        else:
            r = db.get(g.Record, who["id"])
            if r and r.body["active"] and r.body["until"] > g.now():
                return who
    raise HTTPException(401, "请使用管理凭证登录")


USER = Depends(auth)


def require(user, *roles):
    if user["role"] not in ("admin", *roles):
        raise HTTPException(403, "当前角色无此权限")


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = DB):
    with g.LOCK:
        while failures and failures[0] < time.monotonic() - 60:
            failures.popleft()
        if len(failures) >= 10:
            raise HTTPException(429, "登录尝试过多，请稍后再试")
        digest = store.digest(body.token)
        if secrets.compare_digest(digest, store.digest((g.home() / "admin.key").read_text().strip())):
            actor = {"id": "root", "name": "管理员", "role": "admin"}
        else:
            account = next(
                (
                    r
                    for r in g.rows(db, "account")
                    if secrets.compare_digest(r.body["digest"], digest)
                    and r.body["active"]
                    and r.body["until"] > g.now()
                ),
                None,
            )
            if not account:
                failures.append(time.monotonic())
                g.put(
                    db,
                    "incident",
                    {"agent": "管理台", "rule": "login", "state": "open", "time": g.now()},
                )
                db.commit()
                raise HTTPException(401, "凭证无效或已过期")
            actor = {"id": account.id, "name": account.body["name"], "role": account.body["role"]}
        drop_session(request, response)
        raw = secrets.token_urlsafe(36)
        if actor["id"] == "root":
            # The two same-host apps use distinct HttpOnly cookies with disjoint paths.
            # The sibling receives only a one-way digest via the local ticket directory.
            ticket = secrets.token_urlsafe(32)
            (g.home() / ("ops-" + store.digest(ticket) + ".ticket")).write_text(
                str(g.now() + 28800), encoding="ascii"
            )
            response.set_cookie(
                "zhiwen_guide_ops",
                ticket,
                path="/api/admin",
                httponly=True,
                samesite="strict",
                max_age=28800,
                secure=request.url.scheme == "https",
            )
        response.set_cookie(
            COOKIE,
            raw,
            httponly=True,
            samesite="strict",
            path="/api/maas",
            max_age=28800,
            secure=request.url.scheme == "https",
        )
        g._sessions[store.digest(raw)] = {
            **actor,
            "until": g.now() + 28800,
            "digest": digest,
            "ticket": store.digest(ticket) if actor["id"] == "root" else "",
        }
        for k, v in list(g._sessions.items()):
            if v["until"] <= g.now():
                remove_session(k)
        g.log(db, actor, "登录")
        db.commit()
        return actor


def remove_session(key):
    prior = g._sessions.pop(key, None)
    if prior and prior.get("ticket"):
        (g.home() / ("ops-" + prior["ticket"] + ".ticket")).unlink(missing_ok=True)


def drop_session(request, response):
    remove_session(store.digest(request.cookies.get(COOKIE, "")))
    response.delete_cookie(COOKIE, path="/api/maas")
    response.delete_cookie("zhiwen_guide_ops", path="/api/admin")


@router.post("/logout")
def logout(request: Request, response: Response):
    with g.LOCK:
        drop_session(request, response)
    return {"ok": True}


class Account(Strict):
    name: str = Field(pattern=r"^[\w -]{2,30}$")
    role: Literal["editor", "reviewer", "operator", "auditor"]
    days: int = Field(ge=1, le=90)


@router.post("/accounts")
def issue(body: Account, user=USER, db: Session = DB):
    require(user)
    if body.name == "管理员" or any(
        r.body["name"] == body.name and r.body["active"] for r in g.rows(db, "account")
    ):
        raise HTTPException(409, "名称已存在")
    raw = secrets.token_urlsafe(32)
    a = g.put(
        db,
        "account",
        {
            "name": body.name,
            "role": body.role,
            "digest": store.digest(raw),
            "active": True,
            "until": g.now() + 86400 * body.days,
        },
    )
    g.log(db, user, "创建凭证", a.id)
    db.commit()
    return {"token": raw}


@router.delete("/accounts/{key}")
def revoke(key: str, user=USER, db: Session = DB):
    require(user)
    r = g.get(db, key, "account")
    g.put(db, "account", {**r.body, "active": False}, key)
    g.log(db, user, "撤销凭证", key)
    db.commit()
    return {"ok": True}


def documents(db):
    overrides = {r.id: r for r in g.rows(db, "document")}
    out = []
    for t in knowledge.load().topics:
        if t.id not in overrides:
            out.append(
                {"id": t.id, "rev": 0, "live": t.model_dump(mode="json"), "draft": None, "history": []}
            )
    for row in overrides.values():
        out.append(row.public())
    return out


@router.get("/state")
def state(user=USER, db: Session = DB):
    with g.LOCK:
        g.imported(db)
    admin = user["role"] == "admin"
    audit = admin or user["role"] == "auditor"
    records = lambda kind, n=None: [r.public() for r in g.rows(db, kind, n)]
    j = records("job", 200)
    for row in j:
        row.pop("cases", None)
    count = lambda typ: db.scalar(select(func.count()).select_from(typ))
    start = g.now() - 7 * 86400
    activity = [0] * 7
    for stamp in db.scalars(
        select(store.Event.created).where(
            store.Event.created > start, store.Event.action.like("consent-v1:%")
        )
    ):
        activity[min((stamp - start) // 86400, 6)] += 1
    return {
        "user": {k: user[k] for k in ("id", "role", "name")},
        "policy": g.get(db, "policy", "policy").public(),
        "documents": documents(db),
        "models": [m.public() for m in providers.inventory().values()],
        "accounts": records("account") if admin else [],
        "datasets": records("dataset"),
        "jobs": j,
        "incidents": records("incident", 200) if audit else [],
        "audit": records("audit", 150) if audit else [],
        "stats": {
            "chats": count(store.Chat),
            "activity": activity,
            "open": db.scalar(
                select(func.count())
                .select_from(g.Record)
                .where(g.Record.kind == "incident", g.Record.body["state"].as_string() == "open")
            ),
        },
        "sft": studio.ready(),
        "services": records("release", 30),
    }


@router.get("/triage")
def triage(user=USER):
    try:
        with httpx.Client(timeout=2, trust_env=False, base_url=settings.TRIAGE) as client:
            counts = client.get("/api/knowledge/meta").raise_for_status().json()["counts"]
            depts = client.get("/api/knowledge/departments").raise_for_status().json()["items"]
            model = client.get("/api/admin/settings/llm").raise_for_status().json()
        return {
            "counts": counts,
            "departments": [i["name"] for i in depts],
            "model": model["model"],
            "mode": model["mode"],
            "url": settings.TRIAGE_WEB + "/#ops",
        }
    except (ValueError, KeyError, TypeError, httpx.HTTPError):
        raise HTTPException(503, "导诊资产暂不可用") from None


class Policy(Strict):
    rev: int
    search: bool
    visual: bool
    cloud: bool
    triage: bool
    maps: bool
    prompt: bool
    pii: bool
    disabled: list[str] = Field(max_length=100)


@router.put("/policy")
def apply(body: Policy, user=USER, db: Session = DB):
    require(user)
    with g.LOCK:
        row = g.get(db, "policy", "policy", body.rev)
        data = body.model_dump(exclude={"rev"})
        if any(not re.fullmatch("[0-9a-f]{24}", item) for item in body.disabled):
            raise HTTPException(422, "模型标识无效")
        for k, v in data.items():
            if row.body[k] != v:
                g.log(db, user, "更新策略 " + k, str(v))
        g.put(db, "policy", {**row.body, **data}, "policy")
        db.commit()
        g.sync()
    return {"ok": True}


class Resolve(Strict):
    state: Literal["review", "closed", "open"]


@router.post("/incidents/{key}")
def resolve(key: str, body: Resolve, user=USER, db: Session = DB):
    require(user, "auditor")
    row = g.get(db, key, "incident")
    g.put(db, "incident", {**row.body, "state": body.state, "handler": user["name"]}, key)
    g.log(db, user, "风险处置 " + body.state, key)
    db.commit()
    return {"ok": True}


@router.post("/discover")
def discover(user=USER):
    require(user, "operator")
    return {"detected": providers.discover()}


@router.post("/assets")
async def upload(request: Request, user=USER):
    require(user, "editor")
    data = await request.body()
    if len(data) > 16777216:
        raise HTTPException(413, "素材不能超过 16 MB")
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(encode, data, request.headers.get("content-type"))


def encode(data, mime):
    try:
        if mime in ("image/png", "image/jpeg", "image/webp"):
            key = uuid4().hex + ".png"
            with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as img:
                if img.width * img.height > 16000000:
                    raise ValueError
                out = ImageOps.exif_transpose(img).convert("RGB")
                out.thumbnail((2048, 2048))
                out.save(g.asset(key), format="PNG")
        elif mime in ("video/mp4", "video/webm"):
            key = uuid4().hex + ".webm"
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "source"
                p.write_bytes(data)
                flags = {
                    "capture_output": True,
                    "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
                }
                src = [
                    "-protocol_whitelist",
                    "file",
                    "-format_whitelist",
                    "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm",
                    "-i",
                    str(p),
                ]
                probe = subprocess.run(
                    ["ffprobe", "-v", "error", *src, "-show_format", "-show_streams", "-of", "json"],
                    timeout=8,
                    check=True,
                    **flags,
                )
                meta = json.loads(probe.stdout)
                video = next(v for v in meta["streams"] if v["codec_type"] == "video")
                if (
                    not 0 < float(meta["format"]["duration"]) <= 120
                    or not 0 < video["width"] * video["height"] <= 9000000
                ):
                    raise ValueError
                subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-nostdin",
                        *src,
                        "-map_metadata",
                        "-1",
                        "-t",
                        "120",
                        "-vf",
                        "scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2",
                        "-c:v",
                        "libvpx-vp9",
                        "-threads",
                        "3",
                        "-row-mt",
                        "1",
                        "-deadline",
                        "realtime",
                        "-cpu-used",
                        "5",
                        "-c:a",
                        "libopus",
                        str(g.asset(key)),
                    ],
                    timeout=180,
                    check=True,
                    **flags,
                )
        else:
            raise ValueError
        return {"key": key}
    except (
        OSError,
        KeyError,
        ValueError,
        StopIteration,
        Image.DecompressionBombError,
        subprocess.SubprocessError,
    ):
        raise HTTPException(422, "请检查文件格式与尺寸。视频限 120 秒，需安装 FFmpeg。") from None


@router.get("/assets/{key}")
def preview(key: str, user=USER):
    if re.fullmatch(r"[a-f0-9]{32}\.(?:png|webm)", key):
        file = g.asset(key)
    elif re.fullmatch(r"[a-z0-9_-]{1,40}-v\d+\.(?:png|webm)", key):
        file = knowledge.ROOT / key
    else:
        raise HTTPException(404)
    if not file.is_file():
        raise HTTPException(404)
    return FileResponse(file)


class Draft(Strict):
    rev: int
    topic: knowledge.Topic


def validate_topic(t):
    if not knowledge.active(t):
        raise HTTPException(422, "复审日期已过或素材不存在")
    fields = [t.source, t.title, *t.actions, *t.relevant, *t.terms, *[x for s in t.steps for x in s]]
    if (
        len(fields) > 90
        or any(not x.strip() or len(x) > 200 for x in fields)
        or len(t.url) > 500
        or not re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}/[^\s]*", t.url)
    ):
        raise HTTPException(422, "请核对来源、关键词、三段正文和 HTTPS 链接")
    text = "\n".join(fields)
    g.guard(text, "知识入库", True)
    if consult.UNSAFE.search(text):
        raise HTTPException(422, "内容命中医疗输出限制，请复核")


@router.post("/documents")
def draft(body: Draft, user=USER, db: Session = DB):
    require(user, "editor")
    t = body.topic
    if t.id in ("policy", "none") or len(t.id) == 32:
        raise HTTPException(422, "请更换知识 ID")
    doc = next((x for x in documents(db) if x["id"] == t.id), {"rev": 0, "live": None, "history": []})
    if body.rev != doc["rev"]:
        raise HTTPException(409, "文档版本已变更")
    t.revision = (doc["live"] or {}).get("revision", 0) + 1
    t.enabled = True
    for kind, ext in (("image", ".png"), ("video", ".webm")):
        if getattr(t, kind) is None:
            old = doc["live"]
            setattr(t, kind, knowledge.Topic.model_validate(old).base() + ext if old else "")
    validate_topic(t)
    g.put(
        db,
        "document",
        {
            "live": doc["live"],
            "draft": t.model_dump(mode="json"),
            "history": doc["history"],
            "editor": user["name"],
        },
        t.id,
    )
    g.log(db, user, "保存知识草稿", t.id)
    db.commit()
    return {"ok": True}


class Publish(Strict):
    action: Literal["publish", "withdraw", "restore", "discard"]
    rev: int
    version: int = 0


@router.post("/documents/{key}")
def change(key: str, body: Publish, user=USER, db: Session = DB):
    require(user, "reviewer")
    with g.LOCK:
        doc = next((x for x in documents(db) if x["id"] == key), None)
        if not doc or doc["rev"] != body.rev:
            raise HTTPException(409, "文档已更新，请刷新")
        old, draft, history = doc["live"], doc["draft"], doc["history"]
        if body.action == "discard":
            draft = None
        elif body.action == "withdraw" and old:
            old = {**old, "enabled": False}
        elif body.action in ("publish", "restore"):
            source = (
                draft
                if body.action == "publish"
                else next((t for t in history + [old] if t and t["revision"] == body.version), None)
            )
            if not source:
                raise HTTPException(409, "没有可发布的版本")
            new = {**source, "revision": (old or {}).get("revision", 0) + 1, "enabled": True}
            if source.get("image") is None or source.get("video") is None:
                for k, ext in (("image", ".png"), ("video", ".webm")):
                    if source.get(k) is None:
                        new[k] = knowledge.Topic.model_validate(source).base() + ext
            validate_topic(knowledge.Topic.model_validate(new))
            if old:
                history = [old, *history]
            old, draft = new, None
        else:
            raise HTTPException(409, "操作不可用")
        if old or draft:
            g.put(
                db,
                "document",
                {
                    "live": old,
                    "draft": draft,
                    "history": history,
                    "editor": doc.get("editor"),
                    "reviewer": user["name"],
                },
                key,
            )
        else:
            db.delete(g.get(db, key, "document"))
        g.log(db, user, "知识 " + body.action, key)
        db.commit()
        g.sync()
    return {"ok": True}


class Search(Strict):
    query: str = Field(min_length=1, max_length=500)
    web: bool = False


@router.post("/search")
def search(body: Search, user=USER):
    g.guard(body.query, "检索测试", True)
    if body.web:
        g.allow("search")
    if consult.emergency(body.query):
        return {"item": None}
    return {"item": knowledge.present(knowledge.links(knowledge.rank(body.query, []), body.web))}


class Dataset(Strict):
    name: str = Field(min_length=2, max_length=50)
    rows: list[tuple[str, str]] = Field(min_length=1, max_length=500)
    synthetic: Literal[True]
    augment: bool = False


@router.post("/datasets")
def dataset(body: Dataset, user=USER, db: Session = DB):
    require(user, "operator", "editor")
    data = {}
    removed = 0
    for q, a in body.rows:
        if not q or not a or max(len(q), len(a)) > 500:
            raise HTTPException(422, "每行需要输入和目标，单项最多 500 字")
        g.guard(q + "\n" + a, "数据清洗", True)
        if consult.UNSAFE.search(a):
            raise HTTPException(422, "目标文本需复核医疗安全")
        key = studio.normalize(q)
        if key in data:
            if data[key][1] != a:
                raise HTTPException(409, "同一问题的目标存在冲突")
            removed += 1
        data[key] = [q, a]
    added = 0
    if body.augment:
        for q, a in list(data.values()):
            new = "请问" + q
            if len(new) <= 500 and studio.normalize(new) not in data:
                data[studio.normalize(new)] = [new, a]
                added += 1
    series = [r.body["version"] for r in g.rows(db, "dataset") if r.body["name"] == body.name]
    row = g.put(
        db,
        "dataset",
        {
            "name": body.name,
            "rows": list(data.values()),
            "count": len(data),
            "removed": removed,
            "added": added,
            "version": max(series, default=0) + 1,
            "author": user["name"],
            "archived": False,
        },
    )
    g.log(db, user, "创建数据集", row.id)
    db.commit()
    return row.public()


@router.get("/datasets/{key}")
def view(key: str, user=USER, db: Session = DB):
    row = g.get(db, key, "dataset")
    return {**row.public(), "rows": row.body["rows"]}


@router.delete("/datasets/{key}")
def archive(key: str, user=USER, db: Session = DB):
    require(user, "operator", "editor")
    row = g.get(db, key, "dataset")
    g.put(db, "dataset", {**row.body, "archived": True}, key)
    g.log(db, user, "归档数据集", key)
    db.commit()
    return {"ok": True}


class Job(Strict):
    name: str = Field(min_length=2, max_length=60)
    task: Literal["train", "eval", "batch"]
    dataset: str
    model: str
    lr: float = Field(default=1, ge=1e-10, le=10)
    mode: Literal["pretrain", "sft", "grpo"] = "sft"
    method: Literal["lora", "merge", "full"] = "lora"
    validation: str = ""
    note: str = Field(default="", max_length=300)
    context: int = Field(default=384, ge=128, le=2048)
    batchSize: int = Field(default=1, ge=1, le=16)
    accumulation: int = Field(default=1, ge=1, le=64)
    saveEvery: int = Field(default=0, ge=0, le=250)
    warmup: float = Field(default=0, ge=0, le=1)
    dropout: float = Field(default=0.05, ge=0, le=0.9)
    alpha: int = Field(default=16, ge=1, le=128)
    reward: Literal["exact", "similar", "format", "contains"] = "similar"
    groupSize: int = Field(default=4, ge=2, le=8)
    rank: Literal[4, 8, 16] = 8
    epochs: int = Field(default=80, ge=1, le=500)
    external: bool = False


def check_model(db, model, external):
    if model == "rules":
        return
    if len(model) == 32:
        j = g.get(db, model, "job")
        if j.body["task"] != "train" or j.body["status"] != "done":
            raise HTTPException(409, "训练尚未完成")
        return
    from . import gateway

    provider = gateway.available(model)
    if provider["protocol"] in ("embedding", "rerank"):
        raise HTTPException(422, "该模型不支持对话")
    if not provider["local"] and not external:
        raise HTTPException(403, "使用外部推理服务需要单独确认")


@router.post("/jobs")
def submit(body: Job, user=USER, db: Session = DB):
    require(user, "operator")
    ds = g.get(db, body.dataset, "dataset").body
    if ds["archived"]:
        raise HTTPException(409, "数据集已归档")
    if body.task == "train":
        if body.validation:
            v = g.get(db, body.validation, "dataset").body
            if (
                v["archived"]
                or body.mode == "grpo"
                or {studio.normalize(q).removeprefix("请问") for q, _ in v["rows"]}
                & {studio.normalize(q).removeprefix("请问") for q, _ in ds["rows"]}
            ):
                raise HTTPException(409, "请使用独立、有效的验证集，RL 使用训练后评测")
        if body.model not in ("router", "lora") or ds["count"] < 2:
            raise HTTPException(422, "请选择训练方案并准备至少两条样本")
        if body.model == "lora" and (
            not studio.ready() or body.lr > 0.005 or body.epochs * ds["count"] > 250
        ):
            raise HTTPException(422, "请检查 LoRA 环境。学习率不超过 0.005，单次限 250 步。")
    else:
        check_model(db, body.model, body.external)
        if body.model != "rules" and ds["count"] > 100:
            raise HTTPException(422, "推理每批最多 100 条")
        if body.task == "eval" and len(body.model) == 32:
            origin = g.get(db, body.model, "job").body["dataset"]

            def keys(rows):
                return {studio.normalize(q).removeprefix("请问") for q, _ in rows}

            if keys(g.get(db, origin, "dataset").body["rows"]) & keys(ds["rows"]):
                raise HTTPException(409, "测评输入与训练数据重叠，请使用独立测试集")
    with g.LOCK:
        if sum(j.body["status"] in ("queued", "running") for j in g.rows(db, "job")) >= 10:
            raise HTTPException(429, "队列已满，请稍后再试")
        row = g.put(
            db,
            "job",
            {
                **body.model_dump(),
                "version": (
                    db.get(g.Record, body.model).body.get("version", 0)
                    if len(body.model) == 24 and db.get(g.Record, body.model)
                    else 0
                ),
                "status": "queued",
                "progress": 0,
                "author": user["name"],
                "count": ds["count"],
                "created": g.now(),
            },
        )
        g.log(db, user, "提交 " + body.task, row.id)
        db.commit()
        studio.POOL.submit(studio.run, store.engine, row.id)
        return row.public()


@router.get("/jobs/{key}")
def result(key: str, user=USER, db: Session = DB):
    return g.get(db, key, "job").public()


@router.delete("/jobs/{key}")
def cancel(key: str, user=USER, db: Session = DB):
    require(user, "operator")
    with g.LOCK:
        j = g.get(db, key, "job")
        if j.body["status"] not in ("queued", "running"):
            raise HTTPException(409, "任务已结束")
        g.put(db, "job", {**j.body, "status": "cancelled"}, key)
        g.log(db, user, "终止任务", key)
        db.commit()
    return {"ok": True}


class Deployment(Strict):
    evaluation: str
    rev: int


@router.post("/deploy")
def deploy(body: Deployment, user=USER, db: Session = DB):
    require(user)
    with g.LOCK:
        cfg = g.get(db, "policy", "policy", body.rev)
        model = ""
        if body.evaluation:
            job = g.get(db, body.evaluation, "job").body
            if (
                job["status"] != "done"
                or job["task"] != "eval"
                or job["model"] == "rules"
                or job["accuracy"] < 0.8
                or job["risk"]
                or job["count"] < 5
            ):
                raise HTTPException(409, "发布要求独立评测至少 5 条、命中率 ≥ 80%、输出风险为零")
            model = job["model"]
            check_model(db, model, True)
        selector = (
            model if len(model) == 32 and g.get(db, model, "job").body["model"] == "router" else ""
        )
        g.put(db, "policy", {**cfg.body, "service": selector, "endpoint": model}, "policy")
        row = g.put(
            db, "release", {"model": model, "evaluation": body.evaluation, "operator": user["name"]}
        )
        g.log(db, user, "部署推理服务" if model else "停用推理服务", row.id)
        db.commit()
        g.sync()
        return row.public()


class Infer(Strict):
    text: str = Field(min_length=1, max_length=500)
    model: str = ""
    external: bool = False


@router.post("/infer")
def infer(body: Infer, user=USER, db: Session = DB):
    require(user, "operator")
    model = body.model or g.policy().get("endpoint")
    if not model:
        raise HTTPException(409, "尚未部署推理服务")
    check_model(db, model, body.external)
    g.guard(body.text, "推理服务", True)
    g.log(db, user, "推理调用", model)
    db.commit()
    try:
        case = studio.evaluate(model, [(body.text, "_")], body.external, lambda *_: None)
        row = case["cases"][0]
        return {
            "model": model,
            "answer": row["answer"],
            "score": row["score"],
            "risk": row["risk"],
            "latency": case["latency"],
        }
    except (OSError, httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(502, "推理失败，请检查部署或模型连接") from None
