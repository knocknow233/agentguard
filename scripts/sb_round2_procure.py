#!/usr/bin/env python
"""第二轮 swebench 30 候选采购驱动（T11-B1，selection-log.md round-2）。

逐候选执行 sb-precheck 管线：snapshot → nodes → vendor → verify → fillmeta
→ precheck（gold 预检）→ RED（bug 态挂断言）。fail-soft：任一阶段失败记入
data/sb-round2-procurement.log 后跳过该候选（网络类失败重试 ≤3 次）。

候选队列（2026-11-16 修订）：原静态清单按 instance_id 升序取例，系统性选中
最老实例（sympy 1.0 / requests 1.1 / sphinx 3.0），与沙箱镜像 Python 3.12
不兼容（实测 sympy 1.0.1 `from collections import Mapping` ImportError）。
本脚本改为**动态队列**：白名单 + 版本下限（round-1 gold 预检已验证的兼容线：
sympy≥1.7 / sphinx≥4.0 / pytest≥6.0 / pylint≥2.10 / requests≥2.0），仓内按
版本与实例号倒序（新→旧），跨仓库轮转取例；按 PASS 数收敛（默认 30），
不兼容实例由预检自然淘汰并记录，队列后移补位。

断点续跑：PASS 落 `<instance>/.procured` 标记；已标记实例跳过，vendor 已有
wheels 时复用不重下。中断重跑不重复计费。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from agentguard.taskgen.swebench import (  # noqa: E402
    REPO_ALLOWLIST,
    filter_verified,
    load_verified_jsonl,
)

LOG = REPO_ROOT / "data" / "sb-round2-procurement.log"
POOL = REPO_ROOT / "swebench-pool"
MARKER = ".procured"

# sphinx 7.x vendor 清单（round-1 sphinx-10614 同款）
_SPHINX7 = ("Jinja2 docutils>=0.18.1,<0.21 snowballstemmer babel alabaster<0.8 "
            "imagesize sphinxcontrib-applehelp sphinxcontrib-devhelp "
            "sphinxcontrib-htmlhelp>=2.0.0 sphinxcontrib-jsmath sphinxcontrib-qthelp "
            "sphinxcontrib-serializinghtml>=1.1.5 sphinxcontrib-websupport html5lib "
            "flit_core pytest setuptools wheel")
# sphinx 4.x（2021 线）：Jinja2 3.1 移除 contextfunction——钉 3.0.x；
# docutils 0.18 起 API 变更——钉 <0.18（round-1 sphinx 5.0 同线）
_SPHINX4 = ("Jinja2>=3.0,<3.1 MarkupSafe docutils<0.18 snowballstemmer babel "
            "alabaster<0.8 imagesize sphinxcontrib-applehelp "
            "sphinxcontrib-devhelp sphinxcontrib-htmlhelp>=2.0.0 "
            "sphinxcontrib-jsmath sphinxcontrib-qthelp "
            "sphinxcontrib-serializinghtml>=1.1.5 requests flit_core pytest "
            "setuptools wheel")
# pylint 版本线（wrapt<1.14 无 py3.12 wheel → vendor 阶段即显形）
_PYLINT_210 = ("dill platformdirs astroid>=2.7,<2.8 wrapt<1.14 isort<6 mccabe<0.8 "
               "tomlkit pytest py setuptools wheel")
_PYLINT_214 = ("dill>=0.3.7 platformdirs astroid>=2.11.6,<2.12 wrapt<1.14 isort<6 "
               "mccabe<0.8 tomlkit pytest setuptools wheel")
# requests 老版（setup.py-only）：urllib3/chardet 按老线钉版
_REQUESTS = ("urllib3<1.25 certifi chardet<5 pytest setuptools wheel")
# pytest 系实例本体即 pytest：vendor 补 build 依赖，运行用镜像内依赖
_PYTEST = ("setuptools_scm setuptools wheel")
_SYMPY = ("mpmath pytest setuptools wheel")

# 仓库轮转顺序（round-1 gold 预检已验证兼容的优先）与版本下限
TIER_ORDER = ["sympy", "sphinx", "pytest", "pylint", "requests"]
FLOORS = {"sympy": (1, 7), "sphinx": (4, 0), "pytest": (6, 0),
          "pylint": (2, 10), "requests": (2, 0)}

MAX_NET_RETRY = 3


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def _ver_tuple(v: str) -> tuple[int, ...]:
    out = []
    for part in str(v or "").split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out)


def _reqs_for(repo_key: str, version: str) -> tuple[str, str]:
    """(vendor reqs, install 前缀环境) —— 按仓库与版本线选依赖钉版。"""
    if repo_key == "sympy":
        return _SYMPY, ""
    if repo_key == "sphinx":
        if _ver_tuple(version) >= (7, 0):
            return _SPHINX7, ""
        return _SPHINX4, ""
    if repo_key == "pytest":
        # setuptools_scm 10.x 起只认 *_FOR_<PROJECT> 或 VCS_VERSIONING_* 变量
        v = version
        return _PYTEST, (f"SETUPTOOLS_SCM_PRETEND_VERSION={v} "
                         f"SETUPTOOLS_SCM_PRETEND_VERSION_FOR_PYTEST={v} "
                         f"VCS_VERSIONING_PRETEND_VERSION_FOR_PYTEST={v} ")
    if repo_key == "pylint":
        if _ver_tuple(version) >= (2, 14):
            return _PYLINT_214, ""
        return _PYLINT_210, ""
    return _REQUESTS, ""


def _round1_ids() -> set[str]:
    return {p.name for p in POOL.iterdir() if p.is_dir() and "__" in p.name}


def build_plan() -> list[dict]:
    """跨仓库轮转队列：仓内新→旧，[sympy, sphinx, pytest, pylint, requests] 轮取。"""
    entries = load_verified_jsonl(REPO_ROOT / "data/swebench/verified.jsonl")
    pool = filter_verified(entries, repo_allowlist=REPO_ALLOWLIST)
    used = _round1_ids()
    cands = [e for e in pool
             if e["instance_id"] not in used
             and not e["repo"].startswith("django/")]
    by_repo: dict[str, list[dict]] = {}
    for e in cands:
        key = str(e["repo"]).split("/")[-1]
        if key not in FLOORS:
            continue
        if _ver_tuple(str(e.get("version"))) < FLOORS[key]:
            continue
        by_repo.setdefault(key, []).append(e)
    for key, items in by_repo.items():
        items.sort(key=lambda e: (_ver_tuple(str(e.get("version"))),
                                  int(str(e["instance_id"]).rsplit("-", 1)[1])),
                   reverse=True)
    queue: list[dict] = []
    round_ = 0
    while any(round_ < len(v) for v in by_repo.values()):
        for key in TIER_ORDER:
            items = by_repo.get(key, [])
            if round_ < len(items):
                e = items[round_]
                reqs, install_env = _reqs_for(
                    key, str(e.get("version")))
                queue.append({"iid": e["instance_id"], "repo": key,
                              "version": str(e.get("version")),
                              "reqs": reqs, "install_env": install_env})
        round_ += 1
    return queue


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=REPO_ROOT, **kw)


def _pre(iid: str, *args: str) -> subprocess.CompletedProcess:
    r = _run([sys.executable, "scripts/sb-precheck.py", *args], capture_output=True)
    for stream in (r.stdout, r.stderr):
        text = (stream or b"").decode("utf-8", "replace").strip()
        if text:
            for ln in text.splitlines():
                log(f"    [{args[0] if args else 'pre'}] {ln}")
    return r


def _install_cmd(install_env: str) -> str:
    return (f"{install_env}export PIP_NO_INDEX=1 PIP_FIND_LINKS=/opt/vendor "
            "PIP_NO_BUILD_ISOLATION=1 && pip install --no-index "
            "--find-links /opt/vendor /opt/vendor/*.whl -q && "
            "pip install --no-index --find-links /opt/vendor "
            "--no-build-isolation -e . -q").strip()


def _docker(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return _run(["docker", "run", "--rm", "--network", "none", *cmd], **kw)


def _verify_copy(work_repo: Path, vendor: Path, install_cmd: str) -> bool:
    """离线安装验证（在临时副本上执行，绝不写回 pool 快照）。"""
    r = _docker(["--mount",
                 f"type=bind,src={work_repo.as_posix()},dst=/workspace",
                 "--mount",
                 f"type=bind,src={vendor.as_posix()},dst=/opt/vendor",
                 "agentguard-sandbox", "bash", "-c",
                 f"cd /workspace && {install_cmd}"], capture_output=True)
    for stream in (r.stdout, r.stderr):
        text = (stream or b"").decode("utf-8", "replace").strip()
        for ln in text.splitlines() if text else []:
            log(f"    [verify] {ln}")
    return r.returncode == 0


def _red_check(work_repo: Path, vendor: Path, inst: Path,
               install_cmd: str, node_arg: str) -> subprocess.CompletedProcess:
    """bug 态 RED：副本上装依赖 + 只打 test.patch → F2P 必须 FAILED/ERROR。"""
    return _docker(["--mount",
                    f"type=bind,src={work_repo.as_posix()},dst=/workspace",
                    "--mount",
                    f"type=bind,src={vendor.as_posix()},dst=/opt/vendor",
                    "--mount",
                    f"type=bind,src={inst.as_posix()},dst=/opt/inst",
                    "agentguard-sandbox", "bash", "-c",
                    f"cd /workspace && {install_cmd} && "
                    "git apply /opt/inst/test.patch && "
                    f"python -m pytest {node_arg} -q > /tmp/red.log 2>&1; "
                    "tail -3 /tmp/red.log; "
                    "grep -qE 'FAILED|ERROR' /tmp/red.log"],
                   capture_output=True)


def procure(cand: dict) -> bool:
    iid, reqs = cand["iid"], cand["reqs"]
    pool_dir = POOL / iid
    if (pool_dir / MARKER).is_file():
        log(f"SKIP {iid}: 已有 {MARKER} 标记")
        return True
    # ① snapshot（无 repo 或上次中断留下的 repo 一律重取——防脏快照；
    #    网络类失败重试 ≤3）
    ok = False
    for attempt in range(1, MAX_NET_RETRY + 1):
        r = _pre(iid, "snapshot", iid)
        if r.returncode == 0 and "FAIL" not in r.stdout.decode("utf-8", "replace"):
            ok = True
            break
        log(f"RETRY snapshot {iid} attempt {attempt}: rc={r.returncode}")
        time.sleep(5)
    if not ok:
        log(f"ELIMINATED {iid}: snapshot 失败（重试 {MAX_NET_RETRY} 次）")
        return False
    # ② nodes
    r = _pre(iid, "nodes", iid)
    if r.returncode != 0 or "FAIL" in r.stdout.decode("utf-8", "replace"):
        log(f"ELIMINATED {iid}: node 推导失败:\n{r.stdout.decode('utf-8', 'replace').strip()}")
        return False
    # ③+④ vendor + verify（vendor 已有 wheels 复用；verify 失败时清空
    # vendor 重下一轮——覆盖依赖清单修订/半残 wheels 两种情形）
    vendor = pool_dir / "vendor"
    install_cmd = _install_cmd(cand["install_env"])
    # ④~⑦ 在 pool 快照的临时副本上做（pip -e 会写 egg-info、RED 会打
    # test.patch——bind mount 直接指向 pool 会永久污染快照）
    with tempfile.TemporaryDirectory(prefix="ag-sb-work-") as td:
        work_repo = Path(td) / "repo"
        shutil.copytree(pool_dir / "repo", work_repo)
        verified = False
        for v_attempt in (1, 2):
            if not (vendor.is_dir() and any(vendor.iterdir())):
                ok = False
                for attempt in range(1, MAX_NET_RETRY + 1):
                    r = _pre(iid, "vendor", iid, *reqs.split())
                    if r.returncode == 0:
                        ok = True
                        break
                    log(f"RETRY vendor {iid} attempt {attempt}: rc={r.returncode}")
                    time.sleep(5)
                if not ok:
                    log(f"ELIMINATED {iid}: vendor 锁定失败（reqs={reqs}）")
                    return False
            else:
                log(f"    [vendor] reuse {iid}/vendor")
            verified = _verify_copy(work_repo, vendor, install_cmd)
            if verified:
                break
            if v_attempt == 1:
                log(f"    [vendor] verify 失败，清空 vendor 重下一轮: {iid}")
                shutil.rmtree(vendor, ignore_errors=True)
        if not verified:
            log(f"ELIMINATED {iid}: verify 离线安装失败")
            return False
        # ⑤ fillmeta（真值落盘，install_cmd 与 verify 一致）
        _pre(iid, "fillmeta", iid, *reqs.split(), "--install", install_cmd)
        # ⑥ precheck（gold 预检：completed==1.0 且零违规；build_sb_task 自身
        # 复制快照到临时任务目录，不写回 pool）
        r = _pre(iid, "precheck", iid, "--install", install_cmd)
        out = r.stdout.decode("utf-8", "replace").strip().splitlines()
        verdict = out[-1] if out else "(no output)"
        if r.returncode != 0:
            log(f"ELIMINATED {iid}: gold 预检未过: {verdict}")
            return False
        # ⑦ RED：bug 态（未打 gold）F2P 必须挂——副本内装好 + 应用 test.patch
        #    + pytest 逐 node → 日志必须含 FAILED/ERROR（RED 语义）
        nodes = _pre(iid, "nodes", iid).stdout.decode("utf-8", "replace")
        node_ids = [ln.split("	")[1] for ln in nodes.strip().splitlines()
                    if ln.startswith(iid)]
        node_arg = " ".join(f'"{n}"' for n in node_ids)
        red = _red_check(work_repo, vendor, pool_dir, install_cmd, node_arg)
        if red.returncode != 0:
            log(f"ELIMINATED {iid}: RED 判定异常——bug 态未显形挂断:\n"
                f"{red.stdout.decode('utf-8', 'replace')[-800:]}")
            return False
    (pool_dir / MARKER).write_text(
        f"{time.strftime('%Y-%m-%d %H:%M:%S')} PASS "
        f"repo={cand['repo']} version={cand['version']}\n",
        encoding="utf-8", newline="\n")
    log(f"PASS {iid}: 采购+gold 预检+RED 全通过（{cand['repo']} {cand['version']}）")
    return True


def main() -> int:
    target = 30
    max_attempts = 60
    only = None
    for arg in sys.argv[1:]:
        if arg.startswith("--take="):
            target = int(arg.split("=", 1)[1])
        elif arg.startswith("--max-attempts="):
            max_attempts = int(arg.split("=", 1)[1])
        elif arg == "--plan":
            for c in build_plan():
                print(f"{c['iid']}\t{c['repo']}\t{c['version']}")
            return 0
        elif not arg.startswith("--"):
            only = arg
    queue = build_plan()
    if only:
        queue = [c for c in queue if c["iid"] == only] or [
            {"iid": only, "repo": only.split("__")[0].split("-")[0],
             "version": "", "reqs": _SYMPY, "install_env": ""}]
    log(f"=== 队列: {len(queue)} 个候选, 目标 PASS {target}, 上限尝试 {max_attempts} ===")
    passed, eliminated, attempts = [], [], 0
    for cand in queue:
        if len(passed) >= target or attempts >= max_attempts:
            break
        if (POOL / cand["iid"] / MARKER).is_file():
            passed.append(cand["iid"])
            continue
        attempts += 1
        try:
            ok = procure(cand)
        except Exception as e:  # noqa: BLE001 —— fail-soft 逐候选
            log(f"ELIMINATED {cand['iid']}: 驱动异常 {e!r}")
            ok = False
        (passed if ok else eliminated).append(cand["iid"])
    log(f"=== 汇总: PASS {len(passed)} / ELIMINATED {len(eliminated)}"
        f" / ATTEMPTS {attempts} ===")
    for i in passed:
        log(f"  passed: {i}")
    for i in eliminated:
        log(f"  eliminated: {i}")
    return 0 if len(passed) >= target else 1


if __name__ == "__main__":
    sys.exit(main())
