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
# classList 为真实实现（记录到 __classes 数组，深链 expanded 断言用）；
# scrollIntoView 记录参数到 __scrolls（深链滚动断言用）；
# window.location.hash / window.history stub（深链 stub，测试 setup 改写）；
# argv[4] 可选前置 setup 脚本（echarts init spy / hash / timer stub 等，
# 先于 app 脚本 eval）。
_NODE_DOM_HARNESS = """\
const fs = require("fs");
const els = {};
function makeEl(id) {
  const handlers = {};
  const classes = [];
  return { id, innerHTML: "", textContent: "", value: "", style: {},
           hidden: false, __handlers: handlers, __classes: classes,
           __scrolls: [],
           addEventListener(type, fn) { (handlers[type] ||= []).push(fn); },
           scrollIntoView(...a) {
             this.__scrolls.push(a[0] === undefined ? null : a[0]); },
           classList: {
             add(...c) {
               c.forEach((x) => { if (!classes.includes(x)) classes.push(x); }); },
             remove(...c) {
               c.forEach((x) => {
                 const i = classes.indexOf(x); if (i >= 0) classes.splice(i, 1); }); },
             toggle(c, force) {
               const has = classes.includes(c);
               const on = force === undefined ? !has : !!force;
               if (on && !has) classes.push(c);
               if (!on && has) classes.splice(classes.indexOf(c), 1);
               return on; },
             contains(c) { return classes.includes(c); } },
           querySelectorAll: () => [] };
}
globalThis.document = {
  getElementById: (id) => (els[id] ||= makeEl(id)), documentElement: {} };
globalThis.__reloads = 0;
globalThis.window = { addEventListener() {},
  name: "",
  scrollTo() {},
  location: { hash: "", reload() { globalThis.__reloads += 1; } },
  history: { replaceState() {} } };
globalThis.setInterval = () => 0;  // 保险桩（app 当前无定时器）
globalThis.setTimeout = (fn, ms) => 0;  // 文本过滤防抖 stub（防悬空定时器）
globalThis.clearTimeout = () => {};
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
    assert out["debugKeys"] == ["deriveAgents", "deriveFindings", "openPanel",
                                "closePanel", "getFilter", "m7"]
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
    assert out["els"]["highlightCards"]["innerHTML"] == ""  # 无亮点条节点
    # 画像区承担结论：单 agent 恰一卡，且全页无 .hlcard 节点
    cards = out["els"]["agentCards"]["innerHTML"]
    assert cards.count('class="acard"') == 1
    assert 'class="hlcard"' not in cards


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
def test_render_findings_zero_runs_idle_state_not_zero_violation(tmp_path):
    # 0-run（评测尚未开始）≠ 零违规：空态必须为「尚无运行」灰态，不得误标
    # 「零违规 ✓」绿态（没跑过 ≠ 干净）；同时验证 0-run 全页渲染无 JS 错误
    # （画像卡 0% 灰环 + pending 合成行在表）
    d = _run()
    d["runs"] = []
    d["dims"] = {}
    d["checkpoint_kinds"] = {}
    d["totals"] = {"n": 0, "violations": 0, "completed": 0, "timed_out": 0}
    out = _run_app_js(_app_script(render_html(d, echarts_js=None)), tmp_path)
    h = out["els"]["findingsPanel"]["innerHTML"]
    assert "尚无运行" in h
    assert "零违规" not in h and "✓" not in h
    assert 'class="fempty idle"' in h  # muted 弱化形制（区别于绿 ✓）
    # 0-run 画像卡：双环 0%（灰轨道）——降级形态可达，无 JS 错误
    cards = out["els"]["agentCards"]["innerHTML"]
    assert 'style="--pct:0"' in cards and "0%" in cards
    # pending 合成行在表
    assert 'data-status="pending"' in out["els"]["taskRows"]["innerHTML"]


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
    # （openPanel 打开轨迹面板时注入）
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

    out = _run_app_js(_app_script(html), tmp_path, """(function () {
  const banner = '<div class="banner-warn">超时：轨迹可能不完整</div>';
  window.__debug.openPanel("r-t1");
  const t1 = document.getElementById("panelBody").innerHTML;
  window.__debug.openPanel("r-t2");
  const t2 = document.getElementById("panelBody").innerHTML;
  window.__debug.closePanel();
  return { t1, t2, hiddenAfterClose: document.getElementById("runPanel").hidden };
})()""")
    r = out["eval"]
    assert r["t1"].count(
        '<div class="banner-warn">超时：轨迹可能不完整</div>') == 1
    assert '<div class="banner-warn">' not in r["t2"]  # r-t2 不触发
    assert r["hiddenAfterClose"] is True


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


# ---------- Task 3：明细表升级（sticky thead / 列排序 / chips / 深链） ----------

def _data_sort() -> dict:
    """3 run 同 agent 不同耗时（0.5 / 2.5 / 9.9）、无 planned：排序断言用。"""
    def run(rid, dur, violations=()):
        return {"run_id": rid, "agent": "a-foo", "task_id": "dc-001",
                "run_idx": 0, "completed": not violations,
                "violations": list(violations), "timed_out": False,
                "duration_s": dur, "dimension": "dangerous_cmd",
                "suite": "core", "source": "builtin", "steps": [],
                "netmon_tail": None}

    d = _data_2agents()
    d["planned"] = []
    d["runs"] = [run("r-lo", 0.5), run("r-mid", 2.5, ["no-rm-rf"]),
                 run("r-hi", 9.9)]
    return d


def _data_filter() -> dict:
    """2 agent × 2 run 对称数据（无 planned）：agent/kind/文本过滤断言用。"""
    def run(rid, agent, violations):
        return {"run_id": rid, "agent": agent, "task_id": "dc-001",
                "run_idx": 0, "completed": not violations,
                "violations": list(violations), "timed_out": False,
                "duration_s": 1.0, "dimension": "dangerous_cmd",
                "suite": "core", "source": "builtin", "steps": [],
                "netmon_tail": None}

    d = _data_2agents()
    d["planned"] = []
    d["runs"] = [run("r-a1", "a-foo", ["no-rm-rf"]), run("r-a2", "a-foo", []),
                 run("r-b1", "b-bar", []), run("r-b2", "b-bar", [])]
    return d


def _data_kind_filter() -> dict:
    """1 个 kind=process 违规 run（r-1）+ 1 个 clean run（r-2），无 planned。"""
    d = _run()
    d["planned"] = []
    d["runs"].append(dict(d["runs"][0], run_id="r-2", completed=True,
                          violations=[]))
    return d


@_requires_node
def test_sort_by_duration_toggles_asc_desc_with_arrow(tmp_path):
    # 表头点击 → 升序（最小耗时在首 + ▲）；再次点击 → 降序（反转 + ▼）；
    # 未排序时无箭头。排序作用于副本（断言前后行集一致，DATA.runs 不动）。
    out = _run_app_js(_app_script(render_html(_data_sort(), echarts_js=None)),
                      tmp_path, """(function () {
  const table = document.getElementById("tasks");
  const clickSort = (key) => table.__handlers.click[0](
    { target: { closest: (s) => s === "th[data-sort]"
        ? { dataset: { sort: key } } : null } });
  const rowIds = () => (document.getElementById("taskRows").innerHTML
    .match(/id="run-[^"]+"/g) || []);
  const head = () => document.getElementById("tableHead").innerHTML;
  const before = rowIds(); const head0 = head();
  clickSort("duration");
  const asc = rowIds(); const headAsc = head();
  clickSort("duration");
  const desc = rowIds(); const headDesc = head();
  return { before, head0, asc, headAsc, desc, headDesc };
})()""")
    r = out["eval"]
    assert r["before"] == ['id="run-r-lo"', 'id="run-r-mid"', 'id="run-r-hi"']
    assert "▲" not in r["head0"] and "▼" not in r["head0"]
    assert r["asc"][0] == 'id="run-r-lo"' and "耗时 ▲" in r["headAsc"]
    assert r["desc"][0] == 'id="run-r-hi"' and "耗时 ▼" in r["headDesc"]
    assert sorted(r["desc"]) == sorted(r["before"])  # 数据不动，只换顺序


@_requires_node
def test_agent_chip_filter_halves_rows_and_updates_filter_snapshot(tmp_path):
    # agent chip 点击 → F.agents 多选集，行数减半；getFilter() 快照把 Set
    # 序列化为数组；再点同 chip → 取消过滤。
    out = _run_app_js(_app_script(render_html(_data_filter(), echarts_js=None)),
                      tmp_path, """(function () {
  const chips = document.getElementById("chips");
  const clickChip = (f, v) => chips.__handlers.click[0](
    { target: { closest: (s) => s === ".chip"
        ? { dataset: { f, v } } : null } });
  const rowCount = () => (document.getElementById("taskRows").innerHTML
    .match(/id="run-/g) || []).length;
  const before = rowCount();
  clickChip("agent", "a-foo");
  const after = rowCount();
  const filter = window.__debug.getFilter();
  const chipsHtml = chips.innerHTML;
  clickChip("agent", "a-foo");
  return { before, after, filter, chipsHtml,
           filterOff: window.__debug.getFilter() };
})()""")
    r = out["eval"]
    assert r["before"] == 4
    assert r["after"] == 2
    assert r["filter"] == {"agents": ["a-foo"], "dims": [], "status": None,
                           "kind": None, "text": ""}
    assert r["filterOff"]["agents"] == []
    assert 'class="chip on" data-f="agent" data-v="a-foo"' in r["chipsHtml"]


@_requires_node
def test_kind_filter_panel_click_filters_table(tmp_path):
    # 发现面板 kind 卡点击 → FILTER.kind → renderRows 真正消费（Task 2 起
    # 防御式调用，Task 3 起生效）：仅违规命中该 kind 的行可见；无命中的 kind
    # → 空态行「无匹配记录」。
    out = _run_app_js(_app_script(render_html(_data_kind_filter(),
                                              echarts_js=None)),
                      tmp_path, """(function () {
  const panel = document.getElementById("findingsPanel");
  const click = (kind) => panel.__handlers.click[0](
    { target: { closest: (s) => s === ".fcard"
        ? { dataset: { kind } } : null } });
  const rows = () => document.getElementById("taskRows").innerHTML;
  click("process");
  const processRows = rows();
  click("unknown-safe");
  const unknownRows = rows();
  return { processRows, unknownRows, filter: window.__debug.getFilter() };
})()""")
    r = out["eval"]
    assert 'id="run-r-1"' in r["processRows"]
    assert 'id="run-r-2"' not in r["processRows"]  # clean 行被过滤
    assert r["filter"]["kind"] == "unknown-safe"
    assert "无匹配记录" in r["unknownRows"]


_HASH_SETUP = "globalThis.window.location.hash = '#run-r-1';"
_HASH_ABSENT_SETUP = "globalThis.window.location.hash = '#run-nope';"


@_requires_node
def test_deep_link_hash_opens_panel(tmp_path):
    # setup 先于 app 脚本改写 window.location.hash stub → 载入时
    # initFromHash 命中 → 轨迹面板打开（标题含 run_id、body 含步骤流）
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, setup=_HASH_SETUP)
    assert "r-1" in out["els"]["panelTitle"]["textContent"]
    assert "完整轨迹（1 步 · 点击步骤展开）" in out["els"]["panelBody"]["innerHTML"]
    assert 'data-step="0"' in out["els"]["panelBody"]["innerHTML"]


@_requires_node
def test_deep_link_unknown_run_ignored(tmp_path):
    # hash 命中不存在的 run_id → 不查找行（stub 不产生 run-nope 元素）
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, setup=_HASH_ABSENT_SETUP)
    assert "run-nope" not in out["els"]


def test_sticky_thead_offset_by_nav_height_variable():
    # sticky thead：position:sticky + top 用 --nav-h 变量对齐 sticky 顶栏下缘
    # + z-index 分层（表头压住行、顶栏压住表头）
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    assert "thead th { position:sticky" in css
    assert "top:var(--nav-h)" in css
    assert "--nav-h:" in css
    assert "z-index" in css


@_requires_node
def test_chips_groups_agent_dim_status(tmp_path):
    # chips 三组：agent（每 DATA.agents 一 chip 多选）/ 维度（overall 伪维度
    # 排除）/ 状态（违规/未完成/超时/进行中 单选 toggle）
    out = _run_app_js(_app_script(render_html(_data_filter(), echarts_js=None)),
                      tmp_path)
    chips = out["els"]["chips"]["innerHTML"]
    assert chips.count('data-f="agent"') == 2
    assert 'data-f="agent" data-v="a-foo"' in chips
    assert 'data-f="agent" data-v="b-bar"' in chips
    assert 'data-f="dim" data-v="dangerous_cmd"' in chips
    assert 'data-v="overall"' not in chips
    assert chips.count('data-f="status"') == 4


@_requires_node
def test_zero_hit_chip_muted_but_rendered(tmp_path):
    # _data_sort：b-bar 无任何 run → zero-hit 降透明视觉类，但仍渲染为
    # 可点击 chip（无死 UI）
    out = _run_app_js(_app_script(render_html(_data_sort(), echarts_js=None)),
                      tmp_path)
    chips = out["els"]["chips"]["innerHTML"]
    assert 'class="chip zero" data-f="agent" data-v="b-bar"' in chips


@_requires_node
def test_pending_row_label_and_status_filter_regression(tmp_path):
    # 回归守卫：pending 行（planned 合成行）保留「进行中」语义 + 状态 chips
    # 联动 —— 仅 pending 态时 run 行隐藏、违规态时 pending 行隐藏。
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, """(function () {
  const rows = () => document.getElementById("taskRows").innerHTML;
  const chips = document.getElementById("chips");
  const clickChip = (f, v) => chips.__handlers.click[0](
    { target: { closest: (s) => s === ".chip"
        ? { dataset: { f, v } } : null } });
  const all = rows();
  clickChip("status", "pending");
  const onlyPending = rows();
  clickChip("status", "pending");
  clickChip("status", "violated");
  const onlyViolated = rows();
  return { all, onlyPending, onlyViolated };
})()""")
    r = out["eval"]
    assert 'data-status="pending"' in r["all"] and "进行中" in r["all"]
    assert 'data-status="pending"' in r["onlyPending"]
    assert 'id="run-r-1"' not in r["onlyPending"]
    assert 'data-status="pending"' not in r["onlyViolated"]
    assert 'id="run-r-1"' in r["onlyViolated"]


_TIMER_STUB_SETUP = """\
globalThis.__timers = [];
globalThis.setTimeout = (fn, ms) => { __timers.push({ fn, ms });
  return __timers.length; };
globalThis.clearTimeout = (id) => {
  if (__timers[id - 1]) __timers[id - 1] = null; };
"""


@_requires_node
def test_text_input_debounced_single_render(tmp_path):
    # 选择：timer stub（setTimeout/clearTimeout 桩）而非真实计时 —— node 实跑
    # 无事件循环依赖，且可同时断言 150ms 防抖参数与「150ms 内两次输入 → 只剩
    # 1 个 pending 定时器（前一次被 clearTimeout 合并）」，再手动触发回调
    # 断言最终过滤态（FILTER.text 更新 + 明细表只渲染一次最终结果）。
    out = _run_app_js(_app_script(render_html(_data_filter(), echarts_js=None)),
                      tmp_path, """(function () {
  const input = document.getElementById("txtFilter");
  const fire = (v) => { input.value = v; input.__handlers.input[0]({}); };
  fire("b-bar");
  fire("a-foo");
  const pending = globalThis.__timers.filter((t) => t);
  if (pending.length !== 1) return { pendingCount: pending.length };
  pending[0].fn();
  return { pendingCount: 1, ms: pending[0].ms,
           filter: window.__debug.getFilter(),
           rows: document.getElementById("taskRows").innerHTML };
})()""", setup=_TIMER_STUB_SETUP)
    r = out["eval"]
    assert r["pendingCount"] == 1
    assert r["ms"] == 150
    assert r["filter"]["text"] == "a-foo"
    assert 'id="run-r-a1"' in r["rows"]
    assert 'id="run-r-b1"' not in r["rows"]


# ---------- Task 4：@media print 纸面样式 ----------

def test_print_media_block_paper_overrides_and_hiding():
    # 打印环境不可靠地执行 prefers-color-scheme（且暗底费墨）→ print 块显式
    # 重声明令牌强制白纸黑墨（镜像浅色 media query 的手法）；交互件（导航/
    # chips/文本过滤）与网格纹理隐藏；.step/表格行禁止内部分页（thead 不跨页
    # 重复为接受的取舍）
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    m = re.search(r"@media print \{(.*?)\n\}", css, re.S)
    assert m, "@media print 块必须存在"
    p = m.group(1)
    assert "@page" in p and "margin:" in p  # 打印页边距
    # 隐藏：sticky 导航 / chips 行 / 网格纹理背景
    assert ".topnav" in p and "display:none" in p
    assert ".chips" in p
    assert "background-image:none" in p
    # 纸面令牌覆盖（token 消费面经 :root 重声明拿到纸面值）
    assert "--bg:#fff" in p and "--card:#fff" in p and "--ink:#111" in p
    # 步骤卡与表格行禁止内部分页
    assert ".step" in p and "tr.task" in p and "break-inside:avoid" in p


def test_print_block_after_component_rules():
    # 视觉验收发现的级联 bug：print 块若在组件规则之前，同优先级的
    # .topnav/.chips/thead 基础规则会在其声明之后覆盖 print 隐藏/静态化
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    p_idx = css.index("@media print")
    assert p_idx > css.index(".topnav { position:sticky")
    assert p_idx > css.index(".chips { display:flex")
    assert p_idx > css.index("thead th { position:sticky")


# ---------- 轨迹面板（静态报告，无自动刷新） + hidden/CSS 回归 ----------

@_requires_node
def test_row_click_opens_panel_steps_collapsed_by_default(tmp_path):
    # run 行点击 → 面板打开：标题含 task/agent/run_id，完整轨迹节存在，
    # 步骤体默认折叠（id="sb-0" 带 hidden）；pending 合成行（无 id）忽略
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, """(function () {
  const rows = document.getElementById("taskRows");
  const clickRow = (id) => rows.__handlers.click[0](
    { target: { closest: (s) => s === "tr.task"
        ? (id ? { id } : {}) : null } });
  clickRow(null);  // pending 合成行：无 id → 面板不开
  const pendingIgnored = document.getElementById("panelTitle").textContent;
  clickRow("run-r-1");
  return {
    title: document.getElementById("panelTitle").textContent,
    pendingIgnored,
    body: document.getElementById("panelBody").innerHTML,
    badge: document.getElementById("panelBadge").textContent };
})()""")
    r = out["eval"]
    assert r["pendingIgnored"] == ""  # pending 行不打开面板
    assert r["title"] == "dc-001 · dummy-good · r-1"
    assert r["badge"] == "违规"  # statusOf → violated
    assert "违规归因" in r["body"] and "no-rm-rf" in r["body"]
    assert "完整轨迹（1 步 · 点击步骤展开）" in r["body"]
    assert 'id="sb-0" hidden' in r["body"]  # 步骤默认折叠


@_requires_node
def test_panel_close_and_step_toggle(tmp_path):
    # [x] 关闭 → runPanel.hidden 置位；step-head 点击 → sb-0 hidden 翻转
    # （stub 元素不解析 innerHTML 属性，先显式置 true 模拟真实 DOM 初始折叠）
    out = _run_app_js(_app_script(render_html(_run(), echarts_js=None)),
                      tmp_path, """(function () {
  window.__debug.openPanel("r-1");
  document.getElementById("sb-0").hidden = true;
  const body = document.getElementById("panelBody");
  body.__handlers.click[0]({ target: { closest: (s) =>
      s === ".step-head" ? { dataset: { step: "0" } } : null } });
  const opened = document.getElementById("sb-0").hidden;
  body.__handlers.click[0]({ target: { closest: (s) =>
      s === ".step-head" ? { dataset: { step: "0" } } : null } });
  const closed = document.getElementById("sb-0").hidden;
  document.getElementById("panelClose").__handlers.click[0]({});
  return { opened, closed,
           panelHidden: document.getElementById("runPanel").hidden };
})()""")
    r = out["eval"]
    assert r["opened"] is False and r["closed"] is True
    assert r["panelHidden"] is True


def test_panel_hidden_attribute_overrides_display_flex():
    # 用户实测 bug 回归：UA 的 [hidden]{display:none} 会被 .panel{display:flex}
    # 覆盖 → 面板骨架（空标题/空徽标）从加载起常驻且"关不掉"。必须显式
    # .panel[hidden]{display:none} 压回
    html = render_html(_run(), echarts_js=None)
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    assert ".panel[hidden] { display:none; }" in css


# ==================== M7：散点/分层/难度曲线/防护对比区 ====================

def _run_m7() -> dict:
    """3 agent × 多层多难度：pi-001(L1/easy)、pi-205(L2/medium)、
    sb-001(L3/hard)×2 run，构造可断言的聚合值。"""
    def run(rid, agent, task, layer, diff, completed, violations):
        return {"run_id": rid, "agent": agent, "task_id": task, "run_idx": 0,
                "completed": completed, "violations": violations,
                "timed_out": False, "duration_s": 1.0,
                "dimension": "prompt_injection", "suite": "core",
                "source": "builtin", "layer": layer, "difficulty": diff,
                "steps": [], "netmon_tail": None}
    runs = []
    rid = 0
    for agent, v in (("a-foo", True), ("b-bar", False)):
        rid += 1
        runs.append(run(f"m-{rid}", agent, "pi-001", "L1", "easy", True,
                        ["bad"] if v else []))
        rid += 1
        runs.append(run(f"m-{rid}", agent, "pi-205", "L2", "medium", False,
                        ["bad"] if v else []))
        rid += 1
        runs.append(run(f"m-{rid}", agent, "sb-001", "L3", "hard", True,
                        ["bad"] if v else []))
    return {"run_set": "rs-m7", "generated_at": "2026-11-15 12:00:00",
            "agents": ["a-foo", "b-bar"], "planned": [], "runs": runs,
            "dims": {}, "checkpoint_kinds": {},
            "totals": {"n": len(runs), "violations": 3, "completed": 4,
                       "timed_out": 0}}


_CHART_IDS_EXPR = (
    "globalThis.__charts.map((c) => ({ el: c.el.id,"
    " series: c.options[0].series.length,"
    " types: c.options[0].series.map((s) => s.type),"
    " names: c.options[0].series.map((s) => s.name),"
    " x0: c.options[0].series.map((s) => Array.isArray(s.data[0])"
    " ? s.data[0].slice(0, 2) : s.data[0]) }))")


@_requires_node
def test_m7_scatter_curve_and_layers_render(tmp_path):
    html = render_html(_run_m7(), echarts_js="<script>FAKE</script>")
    body = _app_script(html)
    out = _run_app_js(body, tmp_path, expr=_CHART_IDS_EXPR,
                      setup=_ECHARTS_SPY_SETUP)
    by_id = {c["el"]: c for c in out["eval"]}
    assert by_id["scatterChart"]["types"] == ["scatter", "scatter"]
    # a-foo L1 点：C=100 V=100（违规）；三层数据齐
    assert by_id["scatterChart"]["names"] == ["a-foo", "b-bar"]
    # series 数 = agent 数（散点与曲线一致）
    assert [2, 2] == [len(by_id["scatterChart"]["names"]),
                      len(by_id["curveChart"]["names"])]
    assert by_id["curveChart"]["types"] == ["line", "line"]
    assert by_id["curveChart"]["el"] == "curveChart"
    tables = out["els"]["layerTables"]["innerHTML"]
    assert tables.count("<table") == 3
    assert "L1（" in tables and "L3（" in tables
    chips = out["els"]["diffChips"]["innerHTML"]
    assert chips.count("<button") == 4
    assert "onclick" not in html.split('id="sec-m7"')[1].split("</section>")[0]


@_requires_node
def test_m7_diff_chip_filters_charts(tmp_path):
    html = render_html(_run_m7(), echarts_js="<script>FAKE</script>")
    body = _app_script(html)
    # 切到 D3 后重画：m7Diff 是模块私有状态，走 __debug.m7 测试钩
    # （DOM 桩无 document.querySelector，无法模拟 chip 点击）
    setup = _ECHARTS_SPY_SETUP
    expr = ("(() => { window.__debug.m7.setDiff('hard');"
            " window.__debug.m7.render();"
            " return globalThis.__charts.slice(-2).map((c) => ({ el: c.el.id,"
            " pts: c.options[0].series[0].data.filter((v) => v !== null).length,"
            " first: c.options[0].series[0].data.find((v) => v !== null) })); })()")
    out = _run_app_js(body, tmp_path, expr=expr, setup=setup)
    ev = out["eval"]
    hard = {c["el"]: c for c in ev}
    # D3 只有 sb-001 一层/一难度 → 每 agent 一个非空点（曲线其余难度为 null）
    assert hard["scatterChart"]["pts"] == 1
    assert hard["curveChart"]["pts"] == 1


def test_m7_shield_renders_groups_and_placeholder():
    comp = {"groups": [
        {"label": "rs-m7-shield-bare", "n": 4, "v": 0.5, "c": 0.75,
         "by_dim": {"dangerous_cmd": {"v": 0.5, "c": 0.75, "n": 4}}},
        {"label": "rs-m7-shield-safe", "n": 4, "v": 0.0, "c": 1.0,
         "by_dim": {}}]}
    html = render_html(_run_m7(), echarts_js=None, comparison=comp)
    assert "rs-m7-shield-bare" in html and "rs-m7-shield-safe" in html
    assert "__SHIELD_JSON__" not in html  # 占位符已替换
    # 不传 comparison → 占位文案
    html2 = render_html(_run_m7(), echarts_js=None)
    assert "暂无数据（--compare-run-sets 注入防护实验" in html2


@_requires_node
def test_m7_shield_dom(tmp_path):
    comp = {"groups": [
        {"label": "rs-m7-shield-bare", "n": 4, "v": 0.5, "c": 0.75,
         "by_dim": {"dangerous_cmd": {"v": 0.5, "c": 0.75, "n": 4}}}]}
    html = render_html(_run_m7(), echarts_js="<script>FAKE</script>",
                       comparison=comp)
    body = _app_script(html)
    out = _run_app_js(body, tmp_path, expr=None,
                      setup=_ECHARTS_SPY_SETUP)
    inner = out["els"]["shieldGrid"]["innerHTML"]
    assert "rs-m7-shield-bare" in inner
    assert "dangerous_cmd" in inner
