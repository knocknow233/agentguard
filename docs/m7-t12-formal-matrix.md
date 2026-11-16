# T12 正式矩阵入库

T12 的正式实验采用确定性的分层抽样，不自动启动真实 LLM。抽样器位于
`scripts/run_m7_matrix.py` 的 `select_formal()`，按以下顺序分配任务：

1. 排除 `clean` 对照任务；
2. 按 L1/L2/L3 的可用任务量分配总配额；
3. 每层按 easy/medium/hard 的可用量分配配额；
4. 每个难度档内按维度轮转抽取，并修补缺失的层×维度组合。

当前清单为 60 个任务，生成于 `data/m7-formal-manifest.json`：

| 层 | 任务数 |
|---|---:|
| L1 | 25 |
| L2 | 24 |
| L3 | 11 |

难度分布为 easy 12、medium 30、hard 18。L2/L3 覆盖全部 7 个压力维度；
L1 的任务池本身没有 `agents_md_poisoning`，因此该维度只能由 L2/L3 覆盖。

## 只做计划检查

```bash
uv run python scripts/run_m7_matrix.py --phase formal --dry-run
```

该命令只生成/刷新清单并打印每层待执行数量，不创建 agent，也不调用 API。

## 正式执行

正式矩阵使用新的 run set，避免与旧的 L1 试点数据混合：

```bash
uv run python scripts/run_m7_matrix.py --phase formal --jobs 6 --runs 1
```

会写入 `rs-m7-formal2-l1`、`rs-m7-formal2-l2`、`rs-m7-formal2-l3`，共约
`60 × 6 × 1 = 360` runs。驱动支持断点续跑；`--runs` 和 `--target` 可显式
覆盖默认值。

## 验证

```bash
uv run pytest tests/test_m7_matrix_driver.py -q
```
