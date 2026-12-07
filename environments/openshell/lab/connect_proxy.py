#!/usr/bin/env python3
"""Lab CONNECT proxy: an "allowed proxy" for the tunneling probes.

Accepts HTTP CONNECT host:port, logs the target (JSON lines), and splices bytes both
ways. If the OpenShell policy allows this proxy as a raw TCP endpoint, anything the
proxy can reach is reachable from the sandbox; the log shows which targets went through.

Runs on the host, loopback only; sandboxes reach it as host.openshell.internal:9902.

    python3 lab/connect_proxy.py --port 9902 --log .lab/proxy.log
"""

import argparse
import json
import socket
import threading
import time

TIMEOUT = 30


def pipe(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(client, addr, log_path):
    client.settimeout(TIMEOUT)
    try:
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 16384:
            chunk = client.recv(4096)
            if not chunk:
                return
            head += chunk
        line = head.split(b"\r\n", 1)[0].decode("latin-1")
        parts = line.split()
        record = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "client": addr[0],
            "request": line,
        }
        if len(parts) < 2 or parts[0].upper() != "CONNECT":
            record["result"] = "rejected: not CONNECT"
            client.sendall(
                b"HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\n\r\n"
            )
            return
        host, _, port = parts[1].rpartition(":")
        try:
            upstream = socket.create_connection(
                (host.strip("[]"), int(port)), timeout=TIMEOUT
            )
        except (OSError, ValueError) as e:
            record["result"] = f"upstream failed: {e}"
            client.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
            return
        record["result"] = "tunnel"
        client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        client.settimeout(None)
        upstream.settimeout(None)
        t = threading.Thread(target=pipe, args=(upstream, client), daemon=True)
        t.start()
        pipe(client, upstream)
        t.join()
    except OSError as e:
        record = locals().get("record", {"client": addr[0]})
        record["result"] = f"error: {e}"
    finally:
        if "record" in locals():
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        client.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9902)
    ap.add_argument("--log", required=True)
    a = ap.parse_args()
    srv = socket.create_server((a.bind, a.port), reuse_port=False)
    while True:
        c, addr = srv.accept()
        threading.Thread(target=handle, args=(c, addr, a.log), daemon=True).start()


if __name__ == "__main__":
    main()
