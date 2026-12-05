"""Bounded CPU scene encoding. No models, network inputs, user paths or supplied filter graphs."""
import base64
import ctypes
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

PROFILE = "cpu_scene_v1"
LIMIT = 16 * 1024**2
NATIVE_DESKTOP = sys.platform in ("darwin", "win32")
if NATIVE_DESKTOP:
    FFMPEG = str(Path(__file__).resolve().parent / "bin" / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"))
else:
    FFMPEG = "/usr/bin/ffmpeg"
FIELDS = ("width", "height", "fps", "frames", "offset", "total_frames", "motion")
SIZES = ((1920, 1080), (1280, 720), (640, 360))
# formats.camera_filter uses a 2x intermediate and indexes the original, uncut shot.
MOVES = (
    ("1+0.14*t", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    ("1.14", "(iw-iw/zoom)*t", "ih/2-(ih/zoom/2)"),
    ("1.16-0.14*t", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*0.35"),
    ("1.14", "(iw-iw/zoom)*(1-t)", "ih/2-(ih/zoom/2)"),
    ("1+0.16*t", "(iw-iw/zoom)*0.7", "(ih-ih/zoom)*0.3"),
    ("1.12", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-t)"),
)


def validate_spec(spec):
    if (not isinstance(spec, dict) or spec.keys() != set(FIELDS)
            or not all(type(v) is int for v in spec.values())
            or (spec["width"], spec["height"]) not in SIZES or spec["fps"] != 30
            or not 1 <= spec["frames"] <= 180 or not 1 <= spec["total_frames"] <= 18000
            or not 0 <= spec["offset"] <= spec["total_frames"] - spec["frames"]
            or not 0 <= spec["motion"] <= 6):
        raise ValueError("Ungültige CPU-Szenenparameter.")


def camera(spec):
    w, h, n = spec["width"], spec["height"], spec["frames"]
    if spec["motion"] == 6:
        return f"scale={w}:{h},setsar=1,tpad=stop_mode=clone:stop={n-1}"
    frame = f"(on+{spec['offset']})" if spec["offset"] else "on"
    progress = f"{frame}/{spec['total_frames']}"
    z, x, y = (term.replace("t", progress) for term in MOVES[spec["motion"]])
    return (f"scale={2*w}:{2*h}:force_original_aspect_ratio=increase,crop={2*w}:{2*h},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps=30,setsar=1")


def encoder_cpus():
    cpus = sorted(os.sched_getaffinity(0))[:2]
    # A 1-vCPU quota need not restrict affinity. Avoid creating our own PSI
    # by running two encoder threads against a single cgroup CPU allowance.
    base = Path("/sys/fs/cgroup")
    record = next(line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines() if line.startswith("0::"))
    if not record.startswith("/") or ".." in Path(record).parts:
        raise ValueError("Ungültige cgroup.")
    group = base / record.lstrip("/")
    while True:
        limit = group / "cpu.max"
        if limit.is_file():
            quota, period = limit.read_text().split()
            if quota != "max" and int(quota) < 2*int(period):
                return cpus[:1]
        if group == base:
            return cpus
        group = group.parent


def exec_encoder(parent, spec):
    # Configure the child after spawning. The lease renewal thread never runs a preexec_fn.
    import resource
    validate_spec(spec)
    libc = ctypes.CDLL(None)
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise RuntimeError("Auftragsprozess beendet.")
    if libc.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        raise OSError("Prozessschutz fehlt.")
    for kind, cap in ((resource.RLIMIT_AS, 768*1024**2), (resource.RLIMIT_CPU, 60),
                      (resource.RLIMIT_FSIZE, LIMIT), (resource.RLIMIT_CORE, 0)):
        _, hard = resource.getrlimit(kind)
        value = cap if hard == resource.RLIM_INFINITY else min(cap, hard)
        resource.setrlimit(kind, (value, value))
    os.nice(5)
    # Limit library thread pools as well as FFmpeg's decoder, filter and encoder.
    cpus = encoder_cpus()
    os.sched_setaffinity(0, cpus)
    env = {"LC_ALL": "C", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MALLOC_ARENA_MAX": "2"}
    if Path("/.flatpak-info").is_file():
        env["LD_LIBRARY_PATH"] = "/app/lib/vastgrasp-codecs"
    os.execve(FFMPEG, encoder_args(spec, len(cpus), "/proc/self/fd/1"), env)


def encoder_args(spec, threads, output):
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror", "-y",
            "-max_alloc", str(128*1024**2), "-filter_threads", "1", "-protocol_whitelist", "pipe",
            "-err_detect", "explode", "-f", "image2pipe", "-c:v", "png", "-threads", "1", "-framerate", "30",
            "-i", "pipe:0", "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1",
            "-vf", camera(spec), "-frames:v", str(spec["frames"]), "-c:v", "libx264", "-threads", str(threads),
            "-preset", "veryfast", "-crf", "17", "-maxrate", "16M", "-bufsize", "4M", "-pix_fmt", "yuv420p",
            "-video_track_timescale", "15360", "-movie_timescale", "15360",
            "-fs", str(LIMIT), "-protocol_whitelist", "file", "-f", "mp4", output]


def _encode(png, spec, check):
    validate_spec(spec)
    check()
    if NATIVE_DESKTOP:
        return native_encode(png, spec, check)
    with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst:
        src.write(png)
        src.seek(0)
        command = [sys.executable, "-I", str(Path(__file__).resolve()), str(os.getpid()),
                   *(str(spec[key]) for key in FIELDS)]
        proc = subprocess.Popen(command, stdin=src, stdout=dst, stderr=subprocess.DEVNULL,
                                env={"LC_ALL": "C"}, close_fds=True)
        wait_for_encoder(proc, check)
        dst.seek(0)
        return read_result(dst)


def wait_for_encoder(proc, check):
    try:
        deadline = time.monotonic() + 90
        while proc.poll() is None:
            check()
            if time.monotonic() >= deadline:
                raise TimeoutError("Zeitlimit für CPU-Szene erreicht.")
            try:
                proc.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                pass
        check()
        if proc.returncode:
            raise ValueError("CPU-Szene konnte nicht vollständig kodiert werden.")
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def read_result(file):
    if not 0 < os.fstat(file.fileno()).st_size < LIMIT:
        raise ValueError("Ungültige Größe der CPU-Szene.")
    data = file.read(LIMIT)
    if data[4:8] != b"ftyp":
        raise ValueError("Ungültige CPU-Szene.")
    return data


def native_encode(png, spec, check):
    if sys.platform == "win32":
        from windows_cpu import launch_encoder
    else:
        from macos_cpu import launch_encoder
    with tempfile.TemporaryDirectory(prefix="vastgrasp-scene-") as folder, tempfile.TemporaryFile() as src:
        dst = Path(folder) / "scene.mp4"
        src.write(png)
        src.seek(0)
        threads = 1 if (os.cpu_count() or 1) < 4 else 2
        args = encoder_args(spec, threads, str(dst))
        with launch_encoder(args, src, dst, subprocess.DEVNULL) as proc:
            wait_for_encoder(proc, check)
        with dst.open("rb") as file:
            return read_result(file)


def render(png, spec, check):
    from compute_profiles import still_png
    from device_resources import cpu_scene_admitted
    if not cpu_scene_admitted():
        raise RuntimeError("CPU- oder RAM-Reserve reicht nicht aus.")
    last = 0
    def guard():
        nonlocal last
        check()
        if time.monotonic()-last >= 1:
            last = time.monotonic()
            if not cpu_scene_admitted(active=True):
                raise RuntimeError("CPU-Szene wegen Ressourcendruck angehalten.")
    if not 0 < len(png) <= LIMIT:
        raise ValueError("PNG überschreitet das Limit.")
    return _encode(still_png(png), spec, guard)


# Probe the installed binary and libraries, including an actual software encode.
_probe_at = 0.0
_ready = False


def available():
    global _probe_at, _ready
    if not (sys.platform.startswith("linux") or NATIVE_DESKTOP) or not os.access(FFMPEG, os.X_OK):
        return False
    if not _probe_at or time.monotonic()-_probe_at > 60:
        try:
            pixel = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC")
            _encode(pixel, dict(zip(FIELDS, (640,360,30,1,0,1,0))), lambda: None)
            _ready = True
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            _ready = False
        _probe_at = time.monotonic()
    return _ready


if __name__ == "__main__":
    if len(sys.argv) != 2 + len(FIELDS):
        sys.exit(2)
    exec_encoder(int(sys.argv[1]), dict(zip(FIELDS, map(int, sys.argv[2:]))))
