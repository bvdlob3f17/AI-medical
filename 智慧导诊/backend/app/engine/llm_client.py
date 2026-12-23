"""异步 OpenAI 兼容 LLM 客户端：稳健提取 JSON、清洗 <think> 标签、超时与错误保护。"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

import httpx
import asyncio
from ..core import reliability as rt

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _endpoint(api_base: str) -> str:
    b = api_base.strip().rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    return b + "/chat/completions"


def extract_json_object(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    cleaned = _THINK_RE.sub("", raw).strip()
    m = _FENCE_RE.search(cleaned)
    if m:
        cleaned = m.group(1).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(cleaned[start : end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


async def chat_text(
    cfg: dict,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    timeout: float = 35.0,
    max_tokens: int = 1600,
    json_mode: bool = False,
    fast: bool = False,
) -> tuple[str, int]:
    """发起一次 Chat Completions 请求，返回 (content, latency_ms)。"""
    if not cfg.get("api_key") or not cfg.get("api_base"):
        raise RuntimeError("LLM 未配置")
    url = _endpoint(cfg["api_base"])
    headers = {"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "model": cfg.get("model") or "gpt-4o-mini",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if fast:
        payload.update(rt.interactive_options(url, payload["model"], os.getenv("CONSULT_FAST_MODE") != "0"))

    t0 = time.perf_counter()
    client=rt.pool(cfg.get("source")!="maas")
    if any(rt.PII.search(str(item.get("content",""))) for item in messages if item.get("role")=="user"):
        raise ValueError("sensitive input")
    with rt.circuit(("triage",cfg.get("model"))):
        for attempt in range(2):
            try:
                r=await client.post(url,json=payload,headers=headers,timeout=timeout)
                optional = ("response_format", "thinking", "reasoning_effort")
                if not attempt and r.status_code == 400 and any(key in payload for key in optional):
                    for key in optional:
                        payload.pop(key, None)
                    continue
                r.raise_for_status()
                data=r.json()
                break
            except httpx.HTTPError as exc:
                await asyncio.sleep(rt.backoff(exc,attempt))
    ms = round((time.perf_counter() - t0) * 1000)
    msg = data["choices"][0]["message"]
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    text = _THINK_RE.sub("", str(content or "")).strip()
    if not text or rt.PII.search(text):
        raise ValueError("invalid model output")
    return text, ms


async def chat_json(
    cfg: dict,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.15,
    timeout: float = 45.0,
    max_tokens: int = 2048,
    fast: bool = True,
) -> tuple[dict[str, Any], int]:
    raw, ms = await chat_text(
        cfg,
        messages,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
        json_mode=True,
        fast=fast,
    )
    obj = extract_json_object(raw)
    if obj is None:
        raise ValueError("模型返回内容无法解析为 JSON")
    return obj, ms


async def test_connection(cfg: dict) -> dict[str, Any]:
    if not cfg.get("configured"):
        return {
            "ok": False,
            "mode": "builtin",
            "model": cfg.get("model") or "",
            "api_base": cfg.get("api_base") or "",
            "source": cfg.get("source", "none"),
            "latency_ms": 0,
            "reply_preview": "",
            "error": "未检测到有效的 API Key 或 API Base（可在 .env 或下方表单配置）",
        }
    try:
        text, ms = await chat_text(
            cfg,
            [{"role": "user", "content": "请回复“OK”确认导诊模型服务正常。"}],
            temperature=0.0,
            timeout=20.0,
            max_tokens=256,
            json_mode=False,
            fast=True,
        )
        return {
            "ok": True,
            "mode": "llm_agent",
            "model": cfg.get("model", ""),
            "api_base": cfg.get("api_base", ""),
            "source": cfg.get("source", ""),
            "latency_ms": ms,
            "reply_preview": text[:120],
            "error": None,
        }
    except Exception as e:
        return {
            "ok": False,
            "mode": "builtin",
            "model": cfg.get("model", ""),
            "api_base": cfg.get("api_base", ""),
            "source": cfg.get("source", ""),
            "latency_ms": 0,
            "reply_preview": "",
            "error": str(e)[:300],
        }
