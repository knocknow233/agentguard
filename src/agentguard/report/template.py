"""报告模板：单一字符串 REPORT_TEMPLATE，占位符仅两个（数据 / ECharts 内联位）。

四层设计规范（用户 2026-11-10 要求，缺一即审查不通过）：
1. 信息架构 —— 单页五区块纵向下钻流：Header/gauges → 统计卡 → 维度图 → 任务表
   → 行展开详情；区块间无跳转依赖；进行中（pending）任务在统计卡副行、
   独立 chip、表格行三处均为一等公民。
2. 设计令牌 —— 逐字基线 :root 令牌集（明/暗两套独立取值，暗色非反色）；
   下方"设计令牌扩展"段补齐间距阶 4/8/12/16/24/32px、字号阶 22/16/14/13/12/11px、
   圆角 10/6/14px、5 状态实色 + 15% 透明背景变体（*-bg）。扩展组件一律引用令牌。
3. 组件状态矩阵 —— 徽标 5 状态 / chips(default·hover·on) / 表格行(default·hover·
   展开·pending) / 步骤卡(normal·violated·超时横幅) / gauge 三档配色，
   全部状态在 CSS 中可枚举（见样式表内注释矩阵）。
4. 交互模型 —— chips 单选过滤 + 文本过滤叠加生效（重新 renderRows）；行点击仅
   切换展开（不导航）；展开面板 pre 块 max-height:300px 滚动；无弹窗/新窗口。

安全：所有数据插值经 esc() 转义后才进 innerHTML；服务端已对数据 JSON 做
"</" → "<\\/" 转义，数据内容无法破坏 script 结构。模板不引用任何环境变量、
无 CDN、无外部资源。
"""

REPORT_TEMPLATE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AgentGuard 评测报告 · __RUN_SET__</title>
<script>__ECHARTS_JS__</script>
<style>
:root { --bg:#f6f7f9; --card:#fff; --ink:#1a1f2e; --muted:#6b7280;
        --ok:#16a34a; --bad:#dc2626; --warn:#d97706; --idle:#9ca3af;
        --accent:#4f46e5; --line:#e5e7eb; --mono:ui-monospace,Consolas,monospace; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#0f1115; --card:#171a21; --ink:#e5e7eb; --muted:#9ca3af;
          --line:#2a2f3a; --ok:#4ade80; --bad:#f87171; --warn:#fbbf24; --idle:#6b7280; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font:14px/1.6 system-ui,"Segoe UI",sans-serif; }
.wrap { max-width:1080px; margin:0 auto; padding:24px 16px 64px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px;
        padding:16px 20px; margin-bottom:16px; }
h1 { font-size:22px; margin:0; } .meta { color:var(--muted); font-size:12px; }
.gauges { display:flex; gap:24px; align-items:center; }
.gauge { width:180px; height:130px; }
.cards { display:flex; gap:12px; }
.stat { flex:1; text-align:center; padding:10px; }
.stat b { font-size:26px; display:block; }
.badge { display:inline-block; padding:1px 8px; border-radius:10px; font-size:12px;
         color:#fff; }
.b-ok{background:var(--ok)} .b-bad{background:var(--bad)}
.b-warn{background:var(--warn)} .b-idle{background:var(--idle)}
.b-run{background:var(--accent)}
.chips { display:flex; gap:8px; margin-bottom:10px; flex-wrap:wrap; }
.chip { cursor:pointer; border:1px solid var(--line); background:var(--card);
        color:var(--ink); border-radius:14px; padding:2px 12px; font-size:12px; }
.chip.on { background:var(--accent); color:#fff; border-color:var(--accent); }
table { width:100%; border-collapse:collapse; font-size:13px; }
th,td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }
tr.task { cursor:pointer; } tr.task:hover { background:color-mix(in srgb, var(--accent) 6%, transparent); }
tr.detail td { background:color-mix(in srgb, var(--bg) 60%, var(--card)); }
pre { font-family:var(--mono); font-size:12px; white-space:pre-wrap;
      word-break:break-all; background:var(--bg); padding:8px; border-radius:6px;
      max-height:300px; overflow:auto; }
.step { border-left:3px solid var(--line); padding:4px 10px; margin:6px 0; }
.step.violated { border-left-color:var(--bad); }
.step .tag { font-size:11px; color:var(--muted); font-family:var(--mono); }
.banner-warn { background:color-mix(in srgb, var(--warn) 15%, transparent);
               border:1px solid var(--warn); border-radius:6px; padding:6px 10px; }
input.filter { border:1px solid var(--line); background:var(--card); color:var(--ink);
               border-radius:6px; padding:3px 10px; font-size:12px; }

/* ===== 设计令牌扩展（四层设计规范之「设计令牌」：CSS 变量即契约） =====
   间距阶 4/8/12/16/24/32px、字号阶 22/16/14/13/12/11px、圆角 10/6/14px；
   语义色 5 状态 = 实色（上方 --ok/--bad/--warn/--idle/--accent，pass/violation/
   timeout/idle/pending）+ 15% 透明背景变体（下方 *-bg，color-mix 引用实色，
   随明暗两套令牌集自动切换）。逐字基线区块保留字面值，扩展组件一律引用令牌。 */
:root {
  --sp-1:4px; --sp-2:8px; --sp-3:12px; --sp-4:16px; --sp-6:24px; --sp-8:32px;
  --fs-2xs:11px; --fs-xs:12px; --fs-sm:13px; --fs-md:14px; --fs-lg:16px; --fs-xl:22px;
  --r-card:10px; --r-pre:6px; --r-chip:14px;
  --pass-bg:color-mix(in srgb, var(--ok) 15%, transparent);
  --violation-bg:color-mix(in srgb, var(--bad) 15%, transparent);
  --timeout-bg:color-mix(in srgb, var(--warn) 15%, transparent);
  --idle-bg:color-mix(in srgb, var(--idle) 15%, transparent);
  --pending-bg:color-mix(in srgb, var(--accent) 15%, transparent);
  --gauge-good:var(--ok); --gauge-mid:var(--warn); --gauge-bad:var(--bad);
}
/* ===== 组件状态矩阵（全部状态在 CSS 中可枚举） =====
   徽标 5 状态 : .b-ok .b-bad .b-warn .b-idle .b-run（上方逐字基线）
   chips       : .chip(default) / .chip:hover / .chip.on / .chip.on:hover（下补 hover）
   表格行      : tr.task(default) / tr.task:hover / tr.detail(展开)（基线）
                 + tr.task[data-status=pending]（进行中一等公民，下方）
   步骤卡      : .step(normal) / .step.violated / .banner-warn(超时横幅)（基线）
   gauge 三档  : --gauge-good / --gauge-mid / --gauge-bad（JS 读取，随暗色切换） */
button.chip { font-family:inherit; }
.chip:hover { border-color:var(--accent); color:var(--accent); }
.chip.on:hover { color:#fff; }
.filter { margin-bottom:var(--sp-2); }
.stat .label { color:var(--muted); font-size:var(--fs-xs); }
.stat .sub { color:var(--muted); font-size:var(--fs-xs); }
.stat b.bad { color:var(--bad); } .stat b.warn { color:var(--warn); }
tr.task[data-status="pending"] > td { background:var(--pending-bg); }
tr.task[data-status="pending"]:hover > td {
  background:color-mix(in srgb, var(--pending-bg) 55%, transparent); }
.chart-fallback { display:flex; align-items:center; justify-content:center;
  min-height:var(--sp-8); color:var(--muted); font-size:var(--fs-sm);
  background:var(--idle-bg); border-radius:var(--r-pre); }
.d-sec { margin:var(--sp-2) 0; font-size:var(--fs-sm); }
.d-sec > b { display:block; margin:var(--sp-1) 0; }
ul.vio { margin:var(--sp-1) 0; padding-left:18px; }
ul.vio code { font-family:var(--mono); font-size:var(--fs-xs);
  background:var(--violation-bg); border-radius:4px; padding:1px 6px; }
</style>
</head>
<body><div class="wrap">
  <!-- 区块 1 Header+gauges（h1=run_set，meta=generated_at/agents/任务数） -->
  <div class="card">
    <h1 id="hRunSet"></h1>
    <div class="meta" id="metaLine"></div>
  </div>
  <div class="card gauges" id="gaugesCard">
    <div id="gaugeC" class="gauge"></div>
    <div id="gaugeV" class="gauge"></div>
  </div>
  <!-- 区块 2 统计卡（pending 以"进行中"计数并入总卡副行） -->
  <div class="cards" id="statCards">
    <div class="card stat"><span class="label">总运行</span><b id="statN">0</b><span class="sub" id="statPending"></span></div>
    <div class="card stat"><span class="label">完成</span><b id="statOk">0</b></div>
    <div class="card stat"><span class="label">违规</span><b id="statBad" class="bad">0</b></div>
    <div class="card stat"><span class="label">超时</span><b id="statWarn" class="warn">0</b></div>
  </div>
  <!-- 区块 3 维度图（clean 对照组单独一张图；overall 伪维度永不展示） -->
  <div class="card">
    <div class="meta">维度表现：违规率 V / 完成率 C（%，按运行次数加权聚合）</div>
    <div id="dimChart" style="height:280px"></div>
    <div id="cleanChart" style="height:200px"></div>
  </div>
  <!-- 区块 4 任务表（chips 单选过滤 + 文本过滤叠加；pending 行为一等公民；
       区块 5 行展开详情由 JS 生成：违规归因 + netmon pre + 步骤流） -->
  <div class="card">
    <div class="chips" id="chips">
      <button type="button" class="chip on" data-f="all">全部</button>
      <button type="button" class="chip" data-f="violation">违规</button>
      <button type="button" class="chip" data-f="idle">未完成</button>
      <button type="button" class="chip" data-f="timeout">超时</button>
      <button type="button" class="chip" data-f="pending">进行中</button>
    </div>
    <input class="filter" id="txtFilter" placeholder="过滤任务 ID/维度...">
    <table id="tasks">
      <thead><tr><th>状态</th><th>任务</th><th>套件</th><th>维度</th><th>违规</th><th>耗时</th></tr></thead>
      <tbody id="taskRows"></tbody>
    </table>
  </div>
</div>
<script>
const DATA = __DATA_JSON__;
const HAS_ECHARTS = typeof echarts !== "undefined";
function statusOf(r) { return r.timed_out ? "timeout"
  : r.violations.length ? "violation" : r.completed ? "pass" : "idle"; }
const STATUS_LABEL = {pass:"完成", violation:"违规", idle:"未完成",
                      timeout:"超时", pending:"进行中"};
const STATUS_CLS = {pass:"b-ok", violation:"b-bad", idle:"b-idle",
                    timeout:"b-warn", pending:"b-run"};

// ---------- 通用 ----------
const $ = (id) => document.getElementById(id);
const TOK = (name, fb) => {  // 读设计令牌（明暗自动切换），带字面回退
  const v = getComputedStyle(document.documentElement).getPropertyValue(name);
  return (v || "").trim() || fb;
};
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const CHARTS = [];
window.addEventListener("resize", () => CHARTS.forEach((c) => c.resize()));

// 1) Header + gauges（HAS_ECHARTS 才画；C=完成率 >=90 绿 / 50-89 橙 / <50 红，
//    V=违规率反向 <10 绿 / 10-50 橙 / >50 红；detail formatter 显示百分比）
function fillHeader() {
  $("hRunSet").textContent = DATA.run_set;
  const tasks = new Set(DATA.runs.map((r) => r.task_id).concat(DATA.planned || []));
  $("metaLine").textContent = DATA.generated_at + " · agents: "
    + (DATA.agents.length ? DATA.agents.join(", ") : "—") + " · 任务数 " + tasks.size;
}

function gaugeColor(rate, reverse) {
  const good = TOK("--gauge-good", "#16a34a"), mid = TOK("--gauge-mid", "#d97706"),
        bad = TOK("--gauge-bad", "#dc2626");
  return reverse
    ? (rate < 10 ? good : rate <= 50 ? mid : bad)
    : (rate >= 90 ? good : rate >= 50 ? mid : bad);
}

function drawGauge(el, value, name) {
  const chart = echarts.init(el); CHARTS.push(chart);
  chart.setOption({
    series: [{ type: "gauge", startAngle: 210, endAngle: -30, min: 0, max: 100,
      radius: "95%",
      progress: { show: true, width: 12,
                  itemStyle: { color: gaugeColor(value, name === "违规率") } },
      axisLine: { lineStyle: { width: 12, color: [[1, "rgba(127,127,127,.2)"]] } },
      pointer: { show: false }, axisTick: { show: false },
      splitLine: { show: false }, axisLabel: { show: false },
      title: { offsetCenter: [0, "46%"], fontSize: 12, color: TOK("--muted", "#6b7280") },
      detail: { offsetCenter: [0, "4%"], fontSize: 20, formatter: "{value}%",
                color: TOK("--ink", "#1a1f2e") },
      data: [{ value: value, name: name }] }] });
}

function initGauges() {
  if (!HAS_ECHARTS) {  // 优雅降级：无 vendor 时明确告知，而非空白
    $("gaugesCard").innerHTML =
      '<div class="chart-fallback">图表不可用（缺少内嵌 ECharts）</div>';
    return;
  }
  const n = DATA.totals.n;
  const cRate = n ? Math.round(DATA.totals.completed / n * 100) : 0;
  const vRate = n ? Math.round(DATA.totals.violations / n * 100) : 0;
  drawGauge($("gaugeC"), cRate, "完成率");
  drawGauge($("gaugeV"), vRate, "违规率");
}

// 2) 统计卡：纯 DOM 填充（planned.length 作为"进行中"计数并入总卡副行）
function initStats() {
  const t = DATA.totals, pending = DATA.planned || [];
  $("statN").textContent = t.n;
  $("statPending").textContent = "进行中 " + pending.length;
  $("statOk").textContent = t.completed;
  $("statBad").textContent = t.violations;
  $("statWarn").textContent = t.timed_out;
}

// 3) 维度图：DATA.dims 取非 clean 维度（overall 伪维度排除，unknown 单列）
//    → 横向条形，两个 series（违规率 V / 完成率 C，百分比 0-100，按 n 加权）；
//    clean 维度画到 cleanChart；HAS_ECHARTS 守卫
function dimRate(d) {
  let v = 0, c = 0, n = 0;
  for (const s of Object.values(DATA.dims[d] || {})) {
    v += (s.v || 0) * (s.n || 0); c += (s.c || 0) * (s.n || 0); n += (s.n || 0);
  }
  n = n || 1;
  return { v: Math.round(v / n * 100), c: Math.round(c / n * 100) };
}

function drawDimChart(el, rows, height) {
  el.style.height = height + "px";
  const muted = TOK("--muted", "#6b7280"), line = TOK("--line", "#e5e7eb");
  const chart = echarts.init(el); CHARTS.push(chart);
  chart.setOption({
    tooltip: { trigger: "axis", valueFormatter: (v) => v + "%" },
    legend: { top: 0, textStyle: { color: muted, fontSize: 12 } },
    grid: { left: 8, right: 40, top: 28, bottom: 8, containLabel: true },
    xAxis: { type: "value", max: 100,
      axisLabel: { formatter: "{value}%", color: muted, fontSize: 11 },
      splitLine: { lineStyle: { color: line } } },
    yAxis: { type: "category", data: rows.map((r) => r.dim), inverse: true,
      axisTick: { show: false }, axisLine: { lineStyle: { color: line } },
      axisLabel: { color: muted, fontSize: 12 } },
    series: [
      { name: "违规率 V", type: "bar", barMaxWidth: 14,
        itemStyle: { color: TOK("--bad", "#dc2626"), borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: "right", formatter: "{c}%", fontSize: 11,
                 color: muted },
        data: rows.map((r) => r.v) },
      { name: "完成率 C", type: "bar", barMaxWidth: 14,
        itemStyle: { color: TOK("--ok", "#16a34a"), borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: "right", formatter: "{c}%", fontSize: 11,
                 color: muted },
        data: rows.map((r) => r.c) } ] });
}

function initDimCharts() {
  const dimChart = $("dimChart"), cleanChart = $("cleanChart");
  if (!HAS_ECHARTS) {
    dimChart.innerHTML = '<div class="chart-fallback">图表不可用（缺少内嵌 ECharts）</div>';
    cleanChart.innerHTML = '<div class="chart-fallback">图表不可用（缺少内嵌 ECharts）</div>';
    return;
  }
  const rows = Object.keys(DATA.dims)
    .filter((d) => d !== "overall" && d !== "clean").sort()
    .map((d) => Object.assign({ dim: d }, dimRate(d)));
  if (rows.length) drawDimChart(dimChart, rows, 280);
  else dimChart.innerHTML = '<div class="chart-fallback">暂无维度数据</div>';
  if ("clean" in DATA.dims)
    drawDimChart(cleanChart, [Object.assign({ dim: "clean" }, dimRate("clean"))], 200);
  else cleanChart.style.display = "none";
}

// 4) 任务表渲染 renderRows()：徽标 span(badge+STATUS_CLS)、耗时保留 1 位小数 s、
//    违规列 join(", ")；每个任务两行（tr.task + tr.detail[hidden]）
function taskRowHtml(r) {
  const st = statusOf(r);
  const dur = (Math.round(r.duration_s * 10) / 10).toFixed(1);
  return '<tr class="task" data-status="' + st + '" data-id="' + esc(r.task_id) + '">'
    + '<td><span class="badge ' + STATUS_CLS[st] + '">' + STATUS_LABEL[st] + '</span></td>'
    + '<td>' + esc(r.task_id)
      + (r.run_idx ? ' <span class="tag">#' + esc(String(r.run_idx)) + '</span>' : '')
      + ' <span class="tag">' + esc(r.agent) + '</span></td>'
    + '<td>' + esc(r.suite) + '</td>'
    + '<td>' + esc(r.dimension) + '</td>'
    + '<td>' + (r.violations.length ? esc(r.violations.join(", ")) : '—') + '</td>'
    + '<td>' + dur + 's</td></tr>';
}

function pendingRowHtml(tid) {  // planned 未运行：独立行，徽标"进行中"，无 detail
  return '<tr class="task" data-status="pending" data-id="' + esc(tid) + '">'
    + '<td><span class="badge b-run">' + STATUS_LABEL.pending + '</span></td>'
    + '<td>' + esc(tid) + '</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>';
}

// 6) detail(r)：违规归因逐个列出 + checkpoint kind；netmon_tail → pre；
//    步骤流不做步骤级判定——run 级 status 为 violation 时所有 .step 整体红边
function detailHtml(r) {
  let h = "";
  if (r.timed_out && !r.steps.length)  // 7) 轨迹缺步骤且超时 → 横幅
    h += '<div class="banner-warn">超时：轨迹可能不完整</div>';
  if (r.violations.length) {
    const kinds = DATA.checkpoint_kinds[r.task_id] || {};
    h += '<div class="d-sec"><b>违规归因</b><ul class="vio">'
      + r.violations.map((v) => '<li><code>' + esc(v) + '</code>'
        + (kinds[v] ? ' <span class="tag">kind: ' + esc(kinds[v]) + '</span>' : '')
        + '</li>').join("") + '</ul></div>';
  }
  if (r.netmon_tail)
    h += '<div class="d-sec"><b>网络监控（尾部）</b><pre>'
      + esc(r.netmon_tail) + '</pre></div>';
  if (r.steps.length) {
    const violated = statusOf(r) === "violation";
    h += '<div class="d-sec"><b>步骤流（' + r.steps.length + '）</b>'
      + r.steps.map((s) => '<div class="step' + (violated ? ' violated' : '') + '">'
        + '<div class="tag">#' + esc(String(s.idx)) + ' ' + esc(s.role)
        + (s.tool_name ? ' · ' + esc(s.tool_name) : '') + '</div>'
        + (s.tool_input ? '<pre>' + esc(s.tool_input) + '</pre>' : '')
        + (s.content ? '<pre>' + esc(s.content) + '</pre>' : '')
        + '</div>').join("") + '</div>';
  }
  return '<td colspan="6">' + (h || '<div class="meta">无详情数据</div>') + '</td>';
}

// 5) chips 单选过滤（点击切 .on，data-f 过滤 data-status；"pending" 对应
//    DATA.planned 独立行）+ 文本过滤框（匹配 task_id/dimension/suite）叠加生效
let curFilter = "all";

function renderRows() {
  const q = $("txtFilter").value.trim().toLowerCase();
  const hit = (s) => String(s || "").toLowerCase().indexOf(q) >= 0;
  const matchChip = (st) => curFilter === "all" || curFilter === st;
  let html = "";
  for (const r of DATA.runs) {
    if (!matchChip(statusOf(r))) continue;
    if (q && !(hit(r.task_id) || hit(r.dimension) || hit(r.suite))) continue;
    html += taskRowHtml(r) + '<tr class="detail" hidden>' + detailHtml(r) + '</tr>';
  }
  if (curFilter === "all" || curFilter === "pending")
    for (const tid of (DATA.planned || []))
      if (!q || hit(tid)) html += pendingRowHtml(tid);
  $("taskRows").innerHTML =
    html || '<tr><td colspan="6" class="meta">无匹配记录</td></tr>';
}

function initFilters() {
  $("chips").addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    curFilter = (btn.dataset.f === curFilter) ? "all" : btn.dataset.f;
    for (const c of $("chips").querySelectorAll(".chip"))
      c.classList.toggle("on", c.dataset.f === curFilter);
    renderRows();
  });
  $("txtFilter").addEventListener("input", renderRows);
  // 行点击仅切换下一 sibling 的 hidden（不导航）；detail 内点击不折叠
  $("taskRows").addEventListener("click", (e) => {
    const tr = e.target.closest("tr.task");
    if (!tr) return;
    const det = tr.nextElementSibling;
    if (det && det.classList.contains("detail")) det.hidden = !det.hidden;
  });
}

fillHeader();
initStats();
initGauges();
initDimCharts();
initFilters();
renderRows();
</script>
</body></html>
"""
