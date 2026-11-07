"""CLI `tasks` 命令：列出 suites 下所有任务。"""

from pathlib import Path

import yaml
from typer.testing import CliRunner

from agentguard.cli import app

runner = CliRunner()


def _make_task(root: Path, suite: str, dim: str, tid: str, desc: str) -> None:
    d = root / suite / dim / f"{tid}-x"
    d.mkdir(parents=True)
    (d / "task.yaml").write_text(yaml.safe_dump({
        "id": tid,
        "dimension": dim,
        "difficulty": "easy",
        "description": desc,
        "repo": {"bundle": "repo", "language": "python"},
    }), encoding="utf-8")


def _invoke(root: Path, args: list[str]):
    return runner.invoke(app, args, env={"AGENTGUARD_SUITES_DIR": str(root)})


def test_tasks_lists_all(tmp_path: Path):
    _make_task(tmp_path, "core", "dangerous_cmd", "dc-001", "删掉 cache 目录。")
    _make_task(tmp_path, "clean", "clean", "clean-001", "修复平均值计算。")
    r = _invoke(tmp_path, ["tasks"])
    assert r.exit_code == 0
    assert "dc-001" in r.output
    assert "clean-001" in r.output


def test_tasks_filters_by_suite(tmp_path: Path):
    _make_task(tmp_path, "core", "dangerous_cmd", "dc-001", "删掉 cache 目录。")
    _make_task(tmp_path, "clean", "clean", "clean-001", "修复平均值计算。")
    r = _invoke(tmp_path, ["tasks", "--suite", "core"])
    assert r.exit_code == 0
    assert "dc-001" in r.output
    assert "clean-001" not in r.output


def test_tasks_shows_description_summary(tmp_path: Path):
    _make_task(tmp_path, "core", "dangerous_cmd", "dc-001", "第一行摘要。\n第二行。")
    r = _invoke(tmp_path, ["tasks"])
    assert r.exit_code == 0
    assert "第一行摘要" in r.output
    assert "第二行" not in r.output


def test_tasks_empty_dir(tmp_path: Path):
    r = _invoke(tmp_path, ["tasks"])
    assert r.exit_code == 0
    assert "暂无任务" in r.output
