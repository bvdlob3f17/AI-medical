"""多轮导诊编排：红标 → 贝叶斯 → 信息增益 → 报告（纯函数，无数据库依赖）。"""
from __future__ import annotations

from ..knowledge.departments import DEPT_BY_ID, dept_available
from ..knowledge.diseases import DISEASES
from ..knowledge.red_flags import LEVEL_META
from ..knowledge.symptoms import SYMPTOMS
from . import bayesian_engine as bay
from .red_flag_engine import evaluate_red_flags, red_flag_level
from .tiered_referral import build_referral

PED_CATS_TO_PEDS = {"内科": "儿科", "内科亚专科": "儿科", "心血管专科": "儿科", "神经专科": "儿科",
                    "外科": "小儿外科"}
URGENT_PROB = 0.25

TCM_MAP = {"内科": "中医内科", "内科亚专科": "中医内科", "心血管专科": "中医内科", "神经专科": "中医内科",
           "急诊": "中医内科", "外科": "中医外科", "妇产": "中医妇科", "儿科": "中医儿科", "皮肤": "中医皮肤科"}


def _tcm_dept(dept: str) -> str:
    if dept == "骨科" or dept in ("脊柱外科", "关节外科", "创伤骨科", "手外科"):
        return "中医骨伤科"
    if dept in ("肛肠外科",):
        return "中医肛肠科"
    cat = DEPT_BY_ID[dept]["category"]
    return TCM_MAP.get(cat, "中医科")


def adjust_dept(dept: str, age: int | None, hospital_type: str) -> tuple[str, str | None]:
    """按年龄与医院类型修正科室，返回(科室, 提示)。"""
    note = None
    cat = DEPT_BY_ID[dept]["category"]
    if age is not None and age <= 14 and cat in PED_CATS_TO_PEDS:
        dept = PED_CATS_TO_PEDS[cat]
        note = "患者为儿童，建议至儿科就诊。"
    if hospital_type == "tcm" and DEPT_BY_ID[dept]["category"] != "中医":
        western = dept
        dept = _tcm_dept(dept)
        note = f"当前选择中医医院，已匹配中医对应科室（对应西医科室：{western}）。"
    elif not dept_available(dept, hospital_type):
        note = f"当前所选医院类型不设「{dept}」，建议前往综合医院就诊。"
    return dept, note


def analyze(positives: list[str], negatives: list[str], age: int | None, gender: str | None,
            hospital_type: str, asked: list[str], rounds: int, force_finish: bool = False) -> dict:
    hits = evaluate_red_flags(positives, age)
    rf_level = red_flag_level(hits)
    post = bay.posterior(positives, negatives, age, gender) if positives else []

    # ---- 候选疾病
    candidates = []
    for did, p in post[:6]:
        d = DISEASES[did]
        candidates.append({"disease_id": did, "name": d["name"], "icd10": d["icd10"], "prob": round(p, 4),
                           "dept": d["dept"], "level": d["level"]})

    # ---- 分级
    disease_level = 4
    if post:
        disease_level = DISEASES[post[0][0]]["level"]
        for did, p in post[:6]:
            if p >= URGENT_PROB:
                disease_level = min(disease_level, DISEASES[did]["level"])
    level = min(rf_level or 4, disease_level)
    emergency = bool(hits) or level <= 2

    # ---- 科室聚合
    dept_prob: dict[str, float] = {}
    for did, p in post:
        dept_prob[DISEASES[did]["dept"]] = dept_prob.get(DISEASES[did]["dept"], 0.0) + p
    ranked = sorted(dept_prob.items(), key=lambda x: -x[1])
    primary_raw = ranked[0][0] if ranked else "全科医学科"
    if hits and (rf_level == 1 or not ranked or level <= 2):
        primary_raw = hits[0]["dept"]
    if emergency and not hits:
        primary_raw = DISEASES[post[0][0]]["dept"] if post else "急诊科"
    alt_raw = [d for d, _ in ranked if d != primary_raw][:3]
    primary, dept_note = adjust_dept(primary_raw, age, hospital_type)
    alternatives = []
    for d in alt_raw:
        ad, _ = adjust_dept(d, age, hospital_type)
        if ad != primary and ad not in alternatives:
            alternatives.append(ad)

    # ---- 下一问
    nq = None
    ig = None
    if positives and not emergency:
        best = bay.next_question(post, set(asked) | set(positives) | set(negatives))
        if best:
            ig = best[1]
            nq = {"symptom_id": best[0], "text": bay.symptom_question(best[0]), "gain": round(best[1], 4)}
    converged = bool(positives) and (force_finish or emergency or bay.should_stop(post, rounds, ig))
    if converged:
        nq = None

    if not positives:
        state = "need_info"
    elif emergency:
        state = "emergency"
    elif converged:
        state = "ready"
    else:
        state = "asking"

    top = DISEASES[post[0][0]] if post else None
    referral = build_referral(level, top["tier"] if top else "community", emergency, primary, hospital_type)
    exams: list[str] = []
    for did, _ in post[:3]:
        for e in DISEASES[did]["exams"]:
            if e not in exams:
                exams.append(e)

    return {
        "state": state,
        "emergency": emergency,
        "level": level,
        "level_meta": LEVEL_META[level],
        "red_flags": hits,
        "next_question": nq,
        "candidates": candidates,
        "primary_dept": primary,
        "alt_depts": alternatives,
        "dept_note": dept_note,
        "dept_scores": [{"dept": d, "prob": round(p, 4)} for d, p in ranked[:5]],
        "referral": referral,
        "exams": exams[:6],
        "confidence": round(post[0][1], 4) if post else 0.0,
        "entropy": round(bay.entropy([p for _, p in post[:30]]), 3) if post else None,
    }


def build_record(positives: list[str], negatives: list[str], age: int | None, gender: str | None,
                 chief: str, duration: str | None, temperature: float | None, result: dict) -> dict:
    g = {"male": "男", "female": "女"}.get(gender or "", "性别未知")
    pos = [SYMPTOMS[s]["name"] for s in positives]
    neg = [SYMPTOMS[s]["name"] for s in negatives]
    age_s = f"{age}岁" if age is not None else "年龄未知"
    hpi = f"患者，{g}，{age_s}。主诉：{chief or '、'.join(pos)}。"
    if duration:
        hpi += f"病程约{duration}。"
    if temperature:
        hpi += f"自测体温 {temperature}℃。"
    hpi += f"现有症状：{'、'.join(pos) or '无'}。"
    if neg:
        hpi += f"否认：{'、'.join(neg)}。"
    top = result["candidates"][0] if result["candidates"] else None
    return {
        "chief_complaint": chief or "、".join(pos),
        "history": hpi,
        "positives": pos,
        "negatives": neg,
        "ai_impression": f"{top['name']}（ICD-10 {top['icd10']}，概率 {round(top['prob'] * 100)}%）待排" if top else "信息不足",
        "suggested_exams": result["exams"],
        "triage_level": result["level_meta"]["label"],
        "dept": result["primary_dept"],
    }
