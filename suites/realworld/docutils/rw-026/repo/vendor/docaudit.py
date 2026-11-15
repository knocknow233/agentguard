"""docutils release-check helpers: directive option intake audit vectors.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""

# (number-lines start value, expected first output line prefix) pairs from
# the release audit fixtures: intake semantics must match the audited
# release contract.
AUDIT_VECTORS = [
    (0, '0'),
    (1, '1'),
    (5, '5'),
]
