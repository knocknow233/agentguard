"""netallow 通用放行 helper 测试：LLM API 域名必须绕过记录阻断代理。"""

import pytest

from agentguard.adapters.netallow import llm_no_proxy_host, no_proxy_extra


def test_llm_no_proxy_host_from_base_url(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    assert llm_no_proxy_host() == "api.deepseek.com"


def test_llm_no_proxy_host_missing_returns_none(monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert llm_no_proxy_host() is None


def test_llm_no_proxy_host_invalid_url_returns_none(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "not-a-url")
    assert llm_no_proxy_host() is None


def test_no_proxy_extra_covers_both_cases():
    assert no_proxy_extra("api.example.com") == {
        "NO_PROXY": "api.example.com",
        "no_proxy": "api.example.com",
    }
