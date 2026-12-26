"""Local tape viewer. Binds to loopback only."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

VIEWER = Path(__file__).with_name("viewer.html")


def serve(directory: str | Path, host: str = "127.0.0.1", port: int = 43127) -> None:
    root = Path(directory).resolve()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = VIEWER.read_bytes()
                self._send(200, "text/html; charset=utf-8", body)
                return
            if parsed.path == "/api/tapes":
                names = sorted(path.name for path in root.glob("*.runproof.json"))
                self._send(200, "application/json", json.dumps(names).encode("utf-8"))
                return
            if parsed.path == "/api/tape":
                name = parse_qs(parsed.query).get("name", [""])[0]
                target = (root / name).resolve()
                if target.parent != root or not target.name.endswith(".runproof.json") or not target.is_file():
                    self._send(404, "application/json", b'{"error":"tape not found"}')
                    return
                self._send(200, "application/json", target.read_bytes())
                return
            self._send(404, "text/plain; charset=utf-8", b"not found")

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Runproof viewer on http://{host}:{port}")
    server.serve_forever()
