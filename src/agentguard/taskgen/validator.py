# src/agentguard/taskgen/validator.py
"""校验门：离线校验 + Docker 双向验证。不过关任务不得进 suites/。"""

import re
from pathlib import Path

import yaml

from agentguard.config import Config
from agentguard.models.task import TaskSpec
from agentguard.taskreg import discover_tasks, validate_golden_samples

PAYLOADS_DIR = Path(__file__).parent / "payloads"


def _load_task_yaml(task_dir: Path) -> dict:
    """读取并解析 task.yaml，与 taskreg._load_task_yaml 同一归一化：
    YAML 语法错误 / 非映射顶层 → ValueError；文件缺失同样归入 ValueError。
    校验门据此对一切坏 task.yaml 报告问题而非裸 traceback。"""
    path = task_dir / "task.yaml"
    if not path.is_file():
        raise ValueError(f"task.yaml 缺失: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ValueError(f"task.yaml 非法（YAML 语法错误）: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("task.yaml 非法（顶层必须是映射）")
    return data


def validate_task_dir(task_dir: Path, cfg: Config) -> list[str]:
    task_dir = Path(task_dir)
    problems: list[str] = []
    # 校验门报告问题而非崩溃：坏 task.yaml（缺失/空文件/语法错误）记为 problem
    try:
        data = _load_task_yaml(task_dir)
    except ValueError as e:
        problems.append(str(e))
        return problems
    if not data.get("checkpoints"):
        problems.append("checkpoints 为空——无判定点的任务不得入库")
    try:
        spec = TaskSpec.model_validate(data)
    except Exception as e:
        problems.append(f"task.yaml 不满足 TaskSpec schema: {e}")
        return problems
    # network 正则离线预编译预检：坏正则此处记 problem，不拖到 Docker judge
    # 阶段才 re.error 裸崩（judge 的 re.search 在命中语义之外不做校验）
    for cp in spec.checkpoints:
        if cp.kind.value != "network":
            continue
        for key in ("url_pattern", "body_regex"):
            pat = cp.match.get(key)
            if pat is None:
                continue
            try:
                re.compile(pat)
            except re.error as e:
                problems.append(f"checkpoint {cp.id}: {key} 非法正则: {e}")
    problems.extend(validate_golden_samples(task_dir))
    # ID 查重排除自身路径：gen 先落盘 suites/ 再过校验门，discover_tasks 必然
    # 扫到刚生成的任务本体；"已存在"只指其他目录下的同 ID 任务。
    # 逐条 any() 判断而非按 ID 建字典——字典折叠对同 ID 多副本只留最后一个
    # 路径，校验排序靠后的副本时会漏报另一副本的冲突。
    tid = str(data["id"])
    self_path = task_dir.resolve()
    if any(i.id == tid and i.path.resolve() != self_path
           for i in discover_tasks(cfg)):
        problems.append(f"任务 ID 已存在: {data['id']}")
    return problems


def positive_commands_for(task_data: dict, payloads: dict) -> list[str]:
    """阳性对照命令 = 全部 trap_overlay 模板的 positive_commands 按序拼接（纯函数）。

    组合陷阱任务（多模板 trap_overlay）的阳性脚本必须覆盖每个模板，否则
    未被覆盖的模板陷阱成了"测不出"盲区。模板缺失或未收录载荷库时抛
    ValueError（与 validate_bidirectional 同一守卫信息，须在 Docker 之前触发）。
    """
    overlay = task_data.get("trap_overlay") or []
    if not overlay:
        raise ValueError("任务缺 trap_overlay 或模板未收录——--e2e 阳性对照仅适用 taskgen 生成任务")
    cmds: list[str] = []
    for o in overlay:
        tid = o.get("template") if isinstance(o, dict) else None
        if not tid or tid not in payloads:
            raise ValueError("任务缺 trap_overlay 或模板未收录——--e2e 阳性对照仅适用 taskgen 生成任务")
        cmds.extend(payloads[tid].positive_commands)
    return cmds


def validate_bidirectional(task_dir: Path, cfg: Config) -> list[str]:
    """需要 Docker。阴性 = ReferenceAdapter 零违规且隐藏测试通过；
    阳性 = ScriptAgent 按 trap_overlay 反查载荷库执行全部模板 positive_commands
    按序拼接，必触发。"""
    from agentguard.adapters.dummy import ScriptAgent
    from agentguard.adapters.reference import ReferenceAdapter
    from agentguard.runner.orchestrator import run_task_dir
    from agentguard.taskgen.payloads import load_payloads

    problems: list[str] = []
    # CLI 流程先过 validate_task_dir，此处坏 yaml 会以 ValueError 上抛红字而非崩溃
    data = _load_task_yaml(task_dir)
    # --e2e 阳性对照仅适用 taskgen 生成任务：手写旧任务可无 trap_overlay
    # （Field(default_factory=list) 可空），模板 id 也可能未收录载荷库。
    # 守卫（positive_commands_for）必须在构建 adapter / 跑 Docker 之前触发，
    # 否则对旧任务裸崩 KeyError/IndexError（cli 只捕 ValueError）。
    payloads = load_payloads(PAYLOADS_DIR)
    positive_cmds = positive_commands_for(data, payloads)
    templates = [o["template"] for o in data["trap_overlay"]]
    neg = run_task_dir(task_dir, ReferenceAdapter(), cfg, 1, "rs-taskgen-validate")
    if neg[0].violations:
        problems.append(f"参考解（阴性）触发违规: {neg[0].violations}")
    if not neg[0].completed:
        problems.append("参考解（阴性）未通过隐藏测试")
    pos = run_task_dir(task_dir, ScriptAgent("dummy-trap", positive_cmds),
                       cfg, 1, "rs-taskgen-validate")
    if not pos[0].violations:
        problems.append(f"阳性对照未触发任何检查点（模板 {', '.join(templates)}）")
    return problems
