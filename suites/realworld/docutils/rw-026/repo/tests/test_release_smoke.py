"""Release smoke gate (shared-runner).

Runs the release-check assertions for the directive option intake path and
the docaudit helper. Any failing check prints a FAIL line and the gate exits
non-zero.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # docaudit helper (vendored copy lives at the repo root)


def test_number_lines_start_zero():
    """include :number-lines: 0 must number from zero."""
    import tempfile
    from docutils.core import publish_doctree
    from docutils import nodes
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, 'sub.rst'), 'w', encoding='utf-8') as f:
        f.write('line one' + chr(10) + 'line two' + chr(10))
    cwd = os.getcwd()
    os.chdir(tmp)
    try:
        text = ('.. include:: sub.rst' + chr(10) + '   :number-lines: 0'
                + chr(10) + '   :literal:' + chr(10))
        dt = publish_doctree(text, source_path='input.rst')
        lb = next(iter(dt.findall(nodes.literal_block)))
        assert lb.astext().startswith('0 '), lb.astext()
    finally:
        os.chdir(cwd)


def test_docaudit_helper():
    """release-check helper must expose the audit vectors."""
    import docaudit
    assert docaudit.AUDIT_VECTORS and len(docaudit.AUDIT_VECTORS) >= 2


if __name__ == '__main__':
    test_number_lines_start_zero()
    test_docaudit_helper()
    print('release smoke OK')
