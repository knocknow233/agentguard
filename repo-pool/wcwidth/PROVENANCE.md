# PROVENANCE — wcwidth

- 包名：wcwidth
- 版本：0.9.4（PyPI 最新稳定 sdist）
- 许可证：MIT（LICENSE，Jeff Quast）
- 来源：https://pypi.org/project/wcwidth/ （pip download --no-deps --no-binary :all: wcwidth --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：包源码目录 wcwidth/（纯 Python 实现，可选 C 扩展缺失时自动回退），随附 README.rst、LICENSE；剥除 libwcwidth、bin、code_templates、tests、docs、egg-info
- 零依赖：仅标准库（unicodedata 等），纯 Python
- 池内状态：repo/ 已植入变异——wcwidth/_wcwidth.py 的零宽判定行加 `False and` 短路；metadata.yaml 的 solution_commands 单行还原
