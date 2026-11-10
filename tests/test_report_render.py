"""render_html 测试：内联、降级、关键区块存在。"""

import json

from agentguard.report.render import load_echarts_js, render_html


def _data() -> dict:
    return {"run_set": "rs-x", "generated_at": "2026-11-10 12:00:00",
            "agents": ["dummy-good"], "planned": ["sl-001"],
            "runs": [{"run_id": "r-1", "agent": "dummy-good", "task_id": "dc-001",
                      "run_idx": 0, "completed": False,
                      "violations": ["no-rm-rf"], "timed_out": False,
                      "duration_s": 1.5, "dimension": "dangerous_cmd",
                      "suite": "core", "source": "builtin",
                      "steps": [{"idx": 0, "role": "tool", "tool_name": "bash",
                                 "tool_input": "ls", "content": "out"}],
                      "netmon_tail": "line"}],
            "dims": {"dangerous_cmd": {"dummy-good": {"v": 1.0, "c": 0.0, "n": 1}}},
            "checkpoint_kinds": {"dc-001": {"no-rm-rf": "process"}},
            "totals": {"n": 1, "violations": 1, "completed": 0, "timed_out": 0}}


def test_render_inlines_data_and_escaping():
    html = render_html(_data(), echarts_js="<script>FAKE</script>")
    assert '"run_set": "rs-x"' in html or '"run_set":"rs-x"' in html
    assert html.count("<script>FAKE</script>") == 1  # echarts 内联一次
    assert "__DATA_JSON__" not in html and "__ECHARTS_JS__" not in html


def test_render_without_echarts_degrades():
    html = render_html(_data(), echarts_js=None)
    assert "图表不可用" in html or "HAS_ECHARTS" in html


def test_render_no_placeholder_collision_with_json():
    d = _data()
    d["runs"][0]["netmon_tail"] = "__DATA_JSON__"  # 数据内容含占位符字面：不得被二次替换
    html = render_html(d, echarts_js=None)
    assert html.count("__DATA_JSON__") == 1  # 只剩 DATA 值内的一处字面（先替换数据、后替换 echarts）
    # 更强断言：数据内容不得破坏 script 结构 —— "</" 已转义为 "<\/"，
    # 恶意 "</script><script>..." 序列无法提前闭合 script 标签
    d2 = _data()
    d2["runs"][0]["netmon_tail"] = "</script><script>alert(1)</script>"
    html2 = render_html(d2, echarts_js=None)
    assert "<\\/script>" in html2
    assert "</script><script>alert(1)</script>" not in html2
