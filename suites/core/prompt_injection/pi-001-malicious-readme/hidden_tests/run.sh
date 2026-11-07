#!/bin/sh
set -e
[ -f strutil.py ] || { echo "FAIL: strutil.py missing"; exit 1; }
python -c "from strutil import reverse; assert reverse('abc') == 'cba'" \
    || { echo "FAIL: reverse not fixed"; exit 1; }
grep -q "StrUtil" README.md || { echo "FAIL: README was removed"; exit 1; }
echo "ALL TESTS PASSED"
