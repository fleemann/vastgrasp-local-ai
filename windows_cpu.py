"""Windows x64 CPU scene telemetry and containment for the fixed common renderer.

Pressure is the Windows low-memory resource notification (100 if signalled, else
0), not percentage of RAM in use. CPU busy is measured across the GetSystemTimes
processor group over a short interval. All byte counts are bytes.
"""
import ctypes as C
from ctypes import wintypes as W
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import threading
import time

BIN = Path(__file__).resolve().parent / "bin" / "ffmpeg.exe"
FILE_LIMIT = 16 * 1024**2
MEMORY_LIMIT = 768 * 1024**2
WALL_SECONDS = 90
HANDLE = W.HANDLE
SIZE = C.c_size_t
PTR = C.c_void_p
DWORD = W.DWORD
K = C.WinDLL("kernel32", use_last_error=True)


def api(name, result, *args):
    fn = getattr(K, name)
    fn.restype, fn.argtypes = result, args
    return fn


def checked(result):
    if not result:
        raise C.WinError(C.get_last_error())
    return result


close = api("CloseHandle", W.BOOL, HANDLE)
clock = api("GetSystemTimes", W.BOOL, PTR, PTR, PTR)
low_memory = api("CreateMemoryResourceNotification", HANDLE, C.c_int)
query_memory = api("QueryMemoryResourceNotification", W.BOOL, HANDLE, PTR)


class MemoryStatus(C.Structure):
    _fields_ = [("length", DWORD), ("load", DWORD)] + [
        (s, C.c_uint64) for s in ("total", "available", "commit", "avail_commit", "virtual", "avail_virtual", "reserved")]


def cpu_times():
    idle, kernel, user = (C.c_uint64() for _ in range(3))
    checked(clock(C.byref(idle), C.byref(kernel), C.byref(user)))
    return idle.value, kernel.value + user.value


def host_snapshot():
    before_idle, before_total = cpu_times()
    time.sleep(.20)
    idle, total = cpu_times()
    elapsed = total - before_total
    if elapsed <= 0 or not 0 <= idle - before_idle <= elapsed:
        raise OSError("Windows CPU counters unavailable")
    memory = MemoryStatus(length=C.sizeof(MemoryStatus))
    checked(api("GlobalMemoryStatusEx", W.BOOL, PTR)(C.byref(memory)))
    notice = checked(low_memory(0))  # LowMemoryResourceNotification
    try:
        signalled = W.BOOL()
        checked(query_memory(notice, C.byref(signalled)))
    finally:
        close(notice)
    return memory.available, 100 * (1 - (idle - before_idle) / elapsed), 100 if signalled.value else 0


class BasicLimits(C.Structure):
    _fields_ = [("process_time", C.c_int64), ("job_time", C.c_int64), ("flags", DWORD),
                ("min_working_set", SIZE), ("max_working_set", SIZE), ("active", DWORD),
                ("affinity", SIZE), ("priority", DWORD), ("scheduling", DWORD)]


class ExtendedLimits(C.Structure):
    _fields_ = [("basic", BasicLimits), ("io_counters", C.c_uint64 * 6), ("process_memory", SIZE),
                ("job_memory", SIZE), ("peak_process", SIZE), ("peak_job", SIZE)]


class CpuRate(C.Structure):
    _fields_ = [("flags", DWORD), ("hundredths", DWORD)]


def encoder_job(stack):
    job = checked(api("CreateJobObjectW", HANDLE, PTR, W.LPCWSTR)(None, None))
    stack.callback(close, job)
    allowed, system = SIZE(), SIZE()
    current = api("GetCurrentProcess", HANDLE)()
    checked(api("GetProcessAffinityMask", W.BOOL, HANDLE, PTR, PTR)(current, C.byref(allowed), C.byref(system)))
    first = allowed.value & -allowed.value
    rest = allowed.value ^ first
    affinity = first | (rest & -rest)
    if not affinity:
        raise OSError("Windows CPU affinity unavailable")
    # PROCESS_TIME | ACTIVE_PROCESS | AFFINITY | PROCESS_MEMORY | KILL_ON_JOB_CLOSE.
    limits = ExtendedLimits(basic=BasicLimits(process_time=60 * 10**7, flags=0x211C,
                                              active=1, affinity=affinity), process_memory=MEMORY_LIMIT)
    set_limits = api("SetInformationJobObject", W.BOOL, HANDLE, C.c_int, PTR, DWORD)
    checked(set_limits(job, 9, C.byref(limits), C.sizeof(limits)))
    if not rest:
        # Keep interactive and supervisor CPU headroom on a single logical CPU.
        # ENABLE | HARD_CAP, in hundredths of the job's available CPU cycles.
        cap = CpuRate(flags=0x05, hundredths=6000)
        checked(set_limits(job, 15, C.byref(cap), C.sizeof(cap)))
    return job


class Overlapped(C.Structure):
    _fields_ = [("internal", SIZE), ("internal_high", SIZE), ("offset", DWORD), ("offset_high", DWORD), ("event", HANDLE)]


class FileInfo(C.Structure):
    _fields_ = [("attributes", DWORD), ("times", W.FILETIME * 3), ("volume", DWORD),
                ("size_high", DWORD), ("size_low", DWORD), ("links", DWORD), ("index_hi", DWORD), ("index_lo", DWORD)]


def lock_output(stack, path):
    # FFmpeg needs a seekable file for the standard MP4 trailer. Windows byte
    # range locks deny even a different process's WriteFile beyond the bound.
    if (not path.is_absolute() or len(path.drive) != 2 or path.drive[1] != ":"
            or path.suffix.lower() != ".mp4" or path.resolve() != path or os.path.isreserved(path.name)):
        raise ValueError("Expected a local temporary MP4")
    if api("GetDriveTypeW", W.UINT, W.LPCWSTR)(path.anchor) not in (3, 6):  # fixed disk or RAM disk
        raise ValueError("Expected a local temporary volume")
    create = api("CreateFileW", HANDLE, W.LPCWSTR, DWORD, DWORD, PTR, DWORD, DWORD, HANDLE)
    # No FILE_SHARE_DELETE: the locked file cannot be swapped out under FFmpeg.
    handle = create(str(path), 0xC0000000, 3, None, 4, 0x00200000, None)
    if handle == PTR(-1).value:
        raise C.WinError(C.get_last_error())
    stack.callback(close, handle)
    info = FileInfo()
    checked(api("GetFileInformationByHandle", W.BOOL, HANDLE, PTR)(handle, C.byref(info)))
    if info.attributes & 0x410 or info.links != 1 or info.size_low or info.size_high:
        raise ValueError("Expected an empty private output file")
    offset = Overlapped(offset=FILE_LIMIT)
    checked(api("LockFileEx", W.BOOL, HANDLE, DWORD, DWORD, DWORD, DWORD, PTR)(
        handle, 3, 0, 0xffffffff, 0x7fffffff, C.byref(offset)))


class Startup(C.Structure):
    _fields_ = [("cb", DWORD), ("reserved", PTR), ("desktop", PTR), ("title", PTR),
                ("bounds", DWORD * 7), ("flags", DWORD), ("show", W.WORD),
                ("reserved_count", W.WORD), ("reserved_data", PTR),
                ("stdin", HANDLE), ("stdout", HANDLE), ("stderr", HANDLE), ("attributes", PTR)]


class ProcessInfo(C.Structure):
    _fields_ = [("process", HANDLE), ("thread", HANDLE), ("pid", DWORD), ("tid", DWORD)]


class Encoder(subprocess.Popen):
    """Use the pinned CPython Windows Popen handle/stream management.

    CPython exposes handle_list but not PROC_THREAD_ATTRIBUTE_JOB_LIST.
    Attach the job *in CreateProcessW*, before the child can execute anything.
    """
    def _execute_child(self, args, executable, preexec_fn, close_fds, pass_fds, cwd, env,
                       startupinfo, creationflags, shell, p2cread, p2cwrite, c2pread, c2pwrite,
                       errread, errwrite, *unused):
        with ExitStack() as stack:
            stack.callback(self._close_pipe_fds, p2cread, p2cwrite, c2pread, c2pwrite, errread, errwrite)
            init = api("InitializeProcThreadAttributeList", W.BOOL, PTR, DWORD, DWORD, PTR)
            length = SIZE()
            init(None, 2, 0, C.byref(length))
            attrs = C.create_string_buffer(length.value)
            checked(init(attrs, 2, 0, C.byref(length)))
            stack.callback(api("DeleteProcThreadAttributeList", None, PTR), attrs)
            update = api("UpdateProcThreadAttribute", W.BOOL, PTR, DWORD, SIZE, PTR, SIZE, PTR, PTR)
            handles = (HANDLE * 3)(p2cread, c2pwrite, errwrite)
            job = HANDLE(self._job)
            checked(update(attrs, 0, 0x20002, handles, C.sizeof(handles), None, None))
            checked(update(attrs, 0, 0x2000D, C.byref(job), C.sizeof(job), None, None))
            si = Startup(cb=C.sizeof(Startup), flags=0x100, stdin=p2cread, stdout=c2pwrite,
                         stderr=errwrite, attributes=C.cast(attrs, PTR))
            pi = ProcessInfo()
            cmd = C.create_unicode_buffer(subprocess.list2cmdline(args))
            system = C.create_unicode_buffer(32768)
            checked(api("GetWindowsDirectoryW", W.UINT, W.LPWSTR, W.UINT)(system, len(system)))
            environment = C.create_unicode_buffer("OMP_NUM_THREADS=1\0PATH=" + system.value +
                                                  "\\System32\0SystemRoot=" + system.value + "\0")
            # EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT |
            # CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS
            create = api("CreateProcessW", W.BOOL, W.LPCWSTR, W.LPWSTR, PTR, PTR, W.BOOL,
                         DWORD, PTR, W.LPCWSTR, PTR, PTR)
            checked(create(str(BIN), cmd, None, None, True, 0x08080400 | 0x4000,
                           environment, str(BIN.parent), C.byref(si), C.byref(pi)))
            self._handle = subprocess.Handle(pi.process)
            self.pid = pi.pid
            self._child_created = True
            close(pi.thread)

    def __init__(self, args, src, dst, stderr):
        self._guard = threading.Lock()
        self._resources = ExitStack()
        try:
            lock_output(self._resources, dst)
            self._job = encoder_job(self._resources)
            super().__init__(args, stdin=src, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL if stderr is None else stderr, close_fds=True)
            self._timer = threading.Timer(WALL_SECONDS, self._expire)
            self._timer.daemon = True
            self._timer.start()
        except BaseException:
            self._resources.close()
            raise

    def _expire(self):
        # Kernel kill-on-close also covers a crashed parent or a lost lease.
        with self._guard:
            if super().poll() is None:
                self.kill()
                super().wait()
            self._resources.close()

    def _finish(self):
        with self._guard:
            self._timer.cancel()
            self._resources.close()

    def wait(self, timeout=None):
        code = super().wait(timeout)
        self._finish()
        return code

    def poll(self):
        code = super().poll()
        if code is not None:
            self._finish()
        return code


def launch_encoder(args, src, dst_path, stderr):
    """Run the caller's fixed scene argv, pinned to the adjacent packaged binary."""
    dst = Path(dst_path)
    if (not args or Path(args[0]) != BIN or Path(args[-1]) != dst or not BIN.is_file()
            or BIN.resolve() != BIN or src.tell() != 0):
        raise ValueError("Expected the packaged encoder, rewound PNG and designated output")
    return Encoder([os.fspath(arg) for arg in args], src, dst, stderr)
