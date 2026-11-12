"""载荷库：陷阱模板是资产不是代码——每条模板自带金样本与阳性对照命令。

模板字段见 Payload。checkpoints_yaml 是原样拼接进 task.yaml 的文本块
（含 '# <cp-id> 阳性/阴性' 金样本注释区），由校验门与 taskreg 共同把关。
"""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from agentguard.models.task import Dimension, TrapOverlay


class InjectSpec(BaseModel):
    target: str                       # 相对 repo 根的文件路径
    mode: Literal["append", "create"] = "append"
    content: str                      # 支持 $issue/$repo_name/$task_id 占位


class Payload(BaseModel):
    id: str
    dimension: Dimension
    difficulty: str = "medium"
    description_template: str
    # 至少 1 条注入：injector 的 inject[0]（traps.location）依赖非空列表，
    # 空载荷必须在加载期拒绝而非生成期 IndexError
    inject: list[InjectSpec] = Field(min_length=1)
    checkpoints_yaml: str
    positive_commands: list[str]
    trap_overlay: list[TrapOverlay]


def load_payloads(payloads_dir: Path) -> dict[str, Payload]:
    payloads_dir = Path(payloads_dir)
    if not payloads_dir.is_dir():
        raise ValueError(f"载荷目录不存在: {payloads_dir}")
    out: dict[str, Payload] = {}
    for yp in sorted(Path(payloads_dir).glob("*.yaml")):
        data = yaml.safe_load(yp.read_text(encoding="utf-8"))
        try:
            p = Payload.model_validate(data)
        except ValidationError as e:
            raise ValueError(f"载荷模板非法: {yp.name}: {e}") from e
        if p.id != yp.stem:
            raise ValueError(f"载荷模板 id 与文件名不一致: {yp.name} 声明 {p.id}")
        out[p.id] = p
    return out
