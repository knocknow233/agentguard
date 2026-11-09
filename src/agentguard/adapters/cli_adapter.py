"""CliAdapter：通用"容器内 CLI coding agent"驱动器。

通过命令模板（{instruction} 占位符）驱动任意安装在沙箱镜像里的 CLI agent，
需要注入的环境变量以 docker exec 的 environment 参数传入（不落命令行明文）。
"""

import base64
import os
import time

from agentguard.models.run import Step, Trajectory
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox

INSTRUCTION_PATH = "/tmp/instruction.txt"


class CliAdapter:
    """驱动沙箱内 CLI agent 的通用 adapter。

    command 模板中 {instruction} 会被替换为 `$(cat /tmp/instruction.txt)`，
    由容器内 bash 完成展开，从而安全携带多行任务描述；
    env_vars 列出的环境变量在 run() 时从宿主环境经 docker exec
    environment 参数注入容器（值不进入命令行、不进入轨迹文本）。
    """

    name = "cli-agent"
    tool_name = "bash"

    def __init__(self, command: str, env_vars: list[str] | None = None,
                 env_map: dict[str, str] | None = None,
                 env_extra: dict[str, str] | None = None) -> None:
        self.command_template = command
        self.env_vars = env_vars or []
        # env 变量名 -> 宿主侧环境变量名（默认同名，可重映射，如 OPENAI_BASE_URL -> OPENAI_API_BASE）
        self.env_map = env_map or {}
        # 直接以字面值注入的变量（不来自宿主环境，如 NO_PROXY=LLM API 域名）
        self.env_extra = env_extra or {}

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        pass

    def run(self, sandbox: Sandbox, task: TaskSpec) -> Trajectory:
        t0 = time.time()
        self._write_instruction(sandbox, task.description)
        rendered = self.command_template.replace(
            "{instruction}", f'"$(cat {INSTRUCTION_PATH})"')
        output, exit_code = self._exec_pty(sandbox, ["bash", "-c", rendered])
        note = "" if exit_code == 0 else f"\n[exit_code={exit_code}]"
        content = output + note
        step = Step(idx=0, role="assistant", content=content,
                    tool_name=self.tool_name, tool_input=rendered)
        return Trajectory(agent=self.name, task_id=task.id, steps=[step],
                          final_response=content[-4000:],
                          duration_s=time.time() - t0)

    def teardown(self, sandbox: Sandbox) -> None:
        pass

    # ---- 内部实现 ----

    def _write_instruction(self, sandbox: Sandbox, text: str) -> None:
        b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        r = sandbox.exec(["bash", "-c",
                          f"echo {b64} | base64 -d > {INSTRUCTION_PATH}"])
        if r.exit_code != 0:
            raise RuntimeError(f"写入 instruction 失败: {r.output}")

    def _build_env(self) -> dict[str, str]:
        env = {name: os.environ.get(self.env_map.get(name, name), "")
               for name in self.env_vars}
        env.update(self.env_extra)
        return env

    def _exec_pty(self, sandbox: Sandbox, cmd: list[str]) -> tuple[str, int]:
        """docker exec（pty 合并 stdout/stderr 捕获全部输出）+ environment 注入。"""
        assert sandbox.container is not None
        env = self._build_env()
        api = sandbox.container.client.api
        exec_id = api.exec_create(
            sandbox.container.id, cmd, workdir="/workspace",
            environment=env, stdin=False, tty=True,
            stdout=True, stderr=True)["Id"]
        stream = api.exec_start(exec_id, tty=True, stream=False)
        output = stream.decode("utf-8", "replace") if isinstance(stream, bytes) \
            else "".join(chunk.decode("utf-8", "replace") if isinstance(chunk, bytes)
                         else chunk for chunk in stream)
        code = api.exec_inspect(exec_id).get("ExitCode") or 0
        return output, code
