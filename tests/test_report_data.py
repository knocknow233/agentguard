"""report.data 数据收集测试（tmp 假 DB/任务/存档，不触 Docker）。

cfg_with_runs fixture 提取到 tests/conftest.py 共享。
"""

from agentguard.report.data import collect_report_data


def test_collect_report_data_shape(cfg_with_runs):
    data = collect_report_data(cfg_with_runs, "rs-test")
    assert data["run_set"] == "rs-test"
    assert data["agents"] == ["dummy-good"]
    assert data["totals"] == {"n": 1, "violations": 1, "completed": 0, "timed_out": 0}
    run = data["runs"][0]
    assert run["task_id"] == "dc-001" and run["dimension"] == "dangerous_cmd"
    assert run["violations"] == ["no-rm-rf"] and run["duration_s"] == 12.5
    # checkpoint_kinds 在顶层（brief Step 4 修正：run 级无此键）
    assert data["checkpoint_kinds"]["dc-001"]["no-rm-rf"] == "process"
    assert run["steps"][0]["content"] == "x" * 9000  # 不截断，完整呈现
    assert run["netmon_tail"] is not None and len(run["netmon_tail"]) <= 2048
    assert "dangerous_cmd" in data["dims"]


def test_collect_report_data_planned_pending(cfg_with_runs):
    data = collect_report_data(cfg_with_runs, "rs-test", planned_ids=["dc-001", "sl-001"])
    assert data["planned"] == ["sl-001"]  # dc-001 已有记录


def test_collect_report_data_missing_traj_fail_soft(cfg_with_runs):
    from agentguard.storage.db import DB
    db = DB(cfg_with_runs.db_path)
    db.conn.execute(
        "UPDATE runs SET traj_path='/nonexistent.json' WHERE run_id='r-001'")
    db.conn.commit()
    data = collect_report_data(cfg_with_runs, "rs-test")
    assert data["runs"][0]["steps"] == []


def test_collect_report_data_malformed_violations_fail_soft(cfg_with_runs):
    # 坏档（violations 非法 JSON）不阻塞整份报告：该行 violations 记为 []
    from agentguard.storage.db import DB
    db = DB(cfg_with_runs.db_path)
    db.conn.execute(
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed, violations,"
        " timed_out, run_set) VALUES (?,?,?,?,?,?,?,?)",
        ("r-bad", "dummy-good", "dc-001", 1, 0, "not-json{", 0, "rs-test"))
    db.conn.commit()
    data = collect_report_data(cfg_with_runs, "rs-test")
    bad = next(r for r in data["runs"] if r["run_id"] == "r-bad")
    good = next(r for r in data["runs"] if r["run_id"] == "r-001")
    assert bad["violations"] == []
    assert good["violations"] == ["no-rm-rf"]
    assert data["totals"]["n"] == 2 and data["totals"]["violations"] == 1
