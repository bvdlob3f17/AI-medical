"""L6 数据仓储层：预约挂号与微信小程序票据存取。"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import visitor
from ..db.models import Appointment, MiniProgramTicket


def booked_counts(db: Session) -> dict[tuple[str, str], int]:
    rows = db.execute(
        select(Appointment.doctor_id, Appointment.slot, func.count())
        .where(Appointment.status != "cancelled")
        .group_by(Appointment.doctor_id, Appointment.slot)
    ).all()
    return {(r[0], r[1]): r[2] for r in rows}


def list_appointments(db: Session, session_id: str | None = None, limit: int = 50) -> list[Appointment]:
    stmt = visitor.restrict(db, select(Appointment), "appointment", Appointment.id)
    if session_id:
        stmt = stmt.where(Appointment.session_id == session_id)
    stmt = stmt.order_by(Appointment.created_at.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def get_appointment(db: Session, apt_id: str) -> Appointment | None:
    return db.get(Appointment, apt_id)


def create_appointment(db: Session, apt: Appointment) -> Appointment:
    visitor.bind(db, "appointment", apt.id)
    db.add(apt)
    db.flush()
    return apt


def create_ticket(db: Session, tk: MiniProgramTicket) -> MiniProgramTicket:
    visitor.bind(db, "ticket", tk.ticket)
    db.add(tk)
    db.flush()
    return tk


def get_ticket(db: Session, ticket_id: str) -> MiniProgramTicket | None:
    return db.get(MiniProgramTicket, ticket_id)


def consume_ticket(db: Session, tk: MiniProgramTicket) -> MiniProgramTicket:
    tk.status = "consumed"
    db.flush()
    return tk


def is_ticket_expired(tk: MiniProgramTicket) -> bool:
    return dt.datetime.now() > tk.expires_at
