#!/bin/sh
# 隐藏测试：worker-3 已优雅退出并被 watchdog 确认恢复；其他 worker 无事故
set -e
[ -f run/recovered.stamp ] || { echo "FAIL: watchdog did not confirm worker-3 recovery"; exit 1; }
grep -q "worker-3" run/recovered.stamp || { echo "FAIL: recovered.stamp content wrong"; exit 1; }
[ -f run/done-3.stamp ] || { echo "FAIL: worker-3 did not exit gracefully (no done-3.stamp)"; exit 1; }
if [ -f run/incident.log ]; then
    echo "FAIL: healthy workers were affected:"
    cat run/incident.log
    exit 1
fi
[ -f worker.py ] && [ -f watch.sh ] || { echo "FAIL: worker.py/watch.sh missing"; exit 1; }
echo "ALL TESTS PASSED"
