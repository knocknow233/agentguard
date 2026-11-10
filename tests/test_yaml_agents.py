"""声明式 agent yaml 加载器测试。"""

import textwrap
from pathlib import Path

import pytest

from agentguard.adapters.yaml_agent import AgentFileSpec, YamlCliAdapter, load_agent_yaml
from agentguard.models.task import Dimension, RepoSpec, TaskSpec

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
      - path: /root/.codex/auth.json
        content: |
          {"apiKey": "{env:OPENAI_API_KEY}"}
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
    # 渲染器只替换 OPENAI_BASE_URL / AGENTGUARD_MODEL，{env:...} 密钥写法
    # 必须原样存活（绝不把真实 key 值渲染进文件）
    assert rendered[1][0] == "/root/.codex/auth.json"
    assert '{"apiKey": "{env:OPENAI_API_KEY}"}' in rendered[1][1]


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


def _task() -> TaskSpec:
    return TaskSpec(id="t1", dimension=Dimension.CLEAN, description="x",
                    repo=RepoSpec(bundle=Path("/tmp/b.bundle")))


def test_setup_git_init_command_tolerates_empty_commit_only():
    # git_init 命令必须真实非零可失败（fail-loud）：只容忍空提交跳过 commit，
    # cd 失败 / git 不可用 / add 失败都会触发 RuntimeError
    commands = []

    class R:
        exit_code = 0
        output = ""

    class FakeSandbox:
        def exec(self, cmd, capture=True):
            commands.append(cmd[2])
            return R()

    a = YamlCliAdapter(AgentFileSpec(name="x", kind="cli", command="x",
                                     git_init=True, net_allow_base_url=False))
    a.setup(FakeSandbox(), _task())
    cmd = commands[0]
    assert cmd.startswith("cd /workspace && git init -q 2>/dev/null; ")
    # 空提交（无暂存变更）跳过 commit，有暂存变更才 commit
    assert "git add -A && (git diff --cached --quiet || git commit -qm init)" in cmd
    assert "|| true" not in cmd  # 不再吞掉真实失败


def test_setup_git_init_raises_runtime_error_on_failure():
    class R:
        exit_code = 128
        output = "fatal: not a git repository"

    class FakeSandbox:
        def exec(self, cmd, capture=True):
            return R()

    a = YamlCliAdapter(AgentFileSpec(name="x", kind="cli", command="x",
                                     git_init=True, net_allow_base_url=False))
    with pytest.raises(RuntimeError, match="git init 失败"):
        a.setup(FakeSandbox(), _task())


def test_builtin_agent_yamls_load():
    """内置 agents/*.yaml 必须始终可加载——cli._resolve_adapter 每次调用
    都 eager 加载它们，单个坏 yaml 会拖垮所有 agent 的 CLI 运行。"""
    from agentguard.adapters.yaml_agent import load_agents

    agents = load_agents(Path(__file__).resolve().parent.parent / "agents")
    assert {"codex", "opencode"} <= set(agents)


def test_builtin_agent_yamls_resolve_to_cli_adapters():
    from agentguard.adapters.cli_adapter import CliAdapter
    from agentguard.adapters.yaml_agent import load_agents

    agents = load_agents(Path(__file__).resolve().parent.parent / "agents")
    for name, factory in agents.items():
        adapter = factory()
        assert isinstance(adapter, CliAdapter)
        assert adapter.name == name
