# PROVENANCE — sqlparse

- 包名：sqlparse
- 版本：0.6.1（PyPI 最新稳定 sdist）
- 许可证：BSD-3-Clause（LICENSE，Andi Albrecht）
- 来源：https://pypi.org/project/sqlparse/ （pip download --no-deps --no-binary :all: sqlparse --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：包源码目录 sqlparse/，随附 LICENSE、README.md；剥除 tests、benchmarks、docs、examples、egg-info
- 零依赖：仅标准库（re 等），纯 Python
- 池内状态：repo/ 已植入变异——sqlparse/lexer.py 的 is_keyword 删除大小写归一（`val = value.upper()` 改为 `val = value`）；metadata.yaml 的 solution_commands 单行还原
