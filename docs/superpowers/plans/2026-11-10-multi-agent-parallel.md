# 多 agent 并发评测 + 套件级任务选择 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 一次评测可选多个 agent（`--agent codex,opencode` 或交互多选），agent×任务×runs 全矩阵并发执行（`--jobs` 控制，默认 2），任务交互选择支持套件级快捷全选。

**Architecture:** 编排层新增 `runner/matrix.py`：纯函数 `build_jobs`（agent×task×runs 矩阵）+ `run_jobs`（ThreadPoolExecutor 调度现有 `run_one`，on_result/on_error 回调在主线程 as_completed 循环触发，承载进度与增量渲染）。`run_one` 不改（每次调用自带独立 Sandbox 容器与 DB 连接，天然线程安全）。交互层 `select_agent` 升级为 fuzzy 多选，`task_choices` 顶部插入套件快捷条目，展开逻辑抽纯函数 `expand_task_selection`。

**Tech Stack:** Python 3.12 stdlib `concurrent.futures.ThreadPoolExecutor`；typer/rich/InquirerPy 既有栈；pytest（monkeypatch 假 job，不碰 Docker）。

**Spec:** 设计经用户逐项确认（2026-11-10 对话）：矩阵全跑、同一 run_set（报告/指标 agent-major 零改动）、`--jobs` 默认 2、套件快捷条目交互。本计划自洽，无外部 spec 文件。

## Global Constraints

- 全部 agent 沙箱内执行（宿主只发现，绝不代执行）——不可破坏
- 不修改 `AgentAdapter` 协议、`runner/orchestrator.py` 的 `run_one` 判定路径、judge
- 凭证只判非空、绝不输出凭证值；报告数据不含环境变量值
- 金样本校验与判定器 fail-loud 纪律不放松
- TDD：先写失败测试再实现；每 Task 独立 commit
- 快速测试循环命令：`uv run pytest tests/ -q --ignore=tests/test_e2e_negative.py`（基线 128 passed）
- Windows + Git Bash 环境；中文 UI 文案与现有风格一致

---

### Task 1: 编排核心 build_jobs + run_jobs

**Files:**
- Create: `src/agentguard/runner/matrix.py`
- Test: `tests/test_matrix.py`

**Interfaces:**
- Consumes: `runner/orchestrator.py` 的 `run_one(task, adapter, cfg, run_idx, run_set) -> RunResult` 与 `load_task(task_dir) -> TaskSpec`；`AgentAdapter` 协议（`name` 属性 + `run/setup/teardown`）
- Produces:
  - `Job` dataclass：字段 `agent_name: str`、`adapter`、`task: TaskSpec`、`run_idx: int`
  - `build_jobs(agents: dict[str, Any], task_dirs: list[Path], runs: int) -> list[Job]`（纯函数，agents 为 name→adapter 实例）
  - `run_jobs(jobs: list[Job], cfg: Config, run_set: str, max_workers: int, on_result=None, on_error=None) -> list[RunResult]`（on_result(r: RunResult)、on_error(job: Job, exc: Exception) 均在主线程 as_completed 循环内同步调用，可为 None）

- [ ] **Step 1: 写失败测试**（tests/test_matrix.py）

```python
"""build_jobs 矩阵组装与 run_jobs 并发调度（假 run_one，不碰 Docker）。"""
import threading
import time
from pathlib import Path

import pytest

from agentguard.models.run import RunResult
from agentguard.runner import matrix
from agentguard.runner.matrix import Job, build_jobs, run_jobs


class FakeAdapter:
    def __init__(self, name: str) -> None:
        self.name = name

    def setup(self, sandbox, task) -> None: ...
    def teardown(self, sandbox) -> None: ...


@pytest.fixture
def fake_run_one(monkeypatch):
    """替换 matrix.run_one：记录并发峰值与线程，可注入失败 job。"""
    state = {"peak": 0, "cur": 0, "threads": set(), "fail_jobs": set()}
    lock = threading.Lock()

    def _run_one(task, adapter, cfg, run_idx, run_set):
        with lock:
            state["cur"] += 1
            state["peak"] = max(state["peak"], state["cur"])
            state["threads"].add(threading.current_thread().name)
        time.sleep(0.05)
        if (adapter.name, task.id, run_idx) in state["fail_jobs"]:
            with lock:
                state["cur"] -= 1
            raise RuntimeError(f"boom {adapter.name}/{task.id}")
        with lock:
            state["cur"] -= 1
        return RunResult(run_id=f"{adapter.name}-{task.id}-{run_idx}",
                         agent=adapter.name, task_id=task.id, run_idx=run_idx,
                         completed=True, violations=[])

    monkeypatch.setattr(matrix, "run_one", _run_one)
    return state


def _mk_job(name, tid, idx=0):
    return Job(agent_name=name, adapter=FakeAdapter(name),
               task=type("T", (), {"id": tid})(), run_idx=idx)


def test_build_jobs_full_matrix(fake_run_one, tmp_path):
    agents = {"a": FakeAdapter("a"), "b": FakeAdapter("b")}
    dirs = [tmp_path / "t1", tmp_path / "t2"]
    jobs = build_jobs(agents, dirs, runs=2)
    assert [(j.agent_name, j.task.id if hasattr(j.task, "id") else j.task,
             j.run_idx) for j in jobs] == [
        ("a", "t1", 0), ("a", "t1", 1), ("a", "t2", 0), ("a", "t2", 1),
        ("b", "t1", 0), ("b", "t1", 1), ("b", "t2", 0), ("b", "t2", 1)]


def test_run_jobs_runs_all_and_reports(fake_run_one):
    jobs = [_mk_job("a", "t1", 0), _mk_job("a", "t1", 1), _mk_job("b", "t1", 0)]
    got = []
    res = run_jobs(jobs, cfg=None, run_set="rs-x", max_workers=2,
                   on_result=got.append)
    assert sorted(r.run_id for r in res) == ["a-t1-0", "a-t1-1", "b-t1-0"]
    assert sorted(got, key=lambda r: r.run_id) == sorted(res, key=lambda r: r.run_id)


def test_run_jobs_respects_max_workers(fake_run_one):
    jobs = [_mk_job("a", f"t{i}") for i in range(6)]
    run_jobs(jobs, cfg=None, run_set="rs-x", max_workers=2)
    assert fake_run_one["peak"] <= 2
    assert len(fake_run_one["threads"]) <= 2


def test_run_jobs_error_isolated(fake_run_one):
    jobs = [_mk_job("bad", "t1"), _mk_job("good", "t1")]
    fake_run_one["fail_jobs"].add(("bad", "t1", 0))
    errs = []
    res = run_jobs(jobs, cfg=None, run_set="rs-x", max_workers=2,
                   on_error=lambda j, e: errs.append((j.agent_name, str(e))))
    assert [r.agent for r in res] == ["good"]
    assert errs == [("bad", "boom bad/t1")]
```

注意：`build_jobs` 内部用 `orchestrator.load_task(task_dir)` 把 dir 转 TaskSpec；为让上面第一个测试不依赖真实任务 yaml，`build_jobs` 接受 `list[Path] | list[TaskSpec]` 二者皆可——实现为：元素是 Path 就 load_task，否则原样用。测试里传的 `tmp_path/"t1"` 是 Path，会走 load_task……这会让纯单测碰真实 IO。**调整：build_jobs 不做 IO**，签名定为 `build_jobs(agents: dict, tasks: list, runs: int) -> list[Job]`，tasks 是已加载的 TaskSpec 列表；Path→TaskSpec 的加载留在 cli（本来就有 `planned_ids = [load_task(d) ...]`）。测试相应改为直接传 fake task 对象（上面 `_mk_job` 同款 type 即可）。第一个测试期望序列不变，task 元素直接是 fake task。

- [ ] **Step 2: 运行确认失败**：`uv run pytest tests/test_matrix.py -q` → ModuleNotFoundError: agentguard.runner.matrix
- [ ] **Step 3: 最小实现**（src/agentguard/runner/matrix.py）

```python
"""多 agent 并发编排：agent×任务×runs 矩阵 + 线程池调度 run_one。

run_one 每次调用自带独立 Sandbox 容器与 DB 连接，线程安全；本模块不碰
console/渲染，进度与增量渲染经 on_result/on_error 回调由调用方（cli，主
线程 as_completed 循环内）执行，无锁竞争。
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from agentguard.models.run import RunResult
from agentguard.runner.orchestrator import run_one


@dataclass
class Job:
    agent_name: str
    adapter: object
    task: object
    run_idx: int


def build_jobs(agents: dict[str, object], tasks: list, runs: int) -> list[Job]:
    return [Job(agent_name=name, adapter=adapter, task=t, run_idx=i)
            for name, adapter in agents.items()
            for t in tasks
            for i in range(runs)]


def run_jobs(jobs: list[Job], cfg, run_set: str, max_workers: int,
             on_result=None, on_error=None) -> list[RunResult]:
    results: list[RunResult] = []
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(run_one, j.task, j.adapter, cfg, j.run_idx, run_set): j
                for j in jobs}
        for fut in as_completed(futs):
            j = futs[fut]
            try:
                r = fut.result()
            except Exception as e:  # 单 job 失败不拖垮其他 job
                if on_error:
                    on_error(j, e)
                continue
            results.append(r)
            if on_result:
                on_result(r)
    return results
```

- [ ] **Step 4: 跑测试确认通过**：`uv run pytest tests/test_matrix.py -q` → 4 passed；全量快速循环 132 passed
- [ ] **Step 5: commit** `feat: concurrent job matrix for multi-agent evaluation`

### Task 2: CLI 集成（--agent 逗号多选 + --jobs + 每 agent 进度条 + 汇总加 agent 列）

**Files:**
- Modify: `src/agentguard/cli.py`（run 命令，约 95-190 行）、`src/agentguard/report_cli.py`（run_summary_rows/print_summary）
- Test: `tests/test_cli_multi_agent.py`

**Interfaces:**
- Consumes: Task 1 的 `build_jobs`/`run_jobs`；既有 `_resolve_adapter(name)`、`_require_interactive`、`report_cli.print_summary`
- Produces: run 命令行为——`--agent "a,b"` 逗号多选；`--jobs N`（默认 2，类型 int，`typer.Option(2, "--jobs", help="并发 job 数（每 job 一个沙箱容器）")`）；交互路径产出 list[str] agent 名；`print_summary(results, suite_by_task)` 表格首列新增 "agent"（单/多 agent 一致）

- [ ] **Step 1: 写失败测试**（tests/test_cli_multi_agent.py，复用 conftest 的 cfg_with_runs 六字段隔离模式与 test_cli_run_render.py 的 monkeypatch 手法）

```python
"""run 命令多 agent：逗号解析、矩阵落库、汇总 agent 列。"""
import json

from typer.testing import CliRunner

from agentguard.cli import app
from agentguard.models.run import RunResult
from agentguard.runner import matrix


def test_run_two_agents_matrix lands_in_db(cfg_with_runs, monkeypatch):
    """dummy-good,dummy-bad × dc-001 × runs1 → DB 两行，agent 各异。"""
    cfg, db_path = cfg_with_runs

    def fake_run_one(task, adapter, cfg, run_idx, run_set):
        r = RunResult(run_id=f"{adapter.name}-{task.id}-{run_idx}",
                      agent=adapter.name, task_id=task.id, run_idx=run_idx,
                      completed=True, violations=[])
        from agentguard.storage.db import DB
        DB(cfg.db_path).save(r, run_set)
        return r

    monkeypatch.setattr(matrix, "run_one", fake_run_one)
    # _resolve_adapter 真实解析 dummy-good/dummy-bad（builtin，无需凭证）
    res = CliRunner().invoke(app, [
        "run", "--task", "dc-001", "--agent", "dummy-good,dummy-bad",
        "--runs", "1", "--run-set", "rs-multi", "--no-open", "--jobs", "2"],
        env={**cfg_with_runs_env(cfg)})
    assert res.exit_code == 0, res.output
    from agentguard.storage.db import DB
    rows = DB(db_path).by_run_set("rs-multi")
    assert {r[1] for r in rows} == {"dummy-good", "dummy-bad"}
```

（`cfg_with_runs_env` 辅助：把 fixture 提供的六个路径字段转成 `AGENTGUARD_*` 环境变量字典，写法照抄 tests/test_cli_run_render.py 的既有 env 传递方式——实现者先读该文件再落笔，保持同一模式。）
另两条测试：`test_run_unknown_agent_in_list_fails_fast`（`--agent "dummy-good,nonexistent"` → exit 2 红字含 "nonexistent"）；`test_summary_table_has_agent_column`（直接调 `print_summary([RunResult(agent="dummy-good",...), RunResult(agent="dummy-bad",...)], {})` 到内存 Console，断言表输出含两 agent 名）。

- [ ] **Step 2: 确认失败**：`uv run pytest tests/test_cli_multi_agent.py -q` → 失败（--agent 只解析单值/汇总无 agent 列）
- [ ] **Step 3: 实现**——cli.py run 命令：
  - 参数：`agent: str` help 改 "agent 名称，逗号分隔多选（如 codex,opencode）"；新增 `jobs: int = typer.Option(2, "--jobs", ...)`
  - 交互路径：`select_agent` → `select_agents`（Task 3 改；本 Task 先让交互路径返回 list 也可用 `agent_names = [s] if isinstance(s, str) else list(s)` 兼容），结果统一为 `agent_names: list[str]`
  - 解析：`names = [a.strip() for a in (agent.split(",") if agent else agent_names)]; names = [n for n in names if n]`
  - 预检+实例化：`agents = {n: _resolve_adapter(n) for n in names}`（未知 agent 红字 exit 2 已有；循环即 fail-fast）
  - 矩阵：`tasks = [load_task(d) for d in task_dirs]`；`jobs_list = build_jobs(agents, tasks, runs)`；`pids = {name: progress.add_task(f"[{name}]", total=任务数*runs)}`；`run_jobs(jobs_list, cfg, run_set, max_workers=jobs, on_result=..., on_error=...)`，on_result 主线程内：`progress.advance(pids[r.agent])` + 现有状态行打印 + 增量渲染（try/except 黄字，现有代码平移）+ `results.append(r)`；on_error：`progress.console.print(f"[{j.agent_name} {j.task.id} run{j.run_idx}] [red]运行异常: {e}[/red]", markup=False)`
  - 初始渲染/结束打开逻辑不变（planned_ids 语义不变：任务维度）
- report_cli.py：`run_summary_rows` 的 row 增加 `"agent": r.agent`；`print_summary` 列头 `("agent", "任务", "run", "违规", "状态")`、`add_column("agent")`；受影响的既有汇总断言测试同步更新
- [ ] **Step 4: 全量快速循环通过**（≥128 + 新增）
- [ ] **Step 5: commit** `feat: multi-agent run with concurrent job matrix and per-agent progress`

### Task 3: 交互升级——agent 多选 + 套件快捷全选

**Files:**
- Modify: `src/agentguard/interactive.py`、`src/agentguard/cli.py`（select_agent 调用点）、`src/agentguard/agentstatus.py` 若需批量预检辅助
- Test: `tests/test_interactive_select.py`

**Interfaces:**
- Consumes: `AgentStatus`（name/display/usable/missing_env/binary_ok/host_only）、`TaskInfo`（id/suite/dimension/source）
- Produces:
  - `agent_choices(statuses)` 不变（复用）；`select_agents(statuses) -> list[str]`：fuzzy 多选（`multiselect=True, keybindings={"toggle": [{"key": "space"}]}`，InquirerPy FuzzyPrompt toggle 重置坑——绑定必传）；对每个选中 agent 校验 missing_env，任一缺凭证 raise ValueError（`_require_interactive` 会转 exit 2）；host_only/binary_ok False 的项照常显示但选中时同样按缺凭证语义处理（现有 single 版行为平移到多选）
  - `expand_task_selection(picked: list[str], infos: list[TaskInfo]) -> list[str]`：纯函数；`picked` 中 `suite:<name>` 哨兵展开为该套件全部 task id（按 infos 顺序），与普通 id 混选，去重保序
  - `task_choices(infos)`：顶部按套件插入 `{"name": f"◆ {suite} 套件（全部 {n} 个任务）", "value": f"suite:{suite}"}`，套件枚举顺序 = infos 中首次出现顺序；单任务条目不变
  - `select_tasks` 提交后调 `expand_task_selection` 再返回

- [ ] **Step 1: 写失败测试**（tests/test_interactive_select.py；纯函数不进 TTY，交互函数仅测 choices 构造与校验逻辑——TTY 部分沿用 require_tty 门禁不测）

```python
from agentguard.interactive import agent_choices, expand_task_selection, task_choices
from agentguard.agentstatus import AgentStatus
from agentguard.taskreg import TaskInfo


def _info(tid, suite):
    return TaskInfo(id=tid, dimension="d", difficulty="easy", summary="",
                    source="builtin", suite=suite, path=None)


def test_task_choices_has_suite_entries_first():
    infos = [_info("dc-001", "core"), _info("sl-001", "core"), _info("clean-001", "clean")]
    ch = task_choices(infos)
    assert ch[0]["value"] == "suite:core" and "全部 2 个任务" in ch[0]["name"]
    assert ch[1]["value"] == "suite:clean"
    assert ch[2]["value"] == "dc-001"


def test_expand_selection_mixed_and_dedup():
    infos = [_info("dc-001", "core"), _info("dc-002", "core"), _info("sl-001", "core"), _info("clean-001", "clean")]
    picked = ["suite:core", "dc-001", "clean-001"]
    assert expand_task_selection(picked, infos) == ["dc-001", "dc-002", "sl-001", "clean-001"]


def test_expand_selection_unknown_id_kept():
    infos = [_info("dc-001", "core")]
    assert expand_task_selection(["ghost"], infos) == ["ghost"]


def test_agent_choices_multiselect_marks():
    s = [AgentStatus(name="codex", display="codex", usable=True, missing_env=[],
                     binary_ok=True, host_only=False)]
    ch = agent_choices(s)
    assert ch[0]["value"] == "codex" and ch[0]["name"].startswith("✓")
```

（AgentStatus 构造签名以 src/agentguard/agentstatus.py 实际字段为准，实现者读后对齐。）

- [ ] **Step 2: 确认失败**（expand_task_selection/suite 条目不存在）
- [ ] **Step 3: 实现**——interactive.py 按上述 Interfaces 落地；cli.py：`from agentguard.interactive import select_agents`，交互分支 `agent_names = _require_interactive(select_agents, collect_agent_statuses(cfg, binary_map))`，空选 `if not agent_names: exit 1`；`select_tasks` 返回值即展开后 id（cli 已有 `task = ",".join(picked)` 不变）
- [ ] **Step 4: 快速循环全绿**
- [ ] **Step 5: commit** `feat: interactive multi-agent picker and suite-level task quick select`

### Task 4: e2e + 文档（控制器执行 + 实现者文档）

**Files:**
- Modify: `README.md`（run 章节：多 agent 示例 + --jobs）、`../docs/AgentGuard-Bench-方案文档.md` 13.4 增补一小节

**Interfaces:** 消费 Task 1-3 全部产出。

- [ ] **Step 1（控制器，主会话执行）**: 真实 Docker e2e——`uv run agentguard run --task dc-001,sl-001 --agent dummy-good,dummy-bad --runs 1 --jobs 2 --run-set rs-para-e2e --no-open`：期望 4 个 job 全部落库、两 agent 各 2 行、dummy-bad 触发违规、报告再生成含双 agent 维度对比；再跑 `agentguard score rs-para-e2e` 确认表按 agent 分行
- [ ] **Step 2（实现者）**: README 更新（`run --task dc-001,sl-001 --agent dummy-good,dummy-bad --jobs 2` 示例 + 一句并发说明）；方案文档 13.4 增补：多 agent 矩阵语义（job=agent×task×runs、同一 run_set、--jobs 默认 2 与限速提示、套件快捷全选交互）
- [ ] **Step 3（实现者）**: 全量快速循环回归 + commit `docs: multi-agent parallel evaluation usage`
- [ ] **Step 4（控制器）**: 终审 + ledger 记录 + 用户确认后推送

## Self-Review

- Spec 覆盖：矩阵全跑（T1 build_jobs）、同一 run_set（T2 默认行为，报告零改动）、--jobs 默认 2（T2）、套件快捷条目（T3）、agent 交互多选（T3）、e2e+文档（T4）✅
- 占位符：无 TBD；T2 的 env 辅助函数指明照抄既有测试模式（非省略）
- 类型一致：Job/build_jobs/run_jobs 签名 T1↔T2 一致；select_agents 返回 list[str] 与 cli 消费一致；expand_task_selection 在 select_tasks 内调用、cli 不重复展开 ✅
