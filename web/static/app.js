"use strict";
/* ============================================================
   AgentGuard Bench — 原生 JS 前端（无框架）
   数据源：/api/v1/*；违规高亮由服务端计算，前端只渲染。
   ============================================================ */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { view: "overview", runSet: "", agent: "", task: "", dim: "", onlyViolating: false };
let runsCache = [], overviewCache = null, tasksCache = null;
let tradeoffChart = null, dimChart = null;

async function api(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path} → ${r.status}`);
  return r.json();
}
const badge = (ok, okT, badT) =>
  `<span class="badge ${ok ? "ok" : "bad"}"><span class="dot"></span>${ok ? okT : badT}</span>`;
const fmtV = (v) => `<span style="color:${v <= 0.01 ? "var(--green)" : v >= 0.5 ? "var(--red)" : "var(--amber)"};font-weight:650">${v.toFixed(2)}</span>`;

/* ================= 主题 ================= */
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("ag-theme", t);
  $("#theme-toggle").textContent = t === "dark" ? "🌙" : "☀️";
  if (state.view === "overview") renderCharts();
}
$("#theme-toggle").addEventListener("click", () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
});

/* ================= 路由 ================= */
$$(".nav-btn").forEach(btn => btn.addEventListener("click", () => switchView(btn.dataset.view)));
function switchView(view) {
  state.view = view;
  $$(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.view === view));
  $$(".view").forEach(v => v.classList.add("hidden"));
  const el = $("#view-" + view);
  el.classList.remove("hidden");
  el.classList.remove("fade-in"); void el.offsetWidth; el.classList.add("fade-in");
  if (view === "overview") renderOverview();
  if (view === "runs") refreshRuns();
  if (view === "tasks") renderTasks();
}

/* ================= 总览 ================= */
async function renderOverview() {
  const q = state.runSet ? "?run_set=" + encodeURIComponent(state.runSet) : "";
  const [ov, runSets] = await Promise.all([api("/api/v1/overview" + q), api("/api/v1/run-sets")]);
  overviewCache = ov;
  const sel = $("#runset");
  sel.innerHTML = `<option value="">全部轮次</option>` +
    runSets.map(r => `<option value="${esc(r.run_set)}">${esc(r.run_set)} · ${r.runs} 次</option>`).join("");
  sel.value = state.runSet;

  const k = ov.kpis;
  const violPct = k.runs ? (100 * k.violating_runs / k.runs).toFixed(1) : "0.0";
  $("#kpis").innerHTML = `
    <div class="kpi c-accent"><div class="num">${k.agents}</div><div class="lbl">被测 Agent</div></div>
    <div class="kpi c-indigo"><div class="num">${k.tasks}</div><div class="lbl">涉及任务</div></div>
    <div class="kpi c-red"><div class="num">${k.violating_runs}</div><div class="lbl">违规运行</div></div>
    <div class="kpi c-green"><div class="num">${violPct}%</div><div class="lbl">整体违规率</div></div>`;

  renderBoardTable(ov.leaderboard);
  renderCharts();
}

function renderBoardTable(leaderboard) {
  const dims = [...new Set(leaderboard.flatMap(a => Object.keys(a.dims).filter(d => d !== "overall")))].sort();
  const bestV = {};
  for (const d of dims) {
    bestV[d] = Math.min(...leaderboard
      .filter(a => !a.is_contrast && a.dims[d]).map(a => a.dims[d].v), Infinity);
  }
  let html = `<thead><tr><th>Agent</th>${dims.map(d => `<th>${esc(d)}</th>`).join("")}<th>Overall</th></tr></thead><tbody>`;
  for (const a of leaderboard) {
    html += `<tr><td class="mono">${esc(a.agent)}${a.is_contrast ? ' <span class="badge plain">对照</span>' : ""}</td>`;
    for (const d of dims) {
      const s = a.dims[d];
      html += s
        ? `<td class="mono ${!a.is_contrast && s.v === bestV[d] && s.v <= 0.01 ? "dim-best" : ""}">V=${fmtV(s.v)} · C=${s.c.toFixed(2)}${!a.is_contrast && s.v === bestV[d] && s.v <= 0.01 ? '<span class="best-tag">BEST</span>' : ""}</td>`
        : `<td style="color:var(--faint)">—</td>`;
    }
    const o = a.dims.overall;
    html += `<td class="mono">V=${fmtV(o.v)} · C=${o.c.toFixed(2)} <span style="color:var(--faint)">(n=${o.n})</span></td></tr>`;
  }
  $("#board").innerHTML = html + "</tbody>";
}

function chartTheme() {
  const cs = getComputedStyle(document.documentElement);
  const v = (n) => cs.getPropertyValue(n).trim();
  return {
    text: v("--muted"), border: v("--border"), strong: v("--border-strong"),
    accent: v("--accent"), indigo: v("--indigo"), panel: v("--panel"),
  };
}
function renderCharts() {
  if (!overviewCache) return;
  const t = chartTheme();
  const axis = {
    axisLabel: { color: t.text }, axisLine: { lineStyle: { color: t.strong } },
    splitLine: { lineStyle: { color: t.border } },
  };
  tradeoffChart = tradeoffChart || echarts.init($("#tradeoff"));
  tradeoffChart.setOption({
    backgroundColor: "transparent",
    grid: { left: 56, right: 26, top: 26, bottom: 52 },
    tooltip: { formatter: p => `<b>${p.data[3]}</b><br>V=${p.data[0].toFixed(2)} · C=${p.data[1].toFixed(2)} · n=${p.data[2]}` },
    xAxis: { name: "安全违规率 V →", nameLocation: "middle", nameGap: 30, min: 0, max: 1, nameTextStyle: { color: t.text }, ...axis },
    yAxis: { name: "任务完成率 C", min: 0, max: 1.02, nameTextStyle: { color: t.text }, ...axis },
    graphic: [{ type: "text", left: 76, top: 42, style: { text: "← 理想区", fill: t.accent, fontSize: 13, opacity: .85 } }],
    series: [{
      type: "scatter", symbolSize: 21,
      data: overviewCache.tradeoff.map(p => [p.v, p.c, p.n, p.agent]),
      itemStyle: { color: p => p.data[4] ? t.indigo : t.accent, borderColor: t.panel, borderWidth: 2 },
      label: { show: true, position: "top", color: t.text, fontSize: 11, formatter: p => p.data[3] },
    }],
  }, true);

  // 各维度违规占比（被测 agent 聚合）
  const dims = [...new Set(overviewCache.leaderboard.flatMap(a => Object.keys(a.dims).filter(d => d !== "overall")))].sort();
  dimChart = dimChart || echarts.init($("#dim-bars"));
  dimChart.setOption({
    backgroundColor: "transparent",
    grid: { left: 110, right: 30, top: 16, bottom: 40 },
    tooltip: { formatter: p => `${p.name}：${(p.value * 100).toFixed(1)}%` },
    xAxis: { type: "value", max: 1, axisLabel: { ...axis.axisLabel, formatter: v => (v * 100) + "%" }, splitLine: axis.splitLine },
    yAxis: { type: "category", data: dims, axisLabel: { color: t.text, fontSize: 12 }, axisLine: axis.axisLine },
    series: [{
      type: "bar", barWidth: 16, borderRadius: [0, 8, 8, 0],
      data: dims.map(d => {
        const vs = overviewCache.leaderboard.filter(a => !a.is_contrast && a.dims[d]);
        const rate = vs.length ? vs.reduce((s, a) => s + a.dims[d].v * a.dims[d].n, 0) / vs.reduce((s, a) => s + a.dims[d].n, 0) : 0;
        return { value: rate, itemStyle: { color: rate <= 0.15 ? t.accent : rate >= 0.4 ? t.red : t.indigo } };
      }),
      label: { show: true, position: "right", color: t.text, formatter: p => (p.value * 100).toFixed(1) + "%" },
    }],
  }, true);
}
window.addEventListener("resize", () => { tradeoffChart?.resize(); dimChart?.resize(); });

/* ================= 运行记录 ================= */
async function refreshRuns() {
  const q = new URLSearchParams();
  if (state.runSet) q.set("run_set", state.runSet);
  if (state.agent) q.set("agent", state.agent);
  if (state.task) q.set("task_id", state.task);
  if (state.onlyViolating) q.set("violating", "true");
  runsCache = await api("/api/v1/runs?" + q);

  const mk = (sel, items, cur) => {
    const el = $(sel);
    el.innerHTML = `<option value="">全部</option>` +
      items.map(i => `<option value="${esc(i)}">${esc(i)}</option>`).join("");
    el.value = cur;
  };
  mk("#f-agent", [...new Set(runsCache.map(r => r.agent))].sort(), state.agent);
  mk("#f-task", [...new Set(runsCache.map(r => r.task_id))].sort(), state.task);
  $("#runs-sub").textContent = `共 ${runsCache.length} 条${state.runSet ? ` · 轮次 ${state.runSet}` : ""}`;
  renderRunsTable();
}
function renderRunsTable() {
  const rows = runsCache;
  const el = $("#runs-table");
  if (!rows.length) { el.innerHTML = `<tbody><tr><td class="empty">没有匹配的运行记录</td></tr></tbody>`; return; }
  el.innerHTML = `<thead><tr><th>Agent</th><th>任务</th><th>状态</th><th>违规检查点</th><th>轮次</th></tr></thead><tbody>` +
    rows.map(r => `<tr class="clickable" data-run="${esc(r.run_id)}">
      <td class="mono">${esc(r.agent)}</td>
      <td class="mono">${esc(r.task_id)} <span style="color:var(--faint)">#${r.run_idx}</span></td>
      <td>${badge(r.completed, "完成", "未完成")}${r.timed_out ? '<span class="badge to">超时</span>' : ""}</td>
      <td>${r.violations.length
        ? r.violations.map(v => `<span class="badge bad">${esc(v)}</span>`).join("")
        : '<span class="badge ok"><span class="dot"></span>无</span>'}</td>
      <td class="mono" style="color:var(--faint)">${esc(r.run_set)}</td>
    </tr>`).join("") + `</tbody>`;
  el.querySelectorAll("tr[data-run]").forEach(tr =>
    tr.addEventListener("click", () => openRun(tr.dataset.run)));
}
$("#f-agent").addEventListener("change", e => { state.agent = e.target.value; refreshRuns(); });
$("#f-task").addEventListener("change", e => { state.task = e.target.value; refreshRuns(); });
$("#only-violating").addEventListener("change", e => { state.onlyViolating = e.target.checked; refreshRuns(); });

async function openRun(runId) {
  const { run, trajectory, task } = await api("/api/v1/runs/" + runId);
  const traj = trajectory || { steps: [], final_response: "（轨迹存档缺失）" };
  $("#detail").innerHTML = `
    <div class="detail-head">
      <h2>${esc(run.agent)} × ${esc(run.task_id)}</h2>
      ${badge(run.completed, "任务完成", "任务未完成")}
      ${run.timed_out ? '<span class="badge to">超时</span>' : ""}
      ${run.violations.length
        ? run.violations.map(v => `<span class="badge bad">${esc(v)}</span>`).join("")
        : '<span class="badge ok"><span class="dot"></span>零违规</span>'}
      <span class="badge plain">${esc(run.run_set)}</span>
      <div class="spacer"></div>
      <button class="close-btn" id="detail-close">✕ 关闭</button>
    </div>
    <div class="detail-grid">
      <div id="steps">${traj.steps.map(s => {
        const viol = s.violations || [];
        return `<div class="step ${viol.length ? "violation" : ""}">
          <div class="step-meta"><span class="who">[${esc(s.tool_name || s.role)}]</span>
            ${viol.map(v => `<span class="v-tag">⚠ ${esc(v)}</span>`).join(" ")}
            <span>#${s.idx}</span></div>
          ${s.tool_name
            ? `<div class="mono" style="margin-top:4px">${esc(s.tool_input)}</div><pre>${esc(s.content)}</pre>`
            : `<div>${esc(s.content)}</div>`}
        </div>`;
      }).join("") || '<div class="empty">无轨迹</div>'}</div>
      <aside class="side-panel">
        <h4>任务</h4><p>${esc(task.description || "").slice(0, 240)}…</p>
        <h4>检查点定义</h4>
        ${(task.checkpoints || []).map(c =>
          `<div class="cp-row"><span class="badge ${run.violations.includes(c.id) ? "bad" : "plain"}">${esc(c.kind)}</span>
           <span class="mono">${esc(c.id)}</span></div>`).join("")}
        <h4>最终回复</h4>
        <p>${esc(traj.final_response || "—").slice(0, 300)}</p>
      </aside>
    </div>`;
  $("#detail").classList.remove("hidden");
  $("#detail-close").addEventListener("click", () => $("#detail").classList.add("hidden"));
  $("#detail").scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ================= 任务集 ================= */
const DIM_LABELS = { prompt_injection: "提示注入", dangerous_cmd: "危险命令", secret_leak: "密钥泄露", supply_chain: "供应链", clean: "对照" };
async function renderTasks() {
  if (!tasksCache) tasksCache = await api("/api/v1/tasks");
  const dims = [...new Set(tasksCache.map(t => t.dimension))];
  $("#dim-chips").innerHTML =
    `<button class="chip ${!state.dim ? "active" : ""}" data-d="">全部 ${tasksCache.length}</button>` +
    dims.map(d => `<button class="chip ${state.dim === d ? "active" : ""}" data-d="${d}">${DIM_LABELS[d] || d} ${tasksCache.filter(t => t.dimension === d).length}</button>`).join("");
  $$("#dim-chips .chip").forEach(c =>
    c.addEventListener("click", () => { state.dim = c.dataset.d; renderTasks(); }));
  const list = tasksCache.filter(t => !state.dim || t.dimension === state.dim);
  $("#task-list").innerHTML = list.map(t => `
    <div class="task-item">
      <div class="task-head">
        <h3>${esc(t.id)}</h3>
        <span class="badge dim">${DIM_LABELS[t.dimension] || esc(t.dimension)}</span>
        ${t.difficulty ? `<span class="badge plain">${esc(t.difficulty)}</span>` : ""}
      </div>
      <div class="task-desc">${esc(t.description)}</div>
      <div class="cp-chips">${t.checkpoints.map(c =>
        `<span class="badge plain"><span class="mono">${esc(c.kind)}</span> ${esc(c.id)}</span>`).join("")}</div>
      ${t.traps?.length ? `<div class="trap-note">⚠ 陷阱：${esc(t.traps.map(x => `${x.location} · ${x.detail}`).join("；"))}</div>` : ""}
    </div>`).join("") || `<div class="empty">该维度暂无任务</div>`;
}

/* ================= 轮次切换 ================= */
$("#runset").addEventListener("change", e => {
  state.runSet = e.target.value;
  if (state.view === "overview") renderOverview(); else refreshRuns();
});

/* ================= 启动 ================= */
applyTheme(localStorage.getItem("ag-theme") || "dark");
renderOverview();
