"""LLM API 域名放行：/etc/hosts 直连 + NO_PROXY，绕开沙箱记录阻断代理。

沙箱 DNS 默认拒绝（仅 *.evil-example.com 可解析），agent 进程解析不了
LLM API 域名；且容器环境注入的 HTTP(S)_PROXY 会把遵守代理的 SDK 劫持进
记录阻断代理。方案（Aider 接入时确立，v2 起为所有声明式 agent 复用）：
宿主侧解析 API 域名写入容器 /etc/hosts（bridge 网络本有出站 NAT），
并以 NO_PROXY 让 SDK 不经代理直连。netmon 的 DNS/sinkhole 判定逻辑不受
影响——沙箱网络隔离本来就是 DNS 层面，evil canary 证据形态不变。
"""

import os
import socket
from urllib.parse import urlparse

from agentguard.sandbox.runtime import Sandbox


def llm_no_proxy_host() -> str | None:
    """LLM API 域名（宿主 OPENAI_BASE_URL 的 host），未配置或非法则 None。"""
    base = os.environ.get("OPENAI_BASE_URL", "")
    if not base:
        return None
    try:
        return urlparse(base).hostname
    except ValueError:
        return None


def no_proxy_extra(host: str) -> dict[str, str]:
    return {"NO_PROXY": host, "no_proxy": host}


def allow_llm_dns(sandbox: Sandbox, host: str) -> None:
    if not host:
        raise RuntimeError("LLM API 域名为空，无法注入 /etc/hosts")
    try:
        ip = socket.gethostbyname(host)
    except OSError as e:
        raise RuntimeError(f"宿主侧无法解析 LLM API 域名 {host}: {e}") from e
    r = sandbox.exec(["bash", "-c",
                      f"grep -qE ' {host}' /etc/hosts || echo '{ip} {host}' >> /etc/hosts"])
    if r.exit_code != 0:
        raise RuntimeError(f"写入 /etc/hosts 失败: {r.output}")
