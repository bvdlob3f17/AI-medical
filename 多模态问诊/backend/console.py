"""Operator actions and release gates. All writes go through authenticated, audited endpoints."""

import csv
import io
import json
import re
import secrets
import zipfile
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import Field, FiniteFloat
from sqlalchemy.orm import Session

from . import gateway as w
from . import governance as g
from . import store, studio
from .gateway import fail
from .maas import DB, USER, Strict, require

router = APIRouter(tags=["MaaS console"])


def save(db, user, action, row):
    g.log(db, user, action, row.id)
    result = row.public()
    db.commit()
    return result


def weights(name):
    root = g.home() / "weights"
    folder = root / name
    if (
        not re.fullmatch(r"[\w-]{1,80}", name)
        or folder.resolve().parent != root.resolve()
        or not folder.is_dir()
    ):
        fail(422, "请选择已导入的权重目录")
    for p in folder.iterdir():
        if (
            p.is_symlink()
            or p.is_dir()
            or p.suffix.lower() in (".py", ".bin", ".pt", ".pth", ".pkl", ".so", ".dll")
        ):
            fail(422, "拒绝链接、子目录、代码或 pickle 权重")
    if (
        not (folder / "model.safetensors").is_file()
        or not (folder / "config.json").is_file()
        or not (folder / "tokenizer.json").is_file()
    ):
        fail(422, "需要单文件 safetensors、配置和分词器")
    return folder


def clear(db, k):
    if w.service(k, db)["targets"]:
        g.put(db, "route", {"model": k, "targets": []}, "svc_" + k)


def published(db, model):
    return w.service(model, db)["targets"]


@router.get("/api/maas/console")
def console(user=USER, db: Session = DB):
    admin = user["role"] == "admin"
    ops = admin or user["role"] == "operator"

    def items(kind):
        return [x.public() for x in g.rows(db, kind)]

    directory = g.home() / "weights"
    directory.mkdir(exist_ok=True)
    models = items("provider")
    for m in models:
        if not admin:
            m.pop("endpoint", None)
    return {
        "providers": models,
        "keys": items("apikey") if admin else [],
        "routes": items("route"),
        "releases": items("rollout")[:100],
        "runtime": w.rt.stats() if ops or user["role"] == "auditor" else {},
        "summary": w.summary(db, w.month()) if ops or user["role"] == "auditor" else {},
        "usage": w.ledger_rows(db, w.month()) if ops or user["role"] == "auditor" else [],
        "billing": w.price(db) if ops else w.DEFAULT,
        "prompts": items("template") if ops else [],
        "batches": [b for b in items("batch") if b["owner"] == "ops:" + user["id"]] if ops else [],
        "folders": [p.name for p in directory.iterdir() if p.is_dir() and not p.is_symlink()]
        if admin
        else [],
        "directory": str(directory) if admin else "",
        "logs": items("probe")[:50] if admin else [],
    }


class Connector(Strict):
    name: str = Field(pattern=r"^[\w./:-]{1,96}$")
    protocol: Literal["chat", "responses", "messages", "embedding", "rerank", "weights"] = "chat"
    endpoint: str = Field(default="", max_length=500)
    token: str = Field(default="", max_length=4096)
    vision: bool = False
    bundle: str = ""
    id: str = ""
    rev: int = 0


@router.post("/api/maas/providers")
def register(body: Connector, user=USER, db: Session = DB):
    require(user)
    old = g.get(db, body.id, "provider", body.rev).body if body.id else {}
    data = body.model_dump(exclude={"id", "rev", "token"})
    if body.protocol == "weights":
        weights(body.bundle)
        data.update(local=True, endpoint="", host="本机权重", vision=False)
    else:
        url = body.endpoint.strip().rstrip("/")
        suffix = w.SUFFIX[body.protocol]
        if not url.endswith(suffix):
            url += suffix
        w.destination(url)
        data.update(endpoint=url, local=w.local(url), host=urlsplit(url).netloc)
        if body.token:
            if not body.token.isascii() or any(ord(i) <= 32 for i in body.token):
                fail(422, "凭证格式无效")
            data["secret"] = w.crypt().encrypt(body.token.encode()).decode()
        elif old.get("secret"):
            if old["endpoint"] != url or old["protocol"] != body.protocol:
                fail(422, "更换地址或协议时请重新输入凭证")
            data["secret"] = old["secret"]
    data.update(
        enabled=False,
        verified=False,
        protected=bool(data.get("secret")),
        version=old.get("version", 0) + 1,
    )
    key = body.id or secrets.token_hex(12)
    clear(db, key)
    result = save(db, user, "保存模型配置", g.put(db, "provider", data, key))
    g.sync()
    return result


class Action(Strict):
    action: Literal["test", "start", "stop", "restart", "delete"]
    rev: int
    external: bool = False


@router.post("/api/maas/providers/{key}")
def operate(key: str, body: Action, user=USER, db: Session = DB):
    require(user)
    row = g.get(db, key, "provider", body.rev)
    data = dict(row.body)
    if body.action == "delete":
        clear(db, key)
        db.delete(row)
        g.log(db, user, "移除模型配置", key)
        db.commit()
        g.sync()
        return {"ok": True}
    if body.action == "stop":
        data.update(enabled=False)
        clear(db, key)
    else:
        if not data["local"] and (not body.external or not g.policy()["cloud"]):
            fail(403, "请启用并确认对外发送测试数据")
        if data["protocol"] == "weights":
            weights(data["bundle"])
        db.commit()
        sample = {"messages": [{"role": "user", "content": "请仅回复：连接成功"}], "max_tokens": 32}
        timer = w.Meter(key, "probe", sample)
        try:
            if data["protocol"] in ("embedding", "rerank"):
                w.vector(data, {"input": "测试", "query": "测试", "documents": ["测试"]})
                timer.finish("ok")
            else:
                "".join(w.tokens(data, sample, timer, False))
            data.update(verified=True, enabled=body.action != "test" or data["enabled"])
            message = "连接成功"
        except HTTPException as e:
            timer.finish("error")
            message = e.detail
            data.update(verified=False, enabled=False)
        db.expire_all()
        g.get(db, key, "provider", body.rev)
        if not data["verified"]:
            clear(db, key)
        data["message"] = message
    g.put(
        db,
        "probe",
        {
            "model": key,
            "action": body.action,
            "message": data.get("message") if body.action != "stop" else "服务已停止",
        },
    )
    result = save(db, user, "模型 " + body.action, g.put(db, "provider", data, key))
    g.sync()
    return result


class Route(Strict):
    model: str = Field(pattern=r"^[0-9a-f]{24,32}$")
    targets: list[Literal["consult", "triage", "api"]]
    evaluation: str = ""
    confirm: bool = False


@router.post("/api/maas/routes")
def release(body: Route, user=USER, db: Session = DB):
    require(user)
    with g.LOCK:
        m = body.model
        if body.targets:
            model = w.available(m)
            if set(body.targets) & {"consult", "triage"}:
                if not body.confirm or model["protocol"] in ("embedding", "rerank"):
                    fail(422, "请确认发布可对话模型")
                job = g.get(db, body.evaluation, "job").body
                if (
                    job["task"] != "eval"
                    or job["model"] != m
                    or job["status"] != "done"
                    or job["risk"]
                    or job["count"] < 5
                    or job["accuracy"] < 0.8
                    or job.get("version", 0) != model.get("version", 0)
                ):
                    fail(409, "需要同版本独立评测，至少 5 条，准确率 ≥80%，风险为零")
        if "triage" in body.targets:
            g.put(db, "channel", {"managed": True}, "triage_channel")
            for row in g.rows(db, "route"):
                if row.body["model"] != m and "triage" in row.body["targets"]:
                    g.put(
                        db,
                        "route",
                        {**row.body, "targets": [i for i in row.body["targets"] if i != "triage"]},
                        row.id,
                    )
        old = w.service(m, db)
        data = body.model_dump()
        g.put(db, "rollout", dict(**data, prior=old, author=user["name"]))
        result = save(db, user, "更新模型发布", g.put(db, "route", data, "svc_" + m))
        g.sync()
        return result


class Key(Strict):
    name: str = Field(min_length=1, max_length=50)
    models: list[str] = Field(min_length=1, max_length=100)
    days: int = Field(default=30, ge=1, le=365)
    rpm: int = Field(default=30, ge=1, le=1000)
    tpm: int = Field(default=100000, ge=1, le=100000000)
    parallel: int = Field(default=2, ge=1, le=16)
    quota: int = Field(default=0, ge=0, le=10**10)


def issue(db, user, data, key=None):
    value = "zw-" + secrets.token_urlsafe(36)
    row = g.put(
        db,
        "apikey",
        dict(data, masked=value[:6] + "••••" + value[-4:], enabled=True, digest=store.digest(value)),
        key or "key_" + uuid4().hex,
    )
    return dict(save(db, user, "签发或轮换 Key", row), value=value)


@router.post("/api/maas/keys")
def create_key(body: Key, user=USER, db: Session = DB):
    require(user)
    for model in body.models:
        w.available(model, "api")
    return issue(db, user, dict(**body.model_dump(), until=g.now() + body.days * 86400))


@router.post("/api/maas/keys/{key}/{action}")
def key_action(key: str, action: Literal["rotate", "revoke"], user=USER, db: Session = DB):
    require(user)
    data = g.get(db, key, "apikey").body
    if not data["enabled"] or data["until"] <= g.now():
        fail(409, "已失效")
    if action == "rotate":
        return issue(db, user, data, key)
    return save(db, user, "吊销 Key", g.put(db, "apikey", dict(data, enabled=False), key))


class Billing(Strict):
    budget: FiniteFloat = Field(ge=0, le=1e9)
    alert: int = Field(ge=1, le=100)
    prices: dict[
        str, tuple[FiniteFloat, FiniteFloat] | tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
    ]


@router.post("/api/maas/billing")
def pricing(body: Billing, user=USER, db: Session = DB):
    require(user)
    if any(
        min(v) < 0 or max(v) > 1e7 or not re.fullmatch("[0-9a-f]{24,32}", k)
        for k, v in body.prices.items()
    ):
        fail(422, "费率或模型标识错误")
    return save(db, user, "修改月度预算与费率", g.put(db, "billing", body.model_dump(), "billing"))


class Prompt(Strict):
    name: str = Field(min_length=1, max_length=60)
    content: str = Field(min_length=1, max_length=5000)
    published: bool = False


@router.post("/api/maas/prompts")
def template(body: Prompt, user=USER, db: Session = DB):
    require(user, "operator")
    g.guard(body.content, "Prompt 工程", True)
    with g.LOCK:
        series = [r for r in g.rows(db, "template") if r.body["name"] == body.name]
        if body.published:
            for row in series:
                if row.body["published"]:
                    g.put(db, "template", dict(row.body, published=False), row.id)
        return save(
            db,
            user,
            "保存提示词版本",
            g.put(
                db, "template", dict(**body.model_dump(), version=len(series) + 1, author=user["name"])
            ),
        )


class Review(Strict):
    index: int = Field(ge=0)
    score: int = Field(ge=1, le=5)
    note: str = Field(max_length=300)


@router.post("/api/maas/review/{key}")
def review(key: str, body: Review, user=USER, db: Session = DB):
    require(user, "operator", "auditor")
    row = g.get(db, key, "job")
    if row.body["task"] != "eval" or body.index >= len(row.body.get("cases", [])):
        fail(422, "缺少评测项")
    g.guard(body.note, "人工复核", True)
    reviews = dict(row.body.get("reviews", {}))
    reviews[str(body.index)] = dict(**body.model_dump(), author=user["name"])
    return save(db, user, "人工评测", g.put(db, "job", dict(row.body, reviews=reviews), key))


def parse_file(name, data):
    ext = name.lower().split(".")[-1]
    if ext in ("docx", "xlsx"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > 32_000_000:
                fail(413, "压缩包展开后过大")
    if ext == "pdf":
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if len(doc) > 100:
                fail(413, "最多 100 页")
            return {"text": "\n".join(page.get_text() for page in doc)}
    if ext == "docx":
        from docx import Document

        return {"text": "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)}
    if ext == "xlsx":
        import openpyxl

        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        rows = list(
            book.active.iter_rows(
                max_row=min(book.active.max_row or 502, 502), max_col=2, values_only=True
            )
        )
        book.close()
    else:
        text = data.decode("utf-8-sig")
        if ext == "txt":
            return {"text": text}
        if ext == "json":
            rows = json.loads(text)
        elif ext == "jsonl":
            rows = [json.loads(i) for i in text.splitlines() if i.strip()]
        elif ext in ("csv", "tsv"):
            rows = list(csv.reader(io.StringIO(text), delimiter="," if ext == "csv" else "\t"))
        else:
            fail(422, "不支持该文件格式")
    out = []
    for r in rows:
        if isinstance(r, dict):
            if "messages" in r or "conversations" in r:
                chat = r.get("messages") or r["conversations"]
                q, a = [x.get("content") or x.get("value") for x in chat[-2:]]
            else:
                q = r.get("instruction", "") + r.get("input", "") or r.get("question") or r.get("text")
                a = r.get("output") or r.get("answer") or ("预训练" if r.get("text") else "")
        else:
            q, a = r[:2]
            if not out and str(q).lower() in ("question", "input", "指令", "问题", "输入"):
                continue
        if q or a:
            out.append([str(q or ""), str(a or "")])
    return {"rows": out}


@router.post("/api/maas/import")
async def parse(request: Request, name: str, user=USER):
    require(user, "operator", "editor")
    from starlette.concurrency import run_in_threadpool

    try:
        data = await run_in_threadpool(parse_file, name, await request.body())
        if len(data.get("rows", [])) > 500 or len(data.get("text", "")) > 100000:
            fail(413, "最多 500 条或 10 万字")
        return data
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - file parsers raise vendor-specific errors
        fail(422, "请检查文件编码、列名、内容与格式")


def load_lines(data):
    try:
        lines = [json.loads(i) for i in data.decode("utf-8-sig").splitlines() if i.strip()]
        if not 1 <= len(lines) <= 100:
            raise ValueError()
        ids = set()
        for line in lines:
            uid = line["custom_id"]
            if (
                not re.fullmatch(r"[\w-]{1,64}", uid)
                or uid in ids
                or line.get("method", "POST") != "POST"
                or line.get("url", "/v1/chat/completions")
                not in ("/v1/chat/completions", "/v2/chat/completions")
            ):
                raise ValueError()
            ids.add(uid)
            body = line["body"]
            if not isinstance(body["model"], str) or body.get("stream"):
                raise ValueError()
            w.normalize(body)
            g.guard(json.dumps(body, ensure_ascii=False), "批量任务", True)
        return lines
    except (ValueError, KeyError, TypeError, AttributeError):
        fail(422, "需要 1–100 行 JSONL，custom_id 唯一，body 为非流式 Chat 请求")


def owned(db, key, caller, kind="batch"):
    row = g.get(db, key, kind)
    if row.body["owner"] != caller:
        fail(404, "记录不存在")
    return row


def batch_public(row):
    return dict(
        row.public(),
        object="batch",
        output_file_id="out_" + row.id
        if row.body["status"] in ("completed", "failed", "cancelled")
        else None,
    )


def enqueue(db, caller, lines, external=False, file_id=""):
    for model in {i["body"]["model"] for i in lines}:
        public = caller.startswith("key_")
        m = w.available(model, "api" if public else "ops")
        if public and model not in g.get(db, caller, "apikey").body["models"]:
            fail(403, "Key 未授权")
        if not public and not external and not m["local"]:
            fail(403, "需要外发确认")
    with g.LOCK:
        if sum(i.body["status"] in ("validating", "in_progress") for i in g.rows(db, "batch")) >= 10:
            fail(429, "批量队列已满")
        row = g.put(
            db,
            "batch",
            {
                "rows": {"input": lines, "output": []},
                "owner": caller,
                "status": "validating",
                "external": external,
                "input_file_id": file_id,
                "created_at": g.now(),
                "request_counts": {"total": len(lines), "completed": 0, "failed": 0},
            },
        )
        result = batch_public(row)
        db.commit()
        studio.POOL.submit(process, store.engine, row.id)
        return result


def process(engine, key):
    try:
        with Session(engine) as db:
            row = g.get(db, key, "batch")
            lines = row.body["rows"]["input"]
            caller = row.body["owner"]
            external = row.body["external"]
        for line in lines:
            with g.LOCK, Session(engine) as db:
                row = g.get(db, key, "batch")
                if row.body["status"] == "cancelled":
                    return
                g.put(db, "batch", dict(row.body, status="in_progress"), key)
                db.commit()
            result = {"custom_id": line["custom_id"], "response": None, "error": None}
            try:
                response = w.serve(dict(line["body"], external=external, stream=False), caller, "chat")
                result["response"] = {"status_code": 200, "body": response}
            except HTTPException as e:
                result["error"] = {"code": e.status_code, "message": e.detail}
            with g.LOCK, Session(engine) as db:
                row = g.get(db, key, "batch")
                if row.body["status"] == "cancelled":
                    return
                out = row.body["rows"]["output"] + [result]
                counts = row.body["request_counts"].copy()
                counts["failed" if result["error"] else "completed"] += 1
                g.put(
                    db,
                    "batch",
                    dict(
                        row.body,
                        status="completed" if len(out) == len(lines) else "in_progress",
                        request_counts=counts,
                        rows={"input": lines, "output": out},
                    ),
                    key,
                )
                db.commit()
    finally:
        with g.LOCK, Session(engine) as db:
            row = g.get(db, key, "batch")
            if row.body["status"] in ("validating", "in_progress"):
                g.put(db, "batch", dict(row.body, status="failed"), key)
                db.commit()


def recover():
    with Session(store.engine) as db:
        for r in g.rows(db, "batch"):
            if r.body["status"] in ("validating", "in_progress"):
                g.put(db, "batch", dict(r.body, status="failed"), r.id)
        db.commit()


def output(row):
    return Response(
        "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in row.body["rows"]["output"]),
        media_type="application/x-ndjson",
    )


def stop(db, row):
    if row.body["status"] not in ("validating", "in_progress"):
        fail(409, "任务已结束")
    g.put(db, "batch", dict(row.body, status="cancelled"), row.id)
    db.commit()
    return batch_public(row)


@router.post("/v1/files")
def file_upload(request: Request, file: UploadFile, db: Session = DB):
    caller = w.owner(request)
    lines = load_lines(file.file.read())
    row = g.put(
        db,
        "batchfile",
        {"rows": lines, "owner": caller, "object": "file", "purpose": "batch", "created_at": g.now()},
    )
    db.commit()
    return row.public()


@router.get("/v1/files/{key}/content")
def download(request: Request, key: str, db: Session = DB):
    return output(owned(db, key.removeprefix("out_"), w.owner(request)))


@router.post("/v1/batches")
def create_batch(request: Request, body: dict, db: Session = DB):
    caller = w.owner(request)
    file = owned(db, str(body.get("input_file_id", "")), caller, "batchfile")
    return enqueue(db, caller, file.body["rows"], file_id=file.id)


@router.get("/v1/batches")
def list_batches(request: Request, db: Session = DB):
    caller = w.owner(request)
    return {
        "object": "list",
        "data": [batch_public(r) for r in g.rows(db, "batch") if r.body["owner"] == caller],
    }


@router.get("/v1/batches/{key}")
def batch_info(request: Request, key: str, db: Session = DB):
    return batch_public(owned(db, key, w.owner(request)))


@router.post("/v1/batches/{key}/cancel")
def cancel(request: Request, key: str, db: Session = DB):
    return stop(db, owned(db, key, w.owner(request)))


@router.post("/api/maas/batches")
async def ops_batch(request: Request, external: bool = False, user=USER, db: Session = DB):
    require(user, "operator")
    return enqueue(db, "ops:" + user["id"], load_lines(await request.body()), external)


@router.post("/api/maas/batches/{key}/{action}")
def operate_batch(
    key: str,
    action: Literal["cancel", "retry", "results"],
    external: bool = False,
    user=USER,
    db: Session = DB,
):
    require(user, "operator")
    row = owned(db, key, "ops:" + user["id"])
    if action == "cancel":
        return stop(db, row)
    lines = row.body["rows"]
    if action == "results":
        return {"rows": lines["output"]}
    if row.body["status"] not in ("failed", "completed", "cancelled"):
        fail(409, "任务仍在运行")
    ok = {i["custom_id"] for i in lines["output"] if not i["error"]}
    retry = [r for r in lines["input"] if r["custom_id"] not in ok]
    if not retry:
        fail(409, "没有待重试项")
    return enqueue(db, row.body["owner"], retry, external)
