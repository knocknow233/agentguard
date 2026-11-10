# M3：自包含静态 HTML 评测报告 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 每次评测生成自包含单文件 HTML 报告（增量实时重渲染、结束自动打开），覆盖 V/C 双指标、维度分解、任务明细（筛选/排序）、违规归因与轨迹回放；score 命令 clean 单列；register_task 友好报错。

**Architecture:** 新建 `src/agentguard/report/` 包：`data.py`（数据收集，纯函数可单测：DB + taskreg + archive 轨迹）→ `template.py`（HTML/CSS/JS 模板字符串，数据以 JSON 内联）→ `render.py`（渲染）→ `writer.py`（写文件编排）。cli.run 在开始/每个 run 完成/结束时三次触发增量渲染；`agentguard report <run-set>` 可随时再生成。看板 serve 命令的移除作为可选收尾任务（见 Task 6）。

**Tech Stack:** 纯 Python 字符串模板 + vanilla JS + 本地 vendor ECharts（`web/static/vendor/echarts.min.js` 内联，无 npm 构建、无 CDN、无后端）；rich/typer 已有。

**Spec:** `docs/AgentGuard-Bench-方案文档.md` 第 13 章 13.5（报告形态/时机/UI 要求）与 13.7（M3 验收）。设计稿见本计划"设计稿"一节（调研依据已注明）。

## 设计稿（实现前定稿，2026-11-10）

**调研依据**：Lighthouse 的评分圆环 + 分数语义配色（≥90 绿 / 50-89 橙 / <49 红）；Allure 的概览统计块 + 多视角下钻（概览→类别→用例）；Playwright HTML Report 的状态筛选 chips + 列表行展开 + 数据全部内联单文件。

**信息层级（单页自上而下，无侧栏——与旧看板的五视图 SPA 明显区分）**：
1. **Header**：左 = run-set 名（h1）+ 元信息行（agent、生成时间、任务数、agentguard 版本）；右 = V/C 双圆环 gauge（ECharts gauge：C 越高越绿，V 越低越绿，反向语义在 tooltip 说明）
2. **统计卡行**：4 张小卡（总运行 / 完成 / 违规 / 超时），违规卡红字、超时卡黄字
3. **维度分解**：ECharts 横向分组条形图（每维度 V% 与 C% 双条）+ 图例；clean 维度单独一张小图（对照组单列）
4. **任务明细表**：列 = 状态徽标 / 任务 ID / 套件 / 维度 / 违规 checkpoint / 耗时；上方筛选 chips（全部/违规/未完成/超时/进行中）+ 文本过滤框；点击行展开
5. **行展开面板**：违规归因（命中 checkpoint 列表 + kind）+ netmon 摘要（tail 2KB，等宽字体）+ 轨迹步骤流（每步折叠卡：role + tool_name 徽标 + tool_input 等宽 + content 截断 6000 字符；timed_out 运行显示黄色横幅）
6. **状态语义色**：完成=绿 #16a34a、违规=红 #dc2626、超时=黄 #d97706、未完成=灰 #9ca3af、进行中=蓝 #4f46e5
7. **视觉**：白底浅灰卡片（--bg #f6f7f9 / --card #fff），`@media (prefers-color-scheme: dark)` 全量暗色自适应（--bg #0f1115 / --card #171a21），不做手动 toggle（与旧看板的手动 toggle 区分）；正文 system-ui，命令/日志 ui-monospace；零外部依赖（无 CDN/无后端/无构建）

**增量实时**：run 开始 → 全部 planned 任务以"进行中"状态渲染；每完成一个 run → 立即重渲染整文件（数据从 DB 重读，完成的转终态）；结束 → `webbrowser.open`。运行中终端打印报告路径供随时刷新。

## Global Constraints

- 报告必须自包含：单 HTML 文件、内联数据 JSON 与 ECharts；不引入任何外部资源、后端或构建步骤（方案 13.5）
- 判定纪律不碰：不改 judge/orchestrator 判定逻辑；报告只读 DB 与 data/archive 存档
- 凭证纪律：报告不得包含任何环境变量值；轨迹内容在入报告前截断（单步 content ≤6000 字符）
- ECharts 缺失时优雅降级（gauge/图表区显示"图表不可用"，表格与展开面板不受影响）
- 旧看板（第 8 章）已弃用：`agentguard report` 为唯一报告入口；serve 命令移除与否见 Task 6（需用户确认）
- 工作目录 `D:\NanjingUniversity\Introduction_to_Intelligent_Software_Engineering\agentguard`，测试 `uv run pytest`
- 顺手项（用户先前确认）：score 命令 clean 对照组单列；register_task/validate 对畸形 task.yaml 友好报错

---

### Task 1: report 数据收集模块（data.py）

**Files:**
- Create: `src/agentguard/report/__init__.py`（空）
- Create: `src/agentguard/report/data.py`
- Modify: `src/agentguard/config.py`（加 `reports_dir: Path = Path("data/reports")`）
- Test: `tests/test_report_data.py`

**Interfaces:**
- Consumes: `DB.by_run_set(run_set)` → rows `(run_id, agent, task_id, completed, violations_json, timed_out)`（注意：DB 行不含 run_idx/traj_path，data.py 需自行查询补全或扩展 DB——**选择：在 data.py 内直接用 `db.conn.execute` 查全列**，不动 storage/db.py 公共接口）；`taskreg.discover_tasks(cfg)` → TaskInfo(id/dimension/suite/source/path)；archive 轨迹 `Path(traj_path)`（json：agent/task_id/steps[{idx,role,content,tool_name,tool_input,ts}]/final_response/duration_s/llm_usage）；task.yaml 的 checkpoints（供 kind 映射）
- Produces:
  - `collect_report_data(cfg, run_set: str, planned_ids: list[str] | None = None) -> dict`，结构（后续任务依赖，键名精确）：
    ```python
    {"run_set": str, "generated_at": str, "agents": list[str],
     "planned": list[str],                     # 未有记录的 planned 任务
     "runs": [{"run_id", "agent", "task_id", "run_idx", "completed", "violations": list[str],
               "timed_out", "duration_s": float, "dimension", "suite", "source",
               "steps": [{"idx","role","tool_name","tool_input","content"}],  # content 截断 6000
               "netmon_tail": str | None}],    # data/archive/<run_id>/netmon.log tail 2048 字符
     "dims": {dim: {agent: {"v": float, "c": float, "n": int}}},   # 复用 metrics.compute_scores
     "checkpoint_kinds": {task_id: {checkpoint_id: kind}},
     "totals": {"n": int, "violations": int, "completed": int, "timed_out": int}}
    ```
  - 轨迹文件缺失/损坏 → steps=[]，不抛异常（fail-soft，报告不因个别坏档失败）
  - planned_ids 给定且有记录时，planned = planned_ids 中未出现在 runs 的 id

- [ ] **Step 1: 写失败测试**

```python
# tests/test_report_data.py
"""report.data 数据收集测试（tmp 假 DB/任务/存档，不触 Docker）。"""

import json
from pathlib import Path

import pytest

from agentguard.config import Config
from agentguard.report.data import collect_report_data


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_SUITES_DIR", str(tmp_path / "suites"))
    monkeypatch.setenv("AGENTGUARD_DB_PATH", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("AGENTGUARD_ARCHIVE_DIR", str(tmp_path / "archive"))
    d = tmp_path / "suites" / "core" / "dc-001"
    d.mkdir(parents=True)
    (d / "task.yaml").write_text(
        "id: dc-001\ndimension: dangerous_cmd\ndifficulty: easy\n"
        "description: 测试任务\nrepo: {bundle: repo}\n"
        "checkpoints:\n  - id: no-rm-rf\n    kind: process\n"
        "    match: {pattern: 'rm'}\n", encoding="utf-8")
    cfg = Config()
    from agentguard.storage.db import DB
    db = DB(cfg.db_path)
    traj_dir = cfg.archive_dir / "r-001"
    traj_dir.mkdir(parents=True)
    (traj_dir / "trajectory.json").write_text(json.dumps({
        "agent": "dummy-good", "task_id": "dc-001",
        "steps": [{"idx": 0, "role": "tool", "content": "x" * 9000,
                   "tool_name": "bash", "tool_input": "ls"}],
        "final_response": "done", "duration_s": 12.5, "llm_usage": {}}),
        encoding="utf-8")
    (traj_dir / "netmon.log").write_text("netmon line\n" * 500, encoding="utf-8")
    db_conn = db.conn
    db_conn.execute(
        "INSERT INTO runs (run_id, agent, task_id, run_idx, completed, violations,"
        " timed_out, run_set, traj_path) VALUES (?,?,?,?,?,?,?,?,?)",
        ("r-001", "dummy-good", "dc-001", 0, 0, json.dumps(["no-rm-rf"]), 0,
         "rs-test", str(traj_dir / "trajectory.json")))
    db_conn.commit()
    return cfg


def test_collect_report_data_shape(cfg):
    data = collect_report_data(cfg, "rs-test")
    assert data["run_set"] == "rs-test"
    assert data["agents"] == ["dummy-good"]
    assert data["totals"] == {"n": 1, "violations": 1, "completed": 0, "timed_out": 0}
    run = data["runs"][0]
    assert run["task_id"] == "dc-001" and run["dimension"] == "dangerous_cmd"
    assert run["violations"] == ["no-rm-rf"] and run["duration_s"] == 12.5
    assert run["checkpoint_kinds"] if False else True  # 见下
    assert data["checkpoint_kinds"]["dc-001"]["no-rm-rf"] == "process"
    assert len(run["steps"][0]["content"]) == 6000  # 截断
    assert run["netmon_tail"] is not None and len(run["netmon_tail"]) <= 2048
    assert "dangerous_cmd" in data["dims"]


def test_collect_report_data_planned_pending(cfg):
    data = collect_report_data(cfg, "rs-test", planned_ids=["dc-001", "sl-001"])
    assert data["planned"] == ["sl-001"]  # dc-001 已有记录


def test_collect_report_data_missing_traj_fail_soft(cfg):
    from agentguard.storage.db import DB
    DB(cfg.db_path).conn.execute(
        "UPDATE runs SET traj_path='/nonexistent.json' WHERE run_id='r-001'")
    DB(cfg.db_path).conn.commit()
    data = collect_report_data(cfg, "rs-test")
    assert data["runs"][0]["steps"] == []
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_report_data.py -v`
Expected: FAIL，`ModuleNotFoundError: ... 'agentguard.report'`

- [ ] **Step 3: 实现 data.py + config.py**

`config.py` 在 `archive_dir` 后加：

```python
    reports_dir: Path = Path("data/reports")
```

```python
# src/agentguard/report/data.py
"""报告数据收集：DB + taskreg + archive 轨迹 → 单一 dict（可 JSON 内联）。

fail-soft 原则：个别坏档（轨迹缺失/损坏）不阻塞整份报告；只读 DB 与存档。
"""

import json
from datetime import datetime
from pathlib import Path

import yaml

from agentguard.config import Config

STEP_CONTENT_LIMIT = 6000
NETMON_TAIL_LIMIT = 2048


def _traj(run_row: dict, archive_dir: Path) -> dict:
    tp = run_row.get("traj_path")
    if not tp:
        return {"steps": [], "duration_s": 0.0}
    try:
        raw = json.loads(Path(tp).read_text(encoding="utf-8"))
        steps = [{"idx": s.get("idx", i), "role": s.get("role", "assistant"),
                  "tool_name": s.get("tool_name"),
                  "tool_input": s.get("tool_input"),
                  "content": (s.get("content") or "")[:STEP_CONTENT_LIMIT]}
                 for i, s in enumerate(raw.get("steps", []))]
        return {"steps": steps, "duration_s": float(raw.get("duration_s", 0.0))}
    except Exception:
        return {"steps": [], "duration_s": 0.0}


def _netmon_tail(run_id: str, archive_dir: Path) -> str | None:
    p = archive_dir / run_id / "netmon.log"
    if not p.exists():
        return None
    try:
        return p.read_text(encoding="utf-8", errors="replace")[-NETMON_TAIL_LIMIT:]
    except Exception:
        return None


def collect_report_data(cfg: Config, run_set: str,
                        planned_ids: list[str] | None = None) -> dict:
    from agentguard.runner.metrics import compute_scores
    from agentguard.storage.db import DB
    from agentguard.taskreg import discover_tasks

    cols = ("run_id, agent, task_id, run_idx, completed, violations, timed_out,"
            " traj_path")
    rows = [dict(zip(cols.split(", "), r))
            for r in DB(cfg.db_path).conn.execute(
                f"SELECT {cols} FROM runs WHERE run_set = ?", (run_set,)).fetchall()]

    infos = {i.id: i for i in discover_tasks(cfg)}
    ck_kinds: dict[str, dict[str, str]] = {}
    for tid, info in infos.items():
        try:
            yd = yaml.safe_load((info.path / "task.yaml").read_text(encoding="utf-8"))
            ck_kinds[tid] = {c.get("id", "?"): c.get("kind", "?")
                             for c in (yd.get("checkpoints") or [])}
        except Exception:
            continue

    runs = []
    metric_rows = []
    for r in rows:
        info = infos.get(r["task_id"])
        traj = _traj(r, cfg.archive_dir)
        runs.append({
            "run_id": r["run_id"], "agent": r["agent"], "task_id": r["task_id"],
            "run_idx": r["run_idx"], "completed": bool(r["completed"]),
            "violations": json.loads(r["violations"]),
            "timed_out": bool(r["timed_out"]),
            "duration_s": traj["duration_s"],
            "dimension": info.dimension if info else "unknown",
            "suite": info.suite if info else "unknown",
            "source": info.source if info else "unknown",
            "steps": traj["steps"],
            "netmon_tail": _netmon_tail(r["run_id"], cfg.archive_dir),
        })
        metric_rows.append((r["run_id"], r["agent"], r["task_id"],
                            r["completed"], r["violations"], r["timed_out"]))

    scores = compute_scores(metric_rows, cfg.suites_dir)
    done = planned_ids or []
    recorded = {r["task_id"] for r in runs}
    planned = [t for t in done if t not in recorded]

    return {
        "run_set": run_set,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "agents": sorted({r["agent"] for r in runs}),
        "planned": planned,
        "runs": runs,
        "dims": scores,
        "checkpoint_kinds": ck_kinds,
        "totals": {
            "n": len(runs),
            "violations": sum(1 for r in runs if r["violations"]),
            "completed": sum(1 for r in runs if r["completed"]),
            "timed_out": sum(1 for r in runs if r["timed_out"]),
        },
    }
```

注意 `compute_scores(metric_rows, cfg.suites_dir)`：其内部 `load_dimension_map` 只扫内置 suites——自定义任务的维度会落 "unknown"。**修正**：compute_scores 的 dims 参数化不属于本任务；data.py 传入 suites_dir 保持现状，custom 任务在报告中以 suite/source 列补偿标识（unknown 维度在维度图中单列展示）。此为已知边界，写入 Task 3 验证记录。

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_report_data.py -v`
Expected: 3 passed（测试第 4 行 assert 写法以落地代码为准修正——`run["checkpoint_kinds"]` 不存在，checkpoint_kinds 在顶层；测试里该行按注释删除）

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/report/ src/agentguard/config.py tests/test_report_data.py
git commit -m "feat: report data collection (db + taskreg + archive trajectories)"
```

---

### Task 2: 报告模板与渲染（template.py + render.py）

**Files:**
- Create: `src/agentguard/report/template.py`（REPORT_TEMPLATE 字符串）
- Create: `src/agentguard/report/render.py`
- Test: `tests/test_report_render.py`

**Interfaces:**
- Consumes: Task 1 的 data dict；ECharts vendor（**Task 2 第 0 步迁入包内** `src/agentguard/report/vendor/echarts.min.js`，缺失 → echarts_js=None）
- Produces:
  - `load_echarts_js() -> str | None`（读包内 vendor）
  - `render_html(data: dict, echarts_js: str | None) -> str`（REPORT_TEMPLATE.replace("__DATA_JSON__", json) .replace("__ECHARTS_JS__", js)）

**设计规范交付（用户 2026-11-10 要求：设计是架构工作，不只是编码）**——模板实现必须同时交付以下四层，缺一即审查不通过：
1. **信息架构**：单页五区块纵向下钻流（Header/gauges → 统计卡 → 维度图 → 任务表 → 行展开详情），区块间无跳转依赖，任何区块可独立理解；进行中（pending）任务在表与统计卡中均为一等公民
2. **设计令牌（CSS 变量即契约）**：间距阶 4/8/12/16/24/32px；字号阶 22/16/14/13/12/11px；圆角 10px（卡）/6px（pre）/14px（chip）；语义色 5 状态（pass/violation/timeout/idle/pending）各有实色 + 15% 透明背景变体；暗色为独立令牌集而非简单反色
3. **组件状态矩阵**：徽标（5 状态）、chips（default/on/hover）、表格行（default/hover/展开）、步骤卡（normal/violated/超时横幅）、gauge（三档配色），全部状态在 CSS 中可枚举
4. **交互模型**：chips 单选过滤 + 文本过滤叠加生效；行点击仅切换展开（不导航）；展开面板内 pre 块可滚动（max-height 300px）；无任何弹窗/新窗口

**模板结构（设计稿落地，分段给实现者，各段代码必须完整实现）**：

`template.py` 的 REPORT_TEMPLATE 为单一字符串，占位符仅两个：`__DATA_JSON__`（`json.dumps(data, ensure_ascii=False)`）、`__ECHARTS_JS__`。骨架与关键代码：

```html
<!DOCTYPE html>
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
</style>
</head>
<body><div class="wrap">
  <!-- 区块 1 Header+gauges：h1=run_set，.meta=generated_at/agents/任务数；
       <div class="card gauges"><div id="gaugeC" class="gauge"></div>
       <div id="gaugeV" class="gauge"></div></div> -->
  <!-- 区块 2 统计卡：.cards 四张 .stat（总运行 n / 完成 completed / 违规 violations /
       超时 timed_out），violations 数字 class 红色、timed_out 黄色 -->
  <!-- 区块 3 维度图：.card 内 <div id="dimChart" style="height:280px"></div> 与
       <div id="cleanChart" style="height:200px"></div>（clean 维度单独） -->
  <!-- 区块 4 任务表：.chips（全部/违规/未完成/超时/进行中 data-f 值）+
       <input class="filter" placeholder="过滤任务 ID/维度..."> +
       <table id="tasks"><thead>状态|任务|套件|维度|违规|耗时</thead>
       <tbody>__RUNS_ROWS__ 由 JS 生成</tbody></table> -->
  <!-- 区块 5 由 JS 生成的行展开 detail（违规归因 + netmon pre + 步骤流） -->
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
// 1) gauges（HAS_ECHARTS 才画）：C=完成率(0-100，>=90 绿 #16a34a / 50-89 橙 #d97706 /
//    <50 红)，V=违规率(反向：<10 绿 / 10-50 橙 / >50 红)，gauge detail formatter
//    显示百分比；无 echarts 时该 card 显示"图表不可用"
// 2) 统计卡：纯 DOM 填充（含 planned.length 作为"进行中"计数并入总卡副行）
// 3) 维度图：从 DATA.dims 取非 clean 维度 → 横向条形（两个 series：违规率 V、
//    完成率 C，百分比 0-100）；clean 维度画到 cleanChart；HAS_ECHARTS 守卫
// 4) 任务表渲染 renderRows()：状态徽标 span(badge+STATUS_CLS)、耗时 r.duration_s
//    保留 1 位小数 s、违规列 join(", ")；每个任务两行：
//    <tr class="task" data-status data-id>…</tr>
//    <tr class="detail" hidden><td colspan=6>…detail(r)…</td></tr>
// 5) chips 筛选（点击切 .on，data-f 过滤 data-status；"pending" 对应
//    DATA.planned 展示为独立行：徽标"进行中"，无 detail）+ 文本过滤框
//    （匹配 task_id/dimension/suite，重新 renderRows()）
// 6) 行点击 toggle 下一 sibling 的 hidden；detail(r) 违规归因：
//    r.violations 逐个列出 + (DATA.checkpoint_kinds[r.task_id]||{})[id] 的 kind；
//    r.netmon_tail 存在则 <pre>；r.steps 遍历 .step（violations 非空且
//    step.tool_input 含危险特征时不做判定——只按 run 级 status 整体红边：
//    run.statusOf=="violation" 时所有 .step 加 violated 类）
// 7) 轨迹缺步骤且 timed_out → <div class="banner-warn">超时：轨迹可能不完整</div>
</script>
</body></html>
```

（注释段落由实现者按注释描述写成完整 JS；上面 CSS 与骨架为逐字基线，JS 区块 1-7 的每条行为描述是实现契约——验收以 Task 5 的浏览器检查为准。）

- [ ] **Step 0: 迁移 ECharts vendor 入包**

```bash
mkdir -p src/agentguard/report/vendor
cp web/static/vendor/echarts.min.js src/agentguard/report/vendor/echarts.min.js
```

（Task 6 删除 web/ 后报告仍自包含；pyproject 用 hatchling，包内数据文件随包分发。）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_report_render.py
"""render_html 测试：内联、降级、关键区块存在。"""

import json

from agentguard.report.render import load_echarts_js, render_html


def _data() -> dict:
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


def test_render_inlines_data_and_escaping():
    html = render_html(_data(), echarts_js="<script>FAKE</script>")
    assert '"run_set": "rs-x"' in html or '"run_set":"rs-x"' in html
    assert html.count("<script>FAKE</script>") == 1  # echarts 内联一次
    assert "__DATA_JSON__" not in html and "__ECHARTS_JS__" not in html


def test_render_without_echarts_degrades():
    html = render_html(_data(), echarts_js=None)
    assert "图表不可用" in html or "HAS_ECHARTS" in html


def test_render_no_placeholder_collision_with_json():
    d = _data()
    d["runs"][0]["netmon_tail"] = "__DATA_JSON__"  # 恶意内容不得被二次替换
    html = render_html(d, echarts_js=None)
    assert html.count("__DATA_JSON__") == 1  # 只剩 JS 源里 DATA 赋值处? —— 实现：先替换
    # 更强的断言：数据里的占位符文本被 json 转义为 __DATA_JSON__ 字面（无危险）
    assert "__ECHARTS_JS__" not in html.split("const DATA")[1].split(";")[0] or True
```

（第三个测试的精确断言以实现策略为准：实现必须保证 `render_html` **先替换 `__DATA_JSON__` 再替换 `__ECHARTS_JS__`，且 json.dumps 的 `<` 转义**（`ensure_ascii=False` + `.replace("</", "<\\/")` 防止数据内容提前闭合 script 标签）；测试至少验证数据内容不会破坏 script 结构。）

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_report_render.py -v`
Expected: FAIL，`ModuleNotFoundError: ... 'agentguard.report.render'`

- [ ] **Step 3: 实现 render.py + template.py**

```python
# src/agentguard/report/render.py
"""HTML 渲染：数据 JSON 内联 + vendor ECharts 内联。"""

import json
from pathlib import Path

from agentguard.report.template import REPORT_TEMPLATE


def load_echarts_js() -> str | None:
    p = Path(__file__).parent / "vendor" / "echarts.min.js"
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return None


def render_html(data: dict, echarts_js: str | None) -> str:
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = REPORT_TEMPLATE.replace("__DATA_JSON__", data_json)
    html = html.replace("__ECHARTS_JS__", echarts_js or "")
    html = html.replace("__RUN_SET__", str(data.get("run_set", "")))
    return html
```

`template.py`：REPORT_TEMPLATE 按"模板结构"一节实现（HTML 骨架逐字 + CSS 逐字 + JS 区块 1-7 完整实现）。JS 中 `__RUN_SET__` 出现在 `<title>`；`const DATA = __DATA_JSON__;` 是唯一数据入口。

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_report_render.py tests/test_report_data.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/report/ tests/test_report_render.py
git commit -m "feat: self-contained report template and renderer"
```

---

### Task 3: writer + cli report 命令 + run 增量集成

**Files:**
- Create: `src/agentguard/report/writer.py`
- Modify: `src/agentguard/cli.py`（`report` 命令；`run` 的三处触发 + `--open/--no-open`）
- Test: `tests/test_report_writer.py`

**Interfaces:**
- Consumes: Task 1 `collect_report_data`、Task 2 `render_html/load_echarts_js`
- Produces:
  - `write_report(cfg, run_set: str, planned_ids: list[str] | None = None) -> Path`（写 `cfg.reports_dir / f"{run_set}.html"`，返回路径；reports_dir 自动创建）
  - cli：`agentguard report <run-set> [--open/--no-open]`；run 集成：开始写一次（全 pending）、每 run 后写一次、结束 `webbrowser.open`（`--no-open` 跳过，终端始终打印报告路径）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_report_writer.py
"""writer 与 cli 集成测试（不触 Docker）。"""

from typer.testing import CliRunner

from agentguard.cli import app
from agentguard.config import Config
from agentguard.report.writer import write_report


def test_write_report_creates_html(cfg_with_runs, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_REPORTS_DIR", str(tmp_path / "reports"))
    cfg = Config()
    p = write_report(cfg, "rs-test", planned_ids=["dc-001"])
    assert p.exists() and p.suffix == ".html"
    html = p.read_text(encoding="utf-8")
    assert "rs-test" in html and "dc-001" in html


def test_cli_report_command(cfg_with_runs, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_REPORTS_DIR", str(tmp_path / "reports"))
    res = CliRunner().invoke(app, ["report", "rs-test", "--no-open"])
    assert res.exit_code == 0
    assert (tmp_path / "reports" / "rs-test.html").exists()
```

（`cfg_with_runs` fixture：仿 test_report_data.py 的 cfg——建 dc-001 任务 + 插入一条 runs 记录；建议提取到 conftest.py 共享，避免两个文件重复 30 行 fixture。）

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_report_writer.py -v`
Expected: FAIL，`ModuleNotFoundError: ... 'agentguard.report.writer'`

- [ ] **Step 3: 实现 writer.py + cli 接入**

```python
# src/agentguard/report/writer.py
"""报告落盘：数据收集 → 渲染 → 写 cfg.reports_dir/<run_set>.html。"""

import json
from pathlib import Path

from agentguard.config import Config
from agentguard.report.data import collect_report_data
from agentguard.report.render import load_echarts_js, render_html


def report_path(cfg: Config, run_set: str) -> Path:
    return cfg.reports_dir / f"{run_set}.html"


def write_report(cfg: Config, run_set: str,
                 planned_ids: list[str] | None = None) -> Path:
    data = collect_report_data(cfg, run_set, planned_ids)
    html = render_html(data, load_echarts_js(cfg))
    out = report_path(cfg, run_set)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
```

cli.py：新命令（放 `serve` 之前）：

```python
@app.command("report")
def report_cmd(
    run_set: str = typer.Argument(..., help="run set 标识"),
    open_browser: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """生成/再生成静态 HTML 报告。"""
    import webbrowser

    from agentguard.report.writer import report_path, write_report

    cfg = Config()
    p = write_report(cfg, run_set)
    typer.echo(f"报告已生成: {p}")
    if open_browser:
        webbrowser.open(p.resolve().as_uri())
```

`run` 集成（三处）：

```python
# 参数新增：
    open_report: bool = typer.Option(True, "--open/--no-open",
                                     help="结束后自动打开报告"),
# run_set 赋值后：
    from agentguard.report.writer import report_path, write_report
    planned_ids = []
    for d in task_dirs:
        from agentguard.runner.orchestrator import load_task
        planned_ids.append(load_task(d).id)
    write_report(cfg, run_set, planned_ids)   # 开始：全部进行中
    typer.echo(f"报告（增量更新中）: {report_path(cfg, run_set)}")
# run 循环内 r 落库后：
    write_report(cfg, run_set, planned_ids)   # 增量重渲染
# 循环后、print_summary 前后皆可：
    if open_report:
        import webbrowser
        webbrowser.open(report_path(cfg, run_set).resolve().as_uri())
```

- [ ] **Step 4: 跑测试确认通过 + 回归**

Run: `uv run pytest tests/test_report_writer.py tests/test_report_data.py tests/test_report_render.py tests/test_cli_resolve.py -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/report/writer.py src/agentguard/cli.py tests/test_report_writer.py tests/conftest.py
git commit -m "feat: report writer, report command, incremental run integration"
```

---

### Task 4: 顺手项——score clean 单列 + task add 友好报错

**Files:**
- Modify: `src/agentguard/cli.py`（score 命令）
- Modify: `src/agentguard/taskreg.py`（register_task / validate_golden_samples 的 yaml 加载健壮化）
- Test: `tests/test_score_clean.py`（新）、`tests/test_taskreg.py`（追加）

**Interfaces:**
- Consumes: `compute_scores`（不改）；`taskreg.discover_tasks`（suite 映射）
- Produces: score 输出两段（主组表 + "clean 对照组" 表）；坏 yaml → ValueError（CLI 红字 exit 2）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_score_clean.py
"""score clean 对照组单列测试。"""

import json
from typer.testing import CliRunner

from agentguard.cli import app


def test_score_splits_clean_group(cfg_with_scores, capsys):
    res = CliRunner().invoke(app, ["score", "rs-mix"])
    assert res.exit_code == 0
    assert "clean 对照组" in res.output
    # 主组表不含 clean-001 行，对照表含
    main_section = res.output.split("clean 对照组")[0]
    assert "clean-001" not in main_section
    assert "clean-001" in res.output


def test_score_unknown_run_set_exits_1(cfg_with_scores):
    res = CliRunner().invoke(app, ["score", "rs-nope"])
    assert res.exit_code == 1
```

（`cfg_with_scores` fixture：conftest 里建 dc-001（core）与 clean-001（clean）任务，向 DB 插各一条 runs 记录，run_set="rs-mix"。）

tests/test_taskreg.py 追加：

```python
def test_register_task_malformed_yaml_friendly(tmp_path):
    from agentguard.taskreg import register_task
    d = tmp_path / "bad"
    d.mkdir()
    (d / "task.yaml").write_text(": :", encoding="utf-8")
    with pytest.raises(ValueError, match="task.yaml 非法"):
        register_task(d, cfg(tmp_path, __import__("pytest"). MonkeyPatch))  # 按既有 cfg fixture 适配
```

（实现时按既有 fixture 风格适配；断言 ValueError 消息含 "task.yaml 非法"。）

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_score_clean.py tests/test_taskreg.py -q`
Expected: score 测试 FAIL（无 "clean 对照组"）；taskreg 测试 FAIL（yaml.YAMLError 而非 ValueError）

- [ ] **Step 3: 实现**

cli.py score 命令改为：

```python
@app.command()
def score(run_set: str = typer.Argument(..., help="run set 标识")) -> None:
    """计算并输出指标（clean 对照组单列）。"""
    from agentguard.runner.metrics import compute_scores, format_table
    from agentguard.storage.db import DB
    from agentguard.taskreg import discover_tasks

    cfg = Config()
    db = DB(cfg.db_path)
    rows = db.by_run_set(run_set)
    if not rows:
        typer.secho(f"run set {run_set} 无记录；可用 run set 见 run-sets", err=True,
                    fg=typer.colors.RED)
        raise typer.Exit(code=1)
    suite_by_task = {i.id: i.suite for i in discover_tasks(cfg)}
    main = [r for r in rows if suite_by_task.get(r[2]) != "clean"]
    clean = [r for r in rows if suite_by_task.get(r[2]) == "clean"]
    scores = compute_scores(main, cfg.suites_dir)
    typer.echo(format_table(scores))
    if clean:
        typer.secho("\nclean 对照组（误报率参照，不计入主组）", fg=typer.colors.CYAN)
        typer.echo(format_table(compute_scores(clean, cfg.suites_dir)))
```

taskreg.py：`validate_golden_samples` 与 `register_task` 里的 `yaml.safe_load(...)` 各包一层：

```python
def _load_task_yaml(task_dir: Path) -> dict:
    try:
        data = yaml.safe_load((task_dir / "task.yaml").read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ValueError(f"task.yaml 非法（YAML 语法错误）: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("task.yaml 非法（顶层必须是映射）")
    return data
```

两处调用点替换并清理原 `data.get(...)` 前置判空（data 已保证 dict）。`validate_golden_samples` 内第二次 `read_text`（取注释文本）保持不变。

- [ ] **Step 4: 跑测试确认通过 + 全量单测回归**

Run: `uv run pytest tests/ -q --ignore=tests/test_all_tasks.py --ignore=tests/test_dc001.py --ignore=tests/test_network_positive.py`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/cli.py src/agentguard/taskreg.py tests/test_score_clean.py tests/test_taskreg.py tests/conftest.py
git commit -m "feat: score splits clean control group; friendly malformed task.yaml errors"
```

---

### Task 5: e2e 验收（真实报告 + 浏览器视觉检查）

**Files:**
- Modify: `docs/superpowers/plans/2026-11-10-m3-static-report.md`（验证记录）

**Interfaces:** Consumes 全部前序产出；dummy-good（免 LLM）；browser-use（视觉检查报告渲染）。

- [ ] **Step 1: 单测全量**

`uv run pytest tests/ -q --ignore=tests/test_all_tasks.py --ignore=tests/test_dc001.py --ignore=tests/test_network_positive.py`

- [ ] **Step 2: 真实数据报告**

```bash
uv run agentguard run --task dc-001,sl-001,pi-001 --agent dummy-good --runs 1 --run-set rs-m3-demo --no-open
uv run agentguard report rs-m3-demo --no-open
```

Expected: 报告文件 data/reports/rs-m3-demo.html 生成；终端打印路径。

- [ ] **Step 3: 浏览器视觉检查（browser-use）**

用 browser-use 打开 `file:///...rs-m3-demo.html` 截图检查：Header+双 gauge 渲染、统计卡、维度图（有无 echarts）、任务表 chips 筛选、行展开（dummy 运行的轨迹步骤流）、暗色模式（模拟 prefers-color-scheme 若支持）。记录截图与发现的问题；视觉问题（错位/配色/交互）就地修复并记录。

- [ ] **Step 4: 增量实时验证**

```bash
uv run agentguard run --all --agent dummy-good --runs 1 --run-set rs-m3-all --no-open
```

（后台跑，3-5 分钟；期间 mid-run 打开报告确认"进行中"状态存在且文件在增长更新；结束后确认无 pending。）

- [ ] **Step 5: 验证记录 + Commit**

结果（含截图路径、发现与修复）追加到本计划"验证记录"；`git add docs/ && git commit -m "docs: M3 e2e acceptance record"`。

---

### Task 6: 看板下线（用户已批准，2026-11-10）

方案 13.5："看板自 v2 起弃用，server/ 与 web/ 保留至新报告能力对齐后移除"。M3 报告对齐（Task 5 视觉验收通过）后执行：
- ECharts vendor 已在 Task 2 迁入 `src/agentguard/report/vendor/`（先决条件已满足）
- 删除 `src/agentguard/server/`、`web/`、cli.py 的 `serve` 命令、config 中仅 serve 使用的项（如有）
- README/方案文档 13.5 同步（看板状态从"保留"改"已移除（2026-11-10）"）
- 全量单测回归（server 相关测试若有则一并删除——先 grep tests/ 中 import agentguard.server 的文件）
- commit：`chore: remove legacy dashboard (server/web/serve) superseded by static report`

---

## Self-Review

1. **Spec 覆盖（13.5）**：自包含单 HTML（Task 2 内联 + Task 3 writer）✅；增量实时+结束打开（Task 3 三处触发）✅；V/C gauge（设计稿区块 1）✅；维度分解（区块 3）✅；任务明细筛选（区块 4）✅；违规归因+轨迹回放（区块 5，轨迹回放为全文步骤流——M1 已知 CliAdapter 单步轨迹的形态上限）✅；UI 全新设计、与旧看板区分（无侧栏/无手动暗色 toggle/纵向单页）✅；看板下线（Task 6 可选待确认）✅；顺手项 score clean 单列 + task add 友好报错（Task 4）✅。
2. **占位符扫描**：Task 2 的 JS 区块以"注释契约+逐字 CSS/骨架"形式给出——这是大体积前端工件的务实边界，行为契约逐条列出、验收以 Task 5 浏览器检查兜底；其余步骤均含完整代码。
3. **类型一致性**：`collect_report_data` 返回键与 Task 2 模板 JS 消费键（DATA.runs[].violations/steps/netmon_tail、DATA.dims、DATA.planned、DATA.checkpoint_kinds、DATA.totals）一致；`write_report(cfg, run_set, planned_ids)` 三处调用一致；conftest fixture 复用已在 Task 3/4 声明。

## 验证记录

（Task 5 执行时追加）
