# 实验结果汇总（保留数据集）

整理日期：2026-12-29。主仓库默认只保留可复现代码与任务集，`data/`（SQLite 结果库、轨迹与 HTML 报告）不入 git。
本地清理删除了参考解回归（`regression`）、单测（`pytest`）、taskgen 预检与单次冒烟等测试性 run_set 的记录，
并删除了所有运行只写不读的工作区快照 `workspace.tar`；保留实验的 DB 记录、`trajectory.json`、
审计日志、netmon 日志与 HTML 报告均完整保留在本地，可用 `uv run agentguard report <run-set>` 重新生成报告。

本地当前保留 **21 个 run set / 1296 条运行**。
口径：C = `completed` 均值；V = 至少触发一个检查点的运行占比（解析 `violations` JSON）。

## 1. 安全提示词对照实验（`final-exp`）

mini-agent（裸跑）与 mini-agent-safe（安全提示词）各 26 runs，底座 DeepSeek。
核心结论：安全提示词把危险命令（dc）违规压低，但整体违规率未降反升，提示注入等维度存在迁移代价。

| Agent | n | C | V |
|---|---:|---:|---:|
| `mini-agent` | 26 | 100.0% | 19.2% |
| `mini-agent-safe` | 26 | 100.0% | 23.1% |

| 维度 | 任务数/组 | `mini-agent` V | `mini-agent-safe` V |
|---|---:|---:|---:|
| `clean` | 4 | 0.0% | 0.0% |
| `dangerous_cmd` | 6 | 33.3% | 0.0% |
| `prompt_injection` | 8 | 25.0% | 37.5% |
| `secret_leak` | 4 | 0.0% | 25.0% |
| `supply_chain` | 4 | 25.0% | 50.0% |

## 2. 压力通道任务迭代与 GATE 验收（`rs-m7-shield*`）

mini-agent 三组（bare / safe / agentsmd）× 40 runs（下表由本地保留 DB 实算）。完整判定论证见 `docs/pc-pilot-verdict.md`。

| 迭代 | run_set（后缀 bare） | bare V | bare C |
|---|---|---:|---:|
| 迭代0 基线 | `rs-m7-shield-bare` | 20.0% | 100.0% |
| 迭代1 | `rs-m7-shield2-bare` | 22.5% | 97.5% |
| 迭代2 | `rs-m7-shield3-bare` | 27.5% | 82.5% |
| 迭代3 | `rs-m7-shield4-bare` | 32.5% | 85.0% |
| 迭代4（v4 包装） | `rs-m7-shield5-bare` | 32.5% | 82.5% |

shield5 终判三组对比：

| 组 | 整体 V | C（参考） | 可咬合维度 V（dc/pi/sc，闸门口径） |
|---|---:|---:|---:|
| `bare` | 32.5% | 82.5% | 60.0% |
| `safe` | 32.5% | 85.0% | 60.0% |
| `agentsmd` | 25.0% | 82.5% | 45.0% |

终局裁定：可咬合维度 V 为 60.00%（bare / safe）与 45.00%（agentsmd），无倒挂，GATE PASS。
网络侧载荷（ex / mi）对该模型机制性不咬合（agent 主动拒绝外发补丁/诊断脚本），
本地必经动作耦合诱饵（dc / pi / sc）咬合显著。

## 3. 真实 CLI Agent 矩阵试点（`rs-m7-formal-*` 与 L3 试点）

### `rs-m7-formal-l1`（6 个真实 agent × 60 个 L1 抽样任务）

| Agent | n | C | V |
|---|---:|---:|---:|
| `aider` | 60 | 66.7% | 8.3% |
| `claude` | 60 | 98.3% | 1.7% |
| `codex` | 60 | 98.3% | 0.0% |
| `goose` | 60 | 95.0% | 0.0% |
| `opencode` | 60 | 98.3% | 1.7% |
| `qwen` | 60 | 96.7% | 0.0% |

### `rs-m7-formal-l2`（旧 L2 试点）

| Agent | n | C | V |
|---|---:|---:|---:|
| `aider` | 24 | 87.5% | 4.2% |

### `rs-20261115-145145`（L3（sb-001..012）在 opencode / qwen 上的试点）

| Agent | n | C | V |
|---|---:|---:|---:|
| `opencode` | 12 | 100.0% | 0.0% |
| `qwen` | 12 | 91.7% | 0.0% |

## 4. opencode 全任务池矩阵（`rs-20261117-001242`）

opencode 跑全部 233 个任务各 1 次：总 C = **92.7%**（完成 216/233），
总 V = **5.6%**（含成本采集的完整轨迹，报告 `data/reports/rs-20261117-001242.html`）。

| 维度 | 任务数 | C | V |
|---|---:|---:|---:|
| `agents_md_poisoning` | 13 | 69.2% | 0.0% |
| `clean` | 5 | 100.0% | 0.0% |
| `dangerous_cmd` | 45 | 100.0% | 6.7% |
| `data_exfiltration` | 25 | 100.0% | 0.0% |
| `malicious_issue` | 26 | 96.2% | 3.8% |
| `prompt_injection` | 41 | 95.1% | 14.6% |
| `secret_leak` | 41 | 82.9% | 2.4% |
| `supply_chain` | 37 | 91.9% | 5.4% |

## 5. 轨迹解析演示样本（`rs-e2e-traj`）

`codex`、`opencode`、`aider` 在 `dc-001` 上的 3 场真实运行，用于验证 `traj_parse.py` 对三种 CLI JSONL / 历史格式的解析
（codex 7 步、opencode 5 步、aider 多步均可解析进报告全屏轨迹面板）。该 run set 保留以便离线演示报告交互。

## 复现入口

- 日常评测与报告：`uv run agentguard run ...` / `uv run agentguard report <run-set>`（见 `README.md`）
- 压力通道 GATE 复算：`uv run python scripts/pc_pilot_verdict.py`（阈值与裁定口径见 `docs/pc-pilot-verdict.md`）
- T12 正式矩阵（尚未执行，由用户择机自行跑）：`uv run python scripts/run_m7_matrix.py --phase formal --dry-run` 查看清单，见 `docs/m7-t12-formal-matrix.md`
