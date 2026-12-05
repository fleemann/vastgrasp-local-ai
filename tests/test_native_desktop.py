from contextlib import closing
import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import browser_desktop as dashboard
import device_resources as resources


class NativeDesktop(unittest.TestCase):
    def test_worker_preserves_final_message_when_windows_pipe_closes(self):
        from device_supervisor import Worker
        worker = Worker.__new__(Worker)
        worker.events = Mock()
        worker.events.poll.side_effect = [True, BrokenPipeError(109, "closed")]
        worker.events.recv.return_value = ("finished", True)
        worker.result = "retry"
        worker.drain()
        self.assertEqual(worker.result, "finished")

    def test_busy_headroom_and_pressure_limits(self):
        for name in ("win32", "darwin"):
            with patch.object(sys, "platform", name):
                self.assertTrue(resources.cpu_scene_allowed((2*resources.GIB, 62, 0)))
                self.assertFalse(resources.cpu_scene_allowed((2*resources.GIB, 70, 0)))
                self.assertTrue(resources.cpu_scene_allowed((resources.GIB, 78, 0), active=True))
                self.assertFalse(resources.cpu_scene_allowed((resources.GIB-1, 0, 0), active=True))
                self.assertFalse(resources.cpu_scene_allowed((2*resources.GIB, 0, 100), active=True))

    def test_dashboard_requires_local_origin_and_per_launch_secret(self):
        urls = []
        opened = threading.Event()
        paired = threading.Event()

        def browser(url):
            urls.append(urlsplit(url))
            opened.set()

        def session(env, controls, show):
            paired.set()
            show("Verbunden", "Bereit", False)
            controls.stop.wait(8)

        with patch.object(dashboard, "open_browser", browser), patch.object(dashboard, "session", session):
            thread = threading.Thread(target=dashboard.desktop, args=("staging",), daemon=True)
            thread.start()
            self.assertTrue(opened.wait(5))
            url = urls[0]
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=4)
            def submit(action, origin, key, host=url.netloc):
                headers = {"Origin": origin, "Authorization": "Bearer " + key, "Host": host, "Content-Type": "application/json"}
                conn.request("POST", "/control", json.dumps({"action": action}), headers)
                reply = conn.getresponse()
                return reply.status, reply.read()
            with closing(conn):
                conn.request("GET", "/")
                page = conn.getresponse().read()
                self.assertIn(b"Beenden", page)
                self.assertNotIn(url.fragment.encode(), page)
                local = "http://" + url.netloc
                for origin, key, host in [(local, "wrong", url.netloc), ("https://example.org", url.fragment, url.netloc),
                                          (local, url.fragment, "example.org")]:
                    self.assertEqual(submit("stop", origin, key, host)[0], 403)
                self.assertFalse(paired.is_set())
                self.assertEqual(submit("status", local, url.fragment)[0], 200)
                self.assertTrue(paired.wait(3))
                self.assertTrue(json.loads(submit("pause", local, url.fragment)[1])["paused"])
                self.assertFalse(json.loads(submit("pause", local, url.fragment)[1])["paused"])
                self.assertTrue(json.loads(submit("stop", local, url.fragment)[1])["stopped"])
            thread.join(4)
            self.assertFalse(thread.is_alive())
