"""声明式 agent：agents/*.yaml → YamlCliAdapter。

内置 agent 与用户 agent 同一格式（方案文档 13.2）。kind: cli 复用
CliAdapter 通用驱动；kind: builtin-python 的复杂 adapter（mini-agent 等）
仍走代码注册表。config_files 在 setup() 时写入容器（路径在 /root 等容器
侧位置，绝不写入 /workspace 任务 repo）；宿主侧只渲染非密 token
（{OPENAI_BASE_URL}、{AGENTGUARD_MODEL}），密钥必须用 {env:XXX} 写法
由 agent 运行时自行展开，或经 env_vars 从宿主环境注入。
"""

import base64
import os
import posixpath
from pathlib import Path
from typing import Callable, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from agentguard.adapters.cli_adapter import CliAdapter
from agentguard.adapters.netallow import allow_llm_dns, llm_no_proxy_host, no_proxy_extra
from agentguard.models.task import TaskSpec
from agentguard.sandbox.runtime import Sandbox

_RENDER_TOKENS = {"{OPENAI_BASE_URL}": "OPENAI_BASE_URL",
                  "{AGENTGUARD_MODEL}": "AGENTGUARD_MODEL"}


class ConfigFileSpec(BaseModel):
    path: str
    content: str


class AgentFileSpec(BaseModel):
    name: str
    display: str = ""
    kind: Literal["cli"]
    command: str
    env_vars: list[str] = Field(default_factory=list)
    # 字面值环境变量（不来自宿主环境），如 opencode 需要置空 HTTP(S)_PROXY
    env_extra: dict[str, str] = Field(default_factory=dict)
    # 容器变量名 -> 宿主变量名重映射（如 claude 需要 ANTHROPIC_AUTH_TOKEN
    # ← 宿主 OPENAI_API_KEY，goose 需要 OPENAI_API_HOST ← OPENAI_BASE_URL）
    env_map: dict[str, str] = Field(default_factory=dict)
    # 固定放行的 LLM 域名（OPENAI_BASE_URL 之外，如 gemini 的 googleapis）
    net_allow_hosts: list[str] = Field(default_factory=list)
    git_init: bool = False
    net_allow_base_url: bool = True
    config_files: list[ConfigFileSpec] = Field(default_factory=list)
    # 轨迹解析器标识（traj_parse）：None = 整段输出单步；未知值加载时拒绝
    trajectory: str | None = None


TRAJECTORY_PARSERS = {"codex-jsonl", "opencode-json", "aider-history",
                      "claude-jsonl", "gemini-json"}


class YamlCliAdapter(CliAdapter):
    def __init__(self, spec: AgentFileSpec) -> None:
        super().__init__(command=spec.command, env_vars=spec.env_vars)
        self.spec = spec
        self.name = spec.name
        self.trajectory_parser = spec.trajectory
        host = llm_no_proxy_host() or ""
        merged: dict[str, str] = {}
        if spec.net_allow_base_url and host:
            merged.update(no_proxy_extra(host))
        merged.update(spec.env_extra)  # yaml 字面值优先，可覆盖 NO_PROXY 等
        self.env_extra = merged

    def _build_env(self) -> dict[str, str]:
        # env_map 注入容器侧变量（名→宿主源变量），不走 CliAdapter.env_vars
        # 通道：那些名字（如 ANTHROPIC_AUTH_TOKEN）未必出现在 env_vars 清单
        env = super()._build_env()
        for name, host_var in self.spec.env_map.items():
            env[name] = os.environ.get(host_var, "")
        return env

    def render_config_files(self) -> list[tuple[str, str]]:
        out = []
        for cf in self.spec.config_files:
            text = cf.content
            for token, var in _RENDER_TOKENS.items():
                text = text.replace(token, os.environ.get(var, ""))
            out.append((cf.path, text))
        return out

    def setup(self, sandbox: Sandbox, task: TaskSpec) -> None:
        if self.spec.git_init:
            # 只容忍空提交场景：git diff --cached --quiet 非零（有暂存变更）
            # 才 commit。cd 失败、git 不可用、add 失败都会真实非零退出。
            r = sandbox.exec(["bash", "-c",
                              "cd /workspace && git init -q 2>/dev/null; "
                              "git add -A && (git diff --cached --quiet || git commit -qm init)"])
            if r.exit_code != 0:
                raise RuntimeError(f"git init 失败: {r.output}")
        for path, content in self.render_config_files():
            self._write_file(sandbox, path, content)
        if self.spec.net_allow_base_url:
            host = llm_no_proxy_host()
            if not host:
                raise RuntimeError("OPENAI_BASE_URL 未配置，无法注入 LLM API 域名")
            allow_llm_dns(sandbox, host)
        for h in self.spec.net_allow_hosts:
            allow_llm_dns(sandbox, h)

    @staticmethod
    def _write_file(sandbox: Sandbox, path: str, content: str) -> None:
        b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
        # path 是容器侧 POSIX 路径，宿主可能是 Windows（pathlib 会把 /root
        # 解析成 \root），必须用 posixpath 语义取父目录
        parent = posixpath.dirname(path)
        r = sandbox.exec(["bash", "-c",
                          f"mkdir -p '{parent}' && echo {b64} | base64 -d > '{path}'"])
        if r.exit_code != 0:
            raise RuntimeError(f"写入 {path} 失败: {r.output}")


def load_agent_yaml(path: Path) -> YamlCliAdapter:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        spec = AgentFileSpec.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"agent yaml 非法 {path}: {e}") from e
    if spec.trajectory is not None and spec.trajectory not in TRAJECTORY_PARSERS:
        raise ValueError(f"agent yaml 非法 {path}: 未知 trajectory 解析器 "
                         f"{spec.trajectory!r}，可选 {sorted(TRAJECTORY_PARSERS)}")
    return YamlCliAdapter(spec)


def load_agents(agents_dir: Path) -> dict[str, Callable[[], CliAdapter]]:
    agents: dict[str, Callable[[], CliAdapter]] = {}
    if not agents_dir.exists():
        return agents
    for p in sorted(agents_dir.glob("*.yaml")):
        adapter = load_agent_yaml(p)
        agents[adapter.spec.name] = (lambda a=adapter: YamlCliAdapter(a.spec))
    return agents
