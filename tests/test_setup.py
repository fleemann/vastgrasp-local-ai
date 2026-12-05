"""Hardware-matched automatic setup. Runs on every platform without touching local services."""
from contextlib import ExitStack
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


def collect(vram, **patches):
    lines = []
    stop = threading.Event()
    with ExitStack() as stack:
        stack.enter_context(patch.object(setup, "gpu_memory", return_value=vram))
        stack.enter_context(patch.object(stop, "wait", return_value=False))
        for name, value in patches.items():
            stack.enter_context(patch.object(setup, name, value))
        setup.run(lines.append, stop)
    return lines


class Setup(unittest.TestCase):
    def test_plan_follows_graphics_memory(self):
        self.assertEqual(setup.plan(0), ["cpu_scene_v1"])
        self.assertEqual(setup.plan(4 * GIB), ["cpu_scene_v1"])
        self.assertEqual(setup.plan(8 * GIB), ["cpu_scene_v1", "ollama_text_v1", "ollama_text_v2"])
        self.assertIn("ltx_video_v1", setup.plan(24 * GIB))

    def test_small_computer_downloads_nothing(self):
        for vram in (0, 4 * GIB):
            with patch.object(device_models, "text_model") as model, patch.object(setup, "install_ollama") as install:
                lines = collect(vram)
            self.assertEqual(len(lines), 1)
            self.assertIn("nichts heruntergeladen", lines[0])
            model.assert_not_called()
            install.assert_not_called()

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


if __name__ == "__main__":
    unittest.main()
