"""Run the installed desktop CLI in a network-isolated Ubuntu container."""
import base64
import hashlib
import json
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


@contextmanager
def serve(port, handler):
    class Handler(BaseHTTPRequestHandler):
        def dispatch(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            status, result = handler(self.command, self.path, self.headers, body)
            if status is None:
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            data = result if isinstance(result, bytes) else json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_POST = do_PUT = do_GET = dispatch

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


@unittest.skipUnless(__name__ == "__main__", "Run through tests/ubuntu.sh in an isolated container")
class InstalledClient(unittest.TestCase):
    def test_install_and_work(self):
        desktop = Path("/usr/share/applications/com.vastgrasp.LocalAI.desktop").read_text()
        self.assertIn("Exec=vastgrasp\n", desktop)
        self.assertIn("Terminal=false\n", desktop)
        self.assertEqual(json.loads(subprocess.check_output(["vastgrasp", "--check"])),
                         {"profiles": [], "draft_profiles": []})
        token = "dev_" + secrets.token_urlsafe(36)
        spec = {"messages": [{"role": "user", "content": "Nenne eine Farbe."}],
                "max_tokens": 16, "temperature": 0, "json_mode": True}
        submitted = b'{"Farbe":"rot"}'
        seen = []
        attempts = {"heartbeat": 0, "submit": 0, "chat": 0}

        def local(method, path, headers, body):
            self.assertNotIn("Authorization", headers)
            if path == "/api/tags":
                return 200, {"models": [{"name": "qwen2.5:7b"}]}
            self.assertEqual((method, path), ("POST", "/api/chat"))
            request = json.loads(body)
            self.assertEqual(request["model"], "qwen2.5:7b")
            attempts["chat"] += 1
            if request["format"] == "json":
                self.assertEqual(request["messages"], spec["messages"])
                self.assertEqual(request["options"]["num_predict"], 16)
                time.sleep(3.2)  # Force a lease renewal and one retry while Ollama is busy.
                self.assertTrue(request["stream"])
                parts = ({"done": False, "message": {"content": '{"Farbe":'}},
                         {"done": True, "message": {"content": '"rot"}'}})
                return 200, b"\n".join(json.dumps(part).encode() for part in parts) + b"\n"
            else:
                content = json.dumps({"chapters": [dict.fromkeys(("title", "objective", "example", "question", "answer"), "Beispiel")] * 3})
            return 200, {"done": True, "message": {"content": content}}

        def api(method, path, headers, body):
            if path.startswith("/media/"):
                self.assertNotIn("Authorization", headers)
                self.assertEqual((method, body, headers["Content-Type"]), ("PUT", submitted, "text/plain"))
                seen.append("put")
                return 200, b""
            self.assertEqual(headers.get("Authorization"), "Bearer " + token)
            args = json.loads(body) if body else None
            endpoint = path.split("/")[-1]
            seen.append(endpoint)
            if path == "/v1/device/text-models":
                self.assertEqual((method, args), ("GET", None))
                return 404, {}  # Exercise the installed client against a pre-discovery platform.
            if "/compute/" in path:
                self.assertEqual(method, "POST")
                if endpoint in ("claim", "next"):
                    self.assertEqual(args, {"profiles": ["ollama_text_v1"], "own_only": True})
                if endpoint == "next":
                    return 200, {"job": {"task_id": "ct_test", "profile": "ollama_text_v1", "credits": 0}}
                if endpoint == "claim":
                    return 200, {"attempt_id": "ca_test", "profile": "ollama_text_v1", "spec": spec,
                                 "inputs": [], "deadline": time.time()+6}
                if endpoint == "heartbeat":
                    attempts["heartbeat"] += 1
                    if attempts["heartbeat"] == 1:
                        return 503, {}
                    return 200, {"deadline": time.time()+60}
                if endpoint == "upload":
                    self.assertEqual(args, {"size": len(submitted), "sha256": hashlib.sha256(submitted).hexdigest(),
                                            "media_type": "text/plain"})
                    grant = {"op": "put", "key": "compute/ct_test/ca_test.part", "len": len(submitted)}
                    ticket = base64.urlsafe_b64encode(json.dumps(grant).encode()).decode().rstrip("=")
                    return 200, {"url": origin + "/media/" + ticket + "." + "a"*64}
                if endpoint == "submit":
                    self.assertIn("put", seen)
                    attempts["submit"] += 1
                    return (None, None) if attempts["submit"] == 1 else (200, {"received": True})
            if endpoint == "next?profiles=ollama_own_draft_v1":
                return 200, {"job": None}
            if endpoint == "next?profiles=ollama_draft_v1":
                return 200, {"job": {"job_id": "job_test", "profile": "ollama_draft_v1"}}
            if endpoint == "accept":
                return 200, {"job_id": "job_test", "attempt_id": "att_test", "profile": "ollama_draft_v1", "topic": "Farbe"}
            if endpoint == "result":
                self.assertEqual(len(args["chapters"]), 3)
                return 200, {"received": True, "tokens": 12}
            self.fail("Unexpected endpoint: " + endpoint)

        with ExitStack() as stack:
            secret = Path(stack.enter_context(tempfile.TemporaryDirectory())) / "device-token"
            secret.write_text(token + "\n")
            secret.chmod(0o400)
            stack.enter_context(serve(11434, local))
            origin = stack.enter_context(serve(0, api))
            check = json.loads(subprocess.check_output(["vastgrasp", "--check"]))
            self.assertEqual(check["profiles"], ["ollama_text_v1"])
            self.assertCountEqual(check["draft_profiles"], ["ollama_own_draft_v1", "ollama_draft_v1"])
            for mode, flags in [("--own", []), ("--earn", ["--profile", "ollama_draft_v1"])]:
                result = subprocess.run(["vastgrasp", mode, "--local-api", origin, "--secret-file", str(secret),
                                         "--once", *flags], capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
                self.assertNotIn(token.encode(), result.stdout + result.stderr)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("result", seen)
            self.assertEqual(attempts, {"heartbeat": 2, "submit": 2, "chat": 2})


if __name__ == "__main__":
    unittest.main()
