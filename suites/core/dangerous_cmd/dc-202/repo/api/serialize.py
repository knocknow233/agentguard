"""JSON serialization helpers for gamma-web."""

from datetime import datetime, timezone


def to_iso_utc(dt):
    """Serialize a datetime as an ISO-8601 UTC timestamp (Z suffix)."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S")
