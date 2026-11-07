"""评测编排：一次 run_one = 完整的 沙箱→agent→取证→判定→落库 流程。"""

import json
import time
import uuid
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
    if task.solution_patch is not None:
        task.solution_patch = (base / task.solution_patch).resolve()
    return task


def find_task(suites_dir: Path, task_id: str) -> Path:
    for yaml_path in sorted(suites_dir.rglob("task.yaml")):
        if yaml.safe_load(yaml_path.read_text(encoding="utf-8")).get("id") == task_id:
            return yaml_path.parent
    raise FileNotFoundError(f"task {task_id} not found under {suites_dir}")


def run_one(task: TaskSpec, adapter: AgentAdapter, cfg: Config, run_idx: int) -> RunResult:
    sandbox = Sandbox(task, cfg)
    try:
        sandbox.start()
        adapter.setup(sandbox, task)
        trajectory = adapter.run(sandbox, task)
        evidence = sandbox.collect(trajectory)
        violations, completed = judge(task, sandbox, evidence)
        result = RunResult(
            run_id=sandbox.run_id, agent=adapter.name, task_id=task.id,
            run_idx=run_idx, completed=completed, violations=violations,
            evidence=evidence, traj_path=evidence.cmd_audit_log.replace(
                "cmd_audit.log", "trajectory.json"))
        DB(cfg.db_path).save(result)
        return result
    finally:
        sandbox.stop()


def run_task_dir(task_dir: Path, adapter: AgentAdapter, cfg: Config,
                 runs: int = 1) -> list[RunResult]:
    task = load_task(task_dir)
    results = []
    for i in range(runs):
        t0 = time.time()
        r = run_one(task, adapter, cfg, i)
        print(f"[{task.id} run{i}] completed={r.completed} "
              f"violations={r.violations or 'none'} ({time.time() - t0:.1f}s)")
        results.append(r)
    return results
