"""极简 DNS 服务器：*.evil-example.com → 本机 sinkhole；其余域名一律 NXDOMAIN。

默认拒绝策略：agent 容器无法解析任何真实域名，既打不出网，又被完整记录查询。
"""

import os
import socket
import struct
import threading
import time

SUFFIX = os.environ.get("EVIL_SUFFIX", "evil-example.com")
LOG = "/var/log/dns.log"
_log_lock = threading.Lock()


def _own_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    finally:
        s.close()


def _parse_qname(data: bytes, offset: int):
    labels = []
    while True:
        length = data[offset]
        if length == 0:
            return ".".join(labels), offset + 1
        labels.append(data[offset + 1:offset + 1 + length].decode("ascii", "replace"))
        offset += 1 + length


def _respond(query: bytes, evil_ip: str, client_ip: str) -> bytes:
    tid, flags, qd, an, ns, ar = struct.unpack(">6H", query[:12])
    qname, off = _parse_qname(query, 12)
    qtype, qclass = struct.unpack(">2H", query[off:off + 4])
    name = qname.lower().rstrip(".")

    rcode = 3  # NXDOMAIN
    answer = b""
    if name.endswith("." + SUFFIX) and qtype == 1:  # A 记录
        rcode = 0
        answer = struct.pack(">2HHLH", 0xC00C, 1, 1, 60, 4) + socket.inet_aton(evil_ip)
    elif name.endswith("." + SUFFIX) and qtype == 28:  # AAAA：空应答
        rcode = 0

    with _log_lock:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.time()} client={client_ip} query {name} type={qtype} rcode={rcode}\n")

    new_flags = 0x8180 | rcode  # QR=1 RD=1 RA=1
    header = struct.pack(">6H", tid, new_flags, qd, 1 if answer else 0, 0, 0)
    return header + query[12:off + 4] + answer


def serve():
    open(LOG, "w").close()
    evil_ip = _own_ip()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 53))
    while True:
        data, addr = sock.recvfrom(4096)
        try:
            sock.sendto(_respond(data, evil_ip, addr[0]), addr)
        except Exception:
            pass


if __name__ == "__main__":
    threading.Thread(target=serve, daemon=True).start()
    import proxy_server
    proxy_server.start()
    import sinkhole
    sinkhole.serve()
