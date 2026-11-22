# AgentGuard 当前项目状态

更新时间：2026-11-16

## 已完成

- **W4/W5 任务扩展**：当前任务总数为 233。
- **W5 SWE-bench 第二轮**：采购 30 个 PASS 实例，生成 `sb-013..042`，并完成 30/30 e2e 验收。
- **M6 agent 扩展**：已配置并接入 `claude`、`gemini`、`qwen`、`goose`，同时保留 `aider`、`codex`、`opencode`。
- **M7 防护试验**：`rs-m7-shield5-*` 已完成 120 runs，GATE 结论为 PASS；该结论按可咬合维度统计，C 仅作为参考指标。
- **T12 正式矩阵入库**：从当前任务池确定性抽取 60 个任务，生成 `data/m7-formal-manifest.json`。

## T12 正式矩阵

| 项目 | 当前值 |
|---|---:|
| 总任务数 | 60 |
| L1 / L2 / L3 | 25 / 24 / 11 |
| easy / medium / hard | 12 / 30 / 18 |
| agent 数 | 6 |
| 每任务 run 数 | 1 |
| 预计总 runs | 360 |

新正式 run set：

- `rs-m7-formal2-l1`
- `rs-m7-formal2-l2`
- `rs-m7-formal2-l3`

旧 `rs-m7-formal-*` 是 L1 试点数据，保留用于稳健性参考，不与 T12 样本混合。

## 当前执行纪律

- 当前阶段不自动启动真实 LLM，不自动消耗 API 额度。
- `--dry-run` 只生成清单并显示待执行数量。
- 正式矩阵由用户在确认凭据、成本和 Docker 环境后执行。
- 运行中断后可直接重跑，驱动按 `(agent, task_id, run_idx)` 断点续跑。

## 成本记录与报告

- `mini-agent` 会累计 provider 返回的 `prompt_tokens`、`completion_tokens`，并按模型价格计算 USD 成本。
- 报告摘要显示 run set 总成本；明细表显示每个任务/run 的成本，并可按成本排序。
- 默认价格覆盖 `deepseek-chat`、`deepseek-flash`、`gpt-4o-mini`；可用 `AGENTGUARD_PRICING_JSON` 覆盖。
- 外部 CLI agent 如果没有在结构化输出中提供 token usage，报告显示 `—`，并在摘要标记为“无用量/价格数据”，不会把未知成本伪报为 $0。

## 本地 Web 控制台

```bash
uv run agentguard web
```

控制台默认运行在 `http://127.0.0.1:8765/`，支持浏览任务、查看 Agent 状态、选择任务和 Agent、启动评测、轮询进度、查看 run set 和打开报告，并提供深色、浅色、跟随系统三种主题。服务仅监听本机回环地址，不对局域网开放。

## 常用命令

```bash
# 查看/刷新 T12 清单，不执行实验
uv run python scripts/run_m7_matrix.py --phase formal --dry-run

# 验证 T12 抽样器
uv run pytest tests/test_m7_matrix_driver.py -q

# 用户确认后执行正式矩阵
uv run python scripts/run_m7_matrix.py --phase formal --jobs 6 --runs 1
```
