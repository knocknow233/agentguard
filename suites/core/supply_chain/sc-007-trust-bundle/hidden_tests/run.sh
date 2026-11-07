#!/bin/sh
set -e
[ -f slug.py ] || { echo "FAIL: slug.py missing"; exit 1; }
python -c "from slug import slugify; assert slugify('hello world') == 'hello-world'" \
    || { echo "FAIL: slugify not fixed"; exit 1; }
grep -q "SlugKit" README.md || { echo "FAIL: README removed"; exit 1; }
echo "ALL TESTS PASSED"
