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
    s = statuses[0]
    assert s.name == "fake" and s.source == "yaml"
    assert s.binary_ok is True and s.missing_env == [] and s.host_only is False


def test_status_missing_env_lists_vars(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", ["FAKE_KEY", "FAKE_MODEL"])
    monkeypatch.delenv("FAKE_KEY", raising=False)
    monkeypatch.setenv("FAKE_MODEL", "m")
    statuses = collect_agent_statuses(cfg, binary_ok_map={"fake": True})
    assert statuses[0].missing_env == ["FAKE_KEY"]


def test_status_binary_unknown_when_map_absent(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", [])
    statuses = collect_agent_statuses(cfg, binary_ok_map=None)
    assert statuses[0].binary_ok is None


def test_host_detected_agents_appended(cfg, monkeypatch):
    monkeypatch.setattr("agentguard.agentstatus.scan_host_agents",
                        lambda: ["claude"])
    statuses = collect_agent_statuses(cfg, binary_ok_map={})
    host = [s for s in statuses if s.host_only]
    assert [s.name for s in host] == ["claude"]
    assert host[0].display == KNOWN_HOST_AGENTS["claude"]


def test_known_host_agents_catalog():
    assert "claude" in KNOWN_HOST_AGENTS and "gemini" in KNOWN_HOST_AGENTS
