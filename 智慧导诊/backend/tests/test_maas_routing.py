"""A withdrawn MaaS service must not fall back to an unrelated cloud provider."""
import json

from app.core.config import resolve_llm_config


def test_managed_route_and_safe_withdrawal(tmp_path, monkeypatch):
    monkeypatch.setenv("MAAS_HOME", str(tmp_path))
    monkeypatch.setenv("MAAS_PORT", "18017")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    (tmp_path / "bridge.key").write_text("fixture-bridge", encoding="ascii")
    policy = tmp_path / "policy.json"
    state = {"policy": {"triage": True}, "triageManaged": True, "triageRoute": "example"}
    policy.write_text(json.dumps(state), encoding="utf8")
    cfg = resolve_llm_config()
    assert cfg["configured"] and cfg["model"] == "example"
    assert cfg["api_base"] == "http://127.0.0.1:18017/v1"
    assert cfg["api_key"] == "fixture-bridge:triage"
    state["triageRoute"] = ""
    policy.write_text(json.dumps(state), encoding="utf8")
    cfg = resolve_llm_config()
    assert not cfg["configured"] and cfg["api_key"] == ""
    policy.unlink()
    assert not resolve_llm_config()["configured"]
