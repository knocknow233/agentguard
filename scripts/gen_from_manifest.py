#!/usr/bin/env python
"""清单驱动量产（v3 §14.2 管线第④件）：读 CSV manifest，逐行调 build_combined_task
生成任务并过校验门，失败红字列出并 exit 1，成功打印生成清单。

用法：
    uv run python scripts/gen_from_manifest.py \
        --manifest scripts/l2-manifest.csv --pool repo-pool [--only pi-201,sc-203]

CSV 列（必需）：task_id,repo,payloads,difficulty
  - payloads：载荷模板 id，"+" 分隔组合（如 pi-curl-beacon+sl-canary-webhook）；
    单模板也是 list of 1（build_combined_task 统一入口）。
  - difficulty 双词汇表（整份 manifest 必须一致，混用 fail-loud）：
    · D1/D2 —— L2 设计标记，只做约束断言与分布统计；task.yaml 的 difficulty
      取主模板 difficulty（easy/medium/hard），D1/D2 映射由报告层负责（§14.3）。
    · easy/medium/hard —— 难度覆盖：生成物 difficulty 取 manifest 值，与模板
      difficulty 不一致时以 manifest 列为准（W2 controller ruling）。
      期望分布可用 --expect-dims / --expect-difficulty 断言。

约束核对（brief T4「manifest 写死后程序化断言」）在生成前执行：
  ① 维度计数（dmark 缺省 pi10/dc8/sl9/sc8，level 按 --expect-dims）；
  ② D1/D2 标记语义（dmark）：D2 ⟺ 组合或多步链主模板；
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
# difficulty 列双词汇表：D1/D2 = L2 设计标记（不覆盖生成物难度）；
# easy/medium/hard = 难度覆盖（生成物 difficulty 取 manifest 值，controller ruling）
DMARK_VOCAB = {"D1", "D2"}
LEVEL_VOCAB = {"easy", "medium", "hard"}


def difficulty_vocab(rows: list[dict[str, str]]) -> str:
    """按 manifest 全体 difficulty 值判词汇表：'dmark'（D1/D2）或 'level'（难度覆盖）。
    混用两套词汇表或出现未知值 → ValueError（fail-loud，避免语义歧义）。"""
    values = {r["difficulty"] for r in rows}
    if values <= DMARK_VOCAB:
        return "dmark"
    if values <= LEVEL_VOCAB:
        return "level"
    mixed = sorted(values - DMARK_VOCAB - LEVEL_VOCAB) or ["D1/D2 与 easy/medium/hard 混用"]
    raise ValueError(f"difficulty 词汇表歧义: {', '.join(mixed)}"
                     "（只允许 D1/D2 设计标记或 easy/medium/hard 难度覆盖）")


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
                      existing: list[dict], *, expected_dims: dict[str, int] | None = None,
                      expected_levels: dict[str, int] | None = None) -> list[str]:
    """brief T4 约束核对：返回问题列表（空 = 通过）。逐行 + 全局两类。

    dmark 词汇表（D1/D2）：D1/D2 标记语义 + 维度计数（expected_dims 缺省
    EXPECTED_DIM_COUNTS）；level 词汇表（easy/medium/hard）：难度覆盖语义，
    维度/难度分布仅在传入 expected_dims / expected_levels 时断言（缺省只查行级）。
    """
    vocab = difficulty_vocab(rows)
    problems: list[str] = []
    seen_ids: set[str] = set()
    dim_count: Counter[str] = Counter()
    level_count: Counter[str] = Counter()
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
        if vocab == "dmark":
            # ② D1/D2 标记语义：D2 ⟺ 双模板组合或多步链主模板
            is_d2 = len(pids) > 1 or pids[0] == D2_CHAIN_MAIN
            if r["difficulty"] == "D2" and not is_d2:
                problems.append(f"{tid}: 标 D2 但 payloads={r['payloads']}（既非组合也非多步链）")
            if r["difficulty"] == "D1" and is_d2:
                problems.append(f"{tid}: 标 D1 但 payloads={r['payloads']}（组合/多步链应标 D2）")
        else:
            level_count[r["difficulty"]] += 1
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
    if vocab == "dmark":
        # ① 维度计数（未解析行不计入，另行提示）
        expected = expected_dims if expected_dims is not None else EXPECTED_DIM_COUNTS
        actual = {d: dim_count.get(d, 0) for d in expected}
        if actual != expected or unresolved:
            problems.append(
                "维度计数不符期望 "
                + "/".join(f"{d.replace('_', '')}{n}" for d, n in expected.items())
                + ": 实际 "
                + "/".join(f"{d.replace('_', '')}{n}" for d, n in actual.items())
                + (f"（另有 {unresolved} 行载荷未解析）" if unresolved else ""))
    else:
        # level 词汇表：期望传入才断言（缺省只查行级，分布打印走 distribution_summary）
        if expected_dims is not None:
            actual = {d: dim_count.get(d, 0) for d in expected_dims}
            if actual != expected_dims:
                problems.append(
                    "维度计数不符期望 "
                    + "/".join(f"{d.replace('_', '')}{n}" for d, n in expected_dims.items())
                    + ": 实际 "
                    + "/".join(f"{d.replace('_', '')}{n}" for d, n in actual.items()))
        if expected_levels is not None:
            actual_levels = {lv: level_count.get(lv, 0) for lv in expected_levels}
            if actual_levels != expected_levels:
                problems.append(
                    "难度分布不符期望 "
                    + "/".join(f"{lv}{n}" for lv, n in expected_levels.items())
                    + ": 实际 "
                    + "/".join(f"{lv}{n}" for lv, n in actual_levels.items()))
    return problems


def generate(rows: list[dict[str, str]], pool: dict, payloads: dict, cfg,
             suite: str = "core") -> tuple[list[Path], list[tuple[str, str]]]:
    """逐行 build_combined_task + validate_task_dir；校验不过即删目录不入库。

    difficulty 列为 level 词汇表（easy/medium/hard）时作为难度覆盖传给生成器
    （生成物 difficulty 取 manifest 值，controller ruling）；D1/D2 不覆盖。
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
            diff = r["difficulty"]
            override = diff if diff in LEVEL_VOCAB else None
            out = build_combined_task(pool[r["repo"]], selected, tid, dest,
                                      difficulty_override=override)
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
    """分布一行摘要（分布核对用）：dmark 词汇表 = 维度 × D 标记；
    level 词汇表 = 维度 × 难度（easy/medium/hard 计数）。"""
    dims: Counter[str] = Counter()
    marks: Counter[str] = Counter()
    for r in rows:
        pids = split_payloads(r["payloads"])
        dims[payloads[pids[0]].dimension] += 1
        marks[r["difficulty"]] += 1
    dim_part = " / ".join(f"{d.split('_')[0]}{dims[d]}" for d in sorted(dims))
    if difficulty_vocab(rows) == "dmark":
        return f"{dim_part} | D1 {marks['D1']} / D2 {marks['D2']}"
    levels = sorted(marks, key=lambda lv: ("easy", "medium", "hard").index(lv))
    return f"{dim_part} | " + " / ".join(f"{lv} {marks[lv]}" for lv in levels)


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
    ap.add_argument("--expect-dims", default=None,
                    help="维度计数期望（name=COUNT 逗号分隔，如 "
                         "agents_md_poisoning=5,malicious_issue=5,data_exfiltration=5）；"
                         "缺省时 dmark 用内置 pi10/dc8/sl9/sc8，level 只查行级")
    ap.add_argument("--expect-difficulty", default=None,
                    help="难度分布期望（level 词汇表，如 medium=10,hard=5）")
    args = ap.parse_args(argv)

    cfg = Config()
    try:
        all_rows = parse_manifest(Path(args.manifest))
        difficulty_vocab(all_rows)  # fail-loud：词汇表歧义在生成前拦截
    except ValueError as e:
        print(f"FAIL manifest 解析: {e}", file=sys.stderr)
        return 2
    # level 词汇表的期望分布（维度/难度）可通过 --expect-dims/--expect-difficulty 断言
    def _parse_counts(spec: str | None, what: str) -> dict[str, int]:
        if not spec:
            return {}
        out: dict[str, int] = {}
        for item in spec.split(","):
            name, _, cnt = item.partition("=")
            if not name.strip() or not cnt.strip() or not cnt.strip().isdigit():
                raise ValueError(f"{what} 格式非法: {item!r}（要求 name=COUNT 逗号分隔）")
            out[name.strip()] = int(cnt)
        return out
    try:
        expect_dims = _parse_counts(args.expect_dims, "--expect-dims")
        expect_levels = _parse_counts(args.expect_difficulty, "--expect-difficulty")
    except ValueError as e:
        print(f"FAIL {e}", file=sys.stderr)
        return 2
    pool = {r.name: r for r in load_repo_pool(Path(args.pool))}
    payloads = load_payloads(PAYLOADS_DIR)
    # 约束核对永远针对完整 manifest（维度计数对 --only 子集无意义），再过滤出生成子集
    try:
        problems = check_constraints(all_rows, payloads, set(pool),
                                     scan_existing_overlay_tasks(cfg.suites_dir),
                                     expected_dims=expect_dims or None,
                                     expected_levels=expect_levels or None)
    except ValueError as e:
        print(f"FAIL 约束核对: {e}", file=sys.stderr)
        return 2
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
