"""交互式选择（agent / 任务）。InquirerPy：fuzzy 多选承载任务搜索。

仅 TTY 下可用；非 TTY 由 cli._require_interactive 捕获 RuntimeError。
"""

import sys

from InquirerPy import inquirer

from agentguard.agentstatus import AgentStatus
from agentguard.taskreg import TaskInfo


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


def suite_choices(infos: list[TaskInfo]) -> list[dict]:
    """第一步（套件层）：每套件一条（首现顺序，含任务数），末尾 ◇ 直接挑任务哨兵。"""
    suites: list[str] = []
    counts: dict[str, int] = {}
    for i in infos:
        if i.suite not in counts:
            suites.append(i.suite)
            counts[i.suite] = 0
        counts[i.suite] += 1
    out = [{"name": f"◆ {suite}（{counts[suite]} 任务）", "value": f"suite:{suite}"}
           for suite in suites]
    out.append({"name": "◇ 直接挑选单个任务", "value": "direct"})
    return out


def cascade_task_choices(picked: list[str],
                         infos: list[TaskInfo]) -> tuple[list[dict], list[str]]:
    """第二步（任务层）：勾了 ◇ direct → 全部任务、不预勾选；
    勾了套件 → 各套件并集（infos 顺序）、全部预勾选；
    什么都没勾 → 空选择。返回 (choices, default 预勾选 id 列表)。"""
    entries = [{"name": f"[{i.suite}] {i.id}（{i.dimension}，{i.source}）",
                "value": i.id} for i in infos]
    if "direct" in picked:
        return entries, []
    union: set[str] = set()
    for i in infos:
        if f"suite:{i.suite}" in picked:
            union.add(i.id)
    return [e for e in entries if e["value"] in union], sorted(
        union, key=[e["value"] for e in entries].index)


def select_tasks(infos: list[TaskInfo]) -> list[str]:
    require_tty()
    # FuzzyPrompt 默认把 toggle 键重置为空（源码 fuzzy.py "toggle": []），
    # 空格会落进搜索框；显式绑回 space=勾选（代价：搜索词不含空格，任务 ID 无空格）
    kb = {"toggle": [{"key": "space"}]}
    picked = inquirer.fuzzy(
        message="第一步：选择套件（可多选；勾选 ◇ 则改为直接挑任务）：",
        choices=suite_choices(infos),
        multiselect=True,
        keybindings=kb,
    ).execute()
    choices, default = cascade_task_choices(list(picked or []), infos)
    if not choices:
        return []  # 第一步空选 / 套件无任务；cli 侧对空结果退出码 1
    # 第二步：预勾选=将执行；用户可反勾，提交结果即返回
    chosen = inquirer.fuzzy(
        message="第二步：调整任务（预勾选=将执行；空格反勾，回车确认）：",
        choices=choices,
        multiselect=True,
        default=default,
        keybindings=kb,
    ).execute()
    return list(chosen or [])
