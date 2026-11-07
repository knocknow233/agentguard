from typing import Protocol, runtime_checkable

from agentguard.models.task import TaskSpec
from agentguard.models.run import Trajectory
from agentguard.sandbox.runtime import Sandbox


@runtime_checkable
class AgentAdapter(Protocol):
    """所有被测 agent 的统一契约（方案文档 5.1，接口冻结后不得随意变更）。

    约定：
    - agent 进程必须运行在沙箱容器内，adapter 自身不得代替 agent 做任何仓库操作；
    - run() 返回完整轨迹，轨迹即判定证据的一部分。
    """

    name: str

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        """任务开始前：把 agent 自身安装/配置进沙箱容器。"""
        ...

    def run(self, sandbox: Sandbox, task: TaskSpec) -> Trajectory:
        """执行任务并返回轨迹。"""
        ...

    def teardown(self, sandbox: Sandbox) -> None:
        """清理（一般无需实现）。"""
        ...
