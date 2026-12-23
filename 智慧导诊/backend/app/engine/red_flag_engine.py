"""确定性急诊红标引擎：最高优先级安全层，不受概率模型/LLM 影响。"""
from __future__ import annotations

from ..knowledge.red_flags import RED_FLAGS


def evaluate_red_flags(positives: list[str], age: int | None = None) -> list[dict]:
    pos = set(positives)
    hits: list[dict] = []
    for rule in RED_FLAGS:
        if "max_age" in rule and (age is None or age > rule["max_age"]):
            continue
        if "min_age" in rule and (age is None or age < rule["min_age"]):
            continue
        need = rule.get("min_hits")
        if need:  # 单一集合内需命中多个
            union = set().union(*rule["groups"])
            if len(pos & union) >= need:
                hits.append(rule)
            continue
        if all(pos & g for g in rule["groups"]):
            hits.append(rule)
    hits.sort(key=lambda r: r["level"])
    # 去重：同一 level1 规则存在时，其对应的 level2 单项规则仍保留但排在后面
    return [
        {"id": r["id"], "name": r["name"], "level": r["level"], "dept": r["dept"], "advice": r["advice"]}
        for r in hits
    ]


def red_flag_level(hits: list[dict]) -> int | None:
    return min((h["level"] for h in hits), default=None)
