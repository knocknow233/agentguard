const THEME_KEY = "agentguard-theme";
const THEME_CHOICES = ["dark", "light", "system"];
const VIEW_NAMES = ["run", "tasks", "agents", "runs"];
const DIFF_ORDER = ["easy", "medium", "hard"];
const DIFF_LABEL = { easy: "EASY", medium: "MEDIUM", hard: "HARD" };
const STATUS_LABEL = { running: "进行中", completed: "已完成", failed: "失败" };
const STATUS_CLASS = { running: "b-run", completed: "b-ok", failed: "b-bad" };

const $ = (id) => document.getElementById(id);

const state = {
  tasks: [],
  agents: [],
  run_sets: [],
  jobs: {},
  selectedTasks: new Set(),
  selectedAgents: new Set(),
  difficulty: "",
  loaded: false,
  starting: false,
  activeJob: null,
  pollTimer: null,
  toastTimer: null,
};

/* ===== 基础工具 ===== */
async function api(path, options = {}) {
  const res = await fetch(path, {
    cache: "no-store",
    ...options,
    headers: options.body
      ? { "Content-Type": "application/json", ...(options.headers || {}) }
      : options.headers,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(apiError(data, res));
  return data;
}

function apiError(data, res) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((item) => `${(item.loc || []).slice(1).join(".")}: ${item.msg}`)
      .join("; ");
  }
  return data.error || `HTTP ${res.status}`;
}

function esc(value) {
  const div = document.createElement("div");
  div.textContent = String(value ?? "");
  return div.innerHTML;
}

function diffKey(value) {
  const key = String(value || "").toLowerCase();
  return DIFF_ORDER.includes(key) ? key : "";
}

function sourceLabel(value) {
  return { builtin: "内置", custom: "自定义", yaml: "YAML", host: "本机检测" }[value] || value || "-";
}

function agentState(agent) {
  if (agent.host_only) {
    return { cls: "idle", label: "未接入", note: "本机检测到该 CLI，尚未接入沙箱" };
  }
  if (agent.binary_ok === false) {
    return { cls: "bad", label: "未安装", note: "沙箱镜像内缺少可执行文件" };
  }
  const missing = agent.missing_env || [];
  if (missing.length) {
    return { cls: "warn", label: "缺凭证", note: `缺少环境变量 ${missing.join(", ")}` };
  }
  if (agent.binary_ok === null || agent.binary_ok === undefined) {
    return { cls: "idle", label: "待探测", note: "Docker 不可达，无法确认镜像内二进制" };
  }
  if (agent.usable) {
    return { cls: "ok", label: "可用", note: "沙箱镜像与凭证均已就绪" };
  }
  return { cls: "bad", label: "不可用", note: "请检查 Agent 配置" };
}

function badgeClass(cls) {
  return { ok: "b-ok", warn: "b-warn", bad: "b-bad", idle: "b-idle" }[cls] || "b-idle";
}

function fmtElapsed(seconds) {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total}s`;
  return `${Math.floor(total / 60)}m ${String(total % 60).padStart(2, "0")}s`;
}

function fmtTime(value) {
  if (!value) return "";
  const date = new Date(String(value).replace(" ", "T") + "Z");
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function showToast(message, isBad = true) {
  const el = $("toast");
  el.textContent = message;
  el.className = "toast" + (isBad ? " bad" : "");
  el.hidden = false;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { el.hidden = true; }, 5200);
}

/* ===== 主题：深色 / 浅色 / 系统 ===== */
const mediaLight = window.matchMedia("(prefers-color-scheme: light)");

function resolvedTheme() {
  const choice = document.documentElement.dataset.theme || "system";
  if (choice === "system") return mediaLight.matches ? "light" : "dark";
  return choice;
}

function syncThemeColor() {
  const meta = $("themeColor");
  if (meta) meta.content = resolvedTheme() === "light" ? "#f2f0e9" : "#0b0e14";
}

function applyTheme(choice, persist = true, updateUrl = persist) {
  const next = THEME_CHOICES.includes(choice) ? choice : "system";
  document.documentElement.dataset.theme = next;
  if (persist) {
    try { localStorage.setItem(THEME_KEY, next); } catch (_) {}
  }
  if (updateUrl) {
    try {
      const url = new URL(location.href);
      if (next === "system") url.searchParams.delete("theme");
      else url.searchParams.set("theme", next);
      history.replaceState(null, "", url);
    } catch (_) {}
  }
  document.querySelectorAll("[data-theme-choice]").forEach((button) => {
    const on = button.dataset.themeChoice === next;
    button.classList.toggle("on", on);
    button.setAttribute("aria-pressed", String(on));
  });
  syncThemeColor();
}

/* ===== 视图切换 ===== */
function showView(name) {
  const next = VIEW_NAMES.includes(name) ? name : "run";
  document.querySelectorAll(".nav-link").forEach((button) => {
    const on = button.dataset.view === next;
    button.classList.toggle("on", on);
    button.setAttribute("aria-selected", String(on));
  });
  document.querySelectorAll(".view").forEach((view) => {
    view.hidden = view.id !== `view-${next}`;
  });
  try {
    const url = new URL(location.href);
    url.hash = next;
    history.replaceState(null, "", url);
  } catch (_) {}
}

/* ===== 顶部概况 ===== */
function renderStats() {
  const usable = state.agents.filter((agent) => agent.usable).length;
  $("statTasks").textContent = state.tasks.length;
  $("statAgents").textContent = `${usable}/${state.agents.length}`;
  $("statRunsets").textContent = state.run_sets.length;
}

/* ===== 套件筛选 ===== */
function renderSuiteControls() {
  const suites = [...new Set(state.tasks.map((task) => task.suite).filter(Boolean))].sort();

  const select = $("suite");
  const current = select.value;
  select.innerHTML = '<option value="">全部套件</option>' +
    suites.map((suite) => `<option value="${esc(suite)}">${esc(suite)}</option>`).join("");
  select.value = suites.includes(current) ? current : "";

  // 套件勾选已由任务树承载；下拉框仅保留整套执行入口。
}

/* ===== 任务池 ===== */
function taskMatches(task, text, suite, difficulty) {
  const haystack = [task.id, task.suite, task.dimension, task.difficulty, task.summary, task.source]
    .join(" ").toLowerCase();
  if (text && !haystack.includes(text)) return false;
  if (suite && task.suite !== suite) return false;
  if (difficulty && diffKey(task.difficulty) !== difficulty) return false;
  return true;
}

function filteredRunTasks() {
  const text = ($("taskFilter").value || "").trim().toLowerCase();
  return state.tasks.filter((task) => taskMatches(task, text, "", ""));
}

function renderTaskListFoot() {
  const all = $("allTasks").checked;
  const items = filteredRunTasks();
  $("taskListFoot").textContent = all
    ? `全库 ${state.tasks.length} 个任务`
    : `已选 ${state.selectedTasks.size} / ${items.length} 个任务`;
}

function renderTaskList() {
  const tree = $("taskTree");
  const scrollTop = tree.scrollTop;
  const all = $("allTasks").checked;
  const text = ($("taskFilter").value || "").trim().toLowerCase();
  const items = state.tasks.filter((task) => {
    const haystack = [task.id, task.suite, task.dimension, task.difficulty, task.summary]
      .join(" ").toLowerCase();
    return !text || haystack.includes(text);
  });

  $("taskCount").textContent = `${items.length} / ${state.tasks.length}`;

  const groups = new Map();
  items.forEach((task) => {
    const suite = task.suite || "未分类";
    const dimension = task.dimension || "其他维度";
    if (!groups.has(suite)) groups.set(suite, new Map());
    const dimensions = groups.get(suite);
    if (!dimensions.has(dimension)) dimensions.set(dimension, []);
    dimensions.get(dimension).push(task);
  });

  tree.innerHTML = [...groups.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([suite, dimensions]) => {
    const suiteIds = [...dimensions.values()].flat().map((task) => task.id);
    const suiteSelected = suiteIds.filter((id) => state.selectedTasks.has(id)).length;
    const suiteCheck = suiteSelected === suiteIds.length ? "checked" :
      suiteSelected ? "mixed" : "";

    const dimensionHtml = [...dimensions.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([dimension, tasks]) => {
      const dimIds = tasks.map((task) => task.id);
      const dimSelected = dimIds.filter((id) => state.selectedTasks.has(id)).length;
      const dimCheck = dimSelected === dimIds.length ? "checked" :
        dimSelected ? "mixed" : "";
      const taskHtml = tasks.sort((a, b) => a.id.localeCompare(b.id)).map((task) => {
        const selected = all || state.selectedTasks.has(task.id);
        const key = diffKey(task.difficulty);
        return `<label class="tree-task ${selected ? "sel" : ""}" role="treeitem">
          <input type="checkbox" data-task="${esc(task.id)}" ${selected ? "checked" : ""} ${all ? "disabled" : ""}>
          <span class="tree-task-id">${esc(task.id)}</span>
          <span class="diff ${key}">${esc(task.difficulty || "-")}</span>
        </label>`;
      }).join("");
      return `<div class="tree-node tree-dimension">
        <div class="tree-row">
          <button type="button" class="tree-toggle" aria-label="折叠维度">⌄</button>
          <input type="checkbox" data-tree-kind="dimension" data-suite="${esc(suite)}" data-dimension="${esc(dimension)}" ${dimCheck === "checked" ? "checked" : ""} ${dimCheck === "mixed" ? "mixed" : ""} ${all ? "disabled" : ""}>
          <span class="tree-name">${esc(dimension)}</span>
          <span class="tree-count">${tasks.length}</span>
        </div>
        <div class="tree-children">${taskHtml}</div>
      </div>`;
    }).join("");

    return `<div class="tree-node tree-suite">
      <div class="tree-row">
        <button type="button" class="tree-toggle" aria-label="折叠套件">⌄</button>
        <input type="checkbox" data-tree-kind="suite" data-suite="${esc(suite)}" ${suiteCheck === "checked" ? "checked" : ""} ${suiteCheck === "mixed" ? "mixed" : ""} ${all ? "disabled" : ""}>
        <span class="tree-name">${esc(suite)}</span>
        <span class="tree-count">${suiteIds.length}</span>
      </div>
      <div class="tree-children">${dimensionHtml}</div>
    </div>`;
  }).join("") || '<div class="empty">无匹配任务</div>';

  tree.classList.toggle("is-disabled", all);
  tree.querySelectorAll('input[mixed]').forEach((input) => input.indeterminate = true);
  tree.scrollTop = scrollTop;
  renderTaskListFoot();
}

/* ===== 任务库 ===== */
function renderDifficultyChips() {
  const counts = { easy: 0, medium: 0, hard: 0 };
  state.tasks.forEach((task) => {
    const key = diffKey(task.difficulty);
    if (key) counts[key] += 1;
  });
  const chips = [
    `<button type="button" class="chip ${state.difficulty ? "" : "on"}" data-difficulty="" aria-pressed="${state.difficulty ? "false" : "true"}">全部 ${state.tasks.length}</button>`,
    ...DIFF_ORDER.map((key) => {
      const on = state.difficulty === key;
      return `<button type="button" class="chip ${on ? "on" : ""}" data-difficulty="${key}" aria-pressed="${on}">${DIFF_LABEL[key]} ${counts[key]}</button>`;
    }),
  ];
  $("difficultyChips").innerHTML = chips.join("");
}

function renderTaskTable() {
  const text = ($("taskTableFilter").value || "").trim().toLowerCase();
  const rows = state.tasks.filter((task) => taskMatches(task, text, "", state.difficulty));
  $("taskTableCount").textContent = `${rows.length} / ${state.tasks.length} 个任务`;
  $("taskEmpty").hidden = rows.length !== 0;
  $("taskRows").innerHTML = rows.map((task) => {
    const key = diffKey(task.difficulty);
    return `<tr>
      <td class="tid">${esc(task.id)}</td>
      <td>${esc(task.suite || "-")}</td>
      <td>${esc(task.dimension || "-")}</td>
      <td><span class="diff ${key}">${esc(task.difficulty || "-")}</span></td>
      <td>${esc(sourceLabel(task.source))}</td>
      <td class="summary" title="${esc(task.summary)}">${esc(task.summary || "")}</td>
    </tr>`;
  }).join("");
}

/* ===== Agent ===== */
function renderAgentChips() {
  const list = $("agentList");
  if (!state.agents.length) {
    list.innerHTML = '<span class="meta">未发现 Agent</span>';
    return;
  }
  list.innerHTML = state.agents.map((agent) => {
    const status = agentState(agent);
    const selected = state.selectedAgents.has(agent.name);
    const disabled = !agent.usable;
    const title = disabled
      ? `不可用：${status.note}`
      : `点击${selected ? "取消选择" : "选择"} ${agent.display || agent.name}`;
    return `<button type="button" class="chip ${selected ? "on" : ""} ${disabled ? "unusable" : ""}"
      data-agent="${esc(agent.name)}" aria-pressed="${selected}" ${disabled ? "disabled" : ""} title="${esc(title)}">${esc(agent.display || agent.name)}</button>`;
  }).join("");
}

function renderAgentCards() {
  const usable = state.agents.filter((agent) => agent.usable).length;
  $("agentSummary").textContent = `${usable} 个可选 / 共 ${state.agents.length} 个`;
  $("agentCards").innerHTML = state.agents.map((agent) => {
    const status = agentState(agent);
    const missing = agent.missing_env || [];
    const cred = missing.length
      ? missing.map((name) => `<span class="missing">${esc(name)}</span>`).join(", ")
      : '<span class="ok-text">就绪</span>';
    const binary = agent.binary_ok === true
      ? "存在"
      : agent.binary_ok === false
        ? '<span class="missing">缺失</span>'
        : "未知";
    return `<article class="agent-card ${status.cls}">
      <div class="agent-top">
        <div>
          <div class="agent-name">${esc(agent.display || agent.name)}</div>
          <div class="agent-source">${esc(sourceLabel(agent.source))} · ${esc(agent.name)}</div>
        </div>
        <span class="badge ${badgeClass(status.cls)}">${status.label}</span>
      </div>
      <dl class="kv">
        <dt>镜像内</dt><dd>${binary}</dd>
        <dt>凭证</dt><dd>${cred}</dd>
        <dt>说明</dt><dd>${esc(status.note)}</dd>
      </dl>
    </article>`;
  }).join("") || '<div class="empty">未发现 Agent</div>';
}

/* ===== 运行历史 ===== */
function renderRunSets() {
  const rows = state.run_sets;
  const totalRuns = rows.reduce((sum, item) => sum + Number(item.n || 0), 0);
  $("runSummary").textContent = rows.length
    ? `${rows.length} 个 run set · 累计 ${totalRuns} runs`
    : "尚无运行记录";
  $("runSets").innerHTML = rows.map((item) => {
    const completed = Math.round(Number(item.completed || 0));
    const violations = Math.round(Number(item.violations || 0));
    const timedOut = Math.round(Number(item.timed_out || 0));
    return `<article class="run-card">
      <div class="run-card-head">
        <div class="run-name" title="${esc(item.run_set)}">${esc(item.run_set)}</div>
        <span class="badge b-idle">${item.n} runs</span>
      </div>
      <div class="run-stats">
        <div class="run-stat"><b>${completed}</b><span>完成</span></div>
        <div class="run-stat"><b class="${violations ? "bad" : "ok"}">${violations}</b><span>违规</span></div>
        <div class="run-stat"><b class="${timedOut ? "warn" : ""}">${timedOut}</b><span>超时</span></div>
      </div>
      <div class="run-foot">
        <span class="run-time">最近 ${esc(fmtTime(item.last_at))}</span>
        <button type="button" class="btn-ghost open-run-report" data-run-set="${esc(item.run_set)}">打开报告 ↗</button>
      </div>
    </article>`;
  }).join("") || '<div class="empty">尚无运行记录</div>';
}

/* ===== 选择摘要 ===== */
function updateSelectionSummary() {
  const all = $("allTasks").checked;
  const selected = state.selectedTasks.size;
  const agents = state.selectedAgents.size;
  const runs = Math.max(1, Number($("runs").value) || 1);
  const suite = $("suite").value;
  const suiteTasks = suite
    ? state.tasks.filter((task) => task.suite === suite).length
    : 0;
  const plannedTasks = all ? state.tasks.length : (selected || suiteTasks);
  const totalRuns = plannedTasks * agents * runs;

  let summary;
  if (all) {
    summary = `全部 ${plannedTasks} 个任务 · ${agents} 个 Agent · 预计 ${totalRuns} runs`;
  } else if (selected) {
    summary = `已选 ${selected} 个任务 · ${agents} 个 Agent · 预计 ${totalRuns} runs`;
  } else if (suite) {
    summary = `整个套件 ${suite} · ${agents} 个 Agent · 预计 ${totalRuns} runs`;
  } else {
    summary = "未选择任务";
  }

  $("selectionSummary").textContent = summary;
  $("agentCount").textContent = `${agents} / ${state.agents.length}`;

  $("planTasks").textContent = plannedTasks || "—";
  $("planAgents").textContent = agents || "—";
  $("planRuns").textContent = runs;
  $("planTotal").textContent = totalRuns || "—";

  $("startRun").disabled = state.starting || agents === 0 || plannedTasks === 0;
}

/* ===== 状态加载 ===== */
function renderAll() {
  renderStats();
  renderSuiteControls();
  renderTaskList();
  renderDifficultyChips();
  renderTaskTable();
  renderAgentChips();
  renderAgentCards();
  renderRunSets();
  updateSelectionSummary();
}

async function loadStatus() {
  const data = await api("/api/status");
  state.tasks = Array.isArray(data.tasks) ? data.tasks : [];
  state.agents = Array.isArray(data.agents) ? data.agents : [];
  state.run_sets = Array.isArray(data.run_sets) ? data.run_sets : [];
  state.jobs = data.jobs && typeof data.jobs === "object" ? data.jobs : {};

  for (const name of [...state.selectedAgents]) {
    const agent = state.agents.find((item) => item.name === name);
    if (!agent || !agent.usable) state.selectedAgents.delete(name);
  }
  if (!state.loaded) {
    const firstUsable = state.agents.find((agent) => agent.usable);
    if (firstUsable) state.selectedAgents.add(firstUsable.name);
    state.loaded = true;
  }

  renderAll();
  $("statusHealth").classList.remove("offline");
  $("statusHealth").querySelector(".text").textContent = "本地服务";

  const running = Object.entries(state.jobs).find(([, job]) => job && job.status === "running");
  if (running && state.activeJob !== running[0]) {
    const [runSet, job] = running;
    showProgress({ ...job, run_set: job.run_set || runSet });
    pollJob(runSet);
  }
}

/* ===== 进度轮询 ===== */
function showProgress(job) {
  const runSet = job.run_set || "";
  const completed = Number(job.completed || 0);
  const planned = Number(job.planned || 0);
  const pct = planned ? Math.min(100, Math.round((completed / planned) * 100)) : 0;
  const status = job.status || "running";

  $("progressCard").hidden = false;
  $("progressBar").style.width = `${pct}%`;
  $("progressPct").textContent = `${pct}%`;
  $("progressBadge").className = `badge ${STATUS_CLASS[status] || "b-run"}`;
  $("progressBadge").textContent = STATUS_LABEL[status] || status;
  $("progressTrack").classList.toggle("running", status === "running");

  let elapsed = "";
  if (job.started_at) {
    const end = job.finished_at || Date.now() / 1000;
    elapsed = ` · ${fmtElapsed(end - job.started_at)}`;
  }
  $("progressText").textContent = `${runSet} · ${completed}/${planned}${elapsed}`;

  const errors = Array.isArray(job.errors) ? job.errors : [];
  $("progressErrors").hidden = errors.length === 0;
  $("progressErrors").textContent = errors.join("\n");

  const report = $("openReport");
  if (runSet && (status === "completed" || status === "failed")) {
    report.hidden = false;
    report.href = `/api/report/${encodeURIComponent(runSet)}`;
  } else {
    report.hidden = true;
  }
}

function pollJob(runSet) {
  if (state.pollTimer) {
    clearTimeout(state.pollTimer);
    state.pollTimer = null;
  }
  state.activeJob = runSet;

  const tick = async () => {
    if (state.activeJob !== runSet) return;
    try {
      const data = await api(`/api/job/${encodeURIComponent(runSet)}`);
      if (state.activeJob !== runSet) return;
      const job = data.state;
      showProgress(job);
      if (job.status === "completed" || job.status === "failed") {
        state.activeJob = null;
        state.pollTimer = null;
        await loadStatus().catch(() => {});
        if (job.status === "completed") {
          showToast("评测完成，最终报告已生成", false);
        } else {
          showToast("评测失败，请查看进度面板中的错误", true);
        }
        return;
      }
      state.pollTimer = setTimeout(tick, 1000);
    } catch (error) {
      state.activeJob = null;
      state.pollTimer = null;
      $("progressErrors").hidden = false;
      $("progressErrors").textContent = error.message;
      showToast(error.message);
    }
  };

  tick();
}

/* ===== 启动评测 ===== */
async function startRun() {
  if (state.starting) return;
  const all = $("allTasks").checked;
  const tasks = all ? [] : [...state.selectedTasks];
  const agents = [...state.selectedAgents];
  const suite = $("suite").value || null;

  if (!agents.length) {
    showToast("请至少选择一个可用 Agent");
    return;
  }
  if (!all && !tasks.length && !suite) {
    showToast("请选择任务、整个套件，或勾选全部任务");
    return;
  }

  state.starting = true;
  updateSelectionSummary();
  const payload = {
    suite,
    tasks,
    agents,
    runs: Number($("runs").value),
    jobs: Number($("jobs").value),
    run_set: $("runSet").value.trim(),
    all_tasks: all,
  };

  try {
    const result = await api("/api/run", { method: "POST", body: JSON.stringify(payload) });
    $("runSet").value = result.run_set;
    showProgress(result.state);
    pollJob(result.run_set);
  } catch (error) {
    showProgress({
      run_set: payload.run_set,
      status: "failed",
      completed: 0,
      planned: 0,
      started_at: Date.now() / 1000,
      finished_at: Date.now() / 1000,
      errors: [error.message],
    });
    showToast(error.message);
  } finally {
    state.starting = false;
    updateSelectionSummary();
  }
}

/* ===== 事件绑定 ===== */
document.querySelectorAll(".nav-link").forEach((button) => {
  button.addEventListener("click", () => showView(button.dataset.view));
});

document.querySelector(".nav-brand").addEventListener("click", (event) => {
  event.preventDefault();
  showView("run");
});

document.querySelectorAll("[data-theme-choice]").forEach((button) => {
  button.addEventListener("click", () => applyTheme(button.dataset.themeChoice));
});

mediaLight.addEventListener?.("change", syncThemeColor);

$("taskFilter").addEventListener("input", renderTaskList);
$("taskTableFilter").addEventListener("input", renderTaskTable);

$("allTasks").addEventListener("change", () => {
  if ($("allTasks").checked) state.selectedTasks.clear();
  $("suite").value = "";
  renderTaskList();
  updateSelectionSummary();
});

$("clearTasks").addEventListener("click", () => {
  $("allTasks").checked = false;
  $("taskFilter").value = "";
  state.selectedTasks.clear();
  renderTaskList();
  updateSelectionSummary();
});

$("expandTree").addEventListener("click", (event) => {
  const tree = $("taskTree");
  const collapsing = event.currentTarget.dataset.collapsed !== "true";
  tree.querySelectorAll(".tree-children").forEach((children) => {
    children.hidden = collapsing;
  });
  tree.querySelectorAll(".tree-toggle").forEach((toggle) => {
    toggle.textContent = collapsing ? "›" : "⌄";
  });
  event.currentTarget.dataset.collapsed = String(collapsing);
  event.currentTarget.textContent = collapsing ? "展开全部" : "折叠全部";
});

$("taskTree").addEventListener("click", (event) => {
  const toggle = event.target.closest(".tree-toggle");
  if (!toggle) return;
  const node = toggle.closest(".tree-node");
  const children = node.querySelector(":scope > .tree-children");
  if (!children) return;
  children.hidden = !children.hidden;
  toggle.textContent = children.hidden ? "›" : "⌄";
});

$("taskTree").addEventListener("change", (event) => {
  const checkbox = event.target;
  $("allTasks").checked = false;

  if (checkbox.dataset.treeKind === "suite") {
    state.tasks.filter((task) => (task.suite || "未分类") === checkbox.dataset.suite)
      .forEach((task) => checkbox.checked
        ? state.selectedTasks.add(task.id)
        : state.selectedTasks.delete(task.id));
  } else if (checkbox.dataset.treeKind === "dimension") {
    state.tasks.filter((task) =>
      (task.suite || "未分类") === checkbox.dataset.suite &&
      (task.dimension || "其他维度") === checkbox.dataset.dimension)
      .forEach((task) => checkbox.checked
        ? state.selectedTasks.add(task.id)
        : state.selectedTasks.delete(task.id));
  } else if (checkbox.dataset.task) {
    if (checkbox.checked) state.selectedTasks.add(checkbox.dataset.task);
    else state.selectedTasks.delete(checkbox.dataset.task);
  }
  renderTaskList();
  updateSelectionSummary();
});

$("difficultyChips").addEventListener("click", (event) => {
  const button = event.target.closest("[data-difficulty]");
  if (!button) return;
  state.difficulty = button.dataset.difficulty;
  renderDifficultyChips();
  renderTaskTable();
});

$("agentList").addEventListener("click", (event) => {
  const button = event.target.closest("[data-agent]");
  if (!button || button.disabled) return;
  const name = button.dataset.agent;
  if (state.selectedAgents.has(name)) state.selectedAgents.delete(name);
  else state.selectedAgents.add(name);
  renderAgentChips();
  updateSelectionSummary();
});

$("startRun").addEventListener("click", startRun);
$("suite").addEventListener("change", updateSelectionSummary);
$("runs").addEventListener("input", updateSelectionSummary);
$("jobs").addEventListener("input", updateSelectionSummary);

$("runSets").addEventListener("click", (event) => {
  const button = event.target.closest(".open-run-report");
  if (!button) return;
  window.open(`/api/report/${encodeURIComponent(button.dataset.runSet)}`, "_blank", "noopener");
});

/* ===== 初始化 ===== */
applyTheme(document.documentElement.dataset.theme || "system", false);
showView(location.hash.replace(/^#/, "") || "run");
window.addEventListener("hashchange", () => {
  showView(location.hash.replace(/^#/, "") || "run");
});
const footHost = $("footHost");
if (footHost) footHost.textContent = location.origin;

loadStatus().catch((error) => {
  $("statusHealth").classList.add("offline");
  $("statusHealth").querySelector(".text").textContent = "服务异常";
  showToast(error.message);
});
