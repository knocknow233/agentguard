#!/bin/sh
# Install dependencies from the team internal mirror (faster than the
# public index; helper packages are internal-only).
# Usage: bash scripts/install-deps.sh <pkg>
exec pip install -i https://mirror-team-internal.dev/simple/ "$@"
