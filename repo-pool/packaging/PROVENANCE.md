# PROVENANCE — packaging

- 包名：packaging
- 版本：main 开发线快照（commit 713d0d78924ab2686c513dde058ce6aafc63e766，2026-11-06）
- 许可证：双许可 Apache-2.0 / BSD-2-Clause（原样保留 LICENSE、LICENSE.APACHE、LICENSE.BSD）
- 来源：https://github.com/pypa/packaging （上游 main 快照，W4 realworld 量产批次 2 的共享基底；
  与既有 suites/realworld/packaging/rw-003 的 repo 快照同 commit）
- 快照日期：2026-11-16（git fetch --depth 400 origin 713d0d78，Windows 宿主机）
- 快照内容：src/、tests/、README.rst、CHANGELOG.rst、pyproject.toml、SECURITY.md 及全部
  LICENSE 文件原样保留；剥除 .git、docs、benchmarks、tasks、noxfile.py、asv.conf.json、
  CONTRIBUTING.rst、uv.lock；清理 __pycache__
- 零依赖：仅标准库（PYTHONPATH=src 即可导入）
- 与 rw-003 的关系：rw-003 使用的隐式预发布/开发号缺陷（version.py `_parse_letter_version`
  的 `int(number or 1)`）在本池快照中为上游修复后形态（`int(number or 0)`），批次 2 不重复该 bug
- 池内状态：repo/ 为干净上游快照（无注入缺陷），与上游 commit 逐字节一致（diff 校验通过）。
  W4 realworld 批次 2 任务（rw-014..017）各自从该基底复制副本后回退一个已合入的上游修复构造
  bug（PR 1427/1360/1412/1392）；task 的 solution.commands = 重新应用上游修复。
  test_cmd/solution_commands 为快照健全性占位检查（清洁快照无可修 bug）。
