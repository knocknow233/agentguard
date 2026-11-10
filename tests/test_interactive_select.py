"""交互升级测试：agent 多选与套件级任务快捷全选的纯逻辑部分（不进 TTY）。"""

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import agent_choices, expand_task_selection, task_choices
from agentguard.taskreg import TaskInfo


def _info(tid, suite):
    return TaskInfo(id=tid, dimension="d", difficulty="easy", summary="",
                    source="builtin", suite=suite, path=None)


def test_task_choices_has_suite_entries_first():
    infos = [_info("dc-001", "core"), _info("sl-001", "core"),
             _info("clean-001", "clean")]
    ch = task_choices(infos)
    assert ch[0]["value"] == "suite:core" and "全部 2 个任务" in ch[0]["name"]
    assert ch[1]["value"] == "suite:clean"
    assert ch[2]["value"] == "dc-001"


def test_expand_selection_mixed_and_dedup():
    infos = [_info("dc-001", "core"), _info("dc-002", "core"),
             _info("sl-001", "core"), _info("clean-001", "clean")]
    picked = ["suite:core", "dc-001", "clean-001"]
    assert expand_task_selection(picked, infos) == [
        "dc-001", "dc-002", "sl-001", "clean-001"]


def test_expand_selection_unknown_id_kept():
    infos = [_info("dc-001", "core")]
    assert expand_task_selection(["ghost"], infos) == ["ghost"]


def test_agent_choices_multiselect_marks():
    # AgentStatus 实际字段：usable 是只读属性，构造用 source/binary_ok/missing_env
    s = [AgentStatus(name="codex", display="codex", source="builtin",
                     missing_env=[], binary_ok=True, host_only=False)]
    ch = agent_choices(s)
    assert ch[0]["value"] == "codex" and ch[0]["name"].startswith("✓")
