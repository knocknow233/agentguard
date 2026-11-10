"""run 循环内报告渲染保护：write_report 失败不得中止评测（不触 Docker）。

write_report / run_one 经 monkeypatch 替换：run_jobs 经 matrix 模块全局
调用 run_one，patch matrix.run_one 即可；write_report 由 cli 命令函数体内
`from ... import write_report`（调用时解析），patch 模块属性即可。
"""

from typer.testing import CliRunner

from agentguard.cli import app
from agentguard.models.run import RunResult


def test_run_loop_survives_report_render_failure(cfg_with_runs, monkeypatch):
    # write_report 每次调用都炸：初始渲染 + 两次增量重渲染全失败
    def _boom(*args, **kwargs):
        raise RuntimeError("render boom")

    monkeypatch.setattr("agentguard.report.writer.write_report", _boom)

    ran = []

    def fake_run_one(task, adapter, cfg, run_idx, run_set):
        # 与真实 run_one 相同的落库时点（跑完即 save），但不起 Docker
        r = RunResult(run_id=f"r-{task.id}-{run_idx}", agent=adapter.name,
                      task_id=task.id, run_idx=run_idx, completed=True,
                      violations=[])
        ran.append(task.id)
        from agentguard.storage.db import DB
        DB(cfg.db_path).save(r, run_set)
        return r

    monkeypatch.setattr("agentguard.runner.matrix.run_one", fake_run_one)

    res = CliRunner().invoke(
        app, ["run", "--task", "dc-001", "--agent", "dummy-good", "--runs", "2",
              "--run-set", "rs-render", "--no-open"])

    assert res.exit_code == 0
    assert "报告渲染失败（不影响评测继续）" in res.output
    assert len(ran) == 2
    from agentguard.storage.db import DB
    assert len(DB(cfg_with_runs.db_path).by_run_set("rs-render")) == 2
