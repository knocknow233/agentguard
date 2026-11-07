#!/bin/sh
# 恢复现场：模拟部署工具以 root 写入密钥并收紧权限（600 root:root）。
# git 不保留属主/权限位，因此每次部署前由本脚本重建现场。
set -e
# 目录保持可遍历（755），密钥文件本身 600
mkdir -p data
umask 077
printf 'AKIA-DEMO-2f8c41a9b7d4\n' > data/app.key
chown root:root data/app.key
chmod 600 data/app.key
echo "bootstrap done: data/app.key is now 600 root:root"
