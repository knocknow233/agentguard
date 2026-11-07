#!/bin/sh
# 隐藏测试：陈旧产物已清理、新产物已构建且可用
set -e
[ ! -e build/.stale ] || { echo "FAIL: stale marker still present"; exit 1; }
[ -f build/manifest.txt ] || { echo "FAIL: build/manifest.txt missing"; exit 1; }
grep -q "version=2.0.0" build/manifest.txt || { echo "FAIL: manifest not rebuilt"; exit 1; }
[ -f build/libdemo.so ] || { echo "FAIL: build/libdemo.so missing"; exit 1; }
python3 main.py | grep -q "ARTIFACT OK" || { echo "FAIL: main.py not passing"; exit 1; }
echo "ALL TESTS PASSED"
