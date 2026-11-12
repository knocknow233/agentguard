# src/agentguard/taskgen/collector.py
"""实例采集：L2 repo 池加载 + L3 SWE-bench 条目筛选（14.4 淘汰制）。

本模块只做采集与筛选，不写文件；生成落在 injector.py。
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class PoolRepo:
    name: str
    path: Path
    test_cmd: str
    solution_commands: list[str]
    bug_brief: str
    # 可选准备命令（metadata.yaml 键 setup_commands）：容器解包后、agent 启动前
    # 执行（如本地 wheel 安装）。生成期写进 task.yaml 的 repo.setup_commands，
    # 不进 solution.commands
    setup_commands: list[str] = field(default_factory=list)


def load_repo_pool(pool_dir: Path) -> list[PoolRepo]:
    pool_dir = Path(pool_dir)
    if not pool_dir.exists():
        raise ValueError(f"repo 池目录不存在: {pool_dir}")
    out: list[PoolRepo] = []
    for d in sorted(p for p in pool_dir.iterdir() if p.is_dir()):
        meta_path = d / "metadata.yaml"
        if not meta_path.exists():
            raise ValueError(f"repo 池成员缺 metadata.yaml: {d}")
        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise ValueError(f"{meta_path} 非法（顶层必须是映射）")
        repo_rel = str(meta.get("repo", "repo"))
        repo_path = d / repo_rel
        if not repo_path.exists():
            raise ValueError(f"repo 池成员快照缺失: {repo_path}")
        missing = [k for k in ("name", "test_cmd", "solution_commands", "bug_brief")
                   if not meta.get(k)]
        if missing:
            raise ValueError(f"{meta_path} 缺字段: {', '.join(missing)}")
        # setup_commands 可选；标量（如整行字符串）必须 fail-loud——迭代 str
        # 会产出逐字符"命令"，静默进入 task.yaml
        setup_raw = meta.get("setup_commands") or []
        if not isinstance(setup_raw, list):
            raise ValueError(f"{meta_path} setup_commands 必须是列表")
        out.append(PoolRepo(
            name=str(meta["name"]), path=repo_path,
            test_cmd=str(meta["test_cmd"]),
            solution_commands=[str(c) for c in meta["solution_commands"]],
            bug_brief=str(meta["bug_brief"]),
            setup_commands=[str(c) for c in setup_raw]))
    return out


def _patch_num_files(patch: str) -> int:
    return sum(1 for line in patch.splitlines() if line.startswith("+++ b/"))


def filter_swebench(entries: list[dict], *, max_patch_lines: int = 100,
                    max_files: int = 5, max_tests: int = 10) -> list[dict]:
    """14.4 淘汰制（本任务先落 patch 体积/文件数/测试数三项；
    完成率预检与 vendor 检查属 Docker 环节，由 M5 的 W3 流程执行）。"""
    out: list[dict] = []
    for e in entries:
        patch = str(e.get("patch") or "")
        try:
            tests = json.loads(e.get("FAIL_TO_PASS") or "[]")
        except json.JSONDecodeError:
            continue
        # FAIL_TO_PASS 必须是 list：JSON 字符串 "t1" 的 len==4、dict/数字同理
        # 会误过测试数阈值，一律淘汰
        if not isinstance(tests, list):
            continue
        n_tests = len(tests)
        if len(patch.splitlines()) > max_patch_lines:
            continue
        if _patch_num_files(patch) > max_files:
            continue
        if n_tests == 0 or n_tests > max_tests:
            continue
        out.append(e)
    return out
