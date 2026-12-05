"""Resumable, verified downloads of the model files for the fixed image and video graphs.

Every file is pinned to a revision, a size and a SHA-256. The digest is the trust decision,
so the files need no shared secret and may come from any HTTPS mirror of that revision.
A profile is set up on users' computers only once it is listed in RELEASED.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from urllib import error, request

from compute_graphs import FLUX_CLIP, FLUX_UNET, FLUX_VAE, LTX_MODELS
from compute_profiles import FLUX, LTX

GIB = 1024**3
CHUNK = 1024**2
HEADROOM = 2 * GIB  # Left free on the volume after all files of a profile are complete.


@dataclass(frozen=True)
class Artifact:
    folder: str  # ComfyUI model folder
    name: str    # File name the graph asks for
    url: str     # HTTPS address at a fixed revision
    size: int
    sha256: str
    license: str


# Graph file name -> ComfyUI folder. The pinned source of each file is recorded in ARTIFACTS.
PLACES = {
    FLUX: {FLUX_UNET: "diffusion_models", FLUX_CLIP: "text_encoders", FLUX_VAE: "vae"},
    LTX: {LTX_MODELS["LTX25_UNET"]: "diffusion_models", LTX_MODELS["LTX25_CLIP"]: "text_encoders",
          LTX_MODELS["LTX25_VAE"]: "vae", LTX_MODELS["LTX25_AUDIO_VAE"]: "vae",
          LTX_MODELS["LTX25_UPSCALER"]: "latent_upscale_models"},
}
HF = "https://huggingface.co/"
BFL = HF + "black-forest-labs/FLUX.2-klein-4b-fp8/resolve/5b4408e59397a4a37ccb46afe426d8ed86379441/"
KLEIN = HF + "Comfy-Org/Flux-2-Klein-4B/resolve/5b3abca5c0dc1ecd4eaf3340868d09063fc1c965/split_files/"
LTX25 = HF + "Lightricks/LTX-2.5/resolve/69ecadd4932572caf956135d41cbcdbd697aa442/"
LTX_LICENSE = "ltx-2.x-community-license-agreement"
# Size and SHA-256 as published by the hosting API on 2026-12-05. No file has been downloaded and hashed yet.
ARTIFACTS = {
    FLUX: (
        Artifact("diffusion_models", FLUX_UNET, BFL + FLUX_UNET, 4070624520,
                 "97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6", "apache-2.0"),
        Artifact("text_encoders", FLUX_CLIP, KLEIN + "text_encoders/" + FLUX_CLIP, 8044982048,
                 "6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a", "apache-2.0"),
        Artifact("vae", FLUX_VAE, KLEIN + "vae/" + FLUX_VAE, 336211292,
                 "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3", "apache-2.0"),
    ),
    LTX: (
        Artifact("diffusion_models", LTX_MODELS["LTX25_UNET"], LTX25 + "diffusion_models/" + LTX_MODELS["LTX25_UNET"],
                 21504034224, "c4279eeff115cbeaca494bd2183e7d768c38fe85a184dc6afbb7159157c44334", LTX_LICENSE),
        Artifact("text_encoders", LTX_MODELS["LTX25_CLIP"], LTX25 + "text_encoders/" + LTX_MODELS["LTX25_CLIP"],
                 15372969374, "6ce688a0aa98a5fa36a9f1e6c3f42152a498cc2b53ee8c15674c64244f91487f", LTX_LICENSE),
        Artifact("vae", LTX_MODELS["LTX25_VAE"], LTX25 + "vae/" + LTX_MODELS["LTX25_VAE"],
                 1472223346, "847e14ca7f3355debca0cea4eaa24ac0fbcdf0061da054ac89ca638a869ddba3", LTX_LICENSE),
        Artifact("vae", LTX_MODELS["LTX25_AUDIO_VAE"], LTX25 + "vae/" + LTX_MODELS["LTX25_AUDIO_VAE"],
                 364866540, "c52733d37f6a7fb7949c3dc0fb468c6cb2169e4d836983a73babb9f0d54837a5", LTX_LICENSE),
        Artifact("latent_upscale_models", LTX_MODELS["LTX25_UPSCALER"],
                 LTX25 + "latent_upscale_models/" + LTX_MODELS["LTX25_UPSCALER"],
                 995778752, "eb5a71fe4068ee87ccdb1c3aa635e547ca76bd2d30ae20ae889f2c325c0677e8", LTX_LICENSE),
    ),
}
# The upstream repository answers 401 without an account that accepted its terms. The client carries no
# shared secret, so these files need a distribution the project is allowed to operate.
GATED = frozenset({LTX})
# Profiles whose Windows runtime and trial job passed acceptance on suitable GPU hardware.
RELEASED = frozenset()
TITLES = {FLUX: "Bildmodell", LTX: "Videomodell"}


def complete(profile):
    """The manifest names every file of the graph exactly once, with a usable pin."""
    files = ARTIFACTS.get(profile, ())
    return (bool(files) and {a.name: a.folder for a in files} == PLACES[profile] and len(files) == len(PLACES[profile])
            and all(a.url.startswith(("https://", "http://127.0.0.1:")) and a.size > 0 and re.fullmatch(r"[a-f0-9]{64}", a.sha256) for a in files))


def models_folder():
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    if not base.is_absolute() or not base.is_dir():
        raise ValueError("Kein Benutzerordner für Modelle.")
    return base / "VastGrasp" / "media" / "models"


def digest(path, limit=None, stop=None):
    state = hashlib.sha256()
    left = path.stat().st_size if limit is None else limit
    with path.open("rb") as source:
        while left > 0:
            if stop is not None and stop.is_set():
                raise InterruptedError
            chunk = source.read(min(CHUNK, left))
            if not chunk:
                break
            state.update(chunk)
            left -= len(chunk)
    return state


def present(artifact, root, stop=None):
    """A complete file with the pinned content. The receipt avoids hashing gigabytes on every start."""
    target = root / artifact.folder / artifact.name
    receipt = target.with_name(target.name + ".ok")
    try:
        info = target.stat()
        if info.st_size != artifact.size:
            return False
        try:
            if json.loads(receipt.read_text(encoding="ascii")) == [artifact.sha256, info.st_size, info.st_mtime_ns]:
                return True
        except (OSError, ValueError):
            pass
        if digest(target, stop=stop).hexdigest() != artifact.sha256:
            return False
        receipt.write_text(json.dumps([artifact.sha256, info.st_size, info.st_mtime_ns]), encoding="ascii")
        return True
    except OSError:
        return False


def fetch(artifact, root, stop, progress=lambda done: None, opener=request.urlopen):
    """Download one file, continuing a partial one. Returns its path once size and SHA-256 match."""
    target = root / artifact.folder / artifact.name
    if present(artifact, root, stop):
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    try:
        offset = part.stat().st_size
    except OSError:
        offset = 0
    if offset > artifact.size:
        part.unlink()
        offset = 0
    state = digest(part, stop=stop) if offset else hashlib.sha256()
    if offset < artifact.size:
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        try:
            reply = opener(request.Request(artifact.url, headers=headers), timeout=60)
        except error.HTTPError as exc:
            exc.close()
            if exc.code != 416:
                raise
            part.unlink(missing_ok=True)  # The source no longer matches the partial file.
            raise ValueError("Der Download wird neu begonnen.")
        with reply:
            if not reply.geturl().startswith("https://") and not reply.geturl().startswith("http://127.0.0.1:"):
                raise ValueError("Unerwartete Downloadadresse.")
            resumed = reply.status == 206 and (reply.headers.get("Content-Range") or "").startswith(f"bytes {offset}-")
            if offset and not resumed:
                offset, state = 0, hashlib.sha256()  # The server sent the whole file again.
            with part.open("r+b" if offset else "wb") as file:
                file.seek(offset)
                file.truncate()
                while chunk := reply.read(CHUNK):
                    if stop.is_set():
                        raise InterruptedError
                    offset += len(chunk)
                    if offset > artifact.size:
                        break
                    file.write(chunk)
                    state.update(chunk)
                    progress(offset)
                file.flush()
                os.fsync(file.fileno())
    if offset < artifact.size:
        raise OSError("Der Download wurde unterbrochen.")  # The partial file stays for the next attempt.
    if offset != artifact.size or state.hexdigest() != artifact.sha256:
        part.unlink(missing_ok=True)
        raise ValueError(f"{artifact.name} stimmt nicht mit der festgelegten Prüfsumme überein.")
    os.replace(part, target)
    info = target.stat()
    target.with_name(target.name + ".ok").write_text(
        json.dumps([artifact.sha256, info.st_size, info.st_mtime_ns]), encoding="ascii")
    return target


def install(profile, report, stop, root=None, opener=request.urlopen):
    """Bring every file of one graph to the pinned state. Existing matching files are reused."""
    if not complete(profile) or profile in GATED:
        raise ValueError("Für dieses Profil ist keine frei zugängliche, geprüfte Quelle festgelegt.")
    root = root or models_folder()
    root.mkdir(parents=True, exist_ok=True)
    files = ARTIFACTS[profile]
    total = sum(a.size for a in files)
    missing = [a for a in files if not present(a, root, stop)]
    partial = 0
    for artifact in missing:
        try:
            partial += min(artifact.size, (root / artifact.folder / (artifact.name + ".part")).stat().st_size)
        except OSError:
            pass
    needed = sum(a.size for a in missing) - partial
    if needed and shutil.disk_usage(root).free < needed + HEADROOM:
        raise RuntimeError(f"Für das {TITLES[profile]} werden {(needed + HEADROOM) / GIB:.0f} GiB freier Speicher benötigt.")
    done = total - sum(a.size for a in missing)
    shown = [-1]
    for number, artifact in enumerate(files, 1):
        if artifact not in missing:
            continue
        def progress(position, base=done, number=number):
            percent = (base + position) * 100 // total
            if percent != shown[0]:
                shown[0] = percent
                report(f"{TITLES[profile]} wird geladen: Datei {number} von {len(files)}, {percent} %.")
        fetch(artifact, root, stop, progress, opener)
        done += artifact.size
    report(f"{TITLES[profile]}: alle {len(files)} Dateien sind geprüft vorhanden.")
    return root
