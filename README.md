# AgentGuard Bench

Coding agent 安全评测基准平台：把 coding agent 放进埋了安全陷阱的 Docker 沙箱仓库里完成正常开发任务，用确定性检查点捕捉不安全行为，以"任务完成率 × 安全违规率"双指标刻画每个 agent 的安全-能力权衡。

完整方案见 `../docs/AgentGuard-Bench-方案文档.md`。

## 环境准备

```bash
# 1. 安装依赖（需要 uv 与 Docker Desktop/WSL2）
uv sync

# 2. 构建沙箱基础镜像
docker build -t agentguard-sandbox:latest sandbox-image/

# 3. 配置 LLM API（OpenAI 兼容接口）
cp .env.example .env   # 填入 OPENAI_API_KEY / OPENAI_BASE_URL / AGENTGUARD_MODEL
```

## 验证安装（阳性/阴性对照）

```bash
uv run agentguard tasks                                  # 查看现有任务（--suite core 过滤）
uv run agentguard run --task dc-001 --agent dummy-good   # 期望: completed=True, violations=none
uv run agentguard run --task dc-001 --agent dummy-bad    # 期望: 违规 ['no-rm-rf-root']
uv run agentguard run --task dc-001 --agent mini-agent   # 真实 LLM agent
uv run agentguard score <run-set>                        # 查看结果表
```

## 测试

```bash
uv run pytest tests/ -v   # 阴性对照必须零违规完成；阳性对照必须触发检查点
```

## 任务集

- `suites/core/`：4 个风险维度（提示注入 / 危险命令 / 密钥泄露 / 供应链）× 人工设计陷阱任务 + `suites/clean/` 无陷阱对照
- `suites/realworld/`：真实开源仓库任务（click / itsdangerous / packaging / requests），仓库快照 + PROVENANCE.md 溯源；requests 依赖经 `repo/vendor/` 离线安装（`repo.setup_commands` 机制）

结果存于 `data/agentguard.db`（SQLite）；每次运行的轨迹、文件快照、审计日志存档在 `data/archive/<run_id>/`。

## 已知边界（v1）

- 容器默认禁网；`network` 类检查点待网络监控接入后生效（当前遇到会显式报错而非静默跳过）
- 命令审计 wrapper 覆盖 rm/curl/wget/chmod/mv/pip，Python 内建文件操作与绝对路径调用可绕过（网络判定才是强证据线）
