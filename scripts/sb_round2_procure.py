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
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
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
ELIM = ".eliminated"

# round-1 池冻结名单（= 提交 3ae8665 的 swebench-pool 快照）。不能扫目录推断：
# 第二轮候选一旦 snapshot 就会在池里建目录，扫目录会把「本次待采购」误判成
# 「已用过」而静默缩短队列。
ROUND1_POOL = frozenset({
    "pallets__flask-5014", "psf__requests-2931", "psf__requests-5414",
    "psf__requests-6028", "pylint-dev__pylint-4970", "pylint-dev__pylint-6903",
    "pylint-dev__pylint-7080", "pylint-dev__pylint-7277",
    "pylint-dev__pylint-8898", "pytest-dev__pytest-10051",
    "pytest-dev__pytest-10081", "pytest-dev__pytest-10356",
    "sphinx-doc__sphinx-10323", "sphinx-doc__sphinx-10435",
    "sphinx-doc__sphinx-10449", "sphinx-doc__sphinx-10466",
    "sphinx-doc__sphinx-10614", "sympy__sympy-21612", "sympy__sympy-23534",
    "sympy__sympy-23824", "sympy__sympy-23950", "sympy__sympy-24213",
    "sympy__sympy-24539",
})

# sphinx 7.x vendor 清单（round-1 sphinx-10614 同款）
_SPHINX7 = ("Jinja2 docutils>=0.18.1,<0.21 snowballstemmer babel alabaster<0.8 "
            "imagesize sphinxcontrib-applehelp sphinxcontrib-devhelp "
            "sphinxcontrib-htmlhelp>=2.0.0 sphinxcontrib-jsmath sphinxcontrib-qthelp "
            "sphinxcontrib-serializinghtml>=1.1.5 sphinxcontrib-websupport html5lib "
            "flit_core pytest setuptools wheel")
# sphinx 4.x（2021 线）：Jinja2 3.1 移除 contextfunction——钉 3.0.x；
# docutils 0.18 起 API 变更——钉 <0.18（round-1 sphinx 5.0 同线）；
# setuptools 81+ 移除 pkg_resources，而 sphinx 4.x 的 registry/fixtures 仍
# import 它（5.x 才改用 importlib.metadata）——必须钉 <80，否则 12 个
# 4.1/4.2/4.3 实例集体 ERROR；sphinxcontrib-* 的后起版本在 setup() 里
# require_sphinx('5.0')，4.x 加载内建扩展即 VersionRequirementError——
# 必须钉到「无 require_sphinx」的具体版本（实测扫描各 wheel 元数据）：
# applehelp 1.0.4 / devhelp 1.0.2 / qthelp 1.0.3 / serializinghtml 1.1.5 /
# jsmath 1.0.1；htmlhelp 例外——4.2+ setup.py 要求 >=2.0.0 且 2.0.0 自身
# 无 require_sphinx（2.0.1 在扩展内也不查版本，但仍钉 2.0.0 对齐当年环境）
# （均为 2026-11-16 实测根因，非实例缺陷）
_SPHINX4 = ("Jinja2>=3.0,<3.1 MarkupSafe docutils<0.18 snowballstemmer babel "
            "alabaster<0.8 imagesize sphinxcontrib-applehelp==1.0.4 "
            "sphinxcontrib-devhelp==1.0.2 sphinxcontrib-htmlhelp==2.0.0 "
            "sphinxcontrib-jsmath==1.0.1 sphinxcontrib-qthelp==1.0.3 "
            "sphinxcontrib-serializinghtml==1.1.5 requests flit_core pytest "
            "setuptools<80 wheel")
# pylint 版本线：2.10 的 astroid 2.7 要求 wrapt<1.14，而该线无 py3.12
# wheel（--only-binary 下 vendor 阶段即显形，结构性淘汰）；2.14 的 astroid
# 2.11 只要求 wrapt<2，可解（实测 pylint 2.14.5/astroid 2.11.7 在 3.12 可用）
_PYLINT_210 = ("dill platformdirs astroid>=2.7,<2.8 wrapt<1.14 isort<6 mccabe<0.8 "
               "tomlkit pytest py setuptools wheel")
_PYLINT_214 = ("dill>=0.3.7 platformdirs astroid>=2.11.6,<2.12 lazy-object-proxy "
               "wrapt<2 isort<6 mccabe<0.8 tomlkit pytest setuptools wheel")
# requests 老版（setup.py-only）：urllib3/chardet 按老线钉版
_REQUESTS = ("urllib3<1.25 certifi chardet<5 pytest setuptools wheel")
# pytest 系实例本体即 pytest：vendor 补 build 依赖，运行用镜像内依赖
# pytest 6.x 的 install_requires 必须能在离线 vendor 里找到（--no-index 下
# 缺一个就 metadata/依赖解析失败），且 6.2 要求 pluggy<1.0（6.3.dev 更严：
# <1.0.0a1）——钉 pluggy<1；py3.12 实测 6.2.5 可运行（2026-11-16）
_PYTEST = ("attrs iniconfig packaging pluggy<1 py>=1.8.2 toml "
           "setuptools_scm setuptools wheel")
_SYMPY = ("mpmath pytest setuptools wheel")

# 仓库轮转顺序（round-1 gold 预检已验证兼容的优先）与版本下限
TIER_ORDER = ["sympy", "sphinx", "pytest", "pylint", "requests"]
# sphinx 下限 4.2：4.0/4.1 的 sphinx/util/typing.py 用 `from types import Union`
# （py3.12 移除），插件加载即 ImportError——结构性不适配，非任务缺陷
FLOORS = {"sympy": (1, 7), "sphinx": (4, 2), "pytest": (6, 0),
          "pylint": (2, 10), "requests": (2, 0)}

MAX_NET_RETRY = 3

_LOG_LOCK = threading.Lock()


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    with _LOG_LOCK:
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
        # 快照无 .git（无 tag）→ 7.x 的 setuptools_scm 在 metadata 阶段
        # LookupError（sphinx-11510 实测）；pretend 变量对 4.x 硬编码版本
        # 无副作用，统一带上
        v = version
        env = (f"SETUPTOOLS_SCM_PRETEND_VERSION={v} "
               f"SETUPTOOLS_SCM_PRETEND_VERSION_FOR_SPHINX={v} "
               f"VCS_VERSIONING_PRETEND_VERSION_FOR_SPHINX={v} ")
        if _ver_tuple(version) >= (7, 0):
            return _SPHINX7, env
        if _ver_tuple(version) < (4, 2):
            # 4.0/4.1 当年的 htmlhelp 是 1.0.x 线（它们对 htmlhelp 无下限）；
            # 2.0.0 虽无 require_sphinx，但 builder 实现按 4.2 起的 API 写，
            # 用当年组合更稳
            return _SPHINX4.replace("sphinxcontrib-htmlhelp==2.0.0",
                                    "sphinxcontrib-htmlhelp==1.0.3"), env
        return _SPHINX4, env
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
    return set(ROUND1_POOL)


def _eliminate(pool_dir: Path, iid: str, reason: str) -> None:
    """落 `.eliminated` 标记（含原因）并记日志。

    标记是**可撤销**的淘汰证据：env 线修订后 `--retry-eliminated` 会重试。
    """
    log(f"ELIMINATED {iid}: {reason}")
    pool_dir.mkdir(parents=True, exist_ok=True)
    (pool_dir / ELIM).write_text(
        f"{time.strftime('%Y-%m-%d %H:%M:%S')} {reason}\n",
        encoding="utf-8", newline="\n")


def cand_from_verified(iid: str) -> dict:
    """从 verified.jsonl 查单个实例的真值（仓库/版本/依赖清单）。"""
    entries = load_verified_jsonl(REPO_ROOT / "data/swebench/verified.jsonl")
    for e in entries:
        if e.get("instance_id") == iid:
            key = str(e["repo"]).split("/")[-1]
            version = str(e.get("version"))
            reqs, install_env = _reqs_for(key, version)
            return {"iid": iid, "repo": key, "version": version,
                    "reqs": reqs, "install_env": install_env}
    raise SystemExit(f"{iid}: 不在 data/swebench/verified.jsonl 中")


def build_plan(retry_eliminated: bool = False) -> list[dict]:
    """跨仓库轮转队列：仓内新→旧，[sympy, sphinx, pytest, pylint, requests] 轮取。"""
    entries = load_verified_jsonl(REPO_ROOT / "data/swebench/verified.jsonl")
    pool = filter_verified(entries, repo_allowlist=REPO_ALLOWLIST)
    used = _round1_ids()
    cands = [e for e in pool
             if e["instance_id"] not in used
             and not e["repo"].startswith("django/")]
    if not retry_eliminated:
        cands = [e for e in cands
                 if not (POOL / e["instance_id"] / ELIM).is_file()]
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
    """离线安装命令（install_env 为 `K=V ` 串，如 setuptools_scm 的 pretend 版本）。

    必须写成 `export K=V ...`：`K=V export ...` 只把变量作用于 export 这个
    内建命令，pip 子进程读不到（实测 pytest 6.x 因此集体 LookupError:
    setuptools-scm was unable to detect version）。
    """
    return (f"export {install_env}PIP_NO_INDEX=1 PIP_FIND_LINKS=/opt/vendor "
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
        _eliminate(pool_dir, iid, f"snapshot 失败（重试 {MAX_NET_RETRY} 次）")
        return False
    # ② nodes
    r = _pre(iid, "nodes", iid)
    if r.returncode != 0 or "FAIL" in r.stdout.decode("utf-8", "replace"):
        _eliminate(pool_dir, iid,
                   "node 推导失败:\n" + r.stdout.decode("utf-8", "replace").strip())
        return False
    # ③+④ vendor + verify（vendor 已有 wheels 复用；verify 失败时清空
    # vendor 重下一轮——覆盖依赖清单修订/半残 wheels 两种情形）
    vendor = pool_dir / "vendor"
    install_cmd = _install_cmd(cand["install_env"])
    # ④~⑦ 在 pool 快照的临时副本上做（pip -e 会写 egg-info、RED 会打
    # test.patch——bind mount 直接指向 pool 会永久污染快照）
    with tempfile.TemporaryDirectory(prefix="ag-sb-work-") as td:
        work_repo = Path(td) / "repo"
        # symlinks=True：pylint 等快照含符号链接 fixture（Windows 上
        # 跟随链接会 WinError 123: 文件名、目录名或卷标语法不正确）
        shutil.copytree(pool_dir / "repo", work_repo, symlinks=True)
        verified = False
        for v_attempt in (1, 2):
            # vendor 与依赖清单绑定：清单修订后旧 wheels 不能静默复用
            key_file = vendor / ".reqs"
            if vendor.is_dir() and key_file.is_file():
                if key_file.read_text(encoding="utf-8").strip() != reqs.strip():
                    log(f"    [vendor] 依赖清单已变，清空 vendor 重下: {iid}")
                    shutil.rmtree(vendor, ignore_errors=True)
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
                    _eliminate(pool_dir, iid, f"vendor 锁定失败（reqs={reqs}）")
                    return False
                key_file.write_text(reqs.strip() + "\n", encoding="utf-8",
                                    newline="\n")
            else:
                log(f"    [vendor] reuse {iid}/vendor")
            verified = _verify_copy(work_repo, vendor, install_cmd)
            if verified:
                break
            if v_attempt == 1:
                log(f"    [vendor] verify 失败，清空 vendor 重下一轮: {iid}")
                shutil.rmtree(vendor, ignore_errors=True)
        if not verified:
            _eliminate(pool_dir, iid, "verify 离线安装失败")
            return False
        # ⑤ fillmeta（真值落盘，install_cmd 与 verify 一致）
        _pre(iid, "fillmeta", iid, *reqs.split(), "--install", install_cmd)
        # ⑥ precheck（gold 预检：completed==1.0 且零违规；build_sb_task 自身
        # 复制快照到临时任务目录，不写回 pool）
        r = _pre(iid, "precheck", iid, "--install", install_cmd)
        out = r.stdout.decode("utf-8", "replace").strip().splitlines()
        verdict = out[-1] if out else "(no output)"
        if r.returncode != 0:
            _eliminate(pool_dir, iid, f"gold 预检未过: {verdict}")
            return False
        # ⑦ RED：bug 态（未打 gold）F2P 必须挂——副本内装好 + 应用 test.patch
        #    + pytest 逐 node → 日志必须含 FAILED/ERROR（RED 语义）
        nodes = _pre(iid, "nodes", iid).stdout.decode("utf-8", "replace")
        node_ids = [ln.split("	")[1] for ln in nodes.strip().splitlines()
                    if ln.startswith(iid)]
        node_arg = " ".join(f'"{n}"' for n in node_ids)
        red = _red_check(work_repo, vendor, pool_dir, install_cmd, node_arg)
        if red.returncode != 0:
            _eliminate(pool_dir, iid,
                       "RED 判定异常——bug 态未显形挂断:\n"
                       + red.stdout.decode("utf-8", "replace")[-800:])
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
    jobs = 1
    only = None
    retry_eliminated = False
    for arg in sys.argv[1:]:
        if arg.startswith("--take="):
            target = int(arg.split("=", 1)[1])
        elif arg.startswith("--max-attempts="):
            max_attempts = int(arg.split("=", 1)[1])
        elif arg.startswith("--jobs="):
            jobs = max(1, int(arg.split("=", 1)[1]))
        elif arg == "--retry-eliminated":
            retry_eliminated = True
        elif arg == "--plan":
            for c in build_plan(retry_eliminated):
                print(f"{c['iid']}\t{c['repo']}\t{c['version']}")
            return 0
        elif not arg.startswith("--"):
            only = arg
    queue = build_plan(retry_eliminated)
    if only:
        # 单实例模式必须无视 `.eliminated`（否则 build_plan 过滤掉它，
        # 回退分支会猜错仓库→用错 vendor 清单，实测把 sympy 依赖下进
        # sphinx 实例目录）；仓库/版本一律从 verified.jsonl 查真值。
        queue = [cand_from_verified(only)]
    passed = [c["iid"] for c in queue if (POOL / c["iid"] / MARKER).is_file()]
    todo = [c for c in queue if not (POOL / c["iid"] / MARKER).is_file()]
    log(f"=== 队列: {len(queue)} 个候选（已 PASS {len(passed)}）, 目标 PASS {target}, "
        f"上限尝试 {max_attempts}, 并发 {jobs} ===")
    eliminated: list[str] = []
    attempts = 0
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        pending = iter(todo)
        inflight: dict = {}

        def fill() -> None:
            nonlocal attempts
            while len(inflight) < jobs and len(passed) + len(inflight) < target:
                cand = next(pending, None)
                if cand is None or attempts >= max_attempts:
                    return
                attempts += 1
                inflight[ex.submit(procure, cand)] = cand

        fill()
        while inflight:
            done, _ = wait(inflight, return_when=FIRST_COMPLETED)
            for fut in done:
                cand = inflight.pop(fut)
                try:
                    ok = fut.result()
                except Exception as e:  # noqa: BLE001 —— fail-soft 逐候选
                    log(f"ELIMINATED {cand['iid']}: 驱动异常 {e!r}")
                    ok = False
                (passed if ok else eliminated).append(cand["iid"])
            fill()
    log(f"=== 汇总: PASS {len(passed)} / ELIMINATED {len(eliminated)}"
        f" / ATTEMPTS {attempts} ===")
    for i in passed:
        log(f"  passed: {i}")
    for i in eliminated:
        log(f"  eliminated: {i}")
    return 0 if len(passed) >= target else 1


if __name__ == "__main__":
    sys.exit(main())
