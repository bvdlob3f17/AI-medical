"""5 节点 AI Multi-Agent 智能导诊流水线（对标 GitHub 成熟开源架构 + 临床 OPQRST/SOAP 规范）。

流水线：
  1. ClinicalIntakeAgent   : 解析主诉、OPQRST 六要素、映射标准症状/阴性症状与口语描述
  2. MedicalRAGAgent       : 混合检索 142 疾病知识库 + 贝叶斯循证先验计算
  3. SafetyGuardrailAgent  : 双层急诊红标安全护栏（硬规则优先，AI 只升不降）
  4. ClinicalReasoningAgent: 大模型深度临床推理、拟人化追问或总结与 SOAP 生成（无 Key 自动降级）
  5. GroundingVerifierAgent: 169 科室防幻觉别名校验 + 医院类型/年龄修正 + 分级诊疗推荐
"""
from __future__ import annotations

import time
from typing import Any

from ..knowledge.departments import DEPARTMENTS, DEPT_BY_ID
from ..knowledge.diseases import DISEASES
from ..knowledge.red_flags import LEVEL_META
from ..knowledge.symptoms import SYMPTOMS
from . import bayesian_engine as bay
from . import llm_client
from .medical_rag import get_retriever
from .nlp_extractor import extract_symptoms
from .orchestrator import adjust_dept, analyze, build_record
from .red_flag_engine import evaluate_red_flags, red_flag_level
from .tiered_referral import build_referral

DEPT_ALIASES: dict[str, str] = {
    "心内科": "心血管内科",
    "心内": "心血管内科",
    "呼吸科": "呼吸内科",
    "消化科": "消化内科",
    "胃肠科": "消化内科",
    "神内科": "神经内科",
    "神内": "神经内科",
    "神经科": "神经内科",
    "普外": "普通外科",
    "普外科": "普通外科",
    "心外科": "心脏外科",
    "心胸外科": "胸外科",
    "脑外科": "神经外科",
    "神外": "神经外科",
    "泌尿科": "泌尿外科",
    "内分泌": "内分泌科",
    "内分泌代谢科": "内分泌科",
    "风湿科": "风湿免疫科",
    "血液科": "血液内科",
    "肾病科": "肾内科",
    "耳鼻喉科": "耳鼻咽喉科",
    "五官科": "耳鼻咽喉科",
    "口腔颌面科": "口腔颌面外科",
    "牙科": "口腔科",
    "心理咨询科": "心理科",
    "精神心理科": "精神科",
    "传染科": "感染科",
    "传染病科": "感染科",
    "小儿内科": "儿科",
    "妇产科": "妇科",
    "急诊医学科": "急诊科",
    "急诊抢救室": "急诊科",
    "卒中中心": "脑血管病科",
    "全科": "全科医学科",
}


def ground_department(raw_name: str | None) -> str:
    """将大模型输出的科室名称严格对齐至 169 标准临床科室，防止幻觉。"""
    if not raw_name:
        return "全科医学科"
    name = raw_name.strip().replace("门诊", "科") if raw_name.strip() not in DEPT_BY_ID else raw_name.strip()
    raw = raw_name.strip()
    if raw in DEPT_BY_ID:
        return raw
    if raw in DEPT_ALIASES:
        return DEPT_ALIASES[raw]
    if name in DEPT_BY_ID:
        return name
    for d in DEPARTMENTS:
        if d["name"] in raw or raw in d["name"]:
            return d["name"]
    return "全科医学科"


def _empty_opqrst() -> dict[str, str | None]:
    return {
        "onset": None,        # O 起病与病程
        "provocation": None,  # P 诱因/缓解与加重因素
        "quality": None,      # Q 性质/伴随特征
        "region": None,       # R 部位/放射
        "severity": None,     # S 严重程度/体温等
        "time": None,         # T 持续/规律性
    }


def _heuristic_opqrst(text: str, prev: dict | None = None) -> dict[str, str | None]:
    op = {**_empty_opqrst(), **(prev or {})}
    ex = extract_symptoms(text)
    if ex.duration and not op["time"]:
        op["time"] = ex.duration
    if ex.temperature and not op["severity"]:
        op["severity"] = f"体温 {ex.temperature}℃"
    elif ex.pain_score is not None and not op["severity"]:
        op["severity"] = f"疼痛 {ex.pain_score}/10 分"
    if any(k in text for k in ("突发", "突然", "急性", "昨晚", "今天", "刚才")) and not op["onset"]:
        op["onset"] = "急性起病"
    if any(k in text for k in ("饭后", "油腻", "劳累", "受凉", "运动后", "夜间")) and not op["provocation"]:
        op["provocation"] = "存在相关诱因"
    if any(k in text for k in ("放射", "左肩", "右下腹", "右上腹", "胸", "腹", "腰", "头")) and not op["region"]:
        op["region"] = "已描述不适部位"
    if any(k in text for k in ("压榨", "绞痛", "胀痛", "刺痛", "黄痰", "水样", "剧烈")) and not op["quality"]:
        op["quality"] = "已描述症状特征"
    return op


def _build_symptom_catalog_prompt() -> str:
    return "、".join(f"{sid}:{s['name']}" for sid, s in SYMPTOMS.items())


def _build_dept_catalog_prompt() -> str:
    return "、".join(d["name"] for d in DEPARTMENTS)


def _format_history(messages: list[dict], limit: int = 12) -> str:
    lines = []
    for m in messages[-limit:]:
        role = "患者" if m["role"] == "user" else "导诊AI"
        lines.append(f"{role}：{m['content']}")
    return "\n".join(lines)


async def _node_intake(
    cfg: dict | None,
    history_text: str,
    latest_text: str,
    positives: list[str],
    negatives: list[str],
    age: int | None,
    gender: str | None,
    prev_ai_state: dict,
) -> tuple[dict, dict]:
    t0 = time.perf_counter()
    ex = extract_symptoms(latest_text)
    pos = list(positives)
    neg = list(negatives)
    for s in ex.positives:
        if s not in pos:
            pos.append(s)
        if s in neg:
            neg.remove(s)
    for s in ex.negatives:
        if s not in neg and s not in pos:
            neg.append(s)
    opqrst = _heuristic_opqrst(latest_text, prev_ai_state.get("opqrst"))
    llm_red_flags: list[str] = list(prev_ai_state.get("llm_red_flags") or [])
    free_findings: list[str] = list(prev_ai_state.get("free_findings") or [])
    intent = "symptom_triage"
    engine_used = "builtin"

    if cfg and cfg.get("configured") and latest_text.strip():
        sys_prompt = (
            "你是医院预问诊系统的 ClinicalIntakeAgent（临床主诉抽取智能体）。\n"
            "请根据医患对话提取结构化临床信息，严格只输出一个 JSON 对象，不要输出任何额外解释。\n"
            f"可用标准症状编码(symptom_id:名称)：{_build_symptom_catalog_prompt()}\n"
            "输出 JSON 字段：\n"
            "- intent: 'symptom_triage' | 'hospital_guide' | 'health_qa'\n"
            "- chief_summary: 精炼中文主诉（<=30字）\n"
            "- positive_symptom_ids: 字符串数组，仅使用上方可用标准 symptom_id\n"
            "- negative_symptom_ids: 患者明确否认的标准 symptom_id 数组\n"
            "- free_findings: 其他重要临床描述（如'油腻后加重''向腰背放射''吸烟20年'）\n"
            "- opqrst: 对象含 onset, provocation, quality, region, severity, time（未提及填 null）\n"
            "- age: 整数或 null；gender: 'male' | 'female' | null\n"
            "- potential_red_flags: 若发现危急征象（如剧烈撕裂样胸背痛、呼吸困难、神经缺损、大出血、休克、自杀倾向等）简述，否则空数组[]"
        )
        user_prompt = (
            f"已知画像：年龄={age if age is not None else '未知'}，性别={gender or '未知'}\n"
            f"完整对话：\n{history_text or ('患者：' + latest_text)}\n\n"
            f"请融合解析最新回复：{latest_text}"
        )
        try:
            obj, _ = await llm_client.chat_json(
                cfg,
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
                temperature=0.1,
                max_tokens=900,
                fast=True,
            )
            for sid in obj.get("positive_symptom_ids") or []:
                if sid in SYMPTOMS and sid not in pos:
                    pos.append(sid)
                if sid in neg:
                    neg.remove(sid)
            for sid in obj.get("negative_symptom_ids") or []:
                if sid in SYMPTOMS and sid not in neg and sid not in pos:
                    neg.append(sid)
            for ff in obj.get("free_findings") or []:
                if isinstance(ff, str) and ff.strip() and ff.strip() not in free_findings:
                    free_findings.append(ff.strip())
            if isinstance(obj.get("opqrst"), dict):
                for k in _empty_opqrst():
                    val = obj["opqrst"].get(k)
                    if isinstance(val, str) and val.strip():
                        opqrst[k] = val.strip()
            for rf in obj.get("potential_red_flags") or []:
                if isinstance(rf, str) and rf.strip() and rf.strip() not in llm_red_flags:
                    llm_red_flags.append(rf.strip())
            if obj.get("age") is not None and age is None and isinstance(obj["age"], int) and 0 <= obj["age"] <= 120:
                age = obj["age"]
            if obj.get("gender") in ("male", "female") and not gender:
                gender = obj["gender"]
            if obj.get("intent") in ("symptom_triage", "hospital_guide", "health_qa"):
                intent = obj["intent"]
            engine_used = "llm"
        except Exception:
            engine_used = "builtin_fallback"

    ms = round((time.perf_counter() - t0) * 1000)
    data = {
        "positives": pos,
        "negatives": neg,
        "age": age,
        "gender": gender,
        "opqrst": opqrst,
        "free_findings": free_findings[:10],
        "llm_red_flags": llm_red_flags[:5],
        "intent": intent,
        "extracted": ex,
    }
    trace = {
        "agent": "ClinicalIntakeAgent",
        "title": "临床主诉解析 · OPQRST",
        "status": "done",
        "engine": engine_used,
        "duration_ms": ms,
        "summary": f"识别阳性 {len(pos)} 项、阴性 {len(neg)} 项；OPQRST 完整度 {sum(1 for v in opqrst.values() if v)}/6",
    }
    return data, trace


def _node_rag(query_text: str, positives: list[str], negatives: list[str], age: int | None, gender: str | None) -> tuple[dict, dict]:
    t0 = time.perf_counter()
    post = bay.posterior(positives, negatives, age, gender) if positives else []
    citations = get_retriever().retrieve(query_text, positives, post, top_k=8)
    ms = round((time.perf_counter() - t0) * 1000)
    trace = {
        "agent": "MedicalRAGAgent",
        "title": "医学知识混合检索",
        "status": "done",
        "engine": "hybrid_bm25_bayes",
        "duration_ms": ms,
        "summary": f"BM25 + 贝叶斯融合召回 {len(citations)} 条疾病与指南依据"
        + (f"（首位：{citations[0]['name']}）" if citations else ""),
    }
    return {"post": post, "citations": citations}, trace


def _node_safety(positives: list[str], age: int | None, llm_red_flags: list[str], post: list[tuple[str, float]]) -> tuple[dict, dict]:
    t0 = time.perf_counter()
    hits = evaluate_red_flags(positives, age)
    rf_level = red_flag_level(hits)
    disease_level = 4
    if post:
        disease_level = DISEASES[post[0][0]]["level"]
        for did, p in post[:6]:
            if p >= 0.25:
                disease_level = min(disease_level, DISEASES[did]["level"])
    hard_level = min(rf_level or 4, disease_level)
    emergency = bool(hits) or hard_level <= 2
    ms = round((time.perf_counter() - t0) * 1000)
    trace = {
        "agent": "SafetyGuardrailAgent",
        "title": "双层红标安全护栏",
        "status": "alert" if emergency else "done",
        "engine": "deterministic_rules",
        "duration_ms": ms,
        "summary": (f"触发红标 {len(hits)} 条，强制锁定 {LEVEL_META[hard_level]['label']}" if hits
                    else (f"硬规则评估：{LEVEL_META[hard_level]['label']}（未触发红标）")),
    }
    return {"hits": hits, "hard_level": hard_level, "rf_level": rf_level, "emergency": emergency,
            "llm_red_flags": llm_red_flags}, trace


async def _node_reasoning(
    cfg: dict | None,
    history_text: str,
    intake: dict,
    rag: dict,
    safety: dict,
    hospital_type: str,
    asked: list[str],
    rounds: int,
    force_finish: bool,
) -> tuple[dict, dict]:
    t0 = time.perf_counter()
    pos: list[str] = intake["positives"]
    neg: list[str] = intake["negatives"]
    age: int | None = intake["age"]
    gender: str | None = intake["gender"]

    # 先跑内置可解释推理作为兜底与锚点
    builtin = analyze(pos, neg, age, gender, hospital_type, asked, rounds, force_finish=force_finish)
    citations = rag["citations"]

    # 无阳性症状且大模型未配置 -> need_info
    if not cfg or not cfg.get("configured"):
        ms = round((time.perf_counter() - t0) * 1000)
        qopts = ["有", "没有", "不确定"] if builtin.get("next_question") else []
        out = {
            **builtin,
            "engine_mode": "builtin",
            "model_name": "",
            "clinical_reasoning": _builtin_reasoning(builtin, intake),
            "followup_message": None,
            "quick_options": qopts,
            "care_advice": _builtin_care(builtin),
            "soap_note": None,
        }
        trace = {
            "agent": "ClinicalReasoningAgent",
            "title": "贝叶斯临床推理",
            "status": "done",
            "engine": "builtin",
            "duration_ms": ms,
            "summary": f"内置贝叶斯+信息增益推理：首选 {builtin['primary_dept']}，置信度 {round(builtin['confidence'] * 100)}%",
        }
        return out, trace

    # 真实大模型推理模式
    rag_ctx = "\n".join(
        f"- {c['name']}({c['icd10']})｜科室:{c['dept']}｜急诊等级:{c['level']}级｜检查:{'、'.join(c['exams'])}｜要点:{c['overview']}"
        for c in citations[:6]
    ) or "暂无直接匹配条目，请结合医学常识与标准科室库判断。"
    pos_names = [SYMPTOMS[s]["name"] for s in pos]
    neg_names = [SYMPTOMS[s]["name"] for s in neg]
    must_conclude = force_finish or safety["emergency"] or rounds >= 4

    sys_prompt = (
        "你是三甲医院全科与急诊分诊专家 ClinicalReasoningAgent。\n"
        "职责：结合医患对话、OPQRST 采集状态、RAG 循证疾病知识与安全护栏结果，进行临床推理。\n"
        "安全规范：\n"
        "1) 仅提供就医分诊与健康参考，绝不下达确诊结论或开具处方。\n"
        "2) 若存在急症或红标风险，必须果断建议立即急诊/拨打 120，禁止继续拖延追问。\n"
        "3) 科室必须严格从以下 169 个标准科室中选择：" + _build_dept_catalog_prompt() + "\n"
        "4) 严格只输出一个 JSON 对象，格式如下：\n"
        "{\n"
        '  "action": "ask_followup" | "conclude_triage",\n'
        '  "clinical_reasoning": "简明扼要的临床鉴别分析思路（80-180字，解释为何考虑这些疾病与科室）",\n'
        '  "followup_question": "若 action=ask_followup，用温和自然的中文向患者追问最关键的1-2个鉴别问题（如起病诱因、伴随症状、程度）",\n'
        '  "quick_options": ["患者可直接点击回答的3-4个简短选项，如：有高热寒战 / 仅低烧 / 持续超过3天 / 均没有"],\n'
        '  "triage_level": 1 | 2 | 3 | 4,\n'
        '  "emergency_override": true | false,\n'
        '  "emergency_advice": "若为1或2级急危重症，给出明确急救指导与120提示，否则空字符串",\n'
        '  "primary_dept": "首选标准科室名称",\n'
        '  "alt_depts": ["备选标准科室1", "备选标准科室2"],\n'
        '  "suspected_diseases": [{"name": "疾病名称", "icd10": "编码", "prob": 0.65, "dept": "科室", "level": 3, "rationale": "依据"}],\n'
        '  "suggested_exams": ["建议初诊检查1", "检查2"],\n'
        '  "care_advice": "就诊前注意事项及何时需立即急诊的警示信号",\n'
        '  "patient_summary": "给患者的温和总结导诊语（80-150字，须包含仅供参考提示）",\n'
        '  "soap": {"subjective": "主诉及现病史", "objective": "已知客观信息(年龄/性别/体温/阳性体征与否认项)", "assessment": "AI初步分诊评估(待排)", "plan": "挂号科室、拟行检查与分级机构建议"}\n'
        "}"
    )
    user_prompt = (
        f"患者画像：年龄={age if age is not None else '未知'}，性别={gender or '未知'}，医院场景={hospital_type}\n"
        f"当前已追问轮次：{rounds}（{'必须在本轮给出最终分诊结论 action=conclude_triage' if must_conclude else '若信息不足以鉴别主要科室，可选择 ask_followup 追问，否则 conclude_triage'}）\n"
        f"已识别阳性症状：{pos_names}；补充表现：{intake['free_findings']}\n"
        f"明确否认症状：{neg_names}\n"
        f"OPQRST采集状态：{intake['opqrst']}\n"
        f"安全护栏硬规则状态：{'已命中急症红标 ' + str([h['name'] for h in safety['hits']]) if safety['hits'] else '未命中硬规则红标'}；"
        f"大模型初筛疑似风险：{safety['llm_red_flags']}\n"
        f"RAG循证检索参考：\n{rag_ctx}\n\n"
        f"完整对话记录：\n{history_text}"
    )

    try:
        obj, _ = await llm_client.chat_json(
            cfg,
            [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.15,
            timeout=35.0,
            max_tokens=1800,
            fast=True,
        )
        # 安全护栏：只升不降原则
        ai_level = obj.get("triage_level")
        ai_level = int(ai_level) if isinstance(ai_level, (int, float)) and 1 <= int(ai_level) <= 4 else builtin["level"]
        final_level = min(safety["hard_level"], ai_level)
        emergency = safety["emergency"] or final_level <= 2 or bool(obj.get("emergency_override"))

        action = "conclude_triage" if (must_conclude or emergency) else obj.get("action", "conclude_triage")
        if action not in ("ask_followup", "conclude_triage"):
            action = "conclude_triage"

        # 候选疾病归一化
        cands = []
        raw_cands = obj.get("suspected_diseases") or []
        if isinstance(raw_cands, list):
            for item in raw_cands[:5]:
                if not isinstance(item, dict) or not item.get("name"):
                    continue
                matched_id = next((did for did, d in DISEASES.items() if d["name"] == item["name"] or item["name"] in d["name"]), None)
                prob = float(item.get("prob") or 0.3)
                if prob > 1:
                    prob /= 100.0
                cands.append({
                    "disease_id": matched_id or f"ai_{len(cands)}",
                    "name": item["name"],
                    "icd10": item.get("icd10") or (DISEASES[matched_id]["icd10"] if matched_id else "R69"),
                    "prob": round(max(0.01, min(prob, 0.99)), 4),
                    "dept": ground_department(item.get("dept")),
                    "level": int(item.get("level") or final_level),
                    "rationale": item.get("rationale") or "",
                })
        if not cands:
            cands = builtin["candidates"]
        else:
            z = sum(c["prob"] for c in cands) or 1.0
            for c in cands:
                c["prob"] = round(c["prob"] / z, 4)

        red_flags = list(safety["hits"])
        if emergency and not red_flags and obj.get("emergency_advice"):
            red_flags.append({
                "id": "ai_red_flag",
                "name": "AI 临床危重症预警",
                "level": final_level,
                "dept": ground_department(obj.get("primary_dept") or "急诊科"),
                "advice": str(obj["emergency_advice"]),
            })

        state = "emergency" if emergency else ("asking" if action == "ask_followup" else "ready")
        fq = str(obj.get("followup_question") or "").strip()
        if state == "asking" and not fq:
            state = "ready"

        qopts = [str(x).strip() for x in (obj.get("quick_options") or []) if str(x).strip()][:4]
        if state == "asking" and not qopts:
            qopts = ["是的，有此情况", "没有", "不太确定"]

        exams = [str(e).strip() for e in (obj.get("suggested_exams") or []) if str(e).strip()][:6] or builtin["exams"]
        soap = obj.get("soap") if isinstance(obj.get("soap"), dict) else None
        out = {
            **builtin,
            "state": state,
            "emergency": emergency,
            "level": final_level,
            "level_meta": LEVEL_META[final_level],
            "red_flags": red_flags,
            "raw_primary_dept": obj.get("primary_dept") or builtin["primary_dept"],
            "raw_alt_depts": obj.get("alt_depts") or builtin["alt_depts"],
            "candidates": cands,
            "exams": exams,
            "confidence": cands[0]["prob"] if cands else builtin["confidence"],
            "next_question": ({"symptom_id": "_llm_followup", "text": fq, "gain": 0.5} if state == "asking" else None),
            "followup_message": fq if state == "asking" else None,
            "quick_options": qopts if state == "asking" else [],
            "clinical_reasoning": str(obj.get("clinical_reasoning") or "").strip() or _builtin_reasoning(builtin, intake),
            "care_advice": str(obj.get("care_advice") or "").strip() or _builtin_care(builtin),
            "patient_summary": str(obj.get("patient_summary") or "").strip(),
            "soap_note": soap,
            "engine_mode": "llm_agent",
            "model_name": cfg.get("model", ""),
        }
        ms = round((time.perf_counter() - t0) * 1000)
        trace = {
            "agent": "ClinicalReasoningAgent",
            "title": "大模型临床推理",
            "status": "done",
            "engine": f"llm:{cfg.get('model', '')}",
            "duration_ms": ms,
            "summary": ("生成个性化追问：" + fq[:32] + ("…" if len(fq) > 32 else "")) if state == "asking"
            else f"输出分诊结论（{LEVEL_META[final_level]['label']}），Top1：{cands[0]['name'] if cands else '待评估'}",
        }
        return out, trace
    except Exception as e:
        ms = round((time.perf_counter() - t0) * 1000)
        qopts = ["有", "没有", "不确定"] if builtin.get("next_question") else []
        out = {
            **builtin,
            "engine_mode": "builtin_fallback",
            "model_name": cfg.get("model", ""),
            "clinical_reasoning": _builtin_reasoning(builtin, intake),
            "followup_message": None,
            "quick_options": qopts,
            "care_advice": _builtin_care(builtin),
            "soap_note": None,
            "llm_error": str(e)[:120],
        }
        trace = {
            "agent": "ClinicalReasoningAgent",
            "title": "临床推理（降级内置）",
            "status": "fallback",
            "engine": "builtin_fallback",
            "duration_ms": ms,
            "summary": f"大模型调用异常已安全降级至内置引擎：{str(e)[:60]}",
        }
        return out, trace


def _node_grounding(reasoning: dict, intake: dict, hospital_type: str) -> tuple[dict, dict]:
    t0 = time.perf_counter()
    raw_p = reasoning.get("raw_primary_dept") or reasoning["primary_dept"]
    grounded_p = ground_department(raw_p)
    if reasoning["emergency"] and reasoning.get("red_flags"):
        rf_dept = ground_department(reasoning["red_flags"][0].get("dept"))
        if reasoning["level"] == 1 or grounded_p == "全科医学科":
            grounded_p = rf_dept
    primary, dept_note = adjust_dept(grounded_p, intake["age"], hospital_type)

    alts: list[str] = []
    for a in reasoning.get("raw_alt_depts") or reasoning.get("alt_depts") or []:
        ga = ground_department(a)
        aa, _ = adjust_dept(ga, intake["age"], hospital_type)
        if aa != primary and aa not in alts:
            alts.append(aa)
        if len(alts) >= 3:
            break

    top_id = reasoning["candidates"][0]["disease_id"] if reasoning["candidates"] else None
    top_tier = DISEASES[top_id]["tier"] if top_id in DISEASES else ("tertiary" if reasoning["level"] <= 2 else "secondary")
    referral = build_referral(reasoning["level"], top_tier, reasoning["emergency"], primary, hospital_type)

    ms = round((time.perf_counter() - t0) * 1000)
    alias_fixed = raw_p != grounded_p
    trace = {
        "agent": "GroundingVerifierAgent",
        "title": "防幻觉科室核验 · 分级",
        "status": "done",
        "engine": "169_dept_grounding",
        "duration_ms": ms,
        "summary": (f"对齐「{raw_p}」→「{primary}」" if alias_fixed else f"核验科室「{primary}」属于169标准库")
        + f"，推荐层级：{referral['level_meta']['label']}",
    }
    res = {
        **reasoning,
        "primary_dept": primary,
        "alt_depts": alts,
        "dept_note": dept_note,
        "referral": referral,
    }
    return res, trace


def _builtin_reasoning(res: dict, intake: dict) -> str:
    pos = [SYMPTOMS[s]["name"] for s in intake["positives"]]
    neg = [SYMPTOMS[s]["name"] for s in intake["negatives"]]
    top = "、".join(f"{c['name']}({round(c['prob']*100)}%)" for c in res["candidates"][:3])
    txt = f"基于阳性症状（{'、'.join(pos) or '待补充'}）"
    if neg:
        txt += f"及否认症状（{'、'.join(neg)}）"
    txt += f"，经贝叶斯似然推理与信息增益评估，重点考虑：{top or '信息待完善'}，建议首选「{res['primary_dept']}」。"
    return txt


def _builtin_care(res: dict) -> str:
    if res["emergency"]:
        return "病情可能危重，请立即前往急诊或拨打 120，避免自行驾车。"
    return "就诊前注意休息、监测体温及症状变化；若出现剧烈疼痛、呼吸困难、高热不退或意识异常，请立即改走急诊。"


async def run_triage_pipeline(
    *,
    cfg: dict | None,
    messages: list[dict],
    latest_text: str,
    positives: list[str],
    negatives: list[str],
    age: int | None,
    gender: str | None,
    hospital_type: str,
    asked: list[str],
    rounds: int,
    prev_ai_state: dict | None = None,
    force_finish: bool = False,
    skip_intake: bool = False,
) -> dict[str, Any]:
    """执行完整 5 节点智能导诊流水线。"""
    prev = prev_ai_state or {}
    history_text = _format_history(messages)

    if skip_intake:
        t0 = time.perf_counter()
        opqrst = prev.get("opqrst") or _empty_opqrst()
        intake = {
            "positives": list(positives),
            "negatives": list(negatives),
            "age": age,
            "gender": gender,
            "opqrst": opqrst,
            "free_findings": list(prev.get("free_findings") or []),
            "llm_red_flags": list(prev.get("llm_red_flags") or []),
            "intent": "symptom_triage",
            "extracted": None,
        }
        t_intake = {
            "agent": "ClinicalIntakeAgent",
            "title": "临床主诉解析 · OPQRST",
            "status": "done",
            "engine": "state_update",
            "duration_ms": round((time.perf_counter() - t0) * 1000),
            "summary": f"已采集症状 {len(positives)} 项阳性、{len(negatives)} 项阴性",
        }
    else:
        intake, t_intake = await _node_intake(
            cfg, history_text, latest_text, positives, negatives, age, gender, prev
        )

    # 若既无标准症状也无有效临床描述，无需走 RAG 与大模型推理
    has_clinical_signal = bool(intake["positives"]) or bool(cfg and cfg.get("configured") and intake["free_findings"])
    if not has_clinical_signal:
        res = analyze([], intake["negatives"], intake["age"], intake["gender"], hospital_type, asked, rounds, force_finish)
        res.update({
            "engine_mode": "llm_agent" if (cfg and cfg.get("configured")) else "builtin",
            "model_name": (cfg or {}).get("model", ""),
            "opqrst": intake["opqrst"],
            "clinical_reasoning": "等待患者描述具体不适部位或症状。",
            "quick_options": [],
            "rag_citations": [],
            "care_advice": "",
            "soap_note": None,
            "agent_trace": [t_intake],
            "intake": intake,
        })
        return res

    rag, t_rag = _node_rag(
        (latest_text or "") + " " + " ".join(SYMPTOMS[s]["name"] for s in intake["positives"]),
        intake["positives"], intake["negatives"], intake["age"], intake["gender"],
    )
    safety, t_safety = _node_safety(intake["positives"], intake["age"], intake["llm_red_flags"], rag["post"])
    reasoning, t_reason = await _node_reasoning(
        cfg, history_text, intake, rag, safety, hospital_type, asked, rounds, force_finish
    )
    final, t_ground = _node_grounding(reasoning, intake, hospital_type)

    final["opqrst"] = intake["opqrst"]
    final["rag_citations"] = rag["citations"]
    final["agent_trace"] = [t_intake, t_rag, t_safety, t_reason, t_ground]
    final["intake"] = intake
    return final
