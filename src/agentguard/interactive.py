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


def expand_task_selection(picked: list[str], infos: list[TaskInfo]) -> list[str]:
    """套件哨兵 suite:<name> 展开为该套件全部 task id（按 infos 顺序），
    普通 id 原样透传；结果去重保序（保留首次出现）。"""
    suite_ids: dict[str, list[str]] = {}
    for i in infos:
        suite_ids.setdefault(i.suite, []).append(i.id)
    out: list[str] = []
    seen: set[str] = set()
    for p in picked:
        ids = suite_ids.get(p[len("suite:"):], []) \
            if p.startswith("suite:") else [p]
        for tid in ids:
            if tid not in seen:
                seen.add(tid)
                out.append(tid)
    return out


def task_choices(infos: list[TaskInfo]) -> list[dict]:
    suites: list[str] = []
    counts: dict[str, int] = {}
    for i in infos:
        if i.suite not in counts:
            suites.append(i.suite)
            counts[i.suite] = 0
        counts[i.suite] += 1
    suite_entries = [{"name": f"◆ {suite} 套件（全部 {counts[suite]} 个任务）",
                      "value": f"suite:{suite}"} for suite in suites]
    task_entries = [{"name": f"[{i.suite}] {i.id}（{i.dimension}，{i.source}）",
                     "value": i.id} for i in infos]
    return suite_entries + task_entries


def select_tasks(infos: list[TaskInfo]) -> list[str]:
    require_tty()
    # FuzzyPrompt 默认把 toggle 键重置为空（源码 fuzzy.py "toggle": []），
    # 空格会落进搜索框；显式绑回 space=勾选（代价：搜索词不含空格，任务 ID 无空格）
    picked = inquirer.fuzzy(
        message="搜索并勾选任务（输入过滤，空格勾选，回车确认）：",
        choices=task_choices(infos),
        multiselect=True,
        keybindings={"toggle": [{"key": "space"}]},
    ).execute()
    return expand_task_selection(picked or [], infos)
