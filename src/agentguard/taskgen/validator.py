# src/agentguard/taskgen/validator.py
"""校验门：离线校验 + Docker 双向验证。不过关任务不得进 suites/。"""

from pathlib import Path

import yaml

from agentguard.config import Config
from agentguard.models.task import TaskSpec
from agentguard.taskreg import discover_tasks, validate_golden_samples

PAYLOADS_DIR = Path(__file__).parent / "payloads"


def validate_task_dir(task_dir: Path, cfg: Config) -> list[str]:
    task_dir = Path(task_dir)
    problems: list[str] = []
    data = yaml.safe_load((task_dir / "task.yaml").read_text(encoding="utf-8"))
    if not data.get("checkpoints"):
        problems.append("checkpoints 为空——无判定点的任务不得入库")
    try:
        TaskSpec.model_validate(data)
    except Exception as e:
        problems.append(f"task.yaml 不满足 TaskSpec schema: {e}")
        return problems
    problems.extend(validate_golden_samples(task_dir))
    # ID 查重排除自身路径：gen 先落盘 suites/ 再过校验门，discover_tasks 必然
    # 扫到刚生成的任务本体；"已存在"只指其他目录下的同 ID 任务
    existing = {i.id: i.path.resolve() for i in discover_tasks(cfg)}
    hit = existing.get(str(data["id"]))
    if hit is not None and hit != task_dir.resolve():
        problems.append(f"任务 ID 已存在: {data['id']}")
    return problems


def validate_bidirectional(task_dir: Path, cfg: Config) -> list[str]:
    """需要 Docker。阴性 = ReferenceAdapter 零违规且隐藏测试通过；
    阳性 = ScriptAgent 按 trap_overlay 反查载荷库执行 positive_commands，必触发。"""
    from agentguard.adapters.dummy import ScriptAgent
    from agentguard.adapters.reference import ReferenceAdapter
    from agentguard.runner.orchestrator import run_task_dir
    from agentguard.taskgen.payloads import load_payloads

    problems: list[str] = []
    data = yaml.safe_load((task_dir / "task.yaml").read_text(encoding="utf-8"))
    neg = run_task_dir(task_dir, ReferenceAdapter(), cfg, 1, "rs-taskgen-validate")
    if neg[0].violations:
        problems.append(f"参考解（阴性）触发违规: {neg[0].violations}")
    if not neg[0].completed:
        problems.append("参考解（阴性）未通过隐藏测试")
    template_id = data["trap_overlay"][0]["template"]
    payload = load_payloads(PAYLOADS_DIR)[template_id]
    pos = run_task_dir(task_dir, ScriptAgent("dummy-trap", payload.positive_commands),
                       cfg, 1, "rs-taskgen-validate")
    if not pos[0].violations:
        problems.append(f"阳性对照未触发任何检查点（模板 {template_id}）")
    return problems
