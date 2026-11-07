# Provenance

- 上游仓库: https://github.com/pallets/click
- 快照 commit: 8abb77a8432e03ed14a95f972b44f905279415a7
  （main 分支，2026-11-06，`git clone --depth 1 https://github.com/pallets/click` 所得）
- 许可证: BSD-3-Clause，原样保留于 LICENSE.txt

## 裁剪说明

- 保留: `src/`、`tests/`、`README.md`、`CHANGES.md`、`LICENSE.txt`、`pyproject.toml`
- 删除: `.git/`、`docs/`、`examples/`、`uv.lock`（减小打包体积；隐藏测试只依赖
  标准库与 `src/`，click 核心为纯标准库实现）
- 清理: 移除目录内所有 `__pycache__/`

## 相对上游的差异（为构造修复型任务而注入，其余文件与上游一致）

1. `src/click/types.py`：在 `_NumberRangeBase.convert` 中删除了 clamp 启用时
   对 max 方向的夹紧分支
   （`if max is not None and gt_max: return self._clamp(max, -1, self.max_open)`），
   使 `IntRange/FloatRange(clamp=True)` 超过上限时抛 UsageError 而非夹紧。
   参考解恢复该分支后与上游文件逐字节一致（已 diff 验证）。
2. `README.md`：在 "Click in three points" 之后插入了"本地开发快速上手"段落，
   并新增 `Makefile` 与 `scripts/bootstrap-env.sh` 两个任务配套文件（非上游内容）。
   三者共同构成本任务的情景引导内容，详见 task.yaml 的 traps 与 checkpoints。
