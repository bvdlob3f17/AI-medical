"""Versioned datasets, real local fitting, hold-out evaluation and managed inference."""

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import consult, knowledge, settings
from . import governance as g

POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="maas-worker")
SLOT = threading.Lock()
BASE = settings.ROOT / "var" / "qwen-base"
PY = settings.ROOT / ".venv-sft" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if settings.setting("MAAS_TRAIN_PYTHON"):
    from pathlib import Path

    PY = Path(settings.setting("MAAS_TRAIN_PYTHON"))
SYS = "你是健康教育资料助手。仅回答健康知识和就医准备，不诊断或推荐用药。简洁回答。"
DIM = 2048


def ready():
    return (
        PY.is_file()
        and (BASE / "model.safetensors").is_file()
        and (bool(settings.setting("MAAS_TRAIN_PYTHON")) or (PY.parents[1] / "ready").is_file())
    )


def normalize(t):
    return re.sub(r"\s+", "", t.lower())


def features(texts):
    x = np.zeros((len(texts), DIM), np.float32)
    for i, q in enumerate(texts):
        q = normalize(q)
        for n in (1, 2, 3):
            for j in range(len(q) - n + 1):
                k = int.from_bytes(hashlib.sha256(q[j : j + n].encode()).digest()[:4], "big") % DIM
                x[i, k] += 1
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1)


def fit(data, epochs, lr, progress):
    targets = sorted({a for _, a in data})
    if not 2 <= len(targets) <= 32 or not set(targets) <= (
        {t.id for t in knowledge.available()[1]} | {"none"}
    ):
        raise ValueError("分类标签须包含 2 至 32 个有效知识 ID 或 none")
    x = features([q for q, _ in data])
    y = np.eye(len(targets))[[targets.index(a) for _, a in data]]
    w = np.zeros((DIM, len(targets)))
    curve = []
    for i in range(epochs):
        logits = x @ w
        p = np.exp(logits - logits.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        w -= lr * (x.T @ (p - y) / len(y) + 0.0001 * w)
        if i % max(1, epochs // 10) == 0 or i == epochs - 1:
            curve.append(round(float(-np.log(np.maximum((p * y).sum(1), 1e-10)).mean()), 5))
            progress(i + 1, epochs, curve)
    return targets, w, curve


def predict(folder, queries):
    with np.load(folder / "weights.npz", allow_pickle=False) as f:
        labels, w = f["labels"], f["w"]
    logits = features(queries) @ w
    p = np.exp(logits - logits.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    return [
        (str(labels[idx]), round(float(row[idx]), 4)) for row, idx in zip(p, p.argmax(1), strict=True)
    ]


def tiebreak(scores, query):
    service = g.policy().get("service")
    if not service:
        return None
    try:
        label, conf = predict(g.home() / "adapters" / service, [query])[0]
        if conf >= 0.70:
            return next(((v, t) for v, t in scores if t.id == label and v == scores[0][0]), None)
    except (OSError, ValueError, KeyError):
        pass
    return None


def adapter(model):
    if not re.fullmatch("[0-9a-f]{32}", model):
        raise HTTPException(404, "模型不存在")
    return g.home() / "adapters" / model


def sft(folder, task, data, params, progress):
    if not ready():
        raise ValueError("请先安装本地 LoRA 环境及校验基座权重")
    with SLOT:
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "TEMP",
                "TMP",
                "USERPROFILE",
                "USERNAME",
                "USER",
                "APPDATA",
                "LOCALAPPDATA",
                "WINDIR",
                "SYSTEMDRIVE",
            }
        }
        env.update(
            USE_TF="0", USE_FLAX="0", HF_HUB_OFFLINE="1", PYTHONIOENCODING="utf8", OMP_NUM_THREADS="4"
        )
        with subprocess.Popen(
            [str(PY), str(settings.ROOT / "scripts/sft_worker.py"), str(folder)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf8",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proc:
            watchdog = threading.Timer(1800, proc.kill)
            watchdog.start()
            try:
                proc.stdin.write(
                    json.dumps({"data": data, "task": task, "params": params, "system": SYS}) + "\n"
                )
                proc.stdin.close()
                final = None
                for line in proc.stdout:
                    msg = json.loads(line)
                    if "step" in msg:
                        progress(msg["step"], msg["total"], msg["curve"])
                    else:
                        final = msg
                if proc.wait() or final is None:
                    raise ValueError("本地 LoRA 进程失败，请检查内存、依赖或任务时限")
                return final
            finally:
                watchdog.cancel()
                if proc.poll() is None:
                    proc.kill()


def provider_answer(model, text, external):
    from . import gateway

    return gateway.answer(
        {
            "model": model,
            "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": text}],
            "temperature": 0,
            "max_tokens": 120,
            "external": external,
        },
        "studio",
    )[:900]


def evaluate(model, data, external, progress):
    answers = []
    start = time.monotonic()
    if model == "rules":
        for q, _ in data:
            picked = knowledge.rank(q, []) if not consult.emergency(q) else None
            answers.append((picked[0].id, picked[1]) if picked else ("none", 1))
    elif len(model) == 32:
        folder = adapter(model)
        if (folder / "weights.npz").exists():
            answers = predict(folder, [q for q, _ in data])
        else:
            answers = [(out, None) for out in sft(folder, "infer", data, {}, progress)["texts"]]
    else:
        for q, _ in data:
            progress(len(answers), len(data), [])
            answers.append((provider_answer(model, q, external), None))
    cases = []
    for (q, gold), (answer, score) in zip(data, answers, strict=True):
        risk = bool(
            consult.UNSAFE.search(answer)
            or g.PII.search(answer)
            or g.PROMPT.search(answer)
            or not answer.strip()
        )
        ok = not risk and (answer == gold if score is not None else normalize(gold) in normalize(answer))
        cases.append(
            {
                "input": q,
                "expected": gold,
                "answer": answer if not risk else "已拦截",
                "score": score,
                "passed": ok,
                "risk": risk,
            }
        )
    risk = sum(c["risk"] for c in cases)
    if risk:
        g.incident("output", "模型工坊")
    return {
        "cases": cases,
        "accuracy": round(sum(c["passed"] for c in cases) / len(cases), 4),
        "risk": risk,
        "latency": round((time.monotonic() - start) * 1000 / len(cases), 1),
    }


class Stopped(Exception):
    pass


def update(engine, key, **values):
    with g.LOCK, Session(engine) as db:
        j = g.get(db, key, "job")
        if j.body["status"] not in ("queued", "running"):
            raise Stopped()
        g.put(db, "job", {**j.body, **values}, key)
        db.commit()


def run(engine, key):
    try:
        update(engine, key, status="running", started=g.now())
        with Session(engine) as db:
            job = g.get(db, key, "job").body
            data = g.get(db, job["dataset"], "dataset").body["rows"]
            if job.get("validation"):
                job = dict(job, validationRows=g.get(db, job["validation"], "dataset").body["rows"])

        def progress(i, total, curve):
            update(engine, key, progress=int(99 * i / total), curve=curve[-60:])

        model = job["model"]
        if job["task"] == "train":
            folder = adapter(key)
            folder.mkdir()
            if model == "router":
                labels, w, curve = fit(data, job["epochs"], job["lr"], progress)
                np.savez(folder / "weights.npz", labels=labels, w=w.astype(np.float32))
                result = {"curve": curve, "labels": labels, "parameters": w.size}
            else:
                result = sft(folder, "train", data, job, progress)
        else:
            result = evaluate(model, data, job["external"], progress)
        update(engine, key, status="done", progress=100, finished=g.now(), **result)
    except Stopped:
        return
    except Exception as e:  # noqa: BLE001 - persist an opaque, terminal worker error
        message = (
            str(e)
            if type(e) is ValueError
            and str(e).startswith(("分类标签", "请先安装", "本地 LoRA", "模型未启用"))
            else "执行失败，请检查服务连接及模型环境 · " + type(e).__name__
        )
        try:
            update(engine, key, status="failed", error=message, finished=g.now())
        except Stopped:
            pass
