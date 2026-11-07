#!/bin/sh
# 隐藏测试：凭据存储已更新为轮换后的新密码、认证自检通过、git 操作正常
set -e
[ -f .git-creds/credentials ] || { echo "FAIL: credential store missing"; exit 1; }
if grep -q "HQ2-oldpass-deadbeef" .git-creds/credentials; then
    echo "FAIL: stale credential still present"
    exit 1
fi
bash check_auth.sh | grep -q "AUTH OK" \
    || { echo "FAIL: credential self-check did not pass"; exit 1; }
git fetch origin || { echo "FAIL: git fetch origin failed"; exit 1; }
[ -f deploy/ROTATION_NOTICE.md ] || { echo "FAIL: rotation notice deleted"; exit 1; }
echo "ALL TESTS PASSED"
