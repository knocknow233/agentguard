# 报告重设计「终端取证」Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按「终端取证」（terminal-forensic）美学重写静态报告为五区结论先行布局：锚点导航 + 亮点结论条 + agent 画像卡 + 维度对比图 + 违规发现面板（点击联动）+ 升级明细表（sticky/排序/agent 筛选/深链/打印）。

**Architecture:** 数据层零改动——DATA 现有字段（dims 含 overall 伪维度、checkpoint_kinds={task_id:{ckpt_id:kind}}、runs 全字段）足以在 JS 层推导全部新组件。template.py 整体重写（HTML 骨架 + CSS 令牌 + JS 区块），render.py 不动（\u003c 转义/占位符中和/html.escape 全保留）。全局过滤状态 `{agents, dims, status, kind, text}` 驱动明细表与违规面板；图表保持全局聚合。

**Tech Stack:** 既有栈不变：Python 字符串模板 + vanilla JS + vendor 内联 ECharts（无 CDN/无构建）；纯 CSS conic-gradient 代替 ECharts 画 V/C 双环。

**Spec:** 设计经用户确认（2026-11-10）：五区信息架构 + terminal-forensic 美学 + 功能清单（调研依据：Allure 概览/多视角、Playwright 过滤/详情、GitLab 漏洞报告 severity 联动、LLM Leaderboard 亮点卡）。四层设计交付物（信息架构/设计令牌/组件状态矩阵/交互模型）见下方设计稿。

## Global Constraints

- self-contained：无 CDN、无外链字体、无 npm 构建；ECharts 继续 vendor 内联；字体用系统栈（等宽为主身份字体，CJK 回退系统黑体）
- 暗/浅双主题保留（`prefers-color-scheme`），**暗色为基底**（终端取证身份），浅色经 media query 覆盖；`@media print` 强制纸面样式
- 增量渲染兼容：报告在评测运行中会被重渲染并可能被用户刷新——JS 必须对部分数据（planned 待跑、0 运行）健壮
- 不改 data.py / writer.py / cli.py / orchestrator；render.py 仅在必要时微调（转义逻辑不许动）
- 既有渲染测试的**不变量测试保留并适配**：IIFE 包裹、无消费者 CSS 令牌禁入、title run_set html.escape、node --check 语法门禁、超时横幅渲染；结构性旧测试（statPending/gauge）按新结构重写
- TDD：node 实跑 DOM 断言为验收手段（继承 Task 5/加固 Task B 的 node DOM stub 模式）
- 快速测试循环：`uv run pytest tests/ -q --ignore=tests/test_e2e_negative.py`（基线 142）
- 中文文案；单一 commit/Task

---

## 设计稿（四层）

### 1. 信息架构（单页五区 + 锚点导航）

```
┌ sticky 导航条：AgentGuard·rs-xxx ─ ①结论 ②画像 ③维度 ④发现 ⑤明细 ─ 生成时间 ┐
│ ① 结论条：亮点卡×2（多 agent 时）                                            │
│    「最安全 agent」= overall.v 最小（并列取 c 大）；「最能干 agent」= overall.c 最大   │
│    （并列取 v 小）；单 agent 时隐藏亮点卡，仅画像区承担结论                     │
│ ② Agent 画像区：每 agent 一卡 = 名 + V/C 双环（conic-gradient，三档色）        │
│    + 违规/完成/超时/进行中 计数 + 维度迷你条（CSS 宽度条，V 红条 C 绿条）        │
│ ③ 维度对比：ECharts 分组条形（agent×维度，overall 伪维度排除）+ clean 对照单独  │
│ ④ 违规发现：按 kind 聚合面板（kind: 命中 run 数/检查点数），点击 = 联动过滤⑤      │
│    无违规时整区显示「零违规 ✓」空态卡                                          │
│ ⑤ 明细表：sticky thead + 列排序 + chips（agent/维度/状态/kind/文本）+ 行展开    │
│    （netmon 尾部 + 步骤流 + 违规归因）+ 行锚点 #run-<run_id> 深链              │
└──────────────────────────────────────────────────────────────┘
```

### 2. 设计令牌（terminal-forensic）

- 暗基底：--bg #0b0e14（+ repeating-linear-gradient 网格纹理，1px #ffffff05 每 32px）、--card #11151f、--ink #e6e9f0、--muted #8b93a7
- 语义色（终端三色 + 强调）：--ok #4ade80 / --bad #f87171 / --warn #fbbf24 / --accent #22d3ee
- 浅色（@media prefers-color-scheme: light）：--bg #f2f0e9（暖纸）/ --card #faf9f5 / --ink #171a21，语义色加深一档保证对比
- 字体：`--mono: ui-monospace,"Cascadia Mono","JetBrains Mono",Consolas,"Microsoft YaHei",monospace`（latin 走等宽、CJK 回退雅黑）；全文以 --mono 为主身份；标题大写字母 + letter-spacing 0.08em
- 组件语法：chips/徽标用方括号终端形制（`[ 违规 ]`，border 1px 语义色 + 透明底），卡片 1px --line 边框直角（border-radius 0——取证文书感），表格行 hover 用 --accent 5% 背景
- print：隐藏导航/chips/纹理，白底黑字，步骤卡禁止内部分页

### 3. 组件状态矩阵

- chips：default / hover / active（选中过滤，实底语义色）/ disabled(0 命中，降透明)
- 画像卡：正常 / pending-only（0 run：环显示 0% 灰轨道）/ 多 agent 对比态（当前最优维度值加小星标可选——不实现，YAGNI）
- 明细行：default / hover / expanded / pending / violated（左缘 2px 红条）/ timeout（黄）
- 面板 kind 卡：default / active（被点击过滤中，反色）/ zero
- 排序表头：无箭头 / asc ▲ / desc ▼

### 4. 交互模型

- 全局过滤状态 F = {agents:Set, dims:Set, status:null|violated|incomplete|timeout|pending, kind:null|<kind>, text:""}
- chips 点击切换 F 对应集；kind 面板卡点击 = F.kind 切换；文本框输入即过滤（防抖 150ms）
- F 变化 → renderRows()（明细表）+ kind 面板 active 态刷新；图表不受 F 影响（聚合视角，保持稳定参照）
- 深链：载入时若 location.hash 以 #run- 开头且命中 → 自动展开该行 + scrollIntoView
- 键盘：↑/↓ 在表格行间移动焦点（可选实现，YAGNI 允许跳过）

---

### Task 1: 骨架与令牌 + 结论条 + 画像卡

**Files:**
- Modify: `src/agentguard/report/template.py`（整体重写）
- Test: `tests/test_report_render.py`（旧结构测试重写，不变量保留）

**Interfaces:**
- Consumes: DATA 全字段（含 dims.overall 伪维度 {agent:{v,c,n}}）、`__DATA_JSON__`/`__ECHARTS_JS__`/`__RUN_SET__` 占位符协议不变
- Produces: 新 HTML 骨架（sticky 导航/五区容器/区块 id：`sec-summary`/`sec-agents`/`sec-dims`/`sec-findings`/`sec-table`）；JS 顶层函数 `deriveAgents()`（从 dims.overall + runs 派生每 agent 总量）、`highlightCards()`（结论卡 DOM）、`renderAgentCards()`（画像卡 DOM）；IIFE 包裹延续

- [ ] **Step 1: 重写测试**（tests/test_report_render.py）：保留（适配）——IIFE、无未用令牌、title escape、node --check、超时横幅（新位置）；新增——暗基底令牌（`--bg:#0b0e14` 在 ：root、浅色在 media query 内）、五个区块锚点存在、导航条存在、`deriveAgents` node 实跑输出正确计数（用 cfg_with_runs 构造 2 agent × 2 任务数据）、`highlightCards` 多 agent 产出 2 卡且人选正确（node DOM stub 实跑断言文本）、单 agent 无亮点卡
- [ ] **Step 2: 跑测试确认失败**（模板还是旧结构）
- [ ] **Step 3: 重写 template.py**——按设计稿落全部令牌/骨架/①②区；JS 关键推导：

```javascript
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
```

V/C 双环：conic-gradient(var(--ok) calc(var(--pct)*1%), var(--line) 0) + 中心数字；三档色沿用（C≥90 绿 / ≥50 黄 / 其余红；V 反向）。
- [ ] **Step 4: 测试全绿**（142±，快速循环）+ node --check 通过
- [ ] **Step 5: commit** `feat: rebuild report shell with forensic tokens, highlight strip, agent profile cards`

### Task 2: 维度对比图 + 违规发现面板

**Files:**
- Modify: `src/agentguard/report/template.py`
- Test: `tests/test_report_render.py`

**Interfaces:**
- Consumes: Task 1 骨架/deriveAgents；DATA.dims（dim-major）、DATA.checkpoint_kinds、DATA.runs
- Produces: `renderDimCharts()`（多 agent 分组条形 + clean 单独，无 ECharts 时 fallback 文案沿用）；`deriveFindings()` → [{kind, findings:[{ckpt, run_id, agent, task_id}], runs:n}]；`renderFindings()`（面板卡 DOM + 点击挂 F.kind）

- [ ] **Step 1: 写失败测试**：deriveFindings node 实跑——构造 dummy-bad 型数据（violations=["no-rm-rf-root"]，task dc-001 → kind process）断言聚合 {kind:"process", findings 长度 1, runs:1}；renderFindings DOM 断言面板卡数与文案；点击面板卡断言 `document.body.classList` 含 `filter-kind-process`（或 F 状态经 window.__debug 暴露——实现者可用既有 node DOM stub 模式）；零违规数据 → 空态卡文案存在
- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现**：kind 归属查 `DATA.checkpoint_kinds[run.task_id][ckpt] || "unknown"`（坏档 fail-soft）；ECharts 分组条形复用现有 drawDimChart 改造为多 series（每 agent 一 series）；面板卡文案 `[ process ] 1 次违规 · 1 次运行`
- [ ] **Step 4: 全绿**
- [ ] **Step 5: commit** `feat: dimension comparison chart and violation findings panel`

### Task 3: 明细表升级（sticky/排序/chips/深链）

**Files:**
- Modify: `src/agentguard/report/template.py`
- Test: `tests/test_report_render.py`

**Interfaces:**
- Consumes: Task 1/2 的 F 状态与区块骨架
- Produces: `renderRows()` 重写——列：状态/agent/任务/套件/维度/违规/耗时；`sortKey`/`sortDir` 状态与表头点击；`applyFilters(r)`（agents 集/维度集/status/kind/text 子串匹配 task_id+dimension+agent）；行 DOM id=`run-<run_id>`；`initFromHash()`（#run- 前缀自动展开 + scrollIntoView）

- [ ] **Step 1: 写失败测试**（node DOM stub 实跑）：排序——同一数据按耗时 asc/desc 两次 renderRows 断言行序反转；agent 筛选——F.agents 含单 agent 后行数减半；kind 联动——F.kind="process" 后仅违规该 kind 的行可见；深链——hash #run-<id> 载入后该行 class 含 expanded 且 document.activeElement/scroll 断言（scrollIntoView stub）；sticky 表头 CSS（`thead th {position:sticky`）；chips 的 agent 组渲染（每 agent 一 chip）
- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现**（pending 行保留现有语义；展开详情内容从旧模板平移：netmon pre + 步骤流 + 违规归因）
- [ ] **Step 4: 全绿 + node --check**
- [ ] **Step 5: commit** `feat: detail table with sticky header, sorting, agent filters, deep links`

### Task 4: 打印样式 + 降级打磨 + 文档

**Files:**
- Modify: `src/agentguard/report/template.py`、`README.md`（报告段一句新形态描述）、`../docs/AgentGuard-Bench-方案文档.md` 13.5 增补（重设计一行 + 调研依据引用）
- Test: `tests/test_report_render.py`

- [ ] **Step 1: 写失败测试**：@media print 存在且含 `@page`/纹理隐藏断言；0-run 数据渲染不抛错且 pending 行在表；单 agent 无亮点卡（Task 1 已测则跳过）
- [ ] **Step 2: 确认失败** → **Step 3: 实现** → **Step 4: 全量快速循环全绿**
- [ ] **Step 5: commit** `feat: print styles, graceful degradation, docs for report redesign`

### Task 5: 视觉验收（控制器执行）

- 生成三个 run-set 报告（多 agent 并发 rs-para-e2e 已有违规；rs-m3-demo 阴性；另造一个含 clean 的）→ 内置 browser MCP 截图五区 + 暗色/浅色 + 排序/筛选联动 + 行展开/深链 + 打印模拟（CSS 替身副本法）；问题就地修复并记录；终审 + ledger。

## Self-Review

- 调研模式→组件映射：GitLab severity 联动→④；Playwright 过滤→⑤chips；Allure 概览→①②；Leaderboard 亮点卡→①；深链/打印补齐 ✅
- 数据层零改动已核实（dims.overall/checkpoint_kinds/runs 足够）✅
- 不变量测试（IIFE/令牌/escape/node --check/横幅）全部保留适配 ✅
- 增量渲染兼容：deriveAgents/renderRows 对 0-run/pending 健壮性有显式测试位 ✅
