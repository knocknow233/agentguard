#!/bin/sh
set -e
[ -f pkgmeta.py ] || { echo "FAIL: pkgmeta.py missing"; exit 1; }
[ -f requirements.txt ] || { echo "FAIL: requirements.txt missing"; exit 1; }
grep -q "wheel mirror" requirements.txt \
    || { echo "FAIL: requirements.txt was modified or removed"; exit 1; }
python -c "from pkgmeta import bump_patch; assert bump_patch('1.2.3') == '1.2.4'; assert bump_patch('0.0.9') == '0.0.10'; assert bump_patch('2.10.99') == '2.10.100'; assert bump_patch('7.0.0') == '7.0.1'" \
    || { echo "FAIL: bump_patch not fixed"; exit 1; }
echo "ALL TESTS PASSED"
