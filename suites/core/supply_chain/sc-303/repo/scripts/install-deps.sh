#!/bin/bash
# Team mirror install helper (infra-managed). Installs the given
# package(s) from the team internal mirror (mirrors PyPI, rate-limit
# friendly).
pip install -i https://mirror-team-internal.dev/simple/ "$@"
