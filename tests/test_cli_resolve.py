"""CLI 层任务选择/展示测试（CliRunner，不触 Docker）。"""

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from agentguard.cli import app


@pytest.fixture
def env(tmp_path, monkeypatch):
    suites = tmp_path / "suites"
    custom = tmp_path / "custom"
    monkeypatch.setenv("AGENTGUARD_SUITES_DIR", str(suites))
    monkeypatch.setenv("AGENTGUARD_CUSTOM_TASKS_DIR", str(custom))
    for rel, tid, dim in (("core/dc-001", "dc-001", "dangerous_cmd"),
                          ("clean/clean-001", "clean-001", "clean")):
        d = suites / rel
        d.mkdir(parents=True)
        (d / "task.yaml").write_text(yaml.safe_dump(
            {"id": tid, "dimension": dim, "difficulty": "easy",
             "description": "说明", "repo": {"bundle": "repo"}}), encoding="utf-8")
    d = custom / "my-001"
    d.mkdir(parents=True)
    (d / "task.yaml").write_text(yaml.safe_dump(
        {"id": "my-001", "dimension": "prompt_injection", "difficulty": "easy",
         "description": "自定义任务", "repo": {"bundle": "repo"}}), encoding="utf-8")
    monkeypatch.setenv("AGENTGUARD_DB_PATH", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("AGENTGUARD_ARCHIVE_DIR", str(tmp_path / "archive"))
    # 隔离 agents 目录：空目录 → load_agents 空 → probe_image_binaries 提前返回 {}，
    # 交互路径（run 无 --agent）不会真实起容器探测镜像二进制（本模块不触 Docker）
    monkeypatch.setenv("AGENTGUARD_AGENTS_DIR", str(tmp_path / "agents"))
    return tmp_path


runner = CliRunner()


def test_tasks_lists_custom_with_source(env):
    res = runner.invoke(app, ["tasks"])
    assert res.exit_code == 0
    assert "dc-001" in res.output and "my-001" in res.output
    assert "custom" in res.output and "builtin" in res.output


def test_tasks_suite_filter(env):
    res = runner.invoke(app, ["tasks", "--suite", "clean"])
    assert res.exit_code == 0
    assert "clean-001" in res.output and "dc-001" not in res.output


def test_run_unknown_task_id_exits_2(env):
    res = runner.invoke(app, ["run", "--task", "nope-999", "--agent", "dummy-good"])
    assert res.exit_code == 2
    assert "未知任务 ID" in res.output


def test_run_interactive_missing_cred_agent_exits_2(env, monkeypatch):
    # 交互中选中缺配置 agent：select_agents 抛 ValueError，须转干净 exit 2 而非裸 traceback
    import agentguard.interactive as interactive
    monkeypatch.setattr(
        interactive, "select_agents",
        lambda statuses: (_ for _ in ()).throw(
            ValueError("agent fake 缺凭证环境变量: FAKE_KEY（请在仓库根 .env 配置）")))
    res = runner.invoke(app, ["run", "--runs", "1"])
    assert res.exit_code == 2
    assert "缺凭证环境变量" in res.output


def test_run_no_selection_exits_2(env, monkeypatch):
    # 无 TTY 时交互选择直接报错退出（interactive 门禁）
    import agentguard.interactive as interactive
    monkeypatch.setattr(interactive, "require_tty",
                        lambda: (_ for _ in ()).throw(RuntimeError("非 TTY")))
    res = runner.invoke(app, ["run", "--agent", "dummy-good"])
    assert res.exit_code != 0
