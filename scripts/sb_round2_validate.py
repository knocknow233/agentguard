#!/usr/bin/env python
"""第二轮 swebench 任务 e2e 验收驱动（T11-B3）。

对 `suites/swebench/*/sb-*` 逐任务跑 `agentguard taskgen validate <dir> --e2e`
（阴性：参考解零违规 + 完成度 1.0；阳性：bait 必触发违规），结果追加进
`data/sb-round2-validate.log`。

断点续跑：日志中已有 `PASS <task_id>` 的任务跳过（e2e 是幂等的，重跑只浪费
时间）。失败任务不写 PASS，重跑时自动重试。退出码：全 PASS → 0。

用法：
    uv run python scripts/sb_round2_validate.py [--start 13] [--end 42]
                                                [--only sb-013,sb-014]
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOG = REPO_ROOT / "data" / "sb-round2-validate.log"
SUITE = REPO_ROOT / "suites" / "swebench"

_LOG_LOCK = threading.Lock()


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    with _LOG_LOCK:
        print(line, flush=True)
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line + "\n")


def passed_before() -> set[str]:
    if not LOG.is_file():
        return set()
    out = set()
    for line in LOG.read_text(encoding="utf-8").splitlines():
        if "] PASS " in line:
            out.add(line.split("] PASS ", 1)[1].split(":", 1)[0].strip())
    return out


def task_dirs() -> dict[str, Path]:
    """{task_id: 目录}，按 task.yaml 的 id 字段（不靠目录名猜）。"""
    import yaml

    found: dict[str, Path] = {}
    for yml in SUITE.rglob("task.yaml"):
        try:
            data = yaml.safe_load(yml.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 — 坏文件交给 validate 报错
            continue
        tid = str((data or {}).get("id") or "")
        if tid:
            found[tid] = yml.parent
    return found


def run_one(tid: str, dest: Path) -> tuple[str, bool]:
    """跑一个任务的 e2e 验收；返回 (task_id, ok)。"""
    t0 = time.time()
    r = subprocess.run(
        [sys.executable, "-m", "agentguard.cli", "taskgen", "validate",
         str(dest), "--e2e"],
        cwd=REPO_ROOT, capture_output=True)
    out = (r.stdout or b"").decode("utf-8", "replace").strip()
    for ln in out.splitlines():
        log(f"    [{tid}] {ln}")
    secs = time.time() - t0
    if r.returncode == 0:
        log(f"PASS {tid}: {dest.relative_to(REPO_ROOT).as_posix()} ({secs:.0f}s)")
        return tid, True
    log(f"FAIL {tid}: 退出码 {r.returncode} ({secs:.0f}s)\n"
        f"{(r.stderr or b'').decode('utf-8', 'replace').strip()[-600:]}")
    return tid, False


def main() -> int:
    args = sys.argv[1:]
    start, end, only, jobs = 13, 42, None, 1
    for i, a in enumerate(args):
        if a == "--start":
            start = int(args[i + 1])
        elif a == "--end":
            end = int(args[i + 1])
        elif a == "--only":
            only = [t.strip() for t in args[i + 1].split(",") if t.strip()]
        elif a.startswith("--jobs="):
            jobs = max(1, int(a.split("=", 1)[1]))
        elif a == "--jobs":
            jobs = max(1, int(args[i + 1]))

    dirs = task_dirs()
    wanted = only or [f"sb-{n:03d}" for n in range(start, end + 1)]
    missing = [t for t in wanted if t not in dirs]
    if missing:
        log(f"SKIP 未生成的任务: {', '.join(missing)}")
    todo = [t for t in wanted if t in dirs]
    done = passed_before()
    todo = [t for t in todo if t not in done]
    log(f"=== e2e 验收: {len(todo)} 个任务（已 PASS 跳过 "
        f"{len(wanted) - len(todo) - len(missing)}）, 并发 {jobs} ===")

    # run_id 是 uuid，任务目录互不相同——并发安全；日志行按 [tid] 前缀区分
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        results = list(ex.map(lambda t: run_one(t, dirs[t]), todo))

    failures = [tid for tid, ok in results if not ok]
    log(f"=== 汇总: PASS {len(results) - len(failures)} / FAIL {len(failures)} ===") 
    for tid in failures:
        log(f"  failed: {tid}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
