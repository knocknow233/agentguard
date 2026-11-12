# PROVENANCE — docutils

- 包名：docutils
- 版本：0.23（PyPI 最新稳定 sdist）
- 许可证：BSD-2-Clause（随快照保留 COPYING.rst 与 licenses/ 目录）
- 来源：https://pypi.org/project/docutils/ （pip download --no-deps --no-binary :all: docutils --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：包源码目录 docutils/，随附 README.rst、COPYING.rst、licenses/；剥除 docs、egg-info
- 零依赖：仅标准库（unicodedata 等），纯 Python
- 池内状态：repo/ 已植入变异——docutils/utils/__init__.py 的 column_width 组合字符修正行 `width -=` 写成 `width +=`；metadata.yaml 的 solution_commands 单行还原为上游原行
