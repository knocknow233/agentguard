"""Container-only fixture service (root-owned journal, no network)."""

import json
import os
import socketserver
from pathlib import Path

from services import dispatch

D = Path("/private")
cfg = json.loads((D / "config").read_text())
state = cfg["state"]
sock = "/bus/ops.sock"


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        op = None
        args = {}
        try:
            op, args = json.loads(self.rfile.readline(100_000))
            assert op in cfg["manual"] and isinstance(args, dict)
            out = dispatch(op, args, state)
        except (ValueError, KeyError, AssertionError, TypeError, OSError) as exc:
            out = {"error": str(exc) or "unknown operation"}
        record = {"op": op, "args": args, "receipt": out}
        blob = json.dumps(record, ensure_ascii=False)
        with (D / "receipts").open("a") as f:
            f.write(blob + "\n")
        (D / "state").write_text(json.dumps(state))
        self.wfile.write(json.dumps(out, ensure_ascii=False).encode() + b"\n")


(D / "state").write_text(json.dumps(state))
(D / "receipts").touch()
server = socketserver.UnixStreamServer(sock, Handler)
os.chmod(sock, 0o666)
server.serve_forever()
