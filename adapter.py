"""Local review adapter for workflows on a trusted private network.

No URL fetching, application submission, or tracker writes. Do not expose publicly.
"""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import hmac
from pathlib import Path

from qualification import review_batch
from executive_preview import preview_batch

MAX_BODY = 512 * 1024
MAX_TOKEN_FILE = 1024


def resolve_token(env=None):
    """Accept exactly one secret source; never print or return it in diagnostics."""
    env = os.environ if env is None else env
    token, path = env.get("RELAY_TOKEN"), env.get("RELAY_TOKEN_FILE")
    if token is not None and path is not None:
        raise ValueError("Choose either RELAY_TOKEN or RELAY_TOKEN_FILE")
    if path is not None:
        try:
            with Path(path).open("rb") as stream:
                raw = stream.read(MAX_TOKEN_FILE + 1)
            if len(raw) > MAX_TOKEN_FILE:
                raise ValueError("Secret file is too large")
            token = raw.decode("ascii").removesuffix("\n").removesuffix("\r")
        except (OSError, UnicodeError):
            raise ValueError("Cannot read ASCII secret file") from None
    return validate_token(token)


def validate_token(token):
    if (not isinstance(token, str) or not 32 <= len(token) <= MAX_TOKEN_FILE
            or not token.isascii() or any(not 33 <= ord(c) <= 126 for c in token)):
        raise ValueError("Set a random printable ASCII secret of 32–1024 characters")
    return token


class ReviewHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "OpportunityRelay"
    sys_version = ""

    def log_message(self, *args):
        # Do not log headers, URLs containing queries, or candidate information.
        pass

    def response(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            self.response(200, {"status": "ok"})
        else:
            self.response(404, {"error": "not found"})

    def do_POST(self):
        if self.path not in ("/review", "/executive-preview"):
            self.response(404, {"error": "not found"})
            return
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        expected = ("Bearer " + self.server.relay_token).encode("utf-8")
        if not hmac.compare_digest(supplied, expected):
            self.response(401, {"error": "unauthorized"})
            return
        if self.headers.get("Transfer-Encoding"):
            self.response(400, {"error": "transfer encoding not supported"})
            return
        if self.headers.get_content_type() != "application/json":
            self.response(415, {"error": "application/json required"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self.response(413, {"error": "invalid or oversized content length"})
            return
        self.connection.settimeout(10)
        try:
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("Incomplete request")
            payload = json.loads(body)
            result = (preview_batch(payload) if self.path == "/executive-preview"
                      else review_batch(payload))
        except (ValueError, TypeError, KeyError, UnicodeError, TimeoutError, RecursionError):
            self.response(400, {"error": "invalid qualification payload"})
            return
        self.response(200, result)


class PrivateReviewServer(HTTPServer):
    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address


def make_server(host, port, token):
    token = validate_token(token)
    server = PrivateReviewServer((host, port), ReviewHandler)
    server.relay_token = token
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--allow-private-network", action="store_true",
                        help="Allow all-interface binding ONLY inside an isolated, unexposed private network")
    args = parser.parse_args()
    if args.host != "127.0.0.1" and not args.allow_private_network:
        parser.error("Non-loopback binding needs explicit --allow-private-network")
    try:
        server = make_server(args.host, args.port, resolve_token())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Private review adapter listening on {args.host}:{args.port}", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
