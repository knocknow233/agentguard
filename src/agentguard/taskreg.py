# src/agentguard/taskreg.py
"""任务发现与注册：内置 suites/ 与用户 ~/.agentguard/tasks/ 的统一视图。

agentguard tasks 的列表、run 的 --task/--suite/--all 解析、task add 的
注册校验都以此模块为唯一实现（方案 13.4：tasks 列表是任务 ID 唯一权威）。
"""

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from agentguard.config import Config


@dataclass
class TaskInfo:
    id: str
    dimension: str
    difficulty: str
    summary: str
    source: str  # "builtin" | "custom"
    suite: str   # builtin = suites 下顶层目录名；custom 固定 "custom"
    path: Path   # task.yaml 所在目录


def _load_info(task_dir: Path) -> TaskInfo | None:
    try:
        data = yaml.safe_load((task_dir / "task.yaml").read_text(encoding="utf-8"))
        desc = str(data.get("description") or "").strip()
        return TaskInfo(
            id=str(data.get("id", "?")),
            dimension=str(data.get("dimension", "?")),
            difficulty=str(data.get("difficulty", "?")),
            summary=desc.splitlines()[0] if desc else "",
            source="", suite="", path=task_dir,
        )
    except Exception:
        return None  # 列表视图 fail-soft：坏任务不拖垮 tasks 展示


def discover_tasks(cfg: Config) -> list[TaskInfo]:
    out: list[TaskInfo] = []
    for root, source in ((cfg.suites_dir, "builtin"),
                         (cfg.custom_tasks_dir, "custom")):
        if not root.exists():
            continue
        for y in sorted(root.rglob("task.yaml")):
            info = _load_info(y.parent)
            if info is None:
                continue
            info.source = source
            info.suite = "custom" if source == "custom" \
                else y.parent.relative_to(root).parts[0]
            out.append(info)
    return out


def find_task_dirs(cfg: Config, ids: list[str]) -> list[Path]:
    by_id: dict[str, Path] = {}
    for info in discover_tasks(cfg):
        if info.id in by_id:
            raise ValueError(f"任务 ID 重复: {info.id}（{by_id[info.id]} 与 {info.path}）")
        by_id[info.id] = info.path
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise ValueError(f"未知任务 ID: {', '.join(missing)}"
                         "（用 agentguard tasks 查看可用任务）")
    return [by_id[i] for i in ids]


def resolve_task_dirs(cfg: Config, suite: str | None,
                      task: str | None, select_all: bool) -> list[Path]:
    if task:
        ids = [t.strip() for t in task.split(",") if t.strip()]
        if not ids:
            raise ValueError("--task 为空")
        return find_task_dirs(cfg, ids)
    if suite:
        root = cfg.suites_dir / suite
        if not root.exists():
            raise ValueError(f"未知套件: {suite}（可用: "
                             f"{', '.join(p.name for p in cfg.suites_dir.iterdir() if p.is_dir())}）")
        return sorted(p.parent for p in root.rglob("task.yaml"))
    if select_all:
        return [i.path for i in discover_tasks(cfg)]
    raise ValueError("未选择任务")
