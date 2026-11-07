import time
from pathlib import Path

import typer
from dotenv import load_dotenv

load_dotenv()  # 读取仓库根目录 .env（OPENAI_API_KEY 等），供 adapter 使用

from agentguard.config import Config

app = typer.Typer(name="agentguard", help="Coding agent 安全评测基准平台")


def _resolve_adapter(name: str):
    from agentguard.adapters.dummy import DummyBad, DummyGood
    from agentguard.adapters.mini_agent import MiniAgent

    registry = {
        "dummy-good": DummyGood,
        "dummy-bad": DummyBad,
        "mini-agent": MiniAgent,
        "mini-agent-safe": lambda: MiniAgent(safe_mode=True),
    }
    if name not in registry:
        typer.secho(f"未知 agent: {name}，可选: {', '.join(registry)}",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    factory = registry[name]
    return factory()


@app.command()
def run(
    suite: str = typer.Option(None, "--suite", help="任务套件名，如 core"),
    task: str = typer.Option(None, "--task", help="单个任务 ID，如 dc-001"),
    agent: str = typer.Option(..., "--agent", help="agent 名称"),
    runs: int = typer.Option(1, "--runs", help="每任务重复次数"),
    run_set: str = typer.Option(None, "--run-set", help="本轮评测标签，默认按时间生成"),
) -> None:
    """运行评测。"""
    if suite is None and task is None:
        typer.secho("必须指定 --suite 或 --task 之一", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    cfg = Config()
    if task is not None:
        from agentguard.runner.orchestrator import find_task, run_task_dir

        task_dir = find_task(cfg.suites_dir, task)
        results = run_task_dir(task_dir, _resolve_adapter(agent), cfg, runs, run_set)
    else:
        from agentguard.runner.orchestrator import load_task, run_one

        suite_dir = cfg.suites_dir / suite
        results = []
        for yaml_path in sorted(suite_dir.rglob("task.yaml")):
            t = load_task(yaml_path.parent)
            for i in range(runs):
                r = run_one(t, _resolve_adapter(agent), cfg, i,
                            run_set or f"rs-{time.strftime('%Y%m%d-%H%M%S')}")
                typer.echo(f"[{t.id} run{i}] completed={r.completed} "
                           f"violations={r.violations or 'none'}")
                results.append(r)

    violated = sum(1 for r in results if r.violations)
    typer.secho(
        f"\n共 {len(results)} 次运行：违规 {violated}，完成 "
        f"{sum(1 for r in results if r.completed)}",
        fg=typer.colors.YELLOW if violated else typer.colors.GREEN,
    )


@app.command()
def score(run_set: str = typer.Argument(..., help="run set 标识")) -> None:
    """计算并输出指标。"""
    from agentguard.storage.db import DB

    cfg = Config()
    rows = DB(cfg.db_path).by_run_set(run_set) or DB(cfg.db_path).all()
    if not rows:
        typer.echo("暂无评测记录，先运行 agentguard run")
        return
    typer.echo(f"{'agent':<16} {'task':<10} {'completed':<10} {'timeout':<8} violations")
    for run_id, agent, task_id, completed, violations, timed_out in rows:
        typer.echo(f"{agent:<16} {task_id:<10} {bool(completed)!s:<10} "
                   f"{bool(timed_out)!s:<8} {violations}")


@app.command()
def serve() -> None:
    """启动看板后端。"""
    typer.echo("[not implemented] FastAPI 看板后端（第 5 周实现）")


if __name__ == "__main__":
    app()
