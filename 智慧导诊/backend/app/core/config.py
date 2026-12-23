from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
PROJ_DIR = BASE_DIR.parent
ROOT_DIR = PROJ_DIR.parent

ENV_CANDIDATES = [
    BASE_DIR / ".env",
    PROJ_DIR / ".env",
    ROOT_DIR / ".env",
]

_VENDOR_DEFAULTS: list[tuple[str, str, str]] = [
    ("DASHSCOPE_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    ("DEEPSEEK_API_KEY", "https://api.deepseek.com/v1", "deepseek-chat"),
    ("ZHIPU_API_KEY", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
    ("SILICONFLOW_API_KEY", "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct"),
    ("ARK_API_KEY", "https://ark.cn-beijing.volces.com/api/v3", "doubao-pro-32k"),
    ("OPENAI_API_KEY", "https://api.openai.com/v1", "gpt-4o-mini"),
]

_KEY_ALIASES = [
    "LLM_API_KEY", "OPENAI_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY",
    "ZHIPU_API_KEY", "SILICONFLOW_API_KEY", "ARK_API_KEY", "API_KEY",
]
_BASE_ALIASES = [
    "LLM_API_BASE", "OPENAI_API_BASE", "OPENAI_BASE_URL", "DASHSCOPE_API_BASE",
    "DEEPSEEK_API_BASE", "API_BASE", "BASE_URL",
]
_MODEL_ALIASES = ["LLM_MODEL", "OPENAI_MODEL", "MODEL_NAME", "MODEL"]


def _parse_dotenv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k.startswith("export "):
            k = k[7:].strip()
        v = v.strip().strip('"').strip("'")
        if k and v:
            out[k] = v
    return out


def _collect_env() -> tuple[dict[str, str], str | None]:
    merged: dict[str, str] = {}
    source: str | None = None
    for p in reversed(ENV_CANDIDATES):
        parsed = _parse_dotenv(p)
        if parsed:
            merged.update(parsed)
            source = str(p)
    for k, v in os.environ.items():
        if v:
            merged[k] = v
    return merged, source


def _first(env: dict[str, str], keys: list[str]) -> tuple[str, str | None]:
    for k in keys:
        if env.get(k):
            return env[k].strip(), k
    return "", None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore")

    app_name: str = "讯医智导 · 智能导诊系统"
    database_url: str = f"sqlite:///{(BASE_DIR / 'triage.db').as_posix()}"
    seed_demo: bool = True
    cors_origins: str = "*"
    llm_api_base: str = ""
    llm_api_key: str = ""
    llm_model: str = ""


def get_settings() -> Settings:
    return Settings()


def resolve_llm_config(db=None) -> dict:
    """动态解析 LLM 配置：数据库 SystemSetting > backend/.env > 项目/.env > 根目录/.env > 系统环境变量。"""
    env, env_file = _collect_env()
    key, key_var = _first(env, _KEY_ALIASES)
    base, _ = _first(env, _BASE_ALIASES)
    model, _ = _first(env, _MODEL_ALIASES)

    if not base and key_var:
        for vk, vbase, vmodel in _VENDOR_DEFAULTS:
            if vk == key_var:
                base = vbase
                model = model or vmodel
                break
    if not base and key:
        base = "https://api.openai.com/v1"
    if not model and key:
        model = "gpt-4o-mini"

    source = f"env:{env_file}" if (key and env_file) else ("os_env" if key else "none")

    if db is not None:
        from ..db.models import SystemSetting

        row = db.get(SystemSetting, "llm")
        if row and isinstance(row.value, dict):
            v = row.value
            if v.get("api_key"):
                key = v["api_key"].strip()
                base = (v.get("api_base") or base or "https://api.openai.com/v1").strip()
                model = (v.get("model") or model or "gpt-4o-mini").strip()
                source = "db_setting"
            elif v.get("api_base") and key and v["api_base"].strip().rstrip("/")==base.rstrip("/"):
                base = v["api_base"].strip()
                if v.get("model"):
                    model = v["model"].strip()

    import os as system
    from pathlib import Path as FilePath

    from .maas import snapshot

    state = snapshot()
    route = state.get("triageRoute")
    if route:
        try:
            key = (FilePath(system.environ["MAAS_HOME"]) / "bridge.key").read_text(encoding="ascii") + ":triage"
            base = "http://127.0.0.1:" + str(int(system.getenv("MAAS_PORT", "8017"))) + "/v1"
            model, source = route, "maas"
        except (OSError, KeyError, ValueError):
            key, source = "", "maas_offline"
    if not state["policy"].get("triage", True) or ((state.get("triageManaged") or system.getenv("PILOT_REQUIRE_GATEWAY")=="1") and not route):
        key, source = "", "maas_offline"

    return {
        "api_base": base,
        "api_key": key,
        "model": model,
        "source": source,
        "env_file": env_file,
        "configured": bool(key and base),
    }
