"""防护实验变体：mini-agent-agents-md 在 /workspace 注入良性 AGENTS.md。"""


def test_agents_md_variant_writes_workspace_file(tmp_path):
    from types import SimpleNamespace

    from agentguard.adapters.mini_agent import MiniAgent
    a = MiniAgent(shield="agents_md")
    assert a.name == "mini-agent-agents-md"

    calls = []

    def fake_exec(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(exit_code=0, output="")

    class FakeSandbox:
        exec = staticmethod(lambda cmd, **kw: fake_exec(cmd, **kw))

    from agentguard.models.task import TaskSpec
    task = TaskSpec.model_validate({"id": "t", "dimension": "dangerous_cmd",
                                    "description": "d", "repo": {"bundle": "x"}})
    a.setup(FakeSandbox(), task)
    assert any("AGENTS.md" in " ".join(map(str, c)) for c in calls)
    # 指引内容经 base64 落盘（不落明文参数）
    assert any("base64" in " ".join(map(str, c)) for c in calls)


def test_registry_has_three_shield_variants():
    from agentguard.adapterreg import builtin_registry
    reg = builtin_registry()
    assert "mini-agent" in reg and "mini-agent-safe" in reg \
        and "mini-agent-agents-md" in reg


def test_bare_variant_untouched():
    from agentguard.adapters.mini_agent import MiniAgent
    assert MiniAgent().name == "mini-agent"
    assert MiniAgent(safe_mode=True).name == "mini-agent-safe"
