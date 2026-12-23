"""中文症状实体抽取：最长匹配 + 否定识别 + 画像抽取。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..knowledge.symptoms import SYNONYM_INDEX

NEG_WORDS = ["并无", "没有", "不伴", "无明显", "否认", "不是", "没", "无", "未", "不", "非"]
BREAKERS = "，,。；;！!？?、\n但却而可是"
NEG_WINDOW = 6


@dataclass
class Extraction:
    positives: list[str] = field(default_factory=list)
    negatives: list[str] = field(default_factory=list)
    age: int | None = None
    gender: str | None = None
    temperature: float | None = None
    duration: str | None = None
    pain_score: int | None = None
    spans: list[tuple[int, int, str, bool]] = field(default_factory=list)


def _is_negated(text: str, start: int) -> bool:
    window = text[max(0, start - NEG_WINDOW):start]
    # 截断到最后一个分隔词之后
    cut = -1
    for i, ch in enumerate(window):
        if ch in BREAKERS:
            cut = i
    window = window[cut + 1:]
    if not window:
        return False
    return any(w in window for w in NEG_WORDS)


def extract_symptoms(text: str) -> Extraction:
    ex = Extraction()
    t = text.strip()
    occupied = [False] * len(t)
    spans: list[tuple[int, int, str]] = []
    lower = t.lower()
    for term, sid in SYNONYM_INDEX:
        start = 0
        tl = term.lower()
        while True:
            i = lower.find(tl, start)
            if i < 0:
                break
            j = i + len(term)
            if not any(occupied[i:j]):
                for k in range(i, j):
                    occupied[k] = True
                spans.append((i, j, sid))
            start = i + 1
    spans.sort()
    for i, j, sid in spans:
        neg = _is_negated(t, i)
        ex.spans.append((i, j, sid, neg))
        target = ex.negatives if neg else ex.positives
        if sid not in target:
            target.append(sid)
    # 同一症状既阳性又阴性：以阳性为准
    ex.negatives = [s for s in ex.negatives if s not in ex.positives]

    m = re.search(r"(\d{1,3})\s*(?:岁|周岁)", t)
    if m and 0 <= int(m.group(1)) <= 120:
        ex.age = int(m.group(1))
    else:
        m = re.search(r"(\d{1,2})\s*个?月(?:大)?(?:的)?(?:宝宝|婴儿|孩子|大)", t)
        if m:
            ex.age = 0
        elif re.search(r"新生儿|婴儿|刚出生|宝宝", t):
            ex.age = 0 if re.search(r"新生儿|婴儿|刚出生", t) else ex.age
    if re.search(r"男(?:性|生|孩|的|士|人)|先生|(?<![女])男", t) and not re.search(r"女", t):
        ex.gender = "male"
    elif re.search(r"女(?:性|生|孩|的|士|人)|孕妇|女", t):
        ex.gender = "female"
    m = re.search(r"(3[5-9]|4[0-2])(?:\.(\d))?\s*(?:度|℃|°C|°)", t)
    if m:
        ex.temperature = float(m.group(1) + ("." + m.group(2) if m.group(2) else ""))
    m = re.search(r"(?:持续|已经|有|病程|大概|大约|差不多)?\s*(\d+|[一二两三四五六七八九十半]+)\s*(天|周|个月|月|年|小时|分钟)", t)
    if m:
        ex.duration = m.group(1) + m.group(2)
    m = re.search(r"(?:疼痛|痛|评分|VAS)[^\d]{0,4}(\d{1,2})\s*分", t)
    if m and 0 <= int(m.group(1)) <= 10:
        ex.pain_score = int(m.group(1))
    return ex
