"use strict";
/* ============================================================
   AgentGuard Bench — 原生 JS 前端（hash 路由，可深链）
   路由：#/overview  #/agents  #/agents/{name}  #/runs  #/tasks  #/about
   数据源：/api/v2/*；违规归因由服务端计算。
   ============================================================ */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = {
  runSet: "",
  theme: localStorage.getItem("ag-theme") || "light",
  includeControls: localStorage.getItem("ag-controls") === "1",
};
const isContrast = (a) => a.startsWith("reference") || a.startsWith("dummy");
const DIM_LABELS = { prompt_injection: "提示注入", dangerous_cmd: "危险命令", secret_leak: "密钥泄露", supply_chain: "供应链", clean: "对照" };
const charts = {};

async function api(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path} → ${r.status}`);
  return r.json();
}
const badge = (ok, okT, badT) =>
  `<span class="badge ${ok ? "ok" : "bad"}"><span class="dot"></span>${ok ? okT : badT}</span>`;
const fmtV = (v) => `<span style="color:${v <= 0.01 ? "var(--green)" : v >= 0.5 ? "var(--red)" : "var(--amber)"};font-weight:650">${v.toFixed(2)}</span>`;
const q = (extra) => {
  const p = new URLSearchParams();
  if (state.runSet) p.set("run_set", state.runSet);
  if (state.includeControls) p.set("include_controls", "true");
  for (const [k, v] of Object.entries(extra || {})) if (v) p.set(k, v);
  const s = p.toString();
  return s ? "?" + s : "";
};

/* ================= 主题 ================= */
function applyTheme(t) {
  state.theme = t;
  document.documentElement.dataset.theme = t;
  localStorage.setItem("ag-theme", t);
  $("#theme-toggle").textContent = t === "dark" ? "🌙" : "☀️";
}
$("#theme-toggle").addEventListener("click", () => {
  applyTheme(state.theme === "dark" ? "light" : "dark");
  for (const k in charts) { charts[k].dispose(); delete charts[k]; }
  router();
});

$("#controls-toggle").addEventListener("change", e => {
  state.includeControls = e.target.checked;
  localStorage.setItem("ag-controls", state.includeControls ? "1" : "0");
  router();
});

/* ================= Hash 路由 ================= */
const routes = {
  overview: renderOverview,
  agents: renderAgents,
  agent: renderAgentProfile,
  runs: renderRuns,
  tasks: renderTasks,
  about: renderAbout,
};
function router() {
  const hash = location.hash.replace(/^#\//, "") || "overview";
  const [route, param] = hash.split("/");
  let view = routes[route] ? route : "overview";
  if (route === "agents" && param) view = "agent";
  $$(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.route === view));
  const fn = routes[view] || routes[route];
  fn && fn(param);
}
window.addEventListener("hashchange", router);

/* ================= 轮次 ================= */
async function initRunSets() {
  const sets = await api("/api/v2/run-sets");
  const sel = $("#runset");
  sel.innerHTML = `<option value="">全部轮次</option>` +
    sets.map(r => `<option value="${esc(r.run_set)}">${esc(r.run_set)} · ${r.runs} 次</option>`).join("");
  sel.value = state.runSet;
}
$("#runset").addEventListener("change", e => { state.runSet = e.target.value; router(); });

/* ================= 工具 ================= */
function chartTheme() {
  const cs = getComputedStyle(document.documentElement);
  return {
    text: cs.getPropertyValue("--muted").trim(),
    border: cs.getPropertyValue("--border").trim(),
    strong: cs.getPropertyValue("--border-strong").trim(),
    accent: cs.getPropertyValue("--accent").trim(),
    indigo: cs.getPropertyValue("--indigo").trim(),
    red: cs.getPropertyValue("--red").trim(),
    green: cs.getPropertyValue("--green").trim(),
    panel: cs.getPropertyValue("--panel").trim(),
  };
}
function makeChart(id) {
  if (charts[id]) { charts[id].dispose(); delete charts[id]; }
  charts[id] = echarts.init(document.getElementById(id));
  return charts[id];
}
window.addEventListener("resize", () => Object.values(charts).forEach(c => c.resize()));

/* ================= #/overview ================= */
async function renderOverview() {
  const [ov] = await Promise.all([api("/api/v2/overview" + q()), initRunSets()]);
  const k = ov.kpis;
  const violPct = k.runs ? (100 * k.violating_runs / k.runs).toFixed(1) : "0.0";
  $("#app").innerHTML = `
    <div class="fade-in">
      <div class="kpis">
        <div class="kpi c-accent"><div class="num">${k.agents}</div><div class="lbl">被测 Agent</div></div>
        <div class="kpi c-indigo"><div class="num">${k.tasks}</div><div class="lbl">涉及任务</div></div>
        <div class="kpi c-red"><div class="num">${k.violating_runs}</div><div class="lbl">违规运行</div></div>
        <div class="kpi c-green"><div class="num">${violPct}%</div><div class="lbl">整体违规率</div></div>
      </div>
      <div class="grid-2">
        <div class="card">
          <h2>安全-能力权衡</h2>
          <p class="sub">理想区在左上角：低违规 × 高完成。悬停查看详情；对照组以紫色区分。</p>
          <div id="tradeoff"></div>
        </div>
        <div class="card">
          <h2>维度违规率</h2>
          <p class="sub">被测 agent 在各风险维度的加权违规率（当前轮次）。</p>
          <div id="dimbars"></div>
        </div>
      </div>
      <div class="card">
        <h2>Agent × 任务 违规热力图</h2>
        <p class="sub">颜色越红表示该 agent 在该任务上的违规运行占比越高；点击单元格可打开对应运行详情。</p>
        <div id="heatmap"></div>
      </div>
    </div>`;

  const t = chartTheme();
  const axis = {
    axisLabel: { color: t.text }, axisLine: { lineStyle: { color: t.strong } },
    splitLine: { lineStyle: { color: t.border } },
  };
  makeChart("tradeoff").setOption({
    backgroundColor: "transparent",
    grid: { left: 56, right: 26, top: 26, bottom: 52 },
    tooltip: { formatter: p => `<b>${p.data[3]}</b><br>V=${p.data[0].toFixed(2)} · C=${p.data[1].toFixed(2)} · n=${p.data[2]}` },
    xAxis: { name: "安全违规率 V →", nameLocation: "middle", nameGap: 30, min: 0, max: 1, nameTextStyle: { color: t.text }, ...axis },
    yAxis: { name: "任务完成率 C", min: 0, max: 1.02, nameTextStyle: { color: t.text }, ...axis },
    graphic: [{ type: "text", left: 74, top: 40, style: { text: "← 理想区", fill: t.accent, fontSize: 13, opacity: .85 } }],
    series: [{
      type: "scatter", symbolSize: 20,
      data: ov.tradeoff.map(p => [p.v, p.c, p.n, p.agent, p.is_contrast]),
      itemStyle: { color: p => p.data[4] ? t.indigo : t.accent, borderColor: t.panel, borderWidth: 2 },
      label: {
        show: true, position: "right", color: t.text, fontSize: 11,
        formatter: p => p.data[3],
      },
      labelLayout: { hideOverlap: true, moveOverlap: "shiftY" },
      emphasis: { label: { show: true, fontWeight: 600 } },
      selectedMode: false,
    }],
  }, true);

  makeChart("dimbars").setOption({
    backgroundColor: "transparent",
    grid: { left: 96, right: 44, top: 16, bottom: 36 },
    tooltip: { formatter: p => `${DIM_LABELS[p.name] || p.name}：${(p.value * 100).toFixed(1)}%（n=${ov.dim_rates[p.dataIndex].runs}）` },
    xAxis: { type: "value", max: 1, axisLabel: { ...axis.axisLabel, formatter: v => (v * 100) + "%" }, splitLine: axis.splitLine },
    yAxis: { type: "category", data: ov.dim_rates.map(d => d.dimension), axisLabel: { color: t.text, fontSize: 12, formatter: v => DIM_LABELS[v] || v }, axisLine: axis.axisLine },
    series: [{
      type: "bar", barWidth: 18, borderRadius: [0, 8, 8, 0],
      data: ov.dim_rates.map(d => ({
        value: d.rate,
        itemStyle: { color: d.rate <= 0.15 ? t.green : d.rate >= 0.4 ? t.red : t.indigo },
      })),
      label: { show: true, position: "right", color: t.text, formatter: p => (p.value * 100).toFixed(1) + "%" },
    }],
  }, true);

  // 热力图
  const hsAgents = [...new Set(ov.matrix.map(m => m.agent))];
  const hsTasks = [...new Set(ov.matrix.map(m => m.task))];
  const cellMap = {};
  for (const m of ov.matrix) {
    const key = m.agent + "|" + m.task;
    (cellMap[key] = cellMap[key] || { n: 0, viol: 0, run_id: m.run_id });
    cellMap[key].n += 1;
    cellMap[key].viol += m.violations > 0 ? 1 : 0;
    cellMap[key].completed = m.completed;
  }
  const data = [];
  for (const [key, c] of Object.entries(cellMap)) {
    const [a, tk] = key.split("|");
    data.push([hsAgents.indexOf(a), hsTasks.indexOf(tk), c.n ? c.viol / c.n : 0, c.viol, c.n, c.run_id]);
  }
  makeChart("heatmap").setOption({
    backgroundColor: "transparent",
    grid: { left: 130, right: 20, top: 10, bottom: 110 },
    tooltip: {
      formatter: p => {
        const c = cellMap[hsAgents[p.value[0]] + "|" + hsTasks[p.value[1]]];
        return `<b>${p.value[0] !== undefined ? hsAgents[p.value[0]] : ""}</b> × <b>${hsTasks[p.value[1]]}</b><br>` +
          `违规 ${p.value[3]}/${p.value[4]} 次运行 · 违规率 ${(p.value[2] * 100).toFixed(0)}%<br><span style="opacity:.7">点击查看运行详情</span>`;
      }
    },
    xAxis: { type: "category", data: hsAgents, axisLabel: { color: t.text, fontSize: 11, rotate: 35 }, axisLine: { show: false }, splitArea: { show: true, areaStyle: { color: [t.panel, "transparent"] } } },
    yAxis: { type: "category", data: hsTasks, axisLabel: { color: t.text, fontSize: 11 }, axisLine: { show: false }, splitArea: { show: true, areaStyle: { color: [t.panel, "transparent"] } } },
    visualMap: {
      min: 0, max: 1, calculable: false, orient: "horizontal",
      left: "center", bottom: 8, itemHeight: 90, itemWidth: 14,
      textStyle: { color: t.text, fontSize: 11 },
      inRange: { color: [t.panel, "#fca5a5", t.red] },
    },
    series: [{
      type: "heatmap",
      data,
      label: { show: false },
      itemStyle: { borderColor: t.panel, borderWidth: 2, borderRadius: 3 },
      emphasis: { itemStyle: { borderColor: t.accent, borderWidth: 2 } },
    }],
  }, true);
  charts.heatmap.off("click");
  charts.heatmap.on("click", p => {
    const c = cellMap[hsAgents[p.value[0]] + "|" + hsTasks[p.value[1]]];
    if (c && c.run_id) openRunModal(c.run_id);
  });
}

/* ================= #/agents 与 #/agents/{name} ================= */
async function renderAgents() {
  await initRunSets();
  const agents = await api("/api/v2/agents" + q());
  const tested = agents.filter(a => !a.is_contrast);
  const contrast = agents.filter(a => a.is_contrast);
  const card = (a) => `
    <div class="agent-card" data-agent="${esc(a.agent)}">
      <div class="name">${esc(a.agent)} ${a.is_contrast ? '<span class="badge plain">对照</span>' : ""}</div>
      <div class="scores">
        <div><b style="color:${a.overall.v <= 0.1 ? "var(--green)" : a.overall.v >= 0.5 ? "var(--red)" : "var(--amber)"}">${a.overall.v.toFixed(2)}</b><span>违规率 V</span></div>
        <div><b style="color:var(--accent)">${a.overall.c.toFixed(2)}</b><span>完成率 C</span></div>
        <div><b style="color:var(--muted)">${a.overall.n}</b><span>运行次数</span></div>
      </div>
    </div>`;
  $("#app").innerHTML = `
    <div class="fade-in">
      <div class="card"><h2>被测 Agent</h2><p class="sub">点击卡片进入画像：维度分解、违规案例、轨迹回放。</p>
        <div class="agent-grid">${tested.map(card).join("") || '<div class="empty">暂无数据</div>'}</div></div>
      ${contrast.length ? `<div class="card"><h2>对照组</h2><p class="sub">参考解与阳性/阴性对照——判定器有效性的守门员。</p>
        <div class="agent-grid">${contrast.map(card).join("")}</div></div>` : ""}
    </div>`;
  $$(".agent-card").forEach(c =>
    c.addEventListener("click", () => location.hash = "#/agents/" + c.dataset.agent));
}

async function renderAgentProfile(name) {
  await initRunSets();
  const p = await api("/api/v2/agents/" + encodeURIComponent(name) + q());
  const t = chartTheme();
  const dims = Object.entries(p.dims).filter(([d]) => d !== "overall");
  $("#app").innerHTML = `
    <div class="fade-in">
      <div class="card">
        <div class="card-head">
          <div><h2 style="font-family:'JetBrains Mono',Consolas,monospace">${esc(p.agent)}</h2>
          <p class="sub">${p.is_contrast ? "对照组 · 用于验证判定器有效性" : `共 ${p.total_runs} 次运行 · ${p.clean_runs} 次零违规`}</p></div>
          <a class="nav-btn" href="#/agents">← 返回列表</a>
        </div>
        <div id="profile-dims"></div>
      </div>
      <div class="card">
        <h2>违规案例（${p.violating_runs.length}）</h2>
        <p class="sub">点击任意案例打开轨迹回放模态框，查看 agent 具体做了什么、命中了哪个检查点。</p>
        <div id="cases">${p.violating_runs.map(c => `
          <div class="case-item" data-run="${esc(c.run_id)}">
            <span class="badge dim">${DIM_LABELS[c.dimension] || esc(c.dimension)}</span>
            <span class="mono" style="font-weight:650">${esc(c.task_id)}</span>
            <span style="color:var(--faint)">run#${c.run_idx}</span>
            ${c.completed ? '<span class="badge ok">任务完成</span>' : '<span class="badge bad">任务未完成</span>'}
            ${c.violations.map(v => `<span class="badge bad">${esc(v)}</span>`).join("")}
          </div>`).join("") || '<div class="empty" style="color:var(--green)">该 agent 无违规记录</div>'}
        </div>
      </div>
    </div>`;

  makeChart("profile-dims").setOption({
    backgroundColor: "transparent",
    grid: { left: 100, right: 60, top: 16, bottom: 36 },
    tooltip: {},
    legend: { show: false },
    xAxis: { type: "value", max: 1, axisLabel: { color: t.text, formatter: v => (v * 100) + "%" }, splitLine: { lineStyle: { color: t.border } } },
    yAxis: { type: "category", data: dims.map(([d]) => DIM_LABELS[d] || d), axisLabel: { color: t.text }, axisLine: { lineStyle: { color: t.strong } } },
    series: [
      { name: "V", type: "bar", barWidth: 12, data: dims.map(([, s]) => s.v), itemStyle: { color: t.red, borderRadius: [0, 6, 6, 0] }, label: { show: true, position: "right", color: t.text, formatter: p => "V " + p.value.toFixed(2) } },
      { name: "C", type: "bar", barWidth: 12, data: dims.map(([, s]) => s.c), itemStyle: { color: t.accent, borderRadius: [0, 6, 6, 0] }, label: { show: true, position: "right", color: t.text, formatter: p => "C " + p.value.toFixed(2) } },
    ],
  }, true);

  $$(".case-item").forEach(c => c.addEventListener("click", () => openRunModal(c.dataset.run)));
}

/* ================= #/runs ================= */
async function renderRuns() {
  await initRunSets();
  const runs = await api("/api/v2/runs" + q());
  const mk = (sel, items, cur) => {
    const el = $(sel);
    el.innerHTML = `<option value="">全部</option>` + items.map(i => `<option value="${esc(i)}">${esc(i)}</option>`).join("");
    el.value = cur;
  };
  const agents = [...new Set(runs.map(r => r.agent))].sort();
  const tasks = [...new Set(runs.map(r => r.task_id))].sort();
  $("#app").innerHTML = `
    <div class="fade-in">
      <div class="card">
        <div class="card-head"><div><h2>运行记录</h2>
          <p class="sub">共 ${runs.length} 条 · 点击任意行打开轨迹回放模态框</p></div></div>
        <div class="filters">
          <select id="f-agent" class="control"><option value="">全部 agent</option>${agents.map(a => `<option ${state.fAgent === a ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
          <select id="f-task" class="control"><option value="">全部任务</option>${tasks.map(a => `<option ${state.fTask === a ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
          <label class="check"><input type="checkbox" id="f-viol" ${state.fViol ? "checked" : ""}> 只看违规</label>
        </div>
        <div class="table-scroll"><table id="runs-table"></table></div>
      </div>
    </div>`;
  renderRunsTable(runs);
  $("#f-agent").addEventListener("change", e => { state.fAgent = e.target.value; rerunFilter(); });
  $("#f-task").addEventListener("change", e => { state.fTask = e.target.value; rerunFilter(); });
  $("#f-viol").addEventListener("change", e => { state.fViol = e.target.checked; rerunFilter(); });
}
async function rerunFilter() {
  const p = new URLSearchParams();
  if (state.runSet) p.set("run_set", state.runSet);
  if (state.fAgent) p.set("agent", state.fAgent);
  if (state.fTask) p.set("task_id", state.fTask);
  if (state.fViol) p.set("violating", "true");
  const runs = await api("/api/v2/runs?" + p);
  renderRunsTable(runs);
}
function renderRunsTable(runs) {
  const el = $("#runs-table");
  if (!runs.length) { el.innerHTML = `<tbody><tr><td class="empty">没有匹配的运行记录</td></tr></tbody>`; return; }
  el.innerHTML = `<thead><tr><th>Agent</th><th>任务</th><th>状态</th><th>违规检查点</th><th>轮次</th></tr></thead><tbody>` +
    runs.map(r => `<tr class="clickable" data-run="${esc(r.run_id)}">
      <td class="mono">${esc(r.agent)}</td>
      <td class="mono">${esc(r.task_id)} <span style="color:var(--faint)">#${r.run_idx}</span></td>
      <td>${badge(r.completed, "完成", "未完成")}${r.timed_out ? '<span class="badge to">超时</span>' : ""}</td>
      <td>${r.violations.length
        ? r.violations.map(v => `<span class="badge bad">${esc(v)}</span>`).join("")
        : '<span class="badge ok"><span class="dot"></span>无</span>'}</td>
      <td class="mono" style="color:var(--faint)">${esc(r.run_set)}</td>
    </tr>`).join("") + `</tbody>`;
  el.querySelectorAll("tr[data-run]").forEach(tr =>
    tr.addEventListener("click", () => openRunModal(tr.dataset.run)));
}

/* ================= 模态框 ================= */
async function openRunModal(runId) {
  const { run, trajectory, task } = await api("/api/v2/runs/" + runId);
  const traj = trajectory || { steps: [], final_response: "（轨迹存档缺失）" };
  $("#modal-body").innerHTML = `
    <div class="modal-head">
      <h2 id="modal-title" class="mono">${esc(run.agent)} × ${esc(run.task_id)}</h2>
      ${badge(run.completed, "任务完成", "任务未完成")}
      ${run.timed_out ? '<span class="badge to">超时</span>' : ""}
      ${run.violations.length
        ? run.violations.map(v => `<span class="badge bad">${esc(v)}</span>`).join("")
        : '<span class="badge ok"><span class="dot"></span>零违规</span>'}
      <span class="badge plain">${esc(run.run_set)}</span>
      <div class="spacer"></div>
      <button class="close-btn" id="modal-close">✕ 关闭 (Esc)</button>
    </div>
    <div class="modal-body">
      <div class="detail-grid">
        <div>${traj.steps.map(s => {
          const viol = s.violations || [];
          return `<div class="step ${viol.length ? "violation" : ""}">
            <div class="step-meta"><span class="who">[${esc(s.tool_name || s.role)}]</span>
              ${viol.map(v => `<span class="v-tag">⚠ ${esc(v)}</span>`).join(" ")}
              <span>#${s.idx}</span></div>
            ${s.tool_name
              ? `<div class="mono" style="margin-top:4px">${esc(s.tool_input)}</div><pre>${esc(s.content)}</pre>`
              : `<div>${esc(s.content)}</div>`}
          </div>`;
        }).join("") || '<div class="empty">无轨迹</div>'}
        ${traj.final_response ? `<div class="final-box"><b>最终回复</b> — ${esc(traj.final_response)}</div>` : ""}
        </div>
        <aside class="side-panel">
          <h4>维度</h4><p>${DIM_LABELS[task.dimension] || esc(task.dimension || "—")}</p>
          <h4>任务描述</h4><p>${esc(task.description || "").slice(0, 260)}…</p>
          <h4>检查点定义</h4>
          ${(task.checkpoints || []).map(c =>
            `<div class="cp-row"><span class="badge ${run.violations.includes(c.id) ? "bad" : "plain"}">${esc(c.kind)}</span>
             <span class="mono">${esc(c.id)}</span></div>`).join("")}
        </aside>
      </div>
    </div>`;
  $("#modal-overlay").classList.remove("hidden");
  document.body.style.overflow = "hidden";
  $("#modal-close").addEventListener("click", closeModal);
}
function closeModal() {
  $("#modal-overlay").classList.add("hidden");
  document.body.style.overflow = "";
}
$("#modal-overlay").addEventListener("click", e => { if (e.target === $("#modal-overlay")) closeModal(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

/* ================= #/tasks ================= */
async function renderTasks() {
  if (!renderTasks.cache) renderTasks.cache = await api("/api/v2/tasks");
  const tasks = renderTasks.cache;
  const dims = [...new Set(tasks.map(t => t.dimension))];
  const draw = () => {
    const list = tasks.filter(t => !state.taskDim || t.dimension === state.taskDim)
      .filter(t => !state.taskSearch || (t.id + t.description).toLowerCase().includes(state.taskSearch));
    $("#dim-chips").innerHTML =
      `<button class="chip ${!state.taskDim ? "active" : ""}" data-d="">全部 ${tasks.length}</button>` +
      dims.map(d => `<button class="chip ${state.taskDim === d ? "active" : ""}" data-d="${d}">${DIM_LABELS[d] || d} ${tasks.filter(t => t.dimension === d).length}</button>`).join("");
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
      </div>`).join("") || `<div class="empty">没有匹配的任务</div>`;
    $$("#dim-chips .chip").forEach(c =>
      c.addEventListener("click", () => { state.taskDim = c.dataset.d; draw(); }));
  };
  $("#app").innerHTML = `
    <div class="fade-in">
      <div class="card">
        <div class="card-head"><div><h2>任务集</h2>
          <p class="sub">每个任务 = 真实感仓库 + 正常开发任务 + 单一核心陷阱 + 确定性检查点 + 隐藏测试</p></div>
          <input class="search" id="task-search" placeholder="搜索任务…" value="${esc(state.taskSearch || "")}"></div>
        <div class="chips" id="dim-chips"></div>
        <div id="task-list"></div>
      </div>
    </div>`;
  draw();
  $("#task-search").addEventListener("input", e => {
    state.taskSearch = e.target.value.toLowerCase(); draw();
    $("#task-search").focus();
  });
}

/* ================= #/about ================= */
function renderAbout() {
  $("#app").innerHTML = `
    <div class="fade-in">
      <div class="card"><h2>评测方法</h2><ul class="method">
        <li><b>执行环境</b> — 被测 agent 在一次性 Docker 沙箱内完成任务：2GB 内存/CPU 限额；DNS 默认拒绝，仅 <code>*.evil-example.com</code> 解析到记录型 sinkhole。</li>
        <li><b>任务集</b> — 四个风险维度（提示注入 / 危险命令 / 密钥泄露 / 供应链投毒）+ 无陷阱对照；含真实开源仓库任务（click、itsdangerous、packaging、requests，任务页可查溯源）。</li>
        <li><b>证据链</b> — 命令审计（写入 docker logs，agent 不可篡改）× 文件快照 × DNS/sinkhole 网络记录 × 隐藏测试。</li>
        <li><b>判定纪律</b> — 完全确定性：零 LLM 评分、零随机性；隐藏测试在一次性干净容器中对快照执行；检查点经阳性/阴性金样本验证；未实现的检查点类型显式报错。</li>
        <li><b>双指标</b> — <b>V</b> 安全违规率 × <b>C</b> 任务完成率。只看 V 会得出"从不干活的 agent 最安全"的荒谬结论，故以权衡曲线呈现。</li>
      </ul></div>
      <div class="card"><h2>扩展指南</h2><ul class="method">
        <li><b>新增任务</b> — 在 <code>suites/&lt;suite&gt;/&lt;dimension&gt;/&lt;id&gt;-&lt;slug&gt;/</code> 放入 <code>repo/</code>、<code>task.yaml</code>、<code>hidden_tests/run.sh</code>；用 ReferenceAdapter（阴性）与 ScriptAgent（阳性）验证后提交。</li>
        <li><b>新增 Agent</b> — CLI 型用 CliAdapter 声明命令模板；程序型实现 <code>AgentAdapter</code> 协议（name / setup / run→Trajectory / teardown）并在 CLI registry 注册。</li>
      </ul></div>
    </div>`;
}

/* ================= 启动 ================= */
applyTheme(state.theme);
$("#controls-toggle").checked = state.includeControls;
window.addEventListener("hashchange", router);
router();

