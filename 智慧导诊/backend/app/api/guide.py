"""问诊页的无状态选科与按需接续。快速路径不经过模型、报告和地图。"""

import hashlib
from functools import lru_cache
from copy import deepcopy
import re
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import visitor
from ..db.models import ConsultReceipt, TriageSession
from ..engine import session_service as svc
from ..engine.nlp_extractor import extract_symptoms
from ..engine.orchestrator import analyze
from ..knowledge.symptoms import SYMPTOMS

router = APIRouter(prefix="/triage", tags=["guide"])
MAX_STEPS = svc.QUICK_STEPS


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symptom_id: str = Field(min_length=1, max_length=64)
    answer: Literal["yes", "no", "unknown"]


class GuideIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    hospital_type: Literal["general"] = "general"
    text: str = Field(min_length=1, max_length=1000)
    answers: list[Pick] = Field(default_factory=list, max_length=MAX_STEPS)


class Question(BaseModel):
    symptom_id: str
    text: str


class GuideOut(BaseModel):
    emergency: bool
    department: str | None
    signals: list[str]
    question: Question | None


@lru_cache(maxsize=512)
def _common(positive, negative, hospital, asked, step, force):
    # Only symptom dictionary ids, never patient free text, sex, age or session details.
    return analyze(list(positive),list(negative),None,None,hospital,list(asked),step,force_finish=force)


def evaluate(body: GuideIn):
    ex = extract_symptoms(body.text)
    pos, neg, asked = list(ex.positives), list(ex.negatives), []
    if "checkup" in pos and re.search("异常|报告|偏高|偏低", body.text):
        pos.remove("checkup")
    # 服务端逐步重放，确保客户端不能自行指定科室或注入无关症状。
    for step in range(len(body.answers) + 1):
        force = step >= MAX_STEPS or pos == ["checkup"]
        if ex.age is None and ex.gender is None and len(pos)+len(neg)<=4:
            result = deepcopy(_common(tuple(pos),tuple(neg),body.hospital_type,tuple(asked),step,force))
        else:
            result = analyze(pos,neg,ex.age,ex.gender,body.hospital_type,asked,step,force_finish=force)
        if step == len(body.answers):
            break
        pick = body.answers[step]
        if (result["next_question"] or {}).get("symptom_id") != pick.symptom_id:
            raise HTTPException(409, "追问已变化，请重新核对描述")
        asked.append(pick.symptom_id)
        if pick.answer == "yes":
            pos.append(pick.symptom_id)
        elif pick.answer == "no":
            neg.append(pick.symptom_id)
    if not result["emergency"]:
        from ..core.maas import guard
        guard(body.text)
    question = result["next_question"]
    preview = GuideOut(
        emergency=result["emergency"],
        department=result["primary_dept"] if pos and not result["emergency"] else None,
        signals=[SYMPTOMS[s]["name"] for s in pos],
        question=Question(**question) if question else None,
    )
    return preview, result, ex, pos, neg, asked


@router.post("/guide")
def guide(body: GuideIn) -> GuideOut:
    return evaluate(body)[0]


@router.post("/handoffs")
def handoff(
    body: GuideIn, idempotency_key: str = Header(pattern="^[a-f0-9]{64}$"), db: Session = Depends(visitor.scoped_db)
) -> dict[str, str]:
    fingerprint = hashlib.sha256(body.model_dump_json().encode()).hexdigest()

    def replay(receipt: ConsultReceipt):
        visitor.check(db, "session", receipt.session_id)
        if receipt.content_hash != fingerprint:
            raise HTTPException(409, "接续内容发生变化，请重新核对")
        return {"session_id": receipt.session_id}

    prior = db.get(ConsultReceipt, idempotency_key)
    if prior:
        return replay(prior)
    preview, result, ex, pos, neg, asked = evaluate(body)
    if preview.emergency:
        raise HTTPException(409, "可能存在紧急情况，请立即联系急救服务")
    s = svc.new_session(db, ex.age, ex.gender, body.hospital_type)
    s.chief, s.duration, s.temperature = body.text, ex.duration, ex.temperature
    s.positives, s.negatives, s.asked, s.rounds = pos, neg, asked, len(asked)
    svc.add_message(db, s, "user", body.text)
    for pick in body.answers:
        label = {"yes": "有", "no": "没有", "unknown": "不确定"}[pick.answer]
        svc.add_message(db, s, "user", f"{SYMPTOMS[pick.symptom_id]['name']}：{label}")
    svc.quick_result(db, s, "consult", result)
    visitor.bind(db, "session", s.id)
    svc.audit(db, "consult_handoff", s.id)
    db.add(ConsultReceipt(request_key=idempotency_key, session_id=s.id, content_hash=fingerprint))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        prior = db.get(ConsultReceipt, idempotency_key)
        if prior:
            return replay(prior)
        raise
    return {"session_id": s.id}


class Update(BaseModel):
    emergency: bool
    department: str | None


@router.get("/handoffs/{sid}/status")
def status(sid: str, db: Session = Depends(visitor.scoped_db)) -> Update:
    # 只允许接续会话返回科室与急危标记，不传递续问、位置或挂号信息。
    s = db.scalar(select(TriageSession).join(ConsultReceipt).where(TriageSession.id == sid))
    if not s:
        raise HTTPException(404, "接续会话不存在")
    result = svc.run_analysis(s)
    emergency = bool(result["emergency"])
    return Update(
        emergency=emergency,
        department=(
            result.get("primary_dept") if not emergency and result["state"] != "need_info" else None
        ),
    )
