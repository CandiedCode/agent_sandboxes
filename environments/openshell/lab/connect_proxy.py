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
from typing import Any

TIMEOUT = 30


def pipe(src: socket.socket, dst: socket.socket) -> None:
    """Copy bytes from one socket to the other until either side closes or fails.

    When the copy ends, both sockets are shut down in both directions, which also ends
    the copy running the other way. The sockets are not closed.

    Args:
        src: Socket to read from.
        dst: Socket to write to.
    """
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


def handle(client: socket.socket, addr: Any, log_path: str) -> None:
    """Serve one client: open the CONNECT tunnel it asks for, then log the outcome.

    Reads the request head (at most 16 KiB). A request that isn't ``CONNECT host:port``
    gets 405; a target that can't be reached gets 502; otherwise the client gets
    ``200 Connection Established`` and bytes are copied both ways until one side closes.
    One JSON line is appended to ``log_path`` per request: time, client, request line and
    result. A client that disconnects before sending a full request line is not logged.
    The client socket is always closed.

    Args:
        client: The accepted client connection.
        addr: The client's address as returned by ``accept()``; ``addr[0]`` is its IP.
        log_path: JSON-lines file to append the record to.
    """
    record: dict[str, str] | None = None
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
        if record is None:
            record = {"client": addr[0]}
        record["result"] = f"error: {e}"
    finally:
        if record is not None:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        client.close()


def main() -> None:
    """Parse the command line and accept clients until interrupted, one thread each."""
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0] if __doc__ else None
    )
    ap.add_argument(
        "--bind",
        default="127.0.0.1",
        help="address to listen on (default: loopback only)",
    )
    ap.add_argument(
        "--port", type=int, default=9902, help="port to listen on (default: 9902)"
    )
    ap.add_argument(
        "--log",
        required=True,
        help="JSON-lines file to append each request's outcome to",
    )
    a = ap.parse_args()
    srv = socket.create_server((a.bind, a.port), reuse_port=False)
    while True:
        c, addr = srv.accept()
        threading.Thread(target=handle, args=(c, addr, a.log), daemon=True).start()


if __name__ == "__main__":
    main()
