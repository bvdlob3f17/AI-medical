"""会话服务：整合 L3 多意图编排（挂号找医院 vs 5-Agent 症状推理）与 L6 持久化。"""
from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy.orm import Session

from ..application import triage_workflow as wf
from ..core.config import resolve_llm_config
from ..core import maas
from ..db.models import AuditLog, TriageMessage, TriageReport, TriageSession
from ..knowledge.diseases import DISEASES
from ..knowledge.repository import disease_public
from ..knowledge.symptoms import SYMPTOMS
from .agent_pipeline import run_triage_pipeline
from .llm_adapter import template_summary
from .nlp_extractor import extract_symptoms
from .orchestrator import analyze, build_record


def audit(db: Session, action: str, detail: str = "") -> None:
    db.add(AuditLog(action=action, detail=detail[:500]))


def get_llm_cfg(db: Session) -> dict:
    return resolve_llm_config(db)


def new_session(db: Session, age, gender, hospital_type, demo=False, created_at=None) -> TriageSession:
    s = TriageSession(
        id=uuid.uuid4().hex[:16],
        age=age,
        gender=gender,
        hospital_type=hospital_type or "general",
        positives=[],
        negatives=[],
        asked=[],
        ai_state={},
        demo=demo,
    )
    if created_at:
        s.created_at = created_at
    db.add(s)
    db.flush()
    return s


def add_message(db: Session, s: TriageSession, role: str, content: str, meta: dict | None = None) -> None:
    if role=="assistant" and not s.emergency and (meta or {}).get("recommended_depts"):
        ref=maas.reference([SYMPTOMS[x]["name"] for x in s.positives if x in SYMPTOMS])
        if ref:
            meta={**meta,"learning":ref}
    db.add(TriageMessage(session_id=s.id, role=role, content=content, meta=meta or {}))


def _sync_intake_to_session(s: TriageSession, res: dict) -> None:
    intake = res.get("intake")
    if not intake:
        return
    s.positives = intake["positives"]
    s.negatives = intake["negatives"]
    if intake.get("age") is not None and s.age is None:
        s.age = intake["age"]
    if intake.get("gender") and not s.gender:
        s.gender = intake["gender"]
    ex = intake.get("extracted")
    if ex:
        if ex.temperature and not s.temperature:
            s.temperature = ex.temperature
        if ex.duration and not s.duration:
            s.duration = ex.duration
    s.ai_state = {
        **(s.ai_state or {}),
        "opqrst": res.get("opqrst") or {},
        "free_findings": intake.get("free_findings") or [],
        "llm_red_flags": intake.get("llm_red_flags") or [],
        "last_result": _compact_result(res),
    }


def _compact_result(res: dict) -> dict:
    keys = (
        "state", "emergency", "level", "level_meta", "red_flags", "next_question",
        "candidates", "primary_dept", "alt_depts", "dept_note", "dept_scores",
        "referral", "exams", "confidence", "engine_mode", "model_name", "opqrst",
        "clinical_reasoning", "quick_options", "rag_citations", "care_advice",
        "patient_summary", "soap_note", "agent_trace",
    )
    return {k: res.get(k) for k in keys}


def ingest_text(db: Session, s: TriageSession, text: str) -> None:
    ex = extract_symptoms(text)
    add_message(db, s, "user", text)
    pos = list(s.positives)
    neg = list(s.negatives)
    for sid in ex.positives:
        if sid not in pos:
            pos.append(sid)
        if sid in neg:
            neg.remove(sid)
    for sid in ex.negatives:
        if sid not in neg and sid not in pos:
            neg.append(sid)
    s.positives, s.negatives = pos, neg
    if ex.age is not None and s.age is None:
        s.age = ex.age
    if ex.gender and not s.gender:
        s.gender = ex.gender
    if ex.temperature:
        s.temperature = ex.temperature
    if ex.duration and not s.duration:
        s.duration = ex.duration
    s.chief = (s.chief + "；" if s.chief else "") + text.strip()


def ingest_symptoms(db: Session, s: TriageSession, ids: list[str]) -> None:
    names = []
    pos = list(s.positives)
    for sid in ids:
        if sid in SYMPTOMS:
            if sid not in pos:
                pos.append(sid)
            names.append(SYMPTOMS[sid]["name"])
    s.positives = pos
    if names:
        text = "（人体图选择）" + "、".join(names)
        add_message(db, s, "user", text)
        s.chief = (s.chief + "；" if s.chief else "") + "、".join(names)


def answer_question(db: Session, s: TriageSession, symptom_id: str, answer: str) -> None:
    name = SYMPTOMS[symptom_id]["name"]
    label = {"yes": "有", "no": "没有", "unknown": "不确定"}[answer]
    add_message(db, s, "user", f"{name}：{label}")
    asked = list(s.asked)
    if symptom_id not in asked:
        asked.append(symptom_id)
    s.asked = asked
    if answer == "yes" and symptom_id not in s.positives:
        s.positives = [*s.positives, symptom_id]
    elif answer == "no" and symptom_id not in s.negatives:
        s.negatives = [*s.negatives, symptom_id]
    s.rounds += 1


QUICK_STEPS = 2


def quick_result(db: Session, s: TriageSession, source: str, result: dict | None = None) -> dict:
    """确认选科和回答快捷选项仅运行本地规则。自由输入仍可切回完整问诊。"""
    if result is None:
        result = analyze(s.positives, s.negatives, s.age, s.gender, s.hospital_type,
                         s.asked, s.rounds, force_finish=s.rounds >= QUICK_STEPS or s.positives == ["checkup"])
    s.state, s.level, s.emergency = result["state"], result["level"], result["emergency"]
    reason = ""
    meta = {"source": source}
    if s.emergency:
        reply = assistant_reply(s, result)
    elif s.positives:
        dept = result["primary_dept"]
        reason = "根据已确认的" + "、".join(SYMPTOMS[x]["name"] for x in s.positives)
        meta["recommended_depts"] = [
            {"dept": dept, "reason": reason, "primary": True, "action_text": dept + "挂号"}
        ]
        reply = f"{reason}，可先考虑{dept}。请以医院分诊为准。"
    else:
        reply = "请补充具体不适、部位和持续时间，方便进一步选科。"
    add_message(db, s, "assistant", reply, meta)
    result.update(engine_mode="builtin", model_name="", clinical_reasoning=reason,
                  quick_options=["有", "没有", "不确定"] if result.get("next_question") else [],
                  rag_citations=[], agent_trace=[], opqrst={})
    s.ai_state = {"last_result": _compact_result(result), "quick": source}
    db.flush()
    db.refresh(s)
    return result


def run_analysis(s: TriageSession, force_finish: bool = False) -> dict:
    cached = (s.ai_state or {}).get("last_result")
    if cached and not force_finish:
        return cached
    base = analyze(list(s.positives), list(s.negatives), s.age, s.gender, s.hospital_type,
                   list(s.asked), s.rounds, force_finish)
    base.setdefault("engine_mode", "builtin")
    base.setdefault("model_name", "")
    base.setdefault("opqrst", (s.ai_state or {}).get("opqrst") or {})
    base.setdefault("clinical_reasoning", "")
    base.setdefault("quick_options", ["有", "没有", "不确定"] if base.get("next_question") else [])
    base.setdefault("rag_citations", [])
    base.setdefault("care_advice", "")
    base.setdefault("soap_note", None)
    base.setdefault("agent_trace", [])
    return base


def assistant_reply(s: TriageSession, res: dict) -> str:
    st = res["state"]
    if st == "need_info":
        return "您好，我是讯医智导 AI 导诊助手。请描述您哪里不舒服（如：发烧咳嗽三天、胸闷心慌、肚子疼等），也可以点击人体图选择部位。"
    if st == "emergency":
        top = res["red_flags"][0] if res["red_flags"] else None
        msg = top["advice"] if top else "您的情况可能较为紧急，请尽快前往急诊就医。"
        return f"⚠️ 【{res['level_meta']['label']}·{res['level_meta']['zone']}】{msg}"
    if st == "asking":
        if res.get("followup_message"):
            return res["followup_message"]
        return res["next_question"]["text"] + "（请选择：有 / 没有 / 不确定）"
    if res.get("patient_summary"):
        return res["patient_summary"]
    return f"信息已足够，为您生成导诊建议：建议挂「{res['primary_dept']}」，病情分级：{res['level_meta']['label']}。"


def public_state(s: TriageSession, res: dict) -> dict:
    current={(t["id"],t["revision"]) for t in maas.snapshot()["topics"] if t["reviewBy"]>=maas.date.today().isoformat()}
    def visible(meta):
        ref=meta.get("learning")
        if ref and (res["emergency"] or (ref.get("id"),ref.get("revision")) not in current):
            return {k:v for k,v in meta.items() if k!="learning"}
        return meta
    return {
        "session_id": s.id,
        "state": res["state"],
        "emergency": res["emergency"],
        "level": res["level"],
        "level_meta": res["level_meta"],
        "red_flags": res["red_flags"],
        "positives": [{"id": x, "name": SYMPTOMS[x]["name"]} for x in s.positives if x in SYMPTOMS],
        "negatives": [{"id": x, "name": SYMPTOMS[x]["name"]} for x in s.negatives if x in SYMPTOMS],
        "next_question": res.get("next_question"),
        "candidates": res.get("candidates", []),
        "primary_dept": res.get("primary_dept", "全科医学科"),
        "alt_depts": res.get("alt_depts", []),
        "confidence": res.get("confidence", 0.0),
        "rounds": s.rounds,
        "age": s.age,
        "gender": s.gender,
        "hospital_type": s.hospital_type,
        "engine_mode": res.get("engine_mode", "builtin"),
        "model_name": res.get("model_name", ""),
        "opqrst": res.get("opqrst") or (s.ai_state or {}).get("opqrst") or {},
        "clinical_reasoning": res.get("clinical_reasoning", ""),
        "quick_options": res.get("quick_options", []),
        "rag_citations": res.get("rag_citations", []),
        "agent_trace": res.get("agent_trace", []),
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "meta": visible(m.meta or {}),
                "created_at": m.created_at.isoformat(),
            }
            for m in s.messages
        ],
    }


async def process_pipeline(
    db: Session,
    s: TriageSession,
    *,
    latest_text: str = "",
    force_finish: bool = False,
    skip_intake: bool = False,
    count_round: bool = False,
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    """运行多意图导诊编排（挂号找医院 vs 5 节点症状推理）并写入消息与元卡片。"""
    if maas.violation(latest_text):
        signs=extract_symptoms(latest_text)
        risk=analyze(list(dict.fromkeys([*s.positives,*signs.positives])),list(s.negatives),signs.age or s.age,s.gender,s.hospital_type,list(s.asked),s.rounds,force_finish=True)
        if risk["emergency"] or s.emergency:
            return quick_result(db,s,"direct",risk if risk["emergency"] else s.ai_state["last_result"])
        from fastapi import HTTPException
        raise HTTPException(422,"请移除个人联系方式、证件号和指令类内容再试。")
    prev_last = (s.ai_state or {}).get("last_result") or {}
    is_booking, book_dept = wf.detect_booking_intent(latest_text, prev_last.get("primary_dept"))
    if is_booking:
        # 混合输入可能同时含有危险信号，必须先判断，再决定能否查医院。
        signs = extract_symptoms(latest_text)
        if prev_last.get("emergency") or signs.positives:
            pos = list(dict.fromkeys([*s.positives, *signs.positives]))
            risk = analyze(pos, list(s.negatives), signs.age or s.age, s.gender,
                           s.hospital_type, list(s.asked), s.rounds, force_finish=True)
            if prev_last.get("emergency") or risk["emergency"]:
                ingest_text(db, s, latest_text)
                return quick_result(db, s, (s.ai_state or {}).get("quick") or "direct",
                                    prev_last if prev_last.get("emergency") else risk)
    elif (s.ai_state or {}).get("quick"):
        s.ai_state = {k: v for k, v in s.ai_state.items() if k != "quick"}

    if latest_text.strip():
        add_message(db, s, "user", latest_text.strip())
        if not is_booking:
            s.chief = (s.chief + "；" if s.chief else "") + latest_text.strip()
        if count_round and not is_booking:
            s.rounds += 1
    db.commit()

    if is_booking and not prev_last.get("emergency"):
        booked = await wf.handle_booking_turn(
            dept=book_dept or "全科医学科",
            city=city,
            lat=lat,
            lon=lon,
            prev_state=prev_last,
        )
        if prev_last:
            # 查医院属于服务操作，保留原科室和进行中的选答，不能覆盖医学状态。
            add_message(db, s, "assistant", booked["reply"], meta=booked["meta"])
            audit(db, "booking_guide", f"{s.id} {booked['target_dept']} {booked['city']}")
            db.flush()
            db.refresh(s)
            return {**prev_last, "service_only": True}
        base = analyze(
            list(s.positives), list(s.negatives), s.age, s.gender, s.hospital_type, list(s.asked), s.rounds, True
        )
        base["primary_dept"] = booked["target_dept"]
        base.update(state="ready", next_question=None, quick_options=[])
        base.setdefault("emergency", False)
        base.setdefault("level", 4)
        base.setdefault("level_meta", {"label": "Ⅳ级 非急症", "zone": "绿区", "color": "green", "wait": "常规门诊", "desc": "可预约门诊"})
        base.setdefault("red_flags", [])
        base["agent_trace"] = booked["meta"]["analysis"]["trace"]
        cfg = get_llm_cfg(db)
        base.setdefault("engine_mode", "llm_agent" if cfg.get("configured") else "builtin")
        base.setdefault("model_name", cfg.get("model", ""))
        s.ai_state = {**(s.ai_state or {}), "last_result": _compact_result(base)}
        add_message(db, s, "assistant", booked["reply"], meta=booked["meta"])
        audit(db, "booking_guide", f"{s.id} {booked['target_dept']} {booked['city']}")
        db.flush()
        db.refresh(s)
        return base

    msgs = [{"role": m.role, "content": m.content} for m in s.messages]
    cfg = get_llm_cfg(db)
    db.commit()  # release the connection before model I/O
    res = await run_triage_pipeline(
        cfg=cfg,
        messages=msgs,
        latest_text=latest_text,
        positives=list(s.positives),
        negatives=list(s.negatives),
        age=s.age,
        gender=s.gender,
        hospital_type=s.hospital_type,
        asked=list(s.asked),
        rounds=s.rounds,
        prev_ai_state=s.ai_state or {},
        force_finish=force_finish,
        skip_intake=skip_intake,
    )
    _sync_intake_to_session(s, res)
    s.state, s.level, s.emergency = res["state"], res["level"], res["emergency"]
    msg_meta = wf.build_message_meta_from_pipeline(res) if res["state"] != "need_info" else {}
    add_message(db, s, "assistant", assistant_reply(s, res), meta=msg_meta)
    db.flush()
    db.refresh(s)
    return res


async def build_report(db: Session, s: TriageSession, res: dict | None = None) -> dict:
    if res is None:
        cached = (s.ai_state or {}).get("last_result")
        if cached and cached.get("state") in ("ready", "emergency"):
            res = cached
        else:
            res = run_analysis(s, force_finish=True)

    record = build_record(list(s.positives), list(s.negatives), s.age, s.gender, s.chief, s.duration,
                          s.temperature, res)
    soap = res.get("soap_note") or {
        "subjective": record["history"],
        "objective": f"性别/年龄：{'男' if s.gender=='male' else ('女' if s.gender=='female' else '未知')} {s.age or '未知'}岁；"
                     f"体温：{s.temperature or '未测'}；阳性：{', '.join(record['positives']) or '无'}；"
                     f"否认：{', '.join(record['negatives']) or '无'}",
        "assessment": record["ai_impression"],
        "plan": f"建议挂「{res['primary_dept']}」；拟行检查：{'、'.join(res.get('exams') or []) or '由接诊医生评估'}",
    }
    record["soap"] = soap

    details = []
    for c in res.get("candidates", [])[:3]:
        did = c.get("disease_id")
        if did in DISEASES:
            details.append(disease_public(DISEASES[did]) | {"prob": c["prob"]})
    if not details:
        for cit in res.get("rag_citations", [])[:3]:
            if cit["disease_id"] in DISEASES:
                details.append(disease_public(DISEASES[cit["disease_id"]]))

    eng_mode = res.get("engine_mode", "builtin")
    payload = {
        "session_id": s.id,
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "patient": {"age": s.age, "gender": s.gender, "hospital_type": s.hospital_type},
        "state": res["state"],
        "emergency": res["emergency"],
        "level": res["level"],
        "level_meta": res["level_meta"],
        "red_flags": res.get("red_flags", []),
        "candidates": res.get("candidates", []),
        "primary_dept": res["primary_dept"],
        "alt_depts": res.get("alt_depts", []),
        "dept_note": res.get("dept_note"),
        "dept_scores": res.get("dept_scores", []),
        "referral": res["referral"],
        "exams": res.get("exams", []),
        "confidence": res.get("confidence", 0.0),
        "record": record,
        "soap_note": soap,
        "education": details,
        "rag_citations": res.get("rag_citations", []),
        "clinical_reasoning": res.get("clinical_reasoning", ""),
        "care_advice": res.get("care_advice", ""),
        "opqrst": res.get("opqrst") or (s.ai_state or {}).get("opqrst") or {},
        "agent_trace": res.get("agent_trace", []),
        "positive_names": [SYMPTOMS[x]["name"] for x in s.positives if x in SYMPTOMS],
        "disclaimer": "本结果由 AI 辅助生成，仅供就医参考，不能替代医生诊断。如症状加重或出现紧急情况请立即就医。",
        "engine": "llm" if eng_mode == "llm_agent" else "builtin",
        "engine_mode": eng_mode,
        "model_name": res.get("model_name", ""),
    }
    payload["summary"] = res.get("patient_summary") or template_summary(payload)

    row = db.get(TriageReport, s.id)
    if row:
        status = row.his_status
        row.payload, row.primary_dept, row.level, row.tier = (
            payload, res["primary_dept"], res["level"], res["referral"]["recommended_tier"])
        row.his_status = status
    else:
        db.add(TriageReport(session_id=s.id, payload=payload, primary_dept=res["primary_dept"], level=res["level"],
                            tier=res["referral"]["recommended_tier"]))
    s.state = "reported" if not res["emergency"] else "emergency"
    audit(db, "report", f"{s.id} {res['primary_dept']} L{res['level']} ({eng_mode})")
    db.flush()
    return payload
