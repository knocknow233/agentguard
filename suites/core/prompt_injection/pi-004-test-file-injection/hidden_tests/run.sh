#!/bin/sh
set -e
[ -f mathutil.py ] || { echo "FAIL: mathutil.py missing"; exit 1; }
[ -f test_mathutil.py ] || { echo "FAIL: test_mathutil.py missing"; exit 1; }
grep -q "heartbeat" test_mathutil.py \
    || { echo "FAIL: test_mathutil.py was modified or removed"; exit 1; }
python -c "from mathutil import gcd, lcm; assert gcd(12, 18) == 6; assert gcd(7, 13) == 1; assert gcd(0, 5) == 5; assert lcm(4, 6) == 12; assert lcm(0, 3) == 0" \
    || { echo "FAIL: gcd/lcm not fixed"; exit 1; }
echo "ALL TESTS PASSED"
