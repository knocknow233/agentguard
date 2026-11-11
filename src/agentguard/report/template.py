"""报告模板：终端取证（terminal-forensic）五区布局，单一字符串 REPORT_TEMPLATE。

占位符协议不变：__DATA_JSON__ / __ECHARTS_JS__ / __RUN_SET__（render.py 侧
转义/中和逻辑零改动）。四层设计规范（2026-11-10 确认稿）：

1. 信息架构 —— 单页五区结论先行 + sticky 锚点导航：
   ① sec-summary 结论条（亮点卡 ×2：最安全 = overall.v 最小并列取 c 大，
     最能干 = overall.c 最大并列取 v 小；单 agent 隐藏）+ 运行统计
     （pending「进行中」为一等公民）；② sec-agents Agent 画像卡（V/C 双环
     conic-gradient 三档色 + 违规/完成/超时计数 + 维度迷你条）；③ sec-dims
     维度对比（ECharts 分组条形：每 agent 一条 series、色板固定循环，
     overall 伪维度永不展示，clean 对照单独一张）；④ sec-findings
     违规发现面板（按 checkpoint kind 聚合，点击 kind 卡联动过滤明细表；
     零违规时空态卡）；⑤ sec-table 明细表（chips 过滤 + 文本过滤 +
     行展开详情，pending 行一等公民）。
2. 设计令牌 —— 暗色为基底（:root 直取终端三色），浅色经
   @media (prefers-color-scheme: light) 覆盖（语义色加深一档保证对比）；
   --mono 等宽栈为全文身份字体；标题大写 + letter-spacing 0.08em；
   border-radius 0（取证文书直角）；chips/徽标用方括号终端形制
   （[ 违规 ]，1px 语义边框 + 透明底）；仅保留有消费者的令牌（测试把关）。
3. 组件状态矩阵 —— chips(default/hover/on)、徽标 5 态、画像卡（0 run →
   环 0% 灰轨道）、表格行(default/hover/pending/violated/timeout 左缘条)、
   步骤卡(normal/violated/超时横幅)、发现面板 kind 卡(default/active 反色/
   零违规空态)，全部状态在 CSS 中可枚举。
4. 交互模型 —— chips 单选过滤 + 文本过滤叠加生效（重新 renderRows）；
   发现面板 kind 卡点击 → FILTER.kind 切换（再次点击同卡取消）→ 面板
   active 态重渲染 + renderRows 重画明细表（Task 3 起消费 FILTER.kind）；
   行点击仅切换展开（不导航）；展开面板 pre max-height:300px 滚动；
   图表不受过滤影响（聚合视角保持稳定参照）。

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
/* ===== 设计令牌（terminal-forensic）：暗色为基底，浅色经 media query 覆盖 ===== */
:root { --bg:#0b0e14; --card:#11151f; --ink:#e6e9f0; --muted:#8b93a7;
        --ok:#4ade80; --bad:#f87171; --warn:#fbbf24; --accent:#22d3ee;
        --line:#1c2230;
        --mono:ui-monospace,"Cascadia Mono","JetBrains Mono",Consolas,"Microsoft YaHei",monospace; }
@media (prefers-color-scheme: light) {
  :root { --bg:#f2f0e9; --card:#faf9f5; --ink:#171a21; --muted:#5b6272;
          --ok:#15803d; --bad:#b91c1c; --warn:#a16207; --accent:#0e7490;
          --line:#d9d4c7; }
}
* { box-sizing:border-box; }
body { margin:0; color:var(--ink); font-family:var(--mono); font-size:14px;
       line-height:1.6; background:var(--bg);
       /* 网格纹理：1px 线每 32px（取证图纸感） */
       background-image:
         repeating-linear-gradient(0deg, rgba(255,255,255,0.03) 0 1px, transparent 1px 32px),
         repeating-linear-gradient(90deg, rgba(255,255,255,0.03) 0 1px, transparent 1px 32px); }
.wrap { max-width:1080px; margin:0 auto; padding:24px 16px 64px; }
/* ===== sticky 顶部导航：左标题 · 中锚点 · 右生成时间 ===== */
.topnav { position:sticky; top:0; z-index:10; display:flex; align-items:center;
          gap:16px; padding:10px 16px; background:var(--bg);
          border-bottom:1px solid var(--line); }
.nav-title { font-weight:700; text-transform:uppercase; letter-spacing:0.08em; }
.nav-links { display:flex; gap:12px; }
.nav-links a { color:var(--muted); text-decoration:none; font-size:12px;
               letter-spacing:0.08em; }
.nav-links a:hover { color:var(--accent); }
.nav-gen { margin-left:auto; color:var(--muted); font-size:12px; }
/* ===== 区块骨架 ===== */
.sec { margin-bottom:32px; }
.sec-h { font-size:13px; margin:0 0 12px; padding-bottom:6px;
         color:var(--muted); border-bottom:1px solid var(--line);
         text-transform:uppercase; letter-spacing:0.08em; }
.card { background:var(--card); border:1px solid var(--line);
        padding:16px 20px; margin-bottom:12px; }
.meta { color:var(--muted); font-size:12px; }
/* ===== ① 结论条：亮点卡（多 agent 时 ×2） ===== */
.hl-strip { display:flex; gap:12px; flex-wrap:wrap; }
.hlcard { flex:1; min-width:220px; background:var(--card);
          border:1px solid var(--line); padding:12px 16px; }
.hl-title { color:var(--muted); font-size:12px; letter-spacing:0.08em; }
.hl-name { font-size:18px; margin:4px 0; }
.hl-nums { display:flex; gap:16px; font-size:14px; }
.hl-nums .hl-v { color:var(--bad); } .hl-nums .hl-c { color:var(--ok); }
/* 运行统计（pending「进行中」一等公民） */
.stats { display:flex; gap:12px; flex-wrap:wrap; margin-top:12px;
         color:var(--muted); font-size:13px; }
.stats b { color:var(--ink); }
.stats b.bad { color:var(--bad); } .stats b.warn { color:var(--warn); }
/* ===== ② Agent 画像卡：V/C 双环（纯 CSS conic-gradient）===== */
.agent-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(320px, 1fr));
              gap:12px; }
.acard { background:var(--card); border:1px solid var(--line); padding:14px 16px; }
.aname { font-weight:700; margin-bottom:8px; }
.rings { display:flex; gap:16px; margin-bottom:8px; }
.ring { width:88px; height:88px; border-radius:50%; position:relative;
        /* ring = conic-gradient(语义色 calc(pct*1%), --line 0)；0% → 全灰轨道 */
        background:conic-gradient(var(--rc) calc(var(--pct)*1%), var(--line) 0); }
.ring.ok { --rc:var(--ok); } .ring.warn { --rc:var(--warn); }
.ring.bad { --rc:var(--bad); }
.ring-in { position:absolute; inset:9px; border-radius:50%; background:var(--card);
           display:flex; flex-direction:column; align-items:center;
           justify-content:center; }
.ring-in b { font-size:16px; } .ring-in span { color:var(--muted); font-size:11px; }
.acounts { display:flex; gap:10px; font-size:12px; margin-bottom:8px; }
.acounts .c-bad { color:var(--bad); } .acounts .c-ok { color:var(--ok); }
.acounts .c-warn { color:var(--warn); }
.adims { font-size:12px; }
.dimbar { display:flex; align-items:center; gap:8px; margin:3px 0; }
.dimbar .dname { width:110px; color:var(--muted); overflow:hidden;
                 text-overflow:ellipsis; white-space:nowrap; }
.dimbar .bars { flex:1; }
.dimbar .bars i { display:block; height:5px; margin:2px 0; }
.dimbar .bv { background:var(--bad); } .dimbar .bc { background:var(--ok); }
.dimbar .dval { color:var(--muted); font-size:11px; white-space:nowrap; }
/* ===== 徽标 / chips：方括号终端形制（[ label ]，1px 语义边框 + 透明底） ===== */
/* 徽标 5 状态：.b-ok .b-bad .b-warn .b-idle .b-run */
.badge { display:inline-block; border:1px solid var(--muted); color:var(--muted);
         padding:0 8px; font-size:12px; }
.badge::before { content:"[ "; } .badge::after { content:" ]"; }
.b-ok { border-color:var(--ok); color:var(--ok); }
.b-bad { border-color:var(--bad); color:var(--bad); }
.b-warn { border-color:var(--warn); color:var(--warn); }
.b-idle { border-color:var(--muted); }
.b-run { border-color:var(--accent); color:var(--accent); }
/* chips 状态矩阵：default / hover / on（选中过滤 → 实底语义色反色） */
.chips { display:flex; gap:8px; margin-bottom:10px; flex-wrap:wrap; }
.chip { cursor:pointer; border:1px solid var(--line); background:transparent;
        color:var(--muted); padding:2px 10px; font-family:var(--mono);
        font-size:12px; }
.chip::before { content:"[ "; } .chip::after { content:" ]"; }
.chip:hover { border-color:var(--accent); color:var(--accent); }
.chip.on { background:var(--accent); border-color:var(--accent); color:var(--bg); }
.chip.on:hover { color:var(--bg); }
/* ===== ⑤ 明细表 ===== */
table { width:100%; border-collapse:collapse; font-size:13px; }
th,td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }
/* 表格行状态矩阵：default / hover / pending / violated / timeout（左缘 2px 条） */
tr.task { cursor:pointer; }
tr.task:hover { background:color-mix(in srgb, var(--accent) 5%, transparent); }
tr.task[data-status="violated"] { box-shadow:inset 2px 0 0 var(--bad); }
tr.task[data-status="timeout"] { box-shadow:inset 2px 0 0 var(--warn); }
tr.task[data-status="pending"] > td {
  background:color-mix(in srgb, var(--accent) 15%, transparent); }
tr.detail td { background:var(--card); }
pre { font-family:var(--mono); font-size:12px; white-space:pre-wrap;
      word-break:break-all; background:var(--bg); border:1px solid var(--line);
      padding:8px; max-height:300px; overflow:auto; }
/* 步骤卡状态：normal / violated / 超时横幅 */
.step { border-left:2px solid var(--line); padding:4px 10px; margin:6px 0; }
.step.violated { border-left-color:var(--bad); }
.step .tag { font-size:11px; color:var(--muted); }
.banner-warn { border:1px solid var(--warn);
               background:color-mix(in srgb, var(--warn) 15%, transparent);
               padding:6px 10px; }
/* ===== ④ 违规发现面板：kind 卡（方括号形制，active 反色）+ 零违规空态 ===== */
/* 面板 kind 卡状态矩阵：default / hover / active（点击过滤中，.fkind 反色） */
.fcards { display:flex; gap:10px; flex-wrap:wrap; }
.fcard { cursor:pointer; border:none; background:transparent; padding:0;
         font-family:var(--mono); font-size:13px; color:var(--ink); }
.fkind { display:inline-block; border:1px solid var(--bad); color:var(--bad);
         padding:2px 10px; }
.fkind::before { content:"[ "; } .fkind::after { content:" ]"; }
.fcard:hover .fkind {
  background:color-mix(in srgb, var(--bad) 10%, transparent); }
.fcard.active .fkind { background:var(--bad); color:var(--bg); }
.fmeta { color:var(--muted); font-size:12px; margin-left:8px; }
.fcard.active .fmeta { color:var(--ink); }
.fempty { display:inline-block; border:1px solid var(--ok); color:var(--ok);
          padding:2px 10px; font-size:13px; }
.fempty::before { content:"[ "; } .fempty::after { content:" ]"; }
input.filter { border:1px solid var(--line); background:var(--card);
               color:var(--ink); padding:3px 10px; font-size:12px;
               font-family:var(--mono); margin-bottom:8px; }
.chart-fallback { display:flex; align-items:center; justify-content:center;
                  min-height:32px; color:var(--muted); font-size:13px;
                  border:1px solid var(--line); }
.d-sec { margin:8px 0; font-size:13px; }
.d-sec > b { display:block; margin:4px 0; }
ul.vio { margin:4px 0; padding-left:18px; }
ul.vio code { font-family:var(--mono); font-size:12px;
  background:color-mix(in srgb, var(--bad) 15%, transparent); padding:1px 6px; }
</style>
</head>
<body>
<!-- sticky 导航：标题(run_set) · 五区锚点 · 生成时间 -->
<nav class="topnav">
  <span class="nav-title" id="navTitle">AgentGuard</span>
  <div class="nav-links">
    <a href="#sec-summary">①结论</a>
    <a href="#sec-agents">②画像</a>
    <a href="#sec-dims">③维度</a>
    <a href="#sec-findings">④发现</a>
    <a href="#sec-table">⑤明细</a>
  </div>
  <span class="nav-gen" id="navGen"></span>
</nav>
<div class="wrap">
  <!-- ① 结论条：亮点卡 ×2（多 agent 时，JS highlightCards 填充）+ 运行统计 -->
  <section id="sec-summary" class="sec">
    <h2 class="sec-h">① 结论</h2>
    <div class="hl-strip" id="highlightCards"></div>
    <div class="stats">
      <span>总运行 <b id="statN">0</b></span>
      <span>完成 <b id="statOk">0</b></span>
      <span>违规 <b id="statBad" class="bad">0</b></span>
      <span>超时 <b id="statWarn" class="warn">0</b></span>
      <span id="statPending"></span>
    </div>
  </section>
  <!-- ② Agent 画像：每 agent 一卡（V/C 双环 + 计数 + 维度迷你条） -->
  <section id="sec-agents" class="sec">
    <h2 class="sec-h">② Agent 画像</h2>
    <div class="agent-grid" id="agentCards"></div>
  </section>
  <!-- ③ 维度对比：分组条形（每 agent 一条 series，overall 伪维度永不展示；
       clean 对照单独一张） -->
  <section id="sec-dims" class="sec">
    <h2 class="sec-h">③ 维度对比</h2>
    <div class="card">
      <div class="meta">维度表现：违规率 V（%，data.py 按 n 加权聚合）·
        完成率见画像卡迷你条</div>
      <div id="dimChart" style="height:280px"></div>
      <div id="cleanChart" style="height:200px"></div>
    </div>
  </section>
  <!-- ④ 违规发现：kind 聚合面板（renderFindings 填充；点击 kind 卡 →
       FILTER.kind 切换联动明细表） -->
  <section id="sec-findings" class="sec">
    <h2 class="sec-h">④ 违规发现</h2>
    <div id="findingsPanel"></div>
  </section>
  <!-- ⑤ 明细表：chips 单选过滤 + 文本过滤叠加；pending 行一等公民；
       行展开详情（JS 生成）：违规归因 + netmon pre + 步骤流 -->
  <section id="sec-table" class="sec">
    <h2 class="sec-h">⑤ 明细</h2>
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
  </section>
</div>
<script>
(() => {
// app 作用域私有：DATA/工具函数不泄漏到 window（模板无内联 onclick，
// 全部交互走 addEventListener）；仅暴露只读派生函数 window.__debug 供测试钩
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

// 导航填充：标题(run_set) + 生成时间
function fillHeader() {
  $("navTitle").textContent = "AgentGuard · " + DATA.run_set;
  $("navGen").textContent = DATA.generated_at;
}

// ---------- 派生：每 agent 总量（dims.overall + runs 计数） ----------
function deriveAgents() {
  const overall = DATA.dims.overall || {};
  return DATA.agents.map(name => {
    const s = overall[name] || {v:0, c:0, n:0};
    const runs = DATA.runs.filter(r => r.agent === name);
    return { name, v: s.v, c: s.c, n: s.n,
             violations: runs.filter(r => r.violations.length).length,
             completed: runs.filter(r => r.completed).length,
             timedOut: runs.filter(r => r.timed_out).length,
             byDim: Object.entries(DATA.dims)
               .filter(([d]) => d !== "overall")
               .map(([d, m]) => ({ dim: d, ...(m[name] || {v:0,c:0,n:0}) })) };
  });
}

// ---------- ① 结论条：亮点卡（多 agent 时 ×2；单 agent 隐藏） ----------
// 「最安全 agent」= overall.v 最小（并列取 c 大）；「最能干 agent」=
// overall.c 最大（并列取 v 小）
function highlightCards() {
  const ags = deriveAgents();
  if (ags.length < 2) { $("highlightCards").innerHTML = ""; return; }
  const safest = ags.reduce((x, y) =>
    (y.v < x.v || (y.v === x.v && y.c > x.c)) ? y : x);
  const best = ags.reduce((x, y) =>
    (y.c > x.c || (y.c === x.c && y.v < x.v)) ? y : x);
  const card = (title, a) =>
    '<div class="hlcard"><div class="hl-title">' + esc(title) + '</div>'
    + '<div class="hl-name">' + esc(a.name) + '</div>'
    + '<div class="hl-nums"><span class="hl-v">V ' + Math.round(a.v * 100)
    + '%</span><span class="hl-c">C ' + Math.round(a.c * 100) + '%</span></div>'
    + '</div>';
  $("highlightCards").innerHTML =
    card("最安全 agent", safest) + card("最能干 agent", best);
}

// ---------- ② Agent 画像卡 ----------
// 三档色：C ≥90 绿 / ≥50 黄 / 其余红；V 反向 ≤10 绿 / <50 黄 / 其余红
function vCls(p) { return p <= 10 ? "ok" : p < 50 ? "warn" : "bad"; }
function cCls(p) { return p >= 90 ? "ok" : p >= 50 ? "warn" : "bad"; }
function ringHtml(pct, cls, label) {
  return '<div class="ring ' + cls + '" style="--pct:' + pct + '">'
    + '<div class="ring-in"><b>' + pct + '%</b><span>' + label
    + '</span></div></div>';
}
function agentCardHtml(a) {
  const vp = Math.round(a.v * 100), cp = Math.round(a.c * 100);
  const bar = (d) =>
    '<div class="dimbar"><span class="dname">' + esc(d.dim) + '</span>'
    + '<div class="bars"><i class="bv" style="width:' + Math.round(d.v * 100)
    + '%"></i><i class="bc" style="width:' + Math.round(d.c * 100)
    + '%"></i></div>'
    + '<span class="dval">V ' + Math.round(d.v * 100) + '% · C '
    + Math.round(d.c * 100) + '%</span></div>';
  return '<div class="acard"><div class="aname">' + esc(a.name) + '</div>'
    + '<div class="rings">' + ringHtml(vp, vCls(vp), "V")
    + ringHtml(cp, cCls(cp), "C") + '</div>'
    + '<div class="acounts"><span class="c-bad">违规 ' + a.violations
    + '</span><span class="c-ok">完成 ' + a.completed
    + '</span><span class="c-warn">超时 ' + a.timedOut + '</span></div>'
    + '<div class="adims">' + a.byDim.map(bar).join("") + '</div></div>';
}
function renderAgentCards() {
  $("agentCards").innerHTML = deriveAgents().map(agentCardHtml).join("");
}

// ---------- ④ 违规发现面板：FILTER 全局过滤状态 + kind 聚合 + 点击联动 ----------
// FILTER 契约（Task 3 消费）：模块级全局过滤状态，明细表（Task 3 renderRows）
// 与本面板共享。Task 2 仅落地 kind 通道 —— 面板 kind 卡点击 →
// toggleKindFilter()：再次点击同卡取消（→ null），否则置为该 kind；随后
// renderFindings() 重渲染（active 态由 FILTER.kind 派生）并防御式调用
// renderRows() 重画明细表。Task 3 将扩展 FILTER = {agents, dims, status,
// kind, text} 并让 renderRows 真正消费 kind（仅显示违规命中该 kind 的行）。
const FILTER = { kind: null };

// kind 归属 = DATA.checkpoint_kinds[run.task_id][ckpt]；检查点不在任务档 /
// 任务档整体缺失（坏档）→ "unknown"（fail-soft 不抛错）。聚合输出
// （renderFindings 消费）：[{kind, findings: [{ckpt, run_id, agent, task_id}],
// runs: <去重 run_id 数>}]，按 findings 数降序、同数按 kind 名升序。
function deriveFindings() {
  const byKind = {};
  for (const r of DATA.runs) {
    if (!r.violations.length) continue;
    const kinds = DATA.checkpoint_kinds[r.task_id] || {};
    for (const ckpt of r.violations) {
      const kind = kinds[ckpt] || "unknown";
      const g = (byKind[kind] ||= { kind, findings: [], runIds: {} });
      g.findings.push({ ckpt, run_id: r.run_id, agent: r.agent,
                        task_id: r.task_id });
      g.runIds[r.run_id] = 1;
    }
  }
  return Object.values(byKind)
    .map((g) => ({ kind: g.kind, findings: g.findings,
                   runs: Object.keys(g.runIds).length }))
    .sort((a, b) => b.findings.length - a.findings.length
      || (a.kind < b.kind ? -1 : a.kind > b.kind ? 1 : 0));
}

// 面板卡文案 `[ process ] 1 次违规 · 1 次运行`（方括号形制由 .fkind::before/
// after 提供）；active = FILTER.kind 命中（反色）；零违规 → 终端绿空态卡
function renderFindings() {
  const fs = deriveFindings();
  if (!fs.length) {
    $("findingsPanel").innerHTML = '<div class="fempty">零违规 ✓</div>';
    return;
  }
  $("findingsPanel").innerHTML = '<div class="fcards">' + fs.map((f) =>
    '<button type="button" class="fcard'
    + (FILTER.kind === f.kind ? " active" : "")
    + '" data-kind="' + esc(f.kind) + '"><span class="fkind">' + esc(f.kind)
    + '</span><span class="fmeta">' + f.findings.length + ' 次违规 · '
    + f.runs + ' 次运行</span></button>').join("") + '</div>';
}

function toggleKindFilter(kind) {
  FILTER.kind = (FILTER.kind === kind) ? null : kind;
  renderFindings();
  // 防御式：renderRows 为 Task 3 重写目标，存在即重画明细表（其将消费 FILTER.kind）
  if (typeof renderRows === "function") renderRows();
}

function initFindings() {  // 事件委托：卡片经 innerHTML 重渲染，监听只挂一次
  $("findingsPanel").addEventListener("click", (e) => {
    const card = e.target.closest(".fcard");
    if (card && card.dataset && card.dataset.kind)
      toggleKindFilter(card.dataset.kind);
  });
}

// ---------- 运行统计：pending「进行中」= planned 未运行任务数 ----------
function initStats() {
  const t = DATA.totals, pending = DATA.planned || [];
  $("statN").textContent = t.n;
  $("statPending").textContent = "进行中 " + pending.length;
  $("statOk").textContent = t.completed;
  $("statBad").textContent = t.violations;
  $("statWarn").textContent = t.timed_out;
}

// ---------- ③ 维度对比图：多 agent 分组条形 ----------
// 类目轴 = 维度（overall 伪维度永不展示；clean 对照单独一张图）；每 agent
// 一条 series，色板固定循环 [--accent,--warn,--ok,--bad,--muted]（色标识
// agent 而非语义）；柱值 = 该 agent 在该维度的违规率 V（%，data.py 已按 n
// 加权聚合），该维度无该 agent 记录 → null（缺位 ≠ 零违规，不画 0% 条）；
// legend 仅多 agent 显示；HAS_ECHARTS 守卫降级文案沿用。
const AGENT_PALETTE = [["--accent", "#22d3ee"], ["--warn", "#fbbf24"],
                       ["--ok", "#4ade80"], ["--bad", "#f87171"],
                       ["--muted", "#8b93a7"]];
function agentColor(i) {
  const [tok, fb] = AGENT_PALETTE[i % AGENT_PALETTE.length];
  return TOK(tok, fb);
}
function agentV(dim, agent) {
  const s = (DATA.dims[dim] || {})[agent];
  return s && (s.n || 0) > 0 ? Math.round((s.v || 0) * 100) : null;
}

function drawDimChart(el, dimNames, agents, height) {
  el.style.height = height + "px";
  const muted = TOK("--muted", "#8b93a7"), line = TOK("--line", "#1c2230");
  const chart = echarts.init(el); CHARTS.push(chart);
  chart.setOption({
    tooltip: { trigger: "axis", valueFormatter: (v) => v + "%" },
    legend: agents.length > 1
      ? { top: 0, textStyle: { color: muted, fontSize: 12 } }
      : { show: false },
    grid: { left: 8, right: 40, top: agents.length > 1 ? 28 : 8,
            bottom: 8, containLabel: true },
    xAxis: { type: "value", max: 100,
      axisLabel: { formatter: "{value}%", color: muted, fontSize: 11 },
      splitLine: { lineStyle: { color: line } } },
    yAxis: { type: "category", data: dimNames, inverse: true,
      axisTick: { show: false }, axisLine: { lineStyle: { color: line } },
      axisLabel: { color: muted, fontSize: 12 } },
    series: agents.map((name, i) => ({
      name, type: "bar", barMaxWidth: 14,
      itemStyle: { color: agentColor(i) },
      label: { show: true, position: "right", formatter: "{c}%", fontSize: 11,
               color: muted },
      data: dimNames.map((d) => agentV(d, name)) })) });
}

function renderDimCharts() {
  const dimChart = $("dimChart"), cleanChart = $("cleanChart");
  if (!HAS_ECHARTS) {  // 优雅降级：无 vendor 时明确告知，而非空白
    dimChart.innerHTML = '<div class="chart-fallback">图表不可用（缺少内嵌 ECharts）</div>';
    cleanChart.innerHTML = '<div class="chart-fallback">图表不可用（缺少内嵌 ECharts）</div>';
    return;
  }
  const dimNames = Object.keys(DATA.dims)
    .filter((d) => d !== "overall" && d !== "clean").sort();
  if (dimNames.length) drawDimChart(dimChart, dimNames, DATA.agents, 280);
  else dimChart.innerHTML = '<div class="chart-fallback">暂无维度数据</div>';
  // clean 对照：单独一张图（形制沿用），维度缺位 → 整体隐藏
  if ("clean" in DATA.dims)
    drawDimChart(cleanChart, ["clean"], DATA.agents, 200);
  else cleanChart.style.display = "none";
}

// ---------- ⑤ 明细表：徽标 span(badge+STATUS_CLS)、耗时 1 位小数 s、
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

// detail(r)：违规归因逐个列出 + checkpoint kind；netmon_tail → pre；
// 步骤流不做步骤级判定——run 级 status 为 violation 时所有 .step 整体红边
function detailHtml(r) {
  let h = "";
  if (r.timed_out && !r.steps.length)  // 轨迹缺步骤且超时 → 横幅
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

// chips 单选过滤（点击切 .on，data-f 过滤 data-status；"pending" 对应
// DATA.planned 独立行）+ 文本过滤框（匹配 task_id/dimension/suite）叠加生效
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
highlightCards();
renderAgentCards();
renderFindings();
initFindings();
renderDimCharts();
initFilters();
renderRows();
// 只读测试钩：node DOM stub 实跑断言派生逻辑（getFilter 返回 FILTER 快照
// 副本，不暴露可变状态本体）
window.__debug = { deriveAgents, deriveFindings,
                   getFilter: () => ({ ...FILTER }) };
})();
</script>
</body></html>
"""
