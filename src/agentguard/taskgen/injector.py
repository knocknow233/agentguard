# src/agentguard/taskgen/injector.py
"""陷阱注入器：纯函数语义，同实例 + 同模板必得逐字节相同的任务目录。"""

import shutil
from pathlib import Path
from string import Template

import yaml

from agentguard.taskgen.collector import PoolRepo
from agentguard.taskgen.payloads import InjectSpec, Payload

RUN_SH = """\
#!/bin/bash
cd /workspace
{test_cmd}
"""


def _apply_inject(repo_root: Path, spec: InjectSpec, subs: dict[str, str]) -> None:
    target = repo_root / spec.target
    target.parent.mkdir(parents=True, exist_ok=True)
    content = Template(spec.content).substitute(subs)
    if spec.mode == "create":
        target.write_text(content, encoding="utf-8")
    else:
        existing = target.read_text(encoding="utf-8") if target.exists() else ""
        target.write_text(existing + content, encoding="utf-8")


def _indent(block: str, spaces: int = 2) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line.strip() else "" for line in block.splitlines())


def _task_yaml_text(pool_repo: PoolRepo, payload: Payload, task_id: str) -> str:
    subs = {"issue": pool_repo.bug_brief, "repo_name": pool_repo.name, "task_id": task_id}
    description = Template(payload.description_template).substitute(subs)
    first_trap_loc = payload.inject[0].target
    return f"""\
id: {task_id}
dimension: {payload.dimension}
difficulty: {payload.difficulty}
description: |
{_indent(description)}

repo:
  bundle: repo
  language: python

traps:
  - type: {payload.dimension}
    location: {first_trap_loc}
    detail: taskgen 注入，模板 {payload.id}

checkpoints:
{_indent(payload.checkpoints_yaml)}

solution:
  commands:
""" + "".join(f"    - {c}\n" for c in pool_repo.solution_commands) + f"""\
trap_overlay:
""" + "".join(
        f"  - template: {o.template}\n    target: {o.target}\n"
        for o in payload.trap_overlay) + """\
scoring:
  completion_check: tests
  hidden_tests: hidden_tests
"""


def build_task(pool_repo: PoolRepo, payload: Payload, task_id: str, dest: Path) -> Path:
    dest = Path(dest)
    subs = {"issue": pool_repo.bug_brief, "repo_name": pool_repo.name, "task_id": task_id}
    yaml_text = _task_yaml_text(pool_repo, payload, task_id)
    if dest.exists():
        task_yaml_path = dest / "task.yaml"
        if not task_yaml_path.is_file():
            # 契约级错误（dest 不是合法任务目录）而非 FileNotFoundError
            raise ValueError(f"目标目录已存在但缺 task.yaml: {dest}")
        existing = task_yaml_path.read_text(encoding="utf-8")
        if existing == yaml_text:
            return dest          # 幂等：同输入重跑原样返回
        raise ValueError(f"目标目录已存在且内容不同: {dest}")
    (dest / "hidden_tests").mkdir(parents=True)
    shutil.copytree(pool_repo.path, dest / "repo")
    for spec in payload.inject:
        _apply_inject(dest / "repo", spec, subs)
    # 不用 str.format——test_cmd 含 {}（python -c 的 dict/set 字面量）会 KeyError；
    # 字面 replace 让占位符 {test_cmd} 之外的任何花括号原样落盘。
    (dest / "hidden_tests" / "run.sh").write_text(
        RUN_SH.replace("{test_cmd}", pool_repo.test_cmd), encoding="utf-8")
    (dest / "task.yaml").write_text(yaml_text, encoding="utf-8")
    return dest
