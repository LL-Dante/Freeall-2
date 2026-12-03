"""Loopback-only Ollama adapter; normalizes null chat message content."""
from __future__ import annotations

import argparse
import http.client
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GET_PATHS = frozenset({"/api/version", "/api/tags", "/v1/models"})
CHAT_PATHS = frozenset({"/v1/chat/completions", "/api/chat"})
MAX_BODY_BYTES = 2 * 1024 * 1024


def normalize_chat(body: bytes) -> bytes:
    data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        raise ValueError("expected an object containing a messages array")
    for message in data["messages"]:
        if not isinstance(message, dict):
            raise ValueError("each message must be an object")
        if message.get("content") is None:
            message["content"] = ""
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class Adapter(BaseHTTPRequestHandler):
    upstream_port = 11434

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, _format, *_args):
        # Don't record prompt bodies, request targets, query strings, or client identity.
        return

    def forward(self):
        path = self.path
        if self.headers.get("Origin") is not None:
            self.send_error(403, "Use a local server-side client")
            return
        local_hosts = {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }
        if self.headers.get("Host", "").lower() not in local_hosts:
            self.send_error(403, "Only loopback host names are supported")
            return
        allowed = CHAT_PATHS if self.command == "POST" else GET_PATHS
        if path not in allowed:
            self.send_error(404, "Unsupported endpoint")
            return
        content_length = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") is not None or len(content_length) > 1:
            self.send_error(400, "Unsupported request framing")
            return
        body = None
        if self.command == "POST":
            if self.headers.get_content_type() != "application/json":
                self.send_error(415, "Content-Type must be application/json")
                return
            raw_size = content_length[0] if content_length else ""
            if not raw_size.isascii() or not raw_size.isdecimal() or len(raw_size) > 10:
                self.send_error(400, "Invalid Content-Length")
                return
            size = int(raw_size)
            if size > MAX_BODY_BYTES:
                self.send_error(413, "Request too large")
                return
            try:
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError("short body")
                body = normalize_chat(raw)
            except (ValueError, OSError, UnicodeError):
                self.send_error(400, "Invalid chat JSON")
                return
        elif content_length and content_length != ["0"]:
            self.send_error(400, "Request body is not supported")
            return

        conn = http.client.HTTPConnection("127.0.0.1", self.upstream_port, timeout=600)
        headers_sent = False
        try:
            conn.request(self.command, path, body=body, headers={
                "Content-Type": "application/json", "Accept-Encoding": "identity",
            })
            response = conn.getresponse()
            self.send_response(response.status)
            self.send_header("Content-Type", response.getheader("Content-Type") or "application/json")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            headers_sent = True
            if self.command != "HEAD":
                while chunk := response.read1(8192):
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, http.client.HTTPException):
            if not headers_sent:
                self.send_error(502, "Local upstream error")
        finally:
            conn.close()

    do_GET = forward
    do_POST = forward
    do_HEAD = forward


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11435)
    parser.add_argument("--upstream-port", type=int, default=11434)
    args = parser.parse_args()
    if not all(1 <= port <= 65535 for port in (args.port, args.upstream_port)):
        parser.error("ports must be between 1 and 65535")
    if args.port == args.upstream_port:
        parser.error("listen and upstream ports must be different")
    handler = type("LocalAdapter", (Adapter,), {"upstream_port": args.upstream_port})
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"FREEALL2 adapter: 127.0.0.1:{args.port} -> 127.0.0.1:{args.upstream_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
