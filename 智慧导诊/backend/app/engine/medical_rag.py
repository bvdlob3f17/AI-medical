"""医学知识混合检索（Medical RAG）：中文字符切词 BM25 + 贝叶斯概率融合召回。"""
from __future__ import annotations

import math
import re
from collections import Counter

from ..knowledge.diseases import DISEASES
from ..knowledge.repository import disease_source
from ..knowledge.symptoms import SYMPTOMS

_PUNCT = re.compile(r"[\s，,。；;！!？?、()（）【】\[\]：:\-]+")


def _tokenize(text: str) -> list[str]:
    clean = _PUNCT.sub("", text.lower())
    if not clean:
        return []
    tokens: list[str] = list(clean)
    for n in (2, 3):
        if len(clean) >= n:
            tokens.extend(clean[i : i + n] for i in range(len(clean) - n + 1))
    return tokens


class MedicalHybridRetriever:
    def __init__(self) -> None:
        self.docs: list[dict] = []
        self.tf: list[Counter[str]] = []
        self.df: Counter[str] = Counter()
        self.dl: list[int] = []
        for did, d in DISEASES.items():
            sym_text = " ".join(SYMPTOMS[s]["name"] + " " + " ".join(SYMPTOMS[s]["synonyms"][:4])
                                for s in d["symptoms"])
            full = f"{d['name']} {d['dept']} {sym_text} {d['overview']} {' '.join(d['exams'])}"
            toks = _tokenize(full)
            c = Counter(toks)
            self.docs.append({"id": did, **d})
            self.tf.append(c)
            self.dl.append(len(toks))
            for k in c:
                self.df[k] += 1
        self.n = len(self.docs)
        self.avgdl = sum(self.dl) / max(self.n, 1)

    def _bm25(self, query: str) -> dict[str, float]:
        qtoks = _tokenize(query)
        if not qtoks:
            return {}
        k1, b = 1.5, 0.75
        scores: dict[str, float] = {}
        for i, doc in enumerate(self.docs):
            s = 0.0
            tf_i = self.tf[i]
            norm = 1 - b + b * self.dl[i] / max(self.avgdl, 1.0)
            for t in qtoks:
                f = tf_i.get(t, 0)
                if f:
                    idf = math.log(1 + (self.n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * (f * (k1 + 1)) / (f + k1 * norm)
            if s > 0:
                scores[doc["id"]] = s
        mx = max(scores.values(), default=1.0)
        return {k: v / mx for k, v in scores.items()}

    def retrieve(
        self,
        query: str,
        positives: list[str],
        bayesian_post: list[tuple[str, float]],
        top_k: int = 8,
    ) -> list[dict]:
        bm = self._bm25(query)
        bp = dict(bayesian_post)
        mx_b = max(bp.values(), default=1.0) or 1.0
        pos_set = set(positives)
        ranked: list[tuple[float, dict]] = []
        for doc in self.docs:
            did = doc["id"]
            lex = bm.get(did, 0.0)
            prob = bp.get(did, 0.0) / mx_b
            overlap = len(pos_set & set(doc["symptoms"].keys())) / max(len(pos_set), 1)
            score = 0.35 * lex + 0.45 * prob + 0.20 * overlap
            if score > 0.02:
                ranked.append((score, doc))
        ranked.sort(key=lambda x: -x[0])
        citations = []
        for sc, doc in ranked[:top_k]:
            citations.append({
                "disease_id": doc["id"],
                "name": doc["name"],
                "icd10": doc["icd10"],
                "dept": doc["dept"],
                "level": doc["level"],
                "tier": doc["tier"],
                "score": round(sc, 3),
                "overview": doc["overview"],
                "exams": doc["exams"],
                "matched_symptoms": [SYMPTOMS[s]["name"] for s in doc["symptoms"] if s in pos_set],
                "source": disease_source(doc),
            })
        return citations


_RETRIEVER: MedicalHybridRetriever | None = None


def get_retriever() -> MedicalHybridRetriever:
    global _RETRIEVER
    if _RETRIEVER is None:
        _RETRIEVER = MedicalHybridRetriever()
    return _RETRIEVER
