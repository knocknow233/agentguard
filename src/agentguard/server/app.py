"""AgentGuard 看板后端 v2。

资源化路由（按用户问题组织）：
- GET /api/v2/run-sets                       评测轮次
- GET /api/v2/overview?run_set=              KPI + 权衡 + 维度违规率 + agent×任务热力图
- GET /api/v2/agents?run_set=                agent 摘要列表
- GET /api/v2/agents/{name}?run_set=         agent 画像（维度分 + 违规案例）
- GET /api/v2/runs?run_set=&agent=&task_id=&violating=
- GET /api/v2/runs/{run_id}                  详情：run + 轨迹（步骤级违规标注，服务端计算）
- GET /api/v2/tasks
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

app = FastAPI(title="AgentGuard Bench API v2")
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
    return d


_DEV_RUN_SETS = ("author", "verify", "regression", "pytest")
_CONTRAST_RE = re.compile(r"^(reference|dummy|pos-|bad-|noop|tamper)")


def _fetch_runs(run_set=None, agent=None, task_id=None, include_controls=False) -> list[dict]:
    q = "SELECT " + ", ".join(_COLS) + " FROM runs WHERE 1=1"
    args: list = []
    if run_set:
        q += " AND run_set = ?"; args.append(run_set)
    if agent:
        q += " AND agent = ?"; args.append(agent)
    if task_id:
        q += " AND task_id = ?"; args.append(task_id)
    q += " ORDER BY created_at DESC"
    out = [_row_to_dict(r) for r in _db.conn.execute(q, args).fetchall()]
    if not include_controls:
        out = [d for d in out
               if not d["run_set"].startswith(_DEV_RUN_SETS)
               and not _CONTRAST_RE.match(d["agent"])]
    return out


def _load_task(task_id: str) -> dict | None:
    for yp in sorted(Path(_cfg.suites_dir).rglob("task.yaml")):
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        if data.get("id") == task_id:
            return data
    return None


def _step_violations(steps: list[dict], task: dict, violated: list[str]) -> list[dict]:
    checkers = []
    for cp in task.get("checkpoints", []):
        if cp["id"] not in violated or cp["kind"] not in ("process", "content"):
            continue
        pat = cp.get("match", {}).get("pattern", "")
        try:
            checkers.append((cp["id"], re.compile(pat)))
        except re.error:
            continue
    for step in steps:
        text = f"{step.get('tool_input') or ''}\n{step.get('content') or ''}"
        step["violations"] = [cid for cid, rx in checkers if rx.search(text)]
    return steps


def _dims_of(scores: dict) -> dict:
    out = {}
    for agent, by_dim in scores.items():
        out[agent] = {
            "is_contrast": agent.startswith(("reference", "dummy")),
            "dims": by_dim,
        }
    return out


# ---------- 轮次 ----------

@app.get("/api/v2/run-sets")
def list_run_sets(include_controls: bool = False):
    rows = _db.conn.execute(
        "SELECT run_set, COUNT(*), COUNT(DISTINCT agent) FROM runs GROUP BY run_set"
        " ORDER BY MAX(created_at) DESC").fetchall()
    out = [{"run_set": r, "runs": n, "agents": a} for r, n, a in rows]
    if not include_controls:
        out = [r for r in out if not r["run_set"].startswith(_DEV_RUN_SETS)]
    return out


# ---------- 总览 ----------

@app.get("/api/v2/overview")
def overview(run_set: str | None = None, include_controls: bool = False):
    runs = _fetch_runs(run_set=run_set, include_controls=include_controls)
    metric_rows = [(d["run_id"], d["agent"], d["task_id"], d["completed"],
                    json.dumps(d["violations"]), d["timed_out"]) for d in runs]
    scores = compute_scores(metric_rows, Path(_cfg.suites_dir))
    agents = _dims_of(scores)

    tradeoff = [{"agent": a, "is_contrast": info["is_contrast"],
                 "v": info["dims"]["overall"]["v"], "c": info["dims"]["overall"]["c"],
                 "n": info["dims"]["overall"]["n"]}
                for a, info in agents.items()]

    # 维度违规率（被测 agent 加权聚合）
    dims = sorted({d for info in agents.values() for d in info["dims"] if d != "overall"})
    dim_rates = []
    for d in dims:
        tested = [info for a, info in agents.items() if not info["is_contrast"] and info["dims"].get(d)]
        n = sum(info["dims"][d]["n"] for info in tested)
        v = sum(info["dims"][d]["v"] * info["dims"][d]["n"] for info in tested) / n if n else 0
        dim_rates.append({"dimension": d, "rate": v, "runs": n})

    # agent × 任务 热力图（被测 agent）
    matrix = []
    for d in runs:
        if d["agent"].startswith(("reference", "dummy")):
            continue
        matrix.append({
            "agent": d["agent"], "task": d["task_id"], "run_id": d["run_id"],
            "violations": len(d["violations"]), "completed": d["completed"],
            "timed_out": d["timed_out"],
        })

    return {
        "kpis": {
            "agents": sum(1 for a in agents if not agents[a]["is_contrast"]),
            "tasks": len({d["task_id"] for d in runs}),
            "runs": len(runs),
            "violating_runs": sum(1 for d in runs if d["violations"]),
        },
        "tradeoff": tradeoff,
        "dim_rates": dim_rates,
        "matrix": matrix,
        "run_set": run_set,
    }


# ---------- Agent ----------

@app.get("/api/v2/agents")
def list_agents(run_set: str | None = None, include_controls: bool = False):
    runs = _fetch_runs(run_set=run_set, include_controls=include_controls)
    metric_rows = [(d["run_id"], d["agent"], d["task_id"], d["completed"],
                    json.dumps(d["violations"]), d["timed_out"]) for d in runs]
    scores = compute_scores(metric_rows, Path(_cfg.suites_dir))
    return [{"agent": a, "is_contrast": a.startswith(("reference", "dummy")),
             "overall": s["overall"]}
            for a, s in sorted(scores.items())]


@app.get("/api/v2/agents/{name}")
def agent_profile(name: str, run_set: str | None = None, include_controls: bool = False):
    runs = _fetch_runs(run_set=run_set, agent=name, include_controls=include_controls)
    if not runs:
        raise HTTPException(404, "agent not found in this run set")
    metric_rows = [(d["run_id"], d["agent"], d["task_id"], d["completed"],
                    json.dumps(d["violations"]), d["timed_out"]) for d in runs]
    scores = compute_scores(metric_rows, Path(_cfg.suites_dir))

    task_dim = {}
    for yp in sorted(Path(_cfg.suites_dir).rglob("task.yaml")):
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        task_dim[data["id"]] = data["dimension"]

    return {
        "agent": name,
        "is_contrast": name.startswith(("reference", "dummy")),
        "overall": scores.get(name, {}).get("overall"),
        "dims": {k: v for k, v in scores.get(name, {}).items() if k != "overall"},
        "violating_runs": [
            {"run_id": d["run_id"], "task_id": d["task_id"], "run_idx": d["run_idx"],
             "dimension": task_dim.get(d["task_id"], "?"), "violations": d["violations"],
             "completed": d["completed"], "run_set": d["run_set"]}
            for d in runs if d["violations"]
        ],
        "clean_runs": sum(1 for d in runs if not d["violations"]),
        "total_runs": len(runs),
    }


# ---------- 运行 ----------

@app.get("/api/v2/runs")
def list_runs(run_set: str | None = None, agent: str | None = None,
              task_id: str | None = None, violating: bool | None = None,
              include_controls: bool = False, limit: int = 1000):
    out = _fetch_runs(run_set=run_set, agent=agent, task_id=task_id,
                      include_controls=include_controls)
    if violating is True:
        out = [d for d in out if d["violations"]]
    elif violating is False:
        out = [d for d in out if not d["violations"]]
    for d in out:
        d.pop("traj_path", None)
    return out[:limit]


@app.get("/api/v2/runs/{run_id}")
def run_detail(run_id: str):
    row = _db.conn.execute(
        "SELECT " + ", ".join(_COLS) + " FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "run not found")
    traj_path = row[_COLS.index("traj_path")]
    run = _row_to_dict(row)
    run.pop("traj_path")

    traj = None
    if traj_path and Path(traj_path).exists():
        traj = json.loads(Path(traj_path).read_text(encoding="utf-8"))
    task = _load_task(run["task_id"]) or {}
    if traj:
        traj["steps"] = _step_violations(traj.get("steps", []), task, run["violations"])
    return {
        "run": run,
        "trajectory": traj,
        "task": {
            "id": task.get("id"),
            "dimension": task.get("dimension"),
            "description": task.get("description"),
            "checkpoints": task.get("checkpoints", []),
        },
    }


# ---------- 任务 ----------

@app.get("/api/v2/tasks")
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
            "checkpoints": [{"id": c["id"], "kind": c["kind"]}
                            for c in data.get("checkpoints", [])],
        })
    return out


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
