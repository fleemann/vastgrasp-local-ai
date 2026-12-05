"""Per-user Windows Credential Manager storage for the paired device."""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
import time

GENERIC = 1
LOCAL_MACHINE = 2
NOT_FOUND = 1168


class Credential(C.Structure):
    _fields_ = [
        ("Flags", W.DWORD), ("Type", W.DWORD), ("TargetName", W.LPWSTR),
        ("Comment", W.LPWSTR), ("LastWritten", W.FILETIME), ("CredentialBlobSize", W.DWORD),
        ("CredentialBlob", C.c_void_p), ("Persist", W.DWORD), ("AttributeCount", W.DWORD),
        ("Attributes", C.c_void_p), ("TargetAlias", W.LPWSTR), ("UserName", W.LPWSTR),
    ]


def function(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes = args
    fn.restype = result
    return fn


class WindowsStore:
    def __init__(self, environment):
        from device_link import SITES
        if environment not in SITES:
            raise ValueError("Unbekannte Umgebung.")
        self.prefix = "VastGrasp/LocalAI/" + environment + "/"
        adv = C.WinDLL("advapi32", use_last_error=True)
        kernel = C.WinDLL("kernel32", use_last_error=True)
        pointer = C.POINTER(Credential)
        self.read = function(adv, "CredReadW", W.BOOL, W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(pointer))
        self.write = function(adv, "CredWriteW", W.BOOL, pointer, W.DWORD)
        self.delete = function(adv, "CredDeleteW", W.BOOL, W.LPCWSTR, W.DWORD, W.DWORD)
        self.free = function(adv, "CredFree", None, C.c_void_p)
        self.close_handle = function(kernel, "CloseHandle", W.BOOL, W.HANDLE)
        # All processes belonging to this user/session share one worker slot.
        user = hashlib.sha256(os.path.expanduser("~").casefold().encode()).hexdigest()
        create = function(kernel, "CreateMutexW", W.HANDLE, C.c_void_p, W.BOOL, W.LPCWSTR)
        self.handle = create(None, False, "Local\\VastGraspDevice-" + user)
        error = C.get_last_error()
        if not self.handle:
            raise C.WinError(error)
        if error == 183:  # ERROR_ALREADY_EXISTS
            self.close()
            raise BlockingIOError("Das Gerätefenster läuft bereits.")

    def get(self, key):
        ptr = C.POINTER(Credential)()
        if not self.read(self.prefix + key, GENERIC, 0, C.byref(ptr)):
            code = C.get_last_error()
            if code == NOT_FOUND:
                return None
            raise C.WinError(code)
        try:
            record = ptr.contents
            if not 0 < record.CredentialBlobSize <= 2048:
                raise ValueError("Ungültige gespeicherte Gerätedaten.")
            return json.loads(C.string_at(record.CredentialBlob, record.CredentialBlobSize))
        finally:
            self.free(ptr)

    def put(self, key, data):
        raw = json.dumps(data).encode("ascii")
        blob = C.create_string_buffer(raw)
        record = Credential(Type=GENERIC, Persist=LOCAL_MACHINE, TargetName=self.prefix + key,
                            CredentialBlob=C.addressof(blob), CredentialBlobSize=len(raw))
        if not self.write(C.byref(record), 0):
            raise C.WinError(C.get_last_error())

    def load(self):
        from device_link import credential
        data = self.get("pairing")
        return credential(data) if data is not None else None

    def save(self, data):
        from device_link import credential
        self.put("pairing", credential(data))

    def remove(self, key):
        if not self.delete(self.prefix + key, GENERIC, 0):
            code = C.get_last_error()
            if code != NOT_FOUND:
                raise C.WinError(code)

    def forget(self):
        self.remove("revoke")
        self.remove("pairing")

    def clear(self):
        """Uninstall: nothing of this environment stays in the user's credential store."""
        for key in ("revoke", "pairing", "rest"):
            self.remove(key)

    def revoking(self):
        return self.get("revoke") is not None

    def set_revoking(self):
        self.put("revoke", 1)

    def rest_left(self):
        return max(0, min(900, float(self.get("rest") or 0) - time.time()))

    def save_rest(self, seconds):
        self.put("rest", time.time() + seconds)

    def close(self):
        if self.handle:
            self.close_handle(self.handle)
            self.handle = None
