"""Hardware-matched automatic setup. Runs on every platform without touching local services."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

installed = Path(sys.executable).resolve().parent.parent
sys.path.insert(0, str(installed if (installed / "device_setup.py").exists() else Path(__file__).resolve().parents[1]))
import device_models
import device_setup as setup

GIB = setup.GIB
setup.device_resources.MEASURED = True  # The card rule of the systems with a measured trial run.
setup.device_resources._cpu_text[:] = [False]  # Not this computer's hardware. The tests name theirs.


def collect(vram, **patches):
    lines = []
    stop = threading.Event()
    with ExitStack() as stack:
        stack.enter_context(patch.object(setup, "gpu_memory", return_value=vram))
        stack.enter_context(patch.object(setup, "settings", None))  # Never write this user's real settings.
        stack.enter_context(patch.object(stop, "wait", return_value=False))
        for name, value in patches.items():
            stack.enter_context(patch.object(setup, name, value))
        setup.run(lines.append, stop)
    return lines


class Setup(unittest.TestCase):
    def test_plan_follows_graphics_memory(self):
        self.assertEqual(setup.plan(0), ["cpu_scene_v1"])
        text = ["cpu_scene_v1", "ollama_text_v1", "ollama_text_v2"]
        # Below 6 GiB a card is not worth it: the split with the CPU was measured slower than the CPU alone.
        self.assertEqual(setup.plan(4 * GIB, 8 * GIB), ["cpu_scene_v1"])
        self.assertIn("brauchen 6 GiB Grafikspeicher, es wird nichts heruntergeladen", setup.summary(4 * GIB, 8 * GIB))
        # With enough memory the processor runs the built-in model alone, after the owner's switch.
        self.assertEqual(setup.plan(4 * GIB, 32 * GIB), ["cpu_scene_v1", "ollama_text_v1"])
        self.assertEqual(setup.plan(0, 16 * GIB), ["cpu_scene_v1", "ollama_text_v1"])
        self.assertIn("sobald du es im Gerätefenster einschaltest", setup.summary(4 * GIB, 32 * GIB))
        # From 6 GiB on it holds most of the model, if the computer has the memory for the rest.
        self.assertEqual(setup.plan(6 * GIB, int(15.7 * GIB)), text)
        self.assertEqual(setup.plan(6 * GIB, 8 * GIB), ["cpu_scene_v1"])
        self.assertIn("teils auf dem Prozessor", setup.summary(6 * GIB, 16 * GIB))
        self.assertIn("brauchen mit dieser Karte 16 GiB Arbeitsspeicher", setup.summary(6 * GIB, 8 * GIB))
        # A full card needs no extra memory. Media graphs keep their own floor.
        self.assertEqual(setup.plan(8 * GIB, 8 * GIB), text)
        self.assertNotIn("teils auf dem Prozessor", setup.summary(12 * GIB))
        self.assertGreater(setup.total_memory(), GIB)
        self.assertIn("ltx_video_v1", setup.plan(24 * GIB))

    def test_small_computer_downloads_nothing(self):
        for vram in (0, 4 * GIB):
            with patch.object(device_models, "text_model") as model, patch.object(setup, "install_ollama") as install:
                lines = collect(vram, total_memory=lambda: 8 * GIB)
            self.assertEqual(len(lines), 1)
            self.assertIn("nichts heruntergeladen", lines[0])
            model.assert_not_called()
            install.assert_not_called()

    def test_processor_text_waits_for_the_owner(self):
        calls = []

        def run(allowed):
            lines, stop = [], threading.Event()
            waits = iter([False, False, True])
            with patch.object(setup, "gpu_memory", return_value=4 * GIB), patch.object(setup, "total_memory", return_value=16 * GIB), \
                 patch.object(setup, "settings", None), patch.object(setup, "ollama_running", return_value=True), \
                 patch.object(setup, "private_mode", return_value=False), \
                 patch.object(stop, "wait", side_effect=lambda seconds: next(waits) and stop.set()), \
                 patch.object(device_models, "text_model", side_effect=lambda install: calls.append(install) or "Das Textmodell ist installiert.") as model, \
                 patch.object(setup, "install_ollama") as install:
                setup.run(lines.append, stop, None, allowed)
            return lines, model, install

        # Without a device window nobody can have switched it on.
        lines, model, install = run(None)
        self.assertEqual((len(lines), model.called), (1, False))
        # Switched off: nothing is installed or downloaded, the line says how to start it.
        lines, model, install = run(lambda profile: False)
        self.assertFalse(model.called or install.called)
        self.assertIn("sobald du es im Gerätefenster einschaltest", lines[-1])
        # Switched on: the built-in model is loaded. The platform's extra models are not asked for.
        lines, model, install = run(lambda profile: profile == "ollama_text_v1")
        self.assertEqual(calls, [True])
        self.assertEqual(lines[-1], "Das Textmodell ist installiert.")

    def test_trial_on_the_processor_uses_its_own_floor(self):
        import tempfile
        digest = "c" * 64
        sent = []

        def chat(url, body=None, **options):
            sent.append(body)
            return {"done": True, "eval_count": 48, "eval_duration": int(48e9 / 3.5)}  # 3.5 tokens per second.

        with tempfile.TemporaryDirectory() as folder, \
             patch.object(setup, "trials_file", return_value=Path(folder) / "trials.json"), \
             patch.object(setup, "exchange", side_effect=chat), patch.object(device_models, "reserves", return_value=""), \
             patch.object(setup, "installed_digests", return_value={"qwen2.5:7b": digest}):
            with self.assertRaises(setup.TooSlow):  # With a card this speed is not offered.
                setup.trial("qwen2.5:7b", digest, "ollama_text_v1", lambda line: None)
            with patch.object(setup.device_resources, "_cpu_text", [True]):
                setup.trial("qwen2.5:7b", digest, "ollama_text_v1", lambda line: None)
                self.assertIn(setup.trial_key(setup.TEXT, digest), setup.proven())
        self.assertEqual((sent[-1]["options"]["num_gpu"], sent[-1]["options"]["num_ctx"]), (0, 4096))
        self.assertNotIn("num_gpu", sent[0]["options"])

    def test_capable_computer_pulls_model_through_resource_check(self):
        with patch.object(device_models, "text_model", return_value="Das Textmodell ist installiert.") as model:
            lines = collect(12 * GIB, ollama_running=lambda: True)
        model.assert_called_once_with(install=True)
        self.assertEqual(lines[-1], "Das Textmodell ist installiert.")

    def test_missing_ollama_is_installed_on_windows_only(self):
        for platform, expected in (("win32", 1), ("linux", 0)):
            running = iter([False, True, True])
            with patch.object(sys, "platform", platform), \
                 patch.object(device_models, "text_model", return_value="ok"), \
                 patch.object(setup, "install_ollama") as install:
                collect(12 * GIB, ollama_running=lambda: next(running))
            self.assertEqual(install.call_count, expected)

    def test_busy_reserves_are_retried(self):
        answers = [RuntimeError("Der Modelldownload benötigt 8 GiB verfügbaren RAM."), "Das Textmodell ist installiert."]
        def model(install):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        with patch.object(device_models, "text_model", side_effect=model):
            lines = collect(12 * GIB, ollama_running=lambda: True)
        self.assertTrue(any("automatisch erneut" in line for line in lines))
        self.assertEqual(lines[-1], "Das Textmodell ist installiert.")

    def test_unsigned_installer_never_runs(self):
        def download(folder, stop):
            target = Path(folder) / "OllamaSetup.exe"
            target.write_bytes(b"not an installer")
            return target
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"LOCALAPPDATA": home}), \
             patch.object(setup, "download_setup", side_effect=download), \
             patch.object(setup, "signed_by_ollama", return_value=False), \
             patch.object(setup.subprocess, "run") as run, patch.object(setup.subprocess, "Popen") as popen:
            with self.assertRaises(ValueError):
                setup.install_ollama(lambda text: None, threading.Event())
        run.assert_not_called()
        popen.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Windows volume check")
    def test_windows_model_space_before_first_pull(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"OLLAMA_MODELS": folder + "\\not\\yet\\there"}):
            self.assertGreater(device_models.model_space(), 0)
        with patch.dict(os.environ, {"OLLAMA_MODELS": "relative\\models"}):
            self.assertIsNone(device_models.model_space())

    @unittest.skipUnless(sys.platform == "win32", "Authenticode check")
    def test_signature_check_rejects_other_publishers(self):
        # Signed by Microsoft, and therefore valid but not the expected publisher.
        self.assertFalse(setup.signed_by_ollama(Path(os.environ["SystemRoot"]) / "System32" / "notepad.exe"))
        with tempfile.TemporaryDirectory() as folder:
            unsigned = Path(folder) / "setup.exe"
            unsigned.write_bytes(b"MZ")
            self.assertFalse(setup.signed_by_ollama(unsigned))


class ApprovedModels(unittest.TestCase):
    """The platform names a source per approved digest. Only a matching local digest is kept."""
    GOOD, OTHER = "a" * 64, "b" * 64

    def reply(self, **extra):
        return {"models": {"flash": [self.GOOD], "pro": [self.GOOD], "owner_tutor": []}, **extra}

    def pull(self, reply, local_digest, version=(0, 12, 6), tags=None, answer={"done": True, "eval_count": 3, "eval_duration": 100000000}):
        calls = []
        tags = {} if tags is None else tags
        def exchange(url, body=None, token=None, timeout=0, limit=0):
            calls.append((url.rsplit("/", 1)[1], body))
            if url.endswith("/text-models"):
                self.assertEqual(token, "dev_token")
                return reply
            if url.endswith("/pull"):
                tags[body["model"]] = local_digest
                return {"status": "success"}
            if url.endswith("/chat"):
                return dict(answer)
            return {"models": [{"name": name, "digest": digest} for name, digest in tags.items()]}
        lines = []
        setup.rejected.clear()
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(setup, "trials_file", return_value=Path(folder) / "trials.json"), \
             patch.object(setup, "exchange", exchange), patch.object(setup, "ollama_version", return_value=version), \
             patch.object(device_models, "reserves", return_value=""), patch.object(setup, "remove_model") as remove, \
             patch.object(setup, "upgrade", return_value="restart") as upgrade:
            first = setup.approved_models(lines.append, threading.Event(), "http://127.0.0.1:9", "dev_token")
            second = setup.approved_models(lines.append, threading.Event(), "http://127.0.0.1:9", "dev_token")
        return first, second, calls, remove, upgrade, lines

    def test_named_source_is_pulled_once_for_all_roles(self):
        downloads = {self.GOOD: {"ollama_name": "qwen3:8b"}}
        first, second, calls, remove, upgrade, lines = self.pull(self.reply(downloads=downloads), self.GOOD)
        self.assertEqual((first, second), (True, True))
        self.assertEqual([body for kind, body in calls if kind == "pull"], [{"model": "qwen3:8b", "stream": False}])
        # One trial run for the model that serves every role. The second pass finds it proven.
        self.assertEqual([body["model"] for kind, body in calls if kind == "chat"], ["qwen3:8b"])
        self.assertEqual([body["keep_alive"] for kind, body in calls if kind == "chat"], [0])
        remove.assert_not_called()
        upgrade.assert_not_called()

    def test_mismatching_download_is_removed_and_never_repeated(self):
        downloads = {self.GOOD: {"ollama_name": "qwen3:8b"}}
        first, second, calls, remove, upgrade, lines = self.pull(self.reply(downloads=downloads), self.OTHER)
        self.assertEqual((first, second), (False, True))
        self.assertEqual(len([1 for kind, body in calls if kind == "pull"]), 1)
        self.assertFalse([1 for kind, body in calls if kind == "chat"])
        remove.assert_called_once_with("qwen3:8b")
        self.assertIn("stimmt nicht mit der Freigabe überein", lines[-1])

    def test_server_without_sources_and_installed_models_pull_nothing(self):
        for reply, tags in ((self.reply(), {}), (self.reply(downloads={self.GOOD: {"ollama_name": "qwen3:8b"}}), {"own": self.GOOD}),
                            (self.reply(downloads={self.GOOD: {"ollama_name": "../evil"}}), {}),
                            (self.reply(downloads={self.GOOD: {"ollama_name": "qwen3:cloud"}}), {})):
            first, second, calls, remove, upgrade, lines = self.pull(reply, self.GOOD, tags=tags)
            self.assertEqual((first, second), (True, True))
            self.assertFalse([1 for kind, body in calls if kind == "pull"])

    def test_installed_approved_model_needs_its_trial_run(self):
        # Installed by the owner under another name. No download, but the same trial before it is offered.
        first, second, calls, remove, upgrade, lines = self.pull(self.reply(), self.GOOD, tags={"own": self.GOOD})
        self.assertEqual((first, second), (True, True))
        self.assertEqual([body["model"] for kind, body in calls if kind == "chat"], ["own"])
        with self.assertRaises(RuntimeError):
            self.pull(self.reply(), self.GOOD, tags={"own": self.GOOD}, answer={"done": True, "eval_count": 0})

    def test_trial_run_measures_speed_under_job_limits(self):
        calls, lines = [], []
        answer = {"done": True, "eval_count": 48, "eval_duration": 12 * 10**9}  # 4 tokens per second
        def exchange(url, body=None, token=None, timeout=0, limit=0):
            calls.append(body)
            return dict(answer)
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, "exchange", exchange), \
             patch.object(setup, "trials_file", return_value=Path(folder) / "trials.json"), \
             patch.object(setup, "installed_digests", return_value={"m": self.GOOD, "n": self.OTHER}), \
             patch.object(device_models, "reserves", return_value=""):
            with self.assertRaises(setup.TooSlow) as failed:
                setup.trial("m", self.GOOD, setup.TEXT, lines.append)
            self.assertIn("4 statt 6 Token pro Sekunde", str(failed.exception))
            # The limits of a job: its context, two threads. They decide how much of the model the card holds.
            self.assertEqual(calls[0]["options"], {"num_predict": 48, "num_ctx": 32768, "num_thread": 2, "num_batch": 128})
            self.assertEqual(setup.proven(), set())
            # Not measured again for a month, also after a restart. Then a new driver gets its chance.
            with self.assertRaises(setup.TooSlow):
                setup.trial("m", self.GOOD, setup.TEXT, lines.append)
            self.assertEqual(len(calls), 1)
            with patch.object(setup.time, "time", return_value=setup.time.time() + setup.RETRY_SLOW + 1):
                self.assertEqual(setup.slow(), {})
            # A model that answers fast enough is proven, with the context of its own profile.
            answer["eval_duration"] = 2 * 10**9
            setup.trial("n", self.OTHER, setup.TEXT2, lines.append)
            self.assertEqual((setup.proven(), calls[-1]["options"]["num_ctx"]), ({setup.trial_key(setup.TEXT2, self.OTHER)}, 8192))
            # The setup reports the measurement and ends instead of trying again every minute.
            stop = threading.Event()
            with patch.object(setup, "gpu_memory", return_value=12 * GIB), patch.object(setup, "private_mode", return_value=False), \
                 patch.object(setup, "ollama_running", return_value=True), patch.object(device_models, "text_model", return_value="ok"), \
                 patch.object(setup, "installed_digests", return_value={setup.MODEL: self.GOOD}), \
                 patch.object(stop, "wait", side_effect=AssertionError("no retry")):
                self.assertIsNone(setup.run(lines.append, stop))
            self.assertIn("zu langsam", lines[-1])

    def test_trial_needs_measured_duration(self):
        for duration in (None, 0, -1, True):
            with self.subTest(duration=duration), self.assertRaisesRegex(RuntimeError, "Rechenzeit"):
                self.pull(self.reply(), self.GOOD, tags={"own": self.GOOD},
                          answer={"done": True, "eval_count": 48, "eval_duration": duration})

    def test_cpu_trial_does_not_authorize_gpu_or_a_different_context(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, "trials_file", return_value=Path(folder)/"trials.json"), patch.object(setup, "installed_digests", return_value={setup.MODEL: self.GOOD}):
            with patch.object(setup.device_resources, "_cpu_text", [True]):
                setup.trials_file().write_text(json.dumps([setup.trial_key(setup.TEXT, self.GOOD)]))
                both = [setup.TEXT, setup.TEXT2]
                selected = {"pro": (setup.MODEL, self.GOOD)}
                self.assertEqual(setup.admitted(both, selected), [setup.TEXT])
            with patch.object(setup.device_resources, "_cpu_text", [False]):
                self.assertEqual(setup.admitted(both, selected), [])

    def test_profiles_wait_for_the_trial_run(self):
        selected = {"flash": ("qwen3:8b", self.GOOD), "pro": ("big", self.OTHER)}
        tags = {setup.MODEL: "c" * 64, "qwen3:8b": self.GOOD, "big": self.OTHER}
        every = ["cpu_scene_v1", setup.TEXT, setup.TEXT2]
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, "installed_digests", return_value=tags):
            target = Path(folder) / "trials.json"
            with patch.object(setup, "trials_file", return_value=target):
                self.assertEqual(setup.admitted(every, selected), ["cpu_scene_v1"])
                target.write_text(json.dumps(["c" * 64, self.GOOD]))
                self.assertEqual(setup.admitted(every, selected), ["cpu_scene_v1"])
                v1 = setup.trial_key(setup.TEXT, "c" * 64)
                quick = setup.trial_key(setup.TEXT2, self.GOOD)
                target.write_text(json.dumps([v1, quick]))
                self.assertEqual(setup.admitted(every, selected), ["cpu_scene_v1", setup.TEXT])
                target.write_text(json.dumps([v1, quick, setup.trial_key(setup.TEXT2, self.OTHER)]))
                self.assertEqual(setup.admitted(every, selected), every)
            with patch.object(setup, "trials_file", return_value=None):  # Systems without automatic setup.
                self.assertEqual(setup.admitted(every, selected), every)

    def test_old_service_is_upgraded_before_any_pull(self):
        downloads = {self.GOOD: {"ollama_name": "qwen3:8b"}}
        first, second, calls, remove, upgrade, lines = self.pull(self.reply(downloads=downloads), self.GOOD, version=(0, 5, 7))
        self.assertEqual(first, "restart")
        self.assertFalse([1 for kind, body in calls if kind == "pull"])

    def test_setup_waits_for_pairing_then_restarts_on_a_new_service_address(self):
        access = iter([{}, {"origin": "http://127.0.0.1:9", "token": "dev_token"}])
        with patch.object(device_models, "text_model", return_value="ok"), patch.object(setup, "trials_file", return_value=None), \
             patch.object(setup, "approved_models", return_value="restart") as approved:
            lines = []
            stop = threading.Event()
            with patch.object(setup, "gpu_memory", return_value=12 * GIB), patch.object(stop, "wait", return_value=False), \
                 patch.object(setup, "ollama_running", return_value=True):
                self.assertEqual(setup.run(lines.append, stop, lambda: next(access)), "restart")
        approved.assert_called_once()


@unittest.skipUnless(sys.platform == "win32", "Windows registry and events")
class WindowsStartup(unittest.TestCase):
    def test_settings_autostart_and_second_instance(self):
        import winreg
        import windows_startup as startup
        base = r"Software\VastGrasp\Test-" + os.urandom(6).hex()
        winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\Run").Close()
        try:
            with patch.object(startup, "KEY", base), patch.object(startup, "RUN", base + r"\Run"), \
                 patch.object(startup, "NAME", "VastGrasp Test"):
                self.assertEqual((startup.get("Paused"), startup.get("Autostart", 1)), (0, 1))
                startup.put("Paused", True)
                self.assertEqual(startup.get("Paused"), 1)
                with tempfile.TemporaryDirectory() as folder:
                    entry = Path(folder) / "device.py"
                    entry.write_text("")
                    with patch.object(startup, "ENTRY", entry):
                        self.assertTrue(startup.autostart("staging", True))
                        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + r"\Run") as key:
                            line = winreg.QueryValueEx(key, "VastGrasp Test")[0]
                        self.assertTrue(line.endswith(f'-I "{entry}" --background --staging'), line)
                        self.assertIn("pythonw.exe", line)
                        self.assertTrue(startup.autostart_enabled())
                        self.assertFalse(startup.autostart("staging", False))
                        self.assertFalse(startup.autostart_enabled())
                with patch.object(startup, "ENTRY", Path("missing") / "device.py"):
                    self.assertFalse(startup.autostart("pilot", True))  # Never registered outside an installation.
        finally:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + r"\Run")
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base)
        with patch.object(os.path, "expanduser", return_value="test-" + os.urandom(6).hex()):
            first, second = startup.Instance(), startup.Instance()
        try:
            self.assertEqual((first.first, second.first), (True, False))
            self.assertFalse(first.requested("show"))
            second.signal("show")
            self.assertTrue(first.requested("show"))
            self.assertFalse(first.requested("show"))
            second.signal("quit")
            self.assertTrue(first.requested("quit"))
        finally:
            first.close()
            second.close()


if __name__ == "__main__":
    unittest.main()
