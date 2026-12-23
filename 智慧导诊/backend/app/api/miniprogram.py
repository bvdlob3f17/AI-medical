"""L2 接口网关：医院微信小程序预约对接接口（ticket 签发与回调核销）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import visitor
from ..domain import miniprogram_service as mp_svc
from ..engine import session_service as svc
from ..schemas.triage import MiniProgramCallbackIn, MiniProgramHandoffIn

router = APIRouter(prefix="/miniprogram", tags=["miniprogram"])


@router.post("/handoff")
async def handoff(body: MiniProgramHandoffIn, db: Session = Depends(visitor.scoped_db)):
    visitor.check(db, "session", body.session_id)
    res = await mp_svc.issue_handoff(
        db,
        session_id=body.session_id,
        hospital_id=body.hospital_id,
        hospital_name=body.hospital_name,
        dept_name=body.dept_name,
        doctor_id=body.doctor_id,
        doctor_name=body.doctor_name,
        slot=body.slot,
        fee=body.fee,
    )
    svc.audit(db, "miniprogram_handoff", f"{res['ticket']} {body.hospital_name} {body.dept_name}")
    db.commit()
    return res


@router.post("/callback")
def callback(body: MiniProgramCallbackIn, db: Session = Depends(visitor.scoped_db)):
    visitor.check(db, "ticket", body.ticket)
    try:
        res = mp_svc.complete_callback(
            db,
            ticket_id=body.ticket,
            patient_name=body.patient_name,
            phone=body.phone,
            slot=body.slot,
        )
    except KeyError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(409, str(e))
    except PermissionError as e:
        raise HTTPException(410, str(e))
    svc.audit(db, "miniprogram_callback", f"{res['appointment_id']} {body.ticket}")
    db.commit()
    return res
