"""Automatic setup of the optional text service, matched to this computer's hardware.

CPU scenes ship with the installer. Text models need an NVIDIA card with the admission
headroom from device_resources.START_VRAM, so smaller computers download nothing.
"""
import atexit
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import subprocess
import sys
import time
import tempfile
from urllib import error, request
import zipfile

from compute_profiles import MODEL, OLLAMA, OLLAMA_PORT, TEXT, TEXT2
import device_resources
from device_http import direct_open, exchange
from device_resources import (GIB, LOW_RAM, LOW_VRAM, MIN_SPEED, START_VRAM, TEXT_PROFILES, Nvidia, low_memory, text_tier,
                              total_memory)

settings = None
if sys.platform == "win32":
    import windows_startup as settings

OLLAMA_SETUP = "https://ollama.com/download/OllamaSetup.exe"
OLLAMA_ZIP = "https://ollama.com/download/ollama-windows-amd64.zip"
PUBLISHER = "O=Ollama Inc."
MINIMUM = (0, 12, 6)  # compute_profiles.text_capabilities requires this /chat behaviour for ollama_text_v2.
SETUP_LIMIT = 4 * GIB
RETRY_SECONDS = 300
ROLES = ("flash", "pro", "owner_tutor")
rejected = set()  # (name, digest) pairs whose pulled content did not match the approval.
upgraded = []


def gpu_memory():
    """Total memory of the largest NVIDIA card in bytes, 0 without a readable card."""
    try:
        return max(card.total for card in Nvidia().sample())
    except (OSError, ValueError, AttributeError):
        return 0


def plan(vram, ram=None):
    """Profiles this hardware can be admitted for, in the order they are set up. ram None skips the memory rule."""
    return ["cpu_scene_v1"] + [profile for profile, gib in START_VRAM.items()
                               if (text_tier(vram, ram) if profile in TEXT_PROFILES else vram >= gib * GIB)
                               ] + ([TEXT] if device_resources.cpu_text(vram, ram) else [])


def cpu_mode():
    """Whether this computer runs the text model on its processor."""
    return device_resources.cpu_text(gpu_memory(), total_memory())


def summary(vram, ram=None):
    tier = text_tier(vram, ram)
    if tier == "low":
        return (f"Grafikkarte mit {vram / GIB:.0f} GiB: CPU-Szenen und Textmodelle. "
                "Textmodelle laufen teils auf der Karte, teils auf dem Prozessor.")
    if tier:
        return f"Grafikkarte mit {vram / GIB:.0f} GiB: CPU-Szenen und Textmodelle."
    if device_resources.cpu_text(vram, ram):
        return ("Dieser Rechner rendert CPU-Szenen. Das Textmodell kann auf dem Prozessor laufen, "
                "sobald du es im Gerätefenster einschaltest.")
    if low_memory(vram):
        return (f"Grafikkarte mit {vram / GIB:.0f} GiB: Dieser Rechner rendert CPU-Szenen. "
                f"Textmodelle brauchen mit dieser Karte {LOW_RAM + 1} GiB Arbeitsspeicher, es wird nichts heruntergeladen.")
    if vram:
        return (f"Grafikkarte mit {vram / GIB:.0f} GiB: Dieser Rechner rendert CPU-Szenen. "
                f"Textmodelle brauchen {LOW_VRAM if device_resources.MEASURED else START_VRAM[TEXT]} GiB Grafikspeicher, "
                "es wird nichts heruntergeladen.")
    return "Keine NVIDIA-Grafikkarte erkannt: Dieser Rechner rendert CPU-Szenen, es wird nichts heruntergeladen."


def ollama_version():
    try:
        parts = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", exchange(OLLAMA + "/version", timeout=3)["version"])
        return tuple(map(int, parts.groups())) if parts else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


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


def fetch(url, target, stop):
    """Fetch a vendor file over HTTPS. Its signature is the trust decision, not the URL."""
    with request.urlopen(request.Request(url), timeout=30) as reply, target.open("wb") as file:
        if not reply.geturl().startswith("https://"):
            raise ValueError("Unerwartete Downloadadresse.")
        size = 0
        while chunk := reply.read(1024**2):
            size += len(chunk)
            if size > SETUP_LIMIT or stop.is_set():
                raise ValueError("Download abgebrochen.")
            file.write(chunk)
    return target


def download_setup(folder, stop):
    return fetch(OLLAMA_SETUP, Path(folder) / "OllamaSetup.exe", stop)


def await_ollama(stop):
    for _ in range(60):
        if ollama_running():
            return
        if stop.wait(2):
            raise ValueError("Einrichtung abgebrochen.")
    raise OSError("Ollama antwortet nach der Installation nicht.")


def install_ollama(report, stop, update=False):
    """Per-user vendor installer: no administrator prompt and no questions. True if it ran."""
    ran = update or not ollama_app().is_file()
    if ran:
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
    await_ollama(stop)
    return ran


def private_mode():
    """This process talks to the client's own Ollama instead of the regular service on port 11434."""
    return bool(settings) and OLLAMA_PORT != 11434 and settings.private_port() == OLLAMA_PORT


def install_private(report, stop):
    """Own Ollama beside a foreign, older one. The foreign service, its models and its work stay untouched."""
    target = settings.private_runtime()
    home = target.parent
    home.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(home).free < 8 * GIB:
        raise RuntimeError("Für die eigene Ollama-Laufzeit werden 8 GiB freier Speicher benötigt.")
    report("Das vorhandene Ollama ist zu alt. Eine eigene Laufzeit wird heruntergeladen (rund 1,7 GB).")
    with tempfile.TemporaryDirectory(dir=home) as folder:
        archive = fetch(OLLAMA_ZIP, Path(folder) / "ollama.zip", stop)
        staged = Path(folder) / "ollama"
        with zipfile.ZipFile(archive) as source:
            for name in source.namelist():
                if name.startswith("/") or ":" in name or "\\" in name or ".." in PurePosixPath(name).parts:
                    raise ValueError("Unerwarteter Aufbau des Ollama-Archivs.")
            source.extractall(staged)
        if not signed_by_ollama(staged / "ollama.exe"):
            raise ValueError("Die Signatur der Ollama-Laufzeit ist ungültig.")
        shutil.rmtree(target, ignore_errors=True)
        os.replace(staged, target)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        settings.put("OllamaPort", probe.getsockname()[1])


def start_private(stop):
    """Serve the private runtime on its loopback port with its own model folder."""
    if ollama_running():
        return
    env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{OLLAMA_PORT}",
           "OLLAMA_MODELS": str(settings.private_runtime().with_name("ollama-models"))}
    process = subprocess.Popen([str(settings.private_runtime() / "ollama.exe"), "serve"], env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW)
    atexit.register(process.terminate)
    await_ollama(stop)


def upgrade(report, stop):
    """Bring Ollama to the version the approved models need. "restart" if the service address changed."""
    if sys.platform != "win32" or not settings:
        report("Für die freigegebenen Textmodelle wird Ollama ab Version 0.12.6 benötigt.")
        return False
    if upgraded:
        report("Ollama bleibt nach der Aktualisierung zu alt für die freigegebenen Textmodelle.")
        return False
    upgraded.append(True)
    if settings.get("OllamaManaged") and not private_mode():
        install_ollama(report, stop, update=True)  # Installed by this client, so it may update it.
        return False
    install_private(report, stop)
    return "restart"


def model_name(value):
    return (isinstance(value, str) and len(value) <= 120
            and bool(re.fullmatch(r"[a-z0-9][a-z0-9._/-]*:[a-z0-9][a-z0-9._-]*", value))
            and ".." not in value and not value.endswith(("-cloud", ":cloud")) and not value.startswith("cloud/"))


def installed_digests():
    tags = exchange(OLLAMA + "/tags", timeout=5)["models"]
    return {tag["name"]: tag.get("digest") for tag in tags if isinstance(tag, dict) and isinstance(tag.get("name"), str)}


def remove_model(name):
    req = request.Request(OLLAMA + "/delete", data=json.dumps({"model": name}).encode(), method="DELETE",
                          headers={"Content-Type": "application/json"})
    try:
        direct_open(req, timeout=30).close()
    except OSError:
        pass


def trials_file():
    """Digests that passed a local trial run. None where the client does not set models up itself."""
    folder = settings.data_folder() if settings else None
    return folder / "trials.json" if folder else None


def trial_key(profile, digest):
    # Legacy entries contain only a digest and cannot identify which limits were measured.
    processor = "cpu" if device_resources.cpu_text_here() else "gpu"
    return f"{profile}:{processor}:{digest}"


def proven():
    try:
        data = json.loads(trials_file().read_text(encoding="ascii"))
        return {digest for digest in data if isinstance(digest, str)} if isinstance(data, list) else set()
    except (OSError, ValueError, AttributeError):
        return set()


class TooSlow(Exception):
    """A model answered its trial run below MIN_SPEED. It is not offered and not tried again for RETRY_SLOW."""


RETRY_SLOW = 30 * 86400  # A new driver or a new Ollama can change the result.


def slow_file():
    target = trials_file()
    return target.with_name("slow.json") if target else None


def slow():
    """Digest -> [tokens per second, time of the trial] for models that were too slow not long ago."""
    try:
        data = json.loads(slow_file().read_text(encoding="ascii"))
        return {digest: entry for digest, entry in data.items()
                if isinstance(entry, list) and len(entry) == 2 and 0 <= time.time() - entry[1] < RETRY_SLOW}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def trial(name, digest, profile, report):
    """One short local generation under the limits of a real job.

    A text profile is offered only after its models answered here with at least MIN_SPEED tokens per second.
    """
    from device_models import reserves
    target = trials_file()
    if target is None:
        return
    key = trial_key(profile, digest)
    if key in proven():
        return
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Unbekanntes lokales Modell.")
    on_cpu = device_resources.cpu_text_here()
    floor = device_resources.CPU_SPEED if on_cpu else MIN_SPEED
    known = slow().get(key)
    if known and known[0] < floor:
        raise TooSlow(f"{name} ist auf diesem Rechner zu langsam für Aufträge "
                      f"({known[0]:.0f} statt {floor} Token pro Sekunde) und wird nicht angeboten.")
    reason = reserves(profile)
    if reason:
        raise RuntimeError(reason.replace("Der Modelldownload", "Der Probelauf"))
    report(f"Probelauf mit {name}.")
    # The context and thread limits of a job decide how much of the model the card holds and how fast it answers.
    options = {"num_predict": 48, "num_ctx": 32768 if profile == TEXT else 8192, "num_thread": 2, "num_batch": 128}
    if on_cpu:
        options.update(num_gpu=0, num_ctx=4096, num_thread=device_resources.cpu_threads())
    reply = exchange(OLLAMA + "/chat", {"model": name, "stream": False, "keep_alive": 0, "options": options,
                                         "messages": [{"role": "user", "content": "Zähle von 1 bis 30."}]},
                     timeout=900, limit=1024**2)
    if reply.get("done") is not True or type(reply.get("eval_count")) is not int or reply["eval_count"] < 1:
        raise RuntimeError(f"Der Probelauf mit {name} lieferte keine Antwort.")
    if installed_digests().get(name) != digest:
        raise ValueError("Das Modell hat sich während des Probelaufs geändert.")
    spent = reply.get("eval_duration")
    if type(spent) is not int or spent <= 0:
        raise RuntimeError(f"Der Probelauf mit {name} hat keine gültige Rechenzeit gemeldet.")
    speed = reply["eval_count"] * 1e9 / spent
    if speed < floor:
        staged = slow_file().with_suffix(".tmp")
        target.parent.mkdir(parents=True, exist_ok=True)
        staged.write_text(json.dumps(dict(slow(), **{key: [speed, int(time.time())]})), encoding="ascii")
        os.replace(staged, slow_file())
        raise TooSlow(f"{name} ist auf diesem Rechner zu langsam für Aufträge "
                      f"({speed:.0f} statt {floor} Token pro Sekunde) und wird nicht angeboten.")
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.with_suffix(".tmp")
    staged.write_text(json.dumps(sorted(proven() | {key})), encoding="ascii")
    os.replace(staged, target)


def admitted(profiles, selected=None):
    """Drop text profiles whose local models have no successful trial run yet."""
    if trials_file() is None or not {TEXT, TEXT2} & set(profiles):
        return profiles
    done = proven()
    try:
        installed = installed_digests()
    except (OSError, ValueError, TypeError, KeyError):
        installed = {}
    keep = []
    for profile in profiles:
        if profile == TEXT and trial_key(TEXT, installed.get(MODEL)) not in done:
            continue
        if profile == TEXT2 and selected is not None and any(trial_key(TEXT2, binding[1]) not in done for binding in selected.values()):
            continue
        keep.append(profile)
    return keep


def approved_models(report, stop, origin, token, consent=None, offer=None):
    """Pull the platform-approved text models this device lacks. True once nothing is left to do.

    offer(name, digest, role) shows each missing model to the owner. With consent(digest) given, only
    models the owner switched on are pulled; "pending" is returned while one of them waits.
    """
    from device_models import reserves
    try:
        reply = exchange(origin + "/v1/device/text-models", token=token, timeout=6)
    except error.HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return True  # Pre-discovery server.
        raise
    models, downloads = reply.get("models"), reply.get("downloads")
    if not isinstance(models, dict):
        return True
    if not isinstance(downloads, dict):
        downloads = {}  # No sources named. Models that are already installed are still discovered.
    installed = installed_digests()
    wanted = []
    waiting = False
    approved = {}
    for role in ROLES:
        digests = [d for d in models.get(role) or [] if isinstance(d, str) and re.fullmatch(r"[a-f0-9]{64}", d)]
        approved[role] = digests
        if any(digest in installed.values() for digest in digests):
            continue
        for digest in digests:
            entry = downloads.get(digest)
            name = entry.get("ollama_name") if isinstance(entry, dict) else None
            if model_name(name) and (name, digest) not in rejected:
                if offer:
                    offer(name, digest, role)
                if consent and not consent(digest):
                    waiting = True
                    break
                if (name, digest) not in wanted:
                    wanted.append((name, digest))
                break
    version = ollama_version() if wanted else MINIMUM
    if version is None or version < MINIMUM:
        return upgrade(report, stop)
    for name, digest in wanted:
        reason = reserves(TEXT2)
        if reason:
            raise RuntimeError(reason)
        report(f"Freigegebenes Textmodell {name} wird geladen.")
        if exchange(OLLAMA + "/pull", {"model": name, "stream": False}, timeout=7200).get("status") != "success":
            raise ValueError("Ollama konnte die Modellinstallation nicht bestätigen.")
        if installed_digests().get(name) != digest:
            # Never offered: discovery only selects names whose local digest is approved.
            rejected.add((name, digest))
            remove_model(name)
            report(f"Das geladene Modell {name} stimmt nicht mit der Freigabe überein und wurde entfernt.")
            return False
    # The supervisor binds each role to the first approved digest that is installed. Those get the trial run.
    installed = installed_digests()
    bound = False
    for role in ROLES:
        for digest in approved[role]:
            name = next((n for n in sorted(installed) if installed[n] == digest), None)
            if name:
                trial(name, digest, TEXT2, report)
                bound = True
                break
    if wanted or bound:
        report("Die freigegebenen Textmodelle sind eingerichtet.")
    return "pending" if waiting else True


def run(report, stop, platform=None, allowed=None, consent=None, offer=None):
    """Report one user-visible line at a time. Returns once this computer is fully set up.

    platform() yields {"origin", "token"} once the device is paired. Returns "restart" if the
    client has to start again on a new local service address. allowed(profile) is the owner's choice
    in the device window. Nothing is installed or downloaded for a profile that is switched off.
    consent and offer are passed on to approved_models.
    """
    from device_models import text_model
    vram, ram = gpu_memory(), total_memory() or None
    report(summary(vram, ram))
    if TEXT not in plan(vram, ram):
        return None
    on_cpu = device_resources.cpu_text(vram, ram)
    if on_cpu and not allowed:
        return None  # On the processor only after the owner's switch.
    legacy = False
    approved = platform is None or on_cpu
    while not stop.is_set():
        if on_cpu and not allowed(TEXT):
            report(summary(vram, ram))
            stop.wait(5)
            continue
        if not on_cpu and allowed and not allowed(TEXT2):
            report("Grafikkarte oder Ollama ist abgeschaltet: Es wird nichts installiert oder heruntergeladen.")
            stop.wait(5)
            continue
        try:
            if private_mode():
                start_private(stop)
            if not ollama_running():
                if sys.platform != "win32":
                    report("Installiere und starte Ollama, dann lädt die App das Textmodell selbst.")
                    stop.wait(RETRY_SECONDS)
                    continue
                if install_ollama(report, stop) and settings:
                    settings.put("OllamaManaged", 1)
            if not legacy and (not allowed or allowed(TEXT)):
                report(f"Textmodell {MODEL} wird geprüft und bei Bedarf geladen (rund 5 GB).")
                message = text_model(install=True)
                if trials_file() is not None:
                    trial(MODEL, installed_digests().get(MODEL), TEXT, report)
                report(message)
                legacy = True
            if not approved:
                access = platform()
                if not access:
                    stop.wait(10)  # Approved models are known once the device is paired.
                    continue
                outcome = approved_models(report, stop, access["origin"], access["token"], consent, offer)
                if outcome == "restart":
                    return "restart"
                if outcome == "pending":
                    stop.wait(60)  # A new model waits for the owner's switch in the device window.
                    continue
                approved = outcome is True
            if approved and legacy:
                return None
            if approved:
                stop.wait(5)  # The built-in model is switched off in the device window.
                continue
        except TooSlow as exc:  # Measured on this computer. Nothing changes by trying again today.
            report(str(exc))
            return None
        except RuntimeError as exc:  # Reserves are busy right now. The same check runs again later.
            report(str(exc) + " Die Einrichtung versucht es automatisch erneut.")
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            report("Textmodelle noch nicht eingerichtet. Die Einrichtung versucht es automatisch erneut.")
        stop.wait(RETRY_SECONDS)
    return None
