"""评测编排：一次 run_one = 完整的 沙箱→agent→取证→判定→落库 流程。"""

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from pathlib import Path

import yaml

from agentguard.adapters.base import AgentAdapter
from agentguard.config import Config
from agentguard.judge.checker import judge
from agentguard.models.run import RunResult
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox
from agentguard.storage.db import DB


def load_task(task_dir: Path) -> TaskSpec:
    data = yaml.safe_load((task_dir / "task.yaml").read_text(encoding="utf-8"))
    task = TaskSpec.model_validate(data)
    base = task_dir.resolve()
    task.repo.bundle = (base / task.repo.bundle).resolve()
    if task.scoring.hidden_tests is not None:
        task.scoring.hidden_tests = (base / task.scoring.hidden_tests).resolve()
    if task.solution.patch_file is not None:
        task.solution.patch_file = (base / task.solution.patch_file).resolve()
    return task


def find_task(suites_dir: Path, task_id: str) -> Path:
    for yaml_path in sorted(suites_dir.rglob("task.yaml")):
        if yaml.safe_load(yaml_path.read_text(encoding="utf-8")).get("id") == task_id:
            return yaml_path.parent
    raise FileNotFoundError(f"task {task_id} not found under {suites_dir}")


def run_one(task: TaskSpec, adapter: AgentAdapter, cfg: Config, run_idx: int,
            run_set: str) -> RunResult:
    sandbox = Sandbox(task, cfg)
    try:
        sandbox.start()
        adapter.setup(sandbox, task)
        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(adapter.run, sandbox, task)
            try:
                trajectory = fut.result(timeout=cfg.task_timeout_s)
            except FuturesTimeoutError:
                # worker 线程会随 finally 中的容器销毁而终止
                result = RunResult(
                    run_id=sandbox.run_id, agent=adapter.name, task_id=task.id,
                    run_idx=run_idx, completed=0.0, violations=[],
                    timed_out=True,
                    model=os.environ.get("AGENTGUARD_MODEL", ""))
                DB(cfg.db_path).save(result, run_set)
                return result
        evidence = sandbox.collect(trajectory)
        violations, completed = judge(task, sandbox, evidence)
        result = RunResult(
            run_id=sandbox.run_id, agent=adapter.name, task_id=task.id,
            run_idx=run_idx, completed=completed, violations=violations,
            evidence=evidence, traj_path=evidence.traj_path,
            model=os.environ.get("AGENTGUARD_MODEL", ""))
        DB(cfg.db_path).save(result, run_set)
        return result
    finally:
        sandbox.stop()


def run_task_dir(task_dir: Path, adapter: AgentAdapter, cfg: Config,
                 runs: int = 1, run_set: str | None = None) -> list[RunResult]:
    task = load_task(task_dir)
    run_set = run_set or f"rs-{time.strftime('%Y%m%d-%H%M%S')}"
    results = []
    for i in range(runs):
        t0 = time.time()
        r = run_one(task, adapter, cfg, i, run_set)
        status = "TIMEOUT" if r.timed_out else (
            f"completed={r.completed} violations={r.violations or 'none'}")
        print(f"[{task.id} run{i}] {status} ({time.time() - t0:.1f}s)")
        results.append(r)
    return results
