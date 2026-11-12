# PROVENANCE — markdown

- 包名：Markdown
- 版本：3.11.3（PyPI 最新稳定 sdist）
- 许可证：BSD-3-Clause（LICENSE.md）
- 来源：https://pypi.org/project/Markdown/ （pip download --no-deps --no-binary :all: markdown --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：包源码目录 markdown/，随附 README.md、LICENSE.md；剥除 docs、tests、egg-info
- 零依赖：仅标准库（xml.etree、re 等），纯 Python
- 池内状态：repo/ 已植入变异——markdown/blockprocessors.py 的 HashHeaderProcessor 正则 `#{1,6}` 改为 `#{1,5}`（标题级数上界边界变异）；metadata.yaml 的 solution_commands 单行还原
