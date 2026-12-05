"""Per-user Windows settings, login autostart and the single running device instance."""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import os
from pathlib import Path
import shutil
import sys
import winreg

KEY = r"Software\VastGrasp\LocalAI"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_PATHS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
NAME = "VastGrasp Lokale KI"
ENTRY = Path(__file__).resolve().with_name("device.py")


def get(name, default=0):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            value, kind = winreg.QueryValueEx(key, name)
            return value if kind == winreg.REG_DWORD else default
    except OSError:
        return default


def put(name, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))


def private_runtime():
    """Folder of the client's own Ollama, used beside a foreign installation that is too old."""
    return Path(os.environ.get("LOCALAPPDATA", "")) / "VastGrasp" / "ollama"


def private_port():
    """Loopback port of the private runtime, or 0 if this computer uses the regular Ollama service."""
    port = get("OllamaPort")
    return port if 1024 <= port < 65536 and (private_runtime() / "ollama.exe").is_file() else 0


def command(environment):
    """Windowless start of the installed client. None outside an installation."""
    runtime = Path(sys.executable).with_name("pythonw.exe")
    if not ENTRY.is_file() or not runtime.is_file():
        return None
    return f'"{runtime}" -I "{ENTRY}" --background' + (" --staging" if environment == "staging" else "")


def autostart(environment, enabled):
    """Start with this Windows user, without elevated rights. Returns the resulting state."""
    line = command(environment)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as key:
        if enabled and line:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, line)
            return True
        try:
            winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass
    return False


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return False


def data_folder():
    """Runtimes and models this client downloaded for the user. None if the location is not trustworthy."""
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    return base / "VastGrasp" if base.is_absolute() and base.is_dir() else None


def app_window(url):
    """Command that shows url in its own window without browser controls. None without Microsoft Edge."""
    folder = data_folder()
    try:
        # Machine-wide registration, writable by administrators only.
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, APP_PATHS + chr(92) + "msedge.exe") as key:
            edge = Path(winreg.QueryValueEx(key, "")[0])
    except OSError:
        return None
    if not folder or not edge.is_absolute() or not edge.is_file():
        return None
    # Its own profile keeps the window apart from the owner's browser and its extensions.
    return [str(edge), "--app=" + url, "--user-data-dir=" + str(folder / "window"), "--no-first-run",
            "--no-default-browser-check", "--disable-extensions", "--window-size=620,940"]


def remove():
    """Uninstall for this Windows user: autostart, settings and the client's own downloads."""
    autostart("pilot", False)
    for key in (KEY, KEY.rsplit(chr(92), 1)[0]):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass  # Missing, or the parent still holds something else.
    folder = data_folder()
    if folder and folder.is_dir() and not folder.is_symlink():
        shutil.rmtree(folder, ignore_errors=True)


class Instance:
    """One device process per user. A second start asks the first to show its window or to stop."""
    def __init__(self):
        kernel = C.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateEventW
        create.argtypes, create.restype = (C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR), W.HANDLE
        self._set = kernel.SetEvent
        self._set.argtypes, self._set.restype = (W.HANDLE,), W.BOOL
        self._wait = kernel.WaitForSingleObject
        self._wait.argtypes, self._wait.restype = (W.HANDLE, W.DWORD), W.DWORD
        self._close = kernel.CloseHandle
        self._close.argtypes, self._close.restype = (W.HANDLE,), W.BOOL
        user = hashlib.sha256(os.path.expanduser("~").casefold().encode()).hexdigest()
        self.handles = {}
        self.first = True
        for name in ("show", "quit"):
            handle = create(None, False, False, f"Local\\VastGraspDevice-{name}-{user}")
            error = C.get_last_error()
            if not handle:
                raise C.WinError(error)
            if name == "show" and error == 183:  # ERROR_ALREADY_EXISTS
                self.first = False
            self.handles[name] = handle

    def signal(self, name):
        self._set(self.handles[name])

    def requested(self, name, milliseconds=0):
        return self._wait(self.handles[name], milliseconds) == 0

    def close(self):
        for handle in self.handles.values():
            self._close(handle)
        self.handles = {}
