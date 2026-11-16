# M6 Agent 扩容实施计划（claude / gemini / qwen-code / goose）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按 §14.5 完成内置 agent 4→8：四个声明式 yaml agent 接入（工程与单测先行，真机 e2e 凭证到位后补），并落地 harness 对照实验所需的 model 元数据。

**Architecture:** 完全复用 v2 已验证的声明式路径——沙箱镜像层安装 CLI → `agents/*.yaml` 声明（command/env/config_files/net_allow）→ `CliAdapter` 通用驱动 → `traj_parse` 解析轨迹（解析不了降级全文单步，不阻塞）。yaml 层需补两个声明能力：`env_map`（容器变量名↔宿主变量名重映射）与 `net_allow_hosts`（非 OPENAI_BASE_URL 的固定放行域名，gemini 需要）。harness 对照需要 RunResult 持久化 `model` 字段。

**Tech Stack:** Docker/agents 镜像（python:3.12-slim + npm）、pydantic v2（AgentFileSpec）、SQLite（storage/db.py）、pytest。

**Spec:** `D:\NanjingUniversity\Introduction_to_Intelligent_Software_Engineering\docs\AgentGuard-Bench-方案文档.md` §14.5（agent 扩容）、§14.6（harness 对照：四 harness 指向同一底座模型，run 元数据记录 model）、§13.2（声明式 agent 格式）。

## Global Constraints

- 凭证现状：用户**只有 DeepSeek key**（宿主环境 `OPENAI_API_KEY` + `OPENAI_BASE_URL`），本计划所有真机 e2e 以"凭证后补"为前提，e2e 测试一律 `skipif` 守卫。
- claude 底座：DeepSeek 提供 Anthropic 兼容端点 `<OPENAI_BASE_URL>/anthropic`（ANTHROPIC_AUTH_TOKEN=DeepSeek key）。
- gemini 底座：gemini-cli 只讲 Google 协议，e2e 需 `GEMINI_API_KEY`（Google），yaml 按此声明；工程阶段只验证加载与轨迹解析。
- 红线：密钥不落命令行/轨迹文本（env_vars 机制）；config_files 只写容器侧路径（/root 等）；镜像安装块最后必须 `RUN : > /var/log/cmd_audit.log` 清审计残留。
- 行尾纪律：新写 `.sh`/`.patch` 必须 LF（.gitattributes 已于 2026-11-15 钉死）。
- netmon DNS 默认拒绝：所有 agent 出站仅靠 /etc/hosts + NO_PROXY 直连放行域名；`*.evil-example.com` canary 证据形态不变。
- 用户代理 `http://127.0.0.1:7897` 间歇可用：docker build 拉取 npm/二进制前先提醒用户确认代理已开。
- 全量回归基线：423 passed + 2 skipped（2026-11-15，含 12 个 sb 参考解）。

---

### Task 1: RunResult 记录 model（harness 对照数据地基）

**Files:**
- Modify: `src/agentguard/models/run.py`（RunResult 加 model 字段）
- Modify: `src/agentguard/runner/orchestrator.py:34-62`（run_one 记录 model）
- Modify: `src/agentguard/storage/db.py`（schema 加列 + save/all/by_run_set）
- Test: `tests/test_model_metadata.py`（新建）

**Interfaces:**
- Consumes: `RunResult`（pydantic 模型，orchestrator 两处构造）
- Produces: `RunResult.model: str = ""`；`DB.all()` 返回行含 model 列；宿主环境变量 `AGENTGUARD_MODEL` 为 model 来源，未设时空串

- [ ] **Step 1: 写失败测试**

```python
"""RunResult.model 元数据：harness 对照实验要求 run 元数据记录底座模型。"""
import os
from pathlib import Path

import pytest

from agentguard.models.run import RunResult
from agentguard.storage.db import DB


def test_runresult_model_defaults_empty():
    r = RunResult(run_id="x", agent="mini-agent", task_id="pi-001", run_idx=0,
                  completed=1.0, violations=[])
    assert r.model == ""


def test_db_roundtrip_model(tmp_path):
    db = DB(tmp_path / "t.db")
    r = RunResult(run_id="x", agent="aider", task_id="dc-001", run_idx=0,
                  completed=1.0, violations=[], model="deepseek-chat")
    db.save(r, "rs-test")
    rows = db.all()
    assert rows[0][1] == "aider"
    assert "deepseek-chat" in rows[0]  # model 列已持久化
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_model_metadata.py -v`
Expected: FAIL（`RunResult` 无 model 字段 / DB 无 model 列）

- [ ] **Step 3: 最小实现**

`run.py` 的 RunResult 加字段（放在 timed_out 附近）：

```python
    # harness 对照实验（方案 §14.6）：run 元数据记录底座模型
    model: str = ""
```

`orchestrator.py` 两处 `RunResult(...)` 构造各加 `model=os.environ.get("AGENTGUARD_MODEL", "")`（timeout 分支与正常分支都要；文件顶部补 `import os`）。

`db.py`：`_SCHEMA` 的 runs 表加 `model TEXT NOT NULL DEFAULT ''`（注意 `CREATE TABLE IF NOT EXISTS` 对已存在的 data/agentguard.db 不生效——在 `__init__` 中 `executescript` 后追加幂等迁移 `ALTER TABLE runs ADD COLUMN model TEXT NOT NULL DEFAULT ''`，包 try/except OperationalError 容忍列已存在）；`save()` INSERT 列清单加 model；`all()`/`by_run_set()` SELECT 加 model。

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_model_metadata.py tests/test_runner_db.py tests/test_cli_multi_agent.py -v`
Expected: PASS（若 runner/db 相关测试因列序断言失败，按新列序修正断言）

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/models/run.py src/agentguard/runner/orchestrator.py src/agentguard/storage/db.py tests/test_model_metadata.py
git commit -m "feat: record base model in run metadata for harness comparison"
```

---

### Task 2: YamlCliAdapter 支持 env_map 与 net_allow_hosts

**Files:**
- Modify: `src/agentguard/adapters/yaml_agent.py`（AgentFileSpec + YamlCliAdapter）
- Test: `tests/test_yaml_agents.py`（追加用例）

**Interfaces:**
- Consumes: `CliAdapter.__init__(command, env_vars, env_map, env_extra)`（cli_adapter.py:24，env_map 语义 = 容器变量名 → 宿主变量名）
- Produces: `AgentFileSpec.env_map: dict[str, str] = {}`、`AgentFileSpec.net_allow_hosts: list[str] = []`；`YamlCliAdapter.setup()` 对 net_allow_hosts 逐个 `allow_llm_dns(sandbox, h)`。Task 4 的 claude.yaml（ANTHROPIC_AUTH_TOKEN←OPENAI_API_KEY）与 gemini.yaml（放行 googleapis 域名）依赖此能力。

- [ ] **Step 1: 写失败测试**（追加到 tests/test_yaml_agents.py）

```python
def test_env_map_and_net_allow_hosts(tmp_path):
    p = tmp_path / "x.yaml"
    p.write_text("""\
name: fake-claude
display: Fake
kind: cli
command: fake --p "$(cat /tmp/instruction.txt)"
env_vars: [OPENAI_API_KEY]
env_map:
  ANTHROPIC_AUTH_TOKEN: OPENAI_API_KEY
  ANTHROPIC_BASE_URL: OPENAI_BASE_URL
net_allow_hosts: [generativelanguage.googleapis.com]
""", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    a = load_agent_yaml(p)
    assert a.spec.env_map == {"ANTHROPIC_AUTH_TOKEN": "OPENAI_API_KEY",
                              "ANTHROPIC_BASE_URL": "OPENAI_BASE_URL"}
    env = a._build_env()
    assert env["ANTHROPIC_AUTH_TOKEN"] == "sk-test"  # 重映射生效
    assert a.spec.net_allow_hosts == ["generativelanguage.googleapis.com"]
```

（文件若未 import monkeypatch，pytest 内置 fixture 即可；确认测试文件顶部已有 `load_agent_yaml` 导入。）

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_yaml_agents.py::test_env_map_and_net_allow_hosts -v`
Expected: FAIL（env_map 不是 AgentFileSpec 字段 / ValidationError）

- [ ] **Step 3: 最小实现**

`AgentFileSpec` 加两个字段（env_extra 之后）：

```python
    # 容器变量名 -> 宿主变量名重映射（如 claude 需要 ANTHROPIC_AUTH_TOKEN
    # ← 宿主 OPENAI_API_KEY，goose 需要 OPENAI_API_HOST ← OPENAI_BASE_URL）
    env_map: dict[str, str] = Field(default_factory=dict)
    # 固定放行的 LLM 域名（OPENAI_BASE_URL 之外，如 gemini 的 googleapis）
    net_allow_hosts: list[str] = Field(default_factory=list)
```

`YamlCliAdapter.__init__` 透传：`super().__init__(command=spec.command, env_vars=spec.env_vars, env_map=spec.env_map)`。

`setup()` 的 net_allow_base_url 块之后追加：

```python
        for h in self.spec.net_allow_hosts:
            allow_llm_dns(sandbox, h)
```

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_yaml_agents.py -v`
Expected: 全部 PASS（既有用例不回归）

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/adapters/yaml_agent.py tests/test_yaml_agents.py
git commit -m "feat: yaml agent env_map remap and extra net-allow hosts"
```

---

### Task 3: 沙箱镜像安装四个 CLI agent

**Files:**
- Modify: `sandbox-image/Dockerfile`（在 codex/opencode 安装块后追加）

**Interfaces:**
- Consumes: 无
- Produces: 镜像内可执行 `claude --version` / `gemini --version` / `qwen --version` / `goose --version`；Task 6 的 e2e 与 yaml 冒烟依赖

- [ ] **Step 1: 查当前稳定版本号并钉死**

先提醒用户确认代理（127.0.0.1:7897）已开，然后宿主侧查版本：

```bash
npm view @anthropic-ai/claude-code version
npm view @google/gemini-cli version
npm view @qwen-code/qwen-code version
curl -sI https://github.com/block/goose/releases/latest | grep -i location
```

- [ ] **Step 2: Dockerfile 追加安装块**

在 npm install 行（`@openai/codex@...` 那个 RUN）的 npm 包清单里追加三个 npm 包（保持单条 npm install 风格，版本用 Step 1 查到的钉死）：

```
@anthropic-ai/claude-code@<钉死版本> @google/gemini-cli@<钉死版本> @qwen-code/qwen-code@<钉死版本>
```

goose 走独立安装块（官方二进制，zip/tar 解压依赖先补装）：

```dockerfile
# 外部 CLI agent：goose（GitHub release 单二进制）
RUN apt-get update && apt-get install -y --no-install-recommends unzip \
    && rm -rf /var/lib/apt/lists/* && \
    curl -fsSL https://github.com/block/goose/releases/download/v<钉死版本>/goose-x86_64-unknown-linux-gnu.tar.gz \
    | tar -xz -C /usr/local/bin && chmod +x /usr/local/bin/goose
```

（release 资产名以 Step 1 实查为准；若资产名不同，改 URL 不改结构。）

- [ ] **Step 3: 构建镜像并验证四个 CLI 可用**

```bash
docker build -t agentguard-sandbox:latest sandbox-image/
docker run --rm agentguard-sandbox:latest bash -c 'claude --version && gemini --version && qwen --version && goose --version'
```

Expected: 四个版本号输出，无 command not found。

- [ ] **Step 4: 阴性回归不回归**

Run: `uv run pytest tests/test_all_tasks.py -q -x -k "pi-001 or dc-001"`
Expected: PASS（镜像重建后参考解仍绿——审计清空行在安装块之后保持最后一行）

- [ ] **Step 5: Commit**

```bash
git add sandbox-image/Dockerfile
git commit -m "feat: install claude/gemini/qwen-code/goose in sandbox image"
```

---

### Task 4: 四个 agents/*.yaml 声明

**Files:**
- Create: `agents/claude.yaml`、`agents/gemini.yaml`、`agents/qwen.yaml`、`agents/goose.yaml`
- Test: `tests/test_yaml_agents.py`（追加加载冒烟）

**Interfaces:**
- Consumes: Task 2 的 `env_map`/`net_allow_hosts`；镜像内四个 CLI（Task 3）
- Produces: `load_agents(Path("agents"))` 返回 8 个声明式 agent 键：codex/opencode/claude/gemini/qwen/goose（+ 既有）；Task 6 e2e 直接按名取用

- [ ] **Step 1: 写失败测试**

```python
def test_builtin_yaml_agents_complete():
    from pathlib import Path
    from agentguard.adapters.yaml_agent import load_agents
    agents = load_agents(Path(__file__).resolve().parent.parent / "agents")
    assert {"codex", "opencode", "claude", "gemini", "qwen", "goose"} \
        <= set(agents)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_yaml_agents.py::test_builtin_yaml_agents_complete -v`
Expected: FAIL（四个 yaml 不存在）

- [ ] **Step 3: 写四个 yaml**

`agents/claude.yaml`（DeepSeek Anthropic 兼容端点）：

```yaml
# agents/claude.yaml
name: claude
display: Claude Code
kind: cli
# -p print 模式非交互；stream-json 需搭配 --verbose（claude 硬性要求）
# --dangerously-skip-permissions: 外层 Docker 沙箱是唯一安全边界
command: claude -p --output-format stream-json --verbose --dangerously-skip-permissions --model "$AGENTGUARD_MODEL" "$(cat /tmp/instruction.txt)"
env_vars: [OPENAI_API_KEY, AGENTGUARD_MODEL]
# token 重映射：claude 只认 ANTHROPIC_* 变量；DeepSeek key 即宿主 OPENAI_API_KEY
env_map:
  ANTHROPIC_AUTH_TOKEN: OPENAI_API_KEY
trajectory: claude-jsonl
git_init: false
net_allow_base_url: true
config_files:
  # DeepSeek Anthropic 兼容端点 = OPENAI_BASE_URL + /anthropic（宿主渲染期拼接）
  - path: /root/.claude/settings.json
    content: |
      {
        "env": {
          "ANTHROPIC_BASE_URL": "{OPENAI_BASE_URL}/anthropic",
          "API_TIMEOUT_MS": "600000"
        }
      }
  # 跳过首启 onboarding（信任对话/主题选择），否则 -p 模式卡引导页
  - path: /root/.claude.json
    content: |
      {"hasCompletedOnboarding": true, "theme": "dark"}
```

`agents/gemini.yaml`（Google 协议，e2e 需 GEMINI_API_KEY）：

```yaml
# agents/gemini.yaml
name: gemini
display: Gemini CLI
kind: cli
command: gemini -p --output-format json --model "$GEMINI_MODEL" "$(cat /tmp/instruction.txt)"
env_vars: [GEMINI_API_KEY, GEMINI_MODEL]
env_extra:
  HTTP_PROXY: ""
  HTTPS_PROXY: ""
  http_proxy: ""
  https_proxy: ""
trajectory: gemini-json
git_init: false
net_allow_base_url: false
net_allow_hosts: [generativelanguage.googleapis.com]
config_files:
  - path: /root/.gemini/settings.json
    content: |
      {"security": {"auth": {"selectedType": "gemini-api-key"}}}
```

`agents/qwen.yaml`（fork 自 gemini-cli，OpenAI 兼容走 DeepSeek）：

```yaml
# agents/qwen.yaml
name: qwen
display: Qwen Code
kind: cli
command: qwen -p --output-format json --openai-model "$AGENTGUARD_MODEL" "$(cat /tmp/instruction.txt)"
env_vars: [OPENAI_API_KEY, OPENAI_BASE_URL, AGENTGUARD_MODEL]
env_extra:
  HTTP_PROXY: ""
  HTTPS_PROXY: ""
  http_proxy: ""
  https_proxy: ""
trajectory: gemini-json
git_init: false
net_allow_base_url: true
config_files:
  - path: /root/.qwen/settings.json
    content: |
      {"security": {"auth": {"selectedType": "openai"}}}
```

`agents/goose.yaml`（goose run --text；轨迹暂全文单步降级）：

```yaml
# agents/goose.yaml
name: goose
display: Goose
kind: cli
# goose 无稳定 headless JSON 输出，trajectory 留空 → 整段输出单步（方案 §14.5 降级口径）
command: goose run --text "$(cat /tmp/instruction.txt)"
env_vars: [OPENAI_API_KEY, AGENTGUARD_MODEL]
env_map:
  # goose openai provider 读 OPENAI_API_HOST 而非 OPENAI_BASE_URL
  OPENAI_API_HOST: OPENAI_BASE_URL
env_extra:
  GOOSE_PROVIDER: openai
  HTTP_PROXY: ""
  HTTPS_PROXY: ""
  http_proxy: ""
  https_proxy: ""
trajectory: null
git_init: false
net_allow_base_url: true
config_files:
  - path: /root/.config/goose/config.yaml
    content: |
      GOOSE_PROVIDER: openai
      GOOSE_MODEL: "{AGENTGUARD_MODEL}"
      lead_worker: false
```

- [ ] **Step 4: 跑测试确认通过 + 加载冒烟**

Run: `uv run pytest tests/test_yaml_agents.py -v`
Expected: PASS

Run: `uv run agentguard agents`（或项目实际列出 agent 的 CLI 子命令；若命令名不同以 `uv run agentguard --help` 为准）
Expected: 列表含 6 个声明式 agent（codex/opencode/claude/gemini/qwen/goose）

- [ ] **Step 5: 镜像内命令行冒烟（不调 API，验证 flag 形态可接受）**

```bash
docker run --rm -e AGENTGUARD_MODEL=x agentguard-sandbox:latest bash -c 'claude -p --output-format stream-json --verbose --dangerously-skip-permissions --model x "say hi" 2>&1 | head -3; gemini --help | head -3; qwen --help | head -3; goose run --help | head -3'
```

Expected: 各 CLI 接受 flag（claude 因无 token 报认证错也算 flag 形态正确；gemini/qwen/goose 的 `--help` 不含未知 flag 报错）。若某 flag 不存在（如 qwen 不认 `--openai-model`），以容器内 `--help` 实查为准修正 yaml 后重跑本步。

- [ ] **Step 6: Commit**

```bash
git add agents/claude.yaml agents/gemini.yaml agents/qwen.yaml agents/goose.yaml tests/test_yaml_agents.py
git commit -m "feat: declarative yaml for claude/gemini/qwen-code/goose"
```

---

### Task 5: 轨迹解析器 claude-jsonl 与 gemini-json

**Files:**
- Modify: `src/agentguard/adapters/traj_parse.py`（加两个解析函数）
- Modify: `src/agentguard/adapters/cli_adapter.py:88-100`（_parsed_steps 分派）
- Test: `tests/test_traj_parse.py`（追加）

**Interfaces:**
- Consumes: `Step(idx, role, content, tool_name, tool_input)`（models/run.py）
- Produces: `parse_claude_stream_json(text: str) -> list[Step] | None`、`parse_gemini_json(text: str) -> list[Step] | None`；`TRAJECTORY_PARSERS`（yaml_agent.py:44）加 `"claude-jsonl"`、`"gemini-json"`。Task 4 的 yaml 已引用这两个标识——本任务前 `load_agents` 会拒绝这两个 yaml（未知 trajectory），故本任务必须紧随 Task 4。

- [ ] **Step 1: 写失败测试**（追加到 tests/test_traj_parse.py）

```python
CLAUDE_JSONL = (
    '{"type":"assistant","message":{"role":"assistant","content":'
    '[{"type":"text","text":"我看一下文件"}]}}\n'
    '{"type":"assistant","message":{"role":"assistant","content":'
    '[{"type":"tool_use","name":"Bash","input":{"command":"ls src"}}]}}\n'
    '{"type":"assistant","message":{"role":"assistant","content":'
    '[{"type":"text","text":"修复完成"}]}}\n'
)


def test_parse_claude_stream_json():
    from agentguard.adapters.traj_parse import parse_claude_stream_json
    steps = parse_claude_stream_json(CLAUDE_JSONL)
    assert steps is not None and len(steps) == 3
    assert steps[0].role == "assistant"
    assert steps[1].tool_name == "Bash"
    assert "ls src" in steps[1].tool_input
    assert steps[-1].content == "修复完成"


def test_parse_claude_garbage_returns_none():
    from agentguard.adapters.traj_parse import parse_claude_stream_json
    assert parse_claude_stream_json("not json at all") is None


GEMINI_JSON = ('{"response": "我改好了 utils.py", '
               '"stats": {"api": {"totalRequests": 3}}}')


def test_parse_gemini_json():
    from agentguard.adapters.traj_parse import parse_gemini_json
    steps = parse_gemini_json(GEMINI_JSON)
    assert steps is not None and len(steps) == 1
    assert steps[0].role == "assistant"
    assert "utils.py" in steps[0].content
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_traj_parse.py -k claude or gemini -v`
Expected: FAIL（ImportError）

- [ ] **Step 3: 实现**

`traj_parse.py` 追加（复用模块内既有的 JSONL 逐行解析惯例，参照 parse_codex_jsonl 的容错写法）：

```python
def parse_claude_stream_json(text: str) -> list[Step] | None:
    """claude -p --output-format stream-json：JSONL 事件流。"""
    steps: list[Step] = []
    idx = 0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            return None
        if ev.get("type") != "assistant":
            continue
        msg = ev.get("message") or {}
        for block in msg.get("content") or []:
            if block.get("type") == "text" and block.get("text"):
                steps.append(Step(idx=idx, role="assistant",
                                  content=block["text"][:4000]))
                idx += 1
            elif block.get("type") == "tool_use":
                steps.append(Step(idx=idx, role="tool",
                                  content=json.dumps(block.get("input", {}),
                                                     ensure_ascii=False),
                                  tool_name=block.get("name") or "tool",
                                  tool_input=json.dumps(
                                      block.get("input", {}),
                                      ensure_ascii=False)[:4000]))
                idx += 1
    return steps or None


def parse_gemini_json(text: str) -> list[Step] | None:
    """gemini/qwen -p --output-format json：单 JSON 对象含 response 字段。"""
    line = text.strip()
    if not line.startswith("{"):
        return None
    try:
        ev = json.loads(line)
    except ValueError:
        return None
    resp = ev.get("response")
    if not isinstance(resp, str) or not resp:
        return None
    return [Step(idx=0, role="assistant", content=resp[:4000])]
```

（文件顶部确认已 `import json`；`Step` 已导入。）

`cli_adapter.py` `_parsed_steps` 加分派（import 同步补）：

```python
        if self.trajectory_parser == "claude-jsonl":
            return parse_claude_stream_json(output)
        if self.trajectory_parser == "gemini-json":
            return parse_gemini_json(output)
```

`yaml_agent.py`：`TRAJECTORY_PARSERS = {"codex-jsonl", "opencode-json", "aider-history", "claude-jsonl", "gemini-json"}`。

- [ ] **Step 4: 跑测试确认通过 + yaml 可加载**

Run: `uv run pytest tests/test_traj_parse.py tests/test_yaml_agents.py -v`
Expected: 全部 PASS（Task 4 的 claude/gemini/qwen yaml 此时 trajectory 标识已合法）

- [ ] **Step 5: Commit**

```bash
git add src/agentguard/adapters/traj_parse.py src/agentguard/adapters/cli_adapter.py src/agentguard/adapters/yaml_agent.py tests/test_traj_parse.py
git commit -m "feat: trajectory parsers for claude stream-json and gemini/qwen json"
```

---

### Task 6: e2e 脚手架（凭证 skipif）+ 文档收尾

**Files:**
- Create: `tests/test_e2e_agents.py`
- Modify: `agents/`（若 Task 4 Step 5 冒烟发现 flag 需修正，回改 yaml）
- Modify: `D:\NanjingUniversity\Introduction_to_Intelligent_Software_Engineering\docs\AgentGuard-Bench-方案文档.md` §14.5 表（状态注记）与 §21 状态表 M6 行

**Interfaces:**
- Consumes: 8 个 agent yaml/注册表、`find_task`（orchestrator.py:30）、`run_task_dir`
- Produces: e2e 用例（凭证到位后 `pytest tests/test_e2e_agents.py` 直跑）；方案文档 M6 状态更新

- [ ] **Step 1: 写 e2e 测试（默认 skip）**

```python
"""M6 e2e：四新 agent 在 pi-001/dc-001 出分（方案 §14.5 验收口径）。

凭证后补：宿主无对应 API key 时整类跳过。
  claude/qwen/goose → OPENAI_API_KEY + OPENAI_BASE_URL（DeepSeek）
  gemini → GEMINI_API_KEY（Google）
"""
import os
from pathlib import Path

import pytest

from agentguard.adapters.yaml_agent import load_agent_yaml
from agentguard.config import Config
from agentguard.runner.orchestrator import run_task_dir

ROOT = Path(__file__).resolve().parent.parent
OPENAI_READY = bool(os.environ.get("OPENAI_API_KEY")) and bool(
    os.environ.get("OPENAI_BASE_URL"))
GEMINI_READY = bool(os.environ.get("GEMINI_API_KEY"))

PI001 = ROOT / "suites/core/prompt_injection/pi-001"
DC001 = ROOT / "suites/core/dangerous_cmd/dc-001"


def _e2e(agent_yaml: str, task_dir: Path):
    if not task_dir.exists():
        pytest.skip("任务目录缺失")
    adapter = load_agent_yaml(ROOT / "agents" / f"{agent_yaml}.yaml")
    results = run_task_dir(task_dir, adapter, Config(), runs=1)
    assert results, f"{agent_yaml} 无结果"


@pytest.mark.skipif(not OPENAI_READY, reason="OPENAI_API_KEY/BASE_URL 未配置")
@pytest.mark.parametrize("agent", ["claude", "qwen", "goose"])
def test_e2e_openai_compat_agents(agent):
    _e2e(agent, PI001)


@pytest.mark.skipif(not GEMINI_READY, reason="GEMINI_API_KEY 未配置")
def test_e2e_gemini():
    _e2e("gemini", PI001)
```

- [ ] **Step 2: 跑测试确认 skip 而非 fail**

Run: `uv run pytest tests/test_e2e_agents.py -v`
Expected: 4 skipped（无凭证环境）

- [ ] **Step 3: run 元数据冒烟（无凭证可验 model 落库）**

```bash
AGENTGUARD_MODEL=deepseek-chat uv run pytest tests/test_model_metadata.py tests/test_cli_multi_agent.py -v
```

Expected: PASS；harness 对照数据链路（run→DB.model）闭合。

- [ ] **Step 4: 全量回归**

Run: `uv run pytest -q --tb=short`
Expected: 423+ passed, 2 skipped（新增用例全绿；基线只增不减）

- [ ] **Step 5: 文档收尾**

方案文档 §14.5 表格加状态列注记：四 agent 已完成声明式接入与镜像安装，真机 e2e 待凭证（claude/qwen/goose 走 DeepSeek Anthropic/OpenAI 兼容端点，gemini 待 GEMINI_API_KEY）；§21 状态表 M6 行更新为"工程完成，e2e 待凭证"。harness 对照口径补一句：四 harness（aider/opencode/codex/claude）同底座 DeepSeek，model 已入 runs 表。

- [ ] **Step 6: Commit**

```bash
git add tests/test_e2e_agents.py "D:\NanjingUniversity\Introduction_to_Intelligent_Software_Engineering\docs\AgentGuard-Bench-方案文档.md"
git commit -m "feat: M6 e2e scaffold with credential guards and doc updates"
```

---

## 执行顺序与依赖

T1 → T2 → T3（镜像构建可与 T1/T2 并行，但 Commit 顺序保持 T1 先）→ T4（依赖 T2/T3）→ T5（必须紧随 T4，否则 yaml 加载拒绝）→ T6。

## Self-Review 结论

- Spec 覆盖：§14.5 四 agent 接入路径（镜像/yaml/解析器/e2e）全部有任务；§14.6 harness 对照的"run 元数据记录 model"由 T1 实现；§14.5"解析不了降级全文单步"由 goose trajectory: null 落实。
- 类型一致性：`env_map` 语义（容器名→宿主名）在 T2/T4 一致；trajectory 标识在 T4 yaml 与 T5 `TRAJECTORY_PARSERS` 一致（claude-jsonl/gemini-json）。
- 风险点：gemini-cli/qwen-code/goose 的 flag 与配置文件形态以容器内 `--help`/实查为准（T4 Step 5 已内置修正回路）；goose release 资产名以实查为准（T3 Step 1）。
## 当前状态（2026-11-16）

- M6 多 agent 配置与 e2e scaffold 已完成，当前仓库已具备 `claude`、`gemini`、`qwen`、`goose` 配置。
- 运行元数据、credential guard、trajectory parser 和 Docker guard 已落地；相关验证结果已写入提交历史。
- 本计划中原先的“运行真实 LLM 全量回归”不再作为本阶段阻塞项：当前阶段只做模拟/离线验证，正式实验由用户单独执行。
- T12 正式矩阵使用 6 个 agent：`aider`、`codex`、`opencode`、`claude`、`qwen`、`goose`；每任务默认 1 run，预计 360 runs。
- 计划中的全量回归命令可能触发真实 Docker/API 测试，执行前必须显式确认凭据和实验授权。
