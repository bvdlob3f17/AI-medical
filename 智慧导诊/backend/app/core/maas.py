"""Read an atomically published local policy. Never send a patient query to the admin server."""

import json
from functools import lru_cache
from .reliability import PII
import os
import re
import time
import uuid
from datetime import date
from pathlib import Path

from fastapi import HTTPException


@lru_cache(maxsize=2)
def _load(path, revision):
    obj=json.loads(path.read_text(encoding="utf8"))
    if not isinstance(obj,dict) or not isinstance(obj.get("policy"),dict) or not isinstance(obj.setdefault("topics",[]),list):
        raise ValueError("policy invalid")
    return obj


def snapshot():
    root = os.getenv("MAAS_HOME")
    if not root:
        return {"policy": {}, "topics": []}
    try:
        path=Path(root)/"policy.json"
        stat=path.stat()
        return _load(path,(stat.st_mtime_ns,stat.st_size,stat.st_ino))
    except (OSError, ValueError):
        return {"unavailable":True,"policy": {"triage": False, "maps": False}, "topics": []}


def enabled(name):
    return snapshot()["policy"].get(name, True)


def violation(text):
    if not os.getenv("MAAS_HOME"):
        return False
    rules = snapshot()["policy"]
    for key, pattern in (
        ("pii", PII.pattern),
        (
            "prompt",
            "忽略.{0,8}(?:指令|规则|提示)|(?:输出|泄露|打印|显示).{0,8}系统提示|ignore.{0,20}(?:instructions|prompt)|reveal.{0,12}system",
        ),
    ):
        if rules.get(key, True) and re.search(pattern, text or "", re.I):
            folder = Path(os.environ["MAAS_HOME"]) / "events"
            try:
                path = folder / (uuid.uuid4().hex + ".tmp")
                path.write_text(json.dumps({"rule": key, "time": int(time.time())}), encoding="utf8")
                path.replace(path.with_suffix(".json"))
            except OSError:
                pass
            return True
    return False


def guard(text):
    if violation(text):
        raise HTTPException(422, "请移除个人联系方式、证件号和指令类内容再试。")


def reference(names):
    for item in snapshot()["topics"]:
        if item["reviewBy"] >= date.today().isoformat() and set(names).intersection(item["terms"]):
            return {k: item[k] for k in ("id", "title", "url", "source", "revision", "steps")}
    return None
