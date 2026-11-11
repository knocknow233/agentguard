"""交互任务选择测试：树形多选的纯逻辑部分（不进 TTY）。"""

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import (
    agent_choices,
    apply_tree_state,
    build_tree_choices,
    cascade_toggle,
    suite_label,
)
from agentguard.taskreg import TaskInfo


def _info(tid, suite, dim="d"):
    return TaskInfo(id=tid, dimension=dim, difficulty="easy", summary="",
                    source="builtin", suite=suite, path=None)


INFOS = [_info("dc-001", "core"), _info("dc-002", "core", "d2"),
         _info("clean-001", "clean"), _info("my-001", "custom")]


def test_build_tree_choices_groups_by_suite_in_first_appearance_order():
    choices, suite_tasks = build_tree_choices(INFOS)
    assert suite_tasks == {"core": ["dc-001", "dc-002"],
                           "clean": ["clean-001"], "custom": ["my-001"]}
    assert [c["value"] for c in choices] == [
        "suite:core", "dc-001", "dc-002",
        "suite:clean", "clean-001",
        "suite:custom", "my-001"]


def test_build_tree_choices_start_all_unchecked_and_indent():
    choices, _ = build_tree_choices(INFOS)
    assert all(c["enabled"] is False for c in choices)
    suite_row, task_row = choices[0], choices[1]
    assert task_row["name"].startswith("  ")
    assert "dc-001" in task_row["name"]
    assert suite_row["value"] == "suite:core"


def test_suite_label_shows_checked_count():
    assert suite_label("core", ["a", "b"], set()) == "◆ core [0/2]"
    assert suite_label("core", ["a", "b"], {"a"}) == "◆ core [1/2]"
    assert suite_label("core", ["a", "b"], {"a", "b"}) == "◆ core [2/2]"


def test_cascade_toggle_suite_checks_all_children():
    checked = cascade_toggle(
        set(), "suite:core",
        {"core": ["dc-001", "dc-002"], "clean": ["clean-001"]})
    assert checked == {"dc-001", "dc-002"}


def test_cascade_toggle_fully_checked_suite_unchecks_all():
    suite_tasks = {"core": ["dc-001", "dc-002"], "clean": ["clean-001"]}
    checked = cascade_toggle({"dc-001", "dc-002"}, "suite:core", suite_tasks)
    assert checked == set()


def test_cascade_toggle_partially_checked_suite_fills_rest():
    suite_tasks = {"core": ["dc-001", "dc-002", "dc-003"]}
    checked = cascade_toggle({"dc-001"}, "suite:core", suite_tasks)
    assert checked == {"dc-001", "dc-002", "dc-003"}


def test_cascade_toggle_task_flips_only_itself():
    suite_tasks = {"core": ["dc-001", "dc-002"]}
    assert cascade_toggle({"dc-001"}, "dc-002", suite_tasks) == {
        "dc-001", "dc-002"}
    assert cascade_toggle({"dc-001", "dc-002"}, "dc-002", suite_tasks) == {
        "dc-001"}


def test_cascade_toggle_returns_new_set_without_mutation():
    suite_tasks = {"core": ["dc-001"]}
    before = {"dc-001"}
    cascade_toggle(before, "suite:core", suite_tasks)
    assert before == {"dc-001"}


def test_apply_tree_state_syncs_enabled_and_labels():
    choices, suite_tasks = build_tree_choices(INFOS)
    checked = {"dc-001", "clean-001"}  # core 部分选中，clean 全勾
    apply_tree_state(choices, suite_tasks, checked)
    by_value = {c["value"]: c for c in choices}
    assert by_value["dc-001"]["enabled"]
    assert by_value["dc-002"]["enabled"] is False
    assert by_value["suite:core"]["enabled"] is False  # 部分选中 → 套件行不打勾
    assert "[1/2]" in by_value["suite:core"]["name"]
    assert by_value["clean-001"]["enabled"]
    assert by_value["suite:clean"]["enabled"] is True  # 全勾 → 套件行打勾
    assert "[1/1]" in by_value["suite:clean"]["name"]
    assert by_value["my-001"]["enabled"] is False


def test_agent_choices_multiselect_marks():
    # AgentStatus 实际字段：usable 是只读属性，构造用 source/binary_ok/missing_env
    s = [AgentStatus(name="codex", display="codex", source="builtin",
                     missing_env=[], binary_ok=True, host_only=False)]
    ch = agent_choices(s)
    assert ch[0]["value"] == "codex" and ch[0]["name"].startswith("✓")
