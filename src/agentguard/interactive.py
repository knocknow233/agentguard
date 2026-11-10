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


def select_agent(statuses: list[AgentStatus]) -> str:
    require_tty()
    answer = inquirer.select(message="选择要评测的 agent：",
                             choices=agent_choices(statuses)).execute()
    picked = next((s for s in statuses if s.name == answer), None)
    if picked is not None and picked.missing_env:
        raise ValueError(f"agent {picked.name} 缺凭证环境变量: "
                         f"{', '.join(picked.missing_env)}（请在仓库根 .env 配置）")
    return answer or ""


def task_choices(infos: list[TaskInfo]) -> list[dict]:
    return [{"name": f"[{i.suite}] {i.id}（{i.dimension}，{i.source}）",
             "value": i.id} for i in infos]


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
    return picked or []
