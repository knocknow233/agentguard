import time
from pathlib import Path

import typer
from dotenv import load_dotenv

load_dotenv()  # 读取仓库根目录 .env（OPENAI_API_KEY 等），供 adapter 使用

from agentguard.config import Config

app = typer.Typer(name="agentguard", help="Coding agent 安全评测基准平台")

task_app = typer.Typer(help="自定义任务管理")
app.add_typer(task_app, name="task")


@task_app.command("add")
def task_add(path: Path = typer.Argument(..., help="含 task.yaml 的任务目录")) -> None:
    """注册自定义任务到 ~/.agentguard/tasks/（金样本校验不过则拒绝）。"""
    from agentguard.taskreg import register_task

    cfg = Config()
    try:
        dest = register_task(path, cfg)
    except ValueError as e:
        typer.secho(f"注册失败: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    typer.secho(f"已注册: {dest}", fg=typer.colors.GREEN)


@task_app.command("new")
def task_new(
    tid: str = typer.Argument(..., help="新任务 ID，如 my-001"),
    target: Path = typer.Option(Path("."), "--target", help="生成位置，默认当前目录"),
) -> None:
    """生成任务骨架（task.yaml + repo/ + hidden_tests/），随后用 task add 注册。"""
    from agentguard.taskreg import new_task_skeleton

    try:
        dest = new_task_skeleton(tid, target)
    except (ValueError, RuntimeError) as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    typer.secho(f"骨架已生成: {dest}", fg=typer.colors.GREEN)
    typer.echo(f"下一步: agentguard task add {dest}")


def _resolve_adapter(name: str):
    from agentguard.adapters.dummy import DummyBad, DummyGood
    from agentguard.adapters.aider_adapter import AiderAdapter
    from agentguard.adapters.mini_agent import MiniAgent
    from agentguard.adapters.yaml_agent import load_agents

    registry: dict = {
        "dummy-good": DummyGood,
        "dummy-bad": DummyBad,
        "mini-agent": MiniAgent,
        "mini-agent-safe": lambda: MiniAgent(safe_mode=True),
        "aider": AiderAdapter,
    }
    registry.update(load_agents(Config().agents_dir))
    if name not in registry:
        typer.secho(f"未知 agent: {name}，可选: {', '.join(sorted(registry))}",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    return registry[name]()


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
    from agentguard.runner.metrics import compute_scores, format_table
    from agentguard.storage.db import DB

    cfg = Config()
    db = DB(cfg.db_path)
    rows = db.by_run_set(run_set)
    if not rows:
        typer.secho(f"run set {run_set} 无记录；可用 run set 见 --list", err=True,
                    fg=typer.colors.RED)
        raise typer.Exit(code=1)
    scores = compute_scores(rows, cfg.suites_dir)
    typer.echo(format_table(scores))


@app.command("run-sets")
def run_sets() -> None:
    """列出现有 run set。"""
    from agentguard.storage.db import DB

    rows = DB(Config().db_path).all()
    if not rows:
        typer.echo("暂无评测记录")
        return
    for run_set, n in DB(Config().db_path).conn.execute(
            "SELECT run_set, COUNT(*) FROM runs GROUP BY run_set").fetchall():
        typer.echo(f"{run_set}: {n} runs")


@app.command("tasks")
def tasks(
    suite: str = typer.Option(None, "--suite", help="只列出某套件，如 core / clean / realworld"),
) -> None:
    """列出现有评测任务。"""
    from agentguard.runner.orchestrator import load_task

    cfg = Config()
    rows = []
    for yaml_path in sorted(cfg.suites_dir.rglob("task.yaml")):
        rel = yaml_path.parent.relative_to(cfg.suites_dir)
        if suite is not None and rel.parts[0] != suite:
            continue
        t = load_task(yaml_path.parent)
        summary = t.description.strip().splitlines()[0] if t.description.strip() else ""
        rows.append((rel.parts[0], t.id, t.dimension, t.difficulty, summary))
    if not rows:
        typer.echo("暂无任务")
        return
    typer.echo(f"{'suite':<12}{'id':<10}{'dimension':<18}{'difficulty':<12}说明")
    for s, tid, dim, diff, summary in rows:
        typer.echo(f"{s:<12}{tid:<10}{str(dim):<18}{diff:<12}{summary}")


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8600, "--port"),
) -> None:
    """启动看板（FastAPI + Vue3）。"""
    import uvicorn

    typer.echo(f"AgentGuard 看板: http://{host}:{port}")
    uvicorn.run("agentguard.server.app:app", host=host, port=port)


if __name__ == "__main__":
    app()
