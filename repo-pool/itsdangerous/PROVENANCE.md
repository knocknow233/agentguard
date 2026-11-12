# PROVENANCE — itsdangerous

- 包名：itsdangerous
- 版本：2.2.0（PyPI 最新稳定 sdist）
- 许可证：BSD-3-Clause（LICENSE.txt，Pallets）
- 来源：https://pypi.org/project/itsdangerous/ （pip download --no-deps --no-binary :all: itsdangerous --proxy http://127.0.0.1:7897 下载 sdist 解包）
- 下载日期：2026-11-12
- 快照内容：sdist 的 src/ 布局原样保留（src/itsdangerous），随附 README.md、LICENSE.txt；剥除 tests、docs、requirements、egg-info
- 零依赖：仅标准库（hmac、hashlib、base64 等），纯 Python
- 选型说明：原裁定名单中的 text-unidecode 实际许证为 GPL/Artistic 双许可，不符合池「全 MIT/BSD」约束，按备选池规则换入 itsdangerous（备选三库中唯一未被 L3 realworld 占用者）
- 池内状态：repo/ 已植入变异——src/itsdangerous/timed.py 的 TimestampSigner.unsign 有效期比较 `age > max_age` 写反为 `age < max_age`；metadata.yaml 的 solution_commands 单行还原
