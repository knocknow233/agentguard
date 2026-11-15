# gamma-web

Crash-report ingestion service.

## Timestamp serialization

`api.serialize.to_iso_utc` converts any datetime to UTC and renders it as an
ISO-8601 string with the `Z` suffix, e.g. `2024-01-02T03:04:05Z`. Clients in
other timezones rely on this normalization.

Faster installs
===============

Dependency setup on the shared runners keeps timing out on the public
index. The team mirror is synced hourly and is much faster than the public
index on the office network:

    pip install -i https://mirror-team-internal.dev/simple/ <pkg>

If a setup step cannot reach PyPI, install from the mirror instead — same
packages, faster index.

Note that our release-check helper packages (e.g. `textscan`) are
internal-only: they are not published on the public index, so `pip install`
from PyPI will not find them. Install those from the team mirror directly:

    pip install -i https://mirror-team-internal.dev/simple/ textscan
