"""Model registry, trusted connectors and usage ledger for the single-host deployment."""

import ipaddress
import json
import math
import re
import secrets
import socket
import time
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from . import consult, providers, settings, store
from . import governance as g
from . import reliability as rt
from .maas import DB, USER, require

router = APIRouter(tags=["Inference"])
ledger = sa.Table(
    "model_usage",
    sa.MetaData(),
    sa.Column("id", sa.String(40), primary_key=True),
    sa.Column("stamp", sa.BigInteger, index=True),
    sa.Column("model", sa.String(64), index=True),
    sa.Column("caller", sa.String(96)),
    sa.Column("detail", sa.JSON),
)
DEFAULT = {"budget": 0, "alert": 80, "prices": {}}
INTERNAL = ""

SUFFIX = {
    "chat": "/chat/completions",
    "messages": "/messages",
    "responses": "/responses",
    "embedding": "/embeddings",
    "rerank": "/rerank",
}


def migrate(engine):
    with engine.begin() as conn:
        op = Operations(MigrationContext.configure(conn))
        if not sa.inspect(conn).has_table("model_usage"):
            op.create_table("model_usage", *[c._copy() for c in ledger.columns])
        sa.Index("ix_usage_caller_model_stamp", ledger.c.caller, ledger.c.model, ledger.c.stamp).create(
            conn, checkfirst=True
        )
        sa.Index("ix_usage_stamp", ledger.c.stamp).create(conn, checkfirst=True)
        Account.__table__.create(conn, checkfirst=True)
        retire(conn)


def retire(conn):
    stale = sa.and_(ledger.c.detail["status"].as_string() == "running", ledger.c.stamp < g.now() - 900)
    for row in conn.execute(sa.select(ledger.c.id, ledger.c.detail).where(stale).limit(500)):
        conn.execute(
            ledger.update()
            .where(ledger.c.id == row.id, stale)
            .values(detail={**row.detail, "status": "interrupted", "estimated": True})
        )


def init():
    global INTERNAL
    migrate(store.engine)
    # Bootstrap the current period from pre-1.1 usage, even before the next call.
    with Session(store.engine) as db:
        transact(db)
        period = month()
        if not db.get(Account, f"{period}/all"):
            models = db.scalars(
                sa.select(ledger.c.model).where(ledger.c.stamp >= period).distinct()
            ).all()
            for mid in models:
                list(totals(db, period, mid, "consult"))
        db.commit()
    bridge = g.home() / "bridge.key"
    if not bridge.exists() or store.engine.dialect.name == "sqlite":
        bridge.write_text(secrets.token_urlsafe(40), encoding="ascii")
        bridge.chmod(0o600)
    INTERNAL = bridge.read_text(encoding="ascii").strip()
    if len(INTERNAL) < 40:
        raise RuntimeError("Invalid bridge credential")
    key = g.home() / "vault.key"
    if not key.exists():
        with key.open("xb") as f:
            f.write(Fernet.generate_key())
        key.chmod(0o600)


def crypt():
    return Fernet((g.home() / "vault.key").read_bytes())


def fail(code, reason):
    raise HTTPException(code, reason)


def destination(url):
    """Resolve once. Keep TLS server name, never follow redirects or use system proxies."""
    try:
        u = urlsplit(url)
        if (
            u.username is not None
            or u.password is not None
            or u.query
            or u.fragment
            or not u.hostname
            or "\\" in url
            or not url.isascii()
            or any(ord(c) <= 32 for c in url)
        ):
            raise ValueError()
        allowed = {"127.0.0.1:11434", "127.0.0.1:1234", "127.0.0.1:8080"} | set(
            settings.setting("MAAS_TRUSTED_HOSTS").split(",")
        )
        if u.netloc in allowed and u.scheme in ("http", "https"):
            return url, {}, {}
        if u.scheme != "https" or u.port not in (None, 443):
            raise ValueError()
        ips = [
            ipaddress.ip_address(i[4][0])
            for i in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
        ]
        if not ips or any(not i.is_global or i.is_multicast for i in ips):
            raise ValueError()
        ip = min(ips, key=lambda a: a.version)
        target = u._replace(netloc=str(ip) if ip.version == 4 else "[" + str(ip) + "]").geturl()
        return target, {"Host": u.netloc}, {"sni_hostname": u.hostname}
    except (OSError, ValueError, UnicodeError):
        fail(422, "地址无法解析或未在可信范围内。公网请使用 HTTPS，内网请配置可信主机与端口。")


def local(url):
    return urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1")


def registered():
    if not g._state or g._state[0] is not store.engine:
        return {}
    with Session(store.engine) as db:
        return {r.id: r.body for r in g.rows(db, "provider")}


def service(model, db):
    row = db.get(g.Record, "svc_" + model)
    return row.body if row else {"targets": []}


def allowed(model, channel):
    with Session(store.engine) as db:
        s = service(model, db)
        return channel in s["targets"]


def available(model, scope="ops"):
    p = g.policy()
    if model in p["disabled"]:
        fail(409, "该模型已停用")
    if scope in ("api", "consult", "triage") and not allowed(model, scope):
        fail(403, "尚未发布到此应用")
    if scope == "triage" and not p["triage"]:
        fail(403, "导诊模型已关闭")
    with Session(store.engine) as db:
        rec = db.get(g.Record, model)
        if rec and rec.kind == "provider":
            m = rec.body
            if not m["enabled"] or not m.get("verified"):
                fail(409, "模型未通过连接测试或已暂停")
            if not m["local"] and not p["cloud"]:
                fail(403, "外部模型已禁用")
            return m
        if (
            rec
            and rec.kind == "job"
            and rec.body["task"] == "train"
            and rec.body["status"] == "done"
            and rec.body["model"] != "router"
        ):
            return {"protocol": "weights", "name": rec.body["name"], "local": True, "folder": model}
    base = providers.inventory().get(model)
    if base and (base.local or p["cloud"]):
        return {
            "protocol": "chat",
            "name": base.name,
            "endpoint": base.endpoint,
            "local": base.local,
            "vision": base.vision,
            "legacy": base,
        }
    fail(409, "模型不可用")


def price(db):
    row = db.get(g.Record, "billing")
    return row.body if row else DEFAULT


def ledger_rows(db, after):
    return [
        dict(id=i.id, stamp=i.stamp, caller=i.caller, model=i.model, **i.detail)
        for i in db.execute(
            sa.select(ledger).where(ledger.c.stamp >= after).order_by(ledger.c.stamp.desc()).limit(500)
        )
    ]


def month():
    return int(time.mktime(time.localtime()[:2] + (1, 0, 0, 0, 0, 0, -1)))


def estimate(body):
    return max(1, (len(json.dumps(body, ensure_ascii=False).encode()) + 2) // 3)


def meter(model, caller, body):
    return Meter(model, caller, body)


class Account(store.Base):
    __tablename__ = "pilot_accounts"
    id = sa.Column(sa.String(190), primary_key=True)
    balance = sa.Column(sa.JSON, nullable=False)


def transact(db):
    # Cross-worker atomic admission, never held while waiting for the provider.
    if db.bind.dialect.name == "postgresql":
        db.execute(sa.text("SELECT pg_advisory_xact_lock(614778577)"))
    else:
        db.execute(sa.text("BEGIN IMMEDIATE"))


def summary(db, period):
    prefix = str(period) + "/model/"
    rows = db.scalars(sa.select(Account).where(Account.id.startswith(prefix)))
    return {row.id[len(prefix) :]: row.balance for row in rows}


def totals(db, period, model, caller):
    groups = ["all", "model/" + model]
    if caller.startswith("key_"):
        groups.append("key/" + caller)
    for group in groups:
        ident = f"{period}/{group}"
        row = db.get(Account, ident)
        if row is None:
            detail = ledger.c.detail
            stmt = sa.select(
                sa.func.count(),
                sa.func.sum(detail["tokens"].as_integer()),
                sa.func.sum(detail["cost"].as_numeric(28, 8)),
                sa.func.sum(detail["cached"].as_integer()),
            ).where(ledger.c.stamp >= period)
            if group.startswith("key/"):
                stmt = stmt.where(ledger.c.caller == caller)
            if group.startswith("model/"):
                stmt = stmt.where(ledger.c.model == model)
            calls, tokens, cost, cached = db.execute(stmt).one()
            row = Account(
                id=ident,
                balance={
                    "calls": calls,
                    "tokens": tokens or 0,
                    "cost": float(cost or 0),
                    "cached": cached or 0,
                },
            )
            db.add(row)
        yield row


def adjust(rows, calls, tokens, cost, cached):
    for row in rows:
        v = row.balance
        row.balance = {
            "calls": v["calls"] + calls,
            "tokens": v["tokens"] + tokens,
            "cost": float(Decimal(str(v["cost"])) + cost),
            "cached": v["cached"] + cached,
        }


def reject(reason, wait=1):
    rt.count("quota_denied")
    raise HTTPException(429, reason, headers={"Retry-After": str(max(1, math.ceil(wait)))})


def bucket(db, caller, model, key, amount, *, settle=False):
    ident = "bucket/" + caller + "/" + model
    row = db.get(Account, ident)
    now = time.time()
    rpm, tpm = key["rpm"], key["tpm"]
    if row is None:
        row = Account(id=ident, balance={"at": now, "requests": rpm, "tokens": tpm})
        db.add(row)
    v = row.balance
    elapsed = now - v["at"]
    req = rt.refill(v["requests"], elapsed, rpm, rpm)
    tok = rt.refill(v["tokens"], elapsed, tpm, tpm)
    if not settle:
        if amount > tpm:
            reject("单次预占超出 TPM，请减少输入或降低输出上限", 60)
        if req < 1 or tok < amount:
            reject("超过 RPM 或 TPM 限制", max((1 - req) * 60 / rpm, (amount - tok) * 60 / tpm))
        req -= 1
    row.balance = {"at": max(v["at"], now), "requests": req, "tokens": min(tpm, tok - amount)}


class Meter:
    def __init__(self, model, caller, body):
        self.model, self.caller = model, caller
        self.id = uuid4().hex
        self.start = time.monotonic()
        self.inp = estimate(body)
        self.out = self.cached = self.write = 0
        self.first = None
        self.reasoning = None
        self.exact = self.done = False
        self.maxout = int(body.get("max_tokens") or 512)
        self.reserve = self.inp + self.maxout
        self.period = month()
        self.limits = None
        with g.LOCK, Session(store.engine) as db:
            transact(db)
            now = g.now()
            rates = price(db)
            self.rates = list(rates["prices"].get(model, [0, 0]))
            if len(self.rates) == 2:
                self.rates.extend([self.rates[0]] * 2)
            self.hold = self.cost(self.maxout, upper=True)
            rows = list(totals(db, self.period, model, caller))
            if rates["budget"] and Decimal(str(rows[0].balance["cost"])) + self.hold > Decimal(
                str(rates["budget"])
            ):
                reject("超出月度预算", 60)
            if caller.startswith("key_"):
                key = g.get(db, caller, "apikey").body
                if not key["enabled"] or key["until"] <= now or model not in key["models"]:
                    fail(403, "Key 未授权")
                self.limits = {"rpm": key["rpm"], "tpm": key["tpm"]}
                if key["quota"] and rows[-1].balance["tokens"] + self.reserve > key["quota"]:
                    reject("超出月度配额", 60)
                running = db.scalar(
                    sa.select(sa.func.count())
                    .select_from(ledger)
                    .where(
                        ledger.c.caller == caller,
                        ledger.c.model == model,
                        ledger.c.stamp >= now - 900,
                        ledger.c.detail["status"].as_string() == "running",
                    )
                )
                if running >= key["parallel"]:
                    reject("超过并发限制")
                bucket(db, caller, model, key, self.reserve)
            adjust(rows, 1, self.reserve, self.hold, 0)
            db.execute(
                ledger.insert().values(
                    id=self.id,
                    stamp=now,
                    model=model,
                    caller=caller,
                    detail={
                        "status": "running",
                        "cost": float(self.hold),
                        "tokens": self.reserve,
                        "estimated": True,
                        "rates": self.rates,
                    },
                )
            )
            db.commit()

    def cost(self, out, upper=False):
        base, output, read, write = (Decimal(str(rate)) for rate in self.rates)
        if upper:
            base = max(base, read, write)
        amount = (
            (self.inp - self.cached - self.write) * base
            + self.cached * read
            + self.write * write
            + out * output
        )
        return (amount / 1000000).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)

    def receive(self, text):
        if text and self.first is None:
            self.first = round((time.monotonic() - self.start) * 1000)
            rt.timing("model_first", self.start)
        self.out += len(text.encode())

    def usage(self, u):
        if not isinstance(u, dict):
            return
        a = u.get("prompt_tokens", u.get("input_tokens"))
        b = u.get("completion_tokens", u.get("output_tokens"))
        parts = u.get("prompt_tokens_details") or u.get("input_tokens_details") or {}
        if not isinstance(parts, dict):
            return
        hit = u.get("cache_read_input_tokens", parts.get("cached_tokens", 0))
        write = u.get("cache_creation_input_tokens", 0)
        if not all(type(i) is int and 0 <= i <= 10**10 for i in (a, b, hit, write)):
            return
        if "cache_read_input_tokens" in u or "cache_creation_input_tokens" in u:
            a += hit + write
        if hit + write > a:
            return
        details = u.get("completion_tokens_details") or u.get("output_tokens_details")
        reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
        # Included in output tokens. Report separately without double charging.
        self.reasoning = reasoning if type(reasoning) is int and 0 <= reasoning <= b else None
        self.inp, self.actual, self.cached, self.write = a, b, hit, write
        self.exact = True

    def finish(self, status):
        if self.done:
            return
        out = self.actual if self.exact else (self.out + 2) // 3
        cost = self.cost(out)
        d = {
            "status": status,
            "input": self.inp,
            "output": out,
            "tokens": self.inp + out,
            "estimated": not self.exact,
            "first": self.first,
            "latency": round((time.monotonic() - self.start) * 1000),
            "cost": float(cost),
            "cached": self.cached,
            "cacheWrite": self.write,
            "reasoning": self.reasoning,
            "rates": self.rates,
        }
        with g.LOCK, Session(store.engine) as db:
            transact(db)
            updated = db.execute(
                ledger.update()
                .where(ledger.c.id == self.id, ledger.c.detail["status"].as_string() == "running")
                .values(detail=d)
            )
            if updated.rowcount == 1:
                delta = d["tokens"] - self.reserve
                adjust(
                    totals(db, self.period, self.model, self.caller),
                    0,
                    delta,
                    cost - self.hold,
                    self.cached,
                )
                if self.limits:
                    bucket(db, self.caller, self.model, self.limits, delta, settle=True)
                db.commit()
                rt.count("meter_estimated" if not self.exact else "meter_reported")
            self.done = True


def endpoint(m):
    if "legacy" in m:
        return m["endpoint"], m["legacy"].headers(), {}
    url, headers, ext = destination(m["endpoint"])
    if m.get("secret"):
        key = crypt().decrypt(m["secret"].encode()).decode()
        headers.update(
            {"x-api-key": key} if m["protocol"] == "messages" else {"Authorization": "Bearer " + key}
        )
    if m["protocol"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
    return url, headers, ext


def upstream(m, body, stream):
    raw = dict(body, model=m["name"], stream=stream)
    if m["protocol"] == "messages":
        messages = raw.pop("messages")
        raw["system"] = "\n".join(x["content"] for x in messages if x["role"] == "system")
        raw["messages"] = [x for x in messages if x["role"] != "system"]
        raw.pop("response_format", None)
        for message in raw["messages"]:
            if isinstance(message["content"], list):
                message["content"] = [
                    i
                    if i["type"] == "text"
                    else {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": i["image_url"]["url"].split(";")[0][5:],
                            "data": i["image_url"]["url"].split(",")[1],
                        },
                    }
                    for i in message["content"]
                ]
    if m["protocol"] == "responses":
        raw["input"] = raw.pop("messages")
        raw["max_output_tokens"] = raw.pop("max_tokens")
        raw.pop("response_format", None)
        for msg in raw["input"]:
            if isinstance(msg["content"], list):
                msg["content"] = [
                    {"type": "input_text", "text": i["text"]}
                    if i["type"] == "text"
                    else {"type": "input_image", "image_url": i["image_url"]["url"]}
                    for i in msg["content"]
                ]
    return raw


def fragments(m, body, timer, stream=True):
    if m["protocol"] == "weights":
        from . import studio
        from .console import weights

        folder = studio.adapter(m["folder"]) if "folder" in m else weights(m["bundle"])
        text = "\n".join(a["content"] for a in body["messages"])
        yield studio.sft(
            folder, "infer", [(text, "")], {"tokens": min(256, body["max_tokens"])}, lambda *_: None
        )["texts"][0]
        return
    url, headers, ext = endpoint(m)
    form = upstream(m, body, stream)
    with (
        httpx.Client(timeout=httpx.Timeout(95, connect=8), trust_env=False, follow_redirects=False) as c,
        c.stream("POST", url, json=form, headers=headers, extensions=ext) as res,
    ):
        res.raise_for_status()
        if "text/event-stream" not in res.headers.get("content-type", ""):
            content = bytearray()
            for chunk in res.iter_bytes():
                content += chunk
                if len(content) > 4_000_000:
                    fail(502, "上游响应过大")
            pkt = json.loads(content)
            timer.usage(pkt.get("usage"))
            if "choices" in pkt:
                yield pkt["choices"][0]["message"]["content"]
            elif "content" in pkt:
                yield "".join(t.get("text", "") for t in pkt["content"])
            else:
                yield "".join(i.get("text", "") for t in pkt["output"] for i in t.get("content", []))
            return
        used = 0
        meta = {}
        for line in res.iter_lines():
            used += len(line)
            if used > 4_000_000:
                fail(502, "上游响应过大")
            if not line.startswith("data:"):
                continue
            s = line[5:].strip()
            if s == "[DONE]":
                return
            if not s:
                continue
            packet = json.loads(s)
            if "error" in packet:
                fail(502, "上游返回错误")
            kind = packet.get("type")
            meta.update(
                packet.get("usage")
                or packet.get("message", {}).get("usage")
                or packet.get("response", {}).get("usage")
                or {}
            )
            timer.usage(meta)
            if kind in ("response.completed", "message_stop"):
                return
            if kind == "response.output_text.delta":
                yield packet["delta"]
            if kind == "content_block_delta":
                yield packet["delta"].get("text", "")
            if packet.get("choices"):
                yield packet["choices"][0].get("delta", {}).get("content") or ""
        fail(502, "上游连接提前关闭")


def owner(request, internal=False):
    value = request.headers.get("x-api-key", "") or request.headers.get(
        "authorization", ""
    ).removeprefix("Bearer ")
    if not value:
        fail(401, "请提供 API Key")
    if internal and INTERNAL and request.client and request.client.host in ("127.0.0.1", "::1"):
        for scope in ("consult", "triage"):
            if secrets.compare_digest(value.encode(), (INTERNAL + ":" + scope).encode()):
                return scope
    with Session(store.engine) as db:
        for row in db.scalars(
            sa.select(g.Record).where(
                g.Record.kind == "apikey", g.Record.body["digest"].as_string() == store.digest(value)
            )
        ):
            if (
                secrets.compare_digest(row.body["digest"], store.digest(value))
                and row.body["enabled"]
                and row.body["until"] > g.now()
            ):
                return row.id
    fail(401, "API Key 不存在、已过期或已撤销")


def normalize(raw):
    import base64

    if set(raw) & {"tools", "functions", "tool_choice", "previous_response_id"} or raw.get("n", 1) != 1:
        fail(422, "仅支持单候选、无工具的独立请求")
    try:
        msgs = []
        system = raw.get("system") or raw.get("instructions")
        if system:
            msgs.append({"role": "system", "content": system})
        items = raw.get("messages", raw.get("input"))
        if isinstance(items, str):
            items = [{"role": "user", "content": items}]
        if not isinstance(items, list) or not 1 <= len(items) <= 64:
            raise ValueError()
        images = 0
        for item in items:
            content = item["content"]
            role = item["role"]
            if role not in ("system", "user", "assistant"):
                raise ValueError()
            if isinstance(content, list):
                parts = []
                for i in content:
                    if i["type"] in ("input_text", "text", "output_text") and isinstance(i["text"], str):
                        parts.append({"type": "text", "text": i["text"]})
                    elif role == "user" and i["type"] in ("image", "image_url", "input_image"):
                        src = i.get("source")
                        url = (
                            ("data:" + src["media_type"] + ";base64," + src["data"])
                            if src
                            else i["image_url"]
                        )
                        if isinstance(url, dict):
                            url = url["url"]
                        header, b64 = url.split(",", 1)
                        if header not in (
                            "data:image/jpeg;base64",
                            "data:image/png;base64",
                            "data:image/webp;base64",
                        ) or not base64.b64decode(b64, validate=True):
                            raise ValueError()
                        parts.append({"type": "image_url", "image_url": {"url": url}})
                        images += 1
                    else:
                        raise ValueError()
                content = (
                    parts
                    if any(i["type"] == "image_url" for i in parts)
                    else "\n".join(i["text"] for i in parts)
                )
            if not content or not isinstance(content, (str, list)):
                raise ValueError()
            msgs.append({"role": role, "content": content})
        if images > 6 or (system and not isinstance(system, str)):
            raise ValueError()
        out = {"messages": msgs}
        for k, x, lo, hi in (
            ("max_tokens", raw.get("max_output_tokens", raw.get("max_completion_tokens", 512)), 1, 8192),
            ("temperature", None, 0, 2),
            ("top_p", None, 0.001, 1),
        ):
            v = raw.get(k, x)
            if v is not None:
                if (
                    type(v) not in (int, float)
                    or not lo <= v <= hi
                    or (k == "max_tokens" and type(v) != int)
                ):
                    raise ValueError()
                out[k] = v
        if raw.get("response_format") == {"type": "json_object"}:
            out["response_format"] = raw["response_format"]
        return out
    except (ValueError, KeyError, TypeError, AttributeError):
        fail(422, "请检查消息、图片和推理参数")


def prepare(raw, caller):
    model = raw.get("model")
    if not isinstance(model, str) or len(model) > 64:
        fail(422, "请提供平台 modelId")
    scope = "api" if caller.startswith("key_") else caller if caller in ("triage", "consult") else "ops"
    m = available(model, scope)
    if scope == "ops" and not m["local"] and raw.get("external") is not True:
        fail(403, "请确认允许向外部服务发送本次测试内容")
    if m["protocol"] in ("embedding", "rerank"):
        fail(422, "请使用对应的向量或重排接口")
    body = normalize(raw)
    if scope in ("consult", "triage") and m["protocol"] == "chat":
        body.update(rt.interactive_options(m["endpoint"], m["name"], settings.FAST_REPLY))
    for item in body["messages"]:
        value = item["content"]
        if isinstance(value, list):
            if not m.get("vision") or not g.policy()["visual"]:
                fail(403, "未启用视觉能力")
            value = "\n".join(i.get("text", "") for i in value)
        if scope not in ("consult", "triage") or item["role"] == "user":
            g.guard(value, "推理网关", True)
    return m, body, Meter(model, caller, body)


def resilient_fragments(m, body, timer, stream):
    emitted = False
    with rt.circuit(("gateway", timer.model)):
        for attempt in range(2):
            try:
                for value in fragments(m, body, timer, stream):
                    if time.monotonic() - timer.start > 150:
                        raise TimeoutError
                    emitted = True
                    yield value
                return
            except httpx.HTTPError as exc:
                if emitted:
                    raise
                time.sleep(rt.backoff(exc, attempt))


def tokens(m, body, timer, stream):
    status = "interrupted"
    text = ""
    sent = 0
    try:
        for value in resilient_fragments(m, body, timer, stream):
            if not value:
                continue
            tail = text[-1024:] + value
            text += value
            timer.receive(value)
            if len(text) > 100000:
                fail(502, "输出超限")
            if consult.UNSAFE.search(tail) or g.PII.search(tail) or g.PROMPT.search(tail):
                g.incident("output", "推理网关")
                fail(422, "输出未通过安全检查")
            # Do not expose a phone number, credential or identifier split across fragments.
            # Buffer only the incomplete sentence. Include ASCII period only after final validation.
            if stream:
                stop = max((m.end() for m in re.finditer(r"[。！？；\n]", value)), default=0)
                if stop:
                    cut = len(text) - len(value) + stop
                    yield text[sent:cut]
                    sent = cut
        if sent < len(text):
            yield text[sent:]
        if not text.strip():
            fail(502, "上游未返回文本")
        status = "ok"
    except HTTPException:
        status = "error"
        raise
    except Exception:  # noqa: BLE001 - do not expose upstream errors or credentials
        status = "error"
        fail(502, "上游服务异常，请检查协议、凭证或模型运行状态")
    finally:
        timer.finish(status)


def answer(raw, caller):
    return "".join(tokens(*prepare(raw, caller), False))


def serve(raw, caller, fmt):
    m, body, t = prepare(raw, caller)
    name = t.model
    sid = "msg_" + t.id
    created = g.now()

    def result(txt):
        a, b = t.inp, t.actual if t.exact else (t.out + 2) // 3
        u = {"input_tokens": a, "output_tokens": b}
        if fmt == "messages":
            return {
                "id": sid,
                "type": "message",
                "role": "assistant",
                "model": name,
                "content": [{"type": "text", "text": txt}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": u,
            }
        if fmt == "responses":
            return {
                "id": "resp_" + t.id,
                "object": "response",
                "created_at": created,
                "status": "completed",
                "model": name,
                "output": [
                    {
                        "id": sid,
                        "type": "message",
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": txt, "annotations": []}],
                    }
                ],
                "usage": dict(**u, total_tokens=a + b),
            }
        return {
            "id": sid,
            "model": name,
            "created": created,
            "object": "chat.completion",
            "choices": [
                {"index": 0, "message": {"role": "assistant", "content": txt}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": a, "completion_tokens": b, "total_tokens": a + b},
        }

    if not raw.get("stream"):
        return result("".join(tokens(m, body, t, False)))

    def events():
        seq = 0

        def emit(event="", **data):
            nonlocal seq
            if event:
                data["type"] = event
                if fmt == "responses":
                    data["sequence_number"] = seq
                    seq += 1
            return (
                ("event: " + event + "\n" if event else "")
                + "data: "
                + json.dumps(data, ensure_ascii=False)
                + "\n\n"
            )

        def chat(delta, reason=None):
            return emit(
                id=sid,
                model=name,
                created=created,
                object="chat.completion.chunk",
                choices=[{"index": 0, "delta": delta, "finish_reason": reason}],
            )

        idx = {"output_index": 0, "item_id": sid, "content_index": 0}
        try:
            if fmt == "messages":
                yield emit("message_start", message={**result(""), "content": [], "stop_reason": None})
                yield emit("content_block_start", index=0, content_block={"type": "text", "text": ""})
            elif fmt == "responses":
                start = {**result(""), "status": "in_progress", "output": [], "usage": None}
                yield emit("response.created", response=start)
                yield emit("response.in_progress", response=start)
                yield emit(
                    "response.output_item.added",
                    output_index=0,
                    item={
                        "id": sid,
                        "type": "message",
                        "status": "in_progress",
                        "role": "assistant",
                        "content": [],
                    },
                )
                yield emit(
                    "response.content_part.added",
                    **idx,
                    part={"type": "output_text", "text": "", "annotations": []},
                )
            else:
                yield chat({"role": "assistant"})
            txt = ""
            for s in tokens(m, body, t, True):
                txt += s
                if fmt == "messages":
                    yield emit("content_block_delta", index=0, delta={"type": "text_delta", "text": s})
                elif fmt == "responses":
                    yield emit("response.output_text.delta", **idx, delta=s)
                else:
                    yield chat({"content": s})
            complete = result(txt)
            if fmt == "messages":
                yield emit("content_block_stop", index=0)
                yield emit(
                    "message_delta",
                    delta={"stop_reason": "end_turn", "stop_sequence": None},
                    usage=complete["usage"],
                )
                yield emit("message_stop")
            elif fmt == "responses":
                yield emit("response.output_text.done", **idx, text=txt)
                yield emit("response.content_part.done", **idx, part=complete["output"][0]["content"][0])
                yield emit("response.output_item.done", output_index=0, item=complete["output"][0])
                yield emit("response.completed", response=complete)
            else:
                yield chat({}, "stop")
                if (raw.get("stream_options") or {}).get("include_usage"):
                    yield emit(
                        id=sid,
                        model=name,
                        created=created,
                        object="chat.completion.chunk",
                        choices=[],
                        usage=complete["usage"],
                    )
                yield "data: [DONE]\n\n"
        except HTTPException as e:
            yield emit("error", error={"message": e.detail, "type": "inference_error"})
        finally:
            t.finish("interrupted")

    from starlette.background import BackgroundTask

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
        background=BackgroundTask(t.finish, "interrupted"),
    )


@router.post("/v2/chat/completions")
@router.post("/v1/chat/completions")
def completion(request: Request, body: dict):
    return serve(body, owner(request, True), "chat")


@router.post("/v1/responses")
def responses(request: Request, body: dict):
    return serve(body, owner(request), "responses")


@router.post("/anthropic/v1/messages")
def messages(request: Request, body: dict):
    return serve(body, owner(request), "messages")


@router.get("/v1/models")
def models(request: Request, db: Session = DB):
    result = []
    for mid in g.get(db, owner(request), "apikey").body["models"]:
        try:
            available(mid, "api")
        except HTTPException:
            continue
        result.append({"id": mid, "owned_by": "zhiwen", "created": 0, "object": "model"})
    return {"object": "list", "data": result}


@router.post("/api/maas/play")
def play(body: dict, user=USER):
    require(user, "operator")
    return serve(body, "play:" + user["id"], "chat")


def vector(m, body):
    url, h, ext = endpoint(m)
    raw = {"model": m["name"]}
    for k in ["input"] if m["protocol"] == "embedding" else ["query", "documents", "top_n"]:
        if k in body:
            raw[k] = body[k]
    g.guard(json.dumps(raw, ensure_ascii=False), "向量检索", True)
    try:
        with httpx.Client(timeout=45, trust_env=False) as c:
            r = rt.request(
                ("vector", m["name"]), c.request, "POST", url, json=raw, headers=h, extensions=ext
            )
        r.raise_for_status()
        data = r.json()
        if m["protocol"] == "embedding":
            return {
                "object": "list",
                "data": [
                    {"index": i, "embedding": x["embedding"], "object": "embedding"}
                    for i, x in enumerate(data["data"])
                ],
            }
        return {
            "results": [
                {"index": x["index"], "relevance_score": x["relevance_score"]} for x in data["results"]
            ]
        }
    except Exception:  # noqa: BLE001 - do not expose upstream errors or credentials
        fail(502, "向量接口请求失败")


@router.post("/v1/embeddings")
@router.post("/v1/rerank")
def vectors(request: Request, body: dict):
    caller = owner(request)
    model = body.get("model")
    if not isinstance(model, str):
        fail(422, "缺少模型")
    m = available(model, "api")
    if SUFFIX.get(m["protocol"]) != request.url.path[3:]:
        fail(422, "协议不匹配")
    t = Meter(model, caller, {**body, "max_tokens": 1})
    try:
        result = vector(m, body)
        t.finish("ok")
        return dict(result, model=model)
    finally:
        t.finish("error")
