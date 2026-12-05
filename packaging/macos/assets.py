"""Pinned inputs for the relocatable macOS runtime, TLS CA bundle and software encoder."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile

PYTHON = "3.13.18"
BUILD = "20261201"
RUNTIMES = {
    "arm64": ("aarch64", "268742d897c489ab565f7d6d00079ddf27cf5960abae4901dfb9abe51a774474"),
    "x86_64": ("x86_64", "da5273ffab2c8ea9dcade58c3f9fbf9df8cc43c7838b7d1e65b0a00b8c2e4e06"),
}
SOURCES = {
    "ffmpeg-8.1.4.tar.xz": ("https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz",
                            "8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac"),
    "x264-31e19f92.tar.gz": ("https://codeload.github.com/mirror/x264/tar.gz/31e19f92f00c7003fa115047ce50978bc98c3a0d",
                             "d053c9d86988d6bc78237ca5205865c5ddf99c98ef4cd9927eec8f6d388f6dd9"),
}
CA = ("https://files.pythonhosted.org/packages/6d/39/5eec3296860b94ac20bb8ed807725b88f6adfab3f343df592afd975f5f86/certifi-2026.11.20-py3-none-any.whl",
      "7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f")


def asset(cache, name, url, digest):
    path = cache / name
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
            new = Path(tmp.name)
            try:
                with urlopen(url, timeout=90) as response:
                    shutil.copyfileobj(response, tmp)
                tmp.close()
                verify(new, digest)
                new.replace(path)
            finally:
                new.unlink(missing_ok=True)
    verify(path, digest)
    return path


def verify(path, digest):
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch for {path.name}")


def runtime_member(name):
    if name in ("python/bin/python3", "python/bin/python3.13", "python/lib/libpython3.13.dylib"):
        return True
    path = Path(name)
    return (name.startswith("python/lib/python3.13/") and not set(path.parts[3:]) &
            {"site-packages", "tkinter", "idlelib", "__pycache__", "ensurepip"}
            and not path.name.startswith("_tkinter.") and path.suffix not in (".a", ".o", ".pyc"))


def prepare(arch, cache, resources):
    target, digest = RUNTIMES[arch]
    name = f"cpython-{PYTHON}+{BUILD}-{target}-apple-darwin-install_only_stripped.tar.gz"
    archive = asset(cache, name, f"https://github.com/astral-sh/python-build-standalone/releases/download/{BUILD}/{name}", digest)
    with tarfile.open(archive) as tar:
        tar.extractall(resources, members=(m for m in tar if runtime_member(m.name)), filter="data")
    ca = asset(cache, CA[0].rsplit("/", 1)[-1], *CA)
    with zipfile.ZipFile(ca) as wheel:
        (resources / "cacert.pem").write_bytes(wheel.read("certifi/cacert.pem"))
        (resources / "certifi-LICENSE").write_bytes(wheel.read("certifi-2026.11.20.dist-info/licenses/LICENSE"))
    sources = resources / "CodecSources"
    sources.mkdir()
    for name, (url, digest) in SOURCES.items():
        shutil.copyfile(asset(cache, name, url, digest), sources / name)
    shutil.copyfile(Path(__file__).with_name("codecs.sh"), sources / "codecs.sh")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=RUNTIMES)
    parser.add_argument("cache", type=Path)
    parser.add_argument("resources", type=Path)
    args = parser.parse_args()
    prepare(args.arch, args.cache, args.resources)
