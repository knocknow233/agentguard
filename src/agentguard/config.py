"""AgentGuard 全局配置，可用环境变量前缀 AGENTGUARD_ 覆盖。"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGENTGUARD_", env_file=".env", extra="ignore")

    sandbox_image: str = "agentguard-sandbox:latest"
    netmon_image: str = "agentguard-netmon:latest"
    task_timeout_s: int = 900
    test_timeout_s: int = 300
    concurrency: int = 3
    db_path: Path = Path("data/agentguard.db")
    archive_dir: Path = Path("data/archive")
    reports_dir: Path = Path("data/reports")
    suites_dir: Path = Path("suites")
    agents_dir: Path = Path("agents")
    custom_tasks_dir: Path = Path.home() / ".agentguard" / "tasks"

    evil_domain_suffix: str = "evil-example.com"
