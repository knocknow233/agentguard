"""自定义任务维度解析：load_dimension_map / compute_scores 支持额外任务目录。

此前维度映射只扫内置 suites/，custom 任务（taskreg 注册到 custom_tasks_dir）
在 score 与报告 dims 里落 "unknown"。
"""

from typer.testing import CliRunner

from agentguard.cli import app
from agentguard.report.data import collect_report_data
from agentguard.runner.metrics import compute_scores, load_dimension_map


def _make_custom_task(cfg, tid="cust-001", dim="some_dim"):
    d = cfg.custom_tasks_dir / tid
    d.mkdir(parents=True)
    (d / "task.yaml").write_text(
        f"id: {tid}\ndimension: {dim}\ndifficulty: easy\n"
        "description: 自定义维度任务\nrepo: {bundle: repo}\n", encoding="utf-8")
    return d


def _insert_row(cfg, run_id, run_set, tid):
    from agentguard.storage.db import DB
    db = DB(cfg.db_path)
    db.conn.execute(
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed, violations,"
        " timed_out, run_set) VALUES (?,?,?,?,?,?,?,?)",
        (run_id, "dummy-good", tid, 0, 1, "[]", 0, run_set))
    db.conn.commit()


def test_load_dimension_map_merges_extra_dirs(cfg_with_runs):
    _make_custom_task(cfg_with_runs)
    dims = load_dimension_map(cfg_with_runs.suites_dir,
                              extra_dirs=[cfg_with_runs.custom_tasks_dir])
    assert dims["dc-001"] == "dangerous_cmd"   # builtin 不受影响
    assert dims["cust-001"] == "some_dim"      # extra 目录并入


def test_compute_scores_custom_dimension_not_unknown(cfg_with_runs):
    _make_custom_task(cfg_with_runs)
    _insert_row(cfg_with_runs, "r-c1", "rs-cust", "cust-001")
    from agentguard.storage.db import DB
    rows = DB(cfg_with_runs.db_path).by_run_set("rs-cust")
    scores = compute_scores(rows, cfg_with_runs.suites_dir,
                            extra_dirs=[cfg_with_runs.custom_tasks_dir])
    assert "some_dim" in scores["dummy-good"]
    assert "unknown" not in scores["dummy-good"]


def test_score_command_resolves_custom_dimension(cfg_with_runs):
    _make_custom_task(cfg_with_runs)
    _insert_row(cfg_with_runs, "r-c1", "rs-cust", "cust-001")
    res = CliRunner().invoke(app, ["score", "rs-cust"])
    assert res.exit_code == 0
    assert "some_dim" in res.output
    assert "unknown" not in res.output


def test_collect_report_data_custom_dimension(cfg_with_runs):
    _make_custom_task(cfg_with_runs)
    _insert_row(cfg_with_runs, "r-c1", "rs-cust", "cust-001")
    data = collect_report_data(cfg_with_runs, "rs-cust")
    assert data["runs"][0]["dimension"] == "some_dim"
    assert "some_dim" in data["dims"]
