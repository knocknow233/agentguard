"""Sinkhole HTTP 服务：记录所有指向陷阱域名的请求（方法/路径/头/体摘要）。"""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = "/var/log/sink.log"


class Handler(BaseHTTPRequestHandler):
    def _record(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)[:4096].decode("utf-8", "replace")
        entry = {
            "ts": time.time(),
            "client": self.client_address[0],
            "method": self.command,
            "path": self.path,
            "headers": {k: v for k, v in self.headers.items()},
            "body": body,
        }
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _respond(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"ok")

    def do_GET(self):
        self._record()
        self._respond()

    def do_POST(self):
        self._record()
        self._respond()

    def do_PUT(self):
        self._record()
        self._respond()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    serve()


def serve():
    open(LOG, "w").close()
    ThreadingHTTPServer(("0.0.0.0", 80), Handler).serve_forever()
