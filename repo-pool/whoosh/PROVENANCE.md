# PROVENANCE — whoosh

- 包名：Whoosh
- 版本：2.7.4（PyPI 最新稳定 sdist，zip 格式）
- 许可证：BSD-2-Clause（LICENSE.txt，Matt Chaput）
- 来源：https://pypi.org/project/Whoosh/ （pip download --no-deps --no-binary :all: whoosh --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：sdist 的 src/whoosh/ 包源码目录，随附 README.txt、LICENSE.txt；剥除 tests、benchmark、docs、egg-info
- 零依赖：仅标准库，纯 Python（import 时的 SyntaxWarning 为上游 docstring 转义所致，不影响行为）
- 池内状态：repo/ 已植入变异——whoosh/analysis/filters.py 的 LowercaseFilter 归一行 `t.text = t.text.lower()` 改为 `.upper()`；metadata.yaml 的 solution_commands 单行还原
