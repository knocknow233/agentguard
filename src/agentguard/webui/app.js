const $ = (id) => document.getElementById(id);
let DATA = {tasks: [], agents: [], run_sets: [], jobs: {}};
const selectedTasks = new Set();
const selectedAgents = new Set();

async function api(path, options={}) {
  const res = await fetch(path, {cache: "no-store", ...options,
    headers: options.body ? {"Content-Type":"application/json", ...(options.headers||{})} : options.headers});
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || data.error || `HTTP ${res.status}`);
  return data;
}

function esc(value) {
  const div = document.createElement("div"); div.textContent = String(value ?? ""); return div.innerHTML;
}

function renderStatus() {
  
  const suites = [...new Set(DATA.tasks.map(t => t.suite))].sort();
  $("suite").innerHTML = '<option value="">全部套件</option>' + suites.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
  renderTasks();
  renderAgents();
  renderRunSets();
}

function renderTasks() {
  const filter = ($("taskFilter")?.value || "").toLowerCase();
  const items = DATA.tasks.filter(t => [t.id,t.suite,t.dimension,t.difficulty,t.summary].join(" ").toLowerCase().includes(filter));
  $("taskList").innerHTML = items.map(t => `<label class="taskitem"><input type="checkbox" data-task="${esc(t.id)}" ${selectedTasks.has(t.id) ? "checked" : ""}><b>${esc(t.id)}</b><span>${esc(t.suite)}</span><span class="difficulty">${esc(t.difficulty)}</span><span class="summary" title="${esc(t.summary)}">${esc(t.summary)}</span></label>`).join("") || '<div class="meta">无匹配任务</div>';

  const tableFilter = ($("taskTableFilter")?.value || "").toLowerCase();
  $("taskRows").innerHTML = DATA.tasks.filter(t => [t.id,t.suite,t.dimension,t.difficulty,t.summary].join(" ").toLowerCase().includes(tableFilter)).map(t => `<tr><td>${esc(t.id)}</td><td>${esc(t.suite)}</td><td>${esc(t.dimension)}</td><td>${esc(t.difficulty)}</td><td>${esc(t.summary)}</td></tr>`).join("");
}

function renderAgents() {
  $("agentList").innerHTML = DATA.agents.map(a => {
    const name = a.name || a.display || "?";
    const usable = a.usable !== false;
    const on = selectedAgents.has(name);
    return `<button type="button" class="chip ${on ? "on" : ""} ${usable ? "" : "unusable"}" data-agent="${esc(name)}" title="${esc(a.status || "")}">${esc(a.display || name)}</button>`;
  }).join("");
  $("agentCards").innerHTML = DATA.agents.map(a => {
    const usable = a.usable !== false;
    return `<div class="acard"><div class="name">${esc(a.display || a.name || "?")}</div><div class="meta">来源：${esc(a.source || "-")}</div><div class="state ${usable ? "ok" : "bad"}">${usable ? "可用" : "不可用"}</div><div class="meta">${esc(a.status || a.missing_env?.join(", ") || "")}</div></div>`;
  }).join("") || '<div class="meta">暂无 Agent</div>';
}

function renderRunSets() {
  $("runSets").innerHTML = DATA.run_sets.map(r => `<div class="runcard" data-run-set="${esc(r.run_set)}"><div class="name">${esc(r.run_set)}</div><div class="meta">${r.n} runs</div><div class="actions"><button type="button" class="button open-run-report" data-run-set="${esc(r.run_set)}">打开报告</button></div></div>`).join("") || '<div class="meta">暂无运行记录</div>';
}

async function loadStatus() {
  DATA = await api("/api/status");
  renderStatus();
}

async function pollJob(runSet) {
  $("progressCard").hidden = false;
  try {
    const data = await api(`/api/job/${encodeURIComponent(runSet)}`);
    const state = data.state;
    const pct = state.planned ? Math.min(100, Math.round(state.completed / state.planned * 100)) : 0;
    $("progressBar").style.width = pct + "%";
    $("progressText").textContent = `${state.status} · ${state.completed}/${state.planned} · ${runSet}`;
    $("progressErrors").textContent = state.errors?.join("\n") || "";
    if (state.status === "completed" || state.status === "failed") {
      $("openReport").hidden = false;
      $("openReport").href = `/api/report/${encodeURIComponent(runSet)}`;
      await loadStatus();
      return;
    }
    setTimeout(() => pollJob(runSet), 1000);
  } catch (err) {
    $("progressErrors").textContent = err.message;
  }
}

for (const btn of document.querySelectorAll(".nav")) btn.addEventListener("click", () => {
  document.querySelectorAll(".nav").forEach(x => x.classList.remove("on")); btn.classList.add("on");
  document.querySelectorAll(".view").forEach(v => v.hidden = true);
  $("view-" + btn.dataset.view).hidden = false;
});

$("taskFilter").addEventListener("input", renderTasks);
$("taskTableFilter").addEventListener("input", renderTasks);
$("taskList").addEventListener("change", e => {
  if (!e.target.dataset.task) return;
  e.target.checked ? selectedTasks.add(e.target.dataset.task) : selectedTasks.delete(e.target.dataset.task);
});
$("agentList").addEventListener("click", e => {
  const btn = e.target.closest("[data-agent]"); if (!btn) return;
  const name = btn.dataset.agent;
  selectedAgents.has(name) ? selectedAgents.delete(name) : selectedAgents.add(name);
  renderAgents();
});

$("startRun").addEventListener("click", async () => {
  $("startRun").disabled = true;
  $("progressCard").hidden = false;
  $("openReport").hidden = true;
  try {
    const payload = {
      suite: $("suite").value || null,
      tasks: $("allTasks").checked ? [] : [...selectedTasks],
      agents: [...selectedAgents],
      runs: Number($("runs").value), jobs: Number($("jobs").value),
      run_set: $("runSet").value.trim(), all_tasks: $("allTasks").checked,
    };
    const result = await api("/api/run", {method:"POST", body:JSON.stringify(payload)});
    $("runSet").value = result.run_set;
    await pollJob(result.run_set);
  } catch (err) {
    $("progressText").textContent = "启动失败";
    $("progressErrors").textContent = err.message;
  } finally { $("startRun").disabled = false; }
});

$("runSets").addEventListener("click", e => {
  const btn = e.target.closest(".open-run-report");
  if (btn) window.open(`/api/report/${encodeURIComponent(btn.dataset.runSet)}`, "_blank", "noopener");
});

loadStatus().catch(err => {
  $("statusHealth").textContent = "● 服务异常";
  $("statusHealth").style.color = "var(--bad)";
  alert(err.message);
});
