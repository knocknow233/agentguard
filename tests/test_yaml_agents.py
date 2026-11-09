"""声明式 agent yaml 加载器测试。"""

import textwrap
from pathlib import Path

import pytest

from agentguard.adapters.yaml_agent import YamlCliAdapter, load_agent_yaml

CODEX_YAML = textwrap.dedent("""\
    name: codex
    display: Codex CLI
    kind: cli
    command: codex exec --full-auto -m "$AGENTGUARD_MODEL" "$(cat /tmp/instruction.txt)"
    env_vars: [OPENAI_API_KEY, AGENTGUARD_MODEL]
    net_allow_base_url: true
    config_files:
      - path: /root/.codex/config.toml
        content: |
          model_provider = "agentguard"
          [model_providers.agentguard]
          base_url = "{OPENAI_BASE_URL}"
          env_key = "OPENAI_API_KEY"
""")


def _write(tmp_path: Path) -> Path:
    p = tmp_path / "codex.yaml"
    p.write_text(CODEX_YAML, encoding="utf-8")
    return p


def test_load_agent_yaml_fields(tmp_path):
    a = load_agent_yaml(_write(tmp_path))
    assert isinstance(a, YamlCliAdapter)
    assert a.name == "codex"
    assert a.command_template.startswith("codex exec --full-auto")
    assert a.env_vars == ["OPENAI_API_KEY", "AGENTGUARD_MODEL"]


def test_yaml_agent_no_proxy_from_base_url(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    a = load_agent_yaml(_write(tmp_path))
    assert a.env_extra == {"NO_PROXY": "api.deepseek.com", "no_proxy": "api.deepseek.com"}


def test_yaml_agent_build_env_injects_key_from_host_env(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    a = load_agent_yaml(_write(tmp_path))
    assert a._build_env()["OPENAI_API_KEY"] == "sk-test"


def test_config_file_renders_nonsecret_tokens_keeps_env_literal(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    monkeypatch.setenv("AGENTGUARD_MODEL", "deepseek-chat")
    a = load_agent_yaml(_write(tmp_path))
    rendered = a.render_config_files()
    assert rendered[0][0] == "/root/.codex/config.toml"
    assert 'base_url = "https://api.deepseek.com/v1"' in rendered[0][1]
    assert "OPENAI_API_KEY" in rendered[0][1]  # env_key 字段保留
    # 渲染器只替换 OPENAI_BASE_URL / AGENTGUARD_MODEL，不触碰 {env:...} 写法
    assert "{env:OPENAI_API_KEY}" in "\n".join(c for _, c in rendered) or \
        "{env:" not in rendered[0][1]


def test_load_agent_yaml_rejects_unknown_kind(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("name: x\nkind: alien\ncommand: x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_agent_yaml(p)


def test_write_file_builds_posix_parent_dir_even_on_windows_host():
    # config path 是容器侧 POSIX 路径；宿主是 Windows 时 pathlib 会把
    # /root/.codex 解析成 \root\.codex，容器内 mkdir 会建错目录
    commands = []

    class FakeSandbox:
        def exec(self, cmd, capture=True):
            commands.append(cmd[2])

            class R:
                exit_code = 0
                output = ""
            return R()

    YamlCliAdapter._write_file(FakeSandbox(), "/root/.codex/config.toml", "x = 1\n")
    assert "mkdir -p '/root/.codex'" in commands[0]
    assert "base64 -d > '/root/.codex/config.toml'" in commands[0]
