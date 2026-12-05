"""Automatic setup of the optional text service, matched to this computer's hardware.

CPU scenes ship with the installer. The legacy text model needs an NVIDIA card with the
admission headroom from device_resources.START_VRAM, so smaller computers download nothing.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib import request

from compute_profiles import MODEL, OLLAMA, TEXT
from device_http import exchange
from device_resources import GIB, START_VRAM, Nvidia

OLLAMA_SETUP = "https://ollama.com/download/OllamaSetup.exe"
PUBLISHER = "O=Ollama Inc."
SETUP_LIMIT = 4 * GIB
RETRY_SECONDS = 300


def gpu_memory():
    """Total memory of the largest NVIDIA card in bytes, 0 without a readable card."""
    try:
        return max(card.total for card in Nvidia().sample())
    except (OSError, ValueError, AttributeError):
        return 0


def plan(vram):
    """Profiles this hardware can be admitted for, in the order they are set up."""
    return ["cpu_scene_v1"] + [profile for profile, gib in START_VRAM.items() if vram >= gib * GIB]


def summary(vram):
    if TEXT in plan(vram):
        return f"Grafikkarte mit {vram / GIB:.0f} GiB: CPU-Szenen und Textmodell."
    if vram:
        return (f"Grafikkarte mit {vram / GIB:.0f} GiB: Dieser Rechner rendert CPU-Szenen. "
                f"Textmodelle brauchen {START_VRAM[TEXT]} GiB Grafikspeicher, es wird nichts heruntergeladen.")
    return "Keine NVIDIA-Grafikkarte erkannt: Dieser Rechner rendert CPU-Szenen, es wird nichts heruntergeladen."


def ollama_running():
    try:
        return bool(exchange(OLLAMA + "/version", timeout=3).get("version"))
    except (OSError, ValueError, AttributeError):
        return False


def ollama_app():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"


def signed_by_ollama(path):
    """Authenticode must chain to a trusted root and name the expected publisher."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:VG_SETUP_FILE; "
              "if ($s.Status -ne 'Valid') { exit 3 }; $s.SignerCertificate.Subject")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            env={**os.environ, "VG_SETUP_FILE": str(path)}, capture_output=True, text=True,
                            timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.returncode == 0 and PUBLISHER in [part.strip() for part in result.stdout.split(",")]


def download_setup(folder, stop):
    """Fetch the vendor installer over HTTPS. Its signature is the trust decision, not the URL."""
    target = Path(folder) / "OllamaSetup.exe"
    with request.urlopen(request.Request(OLLAMA_SETUP), timeout=30) as reply, target.open("wb") as file:
        if not reply.geturl().startswith("https://"):
            raise ValueError("Unerwartete Downloadadresse.")
        size = 0
        while chunk := reply.read(1024**2):
            size += len(chunk)
            if size > SETUP_LIMIT or stop.is_set():
                raise ValueError("Download abgebrochen.")
            file.write(chunk)
    return target


def install_ollama(report, stop):
    """Per-user vendor installer: no administrator prompt and no questions."""
    if not ollama_app().is_file():
        report("Ollama wird heruntergeladen.")
        with tempfile.TemporaryDirectory() as folder:
            setup = download_setup(folder, stop)
            if not signed_by_ollama(setup):
                raise ValueError("Die Signatur des Ollama-Installers ist ungültig.")
            report("Ollama wird installiert.")
            subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=900)
    if not ollama_running() and ollama_app().is_file():
        subprocess.Popen([str(ollama_app())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
    for _ in range(60):
        if ollama_running():
            return
        if stop.wait(2):
            raise ValueError("Einrichtung abgebrochen.")
    raise OSError("Ollama antwortet nach der Installation nicht.")


def run(report, stop):
    """Report one user-visible line at a time. Returns once this computer is fully set up."""
    from device_models import text_model
    vram = gpu_memory()
    report(summary(vram))
    if TEXT not in plan(vram):
        return
    while not stop.is_set():
        try:
            if not ollama_running():
                if sys.platform != "win32":
                    report("Installiere und starte Ollama, dann lädt die App das Textmodell selbst.")
                    stop.wait(RETRY_SECONDS)
                    continue
                install_ollama(report, stop)
            report(f"Textmodell {MODEL} wird geprüft und bei Bedarf geladen (rund 5 GB).")
            report(text_model(install=True))
            return
        except RuntimeError as exc:  # Reserves are busy right now. The same check runs again later.
            report(str(exc) + " Die Einrichtung versucht es automatisch erneut.")
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            report("Textmodell noch nicht eingerichtet. Die Einrichtung versucht es automatisch erneut.")
        stop.wait(RETRY_SECONDS)
