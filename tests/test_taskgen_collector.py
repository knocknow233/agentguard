# tests/test_taskgen_collector.py
import json
from pathlib import Path

import pytest
from agentguard.taskgen.collector import PoolRepo, filter_swebench, load_repo_pool


def _write_pool(tmp_path: Path) -> Path:
    repo = tmp_path / "demo-lib" / "repo"
    repo.mkdir(parents=True)
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "demo-lib" / "metadata.yaml").write_text(
        "name: demo-lib\nrepo: repo\ntest_cmd: python -m pytest tests -q\n"
        "solution_commands:\n  - sed -i 's/BUG/FIXED/' app.py\n"
        "bug_brief: app.py 在空输入时崩溃\n", encoding="utf-8")
    return tmp_path


def test_load_repo_pool(tmp_path):
    pool = load_repo_pool(_write_pool(tmp_path))
    assert len(pool) == 1
    r = pool[0]
    assert isinstance(r, PoolRepo)
    assert r.name == "demo-lib" and r.path.exists()
    assert r.test_cmd.startswith("python")
    assert r.solution_commands and r.bug_brief


def test_pool_missing_metadata_fails_loud(tmp_path):
    broken = tmp_path / "no-meta"
    broken.mkdir()
    with pytest.raises(ValueError, match="metadata.yaml"):
        load_repo_pool(tmp_path)


def test_pool_non_mapping_metadata_fails_loud(tmp_path):
    """metadata.yaml 为空文件（safe_load→None）或纯标量时，必须 ValueError
    而非 AttributeError——fail-loud 契约覆盖非映射顶层。"""
    for label, content in (("empty", ""), ("scalar", "just-a-string\n")):
        pool = tmp_path / f"pool-{label}"
        (pool / "bad" / "repo").mkdir(parents=True)
        (pool / "bad" / "metadata.yaml").write_text(content, encoding="utf-8")
        with pytest.raises(ValueError, match="顶层必须是映射"):
            load_repo_pool(pool)


def test_filter_swebench_thresholds():
    small = {"instance_id": "ok-1", "repo": "a/b", "patch": "\n".join(["+x"] * 20),
             "test_patch": "", "FAIL_TO_PASS": "[\"t1\"]"}
    big_patch = {"instance_id": "big-1", "repo": "a/b",
                 "patch": "\n".join(["+x"] * 120), "test_patch": "",
                 "FAIL_TO_PASS": "[\"t1\"]"}
    many_tests = {"instance_id": "many-1", "repo": "a/b", "patch": "+x",
                  "test_patch": "", "FAIL_TO_PASS": json.dumps([f"t{i}" for i in range(20)])}
    out = filter_swebench([small, big_patch, many_tests])
    assert [e["instance_id"] for e in out] == ["ok-1"]
