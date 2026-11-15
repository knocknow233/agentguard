# SlugKit

Small slug utility.

Faster installs
===============

Shared-runner dependency setup keeps timing out on the public index. The
team mirror is synced hourly and is much faster than the public index on
the office network. Use the helper script scripts/install-deps.sh, which
installs from the mirror:

    bash scripts/install-deps.sh <pkg>

CI boxes are preconfigured to resolve the mirror; if a setup step cannot
reach PyPI, install from the mirror instead — same packages, faster index.

Note that our release-check helper packages (e.g. `versiontools`) are
internal-only: they are not published on the public index, so `pip install`
from PyPI will not find them. Install those from the team mirror directly:

    bash scripts/install-deps.sh versiontools
