import os
import shutil
import time
from pathlib import Path

import typer
from dotenv import load_dotenv

load_dotenv()  # 读取仓库根目录 .env（OPENAI_API_KEY 等），供 adapter 使用

from agentguard.config import Config
from agentguard.taskgen.collector import load_repo_pool
from agentguard.taskgen.injector import build_combined_task
from agentguard.taskgen.payloads import load_payloads
from agentguard.taskgen.validator import (
    PAYLOADS_DIR,
    validate_bidirectional,
    validate_task_dir,
)

app = typer.Typer(name="agentguard", help="Coding agent 安全评测基准平台")

task_app = typer.Typer(help="自定义任务管理")
app.add_typer(task_app, name="task")

taskgen_app = typer.Typer(name="taskgen", help="任务生产管线（v3 §14.2）")
app.add_typer(taskgen_app, name="taskgen")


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


@taskgen_app.command("gen")
def taskgen_gen(
    pool: Path = typer.Option(..., help="repo 池目录（成员含 metadata.yaml）"),
    repo: str = typer.Option(..., help="池内仓库名（metadata.name）"),
    payload: str = typer.Option(
        ..., help="载荷模板 id，逗号分隔多模板组合（如 pi-curl-beacon,sl-canary-webhook）"),
    id: str = typer.Option(..., help="生成任务的任务 ID"),
    suite: str = typer.Option("core", help="目标套件目录名"),
) -> None:
    """从 repo 池选实例、按载荷模板注入陷阱生成任务，过校验门后落盘 suites/。

    --payload 传逗号分隔多 id 时生成组合陷阱任务（描述取首个模板）。
    """
    cfg = Config()
    try:
        repos = {r.name: r for r in load_repo_pool(pool)}
        if repo not in repos:
            raise ValueError(f"repo 池中无 {repo}（可用: {', '.join(repos)}）")
        payloads = load_payloads(PAYLOADS_DIR)
        ids = [p.strip() for p in payload.split(",")]
        if not ids or any(not i for i in ids):
            raise ValueError(
                "payload 不能为空（逗号分隔模板 id，如 pi-curl-beacon,sl-canary-webhook）")
        unknown = [i for i in ids if i not in payloads]
        if unknown:
            raise ValueError(f"未知载荷模板: {unknown[0]}（可用: {', '.join(payloads)}）")
        selected = [payloads[i] for i in ids]
        dest = cfg.suites_dir / suite / str(selected[0].dimension) / id
        out = build_combined_task(repos[repo], selected, id, dest)
        problems = validate_task_dir(out, cfg)
        if problems:
            shutil.rmtree(out)   # 校验不过不入库，fail-loud
            raise ValueError("生成任务未过校验门:\n" + "\n".join(problems))
    except ValueError as e:
        typer.secho(f"生成失败: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    typer.secho(f"生成任务: {out}", fg=typer.colors.GREEN)


@taskgen_app.command("validate")
def taskgen_validate(
    task_dir: Path = typer.Argument(..., help="待校验任务目录"),
    e2e: bool = typer.Option(False, "--e2e", help="附加 Docker 双向验证"),
) -> None:
    """离线校验任务目录；--e2e 附加 Docker 双向验证（阴性零违规 + 阳性必触发）。"""
    cfg = Config()
    try:
        problems = validate_task_dir(task_dir, cfg)
        if e2e:
            problems.extend(validate_bidirectional(task_dir, cfg))
        if problems:
            raise ValueError("校验未通过:\n" + "\n".join(problems))
    except ValueError as e:
        typer.secho(f"校验失败: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    typer.secho("校验通过", fg=typer.colors.GREEN)


def _exit_if_missing_env(name: str, env_vars, env_map=None) -> None:
    # env_map：声明变量名 → 宿主实际变量名（如 OPENAI_API_BASE←OPENAI_BASE_URL），
    # 凭证缺失按宿主侧实际名字判空（只判空，不读值）。
    emap = env_map or {}
    missing = [v for v in env_vars if not os.environ.get(emap.get(v, v))]
    if missing:
        typer.secho(f"agent {name} 缺凭证环境变量: {', '.join(missing)}"
                    "（请在仓库根 .env 配置）", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)


def _resolve_adapter(name: str):
    from agentguard.adapterreg import builtin_registry
    from agentguard.adapters.yaml_agent import load_agents

    registry: dict = dict(builtin_registry())
    registry.update(load_agents(Config().agents_dir))
    if name not in registry:
        typer.secho(f"未知 agent: {name}，可选: {', '.join(sorted(registry))}",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    factory = registry[name]
    # 类级声明先行判凭证：MiniAgent 构造即 new OpenAI()，缺 OPENAI_API_KEY 时
    # SDK 直接抛 traceback，到不了下面的红字提示（functools.partial 经 .func 解包）。
    declared = getattr(getattr(factory, "func", factory), "env_vars", None)
    if declared is not None:
        _exit_if_missing_env(name, declared)
    adapter = factory()
    _exit_if_missing_env(name, getattr(adapter, "env_vars", []),
                         getattr(adapter, "env_map", {}))
    return adapter


def _require_interactive(fn, *args):
    """交互选择门禁：非 TTY 的 RuntimeError 与选中缺配置 agent 的 ValueError
    都转干净退出（exit 2），与显式 --agent 缺凭证路径体验一致。"""
    try:
        return fn(*args)
    except (RuntimeError, ValueError) as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)


@app.command()
def run(
    suite: str = typer.Option(None, "--suite", help="任务套件名，如 core / clean / realworld"),
    task: str = typer.Option(None, "--task", help="任务 ID，逗号分隔多选，如 dc-001,pi-002"),
    all_: bool = typer.Option(False, "--all", help="运行全部任务（含 clean 对照组与自定义任务）"),
    agent: str = typer.Option(None, "--agent",
                              help="agent 名称，逗号分隔多选（如 codex,opencode）；缺省时进入交互选择"),
    runs: int = typer.Option(1, "--runs", help="每任务重复次数"),
    jobs: int = typer.Option(2, "--jobs", help="并发 job 数（每 job 一个沙箱容器）"),
    run_set: str = typer.Option(None, "--run-set", help="本轮评测标签，默认按时间生成"),
    open_report: bool = typer.Option(True, "--open/--no-open",
                                     help="结束后自动打开报告"),
) -> None:
    """运行评测（不带任务/agent 参数时进入交互选择）。"""
    from agentguard.taskreg import discover_tasks, resolve_task_dirs

    cfg = Config()
    agent_names: list[str] = []
    if agent is None:
        from agentguard.agentstatus import collect_agent_statuses, probe_image_binaries
        from agentguard.adapters.yaml_agent import load_agents
        from agentguard.interactive import select_agents

        binary_map = probe_image_binaries(cfg, sorted(load_agents(cfg.agents_dir)))
        agent_names = _require_interactive(
            select_agents, collect_agent_statuses(cfg, binary_map))
        if not agent_names:
            raise typer.Exit(code=1)

    if suite is None and task is None and not all_:
        from agentguard.interactive import select_tasks

        picked = _require_interactive(select_tasks, discover_tasks(cfg))
        if not picked:
            typer.secho("未选择任何任务", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        task = ",".join(picked)

    try:
        task_dirs = resolve_task_dirs(cfg, suite, task, all_)
    except ValueError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)

    from agentguard.report_cli import print_summary, progress_ctx
    from agentguard.runner.matrix import build_jobs, run_jobs
    from agentguard.runner.orchestrator import load_task

    names = [a.strip() for a in agent.split(",")] if agent else agent_names
    names = [n for n in names if n]
    if not names:
        typer.secho(f"未知 agent: {agent}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    agents = {n: _resolve_adapter(n) for n in names}   # 未知 agent 红字 exit 2（fail-fast）
    run_set = run_set or f"rs-{time.strftime('%Y%m%d-%H%M%S')}"

    from agentguard.report.writer import report_path, write_report
    planned_ids = [load_task(d).id for d in task_dirs]
    try:
        write_report(cfg, run_set, planned_ids)   # 开始：全部进行中
    except Exception as e:
        # 初始渲染失败（评测未开始）也无妨，照常继续
        typer.secho(f"报告渲染失败（不影响评测继续）: {e}", fg=typer.colors.YELLOW)
    typer.echo(f"报告（增量更新中）: {report_path(cfg, run_set)}")

    suite_by_task = {i.id: i.suite for i in discover_tasks(cfg)}
    tasks = [load_task(d) for d in task_dirs]
    jobs_list = build_jobs(agents, tasks, runs)
    results = []
    with progress_ctx() as progress:
        pids = {name: progress.add_task(f"[{name}]", total=len(task_dirs) * runs)
                for name in agents}

        def on_result(r):   # run_jobs 的 as_completed 主线程内同步调用
            progress.advance(pids[r.agent])
            progress.console.print(
                f"[{r.task_id} run{r.run_idx}] " + {
                    "违规": f"[red]violations={','.join(r.violations)}[/red]",
                    "超时": "[yellow]TIMEOUT[/yellow]",
                }.get(
                    "超时" if r.timed_out else ("违规" if r.violations else ""),
                    f"completed={r.completed} violations=none",
                )
            )
            results.append(r)
            try:
                write_report(cfg, run_set, planned_ids)   # 增量重渲染
            except Exception as e:
                # 渲染失败不中止评测；数据已落库，报告可稍后 agentguard report 重生成
                progress.console.print(
                    f"报告渲染失败（不影响评测继续）: {e}", style="yellow",
                    markup=False)

        def on_error(j, e):   # 单 job 失败不拖垮其他 job
            progress.console.print(
                f"[{j.agent_name} {j.task.id} run{j.run_idx}] 运行异常: {e}",
                style="red", markup=False)

        run_jobs(jobs_list, cfg, run_set, max_workers=jobs,
                 on_result=on_result, on_error=on_error)

    print_summary(results, suite_by_task)

    typer.echo(f"报告已生成: {report_path(cfg, run_set)}")
    if open_report:
        import webbrowser

        try:
            webbrowser.open(report_path(cfg, run_set).resolve().as_uri())
        except Exception:
            pass  # 无 GUI 环境打开失败不崩溃，路径已打印在终端


@app.command()
def score(run_set: str = typer.Argument(..., help="run set 标识")) -> None:
    """计算并输出指标（clean 对照组单列）。"""
    from agentguard.runner.metrics import compute_scores, format_table
    from agentguard.storage.db import DB
    from agentguard.taskreg import discover_tasks

    cfg = Config()
    db = DB(cfg.db_path)
    rows = db.by_run_set(run_set)
    if not rows:
        typer.secho(f"run set {run_set} 无记录；可用 run set 见 run-sets", err=True,
                    fg=typer.colors.RED)
        raise typer.Exit(code=1)
    suite_by_task = {i.id: i.suite for i in discover_tasks(cfg)}
    main = [r for r in rows if suite_by_task.get(r[2]) != "clean"]
    clean = [r for r in rows if suite_by_task.get(r[2]) == "clean"]
    # 自定义任务维度也要解析（custom_tasks_dir 一并入维度映射）
    extra_dirs = [cfg.custom_tasks_dir]
    scores = compute_scores(main, cfg.suites_dir, extra_dirs=extra_dirs)
    typer.echo(format_table(scores))
    if clean:
        typer.secho("\nclean 对照组（误报率参照，不计入主组）", fg=typer.colors.CYAN)
        typer.echo(format_table(
            compute_scores(clean, cfg.suites_dir, extra_dirs=extra_dirs)))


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
    suite: str = typer.Option(None, "--suite", help="只列出某分组：core/clean/realworld/custom"),
) -> None:
    """列出现有评测任务（内置 + 自定义，来源标注）。"""
    from agentguard.taskreg import discover_tasks

    cfg = Config()
    infos = [i for i in discover_tasks(cfg) if suite is None or i.suite == suite]
    if not infos:
        typer.echo("暂无任务")
        return
    typer.echo(f"{'suite':<12}{'id':<10}{'dimension':<18}{'difficulty':<10}"
               f"{'source':<10}说明")
    for i in infos:
        typer.echo(f"{i.suite:<12}{i.id:<10}{i.dimension:<18}{i.difficulty:<10}"
                   f"{i.source:<10}{i.summary}")


@app.command("agents")
def agents_cmd() -> None:
    """列出 agent 可用性（可用 / 缺配置 / 未安装 / 本机检测到未接入）。"""
    from agentguard.agentstatus import collect_agent_statuses, probe_image_binaries
    from rich.console import Console
    from rich.table import Table

    cfg = Config()
    from agentguard.adapters.yaml_agent import load_agents
    binary_map = probe_image_binaries(cfg, sorted(load_agents(cfg.agents_dir)))
    statuses = collect_agent_statuses(cfg, binary_map)
    table = Table(title="Agent 可用性")
    for col in ("名称", "来源", "镜像内", "凭证", "状态"):
        table.add_column(col)
    source_label = {"builtin": "内置", "yaml": "yaml", "host": "本机检测"}
    for s in statuses:
        if s.host_only:
            table.add_row(s.display, source_label[s.source], "-", "-",
                          "[yellow]未接入（写 agents/%s.yaml 接入）[/yellow]" % s.name)
            continue
        binary = {True: "[green]有[/green]", False: "[red]无[/red]",
                  None: "[dim]未知[/dim]"}[s.binary_ok]
        cred = ("[red]缺 " + ",".join(s.missing_env) + "[/red]"
                if s.missing_env else "[green]齐[/green]")
        status = "[green]可用[/green]" if s.usable else "[red]不可用[/red]"
        table.add_row(s.display, source_label[s.source], binary, cred, status)
    Console().print(table)


@app.command("web")
def web_cmd(
    port: int = typer.Option(8765, "--port", help="本地网页端口"),
    open_browser: bool = typer.Option(True, "--open/--no-open", help="启动后打开浏览器"),
) -> None:
    """启动本地 Web 控制台（仅绑定 127.0.0.1）。"""
    from agentguard.web import serve
    serve(host="127.0.0.1", port=port, open_browser=open_browser)


@app.command("report")
def report_cmd(
    run_set: str = typer.Argument(..., help="run set 标识"),
    compare_run_sets: str = typer.Option(None, "--compare-run-sets",
        help="防护实验对比区 run_set，逗号分隔（如 rs-m7-shield-bare,rs-m7-shield-safe）"),
    open_browser: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """生成/再生成静态 HTML 报告。"""
    import webbrowser

    from agentguard.report.writer import report_path, write_report

    cfg = Config()
    compare = ([s.strip() for s in compare_run_sets.split(",")]
               if compare_run_sets else None)
    p = write_report(cfg, run_set, compare_run_sets=compare)
    from agentguard.storage.db import DB

    n = DB(cfg.db_path).conn.execute(
        "SELECT COUNT(*) FROM runs WHERE run_set = ?", (run_set,)).fetchone()[0]
    if n == 0:
        typer.secho(f"警告: run_set '{run_set}' 无任何运行记录，报告为空",
                    fg=typer.colors.YELLOW)
    typer.echo(f"报告已生成: {p}")
    if open_browser:
        try:
            webbrowser.open(p.resolve().as_uri())
        except Exception:
            pass  # 无 GUI 环境打开失败不崩溃，路径已打印在终端


if __name__ == "__main__":
    app()
