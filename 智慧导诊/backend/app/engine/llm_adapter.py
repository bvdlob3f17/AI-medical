"""可选 LLM 混合适配层（OpenAI 兼容接口）。

仅用于生成患者友好的总结文案；不参与红标/科室/分级决策；任何失败自动降级为模板文案。
"""
from __future__ import annotations

import httpx


def template_summary(report: dict) -> str:
    cands = "、".join(f"{c['name']}({round(c['prob'] * 100)}%)" for c in report["candidates"][:3])
    s = f"根据您描述的症状，AI 分析提示可能与「{cands}」相关，建议挂「{report['primary_dept']}」。"
    if report["emergency"]:
        s = "⚠️ 检测到可能危及生命的急症信号！" + s + "请立即就医或拨打 120。"
    return s + "以上仅为健康辅助参考，不能替代医生诊断。"


async def polish_summary(report: dict, cfg: dict | None) -> tuple[str, str]:
    """返回 (summary, engine) engine in {'builtin','llm'}"""
    base = template_summary(report)
    if not cfg or not cfg.get("api_key") or not cfg.get("api_base"):
        return base, "builtin"
    if report["emergency"]:
        return base, "builtin"  # 急症文案固定，不交给 LLM
    try:
        payload = {
            "model": cfg.get("model") or "gpt-4o-mini",
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "你是医院智能导诊助手，用简洁、温和的中文向患者解释导诊结果。不得给出确诊结论，不得更改科室建议，必须提醒仅供参考。限 120 字。"},
                {"role": "user", "content": base + " 症状：" + "、".join(report.get("positive_names", []))},
            ],
        }
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.post(cfg["api_base"].rstrip("/") + "/chat/completions", json=payload,
                                  headers={"Authorization": f"Bearer {cfg['api_key']}"})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"].strip()
            if text:
                return text, "llm"
    except Exception:
        pass
    return base, "builtin"
