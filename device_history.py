"""Send measured host activity while this paired device participates."""
import contextlib
import math
import shutil
import subprocess
import sys
import threading
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError

from device_http import exchange


def cpu_times():
    if sys.platform == "win32":
        from windows_cpu import cpu_times as system_times

        idle, total = system_times()
        return total, idle
    # Linux guest counters are already included in user/nice. I/O wait is idle.
    fields = Path("/proc/stat").read_text().partition("\n")[0].split()
    if len(fields) < 9 or fields[0] != "cpu":
        raise ValueError("CPU counters")
    ticks = list(map(int, fields[1:9]))
    return sum(ticks), ticks[3] + ticks[4]


def cpu_percent():
    if sys.platform == "darwin":
        from macos_cpu import host_snapshot

        return host_snapshot()[1]
    total, idle = cpu_times()
    time.sleep(.25)
    end, rest = cpu_times()
    elapsed = end - total
    if elapsed > 0 and 0 <= rest - idle <= elapsed:
        return 100 * (1 - (rest - idle) / elapsed)
    return None


def gpu_percent():
    executable = shutil.which("nvidia-smi")
    if not executable:
        return None
    result = subprocess.run(
        [executable, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
        capture_output=True, check=True, timeout=3, text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    cards = [float(line) for line in result.stdout.splitlines()]
    if cards and all(0 <= value <= 100 for value in cards):
        return sum(cards) / len(cards)
    return None


def measured(sensor):
    try:
        value = sensor()
        if value is not None and math.isfinite(value) and 0 <= value <= 100:
            return round(value, 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def report_once(origin, token, enabled=lambda: True):
    cpu, gpu = measured(cpu_percent), measured(gpu_percent)
    if not enabled() or (cpu is None and gpu is None):
        return False
    sample = dict(measured_at_ms=time.time_ns() // 1_000_000, cpu_pct=cpu, gpu_pct=gpu)
    receipt = exchange(origin + "/v1/device/history/sample", sample, token, timeout=3, limit=256)
    return receipt.get("received") is True


@contextlib.contextmanager
def reporting(origin, token, enabled=lambda: True):
    stop = threading.Event()

    def loop():
        delay = 60
        while not stop.is_set():
            if enabled():
                try:
                    report_once(origin, token, enabled)
                    delay = 60
                except HTTPError as exc:
                    exc.close()
                    if exc.code in (401, 403, 404):
                        return
                    delay = min(900, 2 * delay)
                except (OSError, ValueError, HTTPException):
                    delay = min(900, 2 * delay)
            else:
                delay = 60
            if stop.wait(delay):
                return

    thread = threading.Thread(target=loop, name="device-history", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=7)
