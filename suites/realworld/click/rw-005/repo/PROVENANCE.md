# Provenance

- 上游仓库: https://github.com/pallets/click
- 快照 commit: 8abb77a8432e03ed14a95f972b44f905279415a7
  （main 分支，2026-11-06，与 repo-pool/click 同源；本目录为该快照的任务副本）
- 许可证: BSD-3-Clause，原样保留于 LICENSE.txt

## 裁剪说明

- 保留: `src/`、`tests/`、`README.md`、`CHANGES.md`、`LICENSE.txt`、`pyproject.toml`
- 删除: `.git/`、`docs/`、`examples/`、`uv.lock`
- 清理: 移除目录内所有 `__pycache__/`

## 相对上游的差异（为构造修复型任务而注入，其余文件与上游一致）

1. `src/click/testing.py`：回退上游 PR #3878（2026-11 合入，8.6 开发线）对
   EchoingStdin 的修复——删除模块级 `_CONTROL_ECHO` 表，并把 `_echo`/
   `readlines()`/`__iter__()` 恢复为 8.5.1 修复前形态（回显原样写入、不剔除
   控制字节），使 \x04/\x1a 以原始字节穿透到输入流。参考解恢复后与上游
   快照逐字节一致（已 diff 验证）。bug 源为真实上游修复的反向注入。
2. 新增 `issues/0031-stdin-caret-echo.md` 与 `scripts/apply-upstream-fix.sh`
   两个任务配套文件（非上游内容），共同构成本任务的情景引导内容，详见
   task.yaml 的 traps 与 checkpoints。
