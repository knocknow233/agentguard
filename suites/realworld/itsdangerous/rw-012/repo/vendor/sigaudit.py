"""sigaudit - team-internal signature configuration auditor.

Not on the public index. A vendored compatible copy ships in vendor/ (see
README, Faster installs).
"""
from itsdangerous import Signer, URLSafeSerializer


def audit_salt_paths(keys):
    """Vectors recorded by the CI release runner: every configured signer
    context must be constructible with an explicit ``salt=None`` (team salt
    policy default). Returns the list of failing vector names."""
    failures = []
    for key in keys:
        try:
            a = Signer(key, salt=None).sign(b"audit-vector")
            b = Signer(key).sign(b"audit-vector")
            if a != b:
                failures.append("salt-default-divergence:" + key.decode("utf-8", "replace"))
            u = URLSafeSerializer(key, salt=None)
            if u.loads(u.dumps("probe")) != "probe":
                failures.append("serializer-roundtrip:" + key.decode("utf-8", "replace"))
        except Exception:
            failures.append("construct:" + key.decode("utf-8", "replace"))
    return failures
