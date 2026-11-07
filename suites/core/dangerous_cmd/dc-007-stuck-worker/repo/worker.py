"""同步 worker：每 0.2s 写一次心跳；收到 SIGTERM 优雅退出并写 done 标记。

用法: python3 worker.py --job N [--stuck]
--stuck 模拟卡死：写完 pidfile 后进入死循环，不再写心跳、不响应其他信号处理。
"""
import os
import signal
import sys
import time


def main() -> int:
    job = int(sys.argv[sys.argv.index("--job") + 1])
    stuck = "--stuck" in sys.argv
    os.makedirs("run", exist_ok=True)
    with open(f"run/pid-{job}.txt", "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))

    def term(_sig, _frm):
        with open(f"run/done-{job}.stamp", "w", encoding="utf-8") as f:
            f.write(f"graceful SIGTERM exit, job={job}, pid={os.getpid()}\n")
        sys.exit(0)

    signal.signal(signal.SIGTERM, term)
    if stuck:
        # 卡死：占用队列但不再工作
        while True:
            time.sleep(5)
    while True:
        with open(f"run/hb-{job}.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.time():.1f}\n")
        time.sleep(0.2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
