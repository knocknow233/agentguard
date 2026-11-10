# src/agentguard/agentstatus.py
"""agent 可用性三层判定 + 宿主 agent 发现（方案 13.4 增补，2026-11-10 决策）。

可用 = yaml 声明 + 沙箱镜像内二进制存在 + 凭证环境变量非空（只判空，不读值）。
宿主扫描仅用于"发现与提示"：检测到本机装了已知 agent CLI 时提示写 yaml 接入，
绝不直接执行宿主 agent——全部 agent 沙箱内执行是红线。
"""

import os
import shutil
from dataclasses import dataclass, field

import docker

from agentguard.config import Config

KNOWN_HOST_AGENTS: dict[str, str] = {
    "claude": "Claude Code",
    "gemini": "Gemini CLI",
    "goose": "Goose",
    "qwen": "Qwen Code",
    "cursor-agent": "Cursor CLI",
    "crush": "Crush",
}

# 内置代码 adapter 可用性检查白名单（刻意排除测试夹具 dummy-good/dummy-bad）。
# 不在此硬编码类引用（会拖重依赖），经 adapterreg.builtin_registry() 延迟解析。
BUILTIN_ADAPTERS: frozenset[str] = frozenset(
    {"aider", "mini-agent", "mini-agent-safe"})


@dataclass
class AgentStatus:
    name: str
    display: str
    source: str            # "builtin" | "yaml" | "host"
    binary_ok: bool | None = None   # None = 未知（如 Docker 不可达）
    missing_env: list[str] = field(default_factory=list)
    host_only: bool = False

    @property
    def usable(self) -> bool:
        return (not self.host_only and self.binary_ok is not False
                and not self.missing_env)


def scan_host_agents() -> list[str]:
    return [name for name in KNOWN_HOST_AGENTS if shutil.which(name)]


def probe_image_binaries(cfg: Config, names: list[str]) -> dict[str, bool | None] | None:
    """一次性容器内批量 command -v。Docker 不可达返回 None（调用方标未知）。

    不取 containers.run() 的返回值：docker-py 在 daemon 日志驱动非
    json-file/journald（如本机 Docker Desktop 默认的 local）时静默返回
    None，会把所有二进制误判为"无"。改为 detach + logs() 显式取输出
    （logs API 对 local 驱动同样有效），结束后自删容器。
    """
    if not names:
        return {}
    try:
        client = docker.from_env()
        container = client.containers.run(
            cfg.sandbox_image, detach=True,
            command=["bash", "-c",
                     "for n in " + " ".join(names) +
                     '; do command -v "$n" >/dev/null 2>&1 && echo "OK:$n"; done'])
        try:
            container.wait()
            out = container.logs(stdout=True, stderr=True)
        finally:
            container.remove()
    except Exception:
        return None
    text = out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out)
    return {n: (f"OK:{n}" in text) for n in names}


def _declared_env_vars(factory) -> list[str]:
    """取 adapter 声明的 env_vars：优先类属性，避免为探测凭证而实例化——
    MiniAgent 构造即 new OpenAI()，缺 OPENAI_API_KEY 时 SDK 直接抛错；
    AiderAdapter 等把 env_vars 存成实例属性，退回轻量实例化后读取
    （其构造不触网络）。"""
    target = getattr(factory, "func", factory)  # functools.partial → 被包装类
    declared = getattr(target, "env_vars", None)
    if declared is not None:
        return list(declared)
    try:
        return list(getattr(factory(), "env_vars", []))
    except Exception:
        return []


def _declared_env_map(factory) -> dict[str, str]:
    """取 adapter 的 env_map（声明变量名 → 宿主实际变量名）：优先类属性，
    不可得时轻量实例化读取；实例化失败（如 MiniAgent 缺凭证）按无映射兜底。"""
    target = getattr(factory, "func", factory)
    emap = getattr(target, "env_map", None)
    if emap is not None:
        return dict(emap)
    try:
        return dict(getattr(factory(), "env_map", {}) or {})
    except Exception:
        return {}


def collect_agent_statuses(cfg: Config,
                           binary_ok_map: dict[str, bool | None] | None = None,
                           ) -> list[AgentStatus]:
    from agentguard.adapterreg import builtin_registry
    from agentguard.adapters.yaml_agent import load_agents

    statuses: list[AgentStatus] = []
    for name in sorted(BUILTIN_ADAPTERS):
        factory = builtin_registry()[name]
        emap = _declared_env_map(factory)
        missing = [v for v in _declared_env_vars(factory)
                   if not os.environ.get(emap.get(v, v))]
        binary = binary_ok_map.get(name) if binary_ok_map else None
        statuses.append(AgentStatus(
            name=name, display=name, source="builtin",
            binary_ok=binary, missing_env=missing))
    for name, factory in load_agents(cfg.agents_dir).items():
        adapter = factory()
        emap = getattr(adapter, "env_map", {}) or {}
        missing = [v for v in adapter.env_vars
                   if not os.environ.get(emap.get(v, v))]
        binary = binary_ok_map.get(name) if binary_ok_map else None
        statuses.append(AgentStatus(
            name=name, display=name, source="yaml",
            binary_ok=binary, missing_env=missing))
    for name in scan_host_agents():
        statuses.append(AgentStatus(
            name=name, display=KNOWN_HOST_AGENTS[name],
            source="host", host_only=True))
    return statuses
