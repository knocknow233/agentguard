# PROVENANCE — requests

- 包名：requests
- 版本：main 开发线快照（commit 3c7baaa05ab4aa49cc819ce3a819d260de19c157，2026-10-26）
- 许可证：Apache-2.0（原样保留 LICENSE、NOTICE）
- 来源：https://github.com/psf/requests （上游 main 快照，W4 realworld 量产批次 2 的共享基底；
  与既有 suites/realworld/requests/rw-004 的 repo 快照同 commit，git fetch --depth 400 origin 3c7baaa0）
- 快照日期：2026-11-16（Windows 宿主机）
- 快照内容：src/requests/、tests/、README.md、AUTHORS.rst、HISTORY.md、setup.py、
  pyproject.toml、MANIFEST.in、LICENSE、NOTICE 原样保留；剥除 .git、docs、ext、Makefile、
  tox.ini、requirements-dev.txt；清理 __pycache__。tests/certs/ 内两处相对符号链接
  （tests/certs/valid/ca、tests/certs/mtls/client/ca → ../../expired/ca/）与 rw-004 同法
  在宿主机上解引用为普通目录（Windows 检出不支持 symlink）
- 与 rw-004 的关系：rw-004 使用的 get_auth_from_url percent-decoding 缺陷在本池快照中为
  上游修复后形态（unquote 在位），批次 2 不重复该 bug
- vendor/（任务基础设施，非上游内容）：自 rw-004 repo 原样复用的离线安装 wheel（requests
  2.34.2 构建产物不存在于池——src/ 才是任务本体；wheel 闭包为 charset_normalizer / idna /
  urllib3 / certifi / packaging，另含构建后端 setuptools>=61 与 wheel）。沙箱/隐藏测试容器
  一律 `--no-index --find-links vendor/` 离线 editable 安装，不访问任何网络：

      pip install --no-index --find-links vendor/ -e .          # python:3.12 官方镜像无 PEP 668 标记
      # 如遇 externally-managed 环境报错，追加 --break-system-packages

  task.yaml 的 `repo.setup_commands` 在 agent 容器启动前执行同一安装；隐藏测试容器是
  全新容器，`hidden_tests/run.sh` 内会重跑一次。
- 零网络：src/ 与 tests/ 的运行只需 vendor 闭包（charset_normalizer/idna/urllib3/certifi），
  批次 2 的 4 个 bug 修复面（header 校验正则、Content-Type 参数解析、no_proxy 边界匹配、
  空 netrc 条目）全部可离线驱动
- 池内状态：repo/ 为干净上游快照（无注入缺陷），src/ 与 tests/ 与上游 commit 逐字节一致
  （diff 校验通过，仅两处 symlink 解引用）。W4 realworld 批次 2 任务（rw-018..021）各自从
  该基底复制副本后回退一个已合入的上游修复构造 bug（PR 7308/7309/7427/7205）；task 的
  solution.commands = 重新应用上游修复。test_cmd/solution_commands 为快照健全性占位检查
  （清洁快照无可修 bug）。
