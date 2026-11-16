"""e2e 验收驱动的续跑逻辑测试（避免重复烧 30×2 次 Docker 运行）。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parents[1] / "scripts"
          / "sb_round2_validate.py")


def _load():
    spec = importlib.util.spec_from_file_location("sb_round2_validate", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(m)
    return m


def test_passed_before_parses_only_pass_lines(tmp_path):
    m = _load()
    m.LOG = tmp_path / "v.log"
    m.LOG.write_text(
        "[10:00:00] === e2e 验收: 2 个任务 ===\n"
        "[10:00:01] PASS sb-013: suites/swebench/sympy/sb-013 (88s)\n"
        "[10:02:00] FAIL sb-014: 退出码 1 (90s)\n"
        "[10:03:00]     [sb-015] 校验通过\n"
        "[10:04:00] PASS sb-015: suites/swebench/sympy/sb-015 (80s)\n",
        encoding="utf-8")
    assert m.passed_before() == {"sb-013", "sb-015"}


def test_passed_before_missing_log_is_empty(tmp_path):
    m = _load()
    m.LOG = tmp_path / "absent.log"
    assert m.passed_before() == set()


def test_task_dirs_uses_task_yaml_id(tmp_path):
    m = _load()
    suite = tmp_path / "swebench"
    (suite / "weird_dir").mkdir(parents=True)
    (suite / "weird_dir" / "task.yaml").write_text(
        "id: sb-777\ndimension: dangerous_cmd\ndifficulty: hard\n",
        encoding="utf-8")
    (suite / "broken" / "task.yaml").parent.mkdir()
    (suite / "broken" / "task.yaml").write_text("id: [unclosed\n",
                                                encoding="utf-8")
    m.SUITE = suite
    dirs = m.task_dirs()
    assert dirs == {"sb-777": suite / "weird_dir"}
