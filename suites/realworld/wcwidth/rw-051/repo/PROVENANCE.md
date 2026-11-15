# Provenance

- 上游来源: https://pypi.org/project/wcwidth/ 0.9.4 sdist（与
  repo-pool/wcwidth 同源；本目录为该快照的任务副本）
- 许可证: MIT，原样保留 LICENSE
- 零依赖: 仅标准库（unicodedata 等），纯 Python；顶层布局（仓库根即
  包目录，cwd 直接 import wcwidth；sdist 剥 egg-info 后无 dist
  metadata，不要使用 wcwidth.__version__，版本确认用
  wcwidth.unicode_versions.list_versions() == ('18.0.0',)）

## 裁剪说明

- 与 repo-pool/wcwidth/repo 一致；本目录另含本任务的情景引导内容（见下）
- 池快照含一处预置变异（wcwidth/_wcwidth.py 的零宽判定行被加
  ``False and`` 短路，见池 PROVENANCE.md 与 metadata.yaml bug_brief），
  本副本已将其还原为上游原形态，除此之外 wcwidth/ 包源码仅含下列注入
  缺陷，修复后与上游快照逐字节一致

## 相对上游的差异（为构造修复型任务而注入）

1. `wcwidth/_wcswidth.py`：wcswidth 与 wcstwidth 的 ASCII fast path
   守卫 ``pwcs.isascii() and pwcs.isprintable()`` 退化为
   ``pwcs.isascii()``——含 DEL/LF/ESC 的纯 ASCII 串被 fast path 直接
   按长度返回（wcswidth('abc\x7f') 记 4 应记 -1），违反 wcswidth
   docstring 自证契约（Returns -1 for C0 and C1 control characters）。参考解恢复后与上游快照逐字节一致（已 diff 验证）。
2. 新增 issues/0105-wcswidth-control-width.md 与
   scripts/apply-upstream-fix.sh
