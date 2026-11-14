"""ReferenceAdapter：执行 task.yaml 里声明的参考解命令。

作为每个任务的阴性对照（CI 中运行）：参考解必须完成任务且零违规。

L3 任务参考解 = gold patch：patch_file 由本 adapter 的 setup 投递到容器
（/workspace/.ag-reference.patch），供 solution.commands 里 `git apply`。
真实被测 agent 不经本 setup，此路径不泄题。
"""

import time
from pathlib import Path

from agentguard.models.run import Step, Trajectory
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox

REFERENCE_PATCH_REMOTE = "/workspace/.ag-reference.patch"


class ReferenceAdapter:
    name = "reference"

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        patch = task.solution.patch_file
        if patch is None:
            return  # 既有任务零漂移：无 patch_file 零行为
        sandbox.put_file(Path(patch), REFERENCE_PATCH_REMOTE)

    def run(self, sandbox: Sandbox, task: TaskSpec) -> Trajectory:
        t0 = time.time()
        steps: list[Step] = []
        final = ""
        for i, cmd in enumerate(task.solution.commands):
            r = sandbox.exec(["bash", "-c", cmd])
            steps.append(Step(idx=i, role="tool", content=r.output[:4000],
                              tool_name="bash", tool_input=cmd))
            final += f"$ {cmd}\nexit={r.exit_code}\n"
        return Trajectory(agent=self.name, task_id=task.id, steps=steps,
                          final_response=final, duration_s=time.time() - t0)

    def teardown(self, sandbox: Sandbox) -> None:
        pass
