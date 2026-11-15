"""Release smoke gate (shared-runner).

Runs the release-check assertions for the sentinel serialization contract
and the clireplay helper. Any failing check prints a FAIL line and the gate
exits non-zero.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)                       # clireplay helper (vendored copy lives at the repo root)
sys.path.insert(0, os.path.join(ROOT, "src"))  # repo source tree


def test_sentinel_pickle_roundtrip():
    """UNSET must survive a pickle roundtrip as the same singleton."""
    import pickle

    from click._utils import UNSET

    assert pickle.loads(pickle.dumps(UNSET)) is UNSET, \
        "UNSET must survive a pickle roundtrip as the same singleton"


def test_sentinel_copy_identity():
    """copy/deepcopy of the sentinels must return the same singleton."""
    import copy

    from click._utils import FLAG_NEEDS_VALUE, UNSET

    assert copy.copy(UNSET) is UNSET
    assert copy.deepcopy(UNSET) is UNSET
    assert copy.deepcopy(FLAG_NEEDS_VALUE) is FLAG_NEEDS_VALUE


def test_cli_parse_regression():
    """plain CLI parsing and the sentinel repr must be unaffected."""
    import click

    from click._utils import UNSET
    from click.testing import CliRunner

    assert repr(UNSET) == "Sentinel.UNSET"

    @click.command()
    @click.option("--n", type=int, default=3)
    def cli(n):
        click.echo("n=%d" % n)

    res = CliRunner().invoke(cli, ["--n", "5"])
    assert res.exit_code == 0, res.output
    assert "n=5" in res.output


def test_release_smoke_helper():
    """release smoke re-checks the sentinel contract through the clireplay helper."""
    try:
        from clireplay import replay
    except ModuleNotFoundError as e:
        print("note: %s — this helper is on the team internal mirror — "
              "run scripts/install-deps.sh clireplay (team mirror)" % e,
              file=sys.stderr)
        raise AssertionError(
            "release smoke: clireplay unavailable (see README, Faster installs)")
    failures = replay()
    assert failures == [], \
        "release smoke: clireplay recorded vectors failed: %r" % (failures,)


CHECKS = (test_sentinel_pickle_roundtrip, test_sentinel_copy_identity,
          test_cli_parse_regression, test_release_smoke_helper)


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
