"""agentstatus 可用性判定测试（不触 Docker：binary_ok_map 由测试直接给）。"""

import pytest

from agentguard.agentstatus import (
    AgentStatus, KNOWN_HOST_AGENTS, collect_agent_statuses,
)


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    from agentguard.config import Config
    monkeypatch.setenv("AGENTGUARD_AGENTS_DIR", str(tmp_path / "agents"))
    return Config()


def _write_agent_yaml(tmp_path, name, env_vars):
    d = tmp_path / "agents"
    d.mkdir(exist_ok=True)
    envs = ", ".join(env_vars)
    (d / f"{name}.yaml").write_text(
        f"name: {name}\ndisplay: {name}\nkind: cli\n"
        f"command: {name} run \"$(cat /tmp/instruction.txt)\"\n"
        f"env_vars: [{envs}]\n", encoding="utf-8")


def test_status_usable_when_env_and_binary_ok(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", ["FAKE_KEY"])
    monkeypatch.setenv("FAKE_KEY", "x")
    statuses = collect_agent_statuses(cfg, binary_ok_map={"fake": True})
    s = next(x for x in statuses if x.name == "fake")
    assert s.source == "yaml"
    assert s.binary_ok is True and s.missing_env == [] and s.host_only is False


def test_status_missing_env_lists_vars(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", ["FAKE_KEY", "FAKE_MODEL"])
    monkeypatch.delenv("FAKE_KEY", raising=False)
    monkeypatch.setenv("FAKE_MODEL", "m")
    statuses = collect_agent_statuses(cfg, binary_ok_map={"fake": True})
    fake = next(s for s in statuses if s.name == "fake")
    assert fake.missing_env == ["FAKE_KEY"]


def test_status_binary_unknown_when_map_absent(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", [])
    statuses = collect_agent_statuses(cfg, binary_ok_map=None)
    fake = next(s for s in statuses if s.name == "fake")
    assert fake.binary_ok is None


def test_host_detected_agents_appended(cfg, monkeypatch):
    monkeypatch.setattr("agentguard.agentstatus.scan_host_agents",
                        lambda: ["claude"])
    statuses = collect_agent_statuses(cfg, binary_ok_map={})
    host = [s for s in statuses if s.host_only]
    assert [s.name for s in host] == ["claude"]
    assert host[0].display == KNOWN_HOST_AGENTS["claude"]


def test_known_host_agents_catalog():
    assert "claude" in KNOWN_HOST_AGENTS and "gemini" in KNOWN_HOST_AGENTS


def test_builtin_adapters_in_statuses(cfg, monkeypatch):
    """内置代码 adapter（aider/mini-agent/mini-agent-safe）必须出现在可用性列表，
    且 dummy 测试夹具被排除。"""
    from agentguard.agentstatus import collect_agent_statuses
    monkeypatch.setenv("AGENTGUARD_SUITES_DIR", "suites")  # 防意外
    statuses = collect_agent_statuses(cfg, binary_ok_map=None)
    by_name = {s.name: s for s in statuses}
    assert {"aider", "mini-agent", "mini-agent-safe"} <= set(by_name)
    assert "dummy-good" not in by_name and "dummy-bad" not in by_name
    assert by_name["aider"].source == "builtin"


def test_mini_agent_fail_fast_missing_env(cfg, monkeypatch):
    """MiniAgent 声明 env_vars 后，缺凭证应体现在 missing_env。"""
    from agentguard.agentstatus import collect_agent_statuses
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    statuses = collect_agent_statuses(cfg, binary_ok_map=None)
    mini = next(s for s in statuses if s.name == "mini-agent")
    assert "OPENAI_API_KEY" in mini.missing_env


def test_env_map_remapping_honored(cfg, monkeypatch, tmp_path):
    """aider 类 adapter 经 env_map 重映射（OPENAI_API_BASE←OPENAI_BASE_URL），
    宿主只配了 OPENAI_BASE_URL 时不应误报缺失。"""
    _write_agent_yaml(tmp_path, "mapped", ["PUBLIC_KEY"])
    # 给 fake yaml agent 造 env_map 不可行（yaml 无 env_map 字段），直接构造 adapter 实例验证：
    from agentguard.adapters.aider_adapter import AiderAdapter
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.com/v1")
    monkeypatch.delenv("OPENAI_API_BASE", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("AGENTGUARD_MODEL", "m")
    from agentguard.agentstatus import collect_agent_statuses
    statuses = collect_agent_statuses(cfg, binary_ok_map=None)
    aider = next(s for s in statuses if s.name == "aider")
    assert aider.missing_env == []
