"""Explicit installation of the legacy text model on a suitable local device."""
import os
from pathlib import Path
import shutil

from compute_profiles import MODEL, OLLAMA
from device_http import exchange
from device_resources import GIB, Nvidia, allowed, host_memory_cpu


def model_directory():
    # A kit process may live on a different filesystem from the Ollama listener
    # (Flatpak, Docker, system service). Never substitute space in the kit's cwd.
    sockets = set()
    for family in ("tcp", "tcp6"):
        table = Path("/proc/net") / family
        if table.exists():
            for row in table.read_text().splitlines()[1:]:
                fields = row.split()
                if fields[3] == "0A" and int(fields[1].split(":")[1], 16) == 11434:
                    sockets.add("socket:[" + fields[9] + "]")
    if not sockets:
        return None
    locations = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            if (proc/"comm").read_text().strip() != "ollama":
                continue
            if not any(os.readlink(fd) in sockets for fd in (proc/"fd").iterdir()):
                continue
            env = dict(entry.split(b"=", 1) for entry in (proc/"environ").read_bytes().split(b"\0") if b"=" in entry)
            if b"OLLAMA_MODELS" in env:
                directory = Path(os.fsdecode(env[b"OLLAMA_MODELS"]))
            else:
                directory = Path(os.fsdecode(env[b"HOME"])) / ".ollama/models"
            if directory.is_absolute() and ".." not in directory.parts:
                path = proc / "root" / directory.relative_to("/")
                # Ollama creates its model store on startup. Refuse ambiguous or hidden mounts.
                if path.is_dir():
                    locations.append(path)
        except (OSError, KeyError):
            continue
    return locations[0] if len(locations) == 1 else None


def preflight():
    """Return (already installed, reason for blocking a new download)."""
    try:
        tags = exchange(OLLAMA + "/tags", timeout=3)["models"]
        if any(m.get("name") == MODEL for m in tags):
            return True, ""
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return False, "Der lokale Ollama-Dienst ist nicht erreichbar."
    try:
        host = host_memory_cpu()
        if host[0] < 8 * GIB:
            return False, "Der Modelldownload benötigt 8 GiB verfügbaren RAM."
        profiles, why = allowed(host, Nvidia().sample())
        if "ollama_text_v1" not in profiles:
            return False, "Der Modelldownload wartet auf GPU- und Systemreserven: " + why
        directory = model_directory()
        if directory is None:
            return False, "Der Modellordner des lokalen Ollama-Dienstes ist für die Speicherprüfung nicht zugänglich."
        if shutil.disk_usage(directory).free < 8 * GIB:
            return False, "Im Ollama-Modellordner werden 8 GiB freier Speicher benötigt."
    except (OSError, ValueError, KeyError, StopIteration, AttributeError):
        return False, "GPU-, RAM- oder Speicherreserven lassen sich nicht bestätigen."
    return False, ""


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
