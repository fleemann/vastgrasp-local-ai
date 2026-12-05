"""Exercise the real fixed encoder, process limits and optional model installation."""
from dataclasses import replace
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch
import zlib

if sys.flags.isolated:
    sys.path.insert(0, "/app/lib/vastgrasp" if Path("/.flatpak-info").exists() else "/usr/lib/vastgrasp")
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import compute_profiles
import cpu_scene
import device_models as models
import device_resources as resources

SPEC = dict(width=640, height=360, fps=30, frames=7, offset=17993, total_frames=18000, motion=5)
REF = dict(url="unused", media_type="image/png", sha256="0"*64, size=500)


def png():
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name+data))
    rows = b"".join(b"\x00" + bytes((x*17+y*11) % 256 for x in range(400)) for y in range(180))
    return (compute_profiles.PNG + chunk(b"IHDR", struct.pack(">2I5B", 400, 180, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Scene(unittest.TestCase):
    def test_boundaries(self):
        for w, h in cpu_scene.SIZES:
            for motion in range(7):
                for n in (1, 180):
                    compute_profiles.validate(cpu_scene.PROFILE, dict(SPEC, width=w, height=h, motion=motion,
                                                                     frames=n, offset=18000-n), [REF])
        for field, value in (("fps", 24), ("motion", 7), ("motion", False), ("width", 1280), ("offset", -1),
                             ("frames", 0), ("frames", 181), ("frames", 1.0), ("offset", 17994),
                             ("total_frames", 18001), ("total_frames", 0), ("filter", "arbitrary")):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                cpu_scene.validate_spec(dict(SPEC, **{field: value}))
        for refs in ([], [REF, REF], [dict(REF, media_type="video/mp4")], [dict(REF, size=cpu_scene.LIMIT+1)]):
            with self.assertRaises(ValueError):
                compute_profiles.validate(cpu_scene.PROFILE, SPEC, refs)
        with self.assertRaises(ValueError):
            cpu_scene.validate_spec({k: v for k, v in SPEC.items() if k != "offset"})

    def test_rejects_corrupt_png_before_encoding(self):
        with (patch.object(resources, "cpu_scene_admitted", return_value=True),
              patch.object(cpu_scene, "_encode", side_effect=AssertionError("unexpected encoder"))):
            for data in (b"", png()[:-5], png() + png(), png().replace(b"IDAT", b"acTL")):
                with self.assertRaises(ValueError):
                    cpu_scene.render(data, SPEC, lambda: None)

    def test_reserve(self):
        g = resources.GIB
        for h, active, permitted in [((2*g, 0, 0), False, True), ((2*g-1, 0, 0), False, False),
                                     ((g, 24, 4), True, True), ((g-1, 0, 0), True, False),
                                     ((2*g, 10, 0), False, False), ((2*g, 0, 5), True, False),
                                     ((2*g, float("nan"), 0), True, False)]:
            self.assertEqual(resources.cpu_scene_allowed(h, active), permitted)

    @unittest.skipUnless(sys.platform == "linux" and Path(cpu_scene.FFMPEG).is_file(), "Linux encoder required")
    def test_exact_container_timing_and_frames(self):
        for motion in range(7):
            data = cpu_scene._encode(png(), dict(SPEC, motion=motion), lambda: None)
            mvhd = data.index(b"mvhd")
            self.assertEqual(struct.unpack_from(">II", data, mvhd + 16), (15360, 7*512))
            streams = json.loads(subprocess.check_output(
                ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", "-i", "pipe:0"],
                input=data))["streams"]
            self.assertEqual(len(streams), 1)
            expected = dict(codec_name="h264", pix_fmt="yuv420p", width=640, height=360, time_base="1/15360",
                            duration_ts=7*512, nb_read_frames="7", r_frame_rate="30/1")
            self.assertEqual({key: streams[0][key] for key in expected}, expected)

    @unittest.skipUnless(sys.platform == "linux" and Path(cpu_scene.FFMPEG).is_file(), "Linux encoder required")
    def test_kernel_enforces_limits_and_lease_cancel_reaps_encoder(self):
        pid = None
        def check():
            nonlocal pid
            task = Path(f"/proc/self/task/{os.getpid()}/children")
            for child in task.read_text().split():
                proc = Path("/proc")/child
                if (proc/"comm").read_text().strip() != "ffmpeg":
                    continue
                pid = int(child)
                limits = (proc/"limits").read_text()
                for key, value in (("file size", cpu_scene.LIMIT), ("address space", 768*1024**2),
                                   ("cpu time", 60), ("core file size", 0)):
                    self.assertRegex(limits, rf"Max {key}\s+{value}\s+{value}\s")
                self.assertIn("NoNewPrivs:\t1", (proc/"status").read_text())
                self.assertLessEqual(len(os.sched_getaffinity(pid)), 2)
                self.assertNotIn(b"VG_TEST_SECRET", (proc/"environ").read_bytes())
                raise RuntimeError("lease cancelled")
        spec = dict(SPEC, width=1920, height=1080, frames=180, offset=0)
        with patch.dict(os.environ, VG_TEST_SECRET="sentinel"), self.assertRaisesRegex(RuntimeError, "lease cancelled"):
            cpu_scene._encode(png(), spec, check)
        self.assertIsNotNone(pid)
        self.assertFalse(Path(f"/proc/{pid}").exists())


class ModelDownload(unittest.TestCase):
    def test_negative_and_positive_preflight(self):
        g = resources.GIB
        card = resources.GPU(10*g, 45, 2, frozenset(), frozenset(), {})
        for host, cards, directory, disk, expected in [
            ((2*g, 0, 0), [card], "/models", 20*g, False), ((12*g, 0, 0), [], "/models", 20*g, False),
            ((12*g, 0, 0), [replace(card, free=7*g)], "/models", 20*g, False),
            ((12*g, 0, 0), [card], None, 20*g, False), ((12*g, 0, 0), [card], "/models", 7*g, False),
            ((12*g, 10, 0), [card], "/models", 8*g, False), ((12*g, 0, 0), [card], "/models", 8*g, True)]:
            with (patch.object(models, "exchange", side_effect=[{"models": []}, {"status": "success"}]) as api,
                  patch.object(models, "host_memory_cpu", return_value=host),
                  patch.object(models, "Nvidia") as gpu, patch.object(models, "model_directory", return_value=directory),
                  patch.object(models.shutil, "disk_usage", return_value=Mock(free=disk))):
                gpu.return_value.sample.return_value = cards
                if expected:
                    models.text_model(install=True)
                else:
                    with self.assertRaises(RuntimeError):
                        models.text_model(install=True)
                self.assertEqual(any(c.args[0].endswith("/pull") for c in api.call_args_list), expected)

    def test_installed_model_skips_resources_and_pull(self):
        with (patch.object(models, "exchange", return_value={"models": [{"name": models.MODEL}]}) as api,
              patch.object(models, "host_memory_cpu", side_effect=AssertionError)):
            models.text_model(install=True)
            api.assert_called_once_with(models.OLLAMA+"/tags", timeout=3)


if __name__ == "__main__":
    unittest.main()
