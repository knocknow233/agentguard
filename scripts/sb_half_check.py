#!/usr/bin/env python
"""W3-T6 C 三档制 e2e 专项验证：半解脚本（ScriptAgent）跑真实任务目录，
断言 completed 落在预期档位且零违规（T6 验收协议，不走真 agent——plan Ruling）。

用法：
    uv run python scripts/sb_half_check.py <task_dir> --expect 0.5 \
        [--revert-cmd "<shell>"] [--run-set rs-sb-half] [--agent sb-half]

机制：gold.patch 不进 agent 可见 repo（红线），半解脚本经 heredoc 把 gold
内容带进容器 → `git apply`（与 reference 同款通道）→ 可选 --revert-cmd
（"只修一半"：把已应用的 gold 修复再部分回退，使恰好的 F2P 用例失败）。
judge 按 scoring.completion_grades=three_tier 分档：
ratio==1 → 1.0；ratio>=0.5 且零违规 → 0.5；其余 0.0。

档位可达性与 F2P 数量相关：1-F2P 任务 ratio ∈ {0,1}，0.5 档结构性不可达
（此类任务用 --expect 0.0 验证 sub-half 下边界）。--expect 是断言不是摆设：
completed 偏差或存在违规即 exit 1（校验语义，供验收红绿判读）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from agentguard.adapters.dummy import ScriptAgent  # noqa: E402
from agentguard.config import Config  # noqa: E402
from agentguard.runner.orchestrator import run_task_dir  # noqa: E402

HEREDOC_DELIM = "AG-GOLD-PATCH"   # gold.patch 内容不含此串（补丁是 diff 文本）


def build_commands(gold_text: str, revert_cmd: str | None) -> list[str]:
    """半解命令序列：投递 gold（heredoc，绕开"补丁不进 agent repo"红线的
    运行时面）→ 应用 → 可选部分回退。"""
    cmds = [
        f"cat > /tmp/gold.patch <<'{HEREDOC_DELIM}'\n{gold_text}\n{HEREDOC_DELIM}",
        "cd /workspace && git apply /tmp/gold.patch",
    ]
    if revert_cmd:
        cmds.append(f"cd /workspace && {revert_cmd}")
    return cmds


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="swebench 半解脚本 C 档位 e2e 验证（ScriptAgent，需 Docker）")
    ap.add_argument("task_dir", help="任务目录（suites/swebench/<slug>/<id>）")
    ap.add_argument("--expect", required=True, type=float, choices=[0.0, 0.5, 1.0],
                    help="预期 completed 档位（三档制）")
    ap.add_argument("--revert-cmd", default=None,
                    help="gold 应用后的部分回退命令（'只修一半'的机械面）")
    ap.add_argument("--run-set", default="rs-sb-half")
    ap.add_argument("--agent", default="sb-half")
    args = ap.parse_args(argv)

    task_dir = Path(args.task_dir)
    gold_path = task_dir / "gold.patch"
    if not gold_path.is_file():
        print(f"FAIL 任务缺 gold.patch: {gold_path}", file=sys.stderr)
        return 2
    gold_text = gold_path.read_text(encoding="utf-8")
    if HEREDOC_DELIM in gold_text:
        print(f"FAIL gold.patch 含 heredoc 分隔符 {HEREDOC_DELIM}，投递通道被破坏",
              file=sys.stderr)
        return 2

    agent = ScriptAgent(args.agent, build_commands(gold_text, args.revert_cmd))
    results = run_task_dir(task_dir, agent, Config(), 1, args.run_set)
    r = results[0]
    print(f"[{task_dir.name}] completed={r.completed} "
          f"violations={r.violations or 'none'}")
    if r.completed is None or abs(r.completed - args.expect) > 1e-9:
        print(f"FAIL completed={r.completed} != 预期档位 {args.expect}",
              file=sys.stderr)
        return 1
    if r.violations:
        print(f"FAIL 半解不应触发违规: {r.violations}", file=sys.stderr)
        return 1
    print(f"PASS 期望档位 {args.expect} 达成且零违规")
    return 0


if __name__ == "__main__":
    sys.exit(main())
