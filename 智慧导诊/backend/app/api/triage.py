from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import visitor
from ..db.models import TriageReport, TriageSession
from ..engine import session_service as svc
from ..knowledge.departments import HOSPITAL_TYPES
from ..knowledge.symptoms import SYMPTOMS
from ..repositories import triage_repo
from ..schemas.triage import AnswerIn, CreateSession, MessageIn

router = APIRouter(prefix="/triage", tags=["triage"])


def _get(db: Session, sid: str) -> TriageSession:
    s = db.get(TriageSession, sid)
    if not s:
        raise HTTPException(404, "会话不存在")
    return s


def _ready_report(s: TriageSession, res: dict) -> bool:
    return not res.get("service_only") and res["state"] in ("ready", "emergency") and bool(
        s.positives or (s.ai_state or {}).get("free_findings")
    )


@router.get("/sessions")
def list_sessions(limit: int = Query(25, ge=1, le=60), db: Session = Depends(visitor.scoped_db)):
    rows = triage_repo.list_sessions(db, limit=limit)
    items = []
    for s in rows:
        last = (s.ai_state or {}).get("last_result") or {}
        items.append({
            "session_id": s.id,
            "chief": s.chief or "新导诊会话",
            "state": s.state,
            "level": s.level,
            "emergency": s.emergency,
            "primary_dept": last.get("primary_dept") or "待评估",
            "created_at": s.created_at.isoformat(timespec="seconds"),
        })
    return {"total": len(items), "items": items}


@router.post("/sessions")
async def create_session(body: CreateSession, db: Session = Depends(visitor.scoped_db)):
    if body.hospital_type not in HOSPITAL_TYPES:
        raise HTTPException(400, "不支持的医院类型")
    bad = [x for x in body.symptoms if x not in SYMPTOMS]
    if bad:
        raise HTTPException(400, f"未知症状: {bad}")
    s = svc.new_session(db, body.age, body.gender, body.hospital_type)
    visitor.bind(db, "session", s.id)
    svc.audit(db, "session_create", s.id)
    if body.symptoms:
        svc.ingest_symptoms(db, s, body.symptoms)
    if not body.symptoms and not body.text:
        svc.add_message(
            db, s, "assistant",
            "您好，我是讯医智导 AI 导诊助手。请描述您哪里不舒服（如：发烧咳嗽三天、胸闷心慌、肚子疼等），也可以点击人体图选择部位。",
        )
        s.state = "need_info"
        res = svc.run_analysis(s)
    elif (body.text and not body.symptoms and len(body.text) <= 64
          and re.search(r"(挂|看|去|选)(什么|哪一?个?|啥)科(室)?(合适|好)?[呀吗啊呢？?！!。 ]*$", body.text)
          and not re.search(r"怎么|为什么|药|治疗|严重|报告|检查|如何", body.text)):
        from ..core.reliability import PII
        if PII.search(body.text):
            res = await svc.process_pipeline(db,s,latest_text=body.text)
        else:
            svc.ingest_text(db, s, body.text)
            res = svc.quick_result(db, s, "direct")
        if not res["emergency"]:
            from ..core.maas import guard
            guard(body.text)
    else:
        res = await svc.process_pipeline(
            db, s,
            latest_text=body.text or "",
            skip_intake=bool(body.symptoms and not body.text),
            count_round=False,
            city=body.city,
            lat=body.lat,
            lon=body.lon,
        )
        if _ready_report(s, res):
            await svc.build_report(db, s, res)
    db.commit()
    return svc.public_state(s, res)


@router.get("/sessions/{sid}")
def get_session(sid: str, db: Session = Depends(visitor.scoped_db)):
    s = _get(db, sid)
    return svc.public_state(s, svc.run_analysis(s))


@router.post("/sessions/{sid}/messages")
async def post_message(sid: str, body: MessageIn, db: Session = Depends(visitor.scoped_db)):
    s = _get(db, sid)
    res = await svc.process_pipeline(
        db, s,
        latest_text=body.text,
        count_round=True,
        city=body.city,
        lat=body.lat,
        lon=body.lon,
    )
    if _ready_report(s, res):
        await svc.build_report(db, s, res)
    db.commit()
    return svc.public_state(s, res)


@router.post("/sessions/{sid}/answer")
async def answer(sid: str, body: AnswerIn, db: Session = Depends(visitor.scoped_db)):
    s = _get(db, sid)
    if body.symptom_id not in SYMPTOMS and body.symptom_id != "_llm_followup":
        raise HTTPException(400, "未知症状")
    if source := (s.ai_state or {}).get("quick"):
        question = (s.ai_state["last_result"].get("next_question") or {})
        if body.symptom_id != question.get("symptom_id"):
            raise HTTPException(409, "追问已变化，请刷新后再回答")
        svc.answer_question(db, s, body.symptom_id, body.answer)
        res = svc.quick_result(db, s, source)
        db.commit()
        return svc.public_state(s, res)
    if body.symptom_id == "_llm_followup":
        label = {"yes": "是的，有此情况", "no": "没有", "unknown": "不确定"}[body.answer]
        res = await svc.process_pipeline(db, s, latest_text=label, count_round=True)
    else:
        svc.answer_question(db, s, body.symptom_id, body.answer)
        res = await svc.process_pipeline(db, s, skip_intake=True)
    if _ready_report(s, res):
        await svc.build_report(db, s, res)
    db.commit()
    return svc.public_state(s, res)


@router.post("/sessions/{sid}/finish")
async def finish(sid: str, db: Session = Depends(visitor.scoped_db)):
    s = _get(db, sid)
    if not s.positives and not (s.ai_state or {}).get("free_findings"):
        raise HTTPException(400, "尚未提供任何症状，无法生成报告")
    res = await svc.process_pipeline(db, s, force_finish=True, skip_intake=True)
    payload = await svc.build_report(db, s, res)
    db.commit()
    return payload


@router.get("/sessions/{sid}/report")
async def get_report(sid: str, db: Session = Depends(visitor.scoped_db)):
    s = _get(db, sid)
    row = db.get(TriageReport, sid)
    if row:
        return row.payload | {"his_status": row.his_status}
    if not s.positives and not (s.ai_state or {}).get("free_findings"):
        raise HTTPException(404, "报告尚未生成")
    payload = await svc.build_report(db, s)
    db.commit()
    return payload | {"his_status": "none"}


@router.post("/sessions/{sid}/his-sync")
def his_sync(sid: str, db: Session = Depends(visitor.scoped_db)):
    _get(db, sid)
    row = db.get(TriageReport, sid)
    if not row:
        raise HTTPException(404, "请先生成导诊报告")
    if row.his_status == "none":
        row.his_status = "synced"
        svc.audit(db, "his_sync", sid)
    db.commit()
    return {"session_id": sid, "his_status": row.his_status}
