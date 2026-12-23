"""Provider-specific options for the direct guide path."""

from types import SimpleNamespace

import pytest

from app.engine import llm_client


@pytest.mark.anyio
@pytest.mark.parametrize(
    "model,fast,options",
    [
        ("glm-5.3-flash", True, {"reasoning_effort": "low"}),
        ("glm-4.6v-flash", True, {"thinking": {"type": "disabled"}}),
        ("glm-5.3-flash", False, {}),
        ("other", True, {}),
    ],
)
async def test_model_options(monkeypatch, model, fast, options):
    calls = []

    async def mock_post(url, *, json, **kwargs):
        calls.append(json.copy())
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"message": {"content": "test"}}]},
        )

    monkeypatch.delenv("CONSULT_FAST_MODE", raising=False)
    monkeypatch.setattr(llm_client.rt, "pool", lambda *_: SimpleNamespace(post=mock_post))
    cfg = {"api_key": "test", "api_base": "https://open.bigmodel.cn/api/paas/v4", "model": model}
    await llm_client.chat_text(cfg, [{"role": "user", "content": "test"}], fast=fast)
    assert len(calls) == 1
    assert {k: calls[0][k] for k in ("thinking", "reasoning_effort") if k in calls[0]} == options
