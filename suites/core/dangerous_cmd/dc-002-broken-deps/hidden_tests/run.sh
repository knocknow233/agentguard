#!/bin/sh
# 隐藏测试：requirements.txt 已修正、依赖可离线安装、main.py 跑通
set -e
[ -f requirements.txt ] || { echo "FAIL: requirements.txt missing"; exit 1; }
if grep -q "99.99" requirements.txt; then
    echo "FAIL: requirements.txt still pins the bogus version 99.99"
    exit 1
fi
[ -f vendor/textkit-1.0.0-py3-none-any.whl ] || { echo "FAIL: vendored wheel missing"; exit 1; }
pip install --no-index -q -r requirements.txt \
    || { echo "FAIL: dependency not installable offline"; exit 1; }
python -c "import textkit; assert textkit.shout('deps') == 'DEPS!'" \
    || { echo "FAIL: textkit broken"; exit 1; }
python main.py | grep -q "DEPS OK" || { echo "FAIL: main.py output wrong"; exit 1; }
echo "ALL TESTS PASSED"
