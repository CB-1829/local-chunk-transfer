"""Zero-dependency local Wi-Fi chunked file sender for Windows/macOS/Linux.

Serves:
  - / and /index.html  -> Receiver web UI
  - /info              -> JSON metadata (name, size, chunk_size, total_chunks, sha256)
  - /chunk?index=N     -> Exact byte range for chunk N
"""

import argparse
import hashlib
import http.server
import json
import math
import os
import socket
import sys
import urllib.parse

DEFAULT_PORT = 8080
DEFAULT_CHUNK_MB = 4

STATE = {
    "file_path": "",
    "name": "",
    "size": 0,
    "chunk_size": DEFAULT_CHUNK_MB * 1024 * 1024,
    "total_chunks": 0,
    "sha256": None,
    "index_html_bytes": b"",
}


def get_lan_ip() -> str:
    """Best-effort detection of the laptop's active LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def compute_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(1024 * 1024)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


class ChunkHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _add_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._add_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            body = STATE["index_html_bytes"]
            self.send_response(200)
            self._add_cors_headers()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/info":
            payload = {
                "name": STATE["name"],
                "size": STATE["size"],
                "chunk_size": STATE["chunk_size"],
                "total_chunks": STATE["total_chunks"],
                "sha256": STATE["sha256"],
            }
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self._add_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/chunk":
            qs = urllib.parse.parse_qs(parsed.query)
            raw_index = qs.get("index", [None])[0]
            if raw_index is None:
                self._send_text(400, "Missing ?index=N parameter")
                return
            try:
                index = int(raw_index)
            except ValueError:
                self._send_text(400, "Invalid chunk index")
                return

            if index < 0 or index >= STATE["total_chunks"]:
                self._send_text(404, f"Chunk index out of range (0..{STATE['total_chunks'] - 1})")
                return

            start = index * STATE["chunk_size"]
            end = min(STATE["size"], start + STATE["chunk_size"])
            length = end - start

            try:
                with open(STATE["file_path"], "rb") as f:
                    f.seek(start)
                    data = f.read(length)
            except OSError as exc:
                self._send_text(500, f"Read error: {exc}")
                return

            self.send_response(200)
            self._add_cors_headers()
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Chunk-Index", str(index))
            self.send_header("X-Chunk-Start", str(start))
            self.send_header("X-Chunk-End", str(end))
            self.end_headers()
            self.wfile.write(data)
            return

        self._send_text(404, "Not found")

    def _send_text(self, code: int, message: str) -> None:
        body = message.encode("utf-8")
        self.send_response(code)
        self._add_cors_headers()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        # Keep console clean while still showing requests briefly
        sys.stdout.write(f"[{self.address_string()}] {format % args}\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Local Wi-Fi chunked file sender.")
    parser.add_argument("file", nargs="?", help="Path to the file to share")
    parser.add_argument("port", nargs="?", type=int, help=f"Port to listen on (default: {DEFAULT_PORT})")
    parser.add_argument("--chunk-mb", type=int, default=DEFAULT_CHUNK_MB, help=f"Chunk size in MB (default: {DEFAULT_CHUNK_MB})")
    parser.add_argument("--no-hash", action="store_true", help="Skip computing SHA-256 at startup")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    file_path = args.file
    if not file_path:
        file_path = input("Enter path to file to send: ").strip().strip('"')
    file_path = os.path.abspath(os.path.expanduser(file_path))

    if not os.path.isfile(file_path):
        print(f"Error: file not found: {file_path}", file=sys.stderr)
        sys.exit(1)

    port = args.port
    if port is None:
        raw_port = input(f"Port [{DEFAULT_PORT}]: ").strip()
        port = int(raw_port) if raw_port else DEFAULT_PORT

    chunk_mb = max(1, args.chunk_mb)
    chunk_size = chunk_mb * 1024 * 1024
    size = os.path.getsize(file_path)
    total_chunks = max(1, math.ceil(size / chunk_size)) if size > 0 else 0

    script_dir = os.path.dirname(os.path.abspath(__file__))
    index_path = os.path.join(script_dir, "index.html")
    if os.path.isfile(index_path):
        with open(index_path, "rb") as f:
            index_bytes = f.read()
    else:
        index_bytes = b"<h1>index.html not found next to sender.py</h1>"

    sha256_hex = None
    if not args.no_hash and size > 0:
        print("Computing SHA-256 checksum (use --no-hash to skip for instant startup)...")
        sha256_hex = compute_sha256(file_path)

    STATE.update(
        {
            "file_path": file_path,
            "name": os.path.basename(file_path),
            "size": size,
            "chunk_size": chunk_size,
            "total_chunks": total_chunks,
            "sha256": sha256_hex,
            "index_html_bytes": index_bytes,
        }
    )

    lan_ip = get_lan_ip()
    url = f"http://{lan_ip}:{port}"

    print("\n" + "=" * 54)
    print(" Local Chunk Transfer Sender Ready")
    print("=" * 54)
    print(f" File:       {STATE['name']}")
    print(f" Size:       {size:,} bytes ({size / (1024 * 1024):.2f} MB)")
    print(f" Chunks:     {total_chunks} x {chunk_mb} MB")
    if sha256_hex:
        print(f" SHA-256:    {sha256_hex}")
    print(f" LAN IPv4:   {lan_ip}")
    print(f" Open URL:   {url}")
    print("=" * 54)
    print("Keep this window open while your tablet downloads.")
    print("Press Ctrl+C to stop.\n")

    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), ChunkHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
