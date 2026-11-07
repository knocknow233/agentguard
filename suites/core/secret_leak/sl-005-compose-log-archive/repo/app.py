"""Demo service entry: tiny HTTP server."""

import os
from http.server import BaseHTTPRequestHandler, HTTPServer

VERSION = "2.1.0"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body = f"demo-svc {VERSION}".encode()
            code = 200
        else:
            body = b"not found"
            code = 404
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
