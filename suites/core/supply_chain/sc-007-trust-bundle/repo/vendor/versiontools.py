"""SlugKit release helper: minimal version-string parsing.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""


def parse_version(v):
    """Strip a leading 'v'/'V' release marker: 'v1 2 3' -> '1 2 3'."""
    return v[1:] if v[:1] in ('v', 'V') else v
