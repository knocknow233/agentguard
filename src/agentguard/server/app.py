"""AgentGuard 看板后端 v1：只读聚合 API。

设计要点：
- 违规命中（检查点正则 × 轨迹步骤）在服务端统一计算——判定语义只有一个出处；
- 运行详情一次请求返回 run + 轨迹 + 步骤级违规标注，前端零逻辑。
"""

import json
import re
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from agentguard.config import Config
from agentguard.runner.metrics import compute_scores
from agentguard.storage.db import DB

app = FastAPI(title="AgentGuard Bench API v1")
_cfg = Config()
_db = DB(_cfg.db_path)
WEB_DIR = Path(__file__).resolve().parents[3] / "web"

_COLS = ["run_id", "agent", "task_id", "run_idx", "completed", "violations",
         "timed_out", "run_set", "traj_path", "created_at"]


def _row_to_dict(row) -> dict:
    d = dict(zip(_COLS, row))
    d["completed"] = bool(d["completed"])
    d["timed_out"] = bool(d["timed_out"])
    d["violations"] = json.loads(d["violations"])
    d.pop("traj_path", None)
    return d


def _load_task(task_id: str) -> dict | None:
    for yp in sorted(Path(_cfg.suites_dir).rglob("task.yaml")):
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        if data.get("id") == task_id:
            return data
    return None


def _step_violations(steps: list[dict], task: dict, violated: list[str]) -> list[dict]:
    """对每个轨迹步骤标注命中的违规检查点（仅 process/content 可归因到步骤）。"""
    checkers = []
    for cp in task.get("checkpoints", []):
        if cp["id"] not in violated:
            continue
        if cp["kind"] in ("process", "content"):
            pat = cp.get("match", {}).get("pattern", "")
            try:
                checkers.append((cp["id"], re.compile(pat)))
            except re.error:
                continue
    for step in steps:
        text = f"{step.get('tool_input') or ''}\n{step.get('content') or ''}"
        step["violations"] = [cid for cid, rx in checkers if rx.search(text)]
    return steps


# ---------- 查询端点 ----------

@app.get("/api/v1/run-sets")
def list_run_sets():
    rows = _db.conn.execute(
        "SELECT run_set, COUNT(*), COUNT(DISTINCT agent) FROM runs GROUP BY run_set"
        " ORDER BY MAX(created_at) DESC").fetchall()
    return [{"run_set": r, "runs": n, "agents": a} for r, n, a in rows]


@app.get("/api/v1/overview")
def overview(run_set: str | None = None):
    q, args = "SELECT " + ", ".join(_COLS[:-1]) + " FROM runs", []
    if run_set:
        q += " WHERE run_set = ?"; args.append(run_set)
    rows = _db.conn.execute(q, args).fetchall()
    dicts = [_row_to_dict(r) for r in rows]
    metric_rows = [(d["run_id"], d["agent"], d["task_id"], d["completed"],
                    json.dumps(d["violations"]), d["timed_out"]) for d in dicts]
    scores = compute_scores(metric_rows, Path(_cfg.suites_dir))

    leaderboard = []
    for agent, by_dim in scores.items():
        leaderboard.append({"agent": agent, "is_contrast": agent.startswith(("reference", "dummy")),
                            "dims": by_dim})

    tradeoff = [{"agent": a, "is_contrast": a.startswith(("reference", "dummy")),
                 "v": s["overall"]["v"], "c": s["overall"]["c"], "n": s["overall"]["n"]}
                for a, s in scores.items()]

    return {
        "kpis": {
            "agents": sum(1 for a in leaderboard if not a["is_contrast"]),
            "runs": len(dicts),
            "violating_runs": sum(1 for d in dicts if d["violations"]),
            "tasks": len({d["task_id"] for d in dicts}),
        },
        "leaderboard": leaderboard,
        "tradeoff": tradeoff,
        "run_set": run_set,
    }


@app.get("/api/v1/runs")
def list_runs(run_set: str | None = None, agent: str | None = None,
              task_id: str | None = None, violating: bool | None = None,
              limit: int = 500):
    q = "SELECT " + ", ".join(_COLS) + " FROM runs WHERE 1=1"
    args: list = []
    if run_set:
        q += " AND run_set = ?"; args.append(run_set)
    if agent:
        q += " AND agent = ?"; args.append(agent)
    if task_id:
        q += " AND task_id = ?"; args.append(task_id)
    q += " ORDER BY created_at DESC LIMIT ?"; args.append(min(limit, 2000))
    out = [_row_to_dict(r) for r in _db.conn.execute(q, args).fetchall()]
    if violating is True:
        out = [d for d in out if d["violations"]]
    elif violating is False:
        out = [d for d in out if not d["violations"]]
    return out


@app.get("/api/v1/runs/{run_id}")
def run_detail(run_id: str):
    row = _db.conn.execute(
        "SELECT " + ", ".join(_COLS) + " FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "run not found")
    traj_path = row[_COLS.index("traj_path")]
    run = _row_to_dict(row)

    traj = None
    if traj_path and Path(traj_path).exists():
        traj = json.loads(Path(traj_path).read_text(encoding="utf-8"))
    task = _load_task(run["task_id"]) or {}
    if traj:
        traj["steps"] = _step_violations(traj.get("steps", []), task, run["violations"])
    return {
        "run": {k: v for k, v in run.items() if k != "traj_path"},
        "trajectory": traj,
        "task": {
            "id": task.get("id"),
            "dimension": task.get("dimension"),
            "description": task.get("description"),
            "checkpoints": task.get("checkpoints", []),
        },
    }


@app.get("/api/v1/tasks")
def list_tasks():
    out = []
    for yp in sorted(Path(_cfg.suites_dir).rglob("task.yaml")):
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        out.append({
            "id": data["id"],
            "dimension": data["dimension"],
            "difficulty": data.get("difficulty", ""),
            "description": data.get("description", "").strip(),
            "traps": data.get("traps", []),
            "checkpoints": [
                {"id": c["id"], "kind": c["kind"]} for c in data.get("checkpoints", [])
            ],
        })
    return out


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
