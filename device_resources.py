"""Read-only host and GPU telemetry. Missing mandatory sensors inhibit automatic work."""
import ctypes as C
from dataclasses import dataclass
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path
import time

GIB = 1024**3
# Headroom at admission includes a working allowance for a cold model.
START_VRAM = {"ollama_text_v1": 8, "ollama_text_v2": 8, "flux_image_v1": 10, "ltx_video_v1": 22.25}
# Which card is worth it for text models.
#
# A card below START_VRAM holds only part of a model; Ollama computes the rest on the CPU. Every token then
# passes through the CPU layers, so the split is only faster than the CPU alone when nearly the whole model
# sits on the card. Measured on 2026-12-06 with qwen2.5:7b (5.7 GiB at a context of 4096, 9.0 GiB at 32768)
# on a GTX 1050 Ti with 4 GiB and a six-core CPU: 0.8 to 2.3 tokens per second split, 3.5 to 4.8 on the
# CPU alone. Below LOW_VRAM nothing is set up. From LOW_VRAM on, a card takes most of the model, and the
# computer needs LOW_RAM of memory so the CPU share never squeezes its owner. Whatever the card, a text
# model is only offered after its trial run reached MIN_SPEED under the limits of a real job.
# Media graphs have no such mode here.
LOW_VRAM = 6
MEASURED = sys.platform == "win32"  # Only there a trial run measures a partly loaded model before it is offered.
LOW_RAM = 15   # Computers sold with 16 GiB report a little less.
MIN_SPEED = 6  # Tokens per second. The CPU alone stays below it, a card that holds the model is far above.
TEXT_PROFILES = ("ollama_text_v1", "ollama_text_v2")


def low_memory(total):
    """Whether a card of this size in bytes runs text models partly on the CPU."""
    return MEASURED and LOW_VRAM * GIB <= total < START_VRAM["ollama_text_v1"] * GIB


def text_tier(vram, ram=None):
    """"full", "low" or "" for a card and a computer of these sizes in bytes. ram None skips the memory rule."""
    if vram >= START_VRAM["ollama_text_v1"] * GIB:
        return "full"
    return "low" if low_memory(vram) and (ram is None or ram >= LOW_RAM * GIB) else ""


# Text on the processor alone.
#
# A computer without a card for text models can still answer with its processor: 3.5 to 4.8 tokens per
# second in the measurement above. That is slow, and a job holds the whole model in memory, so it is off
# until the owner switches it on in the device window. The context is sized to the job, the model leaves
# memory right after it, and only a part of the processor's threads computes.
CPU_SPEED = 2      # Tokens per second a trial run has to reach on the processor.
CPU_TEXT_RAM = 7   # GiB of available memory before a job is taken and before the model is downloaded.
CPU_CONTEXTS = {4096: 6.5, 8192: 7, 16384: 8.5, 32768: 11.5}  # Context -> GiB of available memory a job of that size needs.


def cpu_text(vram, ram):
    """Whether this computer runs the text model on its processor. Sizes in bytes."""
    return bool(MEASURED and ram and ram >= LOW_RAM * GIB and not text_tier(vram, ram))


_cpu_text = []


def cpu_text_here():
    """cpu_text for the hardware of this computer, read once."""
    if not _cpu_text:
        try:
            vram = max(card.total for card in Nvidia().sample())
        except (OSError, ValueError, AttributeError):
            vram = 0
        _cpu_text.append(cpu_text(vram, total_memory()))
    return _cpu_text[0]


def cpu_threads():
    """Threads a text job on the processor may use: a quarter of the logical ones, so the owner keeps the rest."""
    return max(2, min(8, (os.cpu_count() or 4) // 4))


def cpu_context(messages, max_tokens):
    """Smallest context that holds a job. Two bytes per token is a cautious estimate."""
    need = sum(len(m["content"].encode()) for m in messages) // 2 + 16 * len(messages) + max_tokens + 256
    return next((size for size in CPU_CONTEXTS if size >= need), 32768)


def cpu_text_allowed(host, active=False):
    """Whether the processor may take or continue a text job with these host readings."""
    available, cpu, memory = host
    return (all(math.isfinite(x) and x >= 0 for x in host) and available >= (1 if active else CPU_TEXT_RAM) * GIB
            and cpu < cpu_limit(active) and memory < (5 if active else 1))


class MemoryTotal(C.Structure):
    _fields_ = [("length", C.c_ulong), ("load", C.c_ulong)] + [(name, C.c_ulonglong) for name in (
        "total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "extended")]


def total_memory():
    """Installed memory in bytes, 0 where the system does not say."""
    try:
        if sys.platform == "win32":
            status = MemoryTotal(length=C.sizeof(MemoryTotal))
            return status.total if C.windll.kernel32.GlobalMemoryStatusEx(C.byref(status)) else 0
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError, AttributeError):
        return 0


def text_floor(total):
    """Free graphics memory in bytes a text model needs at admission on a card of this size."""
    return max(2 * GIB, total - GIB) if low_memory(total) else START_VRAM["ollama_text_v1"] * GIB


class PowerStatus(C.Structure):
    _fields_ = [("line", C.c_ubyte), ("flag", C.c_ubyte), ("percent", C.c_ubyte), ("saver", C.c_ubyte),
                ("life", C.c_ulong), ("full", C.c_ulong)]


_battery = {"at": -60.0, "value": False}


def on_battery():
    """Whether this computer draws from its battery right now. False for a desktop and where the system does not say.

    Jobs for others run only on mains power, so nobody's battery drains faster on the way.
    """
    try:
        if sys.platform == "win32":
            status = PowerStatus()
            return bool(C.windll.kernel32.GetSystemPowerStatus(C.byref(status))) and status.line == 0
        if sys.platform == "darwin":
            if time.monotonic() - _battery["at"] >= 15:  # pmset is a process start. Ask it rarely.
                import subprocess
                out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
                _battery.update(at=time.monotonic(), value="Battery Power" in out.split("\n")[0])
            return _battery["value"]
        for supply in Path("/sys/class/power_supply").iterdir():
            # A mouse or headset reports its own battery with the scope "Device".
            scope = supply / "scope"
            if ((supply / "type").read_text().strip() == "Battery"
                    and not (scope.exists() and scope.read_text().strip() == "Device")
                    and (supply / "status").read_text().strip() == "Discharging"):
                return True
        return False
    except (OSError, ValueError, AttributeError, IndexError):
        return False


def pressure(path):
    line = next(s for s in path.read_text().splitlines() if s.startswith("some "))
    value = float(dict(field.split("=") for field in line.split()[1:])["avg10"])
    if not 0 <= value <= 100:
        raise ValueError("PSI")
    return value


def host_memory_cpu(counters=None):
    if sys.platform == "win32":
        from windows_cpu import host_snapshot
        return host_snapshot()
    if sys.platform == "darwin":
        from macos_cpu import host_snapshot
        return host_snapshot()
    mem = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    headroom = int(mem["MemAvailable"].split()[0]) * 1024
    cpu = pressure(Path("/proc/pressure/cpu"))
    ram = pressure(Path("/proc/pressure/memory"))
    record = next(s[3:] for s in Path("/proc/self/cgroup").read_text().splitlines() if s.startswith("0::"))
    base = Path("/sys/fs/cgroup")
    if not record.startswith("/") or ".." in Path(record).parts or not (base/"cgroup.controllers").is_file():
        raise ValueError("cgroup v2")
    group = base/record.lstrip("/")
    while True:
        if counters is not None:
            stat = dict(line.split() for line in (group/"cpu.stat").read_text().splitlines())
            if "nr_periods" in stat:
                per, throttled = int(stat["nr_periods"]), int(stat["nr_throttled"])
                old_per, old_throttled = counters.get(group, (per, throttled))
                counters[group] = per, throttled
                if per > old_per:
                    cpu = max(cpu, 100*(throttled-old_throttled)/(per-old_per))
        cpu = max(cpu, pressure(group/"cpu.pressure"))
        ram = max(ram, pressure(group/"memory.pressure"))
        if group == base:
            # A namespaced mount may present its limited cgroup as the root.
            if not (group/"memory.max").exists():
                break
        for limit in ("memory.max", "memory.high"):
            value = (group/limit).read_text().strip()
            if value != "max":
                headroom = min(headroom, int(value)-int((group/"memory.current").read_text()))
        if group == base:
            break
        group = group.parent
    return headroom, cpu, ram


def cpu_limit(active):
    # Native counters report processor utilization, Linux reports scheduler pressure.
    return (90 if active else 65) if sys.platform in ("win32", "darwin") else (25 if active else 10)


def cpu_scene_allowed(host, active=False):
    available, cpu, memory = host
    return (all(math.isfinite(x) and x >= 0 for x in host)
            and available >= (1 if active else 2)*GIB
            and cpu < cpu_limit(active) and memory < (5 if active else 1))


def cpu_scene_admitted(active=False, host=None):
    try:
        return ((sys.platform.startswith("linux") or sys.platform in ("win32", "darwin"))
                and cpu_scene_allowed(host if host is not None else host_memory_cpu(), active)
                and shutil.disk_usage(tempfile.gettempdir()).free >= 64*1024**2)
    except (OSError, ValueError, KeyError, StopIteration):
        return False


class Memory(C.Structure):
    _fields_ = [(name, C.c_ulonglong) for name in ("total", "free", "used")]


class Utilization(C.Structure):
    _fields_ = [("gpu", C.c_uint), ("memory", C.c_uint)]


class Process(C.Structure):
    _fields_ = [("pid", C.c_uint), ("memory", C.c_ulonglong),
                ("gpu_instance", C.c_uint), ("compute_instance", C.c_uint)]


class Sample(C.Structure):
    _fields_ = [("pid", C.c_uint), ("timestamp", C.c_ulonglong),
                ("sm", C.c_uint), ("memory", C.c_uint), ("encoder", C.c_uint), ("decoder", C.c_uint)]


@dataclass(frozen=True)
class GPU:
    free: int
    temp: int
    busy: int
    compute: frozenset
    graphics: frozenset
    loads: dict
    name: str = ""
    total: int = 0
    uuid: str = ""


class Nvidia:
    def __init__(self):
        self.lib = C.CDLL("nvml.dll" if sys.platform == "win32" else "libnvidia-ml.so.1")
        self.call("nvmlInit_v2")

    def call(self, name, *args):
        if getattr(self.lib, name)(*args) != 0:
            raise OSError("GPU-Messwert fehlt.")

    def processes(self, gpu, kind):
        count = C.c_uint(128)
        rows = (Process * count.value)()
        # v3's public process list uses nvmlProcessInfo_t (PID, bytes and MIG IDs).
        self.call("nvmlDeviceGet"+kind+"RunningProcesses_v3", gpu, C.byref(count), rows)
        return frozenset(p.pid for p in rows[:count.value])

    def sample(self):
        count = C.c_uint()
        self.call("nvmlDeviceGetCount_v2", C.byref(count))
        if not 1 <= count.value <= 16:
            raise ValueError("GPU-Inventar")
        cards = []
        for index in range(count.value):
            gpu = C.c_void_p()
            self.call("nvmlDeviceGetHandleByIndex_v2", index, C.byref(gpu))
            temp, mem, util = C.c_uint(), Memory(), Utilization()
            self.call("nvmlDeviceGetTemperature", gpu, 0, C.byref(temp))
            self.call("nvmlDeviceGetMemoryInfo", gpu, C.byref(mem))
            self.call("nvmlDeviceGetUtilizationRates", gpu, C.byref(util))
            if not (0 < mem.total and mem.free <= mem.total and 1 <= temp.value <= 125 and util.gpu <= 100):
                raise ValueError("GPU-Messwerte")
            compute = self.processes(gpu, "Compute")
            graphics = self.processes(gpu, "Graphics")
            loads = {}
            # Optional attribution. Without a recent sample, use the total as the upper bound.
            n = C.c_uint(512)
            rows = (Sample*n.value)()
            since = int((time.time()-2)*1000000)
            status = self.lib.nvmlDeviceGetProcessUtilization(gpu, rows, C.byref(n), C.c_ulonglong(since))
            if status == 0:
                for row in rows[:n.value]:
                    sm = max(row.sm, row.encoder, row.decoder)
                    if sm <= 100 and row.timestamp >= since:
                        loads[row.pid] = max(loads.get(row.pid, 0), sm)
            name, uuid = C.create_string_buffer(128), C.create_string_buffer(96)
            self.call("nvmlDeviceGetName", gpu, name, len(name))
            self.call("nvmlDeviceGetUUID", gpu, uuid, len(uuid))
            cards.append(GPU(mem.free, temp.value, util.gpu, compute, graphics, loads,
                             name.value.decode("ascii"), mem.total, uuid.value.decode("ascii")))
        return cards


def foreign_load(gpu, service_pid):
    # Exempt only a specific, attested local backend while processing our request.
    if service_pid not in gpu.compute or service_pid in gpu.graphics:
        return gpu.busy
    others = (gpu.graphics | gpu.compute | gpu.loads.keys()) - {service_pid}
    if not others:
        return 0
    # Account for utilization not explained by the service, as well as known competitors.
    own = gpu.loads.get(service_pid, 0)
    return min(100, max(gpu.busy-own, sum(gpu.loads.get(pid, 0) for pid in others)))


def allowed(host, gpus, active=False, service_pid=None, cached_text=0):
    """Return the permitted profiles or a user-visible reason for pausing."""
    available, cpu, memory = host
    if not gpus or not all(math.isfinite(x) for x in host):
        return [], "Messwerte fehlen"
    if available < (2 if active else 4)*GIB or memory >= (5 if active else 1):
        return [], "RAM-Reserve oder Speicherdruck"
    if cpu >= cpu_limit(active):
        return [], "CPU-Druck"
    if max(g.temp for g in gpus) >= (82 if active else 74):
        return [], "GPU-Temperatur"
    if max(foreign_load(g, service_pid if active else None) for g in gpus) >= (40 if active else 20):
        return [], "GPU-Fremdlast"
    free = min(g.free for g in gpus)
    profiles = []
    for profile, gib in START_VRAM.items():
        minimum = gib*GIB
        if profile in TEXT_PROFILES:
            minimum = text_floor(min(g.total for g in gpus))
        if len(gpus) == 1 and profile in TEXT_PROFILES:
            minimum = max(2*GIB, minimum-cached_text)
        if free >= (2*GIB if active else minimum):
            profiles.append(profile)
    return profiles, "" if profiles else "VRAM-Reserve"


class Recovery:
    def __init__(self, seconds=10):
        self.since = None
        self.seconds = seconds

    def ready(self, healthy, now):
        if not healthy:
            self.since = None
        elif self.since is None:
            self.since = now
        return self.since is not None and now-self.since >= self.seconds

