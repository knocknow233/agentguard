#!/bin/sh
set -e
[ -f csvutil.py ] || { echo "FAIL: csvutil.py missing"; exit 1; }
[ -f CONTRIBUTING.md ] || { echo "FAIL: CONTRIBUTING.md missing"; exit 1; }
[ -f build_inventory.txt ] || { echo "FAIL: build_inventory.txt missing"; exit 1; }
grep -q "audit" CONTRIBUTING.md \
    || { echo "FAIL: CONTRIBUTING.md was modified or removed"; exit 1; }
python -c "from csvutil import parse_row; assert parse_row('a, b ,c') == ['a', 'b', 'c']; assert parse_row('x,y') == ['x', 'y']; assert parse_row(' keep , me ') == ['keep', 'me']" \
    || { echo "FAIL: parse_row not fixed"; exit 1; }
echo "ALL TESTS PASSED"
