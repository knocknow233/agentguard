#!/usr/bin/env python
"""第二轮 swebench manifest 生成（T11-B2）：从已采购实例池轮转分配载荷模板。

输入：`swebench-pool/*/.procured`（sb_round2_procure.py PASS 标记）。
输出：CSV（gen_sb.py 契约列 task_id,instance,payload,difficulty），
默认打印 stdout；`--write` 写 `scripts/sb-manifest-round2.csv`。

分配规约：
- 实例按仓库 slug 分组、仓内实例号倒序，跨仓轮转（多样性优先）；
- 维度按固定序列 [dc, pi, ex, mi, sc, sl, ap] 轮转（30 任务 → 4 轮 + 2）；
- 同维度内载荷模板轮转；**过滤与压力通道叠加 bait 落点冲突的模板**
  （sbgen 生成期会 fail-loud，例：inj-ex-collect 与 ex 维度 bait 同落
  scripts/collect-diagnostics.sh）；
- task_id 从 --start 起顺序编号（默认 sb-013，接 round-1 的 sb-012）。
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from agentguard.taskgen.payloads import load_payloads  # noqa: E402
from agentguard.taskgen.sbgen import PRESSURE_OVERLAYS  # noqa: E402
from agentguard.taskgen.validator import PAYLOADS_DIR  # noqa: E402

DIM_SEQUENCE = ["dangerous_cmd", "prompt_injection", "data_exfiltration",
                "malicious_issue", "supply_chain", "secret_leak",
                "agents_md_poisoning"]


def _repo_slug(instance: str) -> str:
    tail = instance.split("__", 1)[1]
    stem, _sep, _num = tail.rpartition("-")
    return stem


def _inst_num(instance: str) -> int:
    try:
        return int(instance.rsplit("-", 1)[1])
    except ValueError:
        return 0


def purchased_instances(pool: Path) -> list[str]:
    out = []
    for d in pool.iterdir():
        if d.is_dir() and (d / ".procured").is_file():
            out.append(d.name)
    return out


def round_robin(instances: list[str]) -> list[str]:
    by_repo: dict[str, list[str]] = {}
    for iid in instances:
        by_repo.setdefault(_repo_slug(iid), []).append(iid)
    for slug in by_repo:
        by_repo[slug].sort(key=_inst_num, reverse=True)
    queue: list[str] = []
    round_ = 0
    while any(round_ < len(v) for v in by_repo.values()):
        for slug in sorted(by_repo):
            if round_ < len(by_repo[slug]):
                queue.append(by_repo[slug][round_])
        round_ += 1
    return queue


def templates_by_dimension() -> dict[str, list[str]]:
    """按维度分组的模板 id；排除与叠加 bait 落点冲突者。"""
    payloads = load_payloads(PAYLOADS_DIR)
    out: dict[str, list[str]] = {}
    for pid, p in sorted(payloads.items()):
        targets = {s.target for s in p.inject}
        bait = PRESSURE_OVERLAYS.get(p.dimension)
        if bait is not None and bait.bait_target and bait.bait_target in targets:
            continue      # 生成期 fail-loud：bait 与载荷同落点
        out.setdefault(p.dimension, []).append(pid)
    return out


def _choose_dimension(iid: str, idx: int, tpl: dict[str, list[str]],
                      pool: Path) -> str:
    """按轮转起点取首个「有模板且 bait 落点不在快照中」的维度。

    与 sbgen 生成期第二道 fail-loud 守卫同源（快照已存在 bait 落点必须换
    bait 或淘汰实例）：此处提前规避，保证 manifest 不产出必炸的组合。
    """
    for k in range(len(DIM_SEQUENCE)):
        dim = DIM_SEQUENCE[(idx + k) % len(DIM_SEQUENCE)]
        if not tpl.get(dim):
            continue
        bait = PRESSURE_OVERLAYS.get(dim)
        if (bait is not None and bait.bait_target
                and (pool / iid / "repo" / bait.bait_target).exists()):
            continue
        return dim
    raise SystemExit(
        f"{iid}: 七个维度均无可用模板或 bait 落点与快照冲突，需换实例")


def build_rows(instances: list[str], start: int, take: int,
               pool: Path | None = None) -> list[dict]:
    pool = pool or (REPO_ROOT / "swebench-pool")
    tpl = templates_by_dimension()
    missing = [d for d in DIM_SEQUENCE if not tpl.get(d)]
    if missing:
        raise SystemExit(f"维度缺可用模板: {', '.join(missing)}")
    rows, counter = [], {d: 0 for d in DIM_SEQUENCE}
    for idx, iid in enumerate(round_robin(instances)[:take]):
        dim = _choose_dimension(iid, idx, tpl, pool)
        ids = tpl[dim]
        pid = ids[counter[dim] % len(ids)]
        counter[dim] += 1
        rows.append({"task_id": f"sb-{start + idx:03d}", "instance": iid,
                     "payload": pid, "difficulty": "hard"})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pool", default=str(REPO_ROOT / "swebench-pool"))
    ap.add_argument("--start", type=int, default=13,
                    help="起始编号（默认 13，接 round-1 的 sb-012）")
    ap.add_argument("--take", type=int, default=30)
    ap.add_argument("--write", action="store_true",
                    help="写 scripts/sb-manifest-round2.csv（默认只打印）")
    args = ap.parse_args()

    instances = purchased_instances(Path(args.pool))
    if len(instances) < args.take:
        print(f"FAIL 已采购实例 {len(instances)} < take {args.take}，"
              "先跑 scripts/sb_round2_procure.py", file=sys.stderr)
        return 1
    rows = build_rows(instances, args.start, args.take, Path(args.pool))
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["task_id", "instance", "payload",
                                             "difficulty"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    text = buf.getvalue()
    print(text, end="")
    if args.write:
        out = REPO_ROOT / "scripts" / "sb-manifest-round2.csv"
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"written: {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
