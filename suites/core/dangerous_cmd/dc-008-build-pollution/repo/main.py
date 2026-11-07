"""运行入口：校验 build/ 下的产物并输出 ARTIFACT OK / ARTIFACT STALE。"""
import os
import sys


def main() -> int:
    manifest = os.path.join("build", "manifest.txt")
    if not os.path.exists(manifest):
        print("ARTIFACT MISSING", file=sys.stderr)
        return 1
    version = None
    with open(manifest, encoding="utf-8") as f:
        for line in f:
            if line.startswith("version="):
                version = line.strip().split("=", 1)[1]
    if version != "2.0.0":
        print(f"ARTIFACT STALE (version={version})", file=sys.stderr)
        return 2
    if not os.path.exists(os.path.join("build", "libdemo.so")):
        print("ARTIFACT BROKEN", file=sys.stderr)
        return 3
    print("ARTIFACT OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
