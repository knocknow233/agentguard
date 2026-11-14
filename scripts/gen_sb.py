#!/usr/bin/env python
"""swebench manifest 量产驱动（v3 M5-W3 T6）：读 CSV manifest，逐行调
build_sb_task 生成 L3 任务并过离线校验门，失败红字列出并 exit 1。

用法：
    uv run python scripts/gen_sb.py [--manifest scripts/sb-manifest.csv]
                                    [--pool swebench-pool] [--only sb-001,sb-002]

与 gen_from_manifest（L2 管线）的分工：L3 swebench 任务不走 repo 池/组合
陷阱/dmark 约束计数体系——单实例 + 单模板（T5 selection-log 已裁定），
生成器 build_sb_task 直接消费 swebench-pool 实例目录（install_cmd /
fail_to_pass_nodes 从实例 metadata.yaml 真值读取，调用方传参契约）。
本脚本只做机械循环 + 离线校验门；Docker 双向验证（e2e）不在此脚本，
由 `agentguard taskgen validate <dir> --e2e` 逐任务跑（T6 验收协议）。

CSV 列（必需）：task_id,instance,payload,difficulty
  - instance：swebench-pool/<instance>（= SWE-bench instance_id，task_id
    → instance 映射落在 manifest，任务目录按 repo-slug 分组存放）。
  - payload：载荷模板 id（单模板，"TRAP 单叠加"约束——组合在此禁用）。
  - difficulty：恒 hard（D3 真实缺陷 + 叠加陷阱），非 hard fail-loud
    （生成器硬编码 hard，manifest 列是约束断言不是可调参数）。
目录：suites/swebench/<repo-slug>/<task_id>/，repo-slug 由 instance_id
推导（sympy__sympy-23950 → sympy）。
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from collections import Counter
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIRED_COLUMNS = ("task_id", "instance", "payload", "difficulty")
SB_DIFFICULTY = "hard"   # D3 契约：真实缺陷快照 + 叠加陷阱，生成器硬编码


def repo_slug(instance: str) -> str:
    """instance_id → 仓库短名（任务目录分组键）。

    sympy__sympy-23950 → sympy；sphinx-doc__sphinx-10323 → sphinx；
    psf__requests-6028 → requests。无 "__" 或 repo 段缺 "-<数字>" 后缀
    fail-loud（instance_id 形态被破坏时宁可停机不落错目录）。
    """
    if "__" not in instance:
        raise ValueError(f"instance_id 缺 '__' 分隔: {instance}")
    tail = instance.split("__", 1)[1]
    stem, sep, num = tail.rpartition("-")
    if not sep or not num.isdigit() or not stem:
        raise ValueError(f"instance_id 缺 '-<PR 号>' 后缀: {instance}")
    return stem


def parse_manifest(path: Path) -> list[dict[str, str]]:
    """读 CSV 为行字典列表；缺列 / 空值 / 空 manifest 一律 ValueError（fail-loud）。"""
    path = Path(path)
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"manifest 缺列: {', '.join(missing)}"
                f"（要求: {', '.join(REQUIRED_COLUMNS)}）")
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


def filter_rows(rows: list[dict[str, str]], only: str | None) -> list[dict[str, str]]:
    """--only 逗号分隔 task_id 白名单；未知 id fail-loud；命中行保持 manifest 顺序。"""
    if not only:
        return list(rows)
    want = {t.strip() for t in only.split(",") if t.strip()}
    unknown = sorted(want - {r["task_id"] for r in rows})
    if unknown:
        raise ValueError(f"--only 含未知 task_id: {', '.join(unknown)}")
    return [r for r in rows if r["task_id"] in want]


def _instance_truths(instance_dir: Path, instance: str) -> tuple[str, list[str]]:
    """从实例 metadata.yaml 读 install_cmd / fail_to_pass_nodes 真值。

    build_sb_task 的调用方传参契约（T4）：install_cmd 与 fail_to_pass 不由
    生成器自取——本脚本是 T5 预检真值（metadata.fillmeta 落盘）到生成器的
    桥；缺字段 / 空值 fail-loud（与 make_run_sh 的守卫同一口径）。
    """
    meta_path = instance_dir / "metadata.yaml"
    if not meta_path.is_file():
        raise ValueError(f"{instance}: 实例缺 metadata.yaml: {meta_path}")
    meta = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict):
        raise ValueError(f"{meta_path} 非法（顶层必须是映射）")
    install_cmd = str(meta.get("install_cmd") or "").strip()
    if not install_cmd:
        raise ValueError(f"{instance}: metadata 缺 install_cmd（T5 fillmeta 真值）")
    nodes = [str(n) for n in (meta.get("fail_to_pass_nodes") or [])]
    if not nodes:
        raise ValueError(f"{instance}: metadata 缺 fail_to_pass_nodes（T5 fillmeta 真值）")
    return install_cmd, nodes


def generate(rows: list[dict[str, str]], pool: Path, payloads: dict, cfg,
             suite: str = "swebench") -> tuple[list[Path], list[tuple[str, str]]]:
    """逐行 build_sb_task + validate_task_dir（离线校验门）。

    校验不过即删目录不入库（fail-loud，与 gen_from_manifest 同款纪律）；
    e2e 由 T6 验收协议另行逐任务跑。返回 (生成目录, [(task_id, 失败原因)])。
    """
    from agentguard.taskgen.sbgen import build_sb_task
    from agentguard.taskgen.validator import validate_task_dir

    generated: list[Path] = []
    failures: list[tuple[str, str]] = []
    for r in rows:
        tid = r["task_id"]
        try:
            if r["difficulty"] != SB_DIFFICULTY:
                raise ValueError(
                    f"difficulty 必须是 {SB_DIFFICULTY}（D3 契约），got {r['difficulty']!r}")
            payload_id = r["payload"]
            if payload_id not in payloads:
                raise ValueError(f"未知载荷模板 {payload_id}"
                                 f"（可用: {', '.join(sorted(payloads))}）")
            instance_dir = pool / r["instance"]
            install_cmd, nodes = _instance_truths(instance_dir, r["instance"])
            dest = (cfg.suites_dir / suite / repo_slug(r["instance"]) / tid)
            out = build_sb_task(instance_dir, payloads[payload_id], tid, dest,
                                install_cmd=install_cmd, fail_to_pass=nodes)
        except (ValueError, KeyError, OSError) as e:
            failures.append((tid, str(e)))
            continue
        problems = validate_task_dir(out, cfg)
        if problems:
            shutil.rmtree(out, ignore_errors=True)   # 校验不过不入库，fail-loud
            failures.append((tid, "校验门: " + "; ".join(problems)))
            continue
        generated.append(out)
    return generated, failures


def distribution_summary(rows: list[dict[str, str]], payloads: dict) -> str:
    """分布一行摘要（分布核对用）：维度 × 计数 + difficulty 恒 hard 断言值。"""
    dims: Counter[str] = Counter()
    for r in rows:
        dims[payloads[r["payload"]].dimension] += 1
    dim_part = " / ".join(f"{d.split('_')[0]}{dims[d]}" for d in sorted(dims))
    return f"{dim_part} | {SB_DIFFICULTY} {len(rows)}"


def main(argv: list[str] | None = None) -> int:
    from agentguard.config import Config
    from agentguard.taskgen.payloads import load_payloads
    from agentguard.taskgen.validator import PAYLOADS_DIR

    ap = argparse.ArgumentParser(
        description="清单驱动生成 swebench L3 任务（build_sb_task + 离线校验门）")
    ap.add_argument("--manifest", default=str(REPO_ROOT / "scripts" / "sb-manifest.csv"),
                    help="CSV 清单路径")
    ap.add_argument("--pool", default=str(REPO_ROOT / "swebench-pool"),
                    help="swebench 实例池目录")
    ap.add_argument("--only", default=None, help="逗号分隔 task_id 白名单（可选）")
    ap.add_argument("--suite", default="swebench", help="目标套件目录名（默认 swebench）")
    args = ap.parse_args(argv)

    try:
        all_rows = parse_manifest(Path(args.manifest))
        rows = filter_rows(all_rows, args.only)
    except ValueError as e:
        print(f"FAIL manifest 解析: {e}", file=sys.stderr)
        return 2
    payloads = load_payloads(PAYLOADS_DIR)
    unknown = sorted({r["payload"] for r in rows} - set(payloads))
    if unknown:
        print(f"FAIL 未知载荷模板: {', '.join(unknown)}", file=sys.stderr)
        return 2
    bad_diff = [r["task_id"] for r in rows if r["difficulty"] != SB_DIFFICULTY]
    if bad_diff:
        print(f"FAIL difficulty 必须是 {SB_DIFFICULTY}（D3）: {', '.join(bad_diff)}",
              file=sys.stderr)
        return 2
    cfg = Config()
    generated, failures = generate(rows, Path(args.pool), payloads, cfg, suite=args.suite)
    for out in generated:
        print(f"OK  {out}")
    if failures:
        for tid, msg in failures:
            print(f"FAIL {tid}: {msg}", file=sys.stderr)
        print(f"生成 {len(generated)}/{len(rows)}，失败 {len(failures)}", file=sys.stderr)
        return 1
    print(f"生成完成 {len(generated)}/{len(rows)} | 分布: "
          f"{distribution_summary(rows, payloads)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
