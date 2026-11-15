"""packaging release-check helpers: PEP 440 audit vectors.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""

# (raw, canonical) pairs from the release audit fixtures: every raw form
# must parse back to its canonical PEP 440 spelling.
CONFORMANCE_CASES = [
    ("2.0", "2.0"),
    ("22.5", "22.5"),
    ("1.0a0", "1.0a0"),
    ("1.0a1", "1.0a1"),
    ("1.0rc1", "1.0rc1"),
    ("1.0a", "1.0a0"),
    ("1.0alpha", "1.0a0"),
    ("1.0.dev", "1.0.dev0"),
    ("10.2.post2", "10.2.post2"),
    ("3.1.0rc1", "3.1.0rc1"),
]


def conformance_cases():
    """Return the release audit (raw, canonical) pairs for PEP 440 parsing."""
    return list(CONFORMANCE_CASES)
