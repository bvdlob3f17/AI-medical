"""知识库内存索引与检索服务。"""
from __future__ import annotations

from .departments import DEPARTMENTS, DEPT_BY_ID, HOSPITAL_TYPES, dept_available
from .diseases import DISEASES, SOURCE_BY_CATEGORY
from .hospitals import HOSPITAL_BY_ID, HOSPITALS, TIER_META, get_doctors
from .red_flags import LEVEL_META, RED_FLAGS
from .symptoms import BODY_ZONES, SYMPTOMS, symptoms_by_zone


def disease_source(d: dict) -> str:
    cat = DEPT_BY_ID.get(d["dept"], {}).get("category", "内科")
    return SOURCE_BY_CATEGORY.get(cat, SOURCE_BY_CATEGORY["内科"])


def disease_public(d: dict, brief: bool = False) -> dict:
    base = {
        "id": d["id"], "name": d["name"], "icd10": d["icd10"], "dept": d["dept"],
        "level": d["level"], "tier": d["tier"],
    }
    if brief:
        return base
    return {
        **base,
        "overview": d["overview"], "care": d["care"], "medication": d["medication"],
        "exams": d["exams"], "source": disease_source(d),
        "symptoms": [{"id": s, "name": SYMPTOMS[s]["name"], "weight": p} for s, p in
                     sorted(d["symptoms"].items(), key=lambda x: -x[1])],
    }


def search_diseases(q: str | None = None, dept: str | None = None) -> list[dict]:
    items = []
    for d in DISEASES.values():
        if dept and d["dept"] != dept:
            continue
        if q:
            hay = d["name"] + d["icd10"] + d["dept"] + "".join(SYMPTOMS[s]["name"] for s in d["symptoms"])
            if q not in hay and q.lower() not in hay.lower():
                continue
        items.append(disease_public(d, brief=True))
    return items


def list_departments(q: str | None = None, hospital_type: str | None = None, category: str | None = None) -> list[dict]:
    res = []
    for d in DEPARTMENTS:
        if q and q not in d["name"] and q not in d["category"]:
            continue
        if category and d["category"] != category:
            continue
        if hospital_type and not dept_available(d["id"], hospital_type):
            continue
        res.append(d)
    return res


def validate_integrity() -> list[str]:
    """返回完整性错误列表（空表示通过）。"""
    errs: list[str] = []
    if len(DEPARTMENTS) != 169:
        errs.append(f"departments={len(DEPARTMENTS)}")
    if len({d["id"] for d in DEPARTMENTS}) != len(DEPARTMENTS):
        errs.append("duplicate department id")
    for d in DISEASES.values():
        if d["dept"] not in DEPT_BY_ID:
            errs.append(f"disease {d['id']} bad dept {d['dept']}")
        if d["level"] not in (1, 2, 3, 4):
            errs.append(f"disease {d['id']} bad level")
        if d["tier"] not in TIER_META:
            errs.append(f"disease {d['id']} bad tier")
        for s, p in d["symptoms"].items():
            if s not in SYMPTOMS:
                errs.append(f"disease {d['id']} bad symptom {s}")
            if not 0 < p < 1:
                errs.append(f"disease {d['id']} bad prob {s}")
    for r in RED_FLAGS:
        for g in r["groups"]:
            for s in g:
                if s not in SYMPTOMS:
                    errs.append(f"redflag {r['id']} bad symptom {s}")
        if r["dept"] not in DEPT_BY_ID:
            errs.append(f"redflag {r['id']} bad dept")
    for doc in get_doctors():
        if doc["dept"] not in DEPT_BY_ID:
            errs.append(f"doctor {doc['id']} bad dept")
        if doc["hospital_id"] not in HOSPITAL_BY_ID:
            errs.append(f"doctor {doc['id']} bad hospital")
    return errs


__all__ = [
    "DEPARTMENTS", "DEPT_BY_ID", "HOSPITAL_TYPES", "dept_available", "DISEASES", "HOSPITALS",
    "HOSPITAL_BY_ID", "TIER_META", "get_doctors", "LEVEL_META", "RED_FLAGS", "BODY_ZONES",
    "SYMPTOMS", "symptoms_by_zone", "disease_public", "search_diseases", "list_departments",
    "validate_integrity", "disease_source",
]
