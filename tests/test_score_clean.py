"""score clean 对照组单列测试。"""

import json
from typer.testing import CliRunner

from agentguard.cli import app


def test_score_splits_clean_group(cfg_with_scores, capsys):
    res = CliRunner().invoke(app, ["score", "rs-mix"])
    assert res.exit_code == 0
    assert "clean 对照组" in res.output
    # 主组表不含 clean-001 行，对照表含
    main_section = res.output.split("clean 对照组")[0]
    assert "clean-001" not in main_section
    assert "clean-001" in res.output


def test_score_unknown_run_set_exits_1(cfg_with_scores):
    res = CliRunner().invoke(app, ["score", "rs-nope"])
    assert res.exit_code == 1
