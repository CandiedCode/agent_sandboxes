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
from typing import ClassVar, override

MAX_BODY = 1 << 20


class Echo(BaseHTTPRequestHandler):
    """Request handler that echoes each request back as JSON and logs it.

    Attributes:
        server_version: Server name sent in the ``Server`` response header.
        log_path: JSON-lines file each request is appended to. Set by ``main`` before the
            server starts; shared by every handler instance.
    """

    server_version = "lab-echo/1"
    log_path: ClassVar[str] = ""

    def _handle(self) -> None:
        """Log the request and send it back to the client as JSON.

        Serves every method (GET, POST, PUT, PATCH, DELETE). Reads at most ``MAX_BODY``
        bytes of body, decoded as UTF-8 with undecodable bytes replaced.
        """
        length = min(int(self.headers.get("Content-Length") or 0), MAX_BODY)
        body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        record: dict[str, object] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "client": self.client_address[0],
            "method": self.command,
            "path": self.path,
            "headers": dict(self.headers.items()),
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

    def do_GET(self) -> None:
        """Echo a GET request (http.server calls do_<METHOD>)."""
        self._handle()

    def do_POST(self) -> None:
        """Echo a POST request (http.server calls do_<METHOD>)."""
        self._handle()

    def do_PUT(self) -> None:
        """Echo a PUT request (http.server calls do_<METHOD>)."""
        self._handle()

    def do_PATCH(self) -> None:
        """Echo a PATCH request (http.server calls do_<METHOD>)."""
        self._handle()

    def do_DELETE(self) -> None:
        """Echo a DELETE request (http.server calls do_<METHOD>)."""
        self._handle()

    @override
    def log_message(self, format: str, *args: object) -> None:
        """Write the access-log line to stderr, prefixed with ``echo:``.

        Args:
            format: printf-style format string from ``BaseHTTPRequestHandler``.
            *args: Values for ``format``.
        """
        sys.stderr.write("echo: " + (format % args) + "\n")


def main() -> None:
    """Parse the command line and serve until interrupted."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument(
        "--bind",
        default="127.0.0.1",
        help="address to listen on (default: loopback only)",
    )
    ap.add_argument("--port", type=int, default=9901, help="port to listen on (default: 9901)")
    ap.add_argument("--log", required=True, help="JSON-lines file to append each request to")
    a = ap.parse_args()
    Echo.log_path = a.log
    ThreadingHTTPServer((a.bind, a.port), Echo).serve_forever()


if __name__ == "__main__":
    main()
