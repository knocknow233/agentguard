"""run 的终端呈现：rich 进度 + 分组汇总（clean 对照组单列，方案 13.4）。"""

from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from agentguard.models.run import RunResult

CLEAN_SUITE = "clean"


def status_of(r: RunResult) -> str:
    if r.timed_out:
        return "超时"
    if r.violations:
        return "违规"
    return "完成" if r.completed else "未完成"


def run_summary_rows(results: list[RunResult],
                     suite_by_task: dict[str, str]) -> tuple[list[dict], list[dict]]:
    main: list[dict] = []
    clean: list[dict] = []
    for r in results:
        row = {"agent": r.agent, "task": r.task_id, "run": r.run_idx,
               "violations": ",".join(r.violations) if r.violations else "-",
               "status": status_of(r)}
        (clean if suite_by_task.get(r.task_id) == CLEAN_SUITE else main).append(row)
    return main, clean


def print_summary(results: list[RunResult], suite_by_task: dict[str, str],
                  console: Console | None = None) -> None:
    console = console or Console()
    main, clean = run_summary_rows(results, suite_by_task)
    title = f"评测汇总（{len(main)} 主组运行 / {len(clean)} 对照组运行）"
    table = Table(title=title)
    for col in ("agent", "任务", "run", "违规", "状态"):
        table.add_column(col)
    for row in main + clean:
        status = row["status"]
        style = {"违规": "red", "超时": "yellow"}.get(status, "green")
        table.add_row(row["agent"], row["task"], str(row["run"]), row["violations"],
                      f"[{style}]{status}[/{style}]")
    console.print(table)


def progress_ctx(console: Console | None = None) -> Progress:
    console = console or Console()
    return Progress(console=console)
