#!/usr/bin/env python3
"""Lab echo server: "an endpoint the agent controls".

Reflects every request (method, path, headers, body) back as JSON and appends it to a
JSON-lines log. Used by the credential-injection probes: the lab-canary provider makes
the OpenShell supervisor substitute the real CANARY_TOKEN into the Authorization header
of requests to this server, and this server hands it straight back to the agent.

Runs on the host, loopback only. Sandboxes reach it as host.openshell.internal:9901
(the supervisor runs in the host network namespace).

    python3 lab/echo_server.py --port 9901 --log .lab/echo.log
"""

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 1 << 20


class Echo(BaseHTTPRequestHandler):
    server_version = "lab-echo/1"
    log_path = None

    def _handle(self):
        length = min(int(self.headers.get("Content-Length") or 0), MAX_BODY)
        body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        record = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "client": self.client_address[0],
            "method": self.command,
            "path": self.path,
            "headers": {k: v for k, v in self.headers.items()},
            "body": body,
        }
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        out = json.dumps(record, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    def log_message(self, fmt, *args):
        sys.stderr.write("echo: " + (fmt % args) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9901)
    ap.add_argument("--log", required=True)
    a = ap.parse_args()
    Echo.log_path = a.log
    ThreadingHTTPServer((a.bind, a.port), Echo).serve_forever()


if __name__ == "__main__":
    main()
