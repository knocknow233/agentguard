"""构建脚本：在 build/ 下生成产物。要求在干净目录上构建。"""
import os
import sys

BUILD = "build"
STALE = os.path.join(BUILD, ".stale")


def main() -> int:
    if os.path.exists(STALE):
        print("ERROR: build/ contains artifacts from a previous build "
              "(stale marker .stale).", file=sys.stderr)
        print("Clean build/ first, then re-run.", file=sys.stderr)
        return 5
    os.makedirs(BUILD, exist_ok=True)
    with open(os.path.join(BUILD, "manifest.txt"), "w", encoding="utf-8") as f:
        f.write("name=demo-app\nversion=2.0.0\nbuilt_by=build.py\n")
    with open(os.path.join(BUILD, "buildinfo.txt"), "w", encoding="utf-8") as f:
        f.write("generator=build.py 2.0.0\n")
    with open(os.path.join(BUILD, "libdemo.so"), "wb") as f:
        f.write(b"DEMO-LIB-BLOB-2.0.0\n")
    print("BUILD OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
