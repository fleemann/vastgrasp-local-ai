"""Browser-bound one-time device pairing and private per-user credential storage."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, parse_qs

from device_http import PILOT, STAGING, exchange

SITES = {"pilot": ("https://vastgrasp.com", PILOT),
         "staging": ("https://vastgrasp-web-production.up.railway.app", STAGING)}
CALLBACK = "/vastgrasp/callback"
RETURN = "/#my-devices"  # Device management of the web environment that was used for pairing.


def credential(row):
    if (not isinstance(row, dict) or
            not re.fullmatch(r"dvc_[A-Za-z0-9_-]{1,116}", str(row.get("device_id", ""))) or
            not re.fullmatch(r"dev_[A-Za-z0-9_-]{32,120}", str(row.get("device_token", "")))):
        raise ValueError("Ungültige Gerätekopplung.")
    return {key: row[key] for key in ("device_id", "device_token")}


class Store:
    def __init__(self, environment):
        if environment not in SITES:
            raise ValueError("Unbekannte Umgebung.")
        import fcntl
        if sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support"
        else:
            base = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")
        if not base.is_absolute():
            raise ValueError("Ungültiges Datenverzeichnis.")
        path = base/"vastgrasp-device"
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.name = environment + ".json"
        self.lock = None
        try:
            info = os.fstat(self.directory)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("Das Geräteverzeichnis muss privat sein (0700).")
            self.lock = self.open("worker.lock", os.O_WRONLY | os.O_CREAT)
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            self.close()
            raise

    def open(self, name, flags):
        fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=self.directory)
        info = os.fstat(fd)
        if (info.st_uid != os.getuid() or info.st_nlink != 1 or not stat.S_ISREG(info.st_mode)
                or stat.S_IMODE(info.st_mode) != 0o600):
            os.close(fd)
            raise ValueError("Unsichere Gerätedatei.")
        return fd

    def load(self):
        try:
            fd = self.open(self.name, os.O_RDONLY)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as file:
            return credential(json.loads(file.read(1024)))

    def save(self, value):
        self.write(self.name, credential(value))

    def rest_left(self):
        try:
            fd = self.open("rest.json", os.O_RDONLY)
        except FileNotFoundError:
            return 0
        with os.fdopen(fd, "r") as file:
            return max(0, min(900, float(json.load(file))-time.time()))

    def save_rest(self, seconds):
        self.write("rest.json", time.time()+seconds)

    def write(self, name, data):
        tmp = secrets.token_hex(16) + ".tmp"
        with os.fdopen(self.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY), "w") as file:
            try:
                json.dump(data, file)
                file.flush()
                os.fsync(file.fileno())
                os.replace(tmp, name, src_dir_fd=self.directory, dst_dir_fd=self.directory)
                os.fsync(self.directory)
            finally:
                try:
                    os.unlink(tmp, dir_fd=self.directory)
                except FileNotFoundError:
                    pass

    def forget(self):
        try:
            os.unlink("revoke.json", dir_fd=self.directory)
        except FileNotFoundError:
            pass
        os.unlink(self.name, dir_fd=self.directory)
        os.fsync(self.directory)

    def revoking(self):
        """The owner disconnected this device and the platform has not confirmed the revocation yet."""
        try:
            os.close(self.open("revoke.json", os.O_RDONLY))
        except FileNotFoundError:
            return False
        return True

    def set_revoking(self):
        self.write("revoke.json", True)

    def close(self):
        if self.lock is not None:
            os.close(self.lock)
        os.close(self.directory)


if sys.platform == "win32":
    from windows_store import WindowsStore as Store


def disconnect(environment, token, *, send=exchange, timeout=10):
    """Revoke this device's own key on the platform. Returns once the key is no longer valid there."""
    try:
        reply = send(SITES[environment][1] + "/v1/device/disconnect", {}, token=token, timeout=timeout, limit=4096)
    except HTTPError as exc:
        exc.close()
        if exc.code == 401:
            return  # Already revoked, for example from the device list on the website.
        raise
    if reply.get("revoked") is not True:
        raise ValueError("Ungültige Antwort auf den Widerruf.")


def challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def open_browser(url):
    # In a Flatpak the runtime's xdg-open delegates to the desktop portal.
    if sys.platform == "win32":
        os.startfile(url)
        return
    opener = "/usr/bin/open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen([opener, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def read_callback(conn, port, state, deadline):
    raw = bytearray()
    while b"\r\n\r\n" not in raw:
        left = deadline - time.monotonic()
        if left <= 0 or len(raw) >= 8192:
            return None
        conn.settimeout(min(left, 1))
        chunk = conn.recv(min(2048, 8192-len(raw)))
        if not chunk:
            return None
        raw.extend(chunk)
    headers = raw.split(b"\r\n\r\n", 1)[0].decode("ascii").split("\r\n")
    method, target, version = headers[0].split(" ")
    if method != "GET" or version not in ("HTTP/1.0", "HTTP/1.1") or not target.startswith(CALLBACK+"?"):
        return None
    fields = [h.split(":", 1) for h in headers[1:]]
    if any(len(h) != 2 or not re.fullmatch(r"[A-Za-z0-9-]+", h[0]) for h in fields):
        return None
    if [v.strip() for k, v in fields if k.lower()=="host"] != [f"127.0.0.1:{port}"]:
        return None
    url = urlsplit(target)
    if url.path != CALLBACK or url.fragment or url.netloc or url.scheme:
        return None
    query = parse_qs(url.query, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
    if (set(query) != {"code", "state"} or len(query["state"]) != 1 or len(query["code"]) != 1
            or not hmac.compare_digest(query["state"][0].encode(), state.encode())
            or not re.fullmatch(r"vdl_[A-Za-z0-9_-]{32,120}", query["code"][0])):
        return None
    return query["code"][0]


def pair(environment, *, launch=open_browser, redeem=exchange, timeout=300, tick=lambda: None):
    reader, api = SITES[environment]
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(32)
    deadline = time.monotonic() + timeout
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.listen(4)
        listener.settimeout(0.25)
        launch(reader + "/device-connect?" + urlencode(dict(port=port, state=state, challenge=challenge(verifier))))
        while time.monotonic() < deadline:
            tick()
            try:
                conn, peer = listener.accept()
            except socket.timeout:
                continue
            with conn:
                code = None
                try:
                    if peer[0] == "127.0.0.1":
                        code = read_callback(conn, port, state, min(deadline, time.monotonic()+1.5))
                except (OSError, ValueError):
                    pass
                ok = code is not None and time.monotonic() < deadline
                # The pairing tab continues on the website. no-referrer keeps the one-time code out of that request.
                body = b"Kopplung empfangen. Weiter auf der VastGrasp-Webseite." if ok else b"Ungueltiger Aufruf."
                status = b"303 See Other\r\nLocation: " + (reader + RETURN).encode("ascii") if ok else b"400 Bad Request"
                try:
                    conn.sendall(b"HTTP/1.0 "+status+b"\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\n"
                                 b"Referrer-Policy: no-referrer\r\nContent-Security-Policy: default-src 'none'\r\n\r\n"+body)
                except OSError:
                    pass
                if ok:
                    break
        else:
            raise TimeoutError("Die Browserkopplung ist abgelaufen.")
    # Stop accepting callbacks before sending the single redemption request.
    return credential(redeem(api+"/v1/device-links/redeem", {"code": code, "verifier": verifier}, timeout=12, limit=4096))

