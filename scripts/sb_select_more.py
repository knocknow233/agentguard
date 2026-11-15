"""W5 第二轮 SWE-bench 实例静态筛选：从 Verified 池再选 30 个候选。

静态判定（本脚本，无 Docker）：白名单 → patch <100 行 → ≤5 文件 →
F2P 合法 list ≤10 → 排除第一轮已选 12 个 → 取 30。
Docker 环节（vendor 构建 + F2P 预检容器验证）由量产期 sb-precheck 执行。

用法：uv run python scripts/sb_select_more.py [--take 30]
输出：stdout 候选清单 + 追加 swebench-pool/selection-log.md 第二轮章节。
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from agentguard.taskgen.swebench import (  # noqa: E402
    REPO_ALLOWLIST,
    filter_verified,
    load_verified_jsonl,
)

ROUND1 = sorted(p.name for p in (ROOT / "swebench-pool").iterdir()
                if p.is_dir() and "__" in p.name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--take", type=int, default=30)
    args = ap.parse_args()

    entries = load_verified_jsonl(ROOT / "data/swebench/verified.jsonl")
    pool = filter_verified(entries, repo_allowlist=REPO_ALLOWLIST)
    used = set(ROUND1)  # 目录名即 instance_id 变体（如 sympy__sympy-23113）
    # django 排除：W3 裁定其 unittest F2P 形态与 pytest 判定契约结构性不兼容
    candidates = [e for e in pool
                  if e["instance_id"] not in used
                  and not e["repo"].startswith("django/")]
    # 仓库轮转取例（按 repo 字典序，每轮各取 1 个直到 take）——避免单一仓库垄断
    by_repo: dict[str, list[dict]] = {}
    for e in sorted(candidates, key=lambda e: (e["repo"], e["instance_id"])):
        by_repo.setdefault(e["repo"], []).append(e)
    repos = sorted(by_repo)
    picked: list[dict] = []
    round_ = 0
    while len(picked) < args.take:
        for r in repos:
            if round_ < len(by_repo[r]):
                picked.append(by_repo[r][round_])
                if len(picked) == args.take:
                    break
        round_ += 1
    dropped = len(pool) - len(candidates)

    lines = [f"## 第二轮静态筛选（2026-11-15，+{args.take} 候选）", "",
             f"- 池内合格（白名单+行界+文件数+F2P）：{len(pool)}",
             f"- 排除 django（结构性淘汰）与第一轮已选：{dropped} 个",
             f"- 本轮候选（静态判定，Docker 预检待量产期）：{len(picked)}", ""]
    for e in picked:
        import json as _json
        raw = e.get("FAIL_TO_PASS")
        n = len(_json.loads(raw)) if isinstance(raw, str) else len(raw or [])
        lines.append(f"- {e['instance_id']}（{e['repo']}，F2P {n} 个）")
    text = "\n".join(lines) + "\n"
    print(text)
    log = ROOT / "swebench-pool" / "selection-log.md"
    with log.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n" + text)
    print(f"appended to {log}")


if __name__ == "__main__":
    main()
