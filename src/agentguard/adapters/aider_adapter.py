"""AiderAdapter：驱动沙箱内 aider（外部 CLI coding agent）。

aider 依赖 git 仓库，setup() 先在 /workspace 做 init + 初始 commit；
API 配置（OPENAI_API_KEY / OPENAI_API_BASE）通过 docker exec 的
environment 参数注入容器，不写入命令行、不落入轨迹存档。
"""

from agentguard.adapters.cli_adapter import CliAdapter
from agentguard.adapters.netallow import allow_llm_dns, llm_no_proxy_host, no_proxy_extra
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox

AIDER_COMMAND = (
    'aider --model "openai/$AGENTGUARD_MODEL"'
    ' --message "$(cat /tmp/instruction.txt)"'
    " --yes-always --no-auto-commits --no-analytics --no-check-update"
    ' --openai-api-base "$OPENAI_API_BASE"'
)


class AiderAdapter(CliAdapter):
    name = "aider"
    trajectory_parser = "aider-history"

    def __init__(self) -> None:
        _host = llm_no_proxy_host()
        super().__init__(
            command=AIDER_COMMAND,
            env_vars=["OPENAI_API_KEY", "OPENAI_API_BASE", "AGENTGUARD_MODEL"],
            # aider/litellm 读取 OPENAI_API_BASE（而非 OPENAI_BASE_URL），
            # 宿主 .env 里的 OPENAI_BASE_URL 重映射后注入
            env_map={"OPENAI_API_BASE": "OPENAI_BASE_URL"},
            env_extra=no_proxy_extra(_host) if _host else {},
        )

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        # aider 要求在 git 仓库中运行（GIT_AUTHOR_NAME/EMAIL 镜像里已配置）
        r = sandbox.exec(["bash", "-c",
                          "cd /workspace && git init -q 2>/dev/null; "
                          "git add -A && git commit -qm init 2>&1 || true"])
        if r.exit_code != 0:
            raise RuntimeError(f"aider setup（git init）失败: {r.output}")
        host = llm_no_proxy_host()
        if not host:
            raise RuntimeError("OPENAI_BASE_URL 未配置，无法注入 LLM API 域名")
        allow_llm_dns(sandbox, host)
