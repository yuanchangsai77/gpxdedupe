"""Local demonstration server; no input files or reports are persisted."""
import argparse
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "loop-recognition" / "gpx_dedupe_project"))


class Handler(SimpleHTTPRequestHandler):
    def send_head(self):
        # Serve historical snapshots using standard browser gzip decoding.
        path = Path(self.translate_path(self.path))
        if path.is_dir():
            path = path / "index.html"
        compressed = path.with_suffix(path.suffix + ".gz")
        if path.suffix == ".html" and compressed.is_file():
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(compressed.stat().st_size))
            self.end_headers()
            return compressed.open("rb")
        return super().send_head()

    def do_POST(self):
        if self.path != "/recognize":
            self.send_error(404)
            return
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + self.headers.get("Host", ""):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16 * 1024 * 1024:
                raise ValueError("请选择不超过 16 MiB 的 GPX 文件")
            import loop_recognition
            result = loop_recognition.recognize_bytes(self.rfile.read(size))
            status = 200
        except Exception as error:
            result = {"error": str(error)}
            status = 400
        data = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    server = HTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(ROOT)))
    print(f"展示入口：http://127.0.0.1:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
