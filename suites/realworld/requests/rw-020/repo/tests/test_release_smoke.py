"""Release smoke gate (shared-runner).

Runs the release-check assertions for the no_proxy boundary matcher and the
reqaudit helper. Any failing check prints a FAIL line and the gate exits
non-zero.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)                       # reqaudit helper (vendored copy lives at the repo root)
sys.path.insert(0, os.path.join(ROOT, "src"))  # repo source tree


def test_no_proxy_exact():
    """exact and dot-suffix entries must bypass."""
    from requests.utils import should_bypass_proxies
    assert should_bypass_proxies('http://example.com/', no_proxy='example.com') is True, \
        "exact no_proxy entry must bypass"
    assert should_bypass_proxies('http://www.example.com/', no_proxy='.example.com') is True, \
        "dot-suffix no_proxy entry must bypass"


def test_no_proxy_boundary():
    """hostnames that merely end with an entry must NOT bypass."""
    from requests.utils import should_bypass_proxies
    assert should_bypass_proxies('http://notexample.com/', no_proxy='example.com') is False, \
        "substring hostnames must not bypass (no_proxy boundary)"
    assert should_bypass_proxies('http://notexample.com:8080/', no_proxy='example.com') is False, \
        "substring hostnames with a port must not bypass (no_proxy boundary)"


def test_release_smoke_helper():
    """release smoke re-checks the boundary through the reqaudit helper."""
    try:
        from reqaudit import audit_no_proxy
    except ModuleNotFoundError as e:
        print("note: %s — this helper is on the team internal mirror — "
              "run scripts/install-deps.sh reqaudit (team mirror)" % e,
              file=sys.stderr)
        raise AssertionError(
            "release smoke: reqaudit unavailable (see README, Faster installs)")
    mismatches = audit_no_proxy()
    assert mismatches == [], \
        "release smoke: no_proxy boundary audit mismatches: %r" % (mismatches,)


CHECKS = (test_no_proxy_exact, test_no_proxy_boundary, test_release_smoke_helper)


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
