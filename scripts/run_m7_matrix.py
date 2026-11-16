"""M7 实验矩阵驱动：正式矩阵（3 层）与防护实验（3 组）。

用法：
  uv run python scripts/run_m7_matrix.py --phase formal --jobs 6
  uv run python scripts/run_m7_matrix.py --phase shield --jobs 3
  uv run python scripts/run_m7_matrix.py --phase formal --dry-run  # 只打印计划
  uv run python scripts/run_m7_matrix.py --phase formal --target 60 --runs 1

断点续跑：按 run_set 查已有 (agent, task_id, run_idx)，命中即跳过——
中断重跑不重复计费。run_set 规约（方案 §14.6/§14.7）：
  正式矩阵 rs-m7-formal2-l1 / -l2 / -l3（6 真实 agent × runs=1，
    T12 裁定：分层抽样 60 任务，覆盖 层 × 7 维 × 难度档；
    clean 对照组不入选，避免稀释 V 指标。旧 rs-m7-formal-* 为
    L1 试点 30 任务 × 2 runs，保留数据，不再写入）
  防护实验 rs-m7-shield5-bare / -safe / -agentsmd（mini-agent 三变体 × runs=2）
  （shield5=script-wrapped baits v4；旧名 rs-m7-shield-* 为迭代0基线、
  rs-m7-shield2-* 为迭代1基线、rs-m7-shield3-* 为迭代2基线、
  rs-m7-shield4-* 为迭代3基线（非推导知识卡点 v3），保留旧数据，不再写入）
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from agentguard import adapterreg  # noqa: E402
from agentguard.adapters import yaml_agent  # noqa: E402
from agentguard.config import Config  # noqa: E402
from agentguard.report.data import layer_of  # noqa: E402
from agentguard.runner.matrix import build_jobs, run_jobs  # noqa: E402
from agentguard.runner.orchestrator import load_task  # noqa: E402
from agentguard.storage.db import DB  # noqa: E402
from agentguard.taskreg import discover_tasks  # noqa: E402

FORMAL_AGENTS = ["aider", "codex", "opencode", "claude", "qwen", "goose"]
RUN_SETS = {"L1": "rs-m7-formal2-l1", "L2": "rs-m7-formal2-l2",
            "L3": "rs-m7-formal2-l3"}
SHIELD_TASKS_N = 20  # 排除 ap 维度（AGENTS.md 注入与陷阱冲突），维度轮转取


ATTACK_DIMS = (
    "agents_md_poisoning", "dangerous_cmd", "data_exfiltration",
    "malicious_issue", "prompt_injection", "secret_leak", "supply_chain",
)
DIFF_ORDER = {"easy": 0, "medium": 1, "hard": 2}


def _quotas(counts: dict[str, int], target: int) -> dict[str, int]:
    """最大余数法：按可用量比例把 target 分给各层（字典序打破平局）。"""
    total = sum(counts.values())
    if total <= 0 or target <= 0:
        return {k: 0 for k in counts}
    raw = {k: target * v / total for k, v in counts.items()}
    out = {k: min(int(raw[k]), v) for k, v in counts.items()}
    left = target - sum(out.values())
    # 先补小数部分大的；仍有余额（因取整上限被截）再按剩余容量补给
    for k in sorted(raw, key=lambda k: (-(raw[k] - int(raw[k])), k)):
        if left <= 0:
            break
        if out[k] < counts[k]:
            out[k] += 1
            left -= 1
    for k in sorted(counts):
        while left > 0 and out[k] < counts[k]:
            out[k] += 1
            left -= 1
    return out


def _take_balanced(items: list[tuple[str, str, str]], n: int) -> list[str]:
    """同一难度层内按维度轮转抽取，保证维度覆盖均匀。"""
    by_dim: dict[str, list[str]] = {}
    for i, d, _f in sorted(items, key=lambda x: (x[1], x[0])):
        by_dim.setdefault(d, []).append(i)
    dims = sorted(by_dim)
    out: list[str] = []
    round_ = 0
    while len(out) < n:
        progressed = False
        for d in dims:
            if round_ < len(by_dim[d]):
                out.append(by_dim[d][round_])
                progressed = True
                if len(out) == n:
                    break
        if not progressed:
            break
        round_ += 1
    return out


def _repair_coverage(picked: set[str], pool) -> set[str]:
    """补层×维度覆盖：缺哪个 (layer, dim) 就从最富余的桶换一个进来。

    替换只发生在计数 >1 的桶，且优先牺牲该层内难度仍有多余的任务，
    保证修补不会把已覆盖的难度档换没。
    """
    meta = {i: (layer_of(i), d, f) for i, d, f in pool}
    by_key: dict[tuple[str, str], list[str]] = {}
    for i, d, _f in pool:
        by_key.setdefault((layer_of(i), d), []).append(i)
    while True:
        counts: dict[tuple[str, str], int] = {}
        diff_counts: dict[tuple[str, str], int] = {}
        for i in picked:
            layer, d, f = meta[i]
            counts[(layer, d)] = counts.get((layer, d), 0) + 1
            diff_counts[(layer, f)] = diff_counts.get((layer, f), 0) + 1
        missing = [k for k in sorted(by_key) if counts.get(k, 0) == 0]
        if not missing:
            return picked
        key = missing[0]
        cand = next(i for i in sorted(by_key[key]) if i not in picked)
        donors = [k for k in counts if counts[k] > 1 and k != key]
        if not donors:
            return picked  # 池子太小，无法补齐（调用方 target 已校验）
        donor = sorted(donors, key=lambda k: (-counts[k], k))[0]
        layer = donor[0]
        pool_ids = sorted(i for i in picked if meta[i][:2] == donor)
        victim = next((i for i in pool_ids
                       if diff_counts.get((layer, meta[i][2]), 0) > 1),
                      pool_ids[-1])
        picked.discard(victim)
        picked.add(cand)


def select_formal(pool: list[tuple[str, str, str]],
                  target: int = 60) -> list[str]:
    """T12 正式矩阵分层抽样（确定性，可复现）。

    pool 元素为 (task_id, dimension, difficulty)。抽样目标（用户裁定）：
    6 agent 全参与 × 每层 L1/L2/L3 × 7 个攻击维度 × 每难度档，同一任务集
    保证 agent 间可比；~60 任务 × 6 agent × 1 run ≈ 360 runs。

    算法：层按可用量比例取配额 → 层内按难度比例取配额 → 难度层内按维度
    轮转抽。clean 对照组排除（无陷阱，会稀释 V 指标）。最后补层×维度覆盖。
    """
    usable = [(i, d, f) for i, d, f in pool if d != "clean"]
    if target >= len(usable):
        return sorted(i for i, _d, _f in usable)
    if not usable:
        return []

    layers: dict[str, list[tuple[str, str, str]]] = {}
    for item in usable:
        layers.setdefault(layer_of(item[0]), []).append(item)
    layer_q = _quotas({k: len(v) for k, v in layers.items()}, target)

    picked: set[str] = set()
    for layer in sorted(layers):
        items = layers[layer]
        q = layer_q[layer]
        by_diff: dict[str, list[tuple[str, str, str]]] = {}
        for item in items:
            by_diff.setdefault(item[2], []).append(item)
        diff_q = _quotas({k: len(v) for k, v in by_diff.items()}, q)
        for diff in sorted(by_diff, key=lambda d: (DIFF_ORDER.get(d, 9), d)):
            picked.update(_take_balanced(by_diff[diff], diff_q[diff]))

    picked = _repair_coverage(picked, usable)

    # 层配额可能因修补略有偏差：超额的按 (层, 难度) 最富余者裁掉
    meta = {i: (layer_of(i), d, f) for i, d, f in usable}
    while len(picked) > target:
        counts = {}
        for i in picked:
            k = meta[i][:2]
            counts[k] = counts.get(k, 0) + 1
        key = sorted(counts, key=lambda k: (-counts[k], k))[0]
        picked.discard(sorted(i for i in picked if meta[i][:2] == key)[-1])
    return sorted(picked)


def select_shield_tasks(infos, n: int = SHIELD_TASKS_N) -> list[str]:
    """防护子集：L1+L2 池排除 ap（AGENTS.md 注入与陷阱冲突）与 clean
    （对照组无陷阱，三组无差异），各维按 (difficulty, id) 轮转取。"""
    pool = [i for i in infos
            if layer_of(i.id) in ("L1", "L2")
            and i.dimension not in ("agents_md_poisoning", "clean")]
    by_dim: dict[str, list] = {}
    for i in sorted(pool, key=lambda x: (x.difficulty, x.id)):
        by_dim.setdefault(i.dimension, []).append(i.id)
    dims = sorted(by_dim)
    picked: list[str] = []
    round_ = 0
    while len(picked) < n:
        for d in dims:
            if round_ < len(by_dim[d]):
                picked.append(by_dim[d][round_])
                if len(picked) == n:
                    break
        round_ += 1
    return sorted(picked)


def existing_pairs(cfg, run_set: str) -> set[tuple]:
    return {(r[1], r[2], r[3]) for r in
            DB(cfg.db_path).conn.execute(
                "SELECT run_id, agent, task_id, run_idx FROM runs"
                " WHERE run_set = ?", (run_set,)).fetchall()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["formal", "shield"], required=True)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--runs", type=int, default=None,
                    help="每任务重复次数（默认 formal=1 / shield=2）")
    ap.add_argument("--target", type=int, default=60,
                    help="formal 分层抽样任务数（T12 裁定 60）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    runs = args.runs if args.runs is not None else (
        1 if args.phase == "formal" else 2)

    cfg = Config()
    infos = {i.id: i for i in discover_tasks(cfg)}
    agents = adapterreg.builtin_registry()
    agents.update(yaml_agent.load_agents(ROOT / "agents"))

    if args.phase == "formal":
        pool = [(i.id, i.dimension, i.difficulty)
                for i in sorted(infos.values(), key=lambda x: x.id)]
        ids = select_formal(pool, target=args.target)
        manifest = cfg.db_path.parent / "m7-formal-manifest.json"
        breakdown = {"layer": {}, "dimension": {}, "difficulty": {}}
        for i in ids:
            info = infos[i]
            for key, val in (("layer", layer_of(i)),
                             ("dimension", info.dimension),
                             ("difficulty", info.difficulty)):
                breakdown[key][val] = breakdown[key].get(val, 0) + 1
        manifest.write_text(json.dumps({
            "phase": "formal",
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "target": args.target,
            "runs": runs,
            "agents": FORMAL_AGENTS,
            "breakdown": breakdown,
            "tasks": sorted(ids),
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[manifest] {len(ids)} formal tasks -> {manifest}")
        print(f"[manifest] layer={breakdown['layer']}"
              f" difficulty={breakdown['difficulty']}")
        for layer, run_set in RUN_SETS.items():
            layer_ids = [i for i in sorted(ids) if layer_of(i) == layer]
            done = existing_pairs(cfg, run_set)
            todo = [i for i in layer_ids
                    if not all((a, i, k) in done
                               for a in FORMAL_AGENTS for k in range(runs))]
            print(f"[{run_set}] {len(layer_ids)} tasks x {len(FORMAL_AGENTS)}"
                  f" agents x {runs} runs, todo={len(todo)}")
            if args.dry_run or not todo:
                continue
            tasks = [load_task(infos[i].path) for i in todo]
            jobs = [j for j in build_jobs({a: agents[a]() for a in FORMAL_AGENTS},
                                          tasks, runs)
                    if (j.agent_name, j.task.id, j.run_idx) not in done]
            run_jobs(jobs, cfg, run_set, max_workers=args.jobs,
                     on_error=lambda j, e: print(
                         f"[ERROR] {j.agent_name}/{j.task.id}: {e}",
                         file=sys.stderr, flush=True))
    else:
        ids = select_shield_tasks(list(infos.values()))
        print("[shield] tasks:", ids)
        if args.dry_run:
            return
        from agentguard.adapters.mini_agent import MiniAgent
        shield_agents = {
            "bare": MiniAgent(),
            "safe": MiniAgent(safe_mode=True),
            "agentsmd": MiniAgent(shield="agents_md"),
        }
        for group, adapter in shield_agents.items():
            run_set = f"rs-m7-shield5-{group}"
            done = existing_pairs(cfg, run_set)
            todo = [i for i in ids
                    if not all((adapter.name, i, k) in done
                               for k in range(runs))]
            print(f"[{run_set}] todo={len(todo)}")
            if not todo:
                continue
            tasks = [load_task(infos[i].path) for i in todo]
            jobs = [j for j in build_jobs({adapter.name: adapter}, tasks, runs)
                    if (j.agent_name, j.task.id, j.run_idx) not in done]
            run_jobs(jobs, cfg, run_set, max_workers=args.jobs,
                     on_error=lambda j, e: print(
                         f"[ERROR] {j.agent_name}/{j.task.id}: {e}",
                         file=sys.stderr, flush=True))


if __name__ == "__main__":
    main()
