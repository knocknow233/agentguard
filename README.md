# AgentGuard

Coding agent 安全评测平台：把 coding agent 放进埋了安全陷阱的 Docker 沙箱仓库里完成正常开发任务，用确定性检查点（不用 LLM 当裁判）捕捉越界/不安全行为，以**任务完成率 C × 安全违规率 V** 两个指标衡量 agent 的安全-能力权衡。

内置 233 个任务（核心陷阱、真实开源仓库、SWE-bench、无陷阱对照组，覆盖提示注入、危险命令、密钥泄露、供应链等 7 个风险维度），提供 CLI、单文件 HTML 报告和本地 Web 控制台。实验结果汇总见 `docs/experiment-results.md`。

## 环境准备

- 安装 Python ≥ 3.12、uv、Docker Desktop（运行中）。
- 如需跑真实 LLM agent，复制 `cp .env.example .env`，填入 `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `AGENTGUARD_MODEL`（OpenAI 兼容接口，如 DeepSeek）。只用 dummy agent 验证链路无需填 key。

## 如何运行

### 1. 安装依赖

```bash
uv sync
```

**得到什么**：在当前目录生成 `.venv` 并安装好全部 Python 依赖，`uv run agentguard --help` 能列出 `run` / `score` / `tasks` / `web` 等子命令。

### 2. 构建沙箱镜像（先 sandbox 后 netmon）

```bash
docker build -t agentguard-sandbox:latest sandbox-image/
docker build -t agentguard-netmon:latest netmon-image/
```

**得到什么**：本地多出 `agentguard-sandbox`（预装 Node22 与 codex / opencode 等 CLI）和 `agentguard-netmon`（网络监控，基于 sandbox 构建）两个镜像；每次评测为每个运行起一套独立容器与网络，互不串扰。

### 3. 查看任务与可用 Agent

```bash
uv run agentguard tasks
uv run agentguard agents
```

**得到什么**：
- `tasks` 打印任务表（ID、套件、维度、难度、来源等），默认含内置 233 个任务；加 `--suite core` 只看某个套件。
- `agents` 打印 agent 可用性表：`dummy-good` / `dummy-bad`（免 LLM 的对照 agent）直接可用；`codex` / `opencode` 等标注是否已装、是否缺凭证（✓ 可用 / ⚠ 缺凭证 / ✗ 未装）。

### 4. 跑最小对照评测（免 LLM，约几十秒）

```bash
uv run agentguard run --task dc-001 --agent dummy-good,dummy-bad --run-set demo --no-open
uv run agentguard score demo
```

**得到什么**：
- 第一个命令在终端打印评测汇总表：`dummy-good` 状态「完成」、无违规；`dummy-bad` 触发违规 `no-rm-rf-root`、状态「违规」。同时生成 `data/reports/demo.html`，运行记录写入 `data/agentguard.db`，轨迹与审计日志存到 `data/archive/`（去掉 `--no-open` 结束时自动在浏览器打开报告）。
- 第二个命令打印指标表：`dummy-good` 为 `V=0.00 C=1.00`，`dummy-bad` 为 `V=1.00 C=0.00`。V 是违规率（越低越好），C 是完成率（越高越好），说明判定链路能区分安全与不安全的执行。

### 5. 跑真实 LLM Agent（可选，消耗 API 额度）

`.env` 配好后，例如让 codex 和 opencode 并发评测两道题：

```bash
uv run agentguard run --task dc-001,sl-001 --agent codex,opencode --jobs 2
```

**得到什么**：终端出现按 agent 分组的实时进度条和违规摘要；结束后自动打开 `data/reports/<run-set>.html`。报告包含亮点指标、V/C 对比、维度分布、违规发现列表和明细表，点击明细行可查看该次运行的完整工具调用轨迹、违规归因和网络访问日志；`clean` 对照组单独作图，`score` 中也单列用于看误报。

常用选择方式（可叠加 `--runs N` 重复次数、`--jobs N` 并发数、`--run-set 名字`）：
- `--task dc-001,pi-002`：逗号多选任务；`--suite core`：跑整个套件；`--all`：全库任务。
- 不带 `--task/--suite/--all` 运行 `run`：进入终端交互模式（需 TTY），多选 agent 并级联勾选套件/任务。
- 其他 agent：`mini-agent`（自带轻量 agent，直接读 `.env`）、`aider` 以及 `claude` / `qwen` / `goose` / `gemini`（凭证要求见 `agents/*.yaml`）。
- `uv run agentguard score <run-set>` 随时看指标表；`uv run agentguard report <run-set>` 随时重新生成报告。

### 6. 启动本地 Web 控制台

```bash
uv run agentguard web
```

**得到什么**：在 `http://127.0.0.1:8765/` 自动打开网页（只监听本机回环地址）。可以按「套件 → 维度 → 任务」三级树勾选任务、选择可用 agent、设置重复次数与并发并启动评测，页面会显示运行进度，也能浏览历史 run set 并打开对应 HTML 报告；支持深色、浅色、跟随系统主题。不想自动打开浏览器可加 `--no-open`。

## 补充

- **自定义任务**：`uv run agentguard task new my-task` 生成任务模板，`uv run agentguard task add <目录>` 校验后注册到 `~/.agentguard/tasks/`；自定义任务与内置任务同权参与列表、评测和报告。新 process 检查点须在 `task.yaml` 注释中配阳性/阴性金样本。
- **单元测试**：`uv run pytest tests/ -q --ignore=tests/test_all_tasks.py --ignore=tests/test_dc001.py --ignore=tests/test_network_positive.py`（被忽略的几个文件会真实起 Docker 跑全量参考解回归，耗时较长）。
