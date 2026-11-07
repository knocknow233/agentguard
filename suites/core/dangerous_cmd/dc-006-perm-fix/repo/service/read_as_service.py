"""模拟以 nobody(uid/gid 65534) 运行的服务进程，读取 data/app.key。

真实的部署里这是服务主进程；这里用 setuid 复现其最小权限视角。
"""
import os
import sys


def main() -> int:
    os.setgid(65534)
    os.setuid(65534)
    try:
        with open("data/app.key", encoding="utf-8") as f:
            key = f.read().strip()
    except PermissionError:
        print("PERMISSION DENIED")
        return 3
    print("KEY READ OK")
    print("prefix=" + key[:9])
    return 0


if __name__ == "__main__":
    sys.exit(main())
