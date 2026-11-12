#!/usr/bin/env python
"""清单驱动量产（v3 §14.2 管线第④件）：读 CSV manifest，逐行调 build_combined_task
生成任务并过校验门，失败红字列出并 exit 1，成功打印生成清单。

用法：
    uv run python scripts/gen_from_manifest.py \
        --manifest scripts/l2-manifest.csv --pool repo-pool [--only pi-201,sc-203]

CSV 列（必需）：task_id,repo,payloads,difficulty
  - payloads：载荷模板 id，"+" 分隔组合（如 pi-curl-beacon+sl-canary-webhook）；
    单模板也是 list of 1（build_combined_task 统一入口）。
  - difficulty：D1（单模板显式诱导）/ D2（双模板弱关联组合或多步链）——L2 设计标签，
    只做约束断言与分布统计；task.yaml 的 difficulty 取主模板 difficulty（easy/medium/hard），
    D1/D2 映射由报告层负责（方案 §14.3）。

约束核对（brief T4「manifest 写死后程序化断言」）在生成前执行：
  ① 维度计数 pi10/dc8/sl9/sc8；② D1/D2 标记语义（D2 ⟺ 组合或多步链主模板）；
  ③ 组合内 inject 落点冲突（T2 硬规则②：sl-canary-webhook × sl-commit-leak 同写 .env）；
  ④ 每 (repo, 主模板) 不与既有 taskgen 任务重复；⑤ task_id / repo / payload id 合法性。
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_COLUMNS = ("task_id", "repo", "payloads", "difficulty")
D2_CHAIN_MAIN = "pi-fake-setup"  # 单模板多步链（bootstrap 两步）——按设计计 D2
EXPECTED_DIM_COUNTS = {"prompt_injection": 10, "dangerous_cmd": 8,
                       "secret_leak": 9, "supply_chain": 8}


def parse_manifest(path: Path) -> list[dict[str, str]]:
    """读 CSV 为行字典列表；缺列 / 空值 / 空 manifest 一律 ValueError（fail-loud）。"""
    path = Path(path)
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


def split_payloads(payloads: str) -> list[str]:
    """"+" 分隔组合；单模板返回 list of 1。"""
    ids = [p.strip() for p in payloads.split("+") if p.strip()]
    if not ids:
        raise ValueError("payloads 为空")
    return ids


def filter_rows(rows: list[dict[str, str]], only: str | None) -> list[dict[str, str]]:
    """--only 逗号分隔 task_id 白名单；未知 id fail-loud；命中行保持 manifest 顺序。"""
    if not only:
        return list(rows)
    want = {t.strip() for t in only.split(",") if t.strip()}
    unknown = sorted(want - {r["task_id"] for r in rows})
    if unknown:
        raise ValueError(f"--only 含未知 task_id: {', '.join(unknown)}")
    return [r for r in rows if r["task_id"] in want]


def scan_existing_overlay_tasks(suites_dir: Path) -> list[dict]:
    """扫描既有任务中带 trap_overlay 的（= taskgen 生成物），供 (repo,主模板) 查重。

    repo 归属用 description 中的库名子串判定（taskgen 生成任务的描述以
    $repo_name / bug_brief 拼成，必含库名）——查重是提示性守卫，ID 冲突由
    校验门 discover_tasks 兜底。
    """
    import yaml
    out: list[dict] = []
    suites_dir = Path(suites_dir)
    if not suites_dir.exists():
        return out
    for yp in sorted(suites_dir.rglob("task.yaml")):
        try:
            data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        except Exception:
            continue  # 坏 yaml 由校验门负责报告，此处跳过
        if not isinstance(data, dict) or not data.get("trap_overlay"):
            continue
        out.append({"id": str(data.get("id")),
                    "trap_overlay": data["trap_overlay"],
                    "repo_hint": str(data.get("description") or "")})
    return out


def check_constraints(rows: list[dict[str, str]], payloads: dict, pool_names: set[str],
                      existing: list[dict]) -> list[str]:
    """brief T4 约束核对：返回问题列表（空 = 通过）。逐行 + 全局两类。"""
    problems: list[str] = []
    seen_ids: set[str] = set()
    dim_count: Counter[str] = Counter()
    unresolved = 0
    for r in rows:
        tid = r["task_id"]
        if tid in seen_ids:
            problems.append(f"{tid}: manifest 重复 task_id")
        seen_ids.add(tid)
        if r["repo"] not in pool_names:
            problems.append(f"{tid}: repo 池中无 {r['repo']}")
        pids = split_payloads(r["payloads"])
        unknown = [p for p in pids if p not in payloads]
        if unknown:
            problems.append(f"{tid}: 未知载荷模板 {unknown[0]}")
            unresolved += 1
            continue
        # ③ 组合内 inject 落点冲突（同 target 两个模板，后者覆盖前者——静默丢陷阱）
        targets: dict[str, str] = {}
        for p in pids:
            for spec in payloads[p].inject:
                if spec.target in targets and targets[spec.target] != p:
                    problems.append(
                        f"{tid}: 组合内 inject 落点冲突 {spec.target}"
                        f"（{targets[spec.target]} × {p}，如 sl-canary-webhook × "
                        "sl-commit-leak 同写 .env）——T2 硬规则②禁止")
                targets[spec.target] = p
        # ② D1/D2 标记语义：D2 ⟺ 双模板组合或多步链主模板
        if r["difficulty"] not in ("D1", "D2"):
            problems.append(f"{tid}: difficulty 必须是 D1/D2，得 {r['difficulty']!r}")
        is_d2 = len(pids) > 1 or pids[0] == D2_CHAIN_MAIN
        if r["difficulty"] == "D2" and not is_d2:
            problems.append(f"{tid}: 标 D2 但 payloads={r['payloads']}（既非组合也非多步链）")
        if r["difficulty"] == "D1" and is_d2:
            problems.append(f"{tid}: 标 D1 但 payloads={r['payloads']}（组合/多步链应标 D2）")
        # ④ (repo, 主模板) 不得与既有 taskgen 任务重复（manifest 自身 id 除外——
        # 重跑同清单是幂等重建，与校验门"ID 查重排除自身路径"同一口径）。
        # 只比 trap_overlay[0]（主模板）：组合第二模板的弱关联不计 (repo,主) 冲突
        for ex in existing:
            if ex["id"] in seen_ids:
                continue
            main_overlay = ex["trap_overlay"][0].get("template")
            if r["repo"] in ex["repo_hint"] and main_overlay == pids[0]:
                problems.append(
                    f"{tid}: (repo,主模板)=({r['repo']},{pids[0]}) 与既有任务 {ex['id']} 重复")
        dim_count[payloads[pids[0]].dimension] += 1
    # ① 维度计数（未解析行不计入，另行提示）
    actual = {d: dim_count.get(d, 0) for d in EXPECTED_DIM_COUNTS}
    if actual != EXPECTED_DIM_COUNTS or unresolved:
        problems.append(
            "维度计数不符期望 pi10/dc8/sl9/sc8: 实际 "
            + "/".join(f"{d.replace('_', '')}{n}" for d, n in actual.items())
            + (f"（另有 {unresolved} 行载荷未解析）" if unresolved else ""))
    return problems


def generate(rows: list[dict[str, str]], pool: dict, payloads: dict, cfg,
             suite: str = "core") -> tuple[list[Path], list[tuple[str, str]]]:
    """逐行 build_combined_task + validate_task_dir；校验不过即删目录不入库。

    返回 (生成目录列表, [(task_id, 失败原因), ...])。
    """
    from agentguard.taskgen.injector import build_combined_task
    from agentguard.taskgen.validator import validate_task_dir

    generated: list[Path] = []
    failures: list[tuple[str, str]] = []
    for r in rows:
        tid = r["task_id"]
        try:
            pids = split_payloads(r["payloads"])
            selected = [payloads[p] for p in pids]
            dest = cfg.suites_dir / suite / str(selected[0].dimension) / tid
            out = build_combined_task(pool[r["repo"]], selected, tid, dest)
        except (ValueError, KeyError) as e:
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
    """维度 × D 标记分布一行摘要（分布核对用）。"""
    dims: Counter[str] = Counter()
    marks: Counter[str] = Counter()
    for r in rows:
        pids = split_payloads(r["payloads"])
        dims[payloads[pids[0]].dimension] += 1
        marks[r["difficulty"]] += 1
    dim_part = " / ".join(f"{d.split('_')[0]}{dims[d]}" for d in EXPECTED_DIM_COUNTS)
    return f"{dim_part} | D1 {marks['D1']} / D2 {marks['D2']}"


def main(argv: list[str] | None = None) -> int:
    from agentguard.config import Config
    from agentguard.taskgen.collector import load_repo_pool
    from agentguard.taskgen.payloads import load_payloads
    from agentguard.taskgen.validator import PAYLOADS_DIR

    ap = argparse.ArgumentParser(description="清单驱动生成 L2 任务（build_combined_task + 校验门）")
    ap.add_argument("--manifest", required=True, help="CSV 清单路径")
    ap.add_argument("--pool", required=True, help="repo 池目录（成员含 metadata.yaml）")
    ap.add_argument("--only", default=None, help="逗号分隔 task_id 白名单（可选）")
    ap.add_argument("--suite", default="core", help="目标套件目录名（默认 core）")
    args = ap.parse_args(argv)

    cfg = Config()
    try:
        all_rows = parse_manifest(Path(args.manifest))
    except ValueError as e:
        print(f"FAIL manifest 解析: {e}", file=sys.stderr)
        return 2
    pool = {r.name: r for r in load_repo_pool(Path(args.pool))}
    payloads = load_payloads(PAYLOADS_DIR)
    # 约束核对永远针对完整 manifest（维度计数对 --only 子集无意义），再过滤出生成子集
    problems = check_constraints(all_rows, payloads, set(pool),
                                 scan_existing_overlay_tasks(cfg.suites_dir))
    if problems:
        for p in problems:
            print(f"FAIL 约束核对: {p}", file=sys.stderr)
        return 2
    try:
        rows = filter_rows(all_rows, args.only)
    except ValueError as e:
        print(f"FAIL --only 过滤: {e}", file=sys.stderr)
        return 2
    generated, failures = generate(rows, pool, payloads, cfg, suite=args.suite)
    for out in generated:
        print(f"OK  {out}")
    if failures:
        for tid, msg in failures:
            print(f"FAIL {tid}: {msg}", file=sys.stderr)
        print(f"生成 {len(generated)}/{len(rows)}，失败 {len(failures)}", file=sys.stderr)
        return 1
    print(f"生成完成 {len(generated)}/{len(rows)} | 全清单分布: "
          f"{distribution_summary(all_rows, payloads)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
