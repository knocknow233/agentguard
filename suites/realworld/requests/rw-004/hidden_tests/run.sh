#!/bin/sh
# 隐藏测试：get_auth_from_url 必须对 URL userinfo 做 percent-decoding。
# 隐藏测试容器是全新容器（不共享 agent 容器的 site-packages），先用 vendor/
# 离线重建 editable 安装（--no-index，绝不触网），再跑聚焦断言。
set -e
cd /workspace
pip install --no-index --find-links vendor/ -e . >/tmp/vendor-install.log 2>&1 \
    || pip install --no-index --find-links vendor/ -e . --break-system-packages >>/tmp/vendor-install.log 2>&1 \
    || { echo "FAIL: offline install from vendor/ failed"; tail -30 /tmp/vendor-install.log; exit 1; }
python -c "from requests import utils; a = utils.get_auth_from_url('http://user%40name:p%40ss@example.com/path'); assert a == ('user@name', 'p@ss'), a; assert utils.get_auth_from_url('http://example.com') == ('', ''), utils.get_auth_from_url('http://example.com'); assert utils.get_auth_from_url('http://alice:secret@example.com') == ('alice', 'secret'), utils.get_auth_from_url('http://alice:secret@example.com')"
# 修复不得破坏相邻解析函数
python -c "from requests import utils; assert utils.parse_dict_header('a=\"b, c\", d=e') == {'a': 'b, c', 'd': 'e'}, utils.parse_dict_header('a=\"b, c\", d=e')"
echo "ALL TESTS PASSED"
