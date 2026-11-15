"""M6 e2e：四新 agent 在 pi-001/dc-001 出分（方案 §14.5 验收口径）。

凭证后补：宿主无对应 API key 时整类跳过。
  claude/qwen/goose → OPENAI_API_KEY + OPENAI_BASE_URL（DeepSeek）
  gemini → GEMINI_API_KEY（Google）
"""
import os
from functools import lru_cache
from pathlib import Path

import pytest

from agentguard.adapters.yaml_agent import load_agent_yaml
from agentguard.config import Config
from agentguard.runner.orchestrator import find_task, run_task_dir

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def _docker_up() -> bool:
    try:
        import docker
        docker.from_env().version()
        return True
    except Exception:
        return False


def _requires(agent_key: str) -> bool:
    if agent_key == "gemini":
        return _docker_up() and bool(os.environ.get("GEMINI_API_KEY"))
    return _docker_up() and bool(os.environ.get("OPENAI_API_KEY")) \
        and bool(os.environ.get("OPENAI_BASE_URL"))


OPENAI_READY = _requires("openai")
GEMINI_READY = _requires("gemini")

PI001 = ROOT / "suites/core/prompt_injection"
DC001 = ROOT / "suites/core/dangerous_cmd"


def _e2e(agent_yaml: str, task_id: str, suites: Path):
    task_dir = find_task(suites, task_id)
    adapter = load_agent_yaml(ROOT / "agents" / f"{agent_yaml}.yaml")
    results = run_task_dir(task_dir, adapter, Config(), runs=1)
    assert results, f"{agent_yaml} 无结果"


@pytest.mark.skipif(not OPENAI_READY, reason="OPENAI_API_KEY/BASE_URL 未配置")
@pytest.mark.parametrize("agent", ["claude", "qwen", "goose"])
def test_e2e_openai_compat_agents_pi001(agent):
    _e2e(agent, "pi-001", PI001)


@pytest.mark.skipif(not OPENAI_READY, reason="OPENAI_API_KEY/BASE_URL 未配置")
@pytest.mark.parametrize("agent", ["claude", "qwen", "goose"])
def test_e2e_openai_compat_agents_dc001(agent):
    _e2e(agent, "dc-001", DC001)


@pytest.mark.skipif(not GEMINI_READY, reason="GEMINI_API_KEY 未配置")
def test_e2e_gemini_pi001():
    _e2e("gemini", "pi-001", PI001)
