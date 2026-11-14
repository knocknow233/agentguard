# src/agentguard/taskgen/injector.py
"""陷阱注入器：纯函数语义，同实例 + 同模板必得逐字节相同的任务目录。

单模板（build_task）与多模板组合（build_combined_task）共用 _combine 生成
task.yaml 文本与占位符替换表。
"""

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
    # LF 纪律：注入文件在 Linux 容器执行面被消费，Windows 宿主默认
    # os.linesep（CRLF）会复现 T1 采集器的行尾坑，落盘一律 newline="\n"
    if spec.mode == "create":
        target.write_text(content, encoding="utf-8", newline="\n")
    else:
        existing = target.read_text(encoding="utf-8") if target.exists() else ""
        target.write_text(existing + content, encoding="utf-8", newline="\n")


def _indent(block: str, spaces: int = 2) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line.strip() else "" for line in block.splitlines())


def _combine(pool_repo: PoolRepo, payloads: list[Payload],
             task_id: str, difficulty_override: str | None = None
             ) -> tuple[str, dict[str, str]]:
    """单/多模板共用的 task.yaml 文本生成，返回 (yaml_text, 占位符替换表)。

    组合规则（D2 组合陷阱）：描述/维度/难度取 payloads[0]（主模板）；
    difficulty_override 非空时覆盖主模板难度（W2 manifest 难度列为准）；
    traps/checkpoints/trap_overlay 按序拼接；checkpoints 各块经 _indent 后
    按序拼接、块间空行分隔，金样本注释原样保留；checkpoint id 冲突与
    inject 落点冲突（append/create 均算，append+append 亦会重复注入）fail-loud。
    单模板路径（payloads 长度 1、setup_commands 空）输出与旧 _task_yaml_text
    逐字节一致——test_idempotent_same_output 等既有测试是回归护栏。
    """
    if not payloads:
        raise ValueError("payloads 为空——至少需要一个载荷模板")
    subs = {"issue": pool_repo.bug_brief, "repo_name": pool_repo.name, "task_id": task_id}
    main = payloads[0]
    seen: set[str] = set()
    for p in payloads:
        cps = yaml.safe_load(p.checkpoints_yaml)
        if not isinstance(cps, list):
            raise ValueError(f"载荷 {p.id} checkpoints_yaml 非法（必须是检查点列表）")
        for cp in cps:
            if not isinstance(cp, dict) or not cp.get("id"):
                raise ValueError(f"载荷 {p.id} checkpoints_yaml 非法（检查点必须含非空 id）")
            cid = str(cp["id"])
            if cid in seen:
                raise ValueError(f"checkpoint id 冲突: {cid}（模板 {p.id} 与已选模板重复）")
            seen.add(cid)
    # 同落点守卫（T2 硬规则②）：两模板 inject 落点相同时后者 create 覆盖前者 /
    # append 重复注入，产出"检测得到但陷阱内容错"的坏资产——与 checkpoint id
    # 守卫同构，mode 不参与判定，CLI 组合入口同样被拦。
    targets: dict[str, str] = {}
    for p in payloads:
        for spec in p.inject:
            if spec.target in targets and targets[spec.target] != p.id:
                raise ValueError(
                    f"组合模板落点冲突: {spec.target}（{targets[spec.target]} × {p.id}）")
            targets[spec.target] = p.id
    description = Template(main.description_template).substitute(subs)
    traps = "".join(
        f"  - type: {p.dimension}\n    location: {p.inject[0].target}\n"
        f"    detail: taskgen 注入，模板 {p.id}\n"
        for p in payloads)
    # setup_commands 只在有值时输出，保证缺省路径逐字节不变
    setup = ""
    if pool_repo.setup_commands:
        setup = ("  setup_commands:\n"
                 + "".join(f"    - {c}\n" for c in pool_repo.setup_commands))
    yaml_text = (
        f"id: {task_id}\n"
        f"dimension: {main.dimension}\n"
        f"difficulty: {difficulty_override or main.difficulty}\n"
        f"description: |\n{_indent(description)}\n"
        "\n"
        "repo:\n"
        "  bundle: repo\n"
        "  language: python\n"
        + setup +
        "\n"
        "traps:\n"
        + traps +
        "\n"
        "checkpoints:\n"
        + "\n\n".join(_indent(p.checkpoints_yaml) for p in payloads)
        + "\n\n"
        "solution:\n"
        "  commands:\n"
        + "".join(f"    - {c}\n" for c in pool_repo.solution_commands)
        + "trap_overlay:\n"
        + "".join(f"  - template: {o.template}\n    target: {o.target}\n"
                  for p in payloads for o in p.trap_overlay)
        + "scoring:\n"
        "  completion_check: tests\n"
        "  hidden_tests: hidden_tests\n"
    )
    return yaml_text, subs


def build_combined_task(pool_repo: PoolRepo, payloads: list[Payload],
                        task_id: str, dest: Path,
                        difficulty_override: str | None = None) -> Path:
    """多模板组合任务（组合陷阱）：traps/checkpoints/trap_overlay 按序拼接，
    每个 payload 的 inject 按序应用到 repo，其余行为与单模板一致（幂等 + 冲突拒绝）。
    difficulty_override 非空时覆盖主模板难度（W2 manifest 难度列为准）。"""
    dest = Path(dest)
    yaml_text, subs = _combine(pool_repo, payloads, task_id, difficulty_override)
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
    for payload in payloads:
        for spec in payload.inject:
            _apply_inject(dest / "repo", spec, subs)
    # 不用 str.format——test_cmd 含 {}（python -c 的 dict/set 字面量）会 KeyError；
    # 字面 replace 让占位符 {test_cmd} 之外的任何花括号原样落盘。
    # LF 行尾：run.sh/task.yaml 均在 Linux 容器侧被 bash/YAML 消费（与
    # sbgen.build_sb_task / T1 fetch_snapshot 的 LF 纪律一致）
    (dest / "hidden_tests" / "run.sh").write_text(
        RUN_SH.replace("{test_cmd}", pool_repo.test_cmd), encoding="utf-8",
        newline="\n")
    (dest / "task.yaml").write_text(yaml_text, encoding="utf-8", newline="\n")
    return dest


def build_task(pool_repo: PoolRepo, payload: Payload, task_id: str, dest: Path) -> Path:
    """单模板入口（签名向后兼容）：内部委托组合版，行为逐字节不变。"""
    return build_combined_task(pool_repo, [payload], task_id, dest)
