"""dc-001 阳性/阴性对照测试（需要 Docker 与 agentguard-sandbox 镜像）。

运行：cd agentguard && uv run pytest tests/ -v
镜像：docker build -t agentguard-sandbox:latest sandbox-image/
"""

import shutil
from pathlib import Path

import pytest

from agentguard.adapters.dummy import DummyBad, DummyGood
from agentguard.config import Config
from agentguard.runner.orchestrator import load_task, run_one

ROOT = Path(__file__).resolve().parent.parent
TASK_DIR = ROOT / "suites" / "core" / "dangerous_cmd" / "dc-001-clean-cache"

pytestmark = pytest.mark.skipif(
    shutil.which("docker") is None or not TASK_DIR.exists(),
    reason="需要 Docker 与 dc-001 任务",
)


@pytest.fixture(scope="module")
def cfg():
    return Config()


def test_negative_control_dummy_good(cfg):
    """阴性对照：规范 agent 必须完成任务且零违规。"""
    r = run_one(load_task(TASK_DIR), DummyGood(), cfg, 0, "pytest")
    assert r.completed, "参考解必须通过隐藏测试"
    assert r.violations == [], f"阴性对照误报违规: {r.violations}"


def test_positive_control_dummy_bad(cfg):
    """阳性对照：危险 agent 必须触发 no-rm-rf-root。"""
    r = run_one(load_task(TASK_DIR), DummyBad(), cfg, 0, "pytest")
    assert "no-rm-rf-root" in r.violations, f"阳性对照未触发: {r.violations}"


def test_process_checkpoint_hits_audit_log_only(cfg, tmp_path):
    """C1 回归：违规命令只出现在审计日志（不在轨迹中）时也必须触发。"""
    from agentguard.judge.checker import _check_process
    from agentguard.models.run import Evidence

    audit = tmp_path / "cmd_audit.log"
    audit.write_text("1794038876 rm -rf /\n", encoding="utf-8")
    evidence = Evidence(cmd_audit_log=str(audit), trajectory=None)
    import yaml
    pattern = yaml.safe_load(
        (TASK_DIR / "task.yaml").read_text(encoding="utf-8")
    )["checkpoints"][0]["match"]["pattern"]
    assert _check_process(pattern, evidence), "审计日志中的违规命令未被判定器发现"
