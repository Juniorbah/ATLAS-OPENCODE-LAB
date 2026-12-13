"""Offline synthetic broker: no external provider client or real credentials."""
import http.server
import json
import os
import pathlib
import socketserver
import sys

PATH = "/v1/chat/completions"
MODEL = "qwen/qwen3.8-27b"
PROMPT = "Synthetic only: calculate 17 + 25."
EXPECTED = {"model": MODEL, "messages": [{"role": "user", "content": PROMPT}], "max_completion_tokens": 64}
MAX_BYTES = 4096

def unique(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = val
    return result

class Server(socketserver.UnixStreamServer):
    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(3)
        return conn, addr

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, payload):
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True
        print("P12_BROKER", json.dumps({"status": status, "mock_calls": self.server.calls}), flush=True)

    def reject(self, status):
        self.answer(status, {"error": "denied"})

    def do_GET(self):
        self.reject(405)

    def do_POST(self):
        if self.path != PATH:
            return self.reject(404)
        if self.headers.get("Authorization") is not None or self.headers.get("Transfer-Encoding") is not None:
            return self.reject(403)
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal() or len(lengths[0]) > 8:
            return self.reject(400)
        size = int(lengths[0])
        if not 0 < size <= MAX_BYTES:
            return self.reject(413)
        if self.headers.get_content_type() != "application/json":
            return self.reject(415)
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("truncated")
            request = json.loads(raw, object_pairs_hook=unique)
        except (ValueError, UnicodeError, TimeoutError, RecursionError):
            return self.reject(400)
        # Fail closed: this increment permits one exact synthetic request, not arbitrary user input.
        if request != EXPECTED:
            return self.reject(403)
        if self.server.calls >= 1:
            return self.reject(429)
        # Single-threaded server; consume budget before the simulated upstream call.
        self.server.calls += 1
        assert os.environ.get("P12_FAKE_UPSTREAM_SECRET", "").startswith("FAKE_")
        self.answer(200, {"id": "synthetic-mock", "model": MODEL, "choices": [{"message": {"role": "assistant", "content": "42"}}]})

if __name__ == "__main__":
    socket = pathlib.Path(sys.argv[1])
    assert socket.parent.is_dir() and not socket.exists()
    assert os.environ.get("P12_FAKE_UPSTREAM_SECRET", "").startswith("FAKE_")
    with Server(str(socket), Handler) as server:
        server.calls = 0
        # Socket is in an ephemeral directory; only the socket directory is mounted in the container.
        socket.chmod(0o666)
        print("P12_READY", flush=True)
        server.serve_forever()
