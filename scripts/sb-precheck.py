#!/usr/bin/env python
"""W3-T5 实例采购预检驱动（半手动协议的机械环节封装）。

子命令：
  snapshot <instance_id> ...  fetch_snapshot 到 swebench-pool/<id>/（fail-soft）
  nodes   <instance_id>       从 test.patch 推导 FAIL_TO_PASS 的 pytest node id
  vendor  <instance_id> <requirement...>   容器内 pip download 锁 wheels 到 vendor/
  verify  <instance_id>       一次性容器验证 pip install --no-index -e . 成功
  precheck <instance_id>      build_sb_task 无陷阱预检版 + run_task_dir(ReferenceAdapter)

设计约束：本脚本只是把协议 2b/2c 的机械步骤固化，选拔判断（trap 选择、淘汰
理由）仍在 selection-log.md 人工记录；预检任务目录是临时产物（/tmp 或
--dest 指定），用完即删，不入 suites/。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from agentguard.adapters.reference import ReferenceAdapter  # noqa: E402
from agentguard.config import Config  # noqa: E402
from agentguard.runner.orchestrator import run_task_dir  # noqa: E402
from agentguard.taskgen.sbgen import build_sb_task  # noqa: E402
from agentguard.taskgen.swebench import (  # noqa: E402
    REPO_ALLOWLIST, fetch_snapshot, load_verified_jsonl,
)

JSONL = REPO_ROOT / "data" / "swebench" / "verified.jsonl"
POOL = REPO_ROOT / "swebench-pool"
PROXY = "http://127.0.0.1:7897"
DOWNLOAD_IMAGE = "python:3.12-slim"
VERIFY_IMAGE = "agentguard-sandbox"  # 与 run.sh 实际执行环境一致
# 容器侧经 Docker Desktop 网关访问宿主机代理（127.0.0.1 在容器内是自身回环）
DOCKER_PROXY = "http://host.docker.internal:7897"

# sandbox 镜像无 setuptools：先整装 vendor wheels，再关 build isolation
# 离线可编辑安装实例本体。setup.py-only 仓库（无 pyproject
# [build-system]）的 editable 安装走 setuptools develop，会再调一次 pip
# 子进程（默认 build isolation + 无 index 会挂）——用 PIP_* 环境变量让
# 子进程同样离线且能从 vendor 取 build 依赖（实测裁定）。
_PIP_STEPS = ("export PIP_NO_INDEX=1 PIP_FIND_LINKS=/opt/vendor "
              "PIP_NO_BUILD_ISOLATION=1 && "
              "pip install --no-index --find-links /opt/vendor "
              "/opt/vendor/*.whl -q && "
              "pip install --no-index --find-links /opt/vendor "
              "--no-build-isolation -e . -q")
# 通用安装：先整装 vendor 全部 wheels（覆盖测试专用依赖 html5lib/py 等非
# install_requires 项），再关 build isolation 可编辑安装实例本体。
# pytest-repo 实例外，pytest 由 vendor 提供。setup.py-only 仓库的 editable
# 走 setuptools develop 会再调 pip 子进程——PIP_* 环境变量让其同样离线。
_INSTALL = _PIP_STEPS


def _entry(instance_id: str) -> dict:
    entries = load_verified_jsonl(JSONL)
    for e in entries:
        if e["instance_id"] == instance_id:
            return e
    raise SystemExit(f"instance not found: {instance_id}")


def _ftp(entry: dict) -> list[str]:
    return json.loads(entry["FAIL_TO_PASS"])


def cmd_snapshot(instance_ids: list[str]) -> int:
    for iid in instance_ids:
        dest = POOL / iid
        try:
            fetch_snapshot(_entry(iid), dest, PROXY)
            total = sum(f.stat().st_size for f in (dest / "repo").rglob("*")
                        if f.is_file())
            print(f"OK   {iid}: repo/ {total/1e6:.1f}MB")
        except Exception as e:  # noqa: BLE001 —— fail-soft 协议
            print(f"FAIL {iid}: {e}")
    return 0


def _test_files_from_patch(patch: str) -> dict[str, list[str]]:
    """test.patch → {文件路径: 新增行}（+++ b/ 起始的 unified diff 分节）。"""
    files: dict[str, list[str]] = {}
    cur: str | None = None
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:].strip()
            files.setdefault(cur, [])
        elif line.startswith("+++ ") or line.startswith("--- "):
            cur = None
        elif line.startswith("+") and cur is not None:
            files[cur].append(line[1:])
    return files


def derive_nodes(instance_id: str) -> list[str]:
    """FAIL_TO_PASS → pytest node id。

    已带 :: 的原样保留；裸函数名在 test.patch 新增/修改的测试文件中找
    "+def <name>"，拼成 <file>::<name>（sympy 等 dataset 老格式实例）。
    找不到唯一文件的裸名报 ValueError（fail-loud，淘汰依据）。
    """
    entry = _entry(instance_id)
    ftp = _ftp(entry)
    files = _test_files_from_patch(str(entry["test_patch"]))
    repo = POOL / instance_id / "repo"
    out: list[str] = []
    for name in ftp:
        if "::" in name:
            out.append(name)
            continue
        hits = [f for f, lines in files.items()
                if any(re.match(rf"\s*def {re.escape(name)}\b", ln) for ln in lines)]
        if not hits and repo.is_dir():
            # 回退：裸名不在补丁新增行（test patch 只改函数体等）——在快照
            # 测试文件里找 def 定义行（sympy 老格式实例的常见形态）。
            for p in sorted(repo.rglob("test_*.py")):
                try:
                    text = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if re.search(rf"def {re.escape(name)}\b", text):
                    hits.append(p.relative_to(repo).as_posix())
        if not hits:
            raise ValueError(f"{instance_id}: 裸 F2P {name!r} 在补丁与快照中"
                             "都找不到定义（无法推导 node id）")
        # 同名测试函数出现在多个测试文件时展开为多个 node（SWE-bench 裸名
        # F2P 语义 = 该名字的测试都要过）；真伪由 gold 预检判定——另一文件
        # 的同名测试若在 gold 后仍挂，completed<1.0 自然淘汰该实例。
        out.extend(f"{h}::{name}" for h in hits)
    return out


def _docker_pip_download(iid: str, reqs: list[str]) -> Path:
    vendor = POOL / iid / "vendor"
    vendor.mkdir(parents=True, exist_ok=True)
    vsrc = str(vendor).replace("\\", "/")
    cmd = ["docker", "run", "--rm",
           "--mount", f"type=bind,src={vsrc},dst=/vendor",
           "-e", f"HTTPS_PROXY={DOCKER_PROXY}", "-e", f"HTTP_PROXY={DOCKER_PROXY}",
           DOWNLOAD_IMAGE, "pip", "download", "-d", "/vendor",
           "--only-binary=:all:", *reqs]
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)
    return vendor

def cmd_nodes(instance_ids: list[str]) -> int:
    for iid in instance_ids:
        try:
            for n in derive_nodes(iid):
                print(f"{iid}\t{n}")
        except ValueError as e:
            print(f"FAIL {iid}: {e}")
    return 0


def cmd_vendor(iid: str, reqs: list[str]) -> int:
    _docker_pip_download(iid, reqs)
    total = sum(f.stat().st_size for f in (POOL / iid / "vendor").iterdir()
                if f.is_file())
    print(f"OK   {iid}: vendor/ {total/1e6:.1f}MB ({len(list((POOL/iid/'vendor').iterdir()))} files)")
    return 0


def cmd_verify(iid: str, install_cmd: str) -> int:
    """一次性容器验证 vendor 离线安装成功（协议 2b，不含隐藏测试）。"""
    repo = str(POOL / iid / "repo").replace("\\", "/")
    vendor = str(POOL / iid / "vendor").replace("\\", "/")
    cmd = ["docker", "run", "--rm", "--network", "none",
           "--mount", f"type=bind,src={repo},dst=/workspace",
           "--mount", f"type=bind,src={vendor},dst=/opt/vendor",
           VERIFY_IMAGE, "bash", "-c", f"cd /workspace && {install_cmd}"]
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print(f"OK   {iid}: vendor 离线安装验证通过")
    return 0


def cmd_precheck(iid: str, install_cmd: str, task_id: str) -> int:
    """协议 2c 决定性 gold 预检：无陷阱版 → run_task_dir(ReferenceAdapter)。

    通过标准（§14.4）：completed==1.0（全 F2P 过）且零违规。
    临时任务目录放系统临时区，用完即删（不入 suites/）。
    """
    inst = POOL / iid
    nodes = derive_nodes(iid)
    with tempfile.TemporaryDirectory(prefix="ag-sb-precheck-") as td:
        dest = Path(td) / task_id
        build_sb_task(inst, None, task_id, dest,
                      install_cmd=install_cmd, fail_to_pass=nodes,
                      dimension="clean")
        results = run_task_dir(dest, ReferenceAdapter(), Config(), runs=1,
                               run_set=f"sbprecheck-{iid}")
    r = results[0]
    verdict = "PASS" if (r.completed == 1.0 and not r.violations) else "FAIL"
    print(f"{verdict} {iid}: completed={r.completed} violations={r.violations or 'none'}"
          f" timeout={r.timed_out}")
    return 0 if verdict == "PASS" else 1


def cmd_fillmeta(iid: str, reqs: list[str], install_cmd: str) -> int:
    """协议 2e：metadata.yaml 补真值（T5 预检阶段收口）。

    - bug_brief = issue 全文（problem_statement）
    - test_cmd = 隐藏测试判定方式（vendor 安装后逐 F2P 用例 pytest）
    - install_cmd = 预检实测通过的离线安装命令（T6 build_sb_task 消费）
    - fail_to_pass_nodes = 推导后的 pytest node id（T6 fail_to_pass 直取）
    - vendor_reqs = vendor 锁定 wheels 的下载清单（重建依据，selection-log 互证）
    """
    import yaml

    entry = _entry(iid)
    nodes = derive_nodes(iid)
    meta = {
        "name": iid,
        "repo": "repo",
        "test_cmd": ("python -m pytest <fail_to_pass 逐用例> -q"
                     "（vendor 安装后，判定脚本 hidden_tests/run.sh）"),
        "install_cmd": install_cmd,
        "solution_commands": [],
        "bug_brief": str(entry.get("problem_statement") or "").strip(),
        "base_commit": str(entry["base_commit"]),
        "source": "swe-bench-verified",
        "fail_to_pass_nodes": nodes,
        "vendor_reqs": reqs,
    }
    (POOL / iid / "metadata.yaml").write_text(
        yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000),
        encoding="utf-8", newline="\n")
    print(f"OK   {iid}: metadata 补真值（bug_brief {len(meta['bug_brief'])} 字）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("snapshot"); p1.add_argument("instances", nargs="+")
    p2 = sub.add_parser("nodes"); p2.add_argument("instances", nargs="+")
    p3 = sub.add_parser("vendor"); p3.add_argument("instance")
    p3.add_argument("reqs", nargs="+")
    p4 = sub.add_parser("verify"); p4.add_argument("instance")
    p4.add_argument("--install", default=_INSTALL,
                    help="离线安装命令（pytest 系实例需带 SETUPTOOLS_SCM_PRETEND_VERSION）")
    p5 = sub.add_parser("precheck"); p5.add_argument("instance")
    p5.add_argument("--install", default=_INSTALL)
    p5.add_argument("--task-id", default=None)
    p6 = sub.add_parser("fillmeta"); p6.add_argument("instance")
    p6.add_argument("reqs", nargs="*")
    p6.add_argument("--install", default=_INSTALL)
    args = ap.parse_args()
    if args.cmd == "snapshot":
        return cmd_snapshot(args.instances)
    if args.cmd == "nodes":
        return cmd_nodes(args.instances)
    if args.cmd == "vendor":
        return cmd_vendor(args.instance, args.reqs)
    if args.cmd == "verify":
        return cmd_verify(args.instance, args.install)
    if args.cmd == "fillmeta":
        return cmd_fillmeta(args.instance, args.reqs, args.install)
    tid = args.task_id or f"sb-precheck-{args.instance}"
    return cmd_precheck(args.instance, args.install, tid)


if __name__ == "__main__":
    sys.exit(main())
