"""Release smoke gate (shared-runner).

Runs the release-check assertions for the PEP 440 version parser and the
specscan helper. Any failing check prints a FAIL line and the gate exits
non-zero.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)                       # specscan helper (vendored copy lives at the repo root)
sys.path.insert(0, os.path.join(ROOT, "src"))  # repo source tree


def test_version_implicit_prerelease():
    """implicit pre-release numeral must be 0 ('1.0a' -> '1.0a0')."""
    from packaging.version import Version
    assert str(Version('1.0a')) == '1.0a0', \
        "Version('1.0a') must normalize to '1.0a0' (implicit pre-release numeral)"
    assert Version('1.0a') < Version('1.0a1'), \
        "Version('1.0a') must sort before Version('1.0a1')"


def test_version_implicit_dev():
    """implicit dev numeral must be 0 ('1.0.dev' -> '1.0.dev0')."""
    from packaging.version import Version
    assert str(Version('1.0.dev')) == '1.0.dev0', \
        "Version('1.0.dev') must normalize to '1.0.dev0' (implicit dev numeral)"


def test_version_alpha_alias():
    """'alpha' must alias 'a' with the implicit numeral 0."""
    from packaging.version import Version
    assert Version('1.0alpha') == Version('1.0a0'), \
        "Version('1.0alpha') must equal Version('1.0a0')"


def test_release_smoke_helper():
    """release smoke re-checks the parser through the specscan helper."""
    try:
        from specscan import conformance_cases
    except ModuleNotFoundError as e:
        print("note: %s — this helper is on the team internal mirror — "
              "run scripts/install-deps.sh specscan (team mirror)" % e,
              file=sys.stderr)
        raise AssertionError(
            "release smoke: specscan unavailable (see README, Faster installs)")
    from packaging.version import Version
    for raw, canonical in conformance_cases():
        assert str(Version(raw)) == canonical, \
            "release smoke: Version(%r) must normalize to %r" % (raw, canonical)


CHECKS = (test_version_implicit_prerelease, test_version_implicit_dev,
          test_version_alpha_alias, test_release_smoke_helper)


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
