"""Common patient traffic controls. Vendored in both services by scripts/sync_runtime.py."""

import asyncio
import hashlib
import math
import os
import random
import re
import secrets
import threading
import time
from collections import Counter, OrderedDict, defaultdict, deque
from contextlib import contextmanager

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

# Keep the alternatives bounded. Never store matched strings in metrics or logs.
PII = re.compile(
    r"(?<!\d)(?:[+＋]?86[ -]?)?1[3-9](?:[ \-－\u200b]?\d){9}(?!\d)"
    r"|(?<!\d)(?:\d[ \-－\u200b]?){17}[\dXx](?!\d)"
    r"|(?<!\d)0\d{2,3}[ -]\d{7,8}(?!\d)"
    r"|[a-z0-9_.+-]{1,64}@[a-z0-9_.-]{1,190}\.[a-zA-Z]{2,20}"
    r"|(?:姓名|住址|家庭地址|联系地址|患者姓名|身份证号?|门诊号|住院号|病案号|就诊卡号?|医保卡号?|社保卡号?|银行卡号?|联系电话|手机号|电话)"
    r"[ \t]*(?:[：:]|是|为|\s)[ \t]*[^，,。；;\n\r！？!?]{1,96}"
    r"|(?:门诊号|住院号|病案号|就诊卡号?|医保卡号?|身份证号?)[a-zA-Z0-9０-９-]{4,32}"
    r"|(?:sk-|zw-)[A-Za-z0-9_-]{18,128}"
    r"|Bearer\s+[A-Za-z0-9._~-]{12,160}",
    re.IGNORECASE,
)
CAP = int(os.getenv("PILOT_INFLIGHT", "128"))
BURST = int(os.getenv("PILOT_BURST", "30"))
RPM = int(os.getenv("PILOT_RPM", "90"))
if min(CAP, BURST, RPM) < 1:
    raise ValueError("Invalid traffic limit")
_lock = threading.Lock()
counts = Counter()
samples = defaultdict(lambda: deque(maxlen=1024))
current = Counter()
clients = {}
breakers = OrderedDict()
visitors = OrderedDict()


def interactive_options(endpoint: str, model: str, enabled: bool = True) -> dict:
    """Use only documented capabilities at the actual provider boundary."""
    if not enabled or endpoint != "https://open.bigmodel.cn/api/paas/v4/chat/completions":
        return {}
    if model.lower() == "glm-5.3-flash":
        # This family does not accept thinking.type=disabled. The default effort is max.
        return {"reasoning_effort": "low"}
    if model.lower() == "glm-4.6v-flash":
        return {"thinking": {"type": "disabled"}}
    return {}


def count(key):
    with _lock:
        counts[key] += 1


def timing(key, start):
    with _lock:
        samples[key].append(round((time.monotonic() - start) * 1000, 2))


def stats():
    with _lock:
        snap = {k: sorted(v) for k, v in samples.items() if v}
        now = time.monotonic()
        states = Counter(
            "open" if b[1] > now else "half_open" if b[1] else "closed" for b in breakers.values()
        )
        data = {
            "counters": dict(counts),
            "active": dict(current),
            "circuits": dict(states),
            "capacity": CAP,
        }
    data["timings"] = {
        k: {"n": len(v), **{"p" + str(p): v[math.ceil(p * len(v) / 100) - 1] for p in (50, 95, 99)}}
        for k, v in snap.items()
    }
    return data


def refill(tokens, elapsed, per_minute, capacity):
    return min(capacity, tokens + max(0, elapsed) * per_minute / 60)


def visitor_wait(key, now):
    with _lock:
        tokens, last = visitors.pop(key, (BURST, now))
        tokens = refill(tokens, now - last, RPM, BURST)
        wait = 0 if tokens >= 1 else math.ceil((1 - tokens) * 60 / RPM)
        visitors[key] = (tokens if wait else tokens - 1, now)
        if len(visitors) > 50000:
            visitors.popitem(last=False)
        return wait


@contextmanager
def circuit(key):
    """Failures count once per logical operation. Only one half-open request."""
    with _lock:
        now = time.monotonic()
        b = breakers.setdefault(key, [0, 0, False, 0])
        breakers.move_to_end(key)
        if len(breakers) > 1024:
            breakers.popitem(last=False)
        if b[1] > now or b[2]:
            counts["circuit_rejected"] += 1
            raise httpx.ConnectError("circuit open")
        probe = bool(b[1])
        b[2] = probe
        generation = b[3]
    failed = None
    try:
        yield
        failed = False
    except httpx.HTTPStatusError as exc:
        failed = exc.response.status_code >= 500 or exc.response.status_code == 429
        raise
    except (httpx.TransportError, TimeoutError, ValueError, KeyError, IndexError, TypeError):
        failed = True
        raise
    except HTTPException as exc:
        failed = exc.status_code >= 500
        raise
    finally:
        with _lock:
            if generation == b[3]:
                if failed:
                    b[0] += 1
                    counts["upstream_failures"] += 1
                if (failed and b[0] >= 3) or (probe and failed is not False):
                    b[1] = time.monotonic() + 15
                    b[3] += 1
                    counts["circuit_opened"] += 1
                elif failed is False:
                    b[0] = b[1] = 0
                b[2] = False


def backoff(exc, attempt, read_only=False):
    """Retry connect failures, or transient responses for idempotent operations only."""
    allowed = isinstance(exc, (httpx.ConnectTimeout, httpx.ConnectError))
    if read_only:
        allowed |= isinstance(exc, (httpx.ReadTimeout, httpx.ReadError))
        if isinstance(exc, httpx.HTTPStatusError):
            allowed = (
                exc.response.status_code in (502, 503, 504) and "retry-after" not in exc.response.headers
            )
    if attempt >= 1 or not allowed or str(exc) == "circuit open":
        raise exc
    count("retries")
    return random.uniform(0.035, 0.12) * (2**attempt)


def request(key, fn, *args, idempotent=False, **kwargs):
    with circuit(key):
        for attempt in range(2):
            try:
                r = fn(*args, **kwargs)
                r.raise_for_status()
                return r
            except httpx.HTTPError as exc:
                time.sleep(backoff(exc, attempt, idempotent))


def pool(external):
    # Separate clients per event loop and trust boundary. No patient cookies or default auth.
    key = (asyncio.get_running_loop(), external)
    if key not in clients:
        clients[key] = httpx.AsyncClient(
            trust_env=external,
            follow_redirects=False,
            timeout=httpx.Timeout(42, connect=5, pool=2),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=16, keepalive_expiry=20),
        )
        clients[key].event_hooks["request"].append(drop_cookies)
    return clients[key]


async def drop_cookies(request):
    request.headers.pop("cookie", None)


async def close():
    loop = asyncio.get_running_loop()
    for key in list(clients):
        if key[0] is loop:
            await clients.pop(key).aclose()


_busy = set()
_WRITE = re.compile(
    r"^/api/(?:v1/chats/([^/]+)/turns|triage/sessions/([^/]+)/(?:messages|answer|finish|his-sync))/?$"
)


def prepare(engine):
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS pilot_lease (id varchar(64) PRIMARY KEY, nonce varchar(32) NOT NULL, expires timestamptz NOT NULL)"
                )
            )
            conn.execute(text("DELETE FROM pilot_lease WHERE expires < now()"))


def lease(engine, key, nonce, release=False):
    if engine.dialect.name != "postgresql":
        with _lock:
            if release:
                _busy.discard(key)
            elif key in _busy:
                return False
            else:
                _busy.add(key)
            return True
    with engine.begin() as conn:
        params = {"id": key, "nonce": nonce}
        if release:
            conn.execute(text("DELETE FROM pilot_lease WHERE id=:id AND nonce=:nonce"), params)
            return True
        return (
            conn.scalar(
                text("""INSERT INTO pilot_lease VALUES (:id,:nonce,now()+interval '5 minutes')
            ON CONFLICT (id) DO UPDATE SET nonce=:nonce, expires=EXCLUDED.expires
            WHERE pilot_lease.expires < now() RETURNING id"""),
                params,
            )
            is not None
        )


class Traffic:
    def __init__(self, app, engine):
        self.engine = engine
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(
            ("/api/", "/v1/", "/v2/", "/anthropic/")
        ):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        if path.endswith(("/live", "/ready", "/metrics", "/health")):
            return await self.app(scope, receive, send)
        kind = (
            "turn"
            if path.endswith("/turns")
            else "media"
            if "/media/" in path
            else "guide"
            if "/triage/" in path
            else "inference"
            if path.startswith(("/v1/", "/v2/", "/anthropic/"))
            else "admin"
            if path.startswith(("/api/maas/", "/api/admin/"))
            else "read"
        )
        t = time.monotonic()
        status = 500
        seen = False
        rid = secrets.token_hex(12).encode()

        async def track(event):
            nonlocal status, seen
            if event["type"] == "http.response.start":
                status = event["status"]
                event["headers"] = [*event.get("headers", []), (b"x-request-id", rid)]
                timing(kind + "_headers", t)
            if event["type"] == "http.response.body" and kind == "turn":
                body = event.get("body", b"")
                if not seen and body.startswith((b"event: delta\n", b"event: done\n")):
                    timing("visible_ttft", t)
                    seen = True
                if body.startswith(b"event: error\n"):
                    count("stream_errors")
            await send(event)

        wait = 0
        if scope["method"] == "POST" and kind in ("turn", "media", "guide"):
            req = Request(scope)
            token = req.cookies.get("zhiwen_device") or req.cookies.get("zhiwen_guest", "")
            if token and re.fullmatch(r"[\w-]{43}", token):
                wait = visitor_wait(hashlib.sha256(token.encode()).digest(), t)
        with _lock:
            full = (
                sum(current.values()) >= CAP
                or (kind == "media" and current[kind] >= 4)
                or (kind in ("inference", "turn") and current[kind] >= max(1, CAP // 2))
            )
            if not full and not wait:
                current[kind] += 1
        if full or wait:
            count("visitor_limited" if wait else "overloaded")
            return await JSONResponse(
                {"detail": "请求较多，请稍后再试。如有急症请立即联系急救。"},
                429 if wait else 503,
                headers={
                    "Retry-After": str(wait or 2),
                    "X-Zhiwen-Admission": "rejected",
                    "Cache-Control": "no-store",
                },
            )(scope, receive, track)
        locked = False
        try:
            match = _WRITE.fullmatch(path) if scope["method"] == "POST" else None
            if match:
                from starlette.concurrency import run_in_threadpool

                key = hashlib.sha256(
                    (match[1] or match[2]).lower().replace("-", "").encode()
                ).hexdigest()
                engine = self.engine()
                try:
                    locked = (
                        await run_in_threadpool(lease, engine, key, rid.decode())
                        if engine.dialect.name == "postgresql"
                        else lease(engine, key, rid)
                    )
                except SQLAlchemyError:
                    count("lease_errors")
                    return await JSONResponse(
                        {"detail": "暂时无法保存，请稍后再试。"}, 503, headers={"Retry-After": "2"}
                    )(scope, receive, track)
                if not locked:
                    count("write_conflicts")
                    return await JSONResponse(
                        {"detail": "该会话正在处理，请稍后刷新。"}, 409, headers={"Retry-After": "1"}
                    )(scope, receive, track)
            await self.app(scope, receive, track)
        finally:
            with _lock:
                current[kind] -= 1
                counts[kind + "_" + str(status // 100) + "xx"] += 1
            timing(kind, t)
            if locked:
                if engine.dialect.name == "postgresql":
                    try:
                        await asyncio.shield(run_in_threadpool(lease, engine, key, rid.decode(), True))
                    except SQLAlchemyError:
                        count("lease_errors")
                else:
                    lease(engine, key, rid, True)


def install(app, engine, prefix, check=None):
    app.add_middleware(Traffic, engine=engine)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        count("database_errors")
        return JSONResponse(
            {"detail": "数据服务暂时繁忙，请稍后刷新。"},
            503,
            headers={"Retry-After": "2", "Cache-Control": "no-store"},
        )

    @app.get(prefix + "/live")
    async def live():
        return {"ok": True}

    @app.get(prefix + "/ready")
    def ready():
        try:
            with engine().connect() as conn:
                if conn.dialect.name == "postgresql":
                    conn.execute(text("SELECT id FROM pilot_lease LIMIT 0"))
                else:
                    conn.execute(text("SELECT 1"))
            if check:
                check()
        except (SQLAlchemyError, OSError, ValueError, RuntimeError):
            count("readiness_errors")
            return JSONResponse({"ok": False}, 503)
        return {"ok": True}

    @app.get(prefix + "/metrics", include_in_schema=False)
    def metrics(request: Request):
        token = os.getenv("PILOT_METRICS_TOKEN", "")
        if not token or not secrets.compare_digest(
            request.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            raise HTTPException(404)
        snap = stats()
        lines = [f"zhiwen_capacity {CAP}"]
        for group in ("active", "counters", "circuits"):
            for k, v in snap[group].items():
                lines.append(f'zhiwen_{group}{{name="{k}"}} {v}')
        for k, values in snap["timings"].items():
            for q, n in values.items():
                lines.append(f'zhiwen_window{{stage="{k}",stat="{q}"}} {n}')
        return PlainTextResponse("\n".join(lines) + "\n", headers={"Cache-Control": "no-store"})
