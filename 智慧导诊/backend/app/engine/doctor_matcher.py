"""医患多因子加权匹配。

score = 0.40·科室匹配 + 0.25·擅长病种命中 + 0.15·职称 + 0.10·号源 + 0.10·医院层级适配
"""
from __future__ import annotations

from ..knowledge.departments import DEPT_BY_ID
from ..knowledge.hospitals import HOSPITAL_BY_ID, get_doctors

W_DEPT, W_SPEC, W_TITLE, W_SLOT, W_TIER = 0.40, 0.25, 0.15, 0.10, 0.10


def match_doctors(primary_dept: str, alt_depts: list[str], disease_names: list[str],
                  recommended_tier: str, remaining: dict[str, int], limit: int = 8,
                  hospital_type: str | None = None) -> list[dict]:
    res = []
    cat = DEPT_BY_ID.get(primary_dept, {}).get("category")
    for doc in get_doctors():
        if doc["dept"] == primary_dept:
            ds = 1.0
        elif doc["dept"] in alt_depts:
            ds = 0.6
        elif DEPT_BY_ID[doc["dept"]]["category"] == cat:
            ds = 0.3
        else:
            continue
        hit = 0.0
        for dn in disease_names[:3]:
            if any(dn in sp or sp in dn for sp in doc["specialties"]):
                hit = max(hit, 1.0)
        spec = hit if hit else (0.2 if ds == 1.0 else 0.0)
        slots = remaining.get(doc["id"], 0)
        slot_score = min(slots / 6.0, 1.0)
        h = HOSPITAL_BY_ID[doc["hospital_id"]]
        tier_score = 1.0 if h["tier"] == recommended_tier else 0.4
        if hospital_type and hospital_type != "general" and h["type"] == hospital_type:
            tier_score = min(1.0, tier_score + 0.3)
        score = W_DEPT * ds + W_SPEC * spec + W_TITLE * doc["title_score"] + W_SLOT * slot_score + W_TIER * tier_score
        res.append({
            **{k: doc[k] for k in ("id", "name", "title", "dept", "hospital_id", "specialties", "intro", "fee")},
            "hospital_name": h["name"],
            "hospital_tier": h["tier"],
            "remaining_slots": slots,
            "score": round(score, 3),
            "match_percent": round(min(score / 0.95, 1.0) * 100),
            "reasons": _reasons(ds, hit, doc, slots, h, recommended_tier),
        })
    res.sort(key=lambda x: -x["score"])
    return res[:limit]


def _reasons(ds, hit, doc, slots, h, tier) -> list[str]:
    r = []
    if ds == 1.0:
        r.append(f"科室匹配：{doc['dept']}")
    if hit:
        r.append("擅长领域与疑似病情匹配")
    r.append(doc["title"])
    if slots > 0:
        r.append(f"近期有号源（{slots}）")
    if h["tier"] == tier:
        r.append("医院层级符合分级诊疗推荐")
    return r
