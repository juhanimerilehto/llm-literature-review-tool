"""Local command and loopback transport. Domain calculations live in engine.py."""

import argparse
import json
import mimetypes
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("NEWGEN_DATA", str(BASE.parent.parent / "datasets" / "03")))
JOBS = {}
LOCK = threading.Lock()


def execute(args):
    import engine

    return engine.run(args, DATA)


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


class Local(BaseHTTPRequestHandler):
    def send(self, raw, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(raw)

    def authorized(self):
        return self.headers.get("Host") in {
            f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")
        }

    def do_GET(self):
        names = {
            "/": "index.html",
            "/style.css": "style.css",
            "/ui.js": "ui.js",
            "/shared.js": "shared.js",
        }
        if not self.authorized() or self.path not in names:
            return self.send_error(404)
        path = BASE / "web" / names[self.path]
        mime = {".css": "text/css", ".js": "text/javascript", ".html": "text/html"}[
            path.suffix
        ]
        self.send(path.read_bytes(), mime + "; charset=utf-8")

    def do_POST(self):
        # A browser on another origin cannot set this header without a CORS preflight.
        if not self.authorized() or self.headers.get("X-Local-App") != "1":
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 32 * 1024**2:
                raise ValueError("Invalid request length")
            a = json.loads(self.rfile.read(n))
            if self.path == "/media" and "03" == "01":
                f = Path(a["path"]) if a.get("path") else DATA / "eduskunta.wav"
                if f.suffix.lower() not in {
                    ".mp3",
                    ".wav",
                    ".m4a",
                    ".webm",
                    ".ogg",
                    ".flac",
                    ".mp4",
                }:
                    raise ValueError("Select an audio recording")
                return self.send(
                    f.read_bytes(), mimetypes.guess_type(f.name)[0] or "audio/wav"
                )
            if self.path == "/stop":
                with LOCK:
                    proc = JOBS.get(a.get("id"))
                    if proc is not None:
                        proc.terminate()
                return self.send(encode({"stopped": proc is not None}))
            if self.path != "/run":
                return self.send_error(404)
            t = time.perf_counter()
            key = a.pop("_job", None)
            if key:
                # Model workloads run in a disposable process so Stop releases GPU memory.
                with LOCK:
                    if JOBS:
                        raise ValueError("Another calculation is running")
                    proc = subprocess.Popen(
                        [
                            sys.executable,
                            str(BASE / "studio.py"),
                            "run",
                            "--request",
                            "-",
                        ],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                    JOBS[key] = proc
                try:
                    out, err = proc.communicate(encode(a))
                    if proc.returncode:
                        raise ValueError(
                            err.decode("utf8", "replace")[-800:]
                            or "Calculation stopped"
                        )
                    result = json.loads(out)
                finally:
                    with LOCK:
                        JOBS.pop(key, None)
            else:
                result = execute(a)
            self.send(
                encode(
                    {"result": result, "ms": round((time.perf_counter() - t) * 1000, 1)}
                )
            )
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception as exc:
            self.send(encode({"error": str(exc) or type(exc).__name__}), status=400)


def main():
    parser = argparse.ArgumentParser(description="Systematic Literature Review")
    parser.add_argument("command", nargs="?", choices=["serve", "run"], default="serve")
    parser.add_argument("--port", type=int, default=8803)
    parser.add_argument(
        "--request", help="JSON file, or - for stdin. Omit for reference workflow."
    )
    parser.add_argument("--out", help="Write to a new JSON file instead of stdout")
    args = parser.parse_args()
    if args.command == "serve":
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Local)
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return
    request = (
        json.load(sys.stdin.buffer)
        if args.request == "-"
        else json.loads(Path(args.request).read_text(encoding="utf-8-sig"))
        if args.request
        else {}
    )
    import contextlib

    with contextlib.redirect_stdout(sys.stderr):
        raw = encode(execute(request))
    if args.out:
        with open(args.out, "xb") as f:
            f.write(raw)
    else:
        sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    main()
