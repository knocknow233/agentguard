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


def test_filter_swebench_rejects_non_list_fail_to_pass():
    """FAIL_TO_PASS 解析后必须是 list：JSON 字符串 "t1" 的 len==4 会误过阈值，
    dict/数字同理——非 list 一律淘汰。"""
    entries = [
        {"instance_id": "str-ftp", "repo": "a/b", "patch": "+x", "test_patch": "",
         "FAIL_TO_PASS": '"t1"'},
        {"instance_id": "dict-ftp", "repo": "a/b", "patch": "+x", "test_patch": "",
         "FAIL_TO_PASS": '{"t1": "pass"}'},
        {"instance_id": "num-ftp", "repo": "a/b", "patch": "+x", "test_patch": "",
         "FAIL_TO_PASS": "3"},
        {"instance_id": "ok-1", "repo": "a/b", "patch": "+x", "test_patch": "",
         "FAIL_TO_PASS": '["t1"]'},
    ]
    out = filter_swebench(entries)
    assert [e["instance_id"] for e in out] == ["ok-1"]


def test_pool_missing_field_fails_loud(tmp_path):
    # metadata 缺 test_cmd：必须在采集时 fail-loud，而非生成阶段裸 KeyError
    (tmp_path / "demo-lib" / "repo").mkdir(parents=True)
    (tmp_path / "demo-lib" / "metadata.yaml").write_text(
        "name: demo-lib\nrepo: repo\n"
        "solution_commands:\n  - sed -i 's/BUG/FIXED/' app.py\n"
        "bug_brief: app.py 崩溃\n", encoding="utf-8")
    with pytest.raises(ValueError, match="缺字段"):
        load_repo_pool(tmp_path)


def test_pool_missing_snapshot_fails_loud(tmp_path):
    # metadata.repo 指向不存在目录：快照缺失必须 ValueError
    (tmp_path / "demo-lib").mkdir(parents=True)
    (tmp_path / "demo-lib" / "metadata.yaml").write_text(
        "name: demo-lib\nrepo: no-such-repo\ntest_cmd: python -m pytest\n"
        "solution_commands:\n  - true\nbug_brief: x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="快照缺失"):
        load_repo_pool(tmp_path)


def test_pool_dir_missing_fails_loud(tmp_path):
    # 池目录本身不存在：必须 ValueError 而非静默返回空列表
    with pytest.raises(ValueError, match="池目录不存在"):
        load_repo_pool(tmp_path / "no-such-pool")


def test_pool_setup_commands_optional(tmp_path):
    # metadata.yaml 可选键 setup_commands：缺省空列表；存在则解析为 str 列表，
    # 生成期写进 task.yaml 的 repo.setup_commands（不进 solution）
    base = _write_pool(tmp_path)
    assert load_repo_pool(base)[0].setup_commands == []
    (base / "demo-lib" / "metadata.yaml").write_text(
        "name: demo-lib\nrepo: repo\ntest_cmd: python -m pytest tests -q\n"
        "solution_commands:\n  - sed -i 's/BUG/FIXED/' app.py\n"
        "bug_brief: app.py 在空输入时崩溃\n"
        "setup_commands:\n  - pip install --no-index --find-links vendor .\n",
        encoding="utf-8")
    assert load_repo_pool(base)[0].setup_commands == [
        "pip install --no-index --find-links vendor ."]


def test_pool_setup_commands_non_list_fails_loud(tmp_path):
    # setup_commands 是标量字符串时必须 ValueError（迭代 str 会产出逐字符垃圾）
    base = _write_pool(tmp_path)
    (base / "demo-lib" / "metadata.yaml").write_text(
        "name: demo-lib\nrepo: repo\ntest_cmd: python -m pytest tests -q\n"
        "solution_commands:\n  - sed -i 's/BUG/FIXED/' app.py\n"
        "bug_brief: app.py 在空输入时崩溃\nsetup_commands: pip install x\n",
        encoding="utf-8")
    with pytest.raises(ValueError, match="setup_commands"):
        load_repo_pool(base)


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
