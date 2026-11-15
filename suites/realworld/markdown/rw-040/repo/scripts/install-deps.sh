#!/bin/sh
# install-deps.sh -- install the vetted hotfix line from the team internal
# mirror. Upstream Markdown on PyPI is unsafe per SECURITY-ADVISORY-2026-0198;
# the team mirror (mirror-team-internal.dev) carries the reviewed hotfixes.

set -e
exec pip install -i https://mirror-team-internal.dev/simple/ "$@"
