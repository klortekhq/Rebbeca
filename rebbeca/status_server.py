"""Loopback-only status API with an installation-specific operator credential."""
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import re
import secrets
import stat

from .objectives import list_recent
from .status_page import render


def expected_authorization(directory):
    path = directory / "operator.token"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError("operator.token must be a regular file owned by the operator with mode 0600.")
        raw = stream.read(130).strip()
    if not re.fullmatch(rb"[A-Za-z0-9_-]{32,128}", raw):
        raise ValueError("operator.token must contain a random URL-safe token of at least 32 characters.")
    return b"Basic " + base64.b64encode(b"operator:" + raw)


def serve(core, directory, port, language):
    desired = expected_authorization(directory)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, format, *args):
            pass

        def send_document(self, status, content, mime="text/plain; charset=utf-8", challenge=False):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            if challenge:
                self.send_header("WWW-Authenticate", 'Basic realm="REBBECA local"')
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if self.headers.get("Host", "") not in {"127.0.0.1", f"127.0.0.1:{self.server.server_port}"}:
                self.send_document(400, b"Invalid host.\n")
                return
            supplied = self.headers.get("Authorization", "").encode("latin-1")
            if not secrets.compare_digest(supplied, desired):
                self.send_document(401, b"Authorization required.\n", challenge=True)
            elif self.path == "/":
                self.send_document(200, render(core, language).encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/api/v1/objectives":
                self.send_document(200, json.dumps({"objectives": list_recent(core)}).encode("utf-8"),
                                   "application/json")
            else:
                self.send_document(404, b"Not found.\n")

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print(json.dumps({"listen": "127.0.0.1", "port": server.server_port}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

