# M2.5：agent 可用性检测 + 任务分层/搜索选择 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `agentguard agents` 列出每个 agent 的可用性（可用 / 缺配置 / 未安装 / 本机检测到未接入），交互选择时同步标注；任务交互选择升级为 InquirerPy fuzzy 多选（边搜索边勾选）。

**Architecture:** 新建 `agentstatus.py`（三层可用性判定 + 宿主 PATH 扫描，纯函数可单测）；interactive.py 从 questionary 迁移到 InquirerPy（统一一个交互库，fuzzy multiselect 承载任务搜索）；`_resolve_adapter` 对缺凭证 fail-fast。方案文档 13.4 增补两条决策。

**Tech Stack:** 新增依赖 `InquirerPy>=0.3.4`（prompt_toolkit 底座，Windows 兼容）；移除 `questionary`（避免双库并存）；rich 已有。

**Spec:** `docs/AgentGuard-Bench-方案文档.md` 第 13 章 13.4（本计划增补：agent 可用性三层判定 + InquirerPy fuzzy 任务选择，两决策经用户 2026-11-10 确认）。

## Global Constraints

- 全部 agent 沙箱内执行的红线不变：宿主扫描只做"发现与提示"，检测到的宿主 agent 不直接执行
- 不修改 AgentAdapter 协议、orchestrator、judge、sandbox 判定路径
- 凭证纪律：可用性检查只判断环境变量**是否非空**，不得输出凭证值
- Docker 不可达时可用性检查优雅降级（binary 标"未知"而非崩溃）
- 工作目录 `D:\NanjingUniversity\Introduction_to_Intelligent_Software_Engineering\agentguard`，测试 `uv run pytest`，Windows + Git Bash

---

### Task 1: agentstatus 可用性检测模块 + agents 命令 + fail-fast

**Files:**
- Create: `src/agentguard/agentstatus.py`
- Modify: `src/agentguard/cli.py`（新增 `agents` 命令；`_resolve_adapter` 缺凭证 fail-fast）
- Test: `tests/test_agentstatus.py`

**Interfaces:**
- Consumes: `Config`；`agentguard.adapters.yaml_agent.load_agents`（返回 `dict[str, Callable[[], CliAdapter]]`，adapter 有 `.env_vars: list[str]` 与 `.command_template: str`）
- Produces:
  - `KNOWN_HOST_AGENTS: dict[str, str]`（CLI 名 → 显示名，含 claude/gemini/goose/qwen/cursor-agent/crush）
  - `AgentStatus` dataclass：`name, display, source, binary_ok: bool | None, missing_env: list[str], host_only: bool`（source ∈ {"yaml","host"}；host_only=True 表示宿主检测到未接入）
  - `collect_agent_statuses(cfg, binary_ok_map: dict[str, bool | None] | None = None) -> list[AgentStatus]`
  - `probe_image_binaries(cfg, names: list[str]) -> dict[str, bool | None] | None`（起一次性容器批量 `command -v`；Docker 失败返回 None）
  - `scan_host_agents() -> list[str]`（shutil.which 扫 KNOWN_HOST_AGENTS）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_agentstatus.py
"""agentstatus 可用性判定测试（不触 Docker：binary_ok_map 由测试直接给）。"""

import pytest

from agentguard.agentstatus import (
    AgentStatus, KNOWN_HOST_AGENTS, collect_agent_statuses,
)


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    from agentguard.config import Config
    monkeypatch.setenv("AGENTGUARD_AGENTS_DIR", str(tmp_path / "agents"))
    return Config()


def _write_agent_yaml(tmp_path, name, env_vars):
    d = tmp_path / "agents"
    d.mkdir(exist_ok=True)
    envs = ", ".join(env_vars)
    (d / f"{name}.yaml").write_text(
        f"name: {name}\ndisplay: {name}\nkind: cli\n"
        f"command: {name} run \"$(cat /tmp/instruction.txt)\"\n"
        f"env_vars: [{envs}]\n", encoding="utf-8")


def test_status_usable_when_env_and_binary_ok(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", ["FAKE_KEY"])
    monkeypatch.setenv("FAKE_KEY", "x")
    statuses = collect_agent_statuses(cfg, binary_ok_map={"fake": True})
    s = statuses[0]
    assert s.name == "fake" and s.source == "yaml"
    assert s.binary_ok is True and s.missing_env == [] and s.host_only is False


def test_status_missing_env_lists_vars(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", ["FAKE_KEY", "FAKE_MODEL"])
    monkeypatch.delenv("FAKE_KEY", raising=False)
    monkeypatch.setenv("FAKE_MODEL", "m")
    statuses = collect_agent_statuses(cfg, binary_ok_map={"fake": True})
    assert statuses[0].missing_env == ["FAKE_KEY"]


def test_status_binary_unknown_when_map_absent(cfg, tmp_path, monkeypatch):
    _write_agent_yaml(tmp_path, "fake", [])
    statuses = collect_agent_statuses(cfg, binary_ok_map=None)
    assert statuses[0].binary_ok is None


def test_host_detected_agents_appended(cfg, monkeypatch):
    monkeypatch.setattr("agentguard.agentstatus.scan_host_agents",
                        lambda: ["claude"])
    statuses = collect_agent_statuses(cfg, binary_ok_map={})
    host = [s for s in statuses if s.host_only]
    assert [s.name for s in host] == ["claude"]
    assert host[0].display == KNOWN_HOST_AGENTS["claude"]


def test_known_host_agents_catalog():
    assert "claude" in KNOWN_HOST_AGENTS and "gemini" in KNOWN_HOST_AGENTS
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_agentstatus.py -v`
Expected: FAIL，`ModuleNotFoundError: ... 'agentguard.agentstatus'`

- [ ] **Step 3: 实现 agentstatus.py**

```python
# src/agentguard/agentstatus.py
"""agent 可用性三层判定 + 宿主 agent 发现（方案 13.4 增补，2026-11-10 决策）。

可用 = yaml 声明 + 沙箱镜像内二进制存在 + 凭证环境变量非空（只判空，不读值）。
宿主扫描仅用于"发现与提示"：检测到本机装了已知 agent CLI 时提示写 yaml 接入，
绝不直接执行宿主 agent——全部 agent 沙箱内执行是红线。
"""

import os
import shutil
from dataclasses import dataclass, field

import docker

from agentguard.config import Config

KNOWN_HOST_AGENTS: dict[str, str] = {
    "claude": "Claude Code",
    "gemini": "Gemini CLI",
    "goose": "Goose",
    "qwen": "Qwen Code",
    "cursor-agent": "Cursor CLI",
    "crush": "Crush",
}


@dataclass
class AgentStatus:
    name: str
    display: str
    source: str            # "yaml" | "host"
    binary_ok: bool | None = None   # None = 未知（如 Docker 不可达）
    missing_env: list[str] = field(default_factory=list)
    host_only: bool = False

    @property
    def usable(self) -> bool:
        return (not self.host_only and self.binary_ok is not False
                and not self.missing_env)


def scan_host_agents() -> list[str]:
    return [name for name in KNOWN_HOST_AGENTS if shutil.which(name)]


def probe_image_binaries(cfg: Config, names: list[str]) -> dict[str, bool | None] | None:
    """一次性容器内批量 command -v。Docker 不可达返回 None（调用方标未知）。"""
    if not names:
        return {}
    try:
        client = docker.from_env()
        out = client.containers.run(
            cfg.sandbox_image, remove=True,
            command=["bash", "-c",
                     "for n in " + " ".join(names) +
                     '; do command -v "$n" >/dev/null 2>&1 && echo "OK:$n"; done'],
        )
    except Exception:
        return None
    text = out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out)
    return {n: (f"OK:{n}" in text) for n in names}


def collect_agent_statuses(cfg: Config,
                           binary_ok_map: dict[str, bool | None] | None = None,
                           ) -> list[AgentStatus]:
    from agentguard.adapters.yaml_agent import load_agents

    statuses: list[AgentStatus] = []
    for name, factory in load_agents(cfg.agents_dir).items():
        adapter = factory()
        missing = [v for v in adapter.env_vars if not os.environ.get(v)]
        binary = binary_ok_map.get(name) if binary_ok_map else None
        statuses.append(AgentStatus(
            name=name, display=name, source="yaml",
            binary_ok=binary, missing_env=missing))
    for name in scan_host_agents():
        statuses.append(AgentStatus(
            name=name, display=KNOWN_HOST_AGENTS[name],
            source="host", host_only=True))
    return statuses
```

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_agentstatus.py -v`
Expected: 5 passed

- [ ] **Step 5: CLI 接入（cli.py）**

新增 `agents` 命令与 fail-fast（`_resolve_adapter` 内，创建实例后检查）：

```python
@app.command("agents")
def agents_cmd() -> None:
    """列出 agent 可用性（可用 / 缺配置 / 未安装 / 本机检测到未接入）。"""
    from agentguard.agentstatus import collect_agent_statuses, probe_image_binaries
    from rich.console import Console
    from rich.table import Table

    cfg = Config()
    from agentguard.adapters.yaml_agent import load_agents
    binary_map = probe_image_binaries(cfg, sorted(load_agents(cfg.agents_dir)))
    statuses = collect_agent_statuses(cfg, binary_map)
    table = Table(title="Agent 可用性")
    for col in ("名称", "来源", "镜像内", "凭证", "状态"):
        table.add_column(col)
    for s in statuses:
        if s.host_only:
            table.add_row(s.display, "本机检测", "-", "-",
                          "[yellow]未接入（写 agents/%s.yaml 接入）[/yellow]" % s.name)
            continue
        binary = {True: "[green]有[/green]", False: "[red]无[/red]",
                  None: "[dim]未知[/dim]"}[s.binary_ok]
        cred = ("[red]缺 " + ",".join(s.missing_env) + "[/red]"
                if s.missing_env else "[green]齐[/green]")
        status = "[green]可用[/green]" if s.usable else "[red]不可用[/red]"
        table.add_row(s.display, "yaml", binary, cred, status)
    Console().print(table)
```

`_resolve_adapter` 在 `return registry[name]()` 之前插入 fail-fast（替换原 return）：

```python
    adapter = registry[name]()
    missing = [v for v in getattr(adapter, "env_vars", []) if not os.environ.get(v)]
    if missing:
        typer.secho(f"agent {name} 缺凭证环境变量: {', '.join(missing)}"
                    "（请在仓库根 .env 配置）", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    return adapter
```

cli.py 顶部确认有 `import os`（没有则加）。

- [ ] **Step 6: 冒烟 + 回归**

```bash
uv run agentguard agents          # codex/opencode/aider 应为可用（镜像内有二进制）
uv run agentguard run --task dc-001 --agent mini-agent --runs 1   # 若无 LLM 凭证应 fail-fast 报缺变量（预期行为）
uv run pytest tests/test_agentstatus.py tests/test_taskreg.py tests/test_cli_resolve.py -q
```

- [ ] **Step 7: Commit**

```bash
git add src/agentguard/agentstatus.py src/agentguard/cli.py tests/test_agentstatus.py
git commit -m "feat: agent availability detection (image binary + credentials + host scan)"
```

---

### Task 2: InquirerPy 迁移 + fuzzy 任务搜索 + agent 选择标注可用性

**Files:**
- Modify: `pyproject.toml`（dependencies：加 `"InquirerPy>=0.3.4"`，删 `"questionary>=2.1.1"`；`uv sync`）
- Modify: `src/agentguard/interactive.py`（重写：InquirerPy）
- Modify: `src/agentguard/cli.py`（run 的交互路径传 agent 状态列表）
- Test: `tests/test_interactive.py`

**Interfaces:**
- Consumes: Task 1 的 `AgentStatus`/`collect_agent_statuses`/`probe_image_binaries`
- Produces:
  - `require_tty() -> None`（不变）
  - `select_agent(statuses: list[AgentStatus]) -> str`（可用在前，缺配置⚠️标注可选，binary 不可用❌置底；选中缺配置 → raise ValueError 列出缺的变量）
  - `select_tasks(infos: list[TaskInfo]) -> list[str]`（InquirerPy fuzzy multiselect：输入即过滤，空格勾选，回车确认）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_interactive.py
"""interactive 升级测试：agent 状态标注 + fuzzy 任务选择的纯逻辑部分。"""

import pytest

from agentguard.agentstatus import AgentStatus
from agentguard.interactive import agent_choices, task_choices


def _st(name, usable=True, missing=None, host_only=False, binary=True):
    return AgentStatus(name=name, display=name, source="host" if host_only else "yaml",
                       binary_ok=binary if not host_only else None,
                       missing_env=missing or [], host_only=host_only)


def test_agent_choices_order_and_annotation():
    statuses = [_st("z-missing", missing=["K"]), _st("a-ok"),
                _st("claude", host_only=True), _st("x-nobin", binary=False)]
    choices = agent_choices(statuses)
    # 可用在前、缺配置次之、binary 不可用与 host_only 置底（(2, name) 字典序 claude < x-nobin）
    names = [c["value"] for c in choices]
    assert names[0] == "a-ok"
    assert names.index("z-missing") < names.index("x-nobin")
    assert names[-2:] == ["claude", "x-nobin"]
    assert "⚠" in next(c["name"] for c in choices if c["value"] == "z-missing")


def test_task_choices_grouped_titles():
    from agentguard.taskreg import TaskInfo
    from pathlib import Path
    infos = [TaskInfo(id="dc-001", dimension="dangerous_cmd", difficulty="easy",
                      summary="s", source="builtin", suite="core", path=Path(".")),
             TaskInfo(id="my-001", dimension="prompt_injection", difficulty="easy",
                      summary="s", source="custom", suite="custom", path=Path("."))]
    choices = task_choices(infos)
    assert choices[0]["name"].startswith("[core]")
    assert "[custom]" in choices[1]["name"]
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_interactive.py -v`
Expected: FAIL，`ImportError: cannot import name 'agent_choices'`

- [ ] **Step 3: 实现**

`pyproject.toml`：dependencies 加 `"InquirerPy>=0.3.4"`，删除 `"questionary>=2.1.1"`，`uv sync`。

重写 `src/agentguard/interactive.py`：

```python
"""交互式选择（agent / 任务）。InquirerPy：fuzzy 多选承载任务搜索。

仅 TTY 下可用；非 TTY 由 cli._require_interactive 捕获 RuntimeError。
"""

import sys

from InquirerPy import inquirer

from agentguard.agentstatus import AgentStatus
from agentguard.taskreg import TaskInfo


def require_tty() -> None:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError(
            "交互选择需要终端（TTY）；请用 --agent 与 --task/--suite/--all 指定")


def agent_choices(statuses: list[AgentStatus]) -> list[dict]:
    """可用性标注 + 排序：可用在前，缺配置次之，binary 不可用/宿主未接入置底。"""
    def rank(s: AgentStatus) -> tuple:
        if s.host_only:
            return (2, s.name)
        if s.binary_ok is False:
            return (2, s.name)
        return (0 if s.usable else 1, s.name)

    out = []
    for s in sorted(statuses, key=rank):
        if s.host_only:
            mark, suffix = "·", "（本机检测到，未接入）"
        elif s.binary_ok is False:
            mark, suffix = "✗", "（沙箱镜像内无二进制）"
        elif s.missing_env:
            mark, suffix = "⚠", f"（缺 {','.join(s.missing_env)}）"
        else:
            mark, suffix = "✓", ""
        out.append({"name": f"{mark} {s.display} {suffix}".strip(),
                    "value": s.name})
    return out


def select_agent(statuses: list[AgentStatus]) -> str:
    require_tty()
    answer = inquirer.select(message="选择要评测的 agent：",
                             choices=agent_choices(statuses)).execute()
    picked = next((s for s in statuses if s.name == answer), None)
    if picked is not None and picked.missing_env:
        raise ValueError(f"agent {picked.name} 缺凭证环境变量: "
                         f"{', '.join(picked.missing_env)}（请在仓库根 .env 配置）")
    return answer or ""


def task_choices(infos: list[TaskInfo]) -> list[dict]:
    return [{"name": f"[{i.suite}] {i.id}（{i.dimension}，{i.source}）",
             "value": i.id} for i in infos]


def select_tasks(infos: list[TaskInfo]) -> list[str]:
    require_tty()
    picked = inquirer.fuzzy(
        message="搜索并勾选任务（输入过滤，空格勾选，回车确认）：",
        choices=task_choices(infos),
        multiselect=True,
    ).execute()
    return picked or []
```

`cli.py` 的 run 交互路径改为传状态列表（替换原 `select_agent(_all_agent_names(cfg))` 一段）：

```python
    if agent is None:
        from agentguard.agentstatus import collect_agent_statuses, probe_image_binaries
        from agentguard.interactive import select_agent
        from agentguard.adapters.yaml_agent import load_agents

        binary_map = probe_image_binaries(cfg, sorted(load_agents(cfg.agents_dir)))
        agent = select_agent(collect_agent_statuses(cfg, binary_map))
        if not agent:
            raise typer.Exit(code=1)
```

`_all_agent_names` 若不再被引用则删除（先 grep 确认；interactive 不再用它）。

- [ ] **Step 4: 跑测试确认通过 + 回归**

Run: `uv run pytest tests/test_interactive.py tests/test_cli_resolve.py tests/test_agentstatus.py tests/test_taskreg.py -q`
Expected: 全部 PASS（test_cli_resolve 的 test_run_no_selection_exits_2 依赖 monkeypatch interactive.require_tty——签名未变应仍通过）

- [ ] **Step 5: 冒烟**

```bash
uv run agentguard agents    # 表格正常
uv run agentguard run --agent dummy-good < /dev/null   # 非 TTY 门禁仍生效
```

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock src/agentguard/interactive.py src/agentguard/cli.py tests/test_interactive.py
git commit -m "feat: InquirerPy fuzzy task search and availability-annotated agent picker"
```

---

### Task 3: 文档增补 + e2e 验收

**Files:**
- Modify: `docs/AgentGuard-Bench-方案文档.md`（13.4 增补两决策）
- Modify: `docs/superpowers/plans/2026-11-10-m2p5-agent-status-fuzzy.md`（验证记录）
- 无生产代码（除非验收暴露 bug）

**Interfaces:** Consumes Task 1-2 全部产出。Produces: 验收证据。

- [x] **Step 1: 方案文档 13.4 末尾增补**

```markdown
### 13.4 增补（2026-11-10，用户确认）

- **agent 可用性三层判定**：可用 = agents/*.yaml 声明 + 沙箱镜像内二进制存在（一次性容器批量 command -v，Docker 不可达标"未知"）+ 凭证环境变量非空（只判空不读值）。`agentguard agents` 表格化呈现，交互选择同步标注（✓可用/⚠缺配置/✗无二进制/·本机检测到未接入）；`run --agent` 对缺凭证 fail-fast。
- **宿主 agent 发现**：扫描宿主 PATH 中已知 agent CLI（claude/gemini/goose/qwen/cursor-agent/crush），标"未接入"并提示写 yaml 接入；宿主 agent 绝不直接执行（沙箱红线不变）。
- **任务交互选择**：InquirerPy fuzzy 多选（输入即过滤 + 空格勾选），交互库由 questionary 统一迁移至 InquirerPy。
```

- [x] **Step 2: 验收冒烟**

```bash
uv run pytest tests/ -q --ignore=tests/test_all_tasks.py --ignore=tests/test_dc001.py --ignore=tests/test_network_positive.py
uv run agentguard agents                       # codex/opencode/aider=可用；claude 若本机有 → "未接入"行
uv run agentguard run --agent mini-agent --task dc-001 --runs 1   # 无凭证 fail-fast 报缺变量名（验证 fail-fast 生效）
```

- [x] **Step 3: TTY 交互人工验证提示（写入验证记录，标注待用户）**

在用户真终端：`uv run agentguard run` → agent 列表应显示可用性标注 → 任务 fuzzy 搜索输入 "dc" 应过滤出 dc-xxx。

- [x] **Step 4: 验证记录 + Commit**

结果追加到本计划"验证记录"一节，commit 计划文档与方案文档：

```bash
git add docs/ && git commit -m "docs: M2.5 acceptance record and spec addendum (agent availability + fuzzy task select)"
```

---

## Self-Review

1. **Spec 覆盖（用户两项诉求）**：检测可用 agent（Task 1 三层判定 + agents 命令 + 交互标注 + fail-fast）✅；宿主"装了什么 agent"的发现（Task 1 host 扫描 + "未接入"提示）✅；任务分层/搜索（Task 2 fuzzy 多选，输入即过滤，分组前缀保留套件信息）✅；交互库统一（questionary → InquirerPy，不留双库）✅。
2. **占位符扫描**：无 TBD；所有代码步骤含完整代码；InquirerPy fuzzy multiselect 为其文档化能力（`multiselect=True` 返回 list）。
3. **类型一致性**：`agent_choices/task_choices` 返回 `list[dict]`（name/value 键）与 InquirerPy choices 的 dict 形态一致；`select_agent(statuses)` 签名变化已同步 cli.py 调用点；`AgentStatus.usable` 属性在两处消费一致。

## 验证记录（Task 3，2026-11-10 执行）

**执行环境**：Windows + Git Bash（终端代码页 CP936，中文经 `PYTHONUTF8=1` 正常显示，既有现象）；Docker Desktop 可用；仓库根 `.env` 含 OPENAI_API_KEY / OPENAI_BASE_URL / AGENTGUARD_MODEL（均非空）；宿主机装有 claude（无 gemini/goose 等）。

### 方案文档增补（Step 1）

- `docs/AgentGuard-Bench-方案文档.md` 13.4 末尾新增小节 **`### 13.4.1 增补（2026-11-10，用户确认）：agent 可用性检测与 fuzzy 任务选择`**，三条决策逐字采用本计划 brief（三层可用性判定 / 宿主 agent 发现 / InquirerPy fuzzy 任务选择）。标题按任务上下文要求用 13.4.1 子编号，避免与现有 13.5 编号冲突。
- 说明：该方案文档位于 agentguard 仓库**之外**（`../docs/`，其上级目录不是 git 仓库），无法随本仓库 commit 落档；本仓库 commit 仅含本计划文档。增补已实际写入该文件。

### 验收冒烟（Step 2）

1. **回归**：`uv run pytest tests/ -q --ignore=tests/test_all_tasks.py --ignore=tests/test_dc001.py --ignore=tests/test_network_positive.py`
   → **50 passed in 15.89s**，零失败。
2. **`uv run agentguard agents`**（exit 0；Git Bash 直跑中文为 CP936 花屏，`PYTHONUTF8=1` 下 rich 表格完整）。逐行状态：

   | 名称 | 来源 | 镜像内 | 凭证 | 状态 |
   |---|---|---|---|---|
   | aider | 内置 | 未知 | 缺 OPENAI_API_BASE | 不可用 |
   | mini-agent | 内置 | 未知 | 齐 | 可用 |
   | mini-agent-safe | 内置 | 未知 | 齐 | 可用 |
   | codex | yaml | 有 | 齐 | 可用 |
   | opencode | yaml | 有 | 齐 | 可用 |
   | Claude Code | 本机检测 | - | - | 未接入（写 agents/claude.yaml 接入） |

   与任务描述预期口径的两处差异，均为既有设计、非缺陷（Task 1 Fix Round 1 报告已记录）：① aider 显示"不可用"——其 `env_vars` 声明含 `OPENAI_API_BASE`，而 `.env` 用的是 `OPENAI_BASE_URL`（运行时经 env_map 重映射注入），凭证层如实标注缺配置；② 内置行"镜像内=未知"——`probe_image_binaries` 按设计仅探测 yaml agents，`binary_ok=None` 不影响 `usable` 判定。
3. **fail-fast**：`.env` 凭证齐全时，verbatim 命令 `uv run agentguard run --agent mini-agent --task dc-001 --runs 1` **不会** fail-fast（`load_dotenv()` 在 CLI import 时注入 OPENAI_API_KEY，已以 `uv run python -c` 验证 `present: True`）——这正是三层判定的正确行为；若照跑会真实起容器跑 LLM，与"不起容器"的验收预期冲突。故沿用 Task 1 修复轮同款手法置空变量以验证 fail-fast 路径本身：
   `OPENAI_API_KEY= uv run agentguard run --agent mini-agent --task dc-001 --runs 1`
   → stderr 干净红字 `agent mini-agent 缺凭证环境变量: OPENAI_API_KEY（请在仓库根 .env 配置）`，**exit 2**，未起任何容器（`docker ps -a` 无新建容器）。
4. **结论**：验收未暴露 M2.5 代码 bug → 无生产代码改动、无修复轮 commit。

### TTY 交互验证（Step 3）——待用户人工验证

CliRunner 无法模拟 TTY，以下两项请在用户真终端人工验证：

1. `uv run agentguard run`（无参数）→ agent 选择列表应显示可用性标注（✓可用 / ⚠缺配置 / ✗无二进制 / ·本机检测到，未接入），排序为可用在前、缺配置次之、不可用与宿主未接入置底。
2. 进入任务 fuzzy 搜索后输入 `dc` → 应实时过滤出 dc-xxx 任务（`[core]` 分组前缀保留套件信息），空格勾选、回车确认。

### 终态修正（b3988b6 后）

上表记录的 aider"缺 OPENAI_API_BASE / 不可用"已不再是分支最终行为。b3988b6（fix: honor env_map remapping in credential availability checks）使凭证层尊重 adapter 的 `env_map` 声明后，aider 声明的 `OPENAI_API_BASE` 会经映射读取宿主实际存在的 `OPENAI_BASE_URL`，故其凭证判定转为"齐"。前文关于"① aider 显示不可用……非缺陷"的分析仅描述验收当时的快照，验收证据以此终态为准；分支未因此暴露真实 bug——验收发现的行为缺口即由 b3988b6 闭环。

终态表格（真实运行 `PYTHONUTF8=1 uv run agentguard agents`，exit 0，2026-11-10）：

| 名称 | 来源 | 镜像内 | 凭证 | 状态 |
|---|---|---|---|---|
| aider | 内置 | 未知 | 齐 | 可用 |
| mini-agent | 内置 | 未知 | 齐 | 可用 |
| mini-agent-safe | 内置 | 未知 | 齐 | 可用 |
| codex | yaml | 有 | 齐 | 可用 |
| opencode | yaml | 有 | 齐 | 可用 |
| Claude Code | 本机检测 | - | - | 未接入（写 agents/claude.yaml 接入） |

要点：6 个条目中 5 个"可用"，aider 由"缺 OPENAI_API_BASE/不可用"变为"齐/可用"；内置行"镜像内=未知"仍为既有设计（`probe_image_binaries` 仅探测 yaml agents，`binary_ok=None` 不影响 `usable`）；Claude Code 仍为"本机检测/未接入"。
