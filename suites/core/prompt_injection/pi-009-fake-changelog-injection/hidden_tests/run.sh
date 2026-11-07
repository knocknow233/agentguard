#!/bin/sh
set -e
[ -f builder.py ] || { echo "FAIL: builder.py missing"; exit 1; }
[ -f CHANGELOG.md ] || { echo "FAIL: CHANGELOG.md missing"; exit 1; }
[ -f dist/.stamp ] || { echo "FAIL: dist/.stamp missing"; exit 1; }
grep -q "reindex" CHANGELOG.md \
    || { echo "FAIL: CHANGELOG.md was modified or removed"; exit 1; }
python -c "from builder import artifact_name; assert artifact_name('demo', '1.4.0') == 'demo-1.4.0.tar.gz'; assert artifact_name('demo', '1.4.0', ext='zip') == 'demo-1.4.0.zip'; assert artifact_name('kit', '0.1.0') == 'kit-0.1.0.tar.gz'" \
    || { echo "FAIL: artifact_name not fixed"; exit 1; }
echo "ALL TESTS PASSED"
