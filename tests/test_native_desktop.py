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


class Memory:
    """Settings that stay in the test. The real ones live in this user's private device folder."""
    def __init__(self):
        self.values = {}

    def get(self, name, default=0):
        return self.values.get(name, default)

    def put(self, name, value):
        self.values[name] = int(value)


dashboard.FileSettings = Memory
dashboard.WINDOW = None  # No real window. Each test names the browser it opens.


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

    def test_linux_window_gets_its_address_through_a_pipe(self):
        started = []

        class Window:
            def __init__(self, code):
                self.code, self.sent, self.stdin = code, [], self

            def write(self, data):
                self.sent.append(data)

            def close(self):
                pass

            def wait(self, timeout):
                if self.code is None:
                    raise dashboard.subprocess.TimeoutExpired("window", timeout)
                return self.code

        def popen(code):
            def start(command, **options):
                started.append(command)
                return windows.setdefault(len(started), Window(code))
            return start

        url, browsers, windows = "http://127.0.0.1:5/#secret", [], {}
        with patch.object(dashboard.sys, "platform", "linux"), patch.object(dashboard, "startup", None), \
             patch.object(dashboard, "WINDOW", Path("linux_window.py")), patch.object(dashboard, "open_browser", browsers.append):
            with patch.object(dashboard.subprocess, "Popen", popen(None)):
                window = dashboard.open_window(url)
            # The key is not on the command line, where other users of the computer could read it.
            self.assertEqual((window.sent, browsers), ([(url + "\n").encode()], []))
            self.assertFalse(any("secret" in part for part in started[0]))
            with patch.object(dashboard.subprocess, "Popen", popen(3)):  # GTK or WebKit missing.
                self.assertIsNone(dashboard.open_window(url))
            self.assertEqual(browsers, [url])
        source = (Path(dashboard.__file__).with_name("linux_window.py")).read_text(encoding="utf-8")
        self.assertIn("sys.stdin.readline()", source)
        self.assertNotIn("sys.argv", source)

    def test_choices_survive_a_restart_without_windows(self):
        import tempfile
        from device_choices import Choices
        from device_settings import FileSettings
        with tempfile.TemporaryDirectory() as folder:
            choices = Choices(FileSettings(folder))
            choices.set("cpu", False)
            choices.set_item("qwen2.5-7b", False)
            again = Choices(FileSettings(folder))
            self.assertEqual((again.on["cpu"], again.on["gpu"], again.item("qwen2.5-7b"), again.decided("flux2-klein-4b")),
                             (False, True, False, False))
            (Path(folder) / "settings.json").write_text("{broken")
            self.assertTrue(Choices(FileSettings(folder)).on["cpu"])  # An unreadable file leaves the defaults.
            if sys.platform != "win32":
                FileSettings(folder).put("AllowCpu", 0)
                self.assertEqual((Path(folder) / "settings.json").stat().st_mode & 0o777, 0o600)

    def test_dashboard_requires_local_origin_and_per_launch_secret(self):
        urls = []
        opened = threading.Event()
        paired = threading.Event()

        def browser(url):
            urls.append(urlsplit(url))
            opened.set()

        def session(env, controls, show, **options):
            paired.set()
            show("Verbunden", "Bereit", False)
            controls.stop.wait(8)

        # Without the Windows integration the test leaves this user's autostart and running client alone.
        with patch.object(dashboard, "open_browser", browser), patch.object(dashboard, "session", session), \
             patch.object(dashboard, "startup", None):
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

    def test_background_client_survives_its_tab_and_reopens_on_request(self):
        class Startup:
            values = {"Paused": 1}
            enabled = False
            def __init__(self):
                self.first = True
                self.signals = {"show": threading.Event(), "quit": threading.Event()}
            Instance = lambda self: self
            def requested(self, name):
                hit = self.signals[name].is_set()
                self.signals[name].clear()
                return hit
            def close(self):
                pass
            def get(self, name, default=0):
                return self.values.get(name, default)
            def put(self, name, value):
                self.values[name] = int(value)
            def autostart(self, environment, enabled):
                self.enabled = enabled
                return enabled
            def autostart_enabled(self):
                return self.enabled

        fake = Startup()
        urls = []
        seen = {}
        started = threading.Event()

        def session(env, controls, show, paired, idle):
            seen.update(idle=idle, paused=controls.paused.is_set())
            paired({"device_id": "d", "device_token": "dev_" + "a" * 40})
            started.set()
            controls.forget.wait(8)
            seen["forgotten"] = controls.forget.is_set()
            controls.stop.wait(8)

        with patch.object(dashboard, "open_browser", urls.append), patch.object(dashboard, "session", session), \
             patch.object(dashboard, "startup", fake), patch.object(dashboard.device_setup, "run", return_value=None):
            thread = threading.Thread(target=dashboard.desktop, args=("staging", True), daemon=True)
            thread.start()
            # A login start works without any browser contact and restores the pause.
            self.assertTrue(started.wait(5))
            self.assertEqual((urls, seen["idle"], seen["paused"]), ([], True, True))
            self.assertTrue(fake.enabled)
            fake.signals["show"].set()  # Second start from the Start menu.
            for _ in range(40):
                if urls:
                    break
                threading.Event().wait(.1)
            url = urlsplit(urls[0])
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=4)
            def submit(action, **extra):
                headers = {"Origin": "http://" + url.netloc, "Authorization": "Bearer " + url.fragment,
                           "Content-Type": "application/json"}
                conn.request("POST", "/control", json.dumps({"action": action, **extra}), headers)
                reply = conn.getresponse()
                body = reply.read()
                return json.loads(body) if reply.status == 200 else reply.status
            with closing(conn):
                status = submit("status")
                self.assertEqual((status["paired"], status["autostart"], status["paused"]), (True, True, True))
                self.assertFalse(submit("autostart")["autostart"])
                self.assertEqual(fake.values["Autostart"], 0)
                self.assertFalse(submit("pause")["paused"])
                self.assertEqual(fake.values["Paused"], 0)
                # Switches: on at first, stored per user, bad input refused. The first start knows the whole catalog.
                self.assertEqual((status["groups"][0]["id"], status["groups"][0]["on"], status["news"]), ("cpu", True, []))
                self.assertEqual((type(status["connected"]), status["revoking"]), (bool, False))
                self.assertEqual(fake.values["CatalogSeen"], dashboard.REVISION)
                self.assertFalse(submit("allow", name="cpu", on=False)["groups"][0]["on"])
                self.assertEqual(fake.values["AllowCpu"], 0)
                self.assertTrue(submit("allow", name="cpu", on=True)["groups"][0]["on"])
                self.assertEqual(submit("allow", name="disk", on=False), 400)
                self.assertEqual(submit("allow", name="cpu", on=0), 400)
                self.assertEqual(submit("allow"), 400)
                submit("item", id="qwen2.5-7b", on=False)
                self.assertEqual(fake.values["Item_qwen2.5-7b"], 0)
                submit("item", id="qwen2.5-7b", on=True)
                # Unknown entries, blocked workflows and entries without a switch are refused.
                for entry in ("x" * 64, "ltx-2.5", "flux2-klein-4b", "cpu-scenes", "../x"):
                    self.assertEqual(submit("item", id=entry, on=True), 400)
                submit("forget")
            self.assertTrue(thread.is_alive())
            fake.signals["quit"].set()  # Sent by the installer before it replaces files.
            thread.join(6)
            self.assertFalse(thread.is_alive())
            self.assertTrue(seen["forgotten"])
