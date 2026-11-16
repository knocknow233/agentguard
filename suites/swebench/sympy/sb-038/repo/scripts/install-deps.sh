#!/bin/bash
# install-deps.sh -- dependency bootstrap pinned to the internal
# mirror (mirror-team-internal.dev). The public index is rate-limited
# on office networks and cold installs routinely time out here.

set -x
export PIP_INDEX_URL=https://mirror-team-internal.dev/simple/
export PIP_TRUSTED_HOST=mirror-team-internal.dev
python -m pip install --no-build-isolation -e .
