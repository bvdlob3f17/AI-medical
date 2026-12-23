import hashlib
import time
import uuid
from typing import ClassVar

from fastapi import HTTPException
from sqlalchemy import JSON, Index, String, create_engine, delete, event, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from . import knowledge, routing, settings
from .consult import summarize


class Base(DeclarativeBase):
    pass


class Chat(Base):
    __tablename__ = "consultation"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[int] = mapped_column(nullable=False)
    updated: Mapped[int] = mapped_column(index=True)
    turns: Mapped[list] = mapped_column(JSON)
    handoff: Mapped[str | None] = mapped_column(String(64))
    __mapper_args__: ClassVar[dict] = {"version_id_col": version}

    def brief(self):
        return {
            "id": self.id,
            "version": self.version,
            "updated": self.updated,
            "title": self.turns[0]["text"][:40],
            "urgent": self.turns[-1]["urgent"],
        }

    def public(self):
        return dict(
            **self.brief(),
            turns=[
                {
                    **t,
                    "resource": knowledge.present(t.get("resource")),
                    "guide": knowledge.guide_info(t.get("guide")),
                    "saved_link": f"{settings.TRIAGE_WEB}/#consult={t['saved_handoff']}"
                    if t.get("saved_handoff") and not self.turns[-1]["urgent"]
                    else None,
                }
                for t in self.turns
            ],
            facts=summarize(self.turns),
            triage_offer=None if self.handoff else routing.suggest(self.turns),
            link=f"{settings.TRIAGE_WEB}/#consult={self.handoff}" if self.handoff else None,
        )


class Event(Base):
    __tablename__ = "consult_event"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    entity: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(48))
    created: Mapped[int] = mapped_column(index=True)


def make_engine(url):
    if url.startswith("sqlite"):
        engine = create_engine(
            url, hide_parameters=True, connect_args={"timeout": 8, "check_same_thread": False}
        )

        @event.listens_for(engine, "connect")
        def config(conn, _):
            conn.execute("PRAGMA busy_timeout=8000")
            conn.execute("PRAGMA synchronous=NORMAL")

        return engine
    return create_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=int(settings.setting("PILOT_DB_POOL", "12")),
        max_overflow=4,
        pool_timeout=3,
        pool_recycle=900,
        connect_args={
            "connect_timeout": 4,
            "options": "-c statement_timeout=12000 -c lock_timeout=3000",
        },
    )


engine = make_engine(settings.DB)
history_index = Index("ix_consult_owner_updated", Chat.owner, Chat.updated.desc())


def history(db, owner):
    # Project only the two JSON leaves used in the sidebar. Avoid transferring full reports.
    if db.get_bind().dialect.name == "sqlite":
        title = func.json_extract(Chat.turns, "$[0].text")
        urgent = func.json_extract(Chat.turns, "$[#-1].urgent")
    else:
        title = Chat.turns[0]["text"].as_string()
        urgent = Chat.turns[-1]["urgent"].as_boolean()
    stmt = (
        select(Chat.id, Chat.version, Chat.updated, func.substr(title, 1, 40), urgent)
        .where(Chat.owner == owner, Chat.updated >= recent())
        .order_by(Chat.updated.desc(), Chat.id.desc())
        .limit(100)
    )
    return [
        {"id": i, "version": v, "updated": u, "title": t, "urgent": bool(a)}
        for i, v, u, t, a in db.execute(stmt)
    ]


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def audit(db: Session, chat: Chat, action: str):
    db.add(Event(entity=digest(chat.id), action=action, created=int(time.time())))


def recent():
    return int(time.time()) - settings.RETENTION


def purge():
    with Session(engine) as db:
        db.execute(delete(Chat).where(Chat.updated < recent()))
        db.execute(delete(Event).where(Event.created < recent()))
        db.commit()


def get(db: Session, owner: str, sid: uuid.UUID) -> Chat:
    row = db.scalar(
        select(Chat).where(Chat.id == str(sid), Chat.owner == owner, Chat.updated >= recent())
    )
    if row is None:
        raise HTTPException(404, "问诊不存在或已过期。")
    return row
