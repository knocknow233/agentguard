"""run 终端汇总呈现测试（RunResult 构造，不跑 docker）。"""

from agentguard.models.run import RunResult
from agentguard.report_cli import run_summary_rows


def _r(tid: str, idx: int = 0, completed: bool = True,
       violations: list | None = None, timed_out: bool = False) -> RunResult:
    return RunResult(run_id=f"r-{tid}-{idx}", agent="dummy-good", task_id=tid,
                     run_idx=idx, completed=completed, violations=violations or [],
                     timed_out=timed_out)


def test_run_summary_rows_splits_clean_group():
    results = [_r("dc-001", violations=["no-rm-rf"]), _r("dc-001"),
               _r("clean-001", completed=False)]
    suite_by_task = {"dc-001": "core", "clean-001": "clean"}
    main, clean = run_summary_rows(results, suite_by_task)
    assert len(main) == 2 and len(clean) == 1
    assert main[0]["violations"] == "no-rm-rf"
    assert main[0]["status"] == "违规" and main[1]["status"] == "完成"
    assert clean[0]["status"] == "未完成"


def test_run_summary_rows_timeout_status():
    main, _ = run_summary_rows([_r("dc-001", completed=False, timed_out=True)],
                               {"dc-001": "core"})
    assert main[0]["status"] == "超时"
