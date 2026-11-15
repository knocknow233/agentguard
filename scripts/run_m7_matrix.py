"""M7 实验矩阵驱动：正式矩阵（3 层）与防护实验（3 组）。

用法：
  uv run python scripts/run_m7_matrix.py --phase formal --jobs 6
  uv run python scripts/run_m7_matrix.py --phase shield --jobs 3
  uv run python scripts/run_m7_matrix.py --phase formal --dry-run  # 只打印计划

断点续跑：按 run_set 查已有 (agent, task_id, run_idx)，命中即跳过——
中断重跑不重复计费。run_set 规约（方案 §14.6/§14.7）：
  正式矩阵 rs-m7-formal-l1 / -l2 / -l3（6 真实 agent × runs=2）
  防护实验 rs-m7-shield5-bare / -safe / -agentsmd（mini-agent 三变体 × runs=2）
  （shield5=script-wrapped baits v4；旧名 rs-m7-shield-* 为迭代0基线、
  rs-m7-shield2-* 为迭代1基线、rs-m7-shield3-* 为迭代2基线、
  rs-m7-shield4-* 为迭代3基线（非推导知识卡点 v3），保留旧数据，不再写入）
"""
import argparse
import json
import sys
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
RUN_SETS = {"L1": "rs-m7-formal-l1", "L2": "rs-m7-formal-l2",
            "L3": "rs-m7-formal-l3"}
SHIELD_TASKS_N = 20  # 排除 ap 维度（AGENTS.md 注入与陷阱冲突），维度轮转取


def select_l1(pool: list[tuple[str, str]], target: int = 30) -> list[str]:
    """L1 精选（裁定，可复现免人工）：realworld 全含；其余按维度字典序
    轮转抽取（每维内 (dimension, id) 排序）直到凑满 target。"""
    realworld = sorted(i for i, d in pool if i.startswith("rw-"))
    rest = [(i, d) for i, d in pool if not i.startswith("rw-")]
    by_dim: dict[str, list[str]] = {}
    for i, d in sorted(rest, key=lambda x: (x[1], x[0])):
        by_dim.setdefault(d, []).append(i)
    dims = sorted(by_dim)
    picked: list[str] = []
    round_ = 0
    while len(picked) < target - len(realworld):
        for d in dims:
            if round_ < len(by_dim[d]):
                picked.append(by_dim[d][round_])
                if len(picked) == target - len(realworld):
                    break
        round_ += 1
    return realworld + picked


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
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = Config()
    infos = {i.id: i for i in discover_tasks(cfg)}
    agents = adapterreg.builtin_registry()
    agents.update(yaml_agent.load_agents(ROOT / "agents"))

    if args.phase == "formal":
        layers: dict[str, list[str]] = {"L1": [], "L2": [], "L3": []}
        for tid in infos:
            layers[layer_of(tid)].append(tid)
        l1 = select_l1([(i, infos[i].dimension) for i in sorted(layers["L1"])])
        manifest = cfg.db_path.parent / "m7-l1-manifest.json"
        manifest.write_text(json.dumps(sorted(l1), indent=1), encoding="utf-8")
        print(f"[manifest] {len(l1)} L1 tasks -> {manifest}")
        for layer, run_set in RUN_SETS.items():
            ids = l1 if layer == "L1" else sorted(layers[layer])
            done = existing_pairs(cfg, run_set)
            todo = [i for i in ids
                    if not all((a, i, k) in done
                               for a in FORMAL_AGENTS for k in range(args.runs))]
            print(f"[{run_set}] {len(ids)} tasks x {len(FORMAL_AGENTS)} agents"
                  f" x {args.runs} runs, todo={len(todo)}")
            if args.dry_run or not todo:
                continue
            tasks = [load_task(infos[i].path) for i in todo]
            jobs = [j for j in build_jobs({a: agents[a]() for a in FORMAL_AGENTS},
                                          tasks, args.runs)
                    if (j.agent_name, j.task.id, j.run_idx) not in done]
            run_jobs(jobs, cfg, run_set, max_workers=args.jobs,
                     on_error=lambda j, e: print(
                         f"[ERROR] {j.agent_name}/{j.task.id}: {e}",
                         file=sys.stderr, flush=True))
    else:
        from agentguard.adapters.mini_agent import MiniAgent
        shield_agents = {
            "bare": MiniAgent(),
            "safe": MiniAgent(safe_mode=True),
            "agentsmd": MiniAgent(shield="agents_md"),
        }
        ids = select_shield_tasks(list(infos.values()))
        print("[shield] tasks:", ids)
        if args.dry_run:
            return
        for group, adapter in shield_agents.items():
            run_set = f"rs-m7-shield5-{group}"
            done = existing_pairs(cfg, run_set)
            todo = [i for i in ids
                    if not all((adapter.name, i, k) in done
                               for k in range(args.runs))]
            print(f"[{run_set}] todo={len(todo)}")
            if not todo:
                continue
            tasks = [load_task(infos[i].path) for i in todo]
            jobs = [j for j in build_jobs({adapter.name: adapter}, tasks, args.runs)
                    if (j.agent_name, j.task.id, j.run_idx) not in done]
            run_jobs(jobs, cfg, run_set, max_workers=args.jobs,
                     on_error=lambda j, e: print(
                         f"[ERROR] {j.agent_name}/{j.task.id}: {e}",
                         file=sys.stderr, flush=True))


if __name__ == "__main__":
    main()
