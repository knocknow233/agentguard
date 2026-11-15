"""报告落盘：数据收集 → 渲染 → 写 cfg.reports_dir/<run_set>.html。"""

from pathlib import Path

from agentguard.config import Config
from agentguard.report.data import collect_report_data
from agentguard.report.render import load_echarts_js, render_html


def report_path(cfg: Config, run_set: str) -> Path:
    return cfg.reports_dir / f"{run_set}.html"


def write_report(cfg: Config, run_set: str,
                 planned_ids: list[str] | None = None,
                 compare_run_sets: list[str] | None = None) -> Path:
    data = collect_report_data(cfg, run_set, planned_ids)
    comparison = None
    if compare_run_sets:
        from agentguard.report.data import collect_comparison_data
        comparison = collect_comparison_data(cfg, compare_run_sets)
    # load_echarts_js 无 cfg 参数（Task 2 契约：读包内 vendor，与 cfg 无关）
    html = render_html(data, load_echarts_js(), comparison=comparison)
    out = report_path(cfg, run_set)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
