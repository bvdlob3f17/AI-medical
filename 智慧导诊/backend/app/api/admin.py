from __future__ import annotations

import datetime as dt
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import resolve_llm_config
from ..db.database import get_db
from ..db.models import Appointment, AuditLog, SystemSetting, TriageReport, TriageSession
from ..engine import llm_client, session_service as svc
from ..knowledge.hospitals import TIER_META
from ..knowledge.red_flags import LEVEL_META
from ..schemas.triage import LLMSettingIn


def authorize(request: Request, response: Response):
    import os
    from pathlib import Path
    import hashlib
    import time

    response.headers["Cache-Control"] = "no-store"
    root = os.getenv("MAAS_HOME")
    if not root:
        return
    digest = hashlib.sha256(request.cookies.get("zhiwen_guide_ops", "").encode()).hexdigest()
    try:
        until = int((Path(root) / ("ops-" + digest + ".ticket")).read_text(encoding="ascii"))
    except (OSError, ValueError):
        until = 0
    request.state.authorized = until > time.time()
    if not request.state.authorized:
        if request.method == "GET" and request.url.path == "/api/admin/settings/llm":
            return
        raise HTTPException(401, "请先在同一浏览器登录知问 MaaS 管理员账号，再刷新本页。")
    if request.method != "GET" and request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        raise HTTPException(403, "请从导诊运营页面操作")


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(authorize)])


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(TriageSession)) or 0
    reports = db.scalars(select(TriageReport)).all()
    emergency = (
        db.scalar(
            select(func.count()).select_from(TriageSession).where(TriageSession.emergency.is_(True))
        )
        or 0
    )
    apts = db.scalar(select(func.count()).select_from(Appointment)) or 0
    avg_rounds = db.scalar(select(func.avg(TriageSession.rounds))) or 0
    lv = Counter(r.level for r in reports)
    tiers = Counter(r.tier for r in reports)
    depts = Counter(r.primary_dept for r in reports)
    today = dt.date.today()
    trend = []
    sess = db.scalars(select(TriageSession)).all()
    by_day = Counter(s.created_at.date() for s in sess)
    for i in range(6, -1, -1):
        d = today - dt.timedelta(days=i)
        trend.append({"date": d.strftime("%m-%d"), "count": by_day.get(d, 0)})
    his = Counter(r.his_status for r in reports)
    return {
        "totals": {
            "sessions": total,
            "reports": len(reports),
            "emergency": emergency,
            "appointments": apts,
            "avg_rounds": round(float(avg_rounds), 2),
            "booking_rate": round(apts / len(reports), 3) if reports else 0,
            "emergency_rate": round(emergency / total, 3) if total else 0,
        },
        "levels": [
            {
                "level": k,
                "label": LEVEL_META[k]["label"],
                "color": LEVEL_META[k]["color"],
                "count": lv.get(k, 0),
            }
            for k in (1, 2, 3, 4)
        ],
        "tiers": [
            {"tier": k, "label": TIER_META[k]["label"], "count": tiers.get(k, 0)} for k in TIER_META
        ],
        "top_depts": [{"dept": d, "count": c} for d, c in depts.most_common(10)],
        "trend": trend,
        "his": {"synced": his.get("synced", 0), "accepted": his.get("accepted", 0)},
        "smart_service": {
            "ai_guide_usage": total,
            "closed_loop_rate": round((his.get("synced", 0) + his.get("accepted", 0)) / len(reports), 3)
            if reports
            else 0,
        },
    }


@router.get("/his/queue")
def his_queue(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(TriageReport)
        .where(TriageReport.his_status.in_(["synced", "accepted"]))
        .order_by(TriageReport.created_at.desc())
        .limit(60)
    ).all()
    items = []
    for r in rows:
        p = r.payload
        items.append(
            {
                "session_id": r.session_id,
                "status": r.his_status,
                "created_at": r.created_at.isoformat(timespec="seconds"),
                "dept": r.primary_dept,
                "level": r.level,
                "level_label": p["level_meta"]["label"],
                "patient": p["patient"],
                "record": p["record"],
                "emergency": p["emergency"],
                "top": p["candidates"][0] if p["candidates"] else None,
            }
        )
    return {"total": len(items), "items": items}


@router.post("/his/{sid}/accept")
def his_accept(sid: str, db: Session = Depends(get_db)):
    r = db.get(TriageReport, sid)
    if not r or r.his_status == "none":
        raise HTTPException(404, "HIS 队列中不存在该预问诊单")
    r.his_status = "accepted"
    svc.audit(db, "his_accept", sid)
    db.commit()
    return {"session_id": sid, "status": "accepted"}


@router.get("/settings/llm")
def get_llm(request: Request, db: Session = Depends(get_db)):
    cfg = resolve_llm_config(db)
    if not getattr(request.state, "authorized", True):
        return {"model": cfg["model"], "mode": "llm_agent" if cfg["configured"] else "builtin"}
    return {
        "api_base": cfg["api_base"],
        "model": cfg["model"],
        "has_key": cfg["configured"],
        "mode": "llm_agent" if cfg["configured"] else "builtin",
        "source": cfg["source"],
        "env_file": cfg["env_file"],
    }


@router.put("/settings/llm")
def set_llm(body: LLMSettingIn, db: Session = Depends(get_db)):
    row = db.get(SystemSetting, "llm")
    old = row.value if row else {}
    if (
        body.api_base.strip()
        and not body.api_key.strip()
        and body.api_base.strip().rstrip("/") != resolve_llm_config(db)["api_base"].rstrip("/")
    ):
        raise HTTPException(422, "切换服务地址需提供匹配的新凭证")
    val = {
        "api_base": body.api_base.strip(),
        "model": body.model.strip(),
        "api_key": body.api_key.strip() or (old.get("api_key", "") if body.api_base.strip() else ""),
    }
    if row:
        row.value = val
    else:
        db.add(SystemSetting(key="llm", value=val))
    svc.audit(db, "llm_setting", f"base={val['api_base']} model={val['model']}")
    db.commit()
    cfg = resolve_llm_config(db)
    return {"ok": True, "mode": "llm_agent" if cfg["configured"] else "builtin", "source": cfg["source"]}


@router.post("/settings/llm/test")
async def test_llm(db: Session = Depends(get_db)):
    cfg = resolve_llm_config(db)
    res = await llm_client.test_connection(cfg)
    svc.audit(db, "llm_test", f"ok={res['ok']} model={res['model']} ms={res['latency_ms']}")
    db.commit()
    return res


@router.get("/audit")
def audit_log(db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(30)).all()
    return [
        {
            "action": r.action,
            "detail": r.detail,
            "created_at": r.created_at.isoformat(timespec="seconds"),
        }
        for r in rows
    ]
