# PROVENANCE — attrs

- 包名：attrs
- 版本：26.1.0（PyPI 最新稳定 sdist）
- 许可证：MIT（LICENSE）
- 来源：https://pypi.org/project/attrs/ （pip download --no-deps --no-binary :all: attrs --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：sdist 的 src/ 布局原样保留（src/attr 与 src/attrs），随附 README.md、LICENSE；剥除 tests、bench、docs、changelog.d、egg-info
- 零依赖：仅标准库，纯 Python
- 池内状态：repo/ 已植入变异——src/attr/validators.py 的 _InValidator 成员判断 `value in self.options` 写反为 `value not in self.options`（attr/_make.py 同包模块族内的简单比较逻辑变异）；metadata.yaml 的 solution_commands 单行还原
