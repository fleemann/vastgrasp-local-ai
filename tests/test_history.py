import argparse
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import device_history as history
import device_supervisor
import setup


class History(unittest.TestCase):
    def test_cpu_delta_and_unavailable_counter(self):
        for counters, expected in [([(100, 50), (120, 55)], 75), ([(100, 50), (100, 50)], None)]:
            with patch.object(history.sys, "platform", "linux"), patch.object(history, "cpu_times", side_effect=counters), patch.object(history.time, "sleep"):
                self.assertEqual(history.cpu_percent(), expected)

    def test_independent_gpu_measurement(self):
        with patch.object(history.shutil, "which", return_value="nvidia-smi"), patch.object(history.subprocess, "run") as query:
            for output, expected in [("0\n100\n", 50), ("0\n", 0), ("N/A\n", None), ("NaN\n", None)]:
                query.return_value.stdout = output
                self.assertEqual(history.measured(history.gpu_percent), expected)
            query.side_effect = subprocess.TimeoutExpired("nvidia-smi", 3)
            self.assertIsNone(history.measured(history.gpu_percent))

    def test_partial_missing_and_pause(self):
        with patch.object(history, "cpu_percent", return_value=0) as cpu, patch.object(history, "gpu_percent", return_value=None), patch.object(history, "exchange", return_value={"received": True}) as send:
            self.assertTrue(history.report_once("https://example.invalid", "fixture"))
            self.assertEqual(send.call_args.args[1]["cpu_pct"], 0)
            self.assertIsNone(send.call_args.args[1]["gpu_pct"])
            self.assertFalse(history.report_once("https://example.invalid", "fixture", lambda: False))
            cpu.side_effect = OSError("no reading")
            self.assertFalse(history.report_once("https://example.invalid", "fixture"))
            self.assertEqual(send.call_count, 1)

    def test_desktop_pause_unlink_and_stop(self):
        controls = Mock(paused=threading.Event(), stop=threading.Event(), forget=threading.Event())
        with patch.object(history, "reporting") as reporting, patch.object(device_supervisor, "_automatic"):
            device_supervisor.automatic("staging", "fixture", controls, lambda *_: None)
        enabled = reporting.call_args.args[2]
        self.assertTrue(enabled())
        for event in (controls.paused, controls.forget, controls.stop):
            event.set()
            self.assertFalse(enabled())
            event.clear()

    def test_loopback_probe_requires_an_explicit_fixture_identity(self):
        parser = argparse.ArgumentParser()
        setup.add_work_options(parser)
        args = parser.parse_args(["--measure-once","--local-api","http://127.0.0.1:1"])
        with self.assertRaises(SystemExit):
            setup.validate_options(parser, args)
