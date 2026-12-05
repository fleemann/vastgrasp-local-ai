"""Run with the installed embedded runtime: runtime/python.exe -I test_windows_cpu.py -v."""
import base64
from contextlib import ExitStack
import hashlib
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from unittest.mock import patch

if sys.platform == "win32":
    installed = Path(sys.executable).resolve().parent.parent
    sys.path.insert(0, str(installed if (installed / "windows_cpu.py").exists() else Path(__file__).resolve().parents[1]))
    import cpu_scene
    import windows_cpu as native

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC")
SPEC = dict(width=640, height=360, fps=30, frames=7, offset=9, total_frames=37, motion=5)


def color_chart():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = bytearray()
    for y in range(90):
        pixels.append(0)  # unfiltered RGB scanline
        for x in range(160):
            pixels.extend((x + 30, 2*y + 10, 200 if x//25 % 2 else 45))
    header = struct.pack(">2I5B", 160, 90, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


def running_encoder(stack, *, long=False):
    folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    src = stack.enter_context(tempfile.TemporaryFile())
    src.write(PNG)
    src.seek(0)
    output = folder / "scene.mp4"
    spec = dict(SPEC, width=1920, height=1080, frames=180, total_frames=180, offset=0) if long else SPEC
    args = cpu_scene.encoder_args(spec, 2, str(output))
    process = stack.enter_context(native.launch_encoder(args, src, output, subprocess.DEVNULL))
    return process, output


@unittest.skipUnless(sys.platform == "win32", "Windows native process APIs required")
class WindowsCPU(unittest.TestCase):
    def test_snapshot(self):
        available, busy, pressure = native.host_snapshot()
        self.assertGreater(available, 0)
        self.assertTrue(0 <= busy <= 100)
        self.assertIn(pressure, (0, 100))

    def test_installed_encoder_and_exact_duration(self):
        with native.BIN.open("rb") as binary:
            self.assertEqual(hashlib.file_digest(binary, "sha256").hexdigest(),
                             "ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07")
        result = cpu_scene._encode(PNG, SPEC, lambda: None)
        mvhd = result.index(b"mvhd")
        self.assertEqual(struct.unpack_from(">II", result, mvhd+16), (15360, 7*512))
        self.assertIn(b"avc1", result)
        self.assertLess(len(result), native.FILE_LIMIT)

    def test_packaged_workflow_pixel_quality_and_fractional_duration(self):
        png = color_chart()
        spec = dict(SPEC, frames=31, offset=19, total_frames=59, motion=1)
        encoded = cpu_scene._encode(png, spec, lambda: None)
        self.assertEqual(struct.unpack_from(">II", encoded, encoded.index(b"mvhd")+16), (15360, 31*512))

        small = "scale=64:36:flags=area,format=rgb24"
        # Uncompressed independent reference for the rightward camera move.
        reference_filter = ("scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
                            "zoompan=z='1.14':x='(iw-iw/zoom)*(on+19)/59':y='ih/2-(ih/zoom/2)'"
                            ":d=31:s=640x360:fps=30,setsar=1,format=yuv420p," + small)
        def raster(input_args, filters, source=None):
            args = [str(native.BIN), "-nostdin", "-v", "error", "-xerror", "-filter_threads", "1",
                    "-threads", "1", *input_args, "-vf", filters, "-fps_mode", "passthrough",
                    "-threads", "1", "-f", "rawvideo", "pipe:1"]
            return subprocess.check_output(args, input=source, timeout=30)
        expected = raster(["-f", "image2pipe", "-c:v", "png", "-i", "pipe:0"], reference_filter, png)
        with tempfile.TemporaryDirectory() as tmp:
            mp4 = Path(tmp)/"result.mp4"
            mp4.write_bytes(encoded)
            actual = raster(["-i", str(mp4)], small)
        size = 64*36*3
        self.assertEqual(len(expected), 31*size)
        self.assertEqual(len(actual), len(expected))
        self.assertNotEqual(expected[:size], expected[-size:])
        max_mean = max_rms = 0
        for start in range(0, len(actual), size):
            for channel in range(3):
                section = slice(start+channel, start+size, 3)
                error = [a-b for a, b in zip(actual[section], expected[section])]
                max_mean = max(max_mean, sum(map(abs, error))/len(error))
                max_rms = max(max_rms, math.sqrt(sum(x*x for x in error)/len(error)))
        # Same per-frame/channel thresholds used for delivery acceptance.
        self.assertLessEqual(max_mean, 4)
        self.assertLessEqual(max_rms, 10)
        print(f"31 frames, 15872/15360 s, worst channel MAE {max_mean:.3f}, RMS {max_rms:.3f}")

    def test_kernel_reports_limits(self):
        C, W = native.C, native.W
        with ExitStack() as stack:
            proc, out = running_encoder(stack, long=True)
            in_job = W.BOOL()
            native.checked(native.api("IsProcessInJob", W.BOOL, native.HANDLE, native.HANDLE, native.PTR)(
                int(proc._handle), proc._job, C.byref(in_job)))
            self.assertTrue(in_job.value)
            limits = native.ExtendedLimits()
            native.checked(native.api("QueryInformationJobObject", W.BOOL, native.HANDLE, C.c_int, native.PTR,
                                      W.DWORD, native.PTR)(proc._job, 9, C.byref(limits), C.sizeof(limits), None))
            if not limits.basic.flags and hasattr(C.WinDLL("ntdll"), "wine_get_version"):
                self.skipTest("Wine 10 does not report these Job Object limits; requires a Windows kernel")
            self.assertEqual(limits.basic.flags & 0x211e, 0x211a)  # PROCESS_TIME, never JOB_TIME
            self.assertEqual(limits.basic.process_time, 60*10**7)
            self.assertEqual(limits.basic.active, 1)
            self.assertIn(limits.basic.affinity.bit_count(), (1, 2))
            self.assertEqual(limits.process_memory, 768*1024**2)
    def test_single_cpu_hard_cap(self):
        C, W = native.C, native.W
        with ExitStack() as stack:
            parent = native.api("GetCurrentProcess", native.HANDLE)()
            allowed, system = native.SIZE(), native.SIZE()
            native.checked(native.api("GetProcessAffinityMask", W.BOOL, native.HANDLE, native.PTR, native.PTR)(
                parent, C.byref(allowed), C.byref(system)))
            change = native.api("SetProcessAffinityMask", W.BOOL, native.HANDLE, native.SIZE)
            native.checked(change(parent, allowed.value & -allowed.value))
            stack.callback(lambda: native.checked(change(parent, allowed.value)))
            try:
                proc, _ = running_encoder(stack, long=True)
                cap = native.CpuRate()
                native.checked(native.api("QueryInformationJobObject", W.BOOL, native.HANDLE, C.c_int,
                                          native.PTR, W.DWORD, native.PTR)(
                    proc._job, 15, C.byref(cap), C.sizeof(cap), None))
            except OSError as exc:
                if hasattr(C.WinDLL("ntdll"), "wine_get_version") and exc.winerror in (50, 87, 120):
                    self.skipTest("Wine lacks Job Object CPU rate control; requires native Windows")
                raise
            self.assertEqual(cap.flags & 5, 5)
            self.assertEqual(cap.hundredths, 6000)

    def test_output_byte_limit_against_another_writer(self):
        with ExitStack() as stack:
            proc, out = running_encoder(stack, long=True)
            result = subprocess.run([sys.executable, "-I", __file__, "--write-at-limit", str(out)], timeout=10)
            if result.returncode == 23 and hasattr(native.C.WinDLL("ntdll"), "wine_get_version"):
                self.skipTest("Wine permits a WriteFile across a mandatory byte-range lock; requires native NTFS")
            self.assertEqual(result.returncode, 0)
            self.assertLessEqual(out.stat().st_size, native.FILE_LIMIT)

    def test_parent_death_closes_job(self):
        # Hold a Windows process handle across the parent's death to avoid PID reuse.
        with tempfile.TemporaryDirectory() as tmp:
            # The deliberately terminated holder cannot clean its TemporaryDirectory.
            env = dict(os.environ, TEMP=tmp, TMP=tmp)
            with subprocess.Popen([sys.executable, "-I", __file__, "--hold"], env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, encoding="ascii") as holder:
                try:
                    pid = int(holder.stdout.readline())
                    hp = native.checked(native.api("OpenProcess", native.HANDLE, native.DWORD, native.W.BOOL,
                                                   native.DWORD)(0x100000, False, pid))
                    try:
                        wait = native.api("WaitForSingleObject", native.DWORD, native.HANDLE, native.DWORD)
                        self.assertEqual(wait(hp, 0), 258)
                        holder.kill()
                        holder.wait(timeout=10)
                        self.assertEqual(wait(hp, 2000), 0)
                    finally:
                        native.close(hp)
                finally:
                    holder.kill()

    def test_watchdog_and_wrong_paths(self):
        with patch.object(native, "WALL_SECONDS", .05), ExitStack() as stack:
            proc, _ = running_encoder(stack, long=True)
            self.assertNotEqual(proc.wait(timeout=10), 0)
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as src:
            output = Path(tmp) / "out.mp4"
            with self.assertRaises(ValueError):
                native.launch_encoder(["ffmpeg.exe", str(output)], src, output, None)
            with self.assertRaises(ValueError):
                native.launch_encoder([str(native.BIN), str(output)], src, Path(tmp)/"other.mp4", None)
            output.write_bytes(b"existing data")
            with self.assertRaises(ValueError):
                native.launch_encoder([str(native.BIN), str(output)], src, output, None)
            self.assertEqual(output.read_bytes(), b"existing data")


if __name__ == "__main__":
    if sys.argv[1:] == ["--hold"]:
        with ExitStack() as stack:
            proc, _ = running_encoder(stack, long=True)
            print(proc.pid, flush=True)
            sys.stdin.read(1)
    elif sys.argv[1:2] == ["--write-at-limit"]:
        import errno
        with open(sys.argv[2], "r+b", buffering=0) as probe:
            for offset in (native.FILE_LIMIT-1, native.FILE_LIMIT, native.FILE_LIMIT+100):
                probe.seek(offset)
                try:
                    probe.write(b"XX")
                except OSError as exc:
                    if exc.errno != errno.EACCES and getattr(exc, "winerror", None) != 33:
                        raise
                else:
                    sys.exit(23)
    else:
        unittest.main()
