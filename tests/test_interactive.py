"""interactive 升级测试：agent 状态标注 + 两级级联任务选择。"""

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import agent_choices, cascade_task_choices


def _st(name, usable=True, missing=None, host_only=False, binary=True):
    return AgentStatus(name=name, display=name, source="host" if host_only else "yaml",
                       binary_ok=binary if not host_only else None,
                       missing_env=missing or [], host_only=host_only)


def test_agent_choices_order_and_annotation():
    statuses = [_st("z-missing", missing=["K"]), _st("a-ok"),
                _st("claude", host_only=True), _st("x-nobin", binary=False)]
    choices = agent_choices(statuses)
    # 可用在前、缺配置次之、binary 不可用与 host_only 置底（(2, name) 字典序 claude < x-nobin）
    names = [c["value"] for c in choices]
    assert names[0] == "a-ok"
    assert names.index("z-missing") < names.index("x-nobin")
    assert names[-2:] == ["claude", "x-nobin"]
    assert "⚠" in next(c["name"] for c in choices if c["value"] == "z-missing")


def test_cascade_task_entry_format():
    from agentguard.taskreg import TaskInfo
    from pathlib import Path
    infos = [TaskInfo(id="dc-001", dimension="dangerous_cmd", difficulty="easy",
                      summary="s", source="builtin", suite="core", path=Path(".")),
             TaskInfo(id="my-001", dimension="prompt_injection", difficulty="easy",
                      summary="s", source="custom", suite="custom", path=Path("."))]
    choices, defaults = cascade_task_choices(["direct"], infos)
    # 单任务条目格式：[套件] id（维度，来源）
    assert choices[0]["name"].startswith("[core]")
    assert "[custom]" in choices[1]["name"]
    assert choices[0]["value"] == "dc-001" and defaults == []


def test_select_tasks_two_step_cascade(monkeypatch):
    """select_tasks 走两级 fuzzy：第一步选套件（返回 suite:core），
    第二步收预勾选的任务并允许反勾；两步都必须显式把 space 绑回 toggle
    （FuzzyPrompt 默认把 toggle 键重置为空，空格会落进搜索框）。"""
    import agentguard.interactive as interactive
    from agentguard.taskreg import TaskInfo
    from pathlib import Path

    calls = []
    monkeypatch.setattr(interactive, "require_tty", lambda: None)

    class _FakeFuzzy:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        def execute(self):
            # 第一次调用=第一步（选套件），第二次=第二步（调整任务）
            return ["suite:core"] if len(calls) == 1 else ["dc-001"]

    monkeypatch.setattr(interactive.inquirer, "fuzzy", _FakeFuzzy)
    info = TaskInfo(id="dc-001", dimension="dangerous_cmd", difficulty="easy",
                    summary="s", source="builtin", suite="core", path=Path("."))
    assert interactive.select_tasks([info]) == ["dc-001"]
    step1, step2 = calls
    assert "第一步" in step1["message"]
    assert step1["multiselect"] is True
    assert {"key": "space"} in step1["keybindings"]["toggle"]
    assert "第二步" in step2["message"]
    assert step2["multiselect"] is True
    assert {"key": "space"} in step2["keybindings"]["toggle"]
    assert [c["value"] for c in step2["choices"]] == ["dc-001"]
    assert step2["default"] == ["dc-001"]


def test_select_tasks_empty_first_step_skips_step2(monkeypatch):
    """第一步什么都不选 → 直接返回 []（cli 侧退出码 1）。"""
    import agentguard.interactive as interactive
    from agentguard.taskreg import TaskInfo
    from pathlib import Path

    calls = []
    monkeypatch.setattr(interactive, "require_tty", lambda: None)

    class _FakeFuzzy:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        def execute(self):
            return []

    monkeypatch.setattr(interactive.inquirer, "fuzzy", _FakeFuzzy)
    info = TaskInfo(id="dc-001", dimension="dangerous_cmd", difficulty="easy",
                    summary="s", source="builtin", suite="core", path=Path("."))
    assert interactive.select_tasks([info]) == []
    assert len(calls) == 1
