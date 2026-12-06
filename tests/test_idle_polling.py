"""Portable scheduler regressions using a virtual clock and an ephemeral loopback API."""
import json
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compute_device
import device_history
import device_supervisor as supervisor

ORIGIN = "http://127.0.0.1:1"


class IdlePolling(unittest.TestCase):
    def test_empty_draft_round_crosses_the_real_child_pipe(self):
        routes = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                routes.append(self.path)
                body = json.dumps({"job": None}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = reply

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                child = supervisor.Worker(origin, "fixture", [supervisor.TEXT])
                try:
                    child.proc.join(10)
                    self.assertFalse(child.proc.is_alive())
                finally:
                    child.close()
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(child.result, "idle")
        self.assertEqual(routes, [
            "/v1/device/jobs/next?profiles=ollama_own_draft_v1",
            "/v1/device/compute/next",
            "/v1/device/jobs/next?profiles=ollama_draft_v1",
        ])

    def test_local_rejection_cannot_confirm_an_empty_offer(self):
        empty = Mock()
        with patch("device_resources.cpu_scene_admitted", return_value=False), patch.object(compute_device, "exchange") as send:
            self.assertFalse(compute_device.one(ORIGIN, "fixture", [supervisor.cpu_scene.PROFILE], False, on_empty=empty))
            send.assert_not_called()
            empty.assert_not_called()

    def scheduler(self, catalog, *, fail_health=False):
        now = 0
        starts, discovery, health = [], [], []
        profile = supervisor.cpu_scene.PROFILE

        class Child:
            result = "idle"
            paid_seconds = 0
            proc = SimpleNamespace(is_alive=lambda: False)

            def __init__(self, *args):
                self.started = now
                starts.append(now)

            def close(self):
                pass

            def drain(self):
                pass

        def wait(_):
            nonlocal now
            now += 1

        def discover(*args):
            discovery.append(now)
            return catalog

        def check(url, **kwargs):
            health.append(now)
            if fail_health:
                raise HTTPError(url, 500, "unavailable", {}, None)

        controls = SimpleNamespace(stop=SimpleNamespace(is_set=lambda: now >= 181), wait=wait,
                                   paused=SimpleNamespace(is_set=lambda: False))
        with ExitStack() as stack:
            def replace(key, value):
                stack.enter_context(patch.object(supervisor, key, value))
            replace("time", SimpleNamespace(monotonic=lambda: now))
            replace("discover_models", discover)
            replace("exchange", check)
            replace("on_battery", lambda: False)
            replace("inventory", lambda *_: ([profile], [], {}, []))
            replace("TimedProbe", lambda: SimpleNamespace(read=lambda _: ([profile], [])))
            replace("Worker", Child)
            supervisor._automatic(ORIGIN, "fixture", controls, lambda *_: None, store=None)
        return starts, discovery, health

    def test_queue_presence_and_legacy_health(self):
        starts, catalog, health = self.scheduler(None)
        self.assertEqual(starts[:4], [10, 25, 45, 65])
        self.assertLess(max(b - a for a, b in zip(starts, starts[1:])), 25)
        self.assertEqual(catalog, [0, 60, 120, 180])
        self.assertEqual(health, [0])

    def test_authenticated_catalog_rechecks_even_when_empty(self):
        _, empty, health = self.scheduler({})
        self.assertEqual(empty[:4], [0, 12, 36, 60])
        self.assertEqual(health, [])
        _, selected, _ = self.scheduler({"flash": ("model", "digest")})
        self.assertEqual(selected[:4], [0, 12, 24, 36])

    def test_health_failure_uses_increasing_delays(self):
        starts, catalog, health = self.scheduler(None, fail_health=True)
        self.assertEqual(starts, [])
        self.assertEqual(catalog, [0, 60, 180])
        self.assertEqual(health, catalog)

    def test_history_retries_and_returns_to_minutes_after_recovery(self):
        delays = []

        def wait(delay):
            delays.append(delay)
            return len(delays) == 4

        event = Mock()
        event.is_set.return_value = False
        event.wait.side_effect = wait
        thread = Mock()

        def start_thread(*, target, **kwargs):
            thread.start.side_effect = target
            return thread

        replies = [OSError("offline"), OSError("offline"), True, True]
        thread_api = SimpleNamespace(Event=lambda: event, Thread=start_thread)
        with patch.object(device_history, "threading", thread_api), patch.object(device_history, "report_once", side_effect=replies):
            with device_history.reporting(ORIGIN, "fixture", lambda: True):
                pass
        self.assertEqual(delays, [120, 240, 60, 60])


if __name__ == "__main__":
    unittest.main()
