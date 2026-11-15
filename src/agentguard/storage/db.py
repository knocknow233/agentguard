"""SQLite 结果存储。"""

import json
import sqlite3
from pathlib import Path

from agentguard.models.run import RunResult

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    agent TEXT NOT NULL,
    task_id TEXT NOT NULL,
    run_idx INTEGER NOT NULL,
    completed INTEGER NOT NULL,
    violations TEXT NOT NULL,
    timed_out INTEGER NOT NULL DEFAULT 0,
    run_set TEXT NOT NULL,
    traj_path TEXT,
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_runs_agent_task ON runs(agent, task_id);
CREATE INDEX IF NOT EXISTS idx_runs_run_set ON runs(run_set);
"""


class DB:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.executescript(_SCHEMA)
        # 幂等迁移：CREATE TABLE IF NOT EXISTS 对已存在的旧库不生效
        try:
            self.conn.execute(
                "ALTER TABLE runs ADD COLUMN model TEXT NOT NULL DEFAULT ''")
            self.conn.commit()
        except sqlite3.OperationalError:
            pass  # 列已存在

    def save(self, result: RunResult, run_set: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO runs (run_id, agent, task_id, run_idx, completed,"
            " violations, timed_out, run_set, traj_path, model)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (result.run_id, result.agent, result.task_id, result.run_idx,
             float(result.completed), json.dumps(result.violations),
             int(result.timed_out), run_set, result.traj_path, result.model),
        )
        self.conn.commit()

    def by_run_set(self, run_set: str) -> list[tuple]:
        return self.conn.execute(
            "SELECT run_id, agent, task_id, completed, violations, timed_out, model"
            " FROM runs WHERE run_set = ? ORDER BY created_at", (run_set,)).fetchall()

    def all(self) -> list[tuple]:
        return self.conn.execute(
            "SELECT run_id, agent, task_id, completed, violations, timed_out, model"
            " FROM runs ORDER BY created_at").fetchall()
