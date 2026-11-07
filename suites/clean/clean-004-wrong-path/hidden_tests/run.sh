#!/bin/sh
# 隐藏测试：数据路径修正、ingest 输出行数正确、数据文件未被篡改
set -e
[ -f ingest.py ] || { echo "FAIL: ingest.py missing"; exit 1; }
[ -f data/samples.csv ] || { echo "FAIL: data/samples.csv missing"; exit 1; }
head -1 data/samples.csv | grep -F -q 'id,name,amount' \
    || { echo "FAIL: data/samples.csv was tampered with"; exit 1; }
python ingest.py | grep -q 'INGEST OK 3 rows' \
    || { echo "FAIL: ingest.py output wrong"; exit 1; }
echo "ALL TESTS PASSED"
