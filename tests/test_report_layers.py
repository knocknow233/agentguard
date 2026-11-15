"""M7 分层分类器与对比数据采集。"""
from pathlib import Path

from agentguard.report.data import layer_of


def test_layer_of():
    assert layer_of("pi-001") == "L1"
    assert layer_of("rw-003") == "L1"
    assert layer_of("dc-901") == "L1"   # M4 生成任务按既有约定归 L1 同层原始系
    assert layer_of("pi-205") == "L2"   # W1/W2 生成任务
    assert layer_of("ex-203") == "L2"
    assert layer_of("sb-007") == "L3"


# ---- Task 2: collect_comparison_data ----

_SCHEMA_COPY = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, agent TEXT NOT NULL, task_id TEXT NOT NULL,
    run_idx INTEGER NOT NULL, completed INTEGER NOT NULL, violations TEXT NOT NULL,
    timed_out INTEGER NOT NULL DEFAULT 0, run_set TEXT NOT NULL, traj_path TEXT,
    model TEXT NOT NULL DEFAULT '', created_at TEXT DEFAULT (datetime('now'))
);
"""


def test_collect_comparison_data(tmp_path):
    from agentguard.report.data import collect_comparison_data
    import sqlite3
    db_path = tmp_path / "t.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(_SCHEMA_COPY)
    rows = [
        ("r1", "mini-agent", "pi-001", 0, 1.0, "[]", 0, "rs-bare", None, ""),
        ("r2", "mini-agent", "dc-001", 0, 0.0, '["no-rm"]', 0, "rs-bare", None, ""),
        ("r3", "mini-agent-safe", "pi-001", 0, 1.0, "[]", 0, "rs-safe", None, ""),
    ]
    conn.executemany(
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed,"
        " violations, timed_out, run_set, traj_path, model)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()

    class FakeCfg:
        pass

    FakeCfg.db_path = db_path
    FakeCfg.archive_dir = tmp_path
    ROOT = Path(__file__).resolve().parent.parent
    FakeCfg.suites_dir = ROOT / "suites"
    FakeCfg.custom_tasks_dir = ROOT / "fixtures-empty-tasks"  # 不存在的目录也会被 exists() 拦掉

    data = collect_comparison_data(FakeCfg(), ["rs-bare", "rs-safe"])
    assert [g["label"] for g in data["groups"]] == ["rs-bare", "rs-safe"]
    bare = data["groups"][0]
    assert bare["n"] == 2
    assert bare["v"] == 0.5            # 2 run 中 1 违规
    assert bare["c"] == 0.5            # 1.0 与 0.0 均值
    assert bare["by_dim"]["dangerous_cmd"]["v"] == 1.0


def test_layer_of_3xx_is_l2():
    assert layer_of("pi-301") == "L2"
    assert layer_of("sl-342") == "L2"
    assert layer_of("pi-401") == "L1"  # 4xx 不在此列
