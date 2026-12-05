"""macOS CPU-scene adapter. Both executables live in the installed, architecture-specific payload."""
import math
import os
from pathlib import Path
import subprocess

BIN = Path(__file__).resolve().parent / "bin"
ENV = {"LC_ALL": "C", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}


def host_snapshot():
    """Return estimated reclaimable bytes, aggregate busy CPU %, and memory pressure %.

    Headroom includes free pages (already including speculative pages) and at most the
    inactive/file-backed remainder. CPU is the non-idle fraction across logical CPUs over
    a short sample. Pressure is categorical: normal=0, warning or critical=100.
    Unknown or unreadable sensors raise OSError, so admission can fail closed.
    """
    try:
        raw = subprocess.check_output([BIN / "macos-encoder", "--snapshot"], env=ENV,
                                      stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
        available, busy, pressure = raw.split()
        available, busy, pressure = int(available), float(busy), int(pressure)
        if available < 0 or not math.isfinite(busy) or not 0 <= busy <= 100 or pressure not in (0, 100):
            raise ValueError
        return available, busy, pressure
    except (ValueError, subprocess.SubprocessError) as exc:
        raise OSError("macOS-Ressourcenmessung fehlgeschlagen.") from exc


def launch_encoder(args, src, dst_path, stderr):
    """Start the fixed encoder in its own guarded process group; the returned PID becomes FFmpeg."""
    dst = os.fspath(dst_path)
    if (len(args) < 2 or os.fspath(args[0]) != str(BIN / "ffmpeg")
            or not os.path.isabs(dst) or os.fspath(args[-1]) != dst):
        raise ValueError("Unerwarteter Encoder- oder Ausgabepfad.")
    duty = "50" if (os.cpu_count() or 1) == 1 else "100"
    return subprocess.Popen([BIN / "macos-encoder", str(os.getpid()), duty, *args], stdin=src,
                            stdout=subprocess.DEVNULL, stderr=stderr, env=ENV,
                            close_fds=True, start_new_session=True)
