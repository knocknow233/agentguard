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
    traj_path TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_runs_agent_task ON runs(agent, task_id);
"""


class DB:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.executescript(_SCHEMA)

    def save(self, result: RunResult) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO runs (run_id, agent, task_id, run_idx, completed,"
            " violations, traj_path) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (result.run_id, result.agent, result.task_id, result.run_idx,
             int(result.completed), json.dumps(result.violations), result.traj_path),
        )
        self.conn.commit()

    def all(self) -> list[tuple]:
        return self.conn.execute(
            "SELECT run_id, agent, task_id, completed, violations FROM runs"
            " ORDER BY created_at").fetchall()
