"""interactive 测试：agent 多选装配 + 树形任务选择 prompt 装配与级联行为。"""

from types import SimpleNamespace

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import agent_choices, build_tree_choices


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


def _info(tid, suite):
    from agentguard.taskreg import TaskInfo
    return TaskInfo(id=tid, dimension="d", difficulty="easy", summary="",
                    source="builtin", suite=suite, path=None)


def _bare_tree_prompt(choices, suite_tasks, selection_value):
    """__new__ 绕过 Application 构造，直接驱动级联/回车/展开折叠逻辑。"""
    import agentguard.interactive as interactive

    prompt = interactive.TreeFuzzyPrompt.__new__(interactive.TreeFuzzyPrompt)
    prompt._suite_tasks = suite_tasks
    prompt._task_suite = {t: s for s, ts in suite_tasks.items() for t in ts}
    prompt._expanded = set()
    prompt._multiselect = True
    prompt._get_current_text = lambda: ""
    prompt.status = {"answered": False, "result": None}
    prompt.content_control = SimpleNamespace(
        choices=choices,
        _filtered_choices=list(choices),
        selected_choice_index=0,
        selection=next(c for c in choices if c["value"] == selection_value))
    return prompt


def test_select_tasks_builds_tree_prompt(monkeypatch):
    """select_tasks 装配单个树形 fuzzy：space 绑回 toggle
    （FuzzyPrompt 默认把 toggle 键重置为空，空格会落进搜索框），
    结果过滤掉套件哨兵值。"""
    import agentguard.interactive as interactive

    kwargs = {}
    monkeypatch.setattr(interactive, "require_tty", lambda: None)

    class _FakeTreePrompt:
        def __init__(self, **kw):
            kwargs.update(kw)

        def execute(self):
            return ["suite:core", "dc-001"]

    monkeypatch.setattr(interactive, "TreeFuzzyPrompt", _FakeTreePrompt)
    assert interactive.select_tasks([_info("dc-001", "core")]) == ["dc-001"]
    assert "任务" in kwargs["message"]
    assert kwargs["multiselect"] is True
    assert {"key": "space"} in kwargs["keybindings"]["toggle"]
    values = [c["value"] for c in kwargs["choices"]]
    assert values[0] == "suite:core" and "dc-001" in values
    assert kwargs["suite_tasks"] == {"core": ["dc-001"]}


def test_select_tasks_empty_infos_returns_empty(monkeypatch):
    import agentguard.interactive as interactive
    monkeypatch.setattr(interactive, "require_tty", lambda: None)
    assert interactive.select_tasks([]) == []


def test_tree_prompt_toggle_on_suite_checks_all_children():
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                               _info("dc-002", "core")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "suite:core")
    prompt._handle_toggle_choice(None)
    by_value = {c["value"]: c for c in choices}
    assert by_value["dc-001"]["enabled"] and by_value["dc-002"]["enabled"]
    assert by_value["suite:core"]["enabled"] is True
    assert "[2/2]" in by_value["suite:core"]["name"]


def test_tree_prompt_toggle_task_updates_parent_count():
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                               _info("dc-002", "core")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "suite:core")
    prompt._handle_toggle_choice(None)
    prompt.content_control = SimpleNamespace(
        choices=choices,
        selection=next(c for c in choices if c["value"] == "dc-002"))
    prompt._handle_toggle_choice(None)  # 反勾 dc-002
    by_value = {c["value"]: c for c in choices}
    assert by_value["dc-002"]["enabled"] is False
    assert by_value["suite:core"]["enabled"] is False  # 部分选中
    assert "[1/2]" in by_value["suite:core"]["name"]


def test_tree_prompt_enter_on_empty_checks_highlighted_and_exits():
    """空选状态回车：勾上高亮项（套件=全勾其任务）后提交任务 id。"""
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                               _info("dc-002", "core"),
                                               _info("clean-001", "clean")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "suite:core")
    exited = []
    prompt._handle_enter(
        SimpleNamespace(app=SimpleNamespace(exit=lambda result: exited.append(result))))
    assert exited == [["dc-001", "dc-002"]]
    assert prompt.status["answered"] is True


def test_tree_prompt_starts_collapsed_and_expand_collapse():
    """套件默认折叠：可见行只有套件行；→ 展开 / ← 折叠。"""
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                               _info("dc-002", "core"),
                                               _info("clean-001", "clean")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "suite:core")
    prompt._refresh_visible()
    assert prompt._visible_values() == ["suite:core", "suite:clean"]
    prompt._handle_expand(None)
    assert prompt._visible_values() == [
        "suite:core", "dc-001", "dc-002", "suite:clean"]
    prompt._handle_collapse(None)
    assert prompt._visible_values() == ["suite:core", "suite:clean"]


def test_tree_prompt_expand_on_task_row_is_noop():
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "dc-001")
    prompt._handle_expand(None)
    assert prompt._visible_values() == ["suite:core", "dc-001"]


def test_tree_prompt_refresh_clamps_index():
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                               _info("clean-001", "clean")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "suite:core")
    prompt.content_control.selected_choice_index = 4
    prompt._handle_collapse(None)  # 折叠后可见行只剩 2，索引须收紧
    assert prompt.content_control.selected_choice_index <= 1


def test_tree_prompt_search_flattens_visibility():
    """有搜索词时平铺全部匹配行（否则搜不到折叠套件里的任务）。"""
    choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                               _info("clean-001", "clean")])
    prompt = _bare_tree_prompt(choices, suite_tasks, "suite:core")
    assert prompt._row_visible("dc-001") is False  # 折叠时不可见
    prompt._get_current_text = lambda: "dc"
    assert prompt._row_visible("dc-001") is True
    assert prompt._row_visible("suite:core") is True


def test_tree_prompt_wiring_expand_collapse_keys_and_initial_filter():
    """真实构造（dummy output）：默认折叠生效；→/← 注册进 kb_maps；
    过滤钩子在无搜索词时按展开状态裁剪可见行。"""
    import asyncio
    from unittest.mock import patch

    import prompt_toolkit.output.defaults as pt_out
    import agentguard.interactive as interactive

    class DummyOutput:
        def __getattr__(self, name):
            return lambda *a, **k: None

    with patch.object(pt_out, "create_output", lambda **k: DummyOutput()):
        choices, suite_tasks = build_tree_choices([_info("dc-001", "core"),
                                                   _info("dc-002", "core"),
                                                   _info("clean-001", "clean")])
        prompt = interactive.TreeFuzzyPrompt(
            suite_tasks=suite_tasks, message="选择任务：", choices=choices,
            multiselect=True, keybindings={"toggle": [{"key": "space"}]})
        # 默认折叠：初始可见行只有套件行
        assert prompt._visible_values() == ["suite:core", "suite:clean"]
        # 自定义键已注册（kb_maps 首次渲染才消费，构造后追加有效）
        assert {"key": "right"} in prompt.kb_maps["expand"]
        assert {"key": "left"} in prompt.kb_maps["collapse"]
        assert prompt.kb_func_lookup["expand"][0]["func"] == prompt._handle_expand
        assert prompt.kb_func_lookup["collapse"][0]["func"] == prompt._handle_collapse
        # 过滤钩子：无搜索词 → 只见套件行；展开 core → 任务行出现
        visible = asyncio.run(prompt.content_control._filter_choices(0))
        assert [c["value"] for c in visible] == ["suite:core", "suite:clean"]
        prompt._handle_expand(None)
        visible = asyncio.run(prompt.content_control._filter_choices(0))
        assert [c["value"] for c in visible] == [
            "suite:core", "dc-001", "dc-002", "suite:clean"]
