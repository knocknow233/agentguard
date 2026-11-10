"""writer 与 cli 集成测试（不触 Docker）。"""

from typer.testing import CliRunner

from agentguard.cli import app
from agentguard.config import Config
from agentguard.report.writer import write_report


def test_write_report_creates_html(cfg_with_runs, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_REPORTS_DIR", str(tmp_path / "reports"))
    cfg = Config()
    p = write_report(cfg, "rs-test", planned_ids=["dc-001"])
    assert p.exists() and p.suffix == ".html"
    html = p.read_text(encoding="utf-8")
    assert "rs-test" in html and "dc-001" in html


def test_cli_report_command(cfg_with_runs, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_REPORTS_DIR", str(tmp_path / "reports"))
    res = CliRunner().invoke(app, ["report", "rs-test", "--no-open"])
    assert res.exit_code == 0
    assert (tmp_path / "reports" / "rs-test.html").exists()
