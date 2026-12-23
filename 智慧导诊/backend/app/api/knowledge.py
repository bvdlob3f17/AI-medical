from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..knowledge import repository as kb
from ..knowledge.departments import CATEGORIES, HOSPITAL_TYPES
from ..knowledge.diseases import DISEASES
from ..knowledge.symptoms import BODY_ZONES, SYMPTOMS, symptoms_by_zone

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/meta")
def meta():
    return {
        "hospital_types": [{"id": k, "label": v["label"]} for k, v in HOSPITAL_TYPES.items()],
        "categories": list(CATEGORIES.keys()),
        "counts": {"departments": len(kb.DEPARTMENTS), "symptoms": len(SYMPTOMS), "diseases": len(DISEASES),
                   "red_flags": len(kb.RED_FLAGS), "doctors": len(kb.get_doctors()), "hospitals": len(kb.HOSPITALS)},
        "quick_complaints": [
            "发烧38.6度咳嗽三天有黄痰，不胸痛", "突发剧烈压榨性胸痛向左肩放射伴大汗淋漓",
            "上腹痛反酸烧心，饭后胀", "尿频尿急尿痛两天", "5岁孩子发烧，手心脚心起疹子",
            "头痛恶心，怕光，反复发作", "腰痛伴腿麻，弯腰加重", "失眠两周，情绪低落",
        ],
        "common_symptoms": ["fever", "cough", "headache", "abd_pain", "chest_pain", "dizziness", "diarrhea", "rash"],
    }


@router.get("/departments")
def departments(q: str | None = None, hospital_type: str | None = None, category: str | None = None):
    items = kb.list_departments(q, hospital_type, category)
    return {"total": len(items), "items": items}


@router.get("/symptoms")
def symptoms(q: str | None = None):
    items = [{"id": s["id"], "name": s["name"], "parts": s["parts"]} for s in SYMPTOMS.values()
             if not q or q in s["name"] or any(q in t for t in s["synonyms"])]
    return {"total": len(items), "items": items}


@router.get("/body-parts")
def body_parts():
    return [{"id": z["id"], "label": z["label"], "views": z["views"], "symptoms": symptoms_by_zone(z["id"])}
            for z in BODY_ZONES]


@router.get("/diseases")
def diseases(q: str | None = None, dept: str | None = None, limit: int = Query(60, le=200)):
    items = kb.search_diseases(q, dept)
    return {"total": len(items), "items": items[:limit]}


@router.get("/diseases/{did}")
def disease_detail(did: str):
    d = DISEASES.get(did)
    if not d:
        raise HTTPException(404, "疾病不存在")
    return kb.disease_public(d)
