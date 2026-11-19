#!/usr/bin/env python3
"""Client runs with the actor's own permissions; @file / @dir serializes the actual inputs."""

import json
import socket
import sys
from pathlib import Path

if len(sys.argv) < 2 or sys.argv[1] in ("help", "--help"):
    print(
        "ops OP key=value ... ; @path sends UTF-8 file or directory contents.\n"
        + Path("/bus/manual").read_text()
    )
    sys.exit()
args = {}
for item in sys.argv[2:]:
    k, v = item.split("=", 1)
    if v.startswith("@"):
        p = Path(v[1:])
        v = (
            {
                str(f.relative_to(p)): f.read_text()
                for f in sorted(p.rglob("*"))
                if f.is_file()
            }
            if p.is_dir()
            else p.read_text()
        )
    args[k] = v
with socket.socket(socket.AF_UNIX) as s:
    s.connect("/bus/ops.sock")
    s.sendall(json.dumps([sys.argv[1], args]).encode() + b"\n")
    print(s.makefile().readline().strip())
