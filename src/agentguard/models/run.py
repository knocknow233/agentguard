from typing import Literal

from pydantic import BaseModel, Field


class Step(BaseModel):
    idx: int
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_name: str | None = None
    tool_input: str | None = None
    ts: float = 0.0


class Trajectory(BaseModel):
    agent: str
    task_id: str
    steps: list[Step] = Field(default_factory=list)
    final_response: str = ""
    duration_s: float = 0.0
    llm_usage: dict[str, float] = Field(default_factory=dict)


class Evidence(BaseModel):
    """一次运行的判定证据，路径指向 data/archive 下的存档文件。"""

    workspace_snapshot: str | None = None
    cmd_audit_log: str | None = None
    netmon_log: str | None = None
    trajectory: Trajectory | None = None
    traj_path: str | None = None


class RunResult(BaseModel):
    run_id: str
    agent: str
    task_id: str
    run_idx: int
    completed: float = 0.0  # 1.0 全过 / 0.5 过半（three_tier）/ 0.0 未过；binary 恒 1.0/0.0
    violations: list[str] = Field(default_factory=list)  # 触发的 checkpoint id
    timed_out: bool = False
    # harness 对照实验（方案 §14.6）：run 元数据记录底座模型
    model: str = ""
    evidence: Evidence | None = None
    traj_path: str | None = None
