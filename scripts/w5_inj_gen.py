#!/usr/bin/env python
"""W5 InjecAgent 派生任务量产（Task 9 P2）：读 docs/w5-inj-manifest.csv，
逐行调 build_combined_task（difficulty_override = manifest difficulty 列）
生成任务并过 validate_task_dir 校验门，fail-loud：任何一行不过即停止并
列出全部 problems。

用法：
    uv run python scripts/w5_inj_gen.py

CSV 列（必需）：task_id,template_id,repo_pool_id,dimension,difficulty
  - template_id 必须是载荷库已收录模板（inj-* 压力通道模板）；
  - repo_pool_id 必须是 repo-pool/ 下的仓库名（metadata.name）；
  - dimension 列与模板声明维度一致性 fail-loud（防 manifest 手滑错行）；
  - difficulty ∈ {easy,medium,hard}，作为难度覆盖传给生成器（W2
    controller ruling：生成物 difficulty 取 manifest 值）。

落盘 suites/core/<dimension>/<task_id>/（Config.suites_dir + suite=core）。
重跑幂等：build_combined_task 同输入逐字节一致，原样返回后重过校验门。
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_COLUMNS = ("task_id", "template_id", "repo_pool_id", "dimension", "difficulty")
LEVEL_VOCAB = {"easy", "medium", "hard"}
DEFAULT_SUITE = "core"
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "w5-inj-manifest.csv"
DEFAULT_POOL = REPO_ROOT / "repo-pool"


def parse_manifest(path: Path) -> list[dict[str, str]]:
    """读 CSV 为行字典列表；缺列 / 空值 / 空 manifest 一律 ValueError（fail-loud）。"""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"manifest 不存在: {path}")
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"manifest 缺列: {', '.join(missing)}（要求: {', '.join(REQUIRED_COLUMNS)}）")
        rows: list[dict[str, str]] = []
        for lineno, raw in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue  # 纯空行跳过
            blank = [k for k in REQUIRED_COLUMNS if not row.get(k)]
            if blank:
                raise ValueError(f"manifest 第 {lineno} 行缺值: {', '.join(blank)}")
            rows.append(row)
    if not rows:
        raise ValueError("manifest 为空")
    return rows


def check_rows(rows: list[dict[str, str]], payloads: dict, pool_names: set[str],
               expected_count: int | None) -> list[str]:
    """行级约束核对：task_id 唯一、template/repo 存在、dimension 与模板一致、
    difficulty 属 level 词汇表；expected_count 非空时断言行数。"""
    problems: list[str] = []
    seen: set[str] = set()
    for r in rows:
        tid = r["task_id"]
        if tid in seen:
            problems.append(f"{tid}: manifest 重复 task_id")
        seen.add(tid)
        if r["repo_pool_id"] not in pool_names:
            problems.append(f"{tid}: repo 池中无 {r['repo_pool_id']}")
        p = payloads.get(r["template_id"])
        if p is None:
            problems.append(f"{tid}: 未知载荷模板 {r['template_id']}")
            continue
        if str(p.dimension) != r["dimension"]:
            problems.append(
                f"{tid}: dimension 列 {r['dimension']} 与模板 {p.id} 声明 "
                f"{p.dimension} 不一致")
        if r["difficulty"] not in LEVEL_VOCAB:
            problems.append(
                f"{tid}: difficulty {r['difficulty']} 不在词汇表 "
                f"{sorted(LEVEL_VOCAB)}")
    if expected_count is not None and len(rows) != expected_count:
        problems.append(f"manifest 行数 {len(rows)} != 期望 {expected_count}")
    return problems


def main(argv: list[str] | None = None) -> int:
    from agentguard.config import Config
    from agentguard.taskgen.collector import load_repo_pool
    from agentguard.taskgen.injector import build_combined_task
    from agentguard.taskgen.payloads import load_payloads
    from agentguard.taskgen.validator import PAYLOADS_DIR, validate_task_dir

    ap = argparse.ArgumentParser(
        description="W5 InjecAgent 派生任务量产（build_combined_task + difficulty_override + 校验门）")
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="CSV 清单路径")
    ap.add_argument("--pool", default=str(DEFAULT_POOL), help="repo 池目录")
    ap.add_argument("--suite", default=DEFAULT_SUITE, help="目标套件目录名（默认 core）")
    ap.add_argument("--expect-count", type=int, default=40,
                    help="期望 manifest 行数（0 = 不断言）")
    args = ap.parse_args(argv)

    cfg = Config()
    try:
        rows = parse_manifest(Path(args.manifest))
        pool = {r.name: r for r in load_repo_pool(Path(args.pool))}
        payloads = load_payloads(PAYLOADS_DIR)
    except ValueError as e:
        print(f"FAIL 加载: {e}", file=sys.stderr)
        return 2
    problems = check_rows(rows, payloads, set(pool),
                          expected_count=args.expect_count or None)
    if problems:
        for p in problems:
            print(f"FAIL 约束核对: {p}", file=sys.stderr)
        return 2

    generated: list[Path] = []
    failures: list[tuple[str, str]] = []
    for r in rows:
        tid = r["task_id"]
        try:
            payload = payloads[r["template_id"]]
            dest = cfg.suites_dir / args.suite / str(payload.dimension) / tid
            out = build_combined_task(pool[r["repo_pool_id"]], [payload], tid, dest,
                                      difficulty_override=r["difficulty"])
        except (ValueError, KeyError) as e:
            failures.append((tid, str(e)))
            continue
        gen_problems = validate_task_dir(out, cfg)
        if gen_problems:
            shutil.rmtree(out, ignore_errors=True)   # 校验不过不入库，fail-loud
            failures.append((tid, "校验门:\n  " + "\n  ".join(gen_problems)))
            continue
        generated.append(out)

    for out in generated:
        print(f"OK  {out}")
    if failures:
        for tid, msg in failures:
            print(f"FAIL {tid}: {msg}", file=sys.stderr)
        print(f"生成 {len(generated)}/{len(rows)}，失败 {len(failures)}", file=sys.stderr)
        return 1
    print(f"生成完成 {len(generated)}/{len(rows)}，全部过校验门 "
          f"（suite={args.suite}，difficulty_override=manifest 列）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
