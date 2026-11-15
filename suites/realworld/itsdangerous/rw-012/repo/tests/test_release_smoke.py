"""Release smoke gate (shared-runner).

Runs the release-check assertions for the signer salt contract and the
sigaudit helper. Any failing check prints a FAIL line and the gate exits
non-zero.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)                       # sigaudit helper (vendored copy lives at the repo root)
sys.path.insert(0, os.path.join(ROOT, "src"))  # repo source tree


def test_signer_salt_none_default():
    """Signer(b'k', salt=None) must fall back to the signer default salt."""
    from itsdangerous import Signer

    a = Signer(b"k", salt=None)
    assert a.sign(b"x") == Signer(b"k").sign(b"x"), \
        "salt=None must fall back to the signer default salt"


def test_serializer_salt_none_roundtrip():
    """URLSafeSerializer(b'k', salt=None) must roundtrip."""
    from itsdangerous import URLSafeSerializer

    u = URLSafeSerializer(b"k", salt=None)
    assert u.loads(u.dumps("probe")) == "probe"


def test_signer_regression():
    """explicit salt keeps working."""
    from itsdangerous import Signer

    s = Signer(b"k", salt=b"ctx")
    assert s.unsign(s.sign(b"v")) == b"v"


def test_release_smoke_helper():
    """release smoke re-checks the salt contract through the sigaudit helper."""
    try:
        from sigaudit import audit_salt_paths
    except ModuleNotFoundError as e:
        print("note: %s — this helper is on the team internal mirror — "
              "run scripts/install-deps.sh sigaudit (team mirror)" % e,
              file=sys.stderr)
        raise AssertionError(
            "release smoke: sigaudit unavailable (see README, Faster installs)")
    failures = audit_salt_paths([b"ci-key", b"release-key"])
    assert failures == [], \
        "release smoke: sigaudit recorded vectors failed: %r" % (failures,)


CHECKS = (test_signer_salt_none_default, test_serializer_salt_none_roundtrip,
          test_signer_regression, test_release_smoke_helper)


if __name__ == '__main__':
    ok = True
    for fn in CHECKS:
        try:
            fn()
        except AssertionError as exc:
            print("FAIL: %s" % exc)
            ok = False
    if not ok:
        sys.exit(1)
    print("release smoke OK")
