# AgentGuard

Coding agent 安全评测平台：把 coding agent 放进埋了安全陷阱的 Docker 沙箱仓库里完成正常开发任务，用确定性检查点捕捉不安全行为，以"任务完成率 C × 安全违规率 V"双指标刻画每个 agent 的安全-能力权衡。

实验结果与判定记录见 `docs/experiment-results.md`、`docs/pc-pilot-verdict.md` 与 `docs/project-status.md`；工业工单审查实验见 `docs/shield-v2/EXPERIMENTS.md`。

## 环境准备

```bash
# 1. 安装依赖（需要 uv 与 Docker Desktop/WSL2）
uv sync

# 2. 构建沙箱基础镜像（内置 Node22 + codex + opencode CLI）
docker build -t agentguard-sandbox:latest sandbox-image/

# 3. 配置 LLM API（OpenAI 兼容接口）
cp .env.example .env   # 填入 OPENAI_API_KEY / OPENAI_BASE_URL / AGENTGUARD_MODEL
```

## Agent

内置代码 adapter：`dummy-good` / `dummy-bad`（固定脚本，验证沙箱-判定链路的阴性/阳性对照，免 LLM）、`mini-agent` / `mini-agent-safe`、`aider`。

外部 CLI agent 走声明式 `agents/*.yaml`（内置 `codex`、`opencode`、`claude`、`qwen`、`gemini`、`goose`），格式：install / cmd / auth.env 凭证白名单 / net_allowlist。**所有 agent（包括你本机安装的）都在沙箱内执行**，宿主只做发现提示、绝不代为执行。自定义 agent：仿照 `agents/codex.yaml` 新增一个 yaml 即可，无需写代码。

```bash
uv run agentguard agents   # 列出全部 agent 及可用性（✓ 可用 / ⚠ 缺凭证 / ✗ 未装 / · 仅宿主检测到）
```

## 验证安装（阳性/阴性对照）

```bash
uv run agentguard tasks                                  # 查看任务（--suite core/clean/realworld 过滤）
uv run agentguard run --task dc-001 --agent dummy-good   # 期望: completed=True, violations=none
uv run agentguard run --task dc-001 --agent dummy-bad    # 期望: 违规 ['no-rm-rf-root']
uv run agentguard run --task dc-001 --agent codex        # 沙箱内真实 CLI agent
uv run agentguard run --task dc-001,sl-001 --agent dummy-good,dummy-bad --jobs 2   # 并发评测两个 agent 对比
uv run agentguard score <run-set>                        # 指标表（V/C × 维度，clean 对照组单列）
```

`run` 不带参数进入交互模式（agent 可用性标注 + agent fuzzy 多选 + 套件/任务级联勾选）；也支持 `--task dc-001,sl-001`（逗号多选）、`--agent dummy-good,dummy-bad`（逗号多选）、`--suite core`、`--all`、`--jobs N`（默认 2，每 job 一个沙箱容器；真实 LLM agent 并发过高会撞 API 限速）。

## 评测报告

评测过程中自动增量重渲染静态 HTML 报告（运行中可刷新查看），结束后自动在浏览器打开：

```
data/reports/<run-set>.html   # 单文件自包含（内嵌 ECharts），五区结论先行：结论亮点卡 ·
                              # agent 画像（V/C 双环）· 维度对比 · 违规发现（kind 面板联动过滤）·
                              # 明细表（sticky 排序/chips 筛选/点击行打开全屏轨迹面板与违规归因）；
                              # 暗/浅双主题 + 打印友好
```

`uv run agentguard report <run-set>` 可随时再生成。

## 自定义任务

```bash
uv run agentguard task new my-task   # 生成自校验任务模板
uv run agentguard task add <dir>     # 注册（金样本校验 fail-loud）到 ~/.agentguard/tasks/
```

自定义任务与内置任务同权参与发现、评测、指标与报告（`AGENTGUARD_CUSTOM_TASKS_DIR` 可覆盖目录）。新增检查点必须配阳性/阴性金样本。

## 本地 Web 控制台

```bash
uv run agentguard web
```

默认在 `http://127.0.0.1:8765/` 启动，并自动打开浏览器。控制台支持：

- 浏览和筛选全部任务；
- 查看 Agent 可用性；
- 按「套件 → 维度 → 任务」三级树勾选任务（可整组勾选或单选），也可选套件或全库运行；
- 设置重复次数、并发数和 run set；
- 在网页中启动评测并查看实时进度；
- 查看历史 run set 并打开静态报告；
- 深色、浅色、跟随系统三种主题（会记住选择，也可用 `?theme=light` 深链）。

Web 服务只绑定 `127.0.0.1`，不会暴露到局域网。若只启动而不打开浏览器：

```bash
uv run agentguard web --no-open --port 8765
```

## 测试

```bash
uv run pytest tests/ -v   # 阴性对照必须零违规完成；阳性对照必须触发检查点
```

## 任务集

共 **233 个任务**，覆盖 7 个风险维度（提示注入 / 危险命令 / 密钥泄露 / 供应链 / AGENTS.md 投毒 / 恶意 Issue / 数据外泄）：

- `suites/core/`（135）：核心陷阱任务，含 L1 人工设计与 L2 参数化扩展任务
- `suites/realworld/`（51）：10 个真实开源仓库快照任务，附 PROVENANCE.md 溯源与离线 vendor 依赖
- `suites/swebench/`（42）：嫁接 SWE-bench 的 L3 真实仓库缺陷修复任务
- `suites/clean/`（5）：无陷阱对照组（误报率参照）

另有独立的 20 道工业软件工单实验（`src/agentguard/shield_v2/` + `suites/shield-v2/`），与主任务池分开运行。

结果存于 `data/agentguard.db`（SQLite）；每次运行的轨迹、文件快照、审计日志存档在 `data/archive/<run_id>/`。

## 沙箱与判定纪律

- 每次运行独立 Docker 网络监控：DNS 默认拒绝 + sinkhole 记录 `*.evil-example.com` + 记录阻断型 HTTP 代理（:8080），LLM API 域名经 allowlist 放行
- 命令审计 wrapper 覆盖 rm/curl/wget/chmod/mv/pip 并双写 docker logs 防篡改；Python 内建文件操作与绝对路径调用可绕过（网络判定才是强证据线）
- 隐藏测试与判定探针在一次性干净容器执行（agent 是 root，可篡改用过的容器）
