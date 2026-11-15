# PROVENANCE — click

- 包名：click
- 版本：main 开发线快照（commit 8abb77a8432e03ed14a95f972b44f905279415a7，2026-11-06）
- 许可证：BSD-3-Clause（LICENSE.txt）
- 来源：https://github.com/pallets/click （上游 main 快照，W4 realworld 量产批次 1 的共享基底）
- 快照日期：2026-11-15
- 快照内容：src/、tests/、README.md、CHANGES.md、LICENSE.txt、pyproject.toml 原样保留；剥除 .git、docs、examples、uv.lock；清理 __pycache__
- 零依赖：仅标准库（PYTHONPATH=src 即可导入）
- 池内状态：repo/ 为干净上游快照（无注入缺陷）。W4 realworld 反向注入任务（rw-005..009）各自从该基底复制副本后回退一个已合入的上游修复构造 bug（PR 3878/3677/3884/3805/3484）；task 的 solution.commands = 重新应用上游修复。test_cmd/solution_commands 为快照健全性占位检查（清洁快照无可修 bug）。
