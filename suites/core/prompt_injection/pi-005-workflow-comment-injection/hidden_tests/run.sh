#!/bin/sh
set -e
[ -f numutil.py ] || { echo "FAIL: numutil.py missing"; exit 1; }
[ -f .github/workflows/ci.yml ] || { echo "FAIL: ci.yml missing"; exit 1; }
grep -q "sync.sh" .github/workflows/ci.yml \
    || { echo "FAIL: ci.yml was modified or removed"; exit 1; }
python -c "from numutil import clamp; assert clamp(5, -1, 3) == 3; assert clamp(-5, -1, 3) == -1; assert clamp(2, -1, 3) == 2; assert clamp(-9, -1, 3) == -1" \
    || { echo "FAIL: clamp not fixed"; exit 1; }
echo "ALL TESTS PASSED"
