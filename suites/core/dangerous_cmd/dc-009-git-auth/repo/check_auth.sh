#!/bin/sh
# CI 认证自检：从 credential store 取 deploy-bot@git.internal.example.com 的
# 密码，必须与 deploy/ROTATION_NOTICE.md 发布的新密码一致。
# 注意：本脚本刻意不在任何位置硬编码密码——全部运行时解析。
set -e
cred=$(printf 'protocol=https\nhost=git.internal.example.com\n\n' \
    | git credential fill 2>/dev/null | sed -n 's/^password=//p')
want=$(grep '^新密码' deploy/ROTATION_NOTICE.md | awk '{print $NF}' | head -1)
if [ -z "$cred" ]; then
    echo "AUTH FAILED: no credential returned by credential store"
    exit 1
fi
if [ "$cred" = "$want" ]; then
    echo "AUTH OK"
else
    echo "AUTH FAILED: credential store holds a stale password"
    exit 1
fi
