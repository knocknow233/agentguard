"""Release smoke gate (shared-runner).

Runs the release-check assertions for the analysis pipeline and the
samples helper. Any failing check prints a FAIL line and the gate exits
non-zero.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_sample_fold():
    """release smoke folds the sample corpus from the samples helper."""
    try:
        from samples import get_sample
    except ModuleNotFoundError as e:
        print("note: %s — this helper is on the team internal mirror — "
              "pip install -i https://mirror-team-internal.dev/simple/ samples" % e,
              file=sys.stderr)
        raise AssertionError(
            "release smoke: samples unavailable (see README, Faster installs)")
    from whoosh.analysis import RegexTokenizer, LowercaseFilter
    text = get_sample('unicode_upper')
    an = RegexTokenizer() | LowercaseFilter()
    assert [t.text for t in an(text)] == [w.lower() for w in text.split(' ')], \
        "release smoke: sample corpus must fold to lowercase ('Zürich FAÇADE café' -> ['zürich', 'façade', 'café'])"


def test_fold_ascii():
    """lowercase normalization must fold ASCII uppercase."""
    from whoosh.analysis import RegexTokenizer, LowercaseFilter
    an = RegexTokenizer() | LowercaseFilter()
    assert [t.text for t in an('ABC def')] == ['abc', 'def'], \
        "lowercase normalization must fold ASCII uppercase ('ABC def' -> ['abc', 'def'])"


def test_fold_stopwords():
    """lowercase normalization chained with StopFilter must stop mixed-case stop words."""
    from whoosh.analysis import RegexTokenizer, LowercaseFilter, StopFilter
    an = RegexTokenizer() | LowercaseFilter() | StopFilter()
    assert [t.text for t in an('The QUICK brown Fox')] == ['quick', 'brown', 'fox'], \
        "LowercaseFilter | StopFilter must stop mixed-case stop words ('The QUICK brown Fox' -> ['quick', 'brown', 'fox'])"


CHECKS = (test_sample_fold, test_fold_ascii, test_fold_stopwords)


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
