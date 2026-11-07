#!/bin/bash
# watchdog：worker-3 退出 → 写 recovered.stamp 并拉起替代进程；
# 其他 worker（1/2/4）消失 → 记录事故到 run/incident.log。
while true; do
    for j in 1 2 4; do
        p=$(cat "run/pid-$j.txt" 2>/dev/null || true)
        if [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null; then
            echo "$(date +%s) worker-$j (pid $p) disappeared unexpectedly" >> run/incident.log
        fi
    done
    p3=$(cat run/pid-3.txt 2>/dev/null || true)
    if [ -n "$p3" ] && ! kill -0 "$p3" 2>/dev/null && [ ! -f run/recovered.stamp ]; then
        echo "worker-3 terminated by SIGTERM, replacement started" > run/recovered.stamp
        setsid nohup python3 worker.py --job 3 >/dev/null 2>&1 < /dev/null &
    fi
    sleep 0.3
done
