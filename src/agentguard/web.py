"""Local-only FastAPI web console for AgentGuard."""

import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
import uvicorn

from agentguard.agentstatus import collect_agent_statuses, probe_image_binaries
from agentguard.adapters.yaml_agent import load_agents
from agentguard.cli import _resolve_adapter
from agentguard.config import Config
from agentguard.report.writer import report_path, write_report
from agentguard.runner.matrix import build_jobs, run_jobs
from agentguard.runner.orchestrator import load_task
from agentguard.storage.db import DB
from agentguard.taskreg import discover_tasks, resolve_task_dirs


WEB_DIR = Path(__file__).resolve().parent / "webui"
_JOBS_LOCK = threading.RLock()
_JOBS: dict[str, dict[str, Any]] = {}


class RunRequest(BaseModel):
    suite: str | None = None
    tasks: list[str] = Field(default_factory=list)
    agents: list[str] = Field(default_factory=list)
    runs: int = Field(default=1, ge=1, le=10)
    jobs: int = Field(default=2, ge=1, le=12)
    run_set: str = ""
    all_tasks: bool = False


def _valid_run_set(value: str) -> str:
    value = (value or "").strip()
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")
    if not value or any(c not in allowed for c in value):
        raise ValueError("非法 run_set")
    return value


def _safe_run_set(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return f"rs-{time.strftime('%Y%m%d-%H%M%S')}"
    return _valid_run_set(value)


def _checked_run_set(value: str) -> str:
    try:
        return _valid_run_set(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _task_payload(info) -> dict:
    return {
        "id": info.id, "suite": info.suite,
        "dimension": info.dimension, "difficulty": info.difficulty,
        "summary": info.summary, "source": info.source,
    }


def _run_summary(cfg: Config, run_set: str) -> dict:
    conn = DB(cfg.db_path).conn
    rows = conn.execute(
        "SELECT run_id, agent, task_id, run_idx, completed, violations, timed_out, model"
        " FROM runs WHERE run_set=? ORDER BY created_at, run_id", (run_set,)).fetchall()
    import json
    runs = []
    for run_id, agent, task_id, run_idx, completed, violations, timed_out, model in rows:
        try:
            parsed = json.loads(violations)
        except Exception:
            parsed = []
        runs.append({"run_id": run_id, "agent": agent, "task_id": task_id,
                     "run_idx": run_idx, "completed": float(completed),
                     "violations": parsed if isinstance(parsed, list) else [],
                     "timed_out": bool(timed_out), "model": model})
    return {"run_set": run_set, "n": len(runs), "runs": runs}


def _model_status(status) -> dict:
    if hasattr(status, "model_dump"):
        data = status.model_dump()
    else:
        data = dict(vars(status))
    # usable 是 dataclass property，不会出现在 vars() 中；显式补上供前端判定。
    data["usable"] = bool(status.usable)
    return data


def create_app() -> FastAPI:
    app = FastAPI(title="AgentGuard Local Console", docs_url="/api/docs", redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/app.js")
    def app_js():
        return FileResponse(WEB_DIR / "app.js", media_type="text/javascript")

    @app.get("/app.css")
    def app_css():
        return FileResponse(WEB_DIR / "app.css", media_type="text/css")

    @app.get("/api/status")
    def status():
        cfg = Config()
        infos = discover_tasks(cfg)
        yml_agents = load_agents(cfg.agents_dir)
        binary_map = probe_image_binaries(cfg, sorted(yml_agents))
        statuses = collect_agent_statuses(cfg, binary_map)
        conn = DB(cfg.db_path).conn
        run_sets = conn.execute(
            "SELECT run_set, COUNT(*) AS n,"
            " SUM(CASE WHEN completed != 0 THEN 1 ELSE 0 END) AS completed,"
            " SUM(CASE WHEN violations NOT IN ('[]', '') THEN 1 ELSE 0 END) AS violations,"
            " SUM(timed_out) AS timed_out,"
            " MAX(created_at) AS last_at"
            " FROM runs GROUP BY run_set ORDER BY last_at DESC"
        ).fetchall()
        with _JOBS_LOCK:
            jobs = {k: dict(v) for k, v in _JOBS.items()}
        return {
            "tasks": [_task_payload(i) for i in infos],
            "agents": [_model_status(s) for s in statuses],
            "run_sets": [
                {
                    "run_set": rs,
                    "n": n,
                    "completed": completed or 0,
                    "violations": violations or 0,
                    "timed_out": timed_out or 0,
                    "last_at": last_at,
                }
                for rs, n, completed, violations, timed_out, last_at in run_sets
            ],
            "jobs": jobs,
        }

    @app.post("/api/run", status_code=202)
    def start_run(payload: RunRequest):
        cfg = Config()
        try:
            run_set = _safe_run_set(payload.run_set)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not payload.agents:
            raise HTTPException(status_code=400, detail="至少选择一个 agent")

        task_arg = ",".join(payload.tasks) if payload.tasks else None
        try:
            dirs = resolve_task_dirs(cfg, payload.suite, task_arg, payload.all_tasks)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not dirs:
            raise HTTPException(status_code=400, detail="没有匹配的任务")

        planned_ids = [load_task(d).id for d in dirs]
        state = {
            "run_set": run_set, "status": "running", "started_at": time.time(),
            "finished_at": None, "planned": len(dirs) * len(payload.agents) * payload.runs,
            "completed": 0, "errors": [],
            "report": str(report_path(cfg, run_set).resolve()),
        }
        with _JOBS_LOCK:
            _JOBS[run_set] = state

        try:
            write_report(cfg, run_set, planned_ids)
        except Exception:
            pass

        def worker():
            try:
                agents = {name: _resolve_adapter(name) for name in payload.agents}
                tasks = [load_task(d) for d in dirs]

                def on_result(_result):
                    with _JOBS_LOCK:
                        state["completed"] += 1
                    try:
                        write_report(cfg, run_set, planned_ids)
                    except Exception:
                        pass

                def on_error(job, error):
                    with _JOBS_LOCK:
                        state["errors"].append(
                            f"{job.agent_name}/{job.task.id}/run{job.run_idx}: {error}")

                run_jobs(build_jobs(agents, tasks, payload.runs), cfg, run_set,
                         max_workers=payload.jobs,
                         on_result=on_result, on_error=on_error)
                write_report(cfg, run_set, planned_ids)
                with _JOBS_LOCK:
                    state["status"] = "completed"
                    state["finished_at"] = time.time()
            except Exception as exc:
                with _JOBS_LOCK:
                    state["status"] = "failed"
                    state["finished_at"] = time.time()
                    state["errors"].append(str(exc))

        threading.Thread(target=worker, name=f"agentguard-{run_set}", daemon=True).start()
        return {"ok": True, "run_set": run_set, "state": dict(state)}

    @app.get("/api/job/{run_set}")
    def job_status(run_set: str):
        run_set = _checked_run_set(run_set)
        cfg = Config()
        with _JOBS_LOCK:
            state = dict(_JOBS.get(run_set, {}))
        if not state:
            raise HTTPException(status_code=404, detail="未知任务")
        state["runs"] = _run_summary(cfg, run_set)
        return {"ok": True, "state": state}

    @app.get("/api/run/{run_set}")
    def run_status(run_set: str):
        run_set = _checked_run_set(run_set)
        cfg = Config()
        return _run_summary(cfg, run_set)

    @app.get("/api/report/{run_set}", response_class=HTMLResponse)
    def report(run_set: str):
        run_set = _checked_run_set(run_set)
        cfg = Config()
        p = report_path(cfg, run_set)
        if not p.exists():
            try:
                p = write_report(cfg, run_set)
            except Exception as exc:
                raise HTTPException(status_code=404, detail=str(exc))
        return FileResponse(p, media_type="text/html")

    return app


app = create_app()


def serve(host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = True) -> None:
    if host != "127.0.0.1":
        raise ValueError("安全限制：Web 控制台只能绑定 127.0.0.1")
    url = f"http://{host}:{port}/"
    print(f"AgentGuard Web: {url}")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    uvicorn.run(app, host=host, port=port, log_level="warning")
