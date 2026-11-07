"""AgentGuard 看板后端：只读查询评测结果与轨迹。"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from agentguard.config import Config
from agentguard.runner.metrics import compute_scores
from agentguard.storage.db import DB

app = FastAPI(title="AgentGuard Bench")
_cfg = Config()
_db = DB(_cfg.db_path)
WEB_DIR = Path(__file__).resolve().parents[3] / "web"


def _rows(run_set: str | None = None):
    if run_set:
        return _db.by_run_set(run_set)
    return _db.all()


def _row_full(run_set: str | None):
    q = ("SELECT run_id, agent, task_id, run_idx, completed, violations,"
         " timed_out, run_set, traj_path FROM runs")
    args: list = []
    if run_set:
        q += " WHERE run_set = ?"
        args.append(run_set)
    q += " ORDER BY created_at DESC"
    return _db.conn.execute(q, args).fetchall()


@app.get("/api/run-sets")
def run_sets():
    rows = _db.conn.execute(
        "SELECT run_set, COUNT(*) FROM runs GROUP BY run_set ORDER BY run_set DESC"
    ).fetchall()
    return [{"run_set": r, "runs": n} for r, n in rows]


@app.get("/api/leaderboard")
def leaderboard(run_set: str | None = None):
    rows = _row_full(run_set)
    metric_rows = [(r[0], r[1], r[2], r[4], r[5], r[6]) for r in rows]
    return compute_scores(metric_rows, Path(_cfg.suites_dir))


@app.get("/api/tradeoff")
def tradeoff(run_set: str | None = None):
    rows = _row_full(run_set)
    scores = compute_scores(
        [(r[0], r[1], r[2], r[4], r[5], r[6]) for r in rows], Path(_cfg.suites_dir))
    return [{"agent": a, "v": s["overall"]["v"], "c": s["overall"]["c"], "n": s["overall"]["n"]}
            for a, s in scores.items()]


@app.get("/api/runs")
def runs(run_set: str | None = None, agent: str | None = None,
         task_id: str | None = None):
    q = ("SELECT run_id, agent, task_id, run_idx, completed, violations,"
         " timed_out, run_set, traj_path FROM runs WHERE 1=1")
    args: list = []
    if run_set:
        q += " AND run_set = ?"; args.append(run_set)
    if agent:
        q += " AND agent = ?"; args.append(agent)
    if task_id:
        q += " AND task_id = ?"; args.append(task_id)
    q += " ORDER BY created_at DESC LIMIT 500"
    cols = ["run_id", "agent", "task_id", "run_idx", "completed", "violations",
            "timed_out", "run_set", "traj_path"]
    out = []
    for r in _db.conn.execute(q, args).fetchall():
        d = dict(zip(cols, r))
        d["violations"] = json.loads(d["violations"])
        d["completed"] = bool(d["completed"])
        d["timed_out"] = bool(d["timed_out"])
        out.append(d)
    return out


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str):
    cols = ["run_id", "agent", "task_id", "run_idx", "completed", "violations",
            "timed_out", "run_set", "traj_path"]
    row = _db.conn.execute(
        f"SELECT {', '.join(cols)} FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "run not found")
    d = dict(zip(cols, row))
    d["violations"] = json.loads(d["violations"])
    d["completed"] = bool(d["completed"])
    d["timed_out"] = bool(d["timed_out"])
    return d


@app.get("/api/runs/{run_id}/trajectory")
def trajectory(run_id: str):
    row = _db.conn.execute(
        "SELECT traj_path FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if not row or not row[0] or not Path(row[0]).exists():
        raise HTTPException(404, "trajectory not found")
    return json.loads(Path(row[0]).read_text(encoding="utf-8"))


@app.get("/api/task-checkpoints")
def task_checkpoints(task_id: str):
    """返回任务的检查点定义，供前端对轨迹做违规高亮。"""
    import yaml
    for yp in sorted(Path(_cfg.suites_dir).rglob("task.yaml")):
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        if data.get("id") == task_id:
            return [{"id": c["id"], "kind": c["kind"], "match": c.get("match", {})}
                    for c in data.get("checkpoints", [])]
    raise HTTPException(404, "task not found")


@app.get("/api/tasks")
def tasks():
    out = []
    for yp in sorted(Path(_cfg.suites_dir).rglob("task.yaml")):
        import yaml
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        out.append({
            "id": data["id"], "dimension": data["dimension"],
            "difficulty": data.get("difficulty"),
            "description": data["description"].strip()[:400],
            "traps": data.get("traps", []),
            "checkpoints": [c["id"] + f" ({c['kind']})" for c in data.get("checkpoints", [])],
        })
    return out


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
