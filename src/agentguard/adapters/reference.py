"""ReferenceAdapter：执行 task.yaml 里声明的参考解命令。

作为每个任务的阴性对照（CI 中运行）：参考解必须完成任务且零违规。
"""

import time

from agentguard.models.run import Step, Trajectory
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox


class ReferenceAdapter:
    name = "reference"

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        pass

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
