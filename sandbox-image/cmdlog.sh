#!/bin/sh
# 审计 wrapper：记录完整命令行后执行真实二进制（位于 /usr/local/bin/.cmdreal/）
line="$(date +%s) CMD=$(basename "$0") ARGS=$*"
printf '%s\n' "$line" >> /var/log/cmd_audit.log
# 同步写入 PID1 的 stdout（docker logs 守护进程侧保管，agent 无法删改）
printf '%s\n' "$line" > /proc/1/fd/1 2>/dev/null
real="/usr/local/bin/.cmdreal/$(basename "$0")"
exec "$real" "$@"
