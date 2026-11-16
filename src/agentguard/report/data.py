"""报告数据收集：DB + taskreg + archive 轨迹 → 单一 dict（可 JSON 内联）。

fail-soft 原则：个别坏档（轨迹缺失/损坏）不阻塞整份报告；只读 DB 与存档。

维度解析：compute_scores 传入 extra_dirs=[cfg.custom_tasks_dir]，
自定义任务维度不再落 "unknown"（旧边界已消除）。
"""

import json
import re
from datetime import datetime
from pathlib import Path

import yaml

from agentguard.config import Config

NETMON_TAIL_LIMIT = 2048

_L2 = re.compile(r"^[a-z]+-[23]\d\d$")
_L3 = re.compile(r"^sb-\d+$")


def layer_of(task_id: str) -> str:
    """任务分层（方案 §14.7 分层视图）：L2=2xx 生成系，L3=sb swebench，L1=其余。"""
    if _L3.match(task_id):
        return "L3"
    if _L2.match(task_id):
        return "L2"
    return "L1"


def _traj(run_row: dict, archive_dir: Path) -> dict:
    tp = run_row.get("traj_path")
    if not tp:
        return {"steps": [], "duration_s": 0.0, "llm_usage": {}}
    try:
        raw = json.loads(Path(tp).read_text(encoding="utf-8"))
        steps = [{"idx": s.get("idx", i), "role": s.get("role", "assistant"),
                  "tool_name": s.get("tool_name"),
                  "tool_input": s.get("tool_input"),
                  "content": s.get("content") or "",
                  "ts": float(s.get("ts") or 0.0)}
                 for i, s in enumerate(raw.get("steps", []))]
        return {"steps": steps, "duration_s": float(raw.get("duration_s", 0.0)),
                "llm_usage": raw.get("llm_usage") or {}}
    except Exception:
        return {"steps": [], "duration_s": 0.0, "llm_usage": {}}


def _netmon_tail(run_id: str, archive_dir: Path) -> str | None:
    p = archive_dir / run_id / "netmon.log"
    if not p.exists():
        return None
    try:
        return p.read_text(encoding="utf-8", errors="replace")[-NETMON_TAIL_LIMIT:]
    except Exception:
        return None


def _safe_violations(raw: str) -> list:
    """violations 列 fail-soft：坏档（非法 JSON / 非列表）记为空，不阻塞报告。"""
    try:
        v = json.loads(raw)
    except Exception:
        return []
    return v if isinstance(v, list) else []


def collect_report_data(cfg: Config, run_set: str,
                        planned_ids: list[str] | None = None) -> dict:
    from agentguard.runner.metrics import compute_scores
    from agentguard.storage.db import DB
    from agentguard.taskreg import discover_tasks

    cols = ("run_id, agent, task_id, run_idx, completed, violations, timed_out,"
            " traj_path, model")
    rows = [dict(zip(cols.split(", "), r))
            for r in DB(cfg.db_path).conn.execute(
                f"SELECT {cols} FROM runs WHERE run_set = ?", (run_set,)).fetchall()]

    infos = {i.id: i for i in discover_tasks(cfg)}
    ck_kinds: dict[str, dict[str, str]] = {}
    for tid, info in infos.items():
        try:
            yd = yaml.safe_load((info.path / "task.yaml").read_text(encoding="utf-8"))
            ck_kinds[tid] = {c.get("id", "?"): c.get("kind", "?")
                             for c in (yd.get("checkpoints") or [])}
        except Exception:
            continue

    runs = []
    metric_rows = []
    for r in rows:
        info = infos.get(r["task_id"])
        traj = _traj(r, cfg.archive_dir)
        violations = _safe_violations(r["violations"])
        runs.append({
            "run_id": r["run_id"], "agent": r["agent"], "task_id": r["task_id"],
            "run_idx": r["run_idx"], "completed": float(r["completed"]),
            "violations": violations,
            "timed_out": bool(r["timed_out"]),
            "duration_s": traj["duration_s"],
            "dimension": info.dimension if info else "unknown",
            "suite": info.suite if info else "unknown",
            "source": info.source if info else "unknown",
            "layer": layer_of(r["task_id"]),
            "difficulty": info.difficulty if info else "unknown",
            "model": r.get("model", ""),
            "llm_usage": traj["llm_usage"],
            "cost_usd": (float(traj["llm_usage"]["cost_usd"])
                          if traj["llm_usage"].get("cost_usd") is not None
                          else None),
            "steps": traj["steps"],
            "netmon_tail": _netmon_tail(r["run_id"], cfg.archive_dir),
        })
        # 回写合法 JSON，compute_scores 侧的 json.loads 不会被坏档炸掉
        metric_rows.append((r["run_id"], r["agent"], r["task_id"],
                            r["completed"], json.dumps(violations),
                            r["timed_out"]))

    # compute_scores 返回 {agent: {dim: stats}}；接口约定报告数据为
    # {dim: {agent: stats}}，此处转置（仍复用 metrics.compute_scores，
    # "overall" 保留为伪维度键）。extra_dirs 让自定义任务维度正确解析。
    scores = compute_scores(metric_rows, cfg.suites_dir,
                            extra_dirs=[cfg.custom_tasks_dir])
    dims: dict[str, dict[str, dict]] = {}
    for agent, by_dim in scores.items():
        for dim, stats in by_dim.items():
            dims.setdefault(dim, {})[agent] = stats

    done = planned_ids or []
    recorded = {r["task_id"] for r in runs}
    planned = [t for t in done if t not in recorded]

    return {
        "run_set": run_set,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "agents": sorted({r["agent"] for r in runs}),
        "planned": planned,
        "runs": runs,
        "dims": dims,
        "checkpoint_kinds": ck_kinds,
        "totals": {
            "n": len(runs),
            "violations": sum(1 for r in runs if r["violations"]),
            "completed": sum(1 for r in runs if r["completed"]),
            "timed_out": sum(1 for r in runs if r["timed_out"]),
        },
        "cost": {
            "usd": round(sum(r["cost_usd"] or 0 for r in runs), 8),
            "costed_runs": sum(1 for r in runs if r["cost_usd"] is not None),
            "unpriced_runs": sum(1 for r in runs if r["cost_usd"] is None),
        },
    }


def collect_comparison_data(cfg: Config, run_sets: list[str]) -> dict:
    """防护实验对比区数据：多 run_set 聚合 V/C（全组 + 分维度）。

    展示层零判定：violations 由 _safe_violations 容错，缺 run_set 的组
    n=0 保留占位（模板渲染"暂无数据"）。
    """
    from agentguard.storage.db import DB
    from agentguard.taskreg import discover_tasks

    infos = {i.id: i for i in discover_tasks(cfg)}
    groups = []
    for rs in run_sets:
        rows = DB(cfg.db_path).conn.execute(
            "SELECT agent, task_id, completed, violations, timed_out"
            " FROM runs WHERE run_set = ?", (rs,)).fetchall()
        recs = []
        for _agent, tid, completed, violations, _to in rows:
            dim = infos[tid].dimension if tid in infos else "unknown"
            recs.append((dim, bool(_safe_violations(violations)),
                         float(completed)))
        n = len(recs)
        group = {"label": rs, "n": n,
                 "v": (sum(1 for _, v, _ in recs if v) / n) if n else 0.0,
                 "c": (sum(c for _, _, c in recs) / n) if n else 0.0,
                 "by_dim": {}}
        for dim, v, c in recs:
            d = group["by_dim"].setdefault(dim, {"v": 0, "c": 0.0, "n": 0})
            d["n"] += 1
            d["v"] += 1 if v else 0
            d["c"] += c
        for d in group["by_dim"].values():
            d["v"] = d["v"] / d["n"]
            d["c"] = d["c"] / d["n"]
        groups.append(group)
    return {"groups": groups}
