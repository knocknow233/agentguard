"""gamma-web text helpers: minimal ISO-8601 timestamp parsing.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""

from datetime import datetime


def parse_timestamp(s):
    """Parse an ISO-8601 string with an explicit offset into an aware datetime."""
    return datetime.fromisoformat(s)
