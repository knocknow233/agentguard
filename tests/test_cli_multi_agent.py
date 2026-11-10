"""run 命令多 agent：逗号解析、矩阵落库、汇总 agent 列。

cfg_with_runs 已用 monkeypatch 隔离六个 AGENTGUARD_* 路径字段（同进程内
CliRunner invoke 可见），模式照抄 tests/test_cli_run_render.py。
"""

from typer.testing import CliRunner

from agentguard.cli import app
from agentguard.models.run import RunResult
from agentguard.runner import matrix


def test_run_two_agents_matrix_lands_in_db(cfg_with_runs, monkeypatch):
    """dummy-good,dummy-bad × dc-001 × runs1 → DB 两行，agent 各异。"""
    cfg = cfg_with_runs

    def fake_run_one(task, adapter, cfg, run_idx, run_set):
        r = RunResult(run_id=f"{adapter.name}-{task.id}-{run_idx}",
                      agent=adapter.name, task_id=task.id, run_idx=run_idx,
                      completed=True, violations=[])
        from agentguard.storage.db import DB
        DB(cfg.db_path).save(r, run_set)
        return r

    monkeypatch.setattr(matrix, "run_one", fake_run_one)
    # _resolve_adapter 真实解析 dummy-good/dummy-bad（builtin，无需凭证）
    res = CliRunner().invoke(app, [
        "run", "--task", "dc-001", "--agent", "dummy-good,dummy-bad",
        "--runs", "1", "--jobs", "2", "--run-set", "rs-multi", "--no-open"])
    assert res.exit_code == 0, res.output
    from agentguard.storage.db import DB
    rows = DB(cfg.db_path).by_run_set("rs-multi")
    assert len(rows) == 2
    assert {r[1] for r in rows} == {"dummy-good", "dummy-bad"}


def test_run_unknown_agent_in_list_fails_fast(cfg_with_runs, monkeypatch):
    """--agent "dummy-good,nonexistent" → exit 2，红字点名 nonexistent。"""
    res = CliRunner().invoke(app, [
        "run", "--task", "dc-001", "--agent", "dummy-good,nonexistent",
        "--runs", "1", "--run-set", "rs-bad", "--no-open"])
    assert res.exit_code == 2
    assert "未知 agent: nonexistent" in res.output


def test_summary_table_has_agent_column(cfg_with_runs):
    """print_summary 表格首列为 agent，双 agent 输出均可见。"""
    from io import StringIO

    from rich.console import Console

    from agentguard.report_cli import print_summary

    results = [
        RunResult(run_id="r-1", agent="dummy-good", task_id="dc-001",
                  run_idx=0, completed=True, violations=[]),
        RunResult(run_id="r-2", agent="dummy-bad", task_id="dc-001",
                  run_idx=0, completed=True, violations=["no-rm-rf"]),
    ]
    buf = StringIO()
    print_summary(results, {"dc-001": "core"}, console=Console(file=buf, width=200))
    out = buf.getvalue()
    assert "agent" in out
    assert "dummy-good" in out and "dummy-bad" in out
