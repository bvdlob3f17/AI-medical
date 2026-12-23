"""L6 数据仓储层：会话与消息存取。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import visitor
from ..db.models import ConsultReceipt, TriageSession


def list_sessions(db: Session, limit: int = 30, include_demo: bool = False) -> list[TriageSession]:
    public = select(TriageSession).where(TriageSession.id.not_in(select(ConsultReceipt.session_id)))
    public = visitor.restrict(db, public, "session", TriageSession.id)
    stmt = public
    if not include_demo:
        stmt = stmt.where(TriageSession.demo.is_(False))
    stmt = stmt.order_by(TriageSession.created_at.desc()).limit(limit)
    rows = list(db.scalars(stmt).all())
    if not rows and not include_demo:
        rows = list(db.scalars(public.order_by(TriageSession.created_at.desc()).limit(10)).all())
    return rows


def get_session(db: Session, sid: str) -> TriageSession | None:
    return db.get(TriageSession, sid)
