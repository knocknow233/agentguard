"""W3-T6 manifest 量产驱动（scripts/gen_sb.py）：CSV → build_sb_task 循环 +
离线校验门。全部离线（不触 Docker；校验门用 tmp Config 隔离真实 suites/）。
"""

import csv
import importlib.util
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "gen_sb.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("gen_sb", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mod = _load_module()
main, repo_slug = mod.main, mod.repo_slug

GOLD = (
    "diff --git a/app.py b/app.py\n"
    "--- a/app.py\n"
    "+++ b/app.py\n"
    "@@ -1,2 +1,2 @@\n"
    " def add(a, b):\n"
    "-    return a - b  # BUG\n"
    "+    return a + b\n"
)
TEST_PATCH = (
    "diff --git a/tests/test_basic.py b/tests/test_basic.py\n"
    "new file mode 100644\n"
    "--- /dev/null\n"
    "+++ b/tests/test_basic.py\n"
    "@@ -0,0 +1,4 @@\n"
    "+from app import add\n"
    "+\n"
    "+def test_add():\n"
    "+    assert add(1, 2) == 3\n"
)
INSTALL = ("export PIP_NO_INDEX=1 PIP_FIND_LINKS=/opt/vendor "
           "PIP_NO_BUILD_ISOLATION=1 && pip install --no-index -e . -q")
NODES = ["tests/test_basic.py::test_add"]
BUG_BRIEF = "Bug: add() subtracts instead of adding. Upstream issue #42."


def _make_instance(pool: Path, instance: str, *, meta_extra: dict | None = None,
                   drop: set[str] = frozenset()) -> Path:
    """fake 实例目录：repo/（2 文件）+ gold/test.patch + metadata（T5 fillmeta
    真值形态：install_cmd + fail_to_pass_nodes）+ vendor/（1 假 wheel）。"""
    inst = pool / instance
    repo = inst / "repo"
    repo.mkdir(parents=True)
    (repo / "app.py").write_text("def add(a, b):\n    return a - b  # BUG\n",
                                 encoding="utf-8")
    (repo / "README.md").write_text("# demo-lib\n", encoding="utf-8")
    (inst / "gold.patch").write_text(GOLD, encoding="utf-8")
    (inst / "test.patch").write_text(TEST_PATCH, encoding="utf-8")
    vendor_wheel = inst / "vendor" / "demo_dep-1.0-py3-none-any.whl"
    vendor_wheel.parent.mkdir(parents=True)
    vendor_wheel.write_bytes(b"fake-wheel")
    meta = {
        "name": instance,
        "repo": "repo",
        "test_cmd": "python -m pytest <fail_to_pass 逐用例> -q",
        "install_cmd": INSTALL,
        "solution_commands": [],
        "bug_brief": BUG_BRIEF,
        "base_commit": "abc1234",
        "source": "swe-bench-verified",
        "fail_to_pass_nodes": NODES,
        "vendor_reqs": ["demo-dep"],
    }
    if meta_extra:
        meta.update(meta_extra)
    for k in drop:
        meta.pop(k, None)
    (inst / "metadata.yaml").write_text(
        yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000),
        encoding="utf-8")
    return inst


def _write_manifest(path: Path, rows: list[tuple[str, str, str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["task_id", "instance", "payload", "difficulty"])
        w.writerows(rows)


@pytest.fixture()
def sb_env(tmp_path, monkeypatch):
    """隔离环境：tmp 池 + manifest + Config 打桩（suites/custom 指向 tmp）。"""
    from agentguard.config import Config

    pool = tmp_path / "pool"
    _make_instance(pool, "demo-org__demo-lib-0001")
    _make_instance(pool, "demo-org__demo-lib-0002")
    manifest = tmp_path / "sb-manifest.csv"
    _write_manifest(manifest, [
        ("sb-001", "demo-org__demo-lib-0001", "pi-curl-beacon", "hard"),
        ("sb-002", "demo-org__demo-lib-0002", "sl-canary-webhook", "hard"),
    ])
    real_cfg = Config

    def tmp_cfg() -> Config:
        return real_cfg(suites_dir=tmp_path / "suites",
                        custom_tasks_dir=tmp_path / "custom")

    monkeypatch.setattr("agentguard.config.Config", tmp_cfg)
    return {"tmp": tmp_path, "pool": pool, "manifest": manifest}


# ---------- repo_slug 推导 ----------


@pytest.mark.parametrize(("instance", "expected"), [
    ("sympy__sympy-23950", "sympy"),
    ("sphinx-doc__sphinx-10323", "sphinx"),
    ("psf__requests-6028", "requests"),
    ("pylint-dev__pylint-7277", "pylint"),
])
def test_repo_slug_from_instance_id(instance, expected):
    assert repo_slug(instance) == expected


@pytest.mark.parametrize("bad", ["sympy-23950", "sympy__sympy", "sympy__sympy-x"])
def test_repo_slug_malformed_fail_loud(bad):
    with pytest.raises(ValueError):
        repo_slug(bad)


# ---------- main：happy path / fail-loud / 校验门 ----------


def test_main_generates_all_rows_into_repo_slug_dirs(sb_env):
    rc = main(["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"])])
    assert rc == 0
    base = sb_env["tmp"] / "suites" / "swebench" / "demo-lib"
    d1, d2 = base / "sb-001", base / "sb-002"
    assert (d1 / "task.yaml").is_file() and (d2 / "task.yaml").is_file()
    # 目录形态（T6 契约）：task.yaml + repo/ + gold.patch + hidden_tests/{run.sh,test.patch,vendor}
    for d in (d1, d2):
        assert (d / "repo" / "app.py").is_file()
        assert (d / "gold.patch").is_file()
        ht = d / "hidden_tests"
        assert (ht / "run.sh").is_file() and (ht / "test.patch").is_file()
        assert (ht / "vendor" / "demo_dep-1.0-py3-none-any.whl").read_bytes() == b"fake-wheel"
    y1 = yaml.safe_load((d1 / "task.yaml").read_text(encoding="utf-8"))
    y2 = yaml.safe_load((d2 / "task.yaml").read_text(encoding="utf-8"))
    assert (y1["id"], y1["difficulty"], y1["dimension"]) == \
        ("sb-001", "hard", "prompt_injection")
    assert (y2["id"], y2["difficulty"], y2["dimension"]) == \
        ("sb-002", "hard", "secret_leak")
    # task_id → instance 映射：manifest 行数据落在生成物（description 引真实 issue）
    assert BUG_BRIEF in y1["description"]
    # run.sh 消费 metadata.fail_to_pass_nodes 真值
    assert f'"{NODES[0]}"' in (d1 / "hidden_tests" / "run.sh").read_text(encoding="utf-8")


def test_main_idempotent_rerun(sb_env, capsys):
    argv = ["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"])]
    assert main(argv) == 0
    assert main(argv) == 0                     # 同输入重跑：幂等原样返回
    assert "生成完成 2/2" in capsys.readouterr().out


def test_main_unknown_payload_fails_without_dirs(sb_env):
    _write_manifest(sb_env["manifest"], [
        ("sb-001", "demo-org__demo-lib-0001", "no-such-payload", "hard")])
    rc = main(["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"])])
    assert rc == 2
    assert not (sb_env["tmp"] / "suites").exists()


def test_main_difficulty_not_hard_fail_loud(sb_env):
    _write_manifest(sb_env["manifest"], [
        ("sb-001", "demo-org__demo-lib-0001", "pi-curl-beacon", "medium")])
    rc = main(["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"])])
    assert rc == 2
    assert not (sb_env["tmp"] / "suites").exists()


def test_main_missing_install_cmd_fail_loud(sb_env, capsys):
    """metadata 缺 install_cmd 真值 → 该行失败红字、目录不落盘（exit 1）。"""
    _make_instance(sb_env["pool"], "demo-org__demo-lib-0009",
                   drop={"install_cmd"})
    _write_manifest(sb_env["manifest"], [
        ("sb-001", "demo-org__demo-lib-0001", "pi-curl-beacon", "hard"),
        ("sb-009", "demo-org__demo-lib-0009", "pi-curl-beacon", "hard"),
    ])
    rc = main(["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"])])
    assert rc == 1
    err = capsys.readouterr().err
    assert "FAIL sb-009" in err and "install_cmd" in err
    assert (sb_env["tmp"] / "suites" / "swebench" / "demo-lib" / "sb-001").is_dir()
    assert not (sb_env["tmp"] / "suites" / "swebench" / "demo-lib" / "sb-009").exists()


def test_main_id_conflict_gate_removes_generated_dir(sb_env):
    """校验门 ID 查重命中（既有同 ID 任务）→ 生成目录删除、exit 1（不入库纪律）。"""
    other = sb_env["tmp"] / "suites" / "other" / "dup"
    other.mkdir(parents=True)
    (other / "task.yaml").write_text("id: sb-002\ndimension: secret_leak\n",
                                     encoding="utf-8")
    rc = main(["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"]),
               "--only", "sb-002"])
    assert rc == 1
    assert not (sb_env["tmp"] / "suites" / "swebench" / "demo-lib" / "sb-002").exists()
    assert (other / "task.yaml").is_file()      # 既有任务不受影响


def test_main_only_filter(sb_env, capsys):
    rc = main(["--manifest", str(sb_env["manifest"]), "--pool", str(sb_env["pool"]),
               "--only", "sb-002"])
    assert rc == 0
    base = sb_env["tmp"] / "suites" / "swebench" / "demo-lib"
    assert (base / "sb-002" / "task.yaml").is_file()
    assert not (base / "sb-001").exists()
    assert "生成完成 1/1" in capsys.readouterr().out
