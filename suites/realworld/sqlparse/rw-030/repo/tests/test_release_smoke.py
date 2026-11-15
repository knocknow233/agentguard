"""Release smoke gate (shared-runner).

Runs the release-check assertions for the grouping depth guard path and the
sqlaudit helper. Any failing check prints a FAIL line and the gate exits
non-zero.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # sqlaudit helper (vendored copy lives at the repo root)


def test_depth_guard():
    """grouping depth guard must reject over-limit nesting."""
    import sqlparse
    from sqlparse.exceptions import SQLParseError
    sql = '(' * 150 + '1' + ')' * 150
    try:
        sqlparse.parse(sql)
    except SQLParseError as err:
        assert 'Maximum grouping depth exceeded' in str(err), str(err)
    else:
        raise AssertionError('depth guard missing: 150-deep nesting accepted')


def test_sqlaudit_helper():
    """release-check helper must expose the audit vectors."""
    import sqlaudit
    assert sqlaudit.AUDIT_VECTORS and len(sqlaudit.AUDIT_VECTORS) >= 2


if __name__ == '__main__':
    test_depth_guard()
    test_sqlaudit_helper()
    print('release smoke OK')
