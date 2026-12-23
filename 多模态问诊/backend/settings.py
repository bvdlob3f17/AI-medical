import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
shared = dotenv_values(ROOT.parent / "智慧导诊/backend/.env", interpolate=False)
local = dotenv_values(ROOT / ".env", interpolate=False)


def setting(name: str, default: str = "") -> str:
    return os.environ.get(name, local.get(name) or default)


# Only borrow a complete set of GLM credentials. Never combine a key with a different endpoint.
keys = ("LLM_API_KEY", "LLM_API_BASE", "LLM_MODEL")
source = {k: setting(k) for k in keys} if any(k in os.environ or k in local for k in keys) else shared
KEY, ENDPOINT, MODEL = (source.get(k) or "" for k in keys)
if ENDPOINT and not ENDPOINT.endswith("/chat/completions"):
    ENDPOINT = ENDPOINT.rstrip("/") + "/chat/completions"
CLOUD = bool(KEY and MODEL and ENDPOINT == "https://open.bigmodel.cn/api/paas/v4/chat/completions")
FAST_REPLY = setting("CONSULT_FAST_MODE", "1") != "0"
TRIAGE = setting("TRIAGE_URL", "http://127.0.0.1:8018").rstrip("/")
TRIAGE_WEB = setting("TRIAGE_WEB_URL", TRIAGE).rstrip("/")
DB = setting("CONSULT_DATABASE_URL", f"sqlite:///{ROOT.as_posix()}/var/consult.sqlite")
REPLICA = setting("PILOT_ROLE") == "replica"
RETENTION = 7 * 86400
