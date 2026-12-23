from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import visitor
from ..db.models import Appointment, TriageReport, TriageSession
from ..domain.hospital_dept_service import slot_ids, slot_label
from ..engine import session_service as svc
from ..engine.doctor_matcher import match_doctors
from ..knowledge.departments import DEPT_BY_ID
from ..knowledge.hospitals import HOSPITAL_BY_ID, HOSPITALS, TIER_META, get_doctors
from ..repositories import appointment_repo
from ..schemas.triage import AppointmentIn

router = APIRouter(prefix="/guidance", tags=["guidance"])


def booked_counts(db: Session) -> dict[tuple[str, str], int]:
    return appointment_repo.booked_counts(db)


def doctor_slots(doc: dict, booked: dict) -> list[dict]:
    res = []
    for sid in slot_ids():
        rem = max(doc["capacity"] - booked.get((doc["id"], sid), 0), 0)
        res.append({"slot": sid, "label": slot_label(sid), "remaining": rem})
    return res


@router.get("/doctors")
def doctors(dept: str | None = None, session_id: str | None = None, limit: int = Query(8, le=30),
            db: Session = Depends(visitor.scoped_db)):
    booked = booked_counts(db)
    remaining = {d["id"]: sum(x["remaining"] for x in doctor_slots(d, booked)) for d in get_doctors()}
    if session_id:
        visitor.check(db, "session", session_id)
        row = db.get(TriageReport, session_id)
        if not row:
            raise HTTPException(404, "请先生成导诊报告")
        p = row.payload
        names = [c["name"] for c in p["candidates"]]
        items = match_doctors(dept or p["primary_dept"], p["alt_depts"], names,
                              p["referral"]["recommended_tier"], remaining, limit, p["patient"]["hospital_type"])
    else:
        if not dept or dept not in DEPT_BY_ID:
            raise HTTPException(400, "请提供有效的 dept 或 session_id")
        items = match_doctors(dept, [], [], "tertiary", remaining, limit)
    doc_map = {d["id"]: d for d in get_doctors()}
    for it in items:
        it["slots"] = doctor_slots(doc_map[it["id"]], booked)
    return {"total": len(items), "items": items}


@router.get("/appointments")
def list_appointments(session_id: str | None = None, limit: int = Query(50, ge=1, le=100),
                      db: Session = Depends(visitor.scoped_db)):
    rows = appointment_repo.list_appointments(db, session_id=session_id, limit=limit)
    doc_map = {d["id"]: d for d in get_doctors()}
    items = []
    for r in rows:
        d = doc_map.get(r.doctor_id)
        h_name = r.hospital_name or (HOSPITAL_BY_ID[d["hospital_id"]]["name"] if d else "合作医院")
        dept_name = r.dept_name or (d["dept"] if d else "全科医学科")
        doc_name = r.doctor_name or (d["name"] if d else "值班专家")
        items.append({
            "appointment_id": r.id,
            "session_id": r.session_id,
            "doctor_id": r.doctor_id,
            "doctor": doc_name,
            "title": d["title"] if d else "专科医师",
            "dept": dept_name,
            "hospital": h_name,
            "patient_name": r.patient_name,
            "phone": r.phone[:3] + "****" + r.phone[-4:] if len(r.phone) >= 7 else r.phone,
            "slot": r.slot,
            "slot_label": slot_label(r.slot) if "-" in r.slot else r.slot,
            "fee": r.fee,
            "status": r.status or "booked",
            "channel": r.channel or "in_app",
            "created_at": r.created_at.isoformat(timespec="seconds"),
        })
    return {"total": len(items), "items": items}


@router.delete("/appointments/{apt_id}")
def cancel_appointment(apt_id: str, db: Session = Depends(visitor.scoped_db)):
    r = appointment_repo.get_appointment(db, apt_id)
    if not r:
        raise HTTPException(404, "挂号记录不存在")
    if r.status == "cancelled":
        return {"appointment_id": apt_id, "status": "cancelled"}
    r.status = "cancelled"
    svc.audit(db, "appointment_cancel", apt_id)
    db.commit()
    return {"appointment_id": apt_id, "status": "cancelled"}


@router.post("/appointments")
def book(body: AppointmentIn, db: Session = Depends(visitor.scoped_db)):
    if body.slot not in slot_ids():
        raise HTTPException(400, "号源时段无效")
    visitor.check(db, "session", body.session_id)
    if body.session_id and not db.get(TriageSession, body.session_id):
        raise HTTPException(404, "会话不存在")

    doc = next((d for d in get_doctors() if d["id"] == body.doctor_id), None)
    if doc:
        cap = doc["capacity"]
        h = HOSPITAL_BY_ID[doc["hospital_id"]]
        hospital_name = body.hospital_name or h["name"]
        address = h["address"]
        dept_name = body.dept_name or doc["dept"]
        doctor_name = body.doctor_name or doc["name"]
        title = doc["title"]
        fee = body.fee if body.fee is not None else doc["fee"]
    elif body.doctor_id.startswith("MD_") and body.hospital_name and body.dept_name:
        cap = 8
        hospital_name = body.hospital_name
        address = "凭电子预约凭证到院自助机或导诊台取号"
        dept_name = body.dept_name
        doctor_name = body.doctor_name or f"{body.dept_name}专家"
        title = "专科专家"
        fee = body.fee if body.fee is not None else 50
    else:
        raise HTTPException(404, "医生不存在")

    booked = booked_counts(db).get((body.doctor_id, body.slot), 0)
    if booked >= cap:
        raise HTTPException(409, "该时段号源已满，请选择其他时段")

    apt = Appointment(
        id="AP" + uuid.uuid4().hex[:10].upper(),
        session_id=body.session_id,
        doctor_id=body.doctor_id,
        hospital_name=hospital_name,
        dept_name=dept_name,
        doctor_name=doctor_name,
        patient_name=body.patient_name,
        phone=body.phone,
        slot=body.slot,
        fee=fee,
        status="booked",
        channel=body.channel,
    )
    appointment_repo.create_appointment(db, apt)
    svc.audit(db, "appointment", f"{apt.id} {body.doctor_id} {body.slot}")
    db.commit()
    return {
        "appointment_id": apt.id,
        "queue_no": booked + 1,
        "patient_name": apt.patient_name,
        "phone": apt.phone[:3] + "****" + apt.phone[-4:],
        "doctor": doctor_name,
        "title": title,
        "dept": dept_name,
        "hospital": hospital_name,
        "address": address,
        "slot": body.slot,
        "slot_label": slot_label(body.slot),
        "fee": fee,
        "status": "booked",
        "channel": body.channel,
        "tips": "请提前 30 分钟携带身份证/医保卡到院取号，如需取消可在挂号记录中一键退号。",
    }


@router.get("/hospitals")
def hospitals(tier: str | None = None):
    items = [h for h in HOSPITALS if not tier or h["tier"] == tier]
    return {"tiers": [{"id": k, **v} for k, v in TIER_META.items()], "items": items}
