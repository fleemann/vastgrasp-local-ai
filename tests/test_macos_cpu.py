"""Darwin sensors, encoder ownership and media checks on the installed native payload."""
import base64
import ctypes
import os
from pathlib import Path
import signal
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
installed = None
if __name__ == "__main__" and "--installed" in sys.argv:
    index = sys.argv.index("--installed")
    installed = Path(sys.argv[index + 1]).resolve(strict=True)
    del sys.argv[index:index + 2]
sys.path.insert(0, str(installed or ROOT))

import macos_cpu

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC")
SPEC = dict(width=640, height=360, fps=30, frames=7, offset=19, total_frames=60, motion=1)


class Adapter(unittest.TestCase):
    def test_unknown_sensor_data_fails_closed(self):
        for data in (b"", b"300 nan 0", b"1 5 1", b"1 -1 0", b"-1 2 100", b"1 101 0"):
            with self.subTest(data=data), patch("macos_cpu.subprocess.check_output", return_value=data):
                with self.assertRaises(OSError):
                    macos_cpu.host_snapshot()
        with patch("macos_cpu.subprocess.check_output", return_value=b"3221225472 17.4 100"):
            self.assertEqual(macos_cpu.host_snapshot(), (3221225472, 17.4, 100))

    def test_only_fixed_binary_and_destination(self):
        ffmpeg = macos_cpu.BIN / "ffmpeg"
        for args, path in ((["ffmpeg", "/tmp/a"], "/tmp/a"), ([ffmpeg, "relative"], "relative"),
                           ([ffmpeg, "/tmp/a"], "/tmp/b")):
            with self.assertRaises(ValueError):
                macos_cpu.launch_encoder(args, None, path, None)


@unittest.skipUnless(sys.platform == "darwin" and (macos_cpu.BIN / "macos-encoder").is_file(),
                     "requires a built macOS payload; run packaging/macos/test-qa.sh")
class Native(unittest.TestCase):
    def test_live_sensors(self):
        available, busy, pressure = macos_cpu.host_snapshot()
        total = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"]))
        self.assertLessEqual(0, available)
        self.assertLessEqual(available, total)
        self.assertTrue(0 <= busy <= 100)
        self.assertIn(pressure, (0, 100))

    def test_common_camera_and_static_seven_frame_renders(self):
        import cpu_scene
        for motion in (1, 6):
            with self.subTest(motion=motion), tempfile.TemporaryDirectory() as folder:
                film = Path(folder) / "scene.mp4"
                film.write_bytes(cpu_scene._encode(PNG, dict(SPEC, motion=motion), lambda: None))
                self.assertEqual(film.read_bytes()[4:8], b"ftyp")
                pixels = subprocess.check_output([macos_cpu.BIN / "ffmpeg", "-v", "error", "-xerror",
                                                  "-i", film, "-map", "0:v:0", "-f", "rawvideo",
                                                  "-pix_fmt", "yuv420p", "pipe:1"], timeout=15)
                self.assertEqual(len(pixels), 7 * 640 * 360 * 3 // 2)

    def test_kernel_file_size_cap(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as src:
            path = Path(folder) / "oversized.raw"
            src.write(PNG)
            src.seek(0)
            # No FFmpeg -fs option. The OS must independently cap the output file.
            args = [macos_cpu.BIN / "ffmpeg", "-v", "error", "-f", "image2pipe", "-c:v", "png", "-i", "pipe:0",
                    "-vf", "scale=1280:720,tpad=stop_mode=clone:stop=30,format=yuv420p",
                    "-threads", "1", "-f", "rawvideo", path]
            with macos_cpu.launch_encoder(args, src, path, subprocess.DEVNULL) as proc:
                self.assertNotEqual(proc.wait(timeout=15), 0)
            self.assertEqual(path.stat().st_size, 16 * 1024**2)

    def test_one_vcpu_duty_pauses_only_ffmpeg(self):
        # Exercise the single-vCPU path on ordinary multicore CI, using the production guard.
        with tempfile.TemporaryDirectory() as folder, patch.object(macos_cpu.os, "cpu_count", return_value=1):
            path = Path(folder) / "unused"
            args = [macos_cpu.BIN / "ffmpeg", "-nostdin", "-v", "error", "-f", "image2pipe",
                    "-c:v", "png", "-i", "pipe:0", "-c:v", "rawvideo", "-f", "null", path]
            readfd, writefd = os.pipe()
            try:
                with macos_cpu.launch_encoder(args, readfd, path, subprocess.DEVNULL) as proc:
                    try:
                        time.sleep(.15)
                        samples = []
                        for _ in range(50):
                            state = subprocess.check_output(["/bin/ps", "-p", str(proc.pid), "-o", "state="])
                            samples.append(b"T" in state)
                            time.sleep(.013)
                        self.assertTrue(8 <= sum(samples) <= 42, f"stopped in {sum(samples)}/50 samples")
                    finally:
                        proc.kill()
                        proc.wait(timeout=3)
            finally:
                os.close(readfd)
                os.close(writefd)

    def test_worker_sigkill_reaps_the_running_encoder(self):
        # Leave FFmpeg waiting on a pipe so it cannot finish normally before its owner is killed.
        script = """
import os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import macos_cpu
read, write = os.pipe()
dst = Path(sys.argv[2])
proc = macos_cpu.launch_encoder([macos_cpu.BIN / 'ffmpeg', '-nostdin', '-v', 'error',
    '-f', 'image2pipe', '-c:v', 'png', '-i', 'pipe:0', '-f', 'null', dst], read, dst, None)
print(proc.pid, flush=True)
time.sleep(30)
"""
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        def process_image(pid):
            buf = ctypes.create_string_buffer(4096)
            if lib.proc_pidpath(pid, buf, len(buf)) <= 0:
                return None
            return Path(os.fsdecode(buf.value)).resolve()

        with tempfile.TemporaryDirectory() as folder:
            parent = subprocess.Popen([sys.executable, "-I", "-c", script, str(macos_cpu.BIN.parent),
                                       str(Path(folder) / "unused")], stdout=subprocess.PIPE, text=True)
            pid = None
            try:
                import select
                self.assertTrue(select.select([parent.stdout], [], [], 5)[0], "no encoder PID")
                pid = int(parent.stdout.readline())
                deadline = time.monotonic() + 5
                binary = (macos_cpu.BIN / "ffmpeg").resolve()
                while process_image(pid) != binary and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertEqual(process_image(pid), binary)
                parent.kill()
                parent.wait(timeout=3)
                deadline = time.monotonic() + 4
                while process_image(pid) == binary and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertNotEqual(process_image(pid), binary, "encoder outlived its killed worker")
            finally:
                parent.kill()
                parent.wait(timeout=3)
                parent.stdout.close()
                if pid and process_image(pid) == (macos_cpu.BIN / "ffmpeg").resolve():
                    os.kill(pid, signal.SIGKILL)

    @unittest.skipUnless(installed, "requires the packaged interpreter and CA bundle")
    def test_bundled_tls_and_runtime(self):
        resources = installed.parent
        self.assertTrue(Path(sys.executable).resolve().is_relative_to(resources / "python"))
        ca = resources / "cacert.pem"
        self.assertEqual(Path(ssl.get_default_verify_paths().cafile).resolve(), ca.resolve())
        ctx = ssl.create_default_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        self.assertGreater(ctx.cert_store_stats()["x509_ca"], 100)


if __name__ == "__main__":
    if installed and (sys.platform != "darwin" or not (macos_cpu.BIN / "macos-encoder").is_file()):
        sys.exit("Missing installed macOS encoder guard")
    unittest.main(verbosity=2)
