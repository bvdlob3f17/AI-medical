"""分级诊疗决策：四级急诊分级 + 机构层级推荐。"""
from __future__ import annotations

from ..knowledge.departments import DEPT_BY_ID
from ..knowledge.hospitals import HOSPITALS, TIER_META, hospital_has_dept
from ..knowledge.red_flags import LEVEL_META

POLICY = [
    "基层首诊：常见病、多发病、慢性病优先到社区卫生服务中心就诊。",
    "急慢分治：急危重症直达三级医院，病情稳定后下转基层康复管理。",
    "双向转诊：基层无法明确诊治时，可经转诊通道转至上级医院。",
    "上下联动：三级医院与基层机构共享检查检验结果，减少重复检查。",
]


def decide_tier(level: int, top_tier: str, emergency: bool) -> str:
    if emergency or level <= 2:
        return "tertiary"
    if level == 3 and top_tier == "community":
        return "secondary"  # 急症病人至少二级医院具备处置条件
    return top_tier


def recommend_hospitals(primary_dept: str, tier: str, hospital_type: str | None = None, limit: int = 3) -> list[dict]:
    pool = [h for h in HOSPITALS if h["tier"] == tier and hospital_has_dept(h, primary_dept)]
    if not pool and tier == "specialty":
        pool = [h for h in HOSPITALS if h["tier"] == "tertiary"]
    if hospital_type and hospital_type != "general":
        pool.sort(key=lambda h: (h["type"] != hospital_type, h["distance_km"]))
    else:
        pool.sort(key=lambda h: h["distance_km"])
    return pool[:limit]


def build_referral(level: int, top_tier: str, emergency: bool, primary_dept: str, hospital_type: str | None) -> dict:
    tier = decide_tier(level, top_tier, emergency)
    tiers = []
    for key, meta in sorted(TIER_META.items(), key=lambda kv: kv[1]["order"]):
        tiers.append({
            "tier": key,
            "label": meta["label"],
            "note": meta["note"],
            "recommended": key == tier,
            "hospitals": recommend_hospitals(primary_dept, key, hospital_type),
        })
    reason = {
        1: "Ⅰ级濒危：直接送往三级医院急诊/抢救室，拨打 120。",
        2: "Ⅱ级危重：尽快前往三级医院急诊，勿延误。",
        3: "Ⅲ级急症：建议当天就诊，" + TIER_META[tier]["label"] + "具备相应诊疗条件。",
        4: "Ⅳ级非急症：可预约门诊，" + ("基层首诊更便捷。" if tier == "community" else TIER_META[tier]["label"] + "更匹配。"),
    }[level]
    return {
        "level": level,
        "level_meta": LEVEL_META[level],
        "recommended_tier": tier,
        "reason": reason,
        "tiers": tiers,
        "policy": POLICY,
        "dept_category": DEPT_BY_ID.get(primary_dept, {}).get("category"),
    }
