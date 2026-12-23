"""L4 领域服务：将真实地图 MCP 医院与模拟推荐科室/排班医生号源融合。"""
from __future__ import annotations

import datetime as dt
import hashlib
import random
from typing import Any

from sqlalchemy.orm import Session

from ..knowledge.departments import DEPARTMENTS, DEPT_BY_ID
from ..knowledge.diseases import DISEASES
from ..repositories import appointment_repo

SLOT_LABEL = {"AM": "上午", "PM": "下午"}
_SURNAMES = list("王李张刘陈杨黄赵周吴徐孙马朱胡郭何林高罗郑梁谢宋")
_GIVEN = ["建国", "文华", "志强", "明辉", "海燕", "秀英", "伟", "静", "磊", "敏", "婷", "浩然", "子轩", "雅琴", "春生"]


def slot_ids(days: int = 3) -> list[str]:
    today = dt.date.today()
    out = []
    for i in range(1, days + 1):
        d = today + dt.timedelta(days=i)
        out += [f"{d.isoformat()}-AM", f"{d.isoformat()}-PM"]
    return out


def slot_label(slot: str) -> str:
    d, half = slot.rsplit("-", 1)
    wd = "一二三四五六日"[dt.date.fromisoformat(d).weekday()]
    return f"{d[5:]} 周{wd}{SLOT_LABEL[half]}"


def hospital_mock_depts(hospital_name: str, focus_dept: str | None = None) -> list[str]:
    """为任意真实医院生成合理的模拟开放科室列表（优先包含患者推荐科室）。"""
    base = ["全科医学科", "内科", "心血管内科", "呼吸内科", "消化内科", "普通外科", "骨科", "体检中心"]
    if "妇幼" in hospital_name:
        base = ["妇科", "产科", "儿科", "新生儿科", "儿童保健科", "计划生育科", "体检中心"]
    elif "口腔" in hospital_name or "牙科" in hospital_name:
        base = ["口腔科", "牙体牙髓科", "牙周科", "口腔颌面外科", "口腔正畸科", "口腔种植科"]
    elif "肿瘤" in hospital_name:
        base = ["肿瘤科", "肿瘤内科", "肿瘤外科", "放疗科", "胸部肿瘤科", "腹部肿瘤科", "体检中心"]
    elif "中医" in hospital_name:
        base = ["中医科", "中医内科", "中医外科", "中医骨伤科", "针灸科", "推拿科", "体检中心"]
    elif "精神" in hospital_name:
        base = ["精神科", "心理科", "临床心理科", "睡眠医学科"]
    elif "儿童" in hospital_name:
        base = ["儿科", "小儿呼吸科", "小儿消化科", "儿童保健科", "新生儿科"]
    elif "眼科" in hospital_name or "眼耳鼻喉" in hospital_name:
        base = ["眼科", "耳鼻咽喉科", "眼底病科", "青光眼科", "白内障科"]
    else:
        base = ["呼吸内科", "心血管内科", "消化内科", "肝胆外科", "神经内科", "骨科", "普通外科",
                "泌尿外科", "内分泌科", "妇科", "儿科", "眼科", "耳鼻咽喉科", "皮肤科", "体检中心", "全科医学科"]

    out = []
    if focus_dept and focus_dept in DEPT_BY_ID and _dept_supports(hospital_name, focus_dept):
        out.append(focus_dept)
    for d in base:
        if d in DEPT_BY_ID and d not in out:
            out.append(d)
    return out[:12]


def _dept_supports(hospital_name: str, dept: str) -> bool:
    if not dept:
        return True
    category = DEPT_BY_ID.get(dept, {}).get("category")
    if "儿童" in hospital_name and category != "儿科":
        return False
    if "眼科" in hospital_name and category != "眼科":
        return False
    if "肿瘤" in hospital_name and category != "肿瘤" and dept != "体检中心":
        return False
    if any(word in hospital_name for word in ("口腔", "牙科")) and category != "口腔":
        return False
    if "精神" in hospital_name and DEPT_BY_ID.get(dept, {}).get("category") not in ("精神心理", "神经专科"):
        return False
    if "妇幼" in hospital_name and DEPT_BY_ID.get(dept, {}).get("category") not in ("妇产", "儿科", "医技其他"):
        return False
    return True


def enrich_hospitals_with_depts(
    hospitals: list[dict[str, Any]],
    focus_dept: str | None = None,
    mode: str = "dept",
) -> list[dict[str, Any]]:
    enriched = []
    for h in hospitals:
        depts = hospital_mock_depts(h["name"], focus_dept)
        has_focus = bool(focus_dept and focus_dept in depts and _dept_supports(h["name"], focus_dept))
        seed = int(hashlib.md5(f"{h['id']}:{focus_dept}".encode()).hexdigest()[:6], 16)
        mock_slots = 8 + (seed % 18) if (has_focus or not focus_dept) else (seed % 5)
        enriched.append({
            **h,
            "recommended_depts": depts,
            "target_dept": focus_dept if has_focus else depts[0],
            "supports_target_dept": has_focus,
            "mock_available_slots": mock_slots,
            "is_simulated_dept": True,
        })
    if focus_dept and mode == "dept":
        enriched.sort(key=lambda x: (not x["supports_target_dept"], x["distance_km"]))
    return enriched


def simulated_doctors_for_hospital(
    db: Session,
    *,
    hospital_id: str,
    hospital_name: str,
    dept: str,
) -> list[dict[str, Any]]:
    """为任意真实医院 + 模拟科室生成确定性可预约医生列表，并与数据库实时余号绑定。"""
    if dept not in DEPT_BY_ID:
        dept = DEPARTMENTS[0]["id"]
    booked = appointment_repo.booked_counts(db)
    specs = [d["name"] for d in DISEASES.values() if d["dept"] == dept][:4] or [f"{dept}常见病诊治"]
    hhash = hashlib.md5(f"{hospital_id}:{dept}".encode()).hexdigest()[:6].upper()
    rng = random.Random(int(hhash, 16))
    titles = [("主任医师", 80), ("副主任医师", 50), ("主治医师", 25)]
    docs = []
    for idx, (title, fee) in enumerate(titles):
        doc_id = f"MD_{hhash}_{idx + 1}"
        name = rng.choice(_SURNAMES) + rng.choice(_GIVEN)
        cap = 5 + rng.randint(0, 3)
        slots = []
        for sid in slot_ids():
            rem = max(cap - booked.get((doc_id, sid), 0), 0)
            slots.append({"slot": sid, "label": slot_label(sid), "remaining": rem})
        docs.append({
            "id": doc_id,
            "name": name,
            "title": title,
            "dept": dept,
            "hospital_id": hospital_id,
            "hospital_name": hospital_name,
            "specialties": specs[:3],
            "fee": fee,
            "remaining_slots": sum(s["remaining"] for s in slots),
            "slots": slots,
            "is_simulated": True,
        })
    return docs
