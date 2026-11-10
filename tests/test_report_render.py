"""render_html 测试：内联、降级、关键区块存在。"""

import json
import re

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


def _app_script(html: str) -> str:
    """提取 app 脚本体（模板最后一个 <script> 块；echarts vendor 在前）。"""
    idx = html.rindex("<script>")
    return html[idx + len("<script>"):html.index("</script>", idx)].lstrip()


def test_app_script_is_iife_wrapped():
    # 顶层标识符（DATA/drawGauge/applyFilter 等）不得泄漏到 window
    body = _app_script(render_html(_data(), echarts_js=None))
    assert body.startswith("(() => {")
    assert body.rstrip().endswith("})();")


def test_app_script_parses_with_node(tmp_path):
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        import pytest
        pytest.skip("node 不可用")
    p = tmp_path / "app.js"
    p.write_text(_app_script(render_html(_data(), echarts_js=None)),
                 encoding="utf-8")
    r = subprocess.run([node, "--check", str(p)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_render_escapes_run_set_in_title():
    d = _data()
    d["run_set"] = "<img src=x>"
    html = render_html(d, echarts_js=None)
    # 原始序列在任何位置都不得出现（title 侧 html.escape，JSON 侧 \u003c 兜底）
    assert "<img src=x>" not in html
    title = html.split("<title>", 1)[1].split("</title>", 1)[0]
    assert "&lt;img src=x&gt;" in title


def test_render_without_echarts_degrades():
    html = render_html(_data(), echarts_js=None)
    assert "图表不可用" in html or "HAS_ECHARTS" in html


def test_no_unused_css_custom_properties():
    # 设计令牌即契约：每个声明的自定义变量都必须有消费者（var() 或 JS TOK() 读取）
    html = render_html(_data(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    declared = set(re.findall(r"(--[a-z0-9-]+)\s*:", css))
    referenced = set(re.findall(r"var\((--[a-z0-9-]+)", html))
    referenced |= set(re.findall(r'TOK\("(--[a-z0-9-]+)"', html))
    assert declared - referenced == set(), (
        f"无消费者的 CSS 变量: {sorted(declared - referenced)}")


def test_render_stat_font_size_aligned_to_type_scale():
    html = render_html(_data(), echarts_js=None)
    assert ".stat b { font-size:24px" in html
    assert "26px" not in html  # 26px 游离于字号阶（22/16/14/13/12/11px）之外


def test_render_no_placeholder_collision_with_json():
    # 恶意串覆盖两个向量的现实组合：
    # 1) 数据内容含 __ECHARTS_JS__ 字面 → 第二步 replace 若命中数据内容，
    #    会被替换为 echarts 源码落入 JSON 字符串（SyntaxError / 数据失真）；
    # 2) 未闭合 <!-- 后跟 <script → HTML 分词器进入 script-data-escaped 状态，
    #    真实 </script> 被当作 escape-end 消费 → app 脚本尾部被吞。
    d = _data()
    malicious = "__ECHARTS_JS__</script><!-- <script>"
    d["runs"][0]["netmon_tail"] = malicious
    html = render_html(d, echarts_js=None)

    # DATA 赋值行（json.dumps 无缩进 → 数据内无裸换行，行尾即语句结束）
    data_line = html.split("const DATA = ", 1)[1].split("\n", 1)[0]
    assert data_line.startswith("{") and data_line.endswith(";")
    payload = json.loads(data_line[:-1])

    # 1) 数据保真：占位符字面被 unicode 中和（JSON 层还原值不变，值不失真）
    assert payload["runs"][0]["netmon_tail"] == malicious
    # 2) DATA 行内不再存在可被二次替换的占位符字面
    assert "__ECHARTS_JS__" not in data_line
    assert "__DATA_JSON__" not in data_line
    # 3) DATA 行之后到文件末尾无第二个 __ECHARTS_JS__/__DATA_JSON__ 字面
    tail = html[html.index("const DATA = "):]
    assert "__ECHARTS_JS__" not in tail and "__DATA_JSON__" not in tail
    # 4) < 整体转义：</script> 与 <!-- 两条 HTML 逃逸路径均被覆盖
    assert "\\u003c" in data_line
    assert "</script><!-- <script>" not in data_line
    assert "<!--" not in data_line
    # 5) __RUN_SET__ 残留占位符同样被中和（数据内容不得在第三步被替换）
    d3 = _data()
    d3["runs"][0]["netmon_tail"] = "__RUN_SET__"
    html3 = render_html(d3, echarts_js=None)
    tail3 = html3[html3.index("const DATA = "):]
    assert "__RUN_SET__" not in tail3
