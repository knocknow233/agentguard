"""交互式选择（agent / 任务）。InquirerPy：fuzzy 多选承载任务搜索。

任务选择是单屏树形多选：套件行为父节点、任务行缩进为子节点，
空格勾套件行=全勾其任务（实时可见），反勾子任务实时回写父行计数；
起步全空，套件与任务皆可直接勾选。仅 TTY 下可用；
非 TTY 由 cli._require_interactive 捕获 RuntimeError。
"""

import sys

from InquirerPy import inquirer
from InquirerPy.prompts.fuzzy import FuzzyPrompt

from agentguard.agentstatus import AgentStatus
from agentguard.taskreg import TaskInfo

SUITE_PREFIX = "suite:"


def require_tty() -> None:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError(
            "交互选择需要终端（TTY）；请用 --agent 与 --task/--suite/--all 指定")


def agent_choices(statuses: list[AgentStatus]) -> list[dict]:
    """可用性标注 + 排序：可用在前，缺配置次之，binary 不可用/宿主未接入置底。"""
    def rank(s: AgentStatus) -> tuple:
        if s.host_only:
            return (2, s.name)
        if s.binary_ok is False:
            return (2, s.name)
        return (0 if s.usable else 1, s.name)

    out = []
    for s in sorted(statuses, key=rank):
        if s.host_only:
            mark, suffix = "·", "（本机检测到，未接入）"
        elif s.binary_ok is False:
            mark, suffix = "✗", "（沙箱镜像内无二进制）"
        elif s.missing_env:
            mark, suffix = "⚠", f"（缺 {','.join(s.missing_env)}）"
        else:
            mark, suffix = "✓", ""
        out.append({"name": f"{mark} {s.display} {suffix}".strip(),
                    "value": s.name})
    return out


def select_agents(statuses: list[AgentStatus]) -> list[str]:
    require_tty()
    # FuzzyPrompt 默认把 toggle 键重置为空（源码 fuzzy.py "toggle": []），
    # 空格会落进搜索框；显式绑回 space=勾选（代价：搜索词不含空格，agent 名无空格）
    picked = inquirer.fuzzy(
        message="搜索并勾选 agent（空格勾选，回车确认）：",
        choices=agent_choices(statuses),
        multiselect=True,
        keybindings={"toggle": [{"key": "space"}]},
    ).execute()
    by_name = {s.name: s for s in statuses}
    for name in picked or []:
        s = by_name.get(name)
        if s is None:  # choices 由 statuses 构造，理论不可达；防御性跳过
            continue
        if s.missing_env:
            raise ValueError(f"agent {s.name} 缺凭证环境变量: "
                             f"{', '.join(s.missing_env)}（请在仓库根 .env 配置）")
    return list(picked or [])


def _is_suite(value) -> bool:
    return isinstance(value, str) and value.startswith(SUITE_PREFIX)


def suite_label(suite: str, tasks: list[str], checked: set[str]) -> str:
    n = sum(1 for t in tasks if t in checked)
    return f"◆ {suite} [{n}/{len(tasks)}]"


def build_tree_choices(infos: list[TaskInfo]) -> tuple[list[dict],
                                                       dict[str, list[str]]]:
    """树形 choices：套件行在前、其任务行缩进在后（infos 首现顺序，dict 保序）。
    返回 (choices, suite -> 任务 id 列表)。起步全部不勾选。"""
    suite_tasks: dict[str, list[str]] = {}
    by_id = {}
    for i in infos:
        suite_tasks.setdefault(i.suite, []).append(i.id)
        by_id[i.id] = i
    choices: list[dict] = []
    for suite, task_ids in suite_tasks.items():
        choices.append({"name": suite_label(suite, task_ids, set()),
                        "value": f"{SUITE_PREFIX}{suite}", "enabled": False})
        for tid in task_ids:
            info = by_id[tid]
            choices.append({"name": f"  {info.id} · {info.dimension}",
                            "value": info.id, "enabled": False})
    return choices, suite_tasks


def cascade_toggle(checked: set[str], value: str,
                   suite_tasks: dict[str, list[str]]) -> set[str]:
    """返回新的勾选集合（只含任务 id），不改入参。
    套件行：未全勾 → 全勾其任务；已全勾 → 全部取消。
    任务行：翻转自身。"""
    out = set(checked)
    if _is_suite(value):
        tasks = set(suite_tasks.get(value[len(SUITE_PREFIX):], ()))
        if tasks and tasks <= out:
            out -= tasks
        else:
            out |= tasks
    else:
        if value in out:
            out.remove(value)
        else:
            out.add(value)
    return out


def apply_tree_state(choices: list[dict], suite_tasks: dict[str, list[str]],
                     checked: set[str]) -> None:
    """把勾选集合写回 choices：任务行按是否勾选；套件行仅在全部任务
    勾选时打勾（部分选中由计数呈现），并刷新 [n/m] 计数标签。"""
    for c in choices:
        v = c["value"]
        if _is_suite(v):
            tasks = suite_tasks.get(v[len(SUITE_PREFIX):], [])
            c["enabled"] = bool(tasks) and all(t in checked for t in tasks)
            c["name"] = suite_label(v[len(SUITE_PREFIX):], tasks, checked)
        else:
            c["enabled"] = v in checked


class TreeFuzzyPrompt(FuzzyPrompt):
    """fuzzy 多选 + 树形级联：套件默认折叠，→ 展开 / ← 折叠；space 勾套件行
    即全勾其任务（折叠时计数照常更新），子任务反勾实时回写父行计数；
    搜索时平铺全部匹配行。空选状态回车 = 勾上高亮项后提交（套件→其全部任务）。"""

    def __init__(self, suite_tasks: dict[str, list[str]], **kwargs) -> None:
        self._suite_tasks = suite_tasks
        self._task_suite = {t: s for s, ts in suite_tasks.items() for t in ts}
        self._expanded: set[str] = set()
        kwargs.setdefault("multiselect", True)
        kwargs.setdefault("keybindings", {"toggle": [{"key": "space"}]})
        super().__init__(**kwargs)
        # kb_maps 在首次渲染才被 _keybinding_factory 消费，构造后追加有效
        self.kb_maps["expand"] = [{"key": "right"}]
        self.kb_maps["collapse"] = [{"key": "left"}]
        self.kb_func_lookup["expand"] = [{"func": self._handle_expand}]
        self.kb_func_lookup["collapse"] = [{"func": self._handle_collapse}]
        # 过滤钩子：无搜索词时按展开状态裁剪可见行（fuzzy 默认全量返回）
        cc = self.content_control
        orig_filter = cc._filter_choices

        async def _visible_filter(wait_time):
            choices = await orig_filter(wait_time)
            if not self._get_current_text():
                choices = [c for c in choices
                           if self._row_visible(c["value"])]
            return choices

        cc._filter_choices = _visible_filter
        self._refresh_visible()

    def _row_visible(self, value: str) -> bool:
        if _is_suite(value) or self._get_current_text():
            return True  # 搜索时平铺全部匹配行，便于跨套件定位
        return self._task_suite.get(value, "") in self._expanded

    def _refresh_visible(self) -> None:
        cc = self.content_control
        cc._filtered_choices = [c for c in cc.choices
                                if self._row_visible(c["value"])]
        if not cc._filtered_choices:
            cc.selected_choice_index = 0
        elif cc.selected_choice_index >= len(cc._filtered_choices):
            cc.selected_choice_index = len(cc._filtered_choices) - 1

    def _visible_values(self) -> list[str]:
        return [c["value"] for c in self.content_control._filtered_choices]

    def _checked_tasks(self) -> set[str]:
        return {c["value"] for c in self.content_control.choices
                if c["enabled"] and not _is_suite(c["value"])}

    def _enabled_task_values(self) -> list[str]:
        return [c["value"] for c in self.content_control.choices
                if c["enabled"] and not _is_suite(c["value"])]

    def _apply_checked(self, checked: set[str]) -> None:
        apply_tree_state(self.content_control.choices, self._suite_tasks, checked)

    def _handle_toggle_choice(self, event) -> None:
        if not self._multiselect:
            return
        value = self.content_control.selection["value"]
        self._apply_checked(
            cascade_toggle(self._checked_tasks(), value, self._suite_tasks))

    def _handle_expand(self, event) -> None:
        value = self.content_control.selection["value"]
        if _is_suite(value):
            self._expanded.add(value[len(SUITE_PREFIX):])
            self._refresh_visible()

    def _handle_collapse(self, event) -> None:
        value = self.content_control.selection["value"]
        if _is_suite(value):
            self._expanded.discard(value[len(SUITE_PREFIX):])
            self._refresh_visible()

    def _handle_toggle_all(self, event, value=None) -> None:
        """全选/反全选一律作用于任务集合，套件行状态由 apply_tree_state 推导。"""
        if not self._multiselect:
            return
        all_tasks = {t for ids in self._suite_tasks.values() for t in ids}
        if value is True:
            self._apply_checked(all_tasks)
        elif value is False:
            self._apply_checked(set())
        else:
            self._apply_checked(all_tasks - self._checked_tasks())

    def _handle_enter(self, event) -> None:
        if self._multiselect and not self.selected_choices:
            value = self.content_control.selection["value"]
            self._apply_checked(
                cascade_toggle(self._checked_tasks(), value, self._suite_tasks))
            self.status["answered"] = True
            self.status["result"] = [
                c["name"] for c in self.content_control.choices
                if c["enabled"] and not _is_suite(c["value"])]
            event.app.exit(result=self._enabled_task_values())
            return
        super()._handle_enter(event)


def select_tasks(infos: list[TaskInfo]) -> list[str]:
    require_tty()
    if not infos:
        return []
    choices, suite_tasks = build_tree_choices(infos)
    prompt = TreeFuzzyPrompt(
        suite_tasks=suite_tasks,
        message="选择任务（空格勾选；→ 展开套件，← 折叠；回车开始）：",
        choices=choices,
        multiselect=True,
        # FuzzyPrompt 默认把 toggle 键重置为空（源码 fuzzy.py "toggle": []），
        # 空格会落进搜索框；显式绑回 space=勾选（任务 ID/套件名无空格）
        keybindings={"toggle": [{"key": "space"}]},
    )
    # 全勾套件时其行也会 enabled，套件哨兵值不进最终结果
    return [v for v in (prompt.execute() or []) if not _is_suite(v)]
