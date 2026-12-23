"""L3 业务编排层：蚂蚁阿福式多意图导诊工作流（挂号找医院 vs 症状导诊推理）。"""
from __future__ import annotations

import re
import time
from typing import Any

from sqlalchemy.orm import Session

from ..domain.hospital_dept_service import enrich_hospitals_with_depts
from ..engine.agent_pipeline import ground_department
from ..integrations import map_mcp_client
from ..knowledge.departments import DEPARTMENTS
from ..knowledge.diseases import DISEASES

_BOOK_TRIGGERS = ("挂号", "预约", "找医院", "附近医院", "去哪家医院", "哪家医院", "怎么挂")


def detect_booking_intent(text: str, prev_primary_dept: str | None = None) -> tuple[bool, str | None]:
    """检测用户是否在请求挂某科室或查找附近医院（如 '体检中心挂号'）。"""
    t = text.strip()
    if not t:
        return False, None
    # 若明显在问“挂什么科”，属于导诊推理而非直接列医院
    if any(q in t for q in ("挂什么科", "看什么科", "去哪个科", "什么科室")):
        return False, None
    if not any(k in t for k in _BOOK_TRIGGERS):
        return False, None
    # 从文本中提取目标科室
    for d in sorted(DEPARTMENTS, key=lambda x: len(x["name"]), reverse=True):
        if d["name"] in t:
            return True, d["name"]
    # 别名探测
    cleaned = re.sub(r"(我要|我想|帮我|请|预约|挂号|挂|找附近|附近医院|去哪家医院|怎么挂|的号|号)", "", t).strip()
    if cleaned:
        g = ground_department(cleaned)
        if g != "全科医学科" or "全科" in cleaned:
            return True, g
    return True, prev_primary_dept or "全科医学科"


async def handle_booking_turn(
    *,
    dept: str,
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    prev_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """L3 挂号找医院分支：调用真实 Map MCP 定位 + 周边医院 + 模拟推荐科室融合。"""
    started = time.monotonic()
    target_dept = ground_department(dept)
    loc = await map_mcp_client.locate_user(lat=lat, lon=lon, city=city)
    resolved_city = loc.get("city") or city or "南昌市"
    res_lat = float(loc.get("lat") or lat or 28.6773)
    res_lon = float(loc.get("lon") or lon or 115.8997)

    poi = await map_mcp_client.search_hospitals(city=resolved_city, lat=res_lat, lon=res_lon, limit=12)
    hospitals = enrich_hospitals_with_depts(poi.get("hospitals") or [], focus_dept=target_dept, mode="dept")

    took = round((time.monotonic() - started) * 1000)
    offline = poi.get("provider") == "local_fallback"
    source = "本地演示" if offline else "地图查询"
    if offline:
        reply = f"暂未获得「{resolved_city}」的实时医院信息，以下为「{target_dept}」挂号流程示例。请勿按示例地址就医。"
    else:
        reply = f"在「{resolved_city}」查到 {len(hospitals)} 家医院。请向医院核实是否开设{target_dept}及实际号源。"
    meta = {
        "kind": "booking_hospitals",
        "analysis": {
            "summary": f"{resolved_city} · {source}",
            "trace": [
                {
                    "agent": "IntentRouter",
                    "title": "挂号意图识别",
                    "status": "done",
                    "engine": "workflow_router",
                    "duration_ms": 0,
                    "summary": f"识别目标科室「{target_dept}」，转入实时地图导医分支",
                },
                {
                    "agent": "MapMCPClient",
                    "title": "地图 MCP 定位 · 周边医院",
                    "status": "done",
                    "engine": poi.get("provider", "osm_nominatim_mcp"),
                    "duration_ms": took,
                    "summary": f"{source} · {len(hospitals)} 家医院",
                },
            ],
        },
        "booking_card": {
            "city": resolved_city,
            "distance_origin": "gps" if lat is not None and lon is not None else "city",
            "lat": res_lat,
            "lon": res_lon,
            "target_dept": target_dept,
            "provider": poi.get("provider", "map_mcp"),
            "total": len(hospitals),
            "hospitals": hospitals,
        },
    }
    return {"reply": reply, "meta": meta, "target_dept": target_dept, "city": resolved_city}


def build_dept_cards_for_triage(res: dict[str, Any]) -> list[dict[str, Any]]:
    """为症状/咨询回复构建蚂蚁阿福式「推荐您前往以下科室：预约 >」卡片数据。"""
    cards: list[dict[str, Any]] = []
    primary = res.get("primary_dept")
    alts = res.get("alt_depts") or []
    cands = res.get("candidates") or []
    top_name = cands[0]["name"] if cands else ""

    if primary:
        reason = f"结合您的描述，优先推荐前往「{primary}」就诊"
        if top_name:
            reason = f"重点排查「{top_name}」等情况，专业匹配度最高"
        cards.append({"dept": primary, "reason": reason, "primary": True, "action_text": f"{primary}挂号"})

    for a in alts[:2]:
        if a and a != primary:
            cards.append({"dept": a, "reason": f"如医院未设{primary}或需联合排查，可选择「{a}」", "primary": False,
                          "action_text": f"{a}挂号"})
    return cards


def build_message_meta_from_pipeline(res: dict[str, Any]) -> dict[str, Any]:
    dept_cards = build_dept_cards_for_triage(res)
    return {
        "kind": "triage_analysis",
        "analysis": {
            "summary": res.get("clinical_reasoning") or f"已完成 5 节点分析，建议优先前往「{res.get('primary_dept')}」。",
            "trace": res.get("agent_trace") or [],
            "opqrst": res.get("opqrst") or {},
            "rag_citations": (res.get("rag_citations") or [])[:4],
        },
        "recommended_depts": dept_cards if res.get("state") in ("ready", "asking") and res.get("primary_dept") else [],
        "ai_generated_note": "内容由AI生成 · 仅供参考",
    }
