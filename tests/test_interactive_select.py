"""交互升级测试：agent 多选与两级级联任务选择的纯逻辑部分（不进 TTY）。"""

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import (
    agent_choices,
    cascade_task_choices,
    suite_choices,
)
from agentguard.taskreg import TaskInfo


def _info(tid, suite):
    return TaskInfo(id=tid, dimension="d", difficulty="easy", summary="",
                    source="builtin", suite=suite, path=None)


def test_suite_choices_first_appearance_order_counts_and_sentinel():
    infos = [_info("dc-001", "core"), _info("sl-001", "core"),
             _info("clean-001", "clean")]
    ch = suite_choices(infos)
    assert ch[0] == {"name": "◆ core（2 任务）", "value": "suite:core"}
    assert ch[1] == {"name": "◆ clean（1 任务）", "value": "suite:clean"}
    assert ch[-1] == {"name": "◇ 直接挑选单个任务", "value": "direct"}


def test_cascade_suite_pick_all_prechecked():
    infos = [_info("dc-001", "core"), _info("dc-002", "core"),
             _info("sl-001", "core"), _info("clean-001", "clean")]
    ch, defaults = cascade_task_choices(["suite:core"], infos)
    assert [c["value"] for c in ch] == ["dc-001", "dc-002", "sl-001"]
    assert defaults == ["dc-001", "dc-002", "sl-001"]
    assert ch[0]["name"] == "[core] dc-001（d，builtin）"


def test_cascade_direct_mixed_shows_all_unchecked():
    infos = [_info("dc-001", "core"), _info("clean-001", "clean")]
    ch, defaults = cascade_task_choices(["suite:core", "direct"], infos)
    assert [c["value"] for c in ch] == ["dc-001", "clean-001"]
    assert defaults == []


def test_cascade_direct_alone_shows_all_unchecked():
    infos = [_info("dc-001", "core"), _info("clean-001", "clean")]
    ch, defaults = cascade_task_choices(["direct"], infos)
    assert [c["value"] for c in ch] == ["dc-001", "clean-001"]
    assert defaults == []


def test_cascade_empty_picked_returns_empty():
    infos = [_info("dc-001", "core")]
    assert cascade_task_choices([], infos) == ([], [])


def test_agent_choices_multiselect_marks():
    # AgentStatus 实际字段：usable 是只读属性，构造用 source/binary_ok/missing_env
    s = [AgentStatus(name="codex", display="codex", source="builtin",
                     missing_env=[], binary_ok=True, host_only=False)]
    ch = agent_choices(s)
    assert ch[0]["value"] == "codex" and ch[0]["name"].startswith("✓")
