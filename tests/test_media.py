"""Resumable model downloads against a loopback file server with small stand-in files."""
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

installed = Path(sys.executable).resolve().parent.parent
sys.path.insert(0, str(installed if (installed / "device_media.py").exists() else Path(__file__).resolve().parents[1]))
import device_media as media

FLUX = media.FLUX


class Source:
    """Serves the files, optionally cutting a transfer short or ignoring Range."""
    def __init__(self, files):
        self.files, self.requests, self.cut, self.ranges = files, [], None, True


@contextmanager
def serve(source):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            data = source.files[self.path.lstrip("/")]
            start = 0
            wanted = self.headers.get("Range")
            source.requests.append((self.path.lstrip("/"), wanted))
            if wanted and source.ranges:
                start = int(wanted.removeprefix("bytes=").rstrip("-"))
                if start >= len(data):
                    self.send_response(416)
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            else:
                self.send_response(200)
            body = data[start:]
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if source.cut is not None:
                body, source.cut = body[:source.cut], None
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()


class Downloads(unittest.TestCase):
    def setUp(self):
        self.files = {name: (name.encode() * 40000)[:300000 + 7 * n] for n, name in enumerate(media.PLACES[FLUX])}
        self.source = Source(dict(self.files))
        self.stop = threading.Event()

    def run_install(self, root, origin, lines=None):
        files = tuple(media.Artifact(folder, name, origin + name, len(self.files[name]),
                                     hashlib.sha256(self.files[name]).hexdigest(), "test")
                      for name, folder in media.PLACES[FLUX].items())
        with patch.dict(media.ARTIFACTS, {FLUX: files}), patch.object(media, "CHUNK", 4096), \
             patch.object(media, "HEADROOM", 0):
            return media.install(FLUX, (lines if lines is not None else []).append, self.stop, root)

    def test_interrupted_download_resumes_and_existing_files_are_reused(self):
        first = next(iter(self.files))
        with tempfile.TemporaryDirectory() as folder, serve(self.source) as origin:
            root = Path(folder)
            self.source.cut = 100000
            with self.assertRaises(OSError):
                self.run_install(root, origin)
            part = root / media.PLACES[FLUX][first] / (first + ".part")
            kept = part.stat().st_size
            self.assertTrue(0 < kept <= 100000)
            lines = []
            self.run_install(root, origin, lines)
            self.assertIn((first, f"bytes={kept}-"), self.source.requests)  # Continued, not restarted.
            for name, place in media.PLACES[FLUX].items():
                self.assertEqual((root / place / name).read_bytes(), self.files[name])
            self.assertFalse(part.exists())
            self.assertIn("alle 3 Dateien", lines[-1])
            self.assertTrue(any("%" in line for line in lines))
            before = len(self.source.requests)
            self.run_install(root, origin)
            self.assertEqual(len(self.source.requests), before)  # Nothing is fetched twice.

    def test_wrong_content_is_never_installed(self):
        first = next(iter(self.files))
        with tempfile.TemporaryDirectory() as folder, serve(self.source) as origin:
            root = Path(folder)
            self.source.files[first] = b"x" * len(self.files[first])
            with self.assertRaises(ValueError):
                self.run_install(root, origin)
            target = root / media.PLACES[FLUX][first] / first
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(first + ".part").exists())
            # A file that changed on disk after its receipt was written is fetched again.
            self.source.files[first] = self.files[first]
            self.run_install(root, origin)
            target.write_bytes(b"y" * len(self.files[first]))
            self.run_install(root, origin)
            self.assertEqual(target.read_bytes(), self.files[first])

    def test_server_without_ranges_restarts_the_file(self):
        first = next(iter(self.files))
        with tempfile.TemporaryDirectory() as folder, serve(self.source) as origin:
            root = Path(folder)
            self.source.cut = 50000
            with self.assertRaises(OSError):
                self.run_install(root, origin)
            self.source.ranges = False
            self.run_install(root, origin)
            self.assertEqual((root / media.PLACES[FLUX][first] / first).read_bytes(), self.files[first])

    def test_space_and_stop(self):
        with tempfile.TemporaryDirectory() as folder, serve(self.source) as origin:
            with patch.object(media.shutil, "disk_usage", return_value=media.shutil._ntuple_diskusage(0, 0, 1000)), self.assertRaises(RuntimeError):
                self.run_install(Path(folder), origin)
            self.stop.set()
            with self.assertRaises(InterruptedError):
                self.run_install(Path(folder), origin)

    def test_manifest(self):
        for profile in (media.FLUX, media.LTX):
            self.assertTrue(media.complete(profile))
        self.assertEqual(sum(a.size for a in media.ARTIFACTS[media.FLUX]), 12451817860)
        with self.assertRaises(ValueError):  # Gated upstream: never attempted without a permitted source.
            media.install(media.LTX, lambda text: None, self.stop, Path("unused"))
        self.assertFalse(media.RELEASED)


if __name__ == "__main__":
    unittest.main()
