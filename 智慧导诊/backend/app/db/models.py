from __future__ import annotations

import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now() -> dt.datetime:
    return dt.datetime.now()


class VisitorGrant(Base):
    """Unassigned legacy records remain inaccessible from patient routes."""
    __tablename__ = "visitor_grant"
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    key: Mapped[str] = mapped_column(String(96), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)


class TriageSession(Base):
    __tablename__ = "triage_session"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)
    hospital_type: Mapped[str] = mapped_column(String(32), default="general")
    state: Mapped[str] = mapped_column(String(16), default="need_info")
    level: Mapped[int] = mapped_column(Integer, default=4)
    emergency: Mapped[bool] = mapped_column(Boolean, default=False)
    positives: Mapped[list] = mapped_column(JSON, default=list)
    negatives: Mapped[list] = mapped_column(JSON, default=list)
    asked: Mapped[list] = mapped_column(JSON, default=list)
    rounds: Mapped[int] = mapped_column(Integer, default=0)
    chief: Mapped[str] = mapped_column(Text, default="")
    duration: Mapped[str | None] = mapped_column(String(32), nullable=True)
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_state: Mapped[dict] = mapped_column(JSON, default=dict)
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, index=True)

    messages: Mapped[list["TriageMessage"]] = relationship(back_populates="session", cascade="all, delete-orphan",
                                                           order_by="TriageMessage.id")


class ConsultReceipt(Base):
    """跨应用接续的幂等凭据。与会话同一事务写入。"""
    __tablename__ = "consult_receipt"

    request_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("triage_session.id"), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64))


class TriageMessage(Base):
    __tablename__ = "triage_message"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("triage_session.id"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # user / assistant / system
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)

    session: Mapped[TriageSession] = relationship(back_populates="messages")


class TriageReport(Base):
    __tablename__ = "triage_report"

    session_id: Mapped[str] = mapped_column(ForeignKey("triage_session.id"), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)
    primary_dept: Mapped[str] = mapped_column(String(64), index=True)
    level: Mapped[int] = mapped_column(Integer, default=4)
    tier: Mapped[str] = mapped_column(String(16), default="community")
    his_status: Mapped[str] = mapped_column(String(16), default="none")  # none / synced / accepted
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, index=True)


class Appointment(Base):
    __tablename__ = "appointment"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    session_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    doctor_id: Mapped[str] = mapped_column(String(32), index=True)
    hospital_name: Mapped[str] = mapped_column(String(128), default="")
    dept_name: Mapped[str] = mapped_column(String(64), default="")
    doctor_name: Mapped[str] = mapped_column(String(64), default="")
    patient_name: Mapped[str] = mapped_column(String(32))
    phone: Mapped[str] = mapped_column(String(20))
    slot: Mapped[str] = mapped_column(String(24), index=True)  # 2026-12-17-AM
    fee: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="booked")  # booked / cancelled
    channel: Mapped[str] = mapped_column(String(16), default="in_app")  # in_app / miniprogram
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, index=True)


class MiniProgramTicket(Base):
    __tablename__ = "miniprogram_ticket"

    ticket: Mapped[str] = mapped_column(String(32), primary_key=True)
    session_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    hospital_id: Mapped[str] = mapped_column(String(64))
    hospital_name: Mapped[str] = mapped_column(String(128))
    dept_name: Mapped[str] = mapped_column(String(64))
    doctor_id: Mapped[str] = mapped_column(String(32), default="")
    doctor_name: Mapped[str] = mapped_column(String(64), default="")
    slot: Mapped[str] = mapped_column(String(24), default="")
    fee: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="issued")  # issued / consumed / expired
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(48))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class SystemSetting(Base):
    __tablename__ = "system_setting"

    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
