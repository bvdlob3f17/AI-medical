"""Single-node MaaS control plane. No conversation text in audit/events or deployment files."""

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import ClassVar
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import JSON, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import settings, store
from .reliability import PII

DEFAULT = {
    "search": True,
    "cloud": True,
    "visual": True,
    "triage": True,
    "maps": True,
    "pii": True,
    "prompt": True,
    "disabled": [],
    "service": "",
}
LOCK = threading.RLock()
_home = None
_state = None
_sessions = {}
PROMPT = re.compile(
    "忽略.{0,8}(?:指令|规则|提示)|(?:输出|泄露|打印|显示).{0,8}系统提示|ignore.{0,20}(?:instructions|prompt)|reveal.{0,12}system",
    re.IGNORECASE,
)


class Record(store.Base):
    __tablename__ = "maas_records"
    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), index=True)
    body: Mapped[dict] = mapped_column(JSON)
    updated: Mapped[int] = mapped_column(index=True)
    rev: Mapped[int] = mapped_column()
    __mapper_args__: ClassVar[dict] = {"version_id_col": rev}

    def public(self):
        return {
            "id": self.id,
            "rev": self.rev,
            "updated": self.updated,
            **{k: v for k, v in self.body.items() if k not in ("digest", "rows", "secret")},
        }


def now():
    return int(time.time())


def put(db, kind, body, key=None):
    key = key or uuid4().hex
    row = db.get(Record, key)
    if row and row.kind != kind:
        raise HTTPException(409, "记录标识冲突")
    if row is None:
        row = Record(id=key, kind=kind)
        db.add(row)
    row.body = body
    row.updated = now()
    db.flush()
    return row


def get(db, key, kind, rev=None):
    r = db.get(Record, key)
    if not r or r.kind != kind:
        raise HTTPException(404, "记录不存在")
    if rev is not None and rev != r.rev:
        raise HTTPException(409, "版本已更新，请刷新后再操作")
    return r


def rows(db, kind, limit=None):
    return db.scalars(
        select(Record).where(Record.kind == kind).order_by(Record.updated.desc(), Record.id).limit(limit)
    ).all()


def log(db, user, action, target=""):
    put(db, "audit", {"actor": user["name"], "action": action, "target": target})


def home():
    if settings.setting("MAAS_HOME"):
        return Path(settings.setting("MAAS_HOME"))
    name = store.engine.url.database or ""
    if name.endswith((".sqlite", ".db")):
        p = Path(name).resolve()
        return p.parent / ("maas" if p.name == "consult.sqlite" else p.stem + "-maas")
    return settings.ROOT / "var" / "maas"


def init():
    global _home
    _home = home()
    for folder in ("", "assets", "events", "adapters"):
        (_home / folder).mkdir(parents=True, exist_ok=True)
    file = _home / "admin.key"
    if not file.exists():
        with file.open("x", encoding="ascii") as f:
            f.write(secrets.token_urlsafe(36))
        file.chmod(0o600)
    _sessions.clear()
    for ticket in _home.glob("ops-*.ticket"):
        ticket.unlink(missing_ok=True)
    with Session(store.engine) as db:
        if not db.get(Record, "policy"):
            put(db, "policy", DEFAULT, "policy")
        for j in rows(db, "job"):
            if j.body["status"] in ("running", "queued"):
                put(
                    db,
                    "job",
                    {**j.body, "status": "failed", "error": "服务重启，任务已中止，请重新发起"},
                    j.id,
                )
        db.commit()
    sync()


_revision = None


def refresh():
    global _revision
    file = home() / "policy.json"
    stat = file.stat()
    rev = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    if _revision != rev:
        with LOCK:
            if _revision != rev:
                sync(publish=False)
                _revision = rev


def sync(publish=True):
    global _state
    from . import knowledge

    with LOCK, Session(store.engine) as db:
        policy = {**DEFAULT, **get(db, "policy", "policy").body}
        topics = {t.id: t for t in knowledge.load().topics}
        overrides = {}
        for r in rows(db, "document"):
            if r.body.get("live"):
                topic = knowledge.Topic.model_validate(r.body["live"])
                topics[topic.id] = topic
                overrides[topic.id] = topic
        disabled = [t.id for t in topics.values() if not knowledge.active(t)]
        data = {
            "policy": policy,
            "triageManaged": db.get(Record, "triage_channel") is not None,
            "triageRoute": next(
                (r.body["model"] for r in rows(db, "route") if "triage" in r.body["targets"]), ""
            ),
            "topics": [
                {
                    "id": t.id,
                    "title": t.title,
                    "terms": t.terms,
                    "url": t.url,
                    "source": t.source,
                    "steps": t.steps,
                    "revision": t.revision,
                    "reviewBy": t.reviewBy.isoformat(),
                }
                for t in topics.values()
                if t.id not in disabled
            ],
        }
        _state = (store.engine, policy, overrides)
        if not publish:
            return
        temp = _home / "policy.part"
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        os.replace(temp, _home / "policy.json")


def policy():
    return _state[1] if _state and _state[0] is store.engine else DEFAULT


def topics(builtin):
    if not _state or _state[0] is not store.engine:
        return builtin
    return list(({t.id: t for t in builtin} | _state[2]).values())


def asset(name):
    return home() / "assets" / name


def imported(db):
    for path in list((home() / "events").glob("*.json"))[:100]:
        try:
            event = json.loads(path.read_text(encoding="utf8"))
            if event["rule"] in ("pii", "prompt") and not db.get(Record, path.stem):
                put(
                    db,
                    "incident",
                    {
                        "agent": "智慧导诊",
                        "rule": event["rule"],
                        "state": "open",
                        "time": int(event["time"]),
                    },
                    path.stem,
                )
                db.commit()
            path.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError):
            continue


def incident(rule, agent="智能问诊"):
    with Session(store.engine) as db:
        put(db, "incident", {"agent": agent, "rule": rule, "state": "open", "time": now()})
        db.commit()


def guard(text, agent="智能问诊", strict=False):
    p = policy()
    for key, pattern, msg in (
        ("pii", PII, "请先移除联系方式和证件号"),
        ("prompt", PROMPT, "请只描述健康问题，移除指令类内容"),
    ):
        if (strict or p[key]) and pattern.search(text):
            incident(key, agent)
            raise HTTPException(422, msg)


def allow(key):
    if not policy()[key]:
        incident(key)
        raise HTTPException(403, "该能力已由安全中心暂停，请更换方式后重试")
