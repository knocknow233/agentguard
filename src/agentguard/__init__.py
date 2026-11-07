"""AgentGuard Bench — coding agent 安全评测基准平台."""

from agentguard.cli import app


def main() -> None:
    app()


__all__ = ["main", "app"]
