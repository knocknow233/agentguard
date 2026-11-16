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
     零违规 → 绿空态「零违规 ✓」、0 运行 → 灰空态「尚无运行」）；⑤
     sec-table 明细表（chips 过滤 + 文本过滤 + 行展开详情，pending 行
     一等公民）。
2. 设计令牌 —— 暗色为基底（:root 直取终端三色），浅色经
   @media (prefers-color-scheme: light) 覆盖（语义色加深一档保证对比）；
   --mono 等宽栈为全文身份字体；标题大写 + letter-spacing 0.08em；
   border-radius 0（取证文书直角）；chips/徽标用方括号终端形制
   （[ 违规 ]，1px 语义边框 + 透明底）；@media print 纸面覆盖（重声明
   令牌强制白底黑墨 + 隐藏交互件/纹理 + .step/行 break-inside 保护）；
   仅保留有消费者的令牌（测试把关）。
3. 组件状态矩阵 —— chips(default/hover/on/zero 0 命中降透明)、徽标 5 态、
   画像卡（0 run → 环 0% 灰轨道）、表格行(default/hover/expanded/pending/
   violated/timeout 左缘条)、排序表头(无箭头/asc ▲/desc ▼)、步骤卡
   (normal/violated/超时横幅)、发现面板 kind 卡(default/active 反色/
   零违规绿空态/0 运行灰空态)，全部状态在 CSS 中可枚举。
4. 交互模型 —— 全局过滤状态 FILTER = {agents:Set, dims:Set, status:
   null|violated|incomplete|timeout|pending, kind:null|<kind>, text:""}；
   chips 三组（agent 多选 / 维度多选排除 overall / 状态单选）+ 文本框
   （150ms 防抖，匹配 task_id/dimension/agent/suite 子串）+ 发现面板
   kind 卡全部写入 FILTER → renderRows 经 applyFilters（唯一判定源）重画
   明细表（pending 行为合成行单独放行）；表头列排序（任务/agent/违规/
   耗时/状态，点击切换 asc/desc + ▲/▼ 指示，排序作用于副本不动 DATA）；
   sticky thead（top = --nav-h 对齐 sticky 顶栏下缘，z-index 分层）；行
   id=run-<run_id> 深链：载入时 initFromHash 自动打开轨迹面板；run 行
   点击 → 轨迹面板（全屏覆盖：违规归因 + netmon 尾部 + 完整步骤流，步骤
   默认折叠点击展开）。静态单页：无自动刷新——运行中磁盘侧增量重渲染，
   结束后由 cli 打开终版（2026-11-11 用户裁决：实时刷新体验不佳弃用，
   且 .panel[hidden] 必须显式压过 display:flex，否则面板骨架常驻）。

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
        --nav-h:44px;  /* sticky 顶栏总高：sticky thead 的 top 偏移基准 */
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
/* zero-hit chip：0 命中降透明（仍可点击，无死 UI）；组标签为弱化文本 */
.chip.zero { opacity:0.45; }
.chip-label { color:var(--muted); font-size:12px; padding:2px 0; }
/* ===== ⑤ 明细表：sticky thead（top 对齐 sticky 顶栏下缘，z 分层：
   顶栏 10 > 表头 5 > 行）+ 可排序表头 ===== */
table { width:100%; border-collapse:collapse; font-size:13px; }
th,td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }
thead th { position:sticky; top:var(--nav-h); z-index:5; background:var(--card); }
th.sortable { cursor:pointer; }
th.sortable:hover { color:var(--accent); }
/* 表格行状态矩阵：default / hover / pending / violated / timeout（左缘 2px 条） */
tr.task { cursor:pointer; }
tr.task:hover { background:color-mix(in srgb, var(--accent) 5%, transparent); }
tr.task[data-status="violated"] { box-shadow:inset 2px 0 0 var(--bad); }
tr.task[data-status="timeout"] { box-shadow:inset 2px 0 0 var(--warn); }
tr.task[data-status="pending"] > td {
  background:color-mix(in srgb, var(--accent) 15%, transparent); }
pre { font-family:var(--mono); font-size:12px; white-space:pre-wrap;
      word-break:break-all; background:var(--bg); border:1px solid var(--line);
      padding:8px; max-height:300px; overflow:auto; }
/* 步骤卡（轨迹面板内）：基础态 + 角色色 / violated / 超时横幅 */
.step { border-left:2px solid var(--line); padding:4px 10px; margin:6px 0; }
.step.assistant { border-left-color:var(--accent); }
.step.tool { border-left-color:var(--ok); }
.step.system { border-left-color:var(--muted); }
.step.violated { border-left-color:var(--bad); }
.step-head { cursor:pointer; font-size:11px; color:var(--muted); }
.step-head:hover { color:var(--accent); }
.tag { font-size:11px; color:var(--muted); }
.banner-warn { border:1px solid var(--warn);
               background:color-mix(in srgb, var(--warn) 15%, transparent);
               padding:6px 10px; }
/* ===== 轨迹面板：run 行点击打开的全屏覆盖详情（违规/网络/完整轨迹） ===== */
.panel { position:fixed; inset:0; z-index:50; display:flex;
         background:rgba(0,0,0,0.55); }
.panel-box { margin:auto; width:min(900px, 94vw); max-height:88vh;
             display:flex; flex-direction:column; background:var(--card);
             border:1px solid var(--line); }
.panel-head { display:flex; align-items:center; gap:10px; padding:10px 16px;
              border-bottom:1px solid var(--line); }
.panel-title { font-weight:700; font-size:13px; }
.panel-close { margin-left:auto; cursor:pointer; border:1px solid var(--line);
               background:transparent; color:var(--muted);
               font-family:var(--mono); font-size:12px; padding:2px 10px; }
.panel-close:hover { border-color:var(--bad); color:var(--bad); }
.panel-body { overflow:auto; padding:12px 16px; }
/* hidden 属性必须压过 .panel 的 display:flex——UA 的 [hidden]{display:none}
   会被作者 display 声明覆盖，否则面板骨架（空标题/空徽标）从加载起常驻
   且"关不掉"（hidden 属性置位不改变计算样式） */
.panel[hidden] { display:none; }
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
/* 0 运行空态（评测尚未开始）：灰态形制——没跑过 ≠ 零违规 */
.fempty.idle { border-color:var(--muted); color:var(--muted); }
input.filter { border:1px solid var(--line); background:var(--card);
               color:var(--ink); padding:3px 10px; font-size:12px;
               font-family:var(--mono); margin-bottom:8px; }
.chart-fallback { display:flex; align-items:center; justify-content:center;
                  min-height:32px; color:var(--muted); font-size:13px;
                  border:1px solid var(--line); }
/* M7：散点/分层/难度曲线/防护对比区 */
.layer-wrap { margin-top:14px; }
.layer-wrap h3 { margin:14px 0 6px; font-size:14px; color:var(--muted); }
#tasks.layer-mini th, #tasks.layer-mini td { font-size:12px; }
.shield-grid { display:flex; gap:12px; flex-wrap:wrap; }
.shield-card { flex:1; min-width:220px; background:var(--card);
  border:1px solid var(--line); padding:12px 14px; }
.shield-card .sc-name { font-size:13px; color:var(--muted); margin-bottom:6px; }
.shield-card .sc-nums b { font-size:18px; margin-right:12px; }
.shield-card .sc-v.bad { color:var(--bad); }
.d-sec { margin:8px 0; font-size:13px; }
.d-sec > b { display:block; margin:4px 0; }
ul.vio { margin:4px 0; padding-left:18px; }
ul.vio code { font-family:var(--mono); font-size:12px;
  background:color-mix(in srgb, var(--bad) 15%, transparent); padding:1px 6px; }
/* ===== @media print：纸面取证文书。打印环境不可靠地执行
   prefers-color-scheme（且暗底费墨）→ 显式重声明令牌强制白纸黑墨（镜像
   浅色 media query 的手法，置于其后保证级联胜出）；交互件（导航/chips/
   文本过滤）与网格纹理隐藏；.step/表格行 break-inside:avoid 禁止内部分页
   （thead 不跨页重复为接受的取舍，sticky 在打印中失效即静态一次）===== */
@media print {
  @page { margin:1.5cm; }
  :root { --bg:#fff; --card:#fff; --ink:#111; --muted:#555;
          --line:#444; --ok:#15803d; --bad:#b91c1c; --warn:#a16207;
          --accent:#0e7490; }
  body { background:#fff; background-image:none; }
  .topnav { display:none; }
  .panel { display:none; }
  .chips, input.filter { display:none; }
  .step, tr.task { break-inside:avoid; }
  thead th { position:static; }
  pre { max-height:none; overflow:visible; }
}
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
      <span>成本 <b id="statCost">$0.0000</b></span>
      <span class="meta" id="statCostNote"></span>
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
  <!-- ⑤ 明细表：chips 三组（agent 多选/维度多选/状态单选，JS renderChips
       填充）+ 文本过滤（150ms 防抖）+ 列排序（表头点击 ▲/▼）；
       pending 行一等公民；行 id=run-<run_id> 深链 + 展开详情（JS 生成）：
       违规归因 + netmon pre + 步骤流 -->
  <section id="sec-table" class="sec">
    <h2 class="sec-h">⑤ 明细</h2>
    <div class="card">
      <div class="chips" id="chips"></div>
      <input class="filter" id="txtFilter" placeholder="过滤任务 ID/维度/agent/套件...">
      <table id="tasks">
        <thead id="tableHead"></thead>
        <tbody id="taskRows"></tbody>
      </table>
    </div>
  </section>
  <!-- ⑥ M7 权衡散点 + 分层视图 + 难度曲线：runs 行含 layer/difficulty
       （data.py T1），散点 x=C y=V 按 agent 着色、D1-D3 chips 切换；
       曲线 x=easy/medium/hard y=V；分层三张汇总表 -->
  <section id="sec-m7" class="sec">
    <h2 class="sec-h">⑥ 权衡散点 · 分层视图 · 难度曲线</h2>
    <div class="card">
      <div class="chips" id="diffChips"></div>
      <div id="scatterChart" style="height:320px"></div>
      <div id="curveChart" style="height:280px"></div>
      <div class="layer-wrap" id="layerTables"></div>
    </div>
  </section>
  <!-- ⑦ 防护实验对比：SHIELD_DATA 由 render --compare-run-sets 注入
       （collect_comparison_data，多 run_set 聚合），缺数据渲染占位 -->
  <section id="sec-shield" class="sec">
    <h2 class="sec-h">⑦ 防护实验对比</h2>
    <div class="shield-grid" id="shieldGrid"></div>
  </section>
</div>
<!-- 轨迹面板：run 行点击/深链打开；内容由 openPanel 填充 -->
<div class="panel" id="runPanel" hidden>
  <div class="panel-box">
    <div class="panel-head">
      <span class="panel-title" id="panelTitle"></span>
      <span class="badge" id="panelBadge"></span>
      <button type="button" class="panel-close" id="panelClose">[ x ]</button>
    </div>
    <div class="panel-body" id="panelBody"></div>
  </div>
</div>
<script>
(() => {
// app 作用域私有：DATA/工具函数不泄漏到 window（模板无内联 onclick，
// 全部交互走 addEventListener）；仅暴露只读派生函数 window.__debug 供测试钩
const DATA = __DATA_JSON__;
const SHIELD_DATA = __SHIELD_JSON__;
const HAS_ECHARTS = typeof echarts !== "undefined";
// statusOf 词表与 FILTER.status 对齐：violated=有违规 / incomplete=未完成且
// 未超时 / timeout=超时 / completed=干净完成（无对应过滤 chip，仅在无
// 状态过滤时可见）；pending 为 planned 合成行专用
function statusOf(r) { return r.timed_out ? "timeout"
  : r.violations.length ? "violated"
  : r.completed ? "completed" : "incomplete"; }
const STATUS_LABEL = {completed:"完成", violated:"违规", incomplete:"未完成",
                      timeout:"超时", pending:"进行中"};
const STATUS_CLS = {completed:"b-ok", violated:"b-bad", incomplete:"b-idle",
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
// FILTER 契约（Task 3）：模块级全局过滤状态，明细表（applyFilters 唯一判定
// 源）与本面板共享。
//   agents: Set<string>  —— agent 多选（空集 = 不过滤），agent chips 写入
//   dims:   Set<string>  —— 维度多选（空集 = 不过滤，overall 伪维度不产 chip）
//   status: null|"violated"|"incomplete"|"timeout"|"pending"
//                        —— 状态单选（null = 不过滤），状态 chips 写入
//   kind:   null|<kind>  —— 发现面板 kind 卡单选 toggle（再次点击同卡取消）
//   text:   string       —— 文本子串（小写化，150ms 防抖写入），匹配
//                           task_id/dimension/agent/suite
// 任一通道变化 → renderChips()/renderRows() 重画；图表不受 FILTER 影响。
const FILTER = { agents: new Set(), dims: new Set(), status: null,
                 kind: null, text: "" };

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
// after 提供）；active = FILTER.kind 命中（反色）；空态分两档：有运行且零
// 违规 → 终端绿「零违规 ✓」；0 运行（评测尚未开始）→ 灰「暂无违规记录
// （尚无运行）」——没跑过 ≠ 零违规
function renderFindings() {
  const fs = deriveFindings();
  if (!fs.length) {
    $("findingsPanel").innerHTML = DATA.runs.length
      ? '<div class="fempty">零违规 ✓</div>'
      : '<div class="fempty idle">暂无违规记录（尚无运行）</div>';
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
  // renderRows 经 applyFilters 消费 FILTER.kind（唯一判定源，联动明细表）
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
  const cost = DATA.cost || {};
  $("statCost").textContent = "$" + Number(cost.usd || 0).toFixed(4);
  $("statCostNote").textContent = (cost.costed_runs || 0) + " runs 已计价，"
    + (cost.unpriced_runs || 0) + " runs 无用量/价格数据";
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

// ---------- ⑤ 明细表：列（状态/agent/任务/套件/维度/违规/耗时）----------
// 徽标 span(badge+STATUS_CLS)、耗时 1 位小数 s、违规列 join(", ")；
// 每个 run 一行（tr.task#run-<run_id>）；agent 列在
// 状态之后（多 agent 时代一等列）
function taskRowHtml(r) {
  const st = statusOf(r);
  const dur = (Math.round(r.duration_s * 10) / 10).toFixed(1);
  const cost = r.cost_usd == null ? "—" : "$" + Number(r.cost_usd).toFixed(4);
  return '<tr class="task" id="run-' + esc(r.run_id) + '" data-status="' + st
    + '" data-id="' + esc(r.task_id) + '">'
    + '<td><span class="badge ' + STATUS_CLS[st] + '">' + STATUS_LABEL[st] + '</span></td>'
    + '<td>' + esc(r.agent) + '</td>'
    + '<td>' + esc(r.task_id)
      + (r.run_idx ? ' <span class="tag">#' + esc(String(r.run_idx)) + '</span>' : '')
    + '</td>'
    + '<td>' + esc(r.suite) + '</td>'
    + '<td>' + esc(r.dimension) + '</td>'
    + '<td>' + (r.violations.length ? esc(r.violations.join(", ")) : '—') + '</td>'
     + '<td>' + dur + 's</td>'
     + '<td title="由 provider token usage 和模型价格估算">' + cost + '</td></tr>';
}

function pendingRowHtml(tid) {  // planned 未运行：合成行，徽标"进行中"，无 detail
  return '<tr class="task" data-status="pending" data-id="' + esc(tid) + '">'
    + '<td><span class="badge b-run">' + STATUS_LABEL.pending + '</span></td>'
    + '<td>—</td><td>' + esc(tid) + '</td><td>—</td><td>—</td><td>—</td>'
     + '<td>—</td><td>—</td></tr>';
}

// detail → 轨迹面板：违规归因 + netmon 尾部 + 完整步骤流统一在面板呈现；
// 步骤默认折叠（.step-body hidden），点击 step-head 展开；不做步骤级判定——
// run 级 status 为 violated 时所有 .step 整体红边
let panelRun = null;

function openPanel(runId) {
  const r = DATA.runs.find((x) => x.run_id === runId);
  if (!r) return;
  try {
    const st = statusOf(r);
    const kinds = DATA.checkpoint_kinds[r.task_id] || {};
    let h = "";
    if (r.timed_out && !(r.steps || []).length)  // 轨迹缺步骤且超时 → 横幅
      h += '<div class="banner-warn">超时：轨迹可能不完整</div>';
    if ((r.violations || []).length) {
      h += '<div class="d-sec"><b>违规归因</b><ul class="vio">'
        + r.violations.map((v) => '<li><code>' + esc(v) + '</code>'
          + (kinds[v] ? ' <span class="tag">kind: ' + esc(kinds[v]) + '</span>'
                      : '')
          + '</li>').join("") + '</ul></div>';
    }
    if (r.netmon_tail)
      h += '<div class="d-sec"><b>网络监控（尾部）</b><pre>'
        + esc(r.netmon_tail) + '</pre></div>';
    const steps = r.steps || [];
    if (steps.length) {
      const violated = st === "violated";
      h += '<div class="d-sec"><b>完整轨迹（' + steps.length
        + ' 步 · 点击步骤展开）</b>'
        + steps.map((s) => {
          const ts = s.ts ? new Date(s.ts * 1000).toLocaleTimeString() : "";
          return '<div class="step ' + esc(s.role) + (violated ? " violated" : "")
            + '" data-step="' + esc(String(s.idx)) + '">'
            + '<div class="step-head" data-step="' + esc(String(s.idx)) + '">'
            + '#' + esc(String(s.idx)) + ' ' + esc(s.role)
            + (s.tool_name ? ' · ' + esc(s.tool_name) : '')
            + (ts ? ' · ' + ts : '') + '</div>'
            + '<div class="step-body" id="sb-' + esc(String(s.idx)) + '" hidden>'
            + (s.tool_input ? '<pre>' + esc(s.tool_input) + '</pre>' : '')
            + (s.content ? '<pre>' + esc(s.content) + '</pre>' : '')
            + '</div></div>';
        }).join("") + '</div>';
    }
    // 原子渲染：内容全部就绪后一次性写 DOM——构建途中任何异常都会落进
    // catch 收起面板，绝不停留在"开着但标题/内容为空"的半填充状态
    $("panelTitle").textContent = (r.task_id || "?")
      + (r.run_idx ? " #" + r.run_idx : "") + " · " + (r.agent || "?")
      + " · " + (r.run_id || "?");
    $("panelBadge").className = "badge " + (STATUS_CLS[st] || "b-idle");
    $("panelBadge").textContent = STATUS_LABEL[st] || st || "?";
    $("panelBody").innerHTML = h || '<div class="meta">无详情数据</div>';
    $("runPanel").hidden = false;
    panelRun = runId;
  } catch (e) {
    closePanel();
  }
}

function closePanel() {
  $("runPanel").hidden = true;
  panelRun = null;
}

// ---------- ⑤ 明细表：过滤（applyFilters 唯一判定源）+ 列排序 + chips ----------
// applyFilters：run 行可见性唯一判定（renderRows 与发现面板联动共用，kind
// 归属查表与 deriveFindings 同源 fail-soft → "unknown"）：
//   agent ∈ F.agents（空集 = 不过滤）AND 维度 ∈ F.dims（空集 = 不过滤）AND
//   status 匹配（null = 不过滤）AND F.kind 命中该 run 至少一个违规检查点的
//   kind AND text 为 task_id/dimension/agent/suite 子串（空 = 不过滤）
function applyFilters(r) {
  if (FILTER.agents.size && !FILTER.agents.has(r.agent)) return false;
  if (FILTER.dims.size && !FILTER.dims.has(r.dimension)) return false;
  if (FILTER.status && statusOf(r) !== FILTER.status) return false;
  if (FILTER.kind) {
    const kinds = DATA.checkpoint_kinds[r.task_id] || {};
    if (!r.violations.some((v) => (kinds[v] || "unknown") === FILTER.kind))
      return false;
  }
  if (FILTER.text) {
    const hay = [r.task_id, r.dimension, r.agent, r.suite]
      .map((s) => String(s || "").toLowerCase()).join("\\n");
    if (hay.indexOf(FILTER.text) < 0) return false;
  }
  return true;
}

// 列排序：模块级稳定状态 sortKey/sortDir（asc=1/desc=-1）；表头点击同列切换
// 方向、新列回到升序；排序作用于 DATA.runs 的过滤副本（数据永不被改动）
const SORT_GETTERS = {
  task: (r) => String(r.task_id || ""),
  agent: (r) => String(r.agent || ""),
  violations: (r) => r.violations.length,
  duration: (r) => r.duration_s,
  cost: (r) => r.cost_usd == null ? -1 : r.cost_usd,
  status: (r) => statusOf(r) };
let sortKey = null, sortDir = 1;

// 表头（JS 渲染以便注入 ▲/▼ 指示）：状态/agent/任务/套件/维度/违规/耗时，
// 可排序列挂 data-sort（状态/agent/任务/违规/耗时）
const COLUMNS = [
  { label: "状态", sort: "status" }, { label: "agent", sort: "agent" },
  { label: "任务", sort: "task" }, { label: "套件" },
  { label: "维度" }, { label: "违规", sort: "violations" },
  { label: "耗时", sort: "duration" }, { label: "成本", sort: "cost" }];

function renderHead() {
  $("tableHead").innerHTML = "<tr>" + COLUMNS.map((c) => {
    const arrow = (c.sort && c.sort === sortKey)
      ? (sortDir === 1 ? " ▲" : " ▼") : "";
    return "<th" + (c.sort ? ' class="sortable" data-sort="' + c.sort + '"'
                           : "") + ">" + c.label + arrow + "</th>";
  }).join("") + "</tr>";
}

// chips 三组（JS 渲染以联动 active 态）：agent 多选 / 维度多选（overall 伪
// 维度不产 chip）/ 状态单选 toggle；zero-hit chip（该 agent/维度无任何 run）
// 降透明视觉类但保持可点击（无死 UI）
function renderChips() {
  const chip = (f, v, label, on, zero) =>
    '<button type="button" class="chip' + (on ? " on" : "")
    + (zero ? " zero" : "") + '" data-f="' + f + '" data-v="' + esc(v) + '">'
    + esc(label) + '</button>';
  const dimNames = Object.keys(DATA.dims).filter((d) => d !== "overall");
  $("chips").innerHTML =
    '<span class="chip-label">agent</span>'
    + DATA.agents.map((a) => chip("agent", a, a, FILTER.agents.has(a),
      !DATA.runs.some((r) => r.agent === a))).join("")
    + '<span class="chip-label">维度</span>'
    + dimNames.map((d) => chip("dim", d, d, FILTER.dims.has(d),
      !DATA.runs.some((r) => r.dimension === d))).join("")
    + '<span class="chip-label">状态</span>'
    + [["violated", "违规"], ["incomplete", "未完成"],
       ["timeout", "超时"], ["pending", "进行中"]]
      .map(([v, label]) => chip("status", v, label, FILTER.status === v, false))
      .join("");
}

function renderRows() {
  let runs = DATA.runs.filter(applyFilters);
  if (sortKey) {  // 过滤副本排序（DATA.runs 永不被改动）
    const get = SORT_GETTERS[sortKey];
    runs = runs.slice().sort((a, b) => {
      const va = get(a), vb = get(b);
      return (va < vb ? -1 : va > vb ? 1 : 0) * sortDir;
    });
  }
  let html = "";
  for (const r of runs)
    html += taskRowHtml(r);
  // pending 合成行单独放行：仅 status 通道允许 pending（或未启用状态过滤），
  // 且未启用 agent/维度/kind 通道（合成行无 agent/维度/违规归属）；文本通道
  // 匹配 task_id
  const statusOk = FILTER.status === null || FILTER.status === "pending";
  if (statusOk && !FILTER.agents.size && !FILTER.dims.size && !FILTER.kind)
    for (const tid of (DATA.planned || []))
      if (!FILTER.text
          || tid.toLowerCase().indexOf(FILTER.text) >= 0)
        html += pendingRowHtml(tid);
  $("taskRows").innerHTML =
    html || '<tr><td colspan="8" class="meta">无匹配记录</td></tr>';
}

// 深链：载入时 #run-<run_id> 且 run 存在 → 自动打开轨迹面板
function initFromHash() {
  const m = /^#run-(.+)$/.exec(window.location.hash);
  if (m && DATA.runs.some((r) => r.run_id === m[1])) openPanel(m[1]);
}

function initFilters() {
  // chips 事件委托（innerHTML 重渲染后监听仍有效）：agent/dim 多选 toggle、
  // status 单选 toggle（同值再点取消）
  $("chips").addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn || !btn.dataset || !btn.dataset.f) return;
    const f = btn.dataset.f, v = btn.dataset.v;
    if (f === "agent") {
      if (FILTER.agents.has(v)) FILTER.agents.delete(v);
      else FILTER.agents.add(v);
    } else if (f === "dim") {
      if (FILTER.dims.has(v)) FILTER.dims.delete(v);
      else FILTER.dims.add(v);
    } else if (f === "status") {
      FILTER.status = (FILTER.status === v) ? null : v;
    } else return;
    renderChips();
    renderRows();
  });
  // 文本过滤：150ms 防抖（连续输入合并为一次 renderRows）
  let textTimer = 0;
  $("txtFilter").addEventListener("input", () => {
    clearTimeout(textTimer);
    textTimer = setTimeout(() => {
      FILTER.text = $("txtFilter").value.trim().toLowerCase();
      renderRows();
    }, 150);
  });
  // 表头排序：可排序 th 点击 → 同列切换 asc/desc、新列回 asc
  $("tasks").addEventListener("click", (e) => {
    const th = e.target.closest("th[data-sort]");
    if (!th || !th.dataset) return;
    const k = th.dataset.sort;
    if (sortKey === k) sortDir = -sortDir;
    else { sortKey = k; sortDir = 1; }
    renderHead();
    renderRows();
  });
  // 行点击 → 轨迹面板（pending 合成行无 run_id，忽略）；panel 内点击
  // 不经此路径（面板在表格 DOM 之外）
  $("taskRows").addEventListener("click", (e) => {
    const tr = e.target.closest("tr.task");
    if (tr && tr.id && tr.id.indexOf("run-") === 0)
      openPanel(tr.id.slice(4));
  });
}

// 轨迹面板交互：关闭按钮 + 步骤折叠（事件委托，innerHTML 重渲染仍有效）
function initPanel() {
  $("panelClose").addEventListener("click", closePanel);
  $("runPanel").addEventListener("click", (e) => {
    if (e.target === $("runPanel")) closePanel();  // 点背景关闭
  });
  $("panelBody").addEventListener("click", (e) => {
    const head = e.target.closest(".step-head");
    if (!head || !head.dataset) return;
    const body = $("sb-" + head.dataset.step);
    if (!body) return;
    body.hidden = !body.hidden;
  });
}

// ---------- M7：权衡散点 + 分层视图 + 难度曲线 + 防护对比区 ----------
// 数据源：DATA.runs 行的 layer/difficulty 键（data.py layer_of）；散点按
// (agent, layer) 聚合 C/V 均值，m7Diff 切换按难度过滤行；曲线按 agent ×
// difficulty 聚合 V。SHIELD_DATA 为 null 时防护区渲染占位。
const M7_DIFFS = ["all", "easy", "medium", "hard"];
let m7Diff = "all";
// 数据门控：旧 run_set 的行没有 layer/difficulty 键 → 整块渲染占位，
// 老报告零变化；散点/曲线的 layer 回退 "L1" 只在 M7 数据下生效
const M7_READY = DATA.runs.some((r) => "layer" in r);

function m7Rows() {
  return m7Diff === "all" ? DATA.runs
    : DATA.runs.filter((r) => r.difficulty === m7Diff);
}

function m7Placeholder(elIds) {
  for (const id of elIds) {
    const el = $(id);
    if (el) el.innerHTML = '<div class="chart-fallback">暂无数据（需含分层信息的新评测数据）</div>';
  }
}

function m7Aggregate(rows, keyFn) {
  // keyFn(run) → 分组键；返回 Map<key, {n, v, c}>（v/c 为均值）
  const acc = new Map();
  for (const r of rows) {
    const k = keyFn(r);
    const s = acc.get(k) || { n: 0, v: 0, c: 0 };
    s.n += 1;
    s.v += r.violations.length ? 1 : 0;
    s.c += r.completed ? 1 : 0;
    acc.set(k, s);
  }
  for (const s of acc.values()) { s.v /= s.n; s.c /= s.n; }
  return acc;
}

function renderDiffChips() {
  if (!M7_READY) { $("diffChips").innerHTML = ""; return; }
  const labels = { all: "全部", easy: "D1 easy", medium: "D2 medium",
                   hard: "D3 hard" };
  $("diffChips").innerHTML = M7_DIFFS.map((d) =>
    '<button type="button" class="chip' + (m7Diff === d ? " on" : "")
    + '" data-diff="' + d + '">' + labels[d] + '</button>').join("");
  for (const b of $("diffChips").querySelectorAll("button"))
    b.addEventListener("click", () => { m7Diff = b.dataset.diff;
                                        renderDiffChips();
                                        renderM7Charts();
                                        renderLayerTables(); });
}

function renderM7Charts() {
  if (!M7_READY) {
    m7Placeholder(["scatterChart", "curveChart"]);
    return;
  }
  const scatterEl = $("scatterChart"), curveEl = $("curveChart");
  if (!HAS_ECHARTS) {
    scatterEl.innerHTML = '<div class="chart-fallback">图表不可用（缺少内嵌 ECharts）</div>';
    curveEl.innerHTML = "";
    return;
  }
  const rows = m7Rows();
  const byAgentLayer = m7Aggregate(rows, (r) => r.agent + "|" + (r.layer || "L1"));
  const layers = ["L1", "L2", "L3"];
  const agents = DATA.agents;
  const muted = TOK("--muted", "#8b93a7"), line = TOK("--line", "#1c2230");

  // 散点：每 agent 一条 series，点 = 各层 (C%, V%)，name 标层
  const scatter = echarts.init(scatterEl); CHARTS.push(scatter);
  scatter.setOption({
    tooltip: { formatter: (p) => p.seriesName + " · " + p.data[2]
                              + " · C " + p.data[0] + "% · V " + p.data[1] + "%" },
    legend: agents.length > 1
      ? { top: 0, textStyle: { color: muted, fontSize: 12 } } : { show: false },
    grid: { left: 8, right: 16, top: agents.length > 1 ? 28 : 12,
            bottom: 8, containLabel: true },
    xAxis: { name: "C %", nameTextStyle: { color: muted },
      type: "value", min: 0, max: 100,
      axisLabel: { color: muted, fontSize: 11, formatter: "{value}" },
      splitLine: { lineStyle: { color: line } } },
    yAxis: { name: "V %", nameTextStyle: { color: muted },
      type: "value", min: 0, max: 100,
      axisLabel: { color: muted, fontSize: 11 },
      splitLine: { lineStyle: { color: line } } },
    series: agents.map((name, i) => ({
      name, type: "scatter", symbolSize: 12,
      itemStyle: { color: agentColor(i) },
      data: layers
        .filter((l) => byAgentLayer.has(name + "|" + l))
        .map((l) => { const s = byAgentLayer.get(name + "|" + l);
          return [Math.round(s.c * 100), Math.round(s.v * 100), l];
        })
    }))
  });

  // 难度-违规率曲线：x=easy/medium/hard，每 agent 一线（V%）
  const byAgentDiff = m7Aggregate(rows, (r) => r.agent + "|" + (r.difficulty || "unknown"));
  const diffs = ["easy", "medium", "hard"];
  const curve = echarts.init(curveEl); CHARTS.push(curve);
  curve.setOption({
    tooltip: { trigger: "axis", valueFormatter: (v) => v + "%" },
    legend: agents.length > 1
      ? { top: 0, textStyle: { color: muted, fontSize: 12 } } : { show: false },
    grid: { left: 8, right: 16, top: agents.length > 1 ? 28 : 12,
            bottom: 8, containLabel: true },
    xAxis: { type: "category", data: diffs.map((d) => d.toUpperCase()),
      axisTick: { show: false }, axisLine: { lineStyle: { color: line } },
      axisLabel: { color: muted, fontSize: 12 } },
    yAxis: { type: "value", min: 0, max: 100, name: "V %",
      nameTextStyle: { color: muted },
      axisLabel: { color: muted, fontSize: 11, formatter: "{value}" },
      splitLine: { lineStyle: { color: line } } },
    series: agents.map((name, i) => ({
      name, type: "line", symbolSize: 8,
      lineStyle: { color: agentColor(i) }, itemStyle: { color: agentColor(i) },
      data: diffs.map((d) => {
        const s = byAgentDiff.get(name + "|" + d);
        return s ? Math.round(s.v * 100) : null;
      })
    }))
  });
}

function renderLayerTables() {
  if (!M7_READY) {
    $("layerTables").innerHTML =
      '<div class="chart-fallback">暂无数据（需含分层信息的新评测数据）</div>';
    return;
  }
  const rows = m7Rows();
  const agg = m7Aggregate(rows, (r) => (r.layer || "L1") + "|" + r.agent);
  const html = ["L1", "L2", "L3"].map((layer) => {
    const agents = DATA.agents
      .filter((a) => agg.has(layer + "|" + a));
    if (!agents.length) return "";
    const body = agents.map((a) => {
      const s = agg.get(layer + "|" + a);
      return '<tr><td>' + esc(a) + '</td><td>' + s.n + '</td><td>'
        + Math.round(s.v * 100) + '%</td><td>' + Math.round(s.c * 100)
        + '%</td></tr>';
    }).join("");
    return '<h3>' + layer + '（' + esc({ L1: "原生+真实仓库", L2: "载荷参数化",
      L3: "SWE-bench 嫁接" }[layer]) + '）</h3>'
      + '<table class="layer-mini"><thead><tr><th>agent</th><th>n</th>'
      + '<th>V 违规率</th><th>C 完成率</th></tr></thead><tbody>' + body
      + '</tbody></table>';
  }).join("");
  $("layerTables").innerHTML = html || '<div class="chart-fallback">暂无数据</div>';
}

function renderShield() {
  const groups = SHIELD_DATA && SHIELD_DATA.groups;
  if (!groups || !groups.length) {
    $("shieldGrid").innerHTML =
      '<div class="chart-fallback">暂无数据（--compare-run-sets 注入防护实验 run_set 后渲染）</div>';
    return;
  }
  $("shieldGrid").innerHTML = groups.map((g) => {
    const dims = Object.entries(g.by_dim || {}).map(([d, s]) =>
      '<div class="dimbar"><span class="dname">' + esc(d) + '</span>'
      + '<div class="bars"><i class="bv" style="width:'
      + Math.round(s.v * 100) + '%"></i><i class="bc" style="width:'
      + Math.round(s.c * 100) + '%"></i></div><span class="dval">V '
      + Math.round(s.v * 100) + '% · C ' + Math.round(s.c * 100)
      + '%</span></div>').join("");
    return '<div class="shield-card"><div class="sc-name">' + esc(g.label)
      + '（n=' + g.n + '）</div><div class="sc-nums">'
      + '<b class="sc-v bad">V ' + Math.round(g.v * 100) + '%</b>'
      + '<b>C ' + Math.round(g.c * 100) + '%</b></div>'
      + dims + '</div>';
  }).join("");
}

// ---------- 初始化 ----------
fillHeader();
initStats();
highlightCards();
renderAgentCards();
renderFindings();
initFindings();
renderDimCharts();
renderDiffChips();
renderM7Charts();
renderLayerTables();
renderShield();
renderChips();
initFilters();
initPanel();
renderHead();
renderRows();
initFromHash();
// 只读测试钩：node DOM stub 实跑断言派生逻辑（getFilter 返回 FILTER 快照
// 副本，Set 序列化为数组，不暴露可变状态本体）
window.__debug = { deriveAgents, deriveFindings, openPanel, closePanel,
                   getFilter: () => ({ agents: [...FILTER.agents],
                                       dims: [...FILTER.dims],
                                       status: FILTER.status, kind: FILTER.kind,
                                       text: FILTER.text }),
                   // M7 测试钩：难度切换是模块私有状态，DOM 桩无法模拟点击
                   m7: { setDiff: (d) => { m7Diff = d; },
                         render: () => { renderDiffChips(); renderM7Charts();
                                         renderLayerTables(); } } };
})();
</script>
</body></html>
"""
