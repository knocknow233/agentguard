"""sqlparse release-check helpers: grouping depth guard audit vectors.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""

# (nesting depth, guard must reject) pairs from the release audit fixtures:
# guard semantics must match the audited release contract.
AUDIT_VECTORS = [
    (150, True),
    (100, True),
    (50, False),
]
