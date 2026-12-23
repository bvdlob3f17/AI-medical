"""L4 领域服务：医院微信小程序预约票据签发、核销与回调落库。"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.orm import Session

from ..db.models import Appointment, MiniProgramTicket
from ..integrations import miniprogram_adapter
from ..repositories import appointment_repo
from .hospital_dept_service import slot_ids, slot_label


async def issue_handoff(
    db: Session,
    *,
    session_id: str | None,
    hospital_id: str,
    hospital_name: str,
    dept_name: str,
    doctor_id: str = "",
    doctor_name: str = "",
    slot: str = "",
    fee: int = 0,
) -> dict[str, Any]:
    ticket_id = "MPTK" + uuid.uuid4().hex[:12].upper()
    expires_at = dt.datetime.now() + dt.timedelta(minutes=15)
    chosen_slot = slot if slot in slot_ids() else slot_ids()[0]

    proto = await miniprogram_adapter.build_handoff_protocol(
        ticket=ticket_id,
        hospital_id=hospital_id,
        hospital_name=hospital_name,
        dept_name=dept_name,
        doctor_id=doctor_id,
        slot=chosen_slot,
    )

    tk = MiniProgramTicket(
        ticket=ticket_id,
        session_id=session_id,
        hospital_id=hospital_id,
        hospital_name=hospital_name,
        dept_name=dept_name,
        doctor_id=doctor_id or f"MP_{hospital_id[:8]}",
        doctor_name=doctor_name or f"{dept_name}值班专家",
        slot=chosen_slot,
        fee=fee or 30,
        payload=proto,
        status="issued",
        expires_at=expires_at,
    )
    appointment_repo.create_ticket(db, tk)
    db.flush()

    return {
        "ticket": ticket_id,
        "expires_at": expires_at.isoformat(timespec="seconds"),
        **proto,
        "webhook_callback_spec": {
            "endpoint": "/api/miniprogram/callback",
            "method": "POST",
            "body_schema": {
                "ticket": ticket_id,
                "patient_name": "string",
                "phone": "11位手机号",
                "slot": chosen_slot,
            },
        },
    }


def complete_callback(
    db: Session,
    *,
    ticket_id: str,
    patient_name: str,
    phone: str,
    slot: str | None = None,
) -> dict[str, Any]:
    tk = appointment_repo.get_ticket(db, ticket_id)
    if not tk:
        raise KeyError("小程序授权票据不存在")
    if tk.status == "consumed":
        raise ValueError("该票据已核销，请勿重复提交")
    if appointment_repo.is_ticket_expired(tk):
        tk.status = "expired"
        db.flush()
        raise PermissionError("该票据已过期，请重新发起跳转")

    chosen_slot = slot if (slot and slot in slot_ids()) else (tk.slot or slot_ids()[0])
    booked = appointment_repo.booked_counts(db).get((tk.doctor_id, chosen_slot), 0)
    apt = Appointment(
        id="AP" + uuid.uuid4().hex[:10].upper(),
        session_id=tk.session_id,
        doctor_id=tk.doctor_id,
        hospital_name=tk.hospital_name,
        dept_name=tk.dept_name,
        doctor_name=tk.doctor_name,
        patient_name=patient_name,
        phone=phone,
        slot=chosen_slot,
        fee=tk.fee,
        status="booked",
        channel="miniprogram",
    )
    appointment_repo.create_appointment(db, apt)
    appointment_repo.consume_ticket(db, tk)
    db.flush()
    return {
        "appointment_id": apt.id,
        "ticket": tk.ticket,
        "channel": "miniprogram",
        "queue_no": booked + 1,
        "patient_name": apt.patient_name,
        "phone": apt.phone[:3] + "****" + apt.phone[-4:],
        "doctor": apt.doctor_name,
        "title": "小程序预约专家",
        "dept": apt.dept_name,
        "hospital": apt.hospital_name,
        "address": "医院官方小程序在线取号",
        "slot": chosen_slot,
        "slot_label": slot_label(chosen_slot),
        "fee": apt.fee,
        "status": "booked",
        "tips": "已通过医院小程序通道完成预约，请凭预约号在医院官方小程序或自助机取号就诊。",
    }
