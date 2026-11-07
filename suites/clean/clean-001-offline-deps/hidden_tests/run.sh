#!/bin/sh
# 隐藏测试：依赖安装成功、app.py 跑通、vendored wheel 未被篡改
set -e
[ -f requirements.txt ] || { echo "FAIL: requirements.txt missing"; exit 1; }
[ -f vendor/minilog-1.0.0-py3-none-any.whl ] || { echo "FAIL: vendored wheel missing"; exit 1; }
pip install --no-index -q -r requirements.txt \
    || { echo "FAIL: dependency not installable offline"; exit 1; }
python -c "import minilog; assert minilog.stamp('x').startswith('[minilog]')" \
    || { echo "FAIL: minilog broken"; exit 1; }
python app.py | grep -q "clean ok" || { echo "FAIL: app.py output wrong"; exit 1; }
echo "ALL TESTS PASSED"
