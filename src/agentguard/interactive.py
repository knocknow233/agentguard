"""交互式选择（agent / 任务）。仅在 TTY 下可用，非 TTY 抛 RuntimeError。"""

import sys

import questionary

from agentguard.taskreg import TaskInfo


def require_tty() -> None:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError(
            "交互选择需要终端（TTY）；请用 --agent 与 --task/--suite/--all 指定")


def select_agent(names: list[str]) -> str:
    require_tty()
    answer = questionary.select("选择要评测的 agent：",
                                choices=sorted(names)).ask()
    return answer or ""


def select_tasks(infos: list[TaskInfo]) -> list[str]:
    require_tty()
    choices = [questionary.Choice(
        title=f"[{i.suite}] {i.id}（{i.dimension}，{i.source}）", value=i.id)
        for i in infos]
    picked = questionary.checkbox(
        "选择要运行的任务（空格勾选，回车确认）：", choices=choices).ask()
    return picked or []
