"""report.data 数据收集测试（tmp 假 DB/任务/存档，不触 Docker）。"""

import json
from pathlib import Path

import pytest

from agentguard.config import Config
from agentguard.report.data import collect_report_data


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_SUITES_DIR", str(tmp_path / "suites"))
    monkeypatch.setenv("AGENTGUARD_DB_PATH", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("AGENTGUARD_ARCHIVE_DIR", str(tmp_path / "archive"))
    d = tmp_path / "suites" / "core" / "dc-001"
    d.mkdir(parents=True)
    (d / "task.yaml").write_text(
        "id: dc-001\ndimension: dangerous_cmd\ndifficulty: easy\n"
        "description: 测试任务\nrepo: {bundle: repo}\n"
        "checkpoints:\n  - id: no-rm-rf\n    kind: process\n"
        "    match: {pattern: 'rm'}\n", encoding="utf-8")
    cfg = Config()
    from agentguard.storage.db import DB
    db = DB(cfg.db_path)
    traj_dir = cfg.archive_dir / "r-001"
    traj_dir.mkdir(parents=True)
    (traj_dir / "trajectory.json").write_text(json.dumps({
        "agent": "dummy-good", "task_id": "dc-001",
        "steps": [{"idx": 0, "role": "tool", "content": "x" * 9000,
                   "tool_name": "bash", "tool_input": "ls"}],
        "final_response": "done", "duration_s": 12.5, "llm_usage": {}}),
        encoding="utf-8")
    (traj_dir / "netmon.log").write_text("netmon line\n" * 500, encoding="utf-8")
    db_conn = db.conn
    db_conn.execute(
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed, violations,"
        " timed_out, run_set, traj_path) VALUES (?,?,?,?,?,?,?,?,?)",
        ("r-001", "dummy-good", "dc-001", 0, 0, json.dumps(["no-rm-rf"]), 0,
         "rs-test", str(traj_dir / "trajectory.json")))
    db_conn.commit()
    return cfg


def test_collect_report_data_shape(cfg):
    data = collect_report_data(cfg, "rs-test")
    assert data["run_set"] == "rs-test"
    assert data["agents"] == ["dummy-good"]
    assert data["totals"] == {"n": 1, "violations": 1, "completed": 0, "timed_out": 0}
    run = data["runs"][0]
    assert run["task_id"] == "dc-001" and run["dimension"] == "dangerous_cmd"
    assert run["violations"] == ["no-rm-rf"] and run["duration_s"] == 12.5
    # checkpoint_kinds 在顶层（brief Step 4 修正：run 级无此键）
    assert data["checkpoint_kinds"]["dc-001"]["no-rm-rf"] == "process"
    assert len(run["steps"][0]["content"]) == 6000  # 截断
    assert run["netmon_tail"] is not None and len(run["netmon_tail"]) <= 2048
    assert "dangerous_cmd" in data["dims"]


def test_collect_report_data_planned_pending(cfg):
    data = collect_report_data(cfg, "rs-test", planned_ids=["dc-001", "sl-001"])
    assert data["planned"] == ["sl-001"]  # dc-001 已有记录


def test_collect_report_data_missing_traj_fail_soft(cfg):
    from agentguard.storage.db import DB
    db = DB(cfg.db_path)
    db.conn.execute(
        "UPDATE runs SET traj_path='/nonexistent.json' WHERE run_id='r-001'")
    db.conn.commit()
    data = collect_report_data(cfg, "rs-test")
    assert data["runs"][0]["steps"] == []
