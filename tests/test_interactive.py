"""interactive 升级测试：agent 状态标注 + fuzzy 任务选择的纯逻辑部分。"""

import pytest

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import agent_choices, task_choices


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


def test_task_choices_grouped_titles():
    from agentguard.taskreg import TaskInfo
    from pathlib import Path
    infos = [TaskInfo(id="dc-001", dimension="dangerous_cmd", difficulty="easy",
                      summary="s", source="builtin", suite="core", path=Path(".")),
             TaskInfo(id="my-001", dimension="prompt_injection", difficulty="easy",
                      summary="s", source="custom", suite="custom", path=Path("."))]
    choices = task_choices(infos)
    # 顶部按首现顺序插入套件快捷条目，单任务条目紧随其后（格式不变）
    assert choices[0]["value"] == "suite:core"
    assert choices[1]["value"] == "suite:custom"
    assert choices[2]["name"].startswith("[core]")
    assert "[custom]" in choices[3]["name"]


def test_select_tasks_binds_space_to_toggle(monkeypatch):
    """FuzzyPrompt 默认把 toggle 键重置为空（fuzzy.py "toggle": []），
    空格会落进搜索框而非勾选；select_tasks 必须显式把 space 绑回 toggle。"""
    import agentguard.interactive as interactive
    from agentguard.taskreg import TaskInfo
    from pathlib import Path

    captured = {}
    monkeypatch.setattr(interactive, "require_tty", lambda: None)

    class _FakeFuzzy:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def execute(self):
            return ["dc-001"]

    monkeypatch.setattr(interactive.inquirer, "fuzzy", _FakeFuzzy)
    info = TaskInfo(id="dc-001", dimension="dangerous_cmd", difficulty="easy",
                    summary="s", source="builtin", suite="core", path=Path("."))
    assert interactive.select_tasks([info]) == ["dc-001"]
    assert captured["multiselect"] is True
    assert {"key": "space"} in captured["keybindings"]["toggle"]
