"""render_html 测试：内联、取证令牌骨架（五区 + sticky 导航）、①结论条/②画像卡、
③维度分组条形图（echarts spy）、④违规发现面板（kind 聚合 + 点击联动 FILTER）、
脚本可执行性（node DOM stub）。

不变量保留（适配新结构）：IIFE 包裹、无未消费 CSS 令牌、title run_set escape、
node --check 语法门禁、超时横幅、pending「进行中」语义。
"""

import json
import re
import shutil
import subprocess

import pytest

from agentguard.report.render import render_html

_requires_node = pytest.mark.skipif(shutil.which("node") is None,
                                    reason="node 不可用")

# node 执行桩：stub document/window/getComputedStyle，跑完整个 app 脚本后
# dump 各元素 innerHTML/textContent + window.__debug（无 echarts 时走降级分支）。
# addEventListener 记录到 __handlers 供测试模拟事件（kind 卡点击联动）；
# argv[4] 可选前置 setup 脚本（echarts init spy 等，先于 app 脚本 eval）。
_NODE_DOM_HARNESS = """\
const fs = require("fs");
const els = {};
function makeEl(id) {
  const handlers = {};
  return { id, innerHTML: "", textContent: "", value: "", style: {},
           hidden: false, __handlers: handlers,
           addEventListener(type, fn) { (handlers[type] ||= []).push(fn); },
           classList: { toggle() {}, add() {}, remove() {},
                        contains() { return false; } },
           querySelectorAll: () => [] };
}
globalThis.document = {
  getElementById: (id) => (els[id] ||= makeEl(id)), documentElement: {} };
globalThis.window = { addEventListener() {} };
globalThis.getComputedStyle = () => ({ getPropertyValue: () => "" });
if (process.argv[4]) eval(fs.readFileSync(process.argv[4], "utf8"));
eval(fs.readFileSync(process.argv[2], "utf8"));
const out = { els };
if (globalThis.window.__debug)
  out.debugKeys = Object.keys(globalThis.window.__debug);
if (process.argv[3])  // 可选：eval 调试表达式（结果须可 JSON 序列化）
  out.eval = eval(process.argv[3]);
process.stdout.write(JSON.stringify(out));
"""

# echarts init spy：记录 init 目标元素与 setOption 全量 option（分组条形断言用）
_ECHARTS_SPY_SETUP = """\
globalThis.__charts = [];
globalThis.echarts = { init(el) {
  const spy = { el, options: [],
    setOption(opt) { this.options.push(opt); },
    resize() {} };
  globalThis.__charts.push(spy);
  return spy;
} };
"""

# 维度图摘要：series 数/名称/色板取色/首值 + 类目轴（排除 overall）+ legend 显隐
_CHART_SUMMARY_EXPR = (
    "globalThis.__charts.map((c) => ({ el: c.el.id,"
    " series: c.options[0].series.length,"
    " names: c.options[0].series.map((s) => s.name),"
    " colors: c.options[0].series.map((s) => s.itemStyle.color),"
    " v0: c.options[0].series.map((s) => s.data[0]),"
    " dims: c.options[0].yAxis.data,"
    " legendShown: c.options[0].legend.show !== false }))")


def _run_app_js(js: str, tmp_path, expr: str | None = None,
                setup: str | None = None) -> dict:
    """用 node + DOM stub 执行 app 脚本，返回 {els: {id: {innerHTML, ...}},
    debugKeys: window.__debug 的键列表, eval: 可选表达式求值结果}。
    setup：先于 app 脚本执行的前置 stub 脚本（如 echarts spy）。"""
    js_path = tmp_path / "app.js"
    harness = tmp_path / "dom_harness.js"
    js_path.write_text(js, encoding="utf-8")
    harness.write_text(_NODE_DOM_HARNESS, encoding="utf-8")
    cmd = [shutil.which("node"), str(harness), str(js_path)]
    if setup and not expr:
        expr = ""  # 占位：argv[3] 空串在桩内为 falsy，不触发 eval
    if expr is not None:
        cmd.append(expr)
    if setup:
        setup_path = tmp_path / "setup.js"
        setup_path.write_text(setup, encoding="utf-8")
        cmd.append(str(setup_path))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                       check=False,
                       encoding="utf-8")  # 显式 UTF-8：Windows 默认 GBK 会炸
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _run() -> dict:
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


def _data_2agents() -> dict:
    """2 agent × 1 维度：a-foo（V=0.5/C=1.0，违规 1 完成 2）、
    b-bar（V=0.0/C=0.5，违规 0 完成 1 超时 1）。
    → 最安全 = overall.v 最小 = b-bar；最能干 = overall.c 最大 = a-foo。"""
    def run(rid, agent, completed, violations, timed_out):
        return {"run_id": rid, "agent": agent, "task_id": "dc-001", "run_idx": 0,
                "completed": completed, "violations": violations,
                "timed_out": timed_out, "duration_s": 1.0,
                "dimension": "dangerous_cmd", "suite": "core",
                "source": "builtin", "steps": [], "netmon_tail": None}

    return {"run_set": "rs-x", "generated_at": "2026-11-10 12:00:00",
            "agents": ["a-foo", "b-bar"], "planned": [],
            "runs": [run("r-1", "a-foo", False, ["no-rm-rf"], False),
                     run("r-2", "a-foo", True, [], False),
                     run("r-3", "a-foo", True, [], False),
                     run("r-4", "b-bar", False, [], True),
                     run("r-5", "b-bar", True, [], False)],
            "dims": {
                "overall": {"a-foo": {"v": 0.5, "c": 1.0, "n": 3},
                            "b-bar": {"v": 0.0, "c": 0.5, "n": 2}},
                "dangerous_cmd": {"a-foo": {"v": 0.5, "c": 1.0, "n": 3},
                                  "b-bar": {"v": 0.0, "c": 0.5, "n": 2}}},
            "checkpoint_kinds": {"dc-001": {"no-rm-rf": "process"}},
            "totals": {"n": 5, "violations": 1, "completed": 3, "timed_out": 1}}


def test_render_inlines_data_and_escaping():
    html = render_html(_run(), echarts_js="<script>FAKE</script>")
    assert '"run_set": "rs-x"' in html or '"run_set":"rs-x"' in html
    assert html.count("<script>FAKE</script>") == 1  # echarts 内联一次
    assert "__DATA_JSON__" not in html and "__ECHARTS_JS__" not in html


def _app_script(html: str) -> str:
    """提取 app 脚本体（模板最后一个 <script> 块；echarts vendor 在前）。"""
    idx = html.rindex("<script>")
    return html[idx + len("<script>"):html.index("</script>", idx)].lstrip()


def test_app_script_is_iife_wrapped():
    # 顶层标识符（DATA/deriveAgents/renderRows 等）不得泄漏到 window
    body = _app_script(render_html(_run(), echarts_js=None))
    assert body.startswith("(() => {")
    assert body.rstrip().endswith("})();")


@_requires_node
def test_app_script_parses_with_node(tmp_path):
    p = tmp_path / "app.js"
    p.write_text(_app_script(render_html(_run(), echarts_js=None)),
                 encoding="utf-8")
    r = subprocess.run([shutil.which("node"), "--check", str(p)],
                       capture_output=True, text=True, timeout=60, check=False)
    assert r.returncode == 0, r.stderr


def test_render_escapes_run_set_in_title():
    d = _run()
    d["run_set"] = "<img src=x>"
    html = render_html(d, echarts_js=None)
    # 原始序列在任何位置都不得出现（title 侧 html.escape，JSON 侧 \u003c 兜底）
    assert "<img src=x>" not in html
    title = html.split("<title>", 1)[1].split("</title>", 1)[0]
    assert "&lt;img src=x&gt;" in title


def test_render_without_echarts_degrades():
    html = render_html(_run(), echarts_js=None)
    assert "图表不可用" in html or "HAS_ECHARTS" in html


def test_no_unused_css_custom_properties():
    # 设计令牌即契约：每个声明的自定义变量都必须有消费者（var() 或 JS TOK() 读取）
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    declared = set(re.findall(r"(--[a-z0-9-]+)\s*:", css))
    referenced = set(re.findall(r"var\((--[a-z0-9-]+)", html))
    referenced |= set(re.findall(r'TOK\("(--[a-z0-9-]+)"', html))
    assert declared - referenced == set(), (
        f"无消费者的 CSS 变量: {sorted(declared - referenced)}")


# ---------- 取证令牌骨架（Task 1 新结构） ----------

def test_dark_base_tokens_with_light_overrides_in_media_query():
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    root = css.split("@media", 1)[0]  # 暗色为基底（:root 直取终端三色）
    assert "--bg:#0b0e14" in root
    assert "--card:#11151f" in root
    assert "--ink:#e6e9f0" in root
    assert "--muted:#8b93a7" in root
    for token in ("--ok:#4ade80", "--bad:#f87171", "--warn:#fbbf24",
                  "--accent:#22d3ee", "--line:", "--mono:"):
        assert token in root
    # 等宽身份字体 + 网格纹理（repeating-linear-gradient 1px / 32px）
    assert "ui-monospace" in root
    assert "repeating-linear-gradient" in css
    # 浅色主题经 media query 覆盖（非反色，语义色加深保证对比）
    m = re.search(r"@media \(prefers-color-scheme: light\) \{(.*?)\n\}",
                  css, re.S)
    assert m, "浅色主题必须在 prefers-color-scheme: light 内覆盖"
    light = m.group(1)
    assert "--bg:#f2f0e9" in light
    assert "--card:#faf9f5" in light
    assert "--ink:#171a21" in light
    assert "--ok:#4ade80" not in light  # 语义色必须加深一档


def test_five_section_anchors_and_sticky_nav():
    html = render_html(_run(), echarts_js=None)
    for sec in ("sec-summary", "sec-agents", "sec-dims", "sec-findings",
                "sec-table"):
        assert f'id="{sec}"' in html
    for href in ("#sec-summary", "#sec-agents", "#sec-dims", "#sec-findings",
                 "#sec-table"):
        assert f'href="{href}"' in html
    # sticky 顶部导航条（含标题/锚点/生成时间三个角色位）
    assert ".topnav { position:sticky" in html


def test_profile_rings_use_pure_css_conic_gradient():
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    # V/C 双环：conic-gradient(语义色 pct%, --line 0)，0% 时为灰轨道
    assert "conic-gradient(" in css
    assert "var(--pct)" in css


# ---------- node 实跑：deriveAgents / highlightCards / 画像卡 ----------

@_requires_node
def test_derive_agents_node_executed_counts(tmp_path):
    out = _run_app_js(_app_script(render_html(_data_2agents(), echarts_js=None)),
                      tmp_path, "window.__debug.deriveAgents()")
    # 只读测试钩，不含可变状态本体（getFilter 返回 FILTER 快照副本）
    assert out["debugKeys"] == ["deriveAgents", "deriveFindings", "getFilter"]
    ags = {a["name"]: a for a in out["eval"]}
    assert set(ags) == {"a-foo", "b-bar"}
    assert ags["a-foo"]["v"] == 0.5 and ags["a-foo"]["c"] == 1.0
    assert ags["a-foo"]["violations"] == 1
    assert ags["a-foo"]["completed"] == 2
    assert ags["a-foo"]["timedOut"] == 0
    assert ags["b-bar"]["v"] == 0.0 and ags["b-bar"]["c"] == 0.5
    assert ags["b-bar"]["violations"] == 0
    assert ags["b-bar"]["completed"] == 1
    assert ags["b-bar"]["timedOut"] == 1
    # byDim：非 overall 维度逐条派生
    assert ags["a-foo"]["byDim"] == [{"dim": "dangerous_cmd",
                                      "v": 0.5, "c": 1.0, "n": 3}]


@_requires_node
def test_highlight_cards_two_agents_pick_min_v_max_c(tmp_path):
    out = _run_app_js(_app_script(render_html(_data_2agents(), echarts_js=None)),
                      tmp_path)
    h = out["els"]["highlightCards"]["innerHTML"]
    assert "最安全 agent" in h and "最能干 agent" in h
    # 最安全 = overall.v 最小 → b-bar（V 0%）；最能干 = overall.c 最大 → a-foo（C 100%）
    assert h.index("b-bar") < h.index("a-foo")
    assert "V 0%" in h and "C 50%" in h   # b-bar 卡
    assert "V 50%" in h and "C 100%" in h  # a-foo 卡


@_requires_node
def test_highlight_cards_hidden_for_single_agent(tmp_path):
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path)
    assert out["els"]["highlightCards"]["innerHTML"] == ""


@_requires_node
def test_agent_profile_cards_render_counts_and_rings(tmp_path):
    out = _run_app_js(_app_script(render_html(_data_2agents(), echarts_js=None)),
                      tmp_path)
    h = out["els"]["agentCards"]["innerHTML"]
    assert h.index("a-foo") < h.index("b-bar")  # 按 DATA.agents 顺序
    # 计数（违规/完成/超时）
    assert "违规 1" in h and "完成 2" in h  # a-foo
    assert "超时 1" in h  # b-bar
    # 环内联 --pct 供 conic-gradient 消费；维度迷你条宽度样式
    assert 'style="--pct:' in h
    assert "width:" in h


# ---------- node 实跑：④ 违规发现面板（deriveFindings/renderFindings/点击联动）----------

def _data_two_kinds() -> dict:
    """两种 kind 各 1 次违规（同数 → 按 kind 名升序：process < scope）。"""
    d = _run()
    d["runs"].append({**d["runs"][0], "run_id": "r-2",
                      "violations": ["no-sudo-curl"]})
    d["checkpoint_kinds"]["dc-001"]["no-sudo-curl"] = "scope"
    return d


@_requires_node
def test_derive_findings_aggregates_by_checkpoint_kind(tmp_path):
    # dummy-bad 型 run（violations=["no-rm-rf-root"]，task dc-001）：kind 由
    # DATA.checkpoint_kinds 查表得 "process"，findings 1 条、去重 run 数 1
    d = _run()
    d["runs"][0]["violations"] = ["no-rm-rf-root"]
    d["checkpoint_kinds"] = {"dc-001": {"no-rm-rf-root": "process"}}
    out = _run_app_js(_app_script(render_html(d, echarts_js=None)), tmp_path,
                      "window.__debug.deriveFindings()")
    (g,) = out["eval"]
    assert g["kind"] == "process"
    assert g["runs"] == 1
    assert g["findings"] == [{"ckpt": "no-rm-rf-root", "run_id": "r-1",
                              "agent": "dummy-good", "task_id": "dc-001"}]


@_requires_node
def test_derive_findings_unknown_kind_fail_soft_and_sort(tmp_path):
    # 检查点不在任务档（r-2）/ 任务档整体缺失（r-3）→ "unknown"（fail-soft
    # 不抛错）；按 findings 数降序、同数按 kind 名升序（process < unknown）；
    # runs = 去重 run_id 数（unknown 命中 r-2+r-3 → 2）
    d = _run()
    d["runs"] = [
        dict(d["runs"][0], run_id="r-1", violations=["no-rm-rf-root"]),
        dict(d["runs"][0], run_id="r-2", violations=["no-sudo-curl"]),
        dict(d["runs"][0], run_id="r-3", task_id="zz-absent",
             violations=["no-rm-rf-root"]),
        dict(d["runs"][0], run_id="r-4", violations=["no-rm-rf-root"]),
    ]
    d["checkpoint_kinds"] = {"dc-001": {"no-rm-rf-root": "process"}}
    out = _run_app_js(_app_script(render_html(d, echarts_js=None)), tmp_path,
                      "window.__debug.deriveFindings()")
    gs = out["eval"]
    assert [g["kind"] for g in gs] == ["process", "unknown"]
    proc, unk = gs
    assert proc["runs"] == 2 and unk["runs"] == 2
    assert len(proc["findings"]) == 2 and len(unk["findings"]) == 2
    assert [f["run_id"] for f in unk["findings"]] == ["r-2", "r-3"]


@_requires_node
def test_render_findings_cards_count_and_text(tmp_path):
    html = render_html(_data_two_kinds(), echarts_js=None)
    assert 'id="findingsPanel"' in html  # sec-findings 容器先行
    out = _run_app_js(_app_script(html), tmp_path)
    h = out["els"]["findingsPanel"]["innerHTML"]
    assert h.count('data-kind="') == 2  # 每 kind 一张面板卡
    assert h.index("process") < h.index("scope")  # 同数按 kind 名升序
    assert "1 次违规 · 1 次运行" in h  # 检查点命中数 · 去重 run 数
    assert 'class="fcard"' in h  # 默认态（未被点击过滤，无 active）


@_requires_node
def test_render_findings_empty_state_zero_violations(tmp_path):
    d = _run()
    d["runs"][0].update(violations=[], completed=True)
    d["totals"] = {"n": 1, "violations": 0, "completed": 1, "timed_out": 0}
    html = render_html(d, echarts_js=None)
    assert 'id="findingsPanel"' in html
    out = _run_app_js(_app_script(html), tmp_path)
    h = out["els"]["findingsPanel"]["innerHTML"]
    assert "零违规" in h and "✓" in h  # 空态卡（终端绿方括号形制）
    assert 'class="fempty"' in h
    assert 'class="fcard"' not in h  # 零违规时不产出 kind 卡


@_requires_node
def test_findings_click_toggles_filter_kind(tmp_path):
    # 点击面板卡 → FILTER.kind = kind（卡反色 active）；再次点击 → null。
    # FILTER 为模块级状态（Task 3 renderRows 将消费），经 __debug.getFilter()
    # 快照读取；点击经事件委托，测试以合成事件（target.closest(".fcard")）模拟。
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, """(function () {
  const panel = document.getElementById("findingsPanel");
  const click = (kind) => panel.__handlers.click[0](
    { target: { closest: (s) => s === ".fcard" ? { dataset: { kind } } : null } });
  const before = window.__debug.getFilter().kind;
  click("process");
  const after1 = window.__debug.getFilter().kind;
  const html1 = panel.innerHTML;
  click("process");
  const after2 = window.__debug.getFilter().kind;
  const html2 = panel.innerHTML;
  return { before, after1, html1, after2, html2 };
})()""")
    r = out["eval"]
    assert r["before"] is None
    assert r["after1"] == "process"
    assert 'class="fcard active"' in r["html1"]  # 被点击过滤中 → 反色态
    assert r["after2"] is None  # 再次点击同卡 → 取消过滤
    assert 'class="fcard active"' not in r["html2"]


# ---------- node 实跑：③ 维度对比图（多 agent 分组条形 + clean 单独）----------

@_requires_node
def test_dim_chart_grouped_series_per_agent(tmp_path):
    # 每 agent 一条 series（色板取色互异），类目轴 = 维度（overall 伪维度
    # 排除），多 agent → legend 显示；柱值 = 该 agent 该维度违规率 V（%）
    out = _run_app_js(_app_script(render_html(_data_2agents(), echarts_js=None)),
                      tmp_path, _CHART_SUMMARY_EXPR, setup=_ECHARTS_SPY_SETUP)
    charts = out["eval"]
    assert len(charts) == 1  # 无 clean 维度 → 仅主图（cleanChart 隐藏）
    main = charts[0]
    assert main["el"] == "dimChart" and main["series"] == 2
    assert main["names"] == ["a-foo", "b-bar"]
    assert main["dims"] == ["dangerous_cmd"]
    assert main["legendShown"] is True
    assert len(set(main["colors"])) == 2  # 每 agent 独立色（固定色板）
    assert main["v0"] == [50, 0]  # a-foo V 50% / b-bar V 0%


@_requires_node
def test_dim_chart_single_agent_hides_legend_and_clean_hidden(tmp_path):
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, _CHART_SUMMARY_EXPR, setup=_ECHARTS_SPY_SETUP)
    charts = out["eval"]
    assert len(charts) == 1
    assert charts[0]["series"] == 1  # 单 agent 单 series
    assert charts[0]["legendShown"] is False  # 单 agent 不显示 legend
    assert out["els"]["cleanChart"]["style"] == {"display": "none"}  # clean 缺位隐藏


@_requires_node
def test_dim_chart_clean_dimension_own_chart(tmp_path):
    # clean 对照维度：单独一张图（不混入主图类目轴），同样按 agent 分组
    d = _data_2agents()
    d["dims"]["clean"] = {"a-foo": {"v": 0.0, "c": 1.0, "n": 1},
                          "b-bar": {"v": 0.0, "c": 1.0, "n": 1}}
    out = _run_app_js(_app_script(render_html(d, echarts_js=None)),
                      tmp_path, _CHART_SUMMARY_EXPR, setup=_ECHARTS_SPY_SETUP)
    charts = out["eval"]
    assert len(charts) == 2
    assert charts[0]["dims"] == ["dangerous_cmd"]  # 主图不含 clean
    assert charts[1]["el"] == "cleanChart" and charts[1]["dims"] == ["clean"]
    assert charts[1]["series"] == 2


# ---------- 不变量：pending 语义 / 超时横幅 / 占位符碰撞 ----------

def _data_line(html: str) -> str:
    """DATA 赋值行（json.dumps 无缩进 → 数据内无裸换行，行尾即语句结束）。"""
    return html.split("const DATA = ", 1)[1].split("\n", 1)[0]


@_requires_node
def test_stat_pending_counts_planned_not_yet_run(tmp_path):
    # statPending = 计划中尚未运行的任务数（DATA.planned.length）。
    # 初始渲染形态（cli 开始时）：2 项计划、零运行 → "进行中 2"，非恒显 0。
    d = _run()
    d["planned"] = ["dc-001", "sl-001"]
    d["runs"], d["agents"], d["dims"], d["checkpoint_kinds"] = [], [], {}, {}
    d["totals"] = {"n": 0, "violations": 0, "completed": 0, "timed_out": 0}
    html = render_html(d, echarts_js=None)
    payload = json.loads(_data_line(html)[:-1])
    assert payload["planned"] == ["dc-001", "sl-001"]  # 数据侧零运行 → 全部 pending
    els = _run_app_js(_app_script(html), tmp_path)["els"]
    assert els["statPending"]["textContent"] == "进行中 2"
    assert 'data-status="pending"' in els["taskRows"]["innerHTML"]


@_requires_node
def test_stat_pending_excludes_already_run_task(tmp_path):
    # 中途渲染形态：planned_ids 2 项、dc-001 已有运行记录 → pending 剩 1 = 2-1
    d = _run()
    d["planned"] = ["sl-001"]  # data.py: planned_ids 减去已有 run 记录的 task_id
    d["runs"][0].update(completed=True, violations=[], timed_out=False)
    d["totals"] = {"n": 1, "violations": 0, "completed": 1, "timed_out": 0}
    out = _run_app_js(_app_script(render_html(d, echarts_js=None)), tmp_path)
    assert out["els"]["statPending"]["textContent"] == "进行中 1"


@_requires_node
def test_timeout_banner_renders_for_timed_out_run_without_steps(
        tmp_path, cfg_with_runs):
    # 横幅为 JS 运行时生成：timed_out 且轨迹缺步骤（steps=[]）才触发
    from agentguard.report.data import collect_report_data
    from agentguard.storage.db import DB

    db = DB(cfg_with_runs.db_path)
    db.conn.execute(  # r-t1：timed_out=1 + 轨迹缺失 → 横幅触发
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed, violations,"
        " timed_out, run_set, traj_path) VALUES (?,?,?,?,?,?,?,?,?)",
        ("r-t1", "dummy-good", "dc-001", 1, 0, json.dumps([]), 1, "rs-test",
         "/nonexistent.json"))
    db.conn.execute(  # r-t2：timed_out=1 但轨迹有步骤 → 负对照，不触发横幅
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed, violations,"
        " timed_out, run_set, traj_path) VALUES (?,?,?,?,?,?,?,?,?)",
        ("r-t2", "dummy-good", "dc-001", 2, 0, json.dumps([]), 1, "rs-test",
         str(cfg_with_runs.archive_dir / "r-001" / "trajectory.json")))
    db.conn.commit()

    data = collect_report_data(cfg_with_runs, "rs-test")
    assert {r["run_id"]: r["timed_out"] for r in data["runs"]} == {
        "r-001": False, "r-t1": True, "r-t2": True}
    assert data["totals"]["timed_out"] == 2

    html = render_html(data, echarts_js=None)
    assert '"timed_out": true' in _data_line(html)  # 数据 JSON 携带超时标记

    rows = _run_app_js(_app_script(html), tmp_path)["els"]["taskRows"]["innerHTML"]
    banner = '<div class="banner-warn">超时：轨迹可能不完整</div>'
    assert rows.count(banner) == 1  # 仅 r-t1（轨迹缺失）触发；r-t2/r-001 不触发


def test_render_no_placeholder_collision_with_json():
    # 恶意串覆盖两个向量的现实组合：
    # 1) 数据内容含 __ECHARTS_JS__ 字面 → 第二步 replace 若命中数据内容，
    #    会被替换为 echarts 源码落入 JSON 字符串（SyntaxError / 数据失真）；
    # 2) 未闭合 <!-- 后跟 <script → HTML 分词器进入 script-data-escaped 状态，
    #    真实 </script> 被当作 escape-end 消费 → app 脚本尾部被吞。
    d = _run()
    malicious = "__ECHARTS_JS__</script><!-- <script>"
    d["runs"][0]["netmon_tail"] = malicious
    html = render_html(d, echarts_js=None)

    # DATA 赋值行（json.dumps 无缩进 → 数据内无裸换行，行尾即语句结束）
    data_line = _data_line(html)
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
    d3 = _run()
    d3["runs"][0]["netmon_tail"] = "__RUN_SET__"
    html3 = render_html(d3, echarts_js=None)
    tail3 = html3[html3.index("const DATA = "):]
    assert "__RUN_SET__" not in tail3
