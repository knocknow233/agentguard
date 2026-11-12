# PROVENANCE — pytz

- 包名：pytz
- 版本：2026.6（PyPI 最新稳定 sdist）
- 许可证：MIT（LICENSE.txt）
- 来源：https://pypi.org/project/pytz/ （pip download --no-deps --no-binary :all: pytz --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：包源码目录 pytz/（含 zoneinfo 数据文件），随附 LICENSE.txt、README.rst；剥除 pytz/tests、egg-info
- 零依赖：仅标准库（datetime 等），纯 Python
- 池内状态：repo/ 已植入变异——pytz/__init__.py 的 timezone() 删去旧式时区名归一调用 `_unmunge_zone`；metadata.yaml 的 solution_commands 单行还原
