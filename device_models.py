"""Explicit installation of the legacy text model on a suitable local device."""
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import sys
from urllib import error, request

from compute_profiles import MODEL, OLLAMA
from device_http import direct_open, exchange
import device_resources
from device_resources import CPU_TEXT_RAM, GIB, Nvidia, allowed, host_memory_cpu, low_memory, on_battery


def blob_visible(digest):
    req = request.Request(OLLAMA + "/blobs/sha256:" + digest, method="HEAD")
    try:
        with direct_open(req, timeout=3) as response:
            return response.status == 200
    except error.HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return False
        raise


def verified_space(directory):
    # A loopback daemon may be in a different mount namespace. Prove that it
    # sees these bytes using its content-addressed blob API. No model manifest
    # or inference call is involved. Pin the directory FD for stat and cleanup.
    folder = os.open(directory/"blobs", os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        payload = secrets.token_bytes(32)
        digest = hashlib.sha256(payload).hexdigest()
        name = "sha256-" + digest
        if blob_visible(digest):
            return None
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644, dir_fd=folder)
        try:
            with os.fdopen(fd, "wb") as marker:
                marker.write(payload)
            if blob_visible(digest):
                space = os.fstatvfs(folder)
                return space.f_bavail * space.f_frsize
        finally:
            os.unlink(name, dir_fd=folder)
    finally:
        os.close(folder)
    return None


def model_space():
    if sys.platform == "win32":
        # The per-user Windows service shares this user's volumes. Before the first pull
        # the model folder does not exist yet, so measure its nearest existing parent.
        folder = Path(os.environ.get("OLLAMA_MODELS") or Path.home()/".ollama/models")
        if not folder.is_absolute() or ".." in folder.parts:
            return None
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        return shutil.disk_usage(folder).free
    import pwd
    paths = [Path.home()/".ollama/models"]
    if os.environ.get("OLLAMA_MODELS"):
        paths.insert(0, Path(os.environ["OLLAMA_MODELS"]))
    try:
        paths.append(Path(pwd.getpwnam("ollama").pw_dir)/".ollama/models")
    except KeyError:
        pass
    for directory in dict.fromkeys(paths):
        if directory.is_absolute() and ".." not in directory.parts:
            try:
                free = verified_space(directory)
                if free is not None:
                    return free
            except OSError:
                continue
    return None


def preflight():
    """Return (already installed, reason for blocking a new download)."""
    try:
        tags = exchange(OLLAMA + "/tags", timeout=3)["models"]
        if any(m.get("name") == MODEL for m in tags):
            return True, ""
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return False, "Der lokale Ollama-Dienst ist nicht erreichbar."
    return False, reserves()


def reserves(profile="ollama_text_v1"):
    """Reason why a model download for this profile has to wait, or an empty string."""
    try:
        if on_battery():
            return "Der Modelldownload wartet auf das Netzteil."
        host = host_memory_cpu()
        if device_resources.cpu_text_here():  # The processor runs the model. No card is asked.
            if host[0] < CPU_TEXT_RAM * GIB:
                return f"Der Modelldownload benötigt {CPU_TEXT_RAM} GiB verfügbaren RAM."
        else:
            cards = Nvidia().sample()
            # A card that holds most of the model leaves up to 4 GiB of it to the CPU.
            need = 6 if cards and low_memory(min(card.total for card in cards)) else 8
            if host[0] < need * GIB:
                return f"Der Modelldownload benötigt {need} GiB verfügbaren RAM."
            profiles, why = allowed(host, cards)
            if profile not in profiles:
                return "Der Modelldownload wartet auf GPU- und Systemreserven: " + why
        free = model_space()
        if free is None:
            return ("Das lokale Ollama-Volume ist für die Speicherprüfung nicht zugänglich. "
                    "Der Modelldownload ist gesperrt. CPU-Szenen bleiben verfügbar.")
        if free < 8 * GIB:
            return "Im Ollama-Modellordner werden 8 GiB freier Speicher benötigt."
    except (OSError, ValueError, KeyError, StopIteration, AttributeError):
        return "GPU-, RAM- oder Speicherreserven lassen sich nicht bestätigen."
    return ""


def text_model(*, install):
    installed, reason = preflight()
    if reason:
        raise RuntimeError(reason)
    if installed:
        return "Das Textmodell ist bereits installiert."
    if not install:
        return "Die Reserven für den Modelldownload reichen aus."
    reply = exchange(OLLAMA + "/pull", {"model": MODEL, "stream": False}, timeout=3600)
    if reply.get("status") != "success":
        raise ValueError("Ollama konnte die Modellinstallation nicht bestätigen.")
    return "Das Textmodell ist installiert."
