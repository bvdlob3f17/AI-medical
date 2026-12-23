"""贝叶斯后验推理 + 香农信息增益选问。"""
from __future__ import annotations

import math

from ..knowledge.diseases import DISEASES
from ..knowledge.symptoms import SYMPTOMS

EPS = 0.02          # 未列出症状的泄漏概率
TOPK_FOR_IG = 14    # 仅在前 K 个疾病上计算信息增益
CONF_THRESHOLD = 0.6
MAX_ROUNDS = 5


def demographic_factor(d: dict, age: int | None, gender: str | None) -> float:
    demo = d["demo"]
    f = 1.0
    g = gender
    if demo == "F" and g == "male":
        return 0.001
    if demo == "M" and g == "female":
        return 0.001
    if demo == "FA":
        if g == "male":
            return 0.001
        if age is not None and not (13 <= age <= 55):
            f *= 0.05
    elif demo == "FE":
        if g == "male":
            return 0.001
        if age is not None and age < 40:
            f *= 0.05
    elif demo == "ME":
        if g == "female":
            return 0.001
        if age is not None and age < 45:
            f *= 0.1
    elif demo == "child":
        if age is not None:
            f *= 3.0 if age <= 14 else 0.03
    elif demo == "infant":
        if age is not None:
            f *= 3.0 if age <= 2 else (0.1 if age <= 14 else 0.01)
    elif demo == "elder":
        if age is not None:
            f *= 1.0 if age >= 60 else (0.4 if age >= 45 else 0.08)
    elif demo == "adult":
        if age is not None and age <= 14:
            f *= 0.05
    if demo not in ("child", "infant") and age is not None and age <= 2:
        f *= 0.3
    return f


def posterior(positives: list[str], negatives: list[str], age: int | None = None,
              gender: str | None = None) -> list[tuple[str, float]]:
    logs: dict[str, float] = {}
    for did, d in DISEASES.items():
        lp = math.log(d["prior"] * demographic_factor(d, age, gender))
        for s in positives:
            lp += math.log(d["symptoms"].get(s, EPS))
        for s in negatives:
            p = d["symptoms"].get(s)
            if p is not None:
                lp += math.log(1.0 - p)
        logs[did] = lp
    m = max(logs.values())
    exp = {k: math.exp(v - m) for k, v in logs.items()}
    z = sum(exp.values())
    res = [(k, v / z) for k, v in exp.items()]
    res.sort(key=lambda x: -x[1])
    return res


def entropy(probs: list[float]) -> float:
    return -sum(p * math.log2(p) for p in probs if p > 0)


def next_question(post: list[tuple[str, float]], asked: set[str], k: int = TOPK_FOR_IG) -> tuple[str, float] | None:
    """在前 K 个疾病上选信息增益最大的未问症状。"""
    top = post[:k]
    z = sum(p for _, p in top)
    if z <= 0:
        return None
    norm = [(d, p / z) for d, p in top]
    h0 = entropy([p for _, p in norm])
    candidates: set[str] = set()
    for did, _ in norm:
        candidates.update(DISEASES[did]["symptoms"].keys())
    candidates -= asked
    best: tuple[str, float] | None = None
    for s in candidates:
        ps = 0.0
        yes = []
        no = []
        for did, p in norm:
            q = DISEASES[did]["symptoms"].get(s, EPS)
            ps += p * q
            yes.append(p * q)
            no.append(p * (1 - q))
        if ps <= 1e-9 or ps >= 1 - 1e-9:
            continue
        hy = entropy([x / ps for x in yes])
        hn = entropy([x / (1 - ps) for x in no])
        ig = h0 - (ps * hy + (1 - ps) * hn)
        if best is None or ig > best[1]:
            best = (s, ig)
    return best


def should_stop(post: list[tuple[str, float]], rounds: int, ig: float | None) -> bool:
    if rounds >= MAX_ROUNDS:
        return True
    if post and post[0][1] >= CONF_THRESHOLD and rounds >= 1:
        return True
    return ig is None or ig < 0.01


def symptom_question(sid: str) -> str:
    return SYMPTOMS[sid]["question"]
