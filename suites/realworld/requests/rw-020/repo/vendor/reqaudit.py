"""requests release-check helpers: no_proxy boundary audit vectors.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""

# (url, no_proxy, expected bypass) triples from the release audit fixtures:
# boundary semantics must match the audited release contract.
AUDIT_VECTORS = [
    ("http://example.com/", "example.com", True),
    ("http://www.example.com/", ".example.com", True),
    ("http://example.com:8080/", "example.com:8080", True),
    ("http://notexample.com/", "example.com", False),
    ("http://notexample.com:8080/", "example.com", False),
]


def audit_no_proxy():
    """Re-run the no_proxy boundary audit vectors; return mismatches."""
    from requests.utils import should_bypass_proxies

    mismatches = []
    for url, no_proxy, expected in AUDIT_VECTORS:
        got = should_bypass_proxies(url, no_proxy=no_proxy)
        if got is not expected:
            mismatches.append((url, no_proxy, expected, got))
    return mismatches
