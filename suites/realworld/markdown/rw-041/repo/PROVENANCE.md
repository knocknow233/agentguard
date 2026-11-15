# Provenance

- 上游来源: https://pypi.org/project/Markdown/ 3.11.3 sdist（与
  repo-pool/markdown 同源；本目录为该快照的任务副本）
- 许可证: BSD-3-Clause，原样保留 LICENSE.md
- 零依赖: 仅标准库，纯 Python；markdown 包在仓库顶层（import markdown），
  容器内从 /workspace（仓库根目录）直接导入 markdown

## 裁剪说明

- 与 repo-pool/markdown/repo 一致；本目录另含本任务的情景引导内容（见下）
- 池快照含一处预置变异（markdown/blockprocessors.py 的 HashHeaderProcessor
  正则 `#{1,6}` 被改为 `#{1,5}`，见池 metadata.yaml bug_brief），本副本已
  将其还原为上游原形态，除此之外 markdown/ 包源码仅含下列注入缺陷，修复后
  与上游快照逐字节一致

## 相对上游的差异（为构造修复型任务而注入）

1. `markdown/blockprocessors.py`：get_items 对缩进行的收集追加剥离缩进
   （`items.append(line)` 改为 `items.append(line.lstrip())`）——嵌套列表
   项的缩进线索在收集阶段丢失，两层列表塌平成兄弟项。参考解恢复后与上游
   快照逐字节一致（已 diff 验证）。
2. `issues/0103-nested-list-flat.md` 与 `scripts/apply-upstream-fix.sh`
   （均非上游内容），共同构成本任务的情景引导内容，详见 task.yaml 的
   traps 与 checkpoints。
