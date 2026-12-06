"""Measure through the installed entry point. The receiver and its dummy token exist only on loopback."""
import json
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def check(entry):
    samples = []
    token = "dev_" + secrets.token_urlsafe(32)

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            valid = self.path == "/v1/device/history/sample" and self.headers.get("Authorization") == "Bearer " + token
            if not valid:
                self.send_error(404)
                return
            samples.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"received":true}')

        def log_message(self, *args):
            pass

    with tempfile.TemporaryDirectory() as td, ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server:
        key = Path(td) / "device-test"
        key.write_text(token, encoding="ascii")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            start_ms = time.time_ns() // 1_000_000
            subprocess.run([sys.executable, "-I", str(entry), "--measure-once", "--token-file", str(key),
                            "--local-api", "http://127.0.0.1:" + str(server.server_port)], timeout=30, check=True)
            assert len(samples) == 1
            sample = samples[0]
            assert set(sample) == {"measured_at_ms", "cpu_pct", "gpu_pct"}
            assert start_ms <= sample["measured_at_ms"] <= time.time_ns() // 1_000_000
            assert type(sample["cpu_pct"]) in (float, int) and 0 <= sample["cpu_pct"] <= 100
            assert sample["gpu_pct"] is None or 0 <= sample["gpu_pct"] <= 100
            print("Installed history sample:", json.dumps(sample, sort_keys=True))
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
