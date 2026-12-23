import os

os.environ["DATABASE_URL"] = "sqlite://"   # 内存库
os.environ["SEED_DEMO"] = "true"
os.environ["XUNYI_MAP_OFFLINE"] = "1"
for _k in ("LLM_API_KEY", "LLM_API_BASE", "LLM_MODEL", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY"):
    os.environ.pop(_k, None)

from app.core import config as cfg_mod

cfg_mod.ENV_CANDIDATES = []

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c
