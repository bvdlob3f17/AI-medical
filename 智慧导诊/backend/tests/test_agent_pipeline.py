from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.core import config as cfg_mod
from app.engine import llm_client
from app.engine.agent_pipeline import ground_department, run_triage_pipeline
from app.engine.medical_rag import get_retriever


def test_ground_department_aliases_and_hallucination_guard():
    assert ground_department("心内科") == "心血管内科"
    assert ground_department("呼吸科") == "呼吸内科"
    assert ground_department("神内") == "神经内科"
    assert ground_department("耳鼻喉科") == "耳鼻咽喉科"
    assert ground_department("不存在的科幻科室") == "全科医学科"


def test_extract_json_handles_think_and_fences():
    raw = "<think>正在推理患者主诉...</think>\n```json\n{\"action\": \"conclude_triage\", \"triage_level\": 3}\n```"
    obj = llm_client.extract_json_object(raw)
    assert obj == {"action": "conclude_triage", "triage_level": 3}


def test_medical_rag_retrieves_relevant_diseases():
    cits = get_retriever().retrieve("反复反酸烧心胃痛", ["epigastric_pain", "acid_reflux"], [], top_k=5)
    names = {c["name"] for c in cits}
    assert cits and ({"胃食管反流病", "急慢性胃炎", "消化性溃疡"} & names)


def test_env_resolution_supports_vendor_keys(tmp_path: Path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DEEPSEEK_API_KEY=sk-test-123456\n", encoding="utf-8")
    monkeypatch.setattr(cfg_mod, "ENV_CANDIDATES", [env_file])
    for k in ("LLM_API_KEY", "OPENAI_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "LLM_API_BASE", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    resolved = cfg_mod.resolve_llm_config(None)
    assert resolved["configured"] is True
    assert resolved["api_base"] == "https://api.deepseek.com/v1"
    assert resolved["model"] == "deepseek-chat"


@pytest.mark.anyio
async def test_pipeline_with_mock_llm_and_safety_no_downgrade(monkeypatch):
    async def fake_chat_json(cfg, messages, **kwargs):
        sys_txt = messages[0]["content"]
        if "ClinicalIntakeAgent" in sys_txt:
            return ({
                "intent": "symptom_triage",
                "chief_summary": "胸痛伴大汗",
                "positive_symptom_ids": ["chest_pain", "sweat"],
                "negative_symptom_ids": [],
                "free_findings": ["压榨样痛"],
                "opqrst": {"onset": "突发", "quality": "压榨样", "region": "胸骨后", "severity": "剧烈", "provocation": None, "time": "30分钟"},
                "age": 55,
                "gender": "male",
                "potential_red_flags": ["急性胸痛伴大汗"],
            }, 120)
        # 故意模拟 LLM 试图给出较低的 4 级（非急症）且试图虚构科室别名，验证 Safety 只升不降 + 科室核验
        return ({
            "action": "ask_followup",
            "clinical_reasoning": "需要排除急性冠脉综合征。",
            "followup_question": "请问疼痛是否向左肩放射？",
            "quick_options": ["向左肩放射", "没有放射"],
            "triage_level": 4,
            "emergency_override": False,
            "primary_dept": "心内科",
            "alt_depts": ["呼吸科"],
            "suspected_diseases": [{"name": "急性心肌梗死", "icd10": "I21", "prob": 0.85, "dept": "心内科", "level": 1, "rationale": "胸痛伴大汗"}],
            "suggested_exams": ["心电图", "肌钙蛋白"],
            "care_advice": "立即停止活动",
            "patient_summary": "请立即急诊排查心梗。",
            "soap": {"subjective": "突发胸痛大汗", "objective": "男55岁", "assessment": "急性冠脉综合征待排", "plan": "急诊胸痛中心"},
        }, 180)

    monkeypatch.setattr(llm_client, "chat_json", fake_chat_json)
    cfg = {"configured": True, "api_base": "https://mock/v1", "api_key": "sk-mock", "model": "mock-med"}
    res = await run_triage_pipeline(
        cfg=cfg,
        messages=[{"role": "user", "content": "突发压榨性胸痛出冷汗"}],
        latest_text="突发压榨性胸痛出冷汗",
        positives=[],
        negatives=[],
        age=None,
        gender=None,
        hospital_type="general",
        asked=[],
        rounds=0,
    )
    assert res["engine_mode"] == "llm_agent"
    assert res["emergency"] is True
    assert res["level"] == 1  # Safety Guardrail 强制保持 Ⅰ级，不被 LLM 的 4 级降级
    assert res["state"] == "emergency"
    assert res["primary_dept"] == "胸痛中心"
    assert len(res["agent_trace"]) == 5
    assert res["soap_note"]["plan"] == "急诊胸痛中心"


@pytest.mark.anyio
async def test_pipeline_llm_followup_flow(monkeypatch):
    async def fake_chat_json(cfg, messages, **kwargs):
        sys_txt = messages[0]["content"]
        if "ClinicalIntakeAgent" in sys_txt:
            return ({
                "intent": "symptom_triage",
                "chief_summary": "反酸烧心",
                "positive_symptom_ids": ["acid_reflux", "epigastric_pain"],
                "negative_symptom_ids": ["chest_pain"],
                "free_findings": ["餐后加重"],
                "opqrst": {"onset": "渐起", "provocation": "餐后", "quality": "烧灼感", "region": "上腹", "severity": "中度", "time": "一周"},
                "age": 32,
                "gender": "female",
                "potential_red_flags": [],
            }, 90)
        return ({
            "action": "ask_followup",
            "clinical_reasoning": "考虑胃食管反流病或慢性胃炎，需了解是否伴随黑便或体重下降。",
            "followup_question": "请问您近期有黑便、呕吐或明显消瘦吗？",
            "quick_options": ["均没有", "有黑便", "有恶心呕吐"],
            "triage_level": 4,
            "emergency_override": False,
            "primary_dept": "消化科",
            "alt_depts": ["全科"],
            "suspected_diseases": [{"name": "胃食管反流病", "icd10": "K21", "prob": 0.72, "dept": "消化科", "level": 4, "rationale": "反酸烧心餐后加重"}],
            "suggested_exams": ["胃镜"],
            "care_advice": "睡前3小时勿进食",
            "patient_summary": "",
        }, 150)

    monkeypatch.setattr(llm_client, "chat_json", fake_chat_json)
    cfg = {"configured": True, "api_base": "https://mock/v1", "api_key": "sk-mock", "model": "mock-med"}
    res = await run_triage_pipeline(
        cfg=cfg,
        messages=[{"role": "user", "content": "饭后老是反酸烧心，胃也有点疼，不胸痛"}],
        latest_text="饭后老是反酸烧心，胃也有点疼，不胸痛",
        positives=[],
        negatives=[],
        age=None,
        gender=None,
        hospital_type="general",
        asked=[],
        rounds=0,
    )
    assert res["state"] == "asking"
    assert res["next_question"]["symptom_id"] == "_llm_followup"
    assert res["quick_options"] == ["均没有", "有黑便", "有恶心呕吐"]
    assert res["primary_dept"] == "消化内科"  # 别名防幻觉纠偏：消化科 -> 消化内科
