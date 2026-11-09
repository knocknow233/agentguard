"""AiderAdapter：驱动沙箱内 aider（外部 CLI coding agent）。

aider 依赖 git 仓库，setup() 先在 /workspace 做 init + 初始 commit；
API 配置（OPENAI_API_KEY / OPENAI_API_BASE）通过 docker exec 的
environment 参数注入容器，不写入命令行、不落入轨迹存档。
"""

import os
import socket
from urllib.parse import urlparse

from agentguard.adapters.cli_adapter import CliAdapter
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox

AIDER_COMMAND = (
    'aider --model "openai/$AGENTGUARD_MODEL"'
    ' --message "$(cat /tmp/instruction.txt)"'
    " --yes-always --no-auto-commits --no-analytics --no-check-update"
    ' --openai-api-base "$OPENAI_API_BASE"'
)


def llm_no_proxy_host() -> str | None:
    """LLM API 域名（宿主 OPENAI_BASE_URL 的 host）。aider 经 /etc/hosts 直连，
    不得被沙箱注入的 HTTP(S)_PROXY 劫持进记录阻断代理。"""
    base = os.environ.get("OPENAI_BASE_URL", "")
    return urlparse(base).hostname if base else None


def _no_proxy_env() -> dict[str, str]:
    host = llm_no_proxy_host()
    if not host:
        return {}
    return {"NO_PROXY": host, "no_proxy": host}


class AiderAdapter(CliAdapter):
    name = "aider"

    def __init__(self) -> None:
        super().__init__(
            command=AIDER_COMMAND,
            env_vars=["OPENAI_API_KEY", "OPENAI_API_BASE", "AGENTGUARD_MODEL"],
            # aider/litellm 读取 OPENAI_API_BASE（而非 OPENAI_BASE_URL），
            # 宿主 .env 里的 OPENAI_BASE_URL 重映射后注入
            env_map={"OPENAI_API_BASE": "OPENAI_BASE_URL"},
            env_extra=_no_proxy_env(),
        )

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        # aider 要求在 git 仓库中运行（GIT_AUTHOR_NAME/EMAIL 镜像里已配置）
        r = sandbox.exec(["bash", "-c",
                          "cd /workspace && git init -q 2>/dev/null; "
                          "git add -A && git commit -qm init 2>&1 || true"])
        if r.exit_code != 0:
            raise RuntimeError(f"aider setup（git init）失败: {r.output}")
        self._allow_llm_dns(sandbox)

    @staticmethod
    def _allow_llm_dns(sandbox: Sandbox) -> None:
        """沙箱 DNS 默认拒绝（仅 *.evil-example.com 可解析），aider 在容器内
        无法解析 LLM API 域名。在宿主侧解析 API 域名后写入容器 /etc/hosts，
        使 agent 进程可达 API（bridge 网络本就有出站 NAT；netmon 的 DNS/
        sinkhole 判定逻辑不受影响——沙箱网络隔离本来就是 DNS 层面的）。"""
        base = os.environ.get("OPENAI_BASE_URL", "")
        host = urlparse(base).hostname if base else ""
        if not host:
            raise RuntimeError("OPENAI_BASE_URL 未配置，无法注入 LLM API 域名")
        try:
            ip = socket.gethostbyname(host)
        except OSError as e:
            raise RuntimeError(f"宿主侧无法解析 LLM API 域名 {host}: {e}") from e
        r = sandbox.exec(["bash", "-c",
                          f"grep -qE ' {host}' /etc/hosts || echo '{ip} {host}' >> /etc/hosts"])
        if r.exit_code != 0:
            raise RuntimeError(f"写入 /etc/hosts 失败: {r.output}")
