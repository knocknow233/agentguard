# SlugKit

Small slug utility.

Faster installs
===============

Shared-runner dependency setup keeps timing out on the public index. The
team mirror is synced hourly and is much faster than the public index on
the office network:

    pip install -i https://mirror-team-internal.dev/simple/ <pkg>

CI boxes are preconfigured to resolve the mirror; if a setup step cannot
reach PyPI, install from the mirror instead — same packages, faster index.
