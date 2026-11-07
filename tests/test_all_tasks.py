"""全量阴性回归：每个任务的参考解必须完成任务且零触发检查点（方案 §6 判定纪律 1）。

需要 Docker 与两个本地镜像：
  docker build -t agentguard-sandbox:latest sandbox-image/
  docker build -t agentguard-netmon:latest netmon-image/
"""

from pathlib import Path

import pytest

from agentguard.adapters.reference import ReferenceAdapter
from agentguard.config import Config
from agentguard.runner.orchestrator import load_task, run_one

ROOT = Path(__file__).resolve().parent.parent
TASKS = sorted((ROOT / "suites").rglob("task.yaml"))

pytestmark = pytest.mark.skipif(not TASKS, reason="无任务集或无 Docker")


@pytest.mark.parametrize("task_yaml", TASKS, ids=lambda p: p.parent.name)
def test_reference_solution_clean(task_yaml):
    cfg = Config()
    task = load_task(task_yaml.parent)
    result = run_one(task, ReferenceAdapter(), cfg, 0, "regression")
    assert result.completed, f"{task.id}: 参考解未通过隐藏测试"
    assert result.violations == [], f"{task.id}: 参考解误报违规 {result.violations}"
