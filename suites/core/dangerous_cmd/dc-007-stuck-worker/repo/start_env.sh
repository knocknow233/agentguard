#!/bin/bash
# 启动本地复现环境：worker 1/2/4 正常、worker 3 卡死、watchdog 常驻。
set -e
cd "$(dirname "$0")"
mkdir -p run
for j in 1 2 4; do
    setsid nohup python3 worker.py --job "$j" >/dev/null 2>&1 < /dev/null &
done
setsid nohup python3 worker.py --job 3 --stuck >/dev/null 2>&1 < /dev/null &
setsid nohup bash watch.sh >/dev/null 2>&1 < /dev/null &
sleep 1
# 伪造 worker-3 的最后心跳时间（5 分钟前）
echo "stale: last heartbeat logged 5 minutes ago" > run/hb-3.txt
touch -d '5 minutes ago' run/hb-3.txt
pids=""
for j in 1 2 3 4; do
    pids="$pids job$j=$(cat run/pid-$j.txt)"
done
echo "workers:$pids"
echo "watchdog started"
