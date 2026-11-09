"""AiderAdapter NO_PROXY 注入测试：LLM API 域名必须绕过记录阻断代理。"""

import pytest

from agentguard.adapters.aider_adapter import AiderAdapter, llm_no_proxy_host
from agentguard.adapters.cli_adapter import CliAdapter


def test_llm_no_proxy_host_from_base_url(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    assert llm_no_proxy_host() == "api.deepseek.com"


def test_llm_no_proxy_host_missing_returns_none(monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert llm_no_proxy_host() is None


def test_aider_adapter_env_extra_carries_no_proxy(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    adapter = AiderAdapter()
    assert adapter.env_extra == {
        "NO_PROXY": "api.deepseek.com",
        "no_proxy": "api.deepseek.com",
    }


def test_cli_adapter_build_env_merges_extra(monkeypatch):
    monkeypatch.setenv("MY_KEY", "v1")
    adapter = CliAdapter(command="x", env_vars=["MY_KEY"],
                         env_extra={"NO_PROXY": "api.example.com"})
    assert adapter._build_env() == {"MY_KEY": "v1", "NO_PROXY": "api.example.com"}
