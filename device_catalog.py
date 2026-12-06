"""Models and workflows this client can set up, pinned in the installed package.

Local trust rule: the platform never names an address, a file, a workflow or a program for this
computer. It can only refer to an entry of this catalog or to the digest of an Ollama model, and
the owner switches each of them in the device window. New entries arrive with a signed installer.
"""
from dataclasses import dataclass
import math

import cpu_scene
from compute_profiles import FLUX, LTX, MODEL, TEXT
from device_choices import COMFY, CPU, OLLAMA
import device_media
import device_resources
from device_resources import GIB, LOW_RAM, LOW_VRAM, START_VRAM, TEXT_PROFILES, low_memory, text_tier

REVISION = 1  # Raise with every release that adds an entry. The window marks newer entries as new.


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str      # Resource switch the entry belongs to
    title: str
    text: str
    profile: str   # Job profile the platform offers for it
    size: int      # Download in bytes
    revision: int  # Catalog revision that introduced the entry
    parts: tuple = ()  # Model files of a workflow


def media(key, title, text, profile):
    files = device_media.ARTIFACTS[profile]
    return Entry(key, COMFY, title, text, profile, sum(a.size for a in files), 1, tuple(a.name for a in files))


ENTRIES = (
    Entry("cpu-scenes", CPU, "Kurze Szenen", "Rendert kurze Videoszenen mit dem mitgelieferten Encoder.",
          cpu_scene.PROFILE, 0, 1),
    Entry("qwen2.5-7b", OLLAMA, "Qwen 2.5 · 7B", "Textaufträge und Tutor-Antworten. Ollama-Modell " + MODEL + ".",
          TEXT, 5 * 10**9, 1),
    media("flux2-klein-4b", "FLUX.2 klein 4B", "Workflow für Bilder aus Text.", FLUX),
    media("ltx-2.5", "LTX 2.5", "Workflow für Videos aus Text und Bild.", LTX),
)
BY_ID = {entry.id: entry for entry in ENTRIES}


@dataclass(frozen=True)
class Variant:
    """A larger text model the window names. It runs only once the platform approves its digest."""
    id: str
    title: str
    text: str
    name: str   # Ollama name the platform's approval is matched by
    size: int   # Download in bytes
    vram: int   # GiB of graphics memory that hold the model with its context


VARIANTS = (
    Variant("qwen3.5-9b", "Qwen 3.5 · 9B", "Ausführlichere Antworten. Ollama-Modell qwen3.5:9b.", "qwen3.5:9b", 66 * 10**8, 10),
    Variant("qwen3.5-27b", "Qwen 3.5 · 27B", "Anspruchsvolle Schritte. Ollama-Modell qwen3.5:27b.", "qwen3.5:27b", 175 * 10**8, 24),
)
PENDING = "Von VastGrasp noch nicht freigegeben."


def variant_lacking(variant, vram):
    """What this computer lacks for a larger text model. Empty if its card holds it."""
    if vram >= variant.vram * GIB:
        return ""
    if not vram:
        return f"Braucht eine NVIDIA-Grafikkarte mit {variant.vram} GiB."
    return f"Braucht {variant.vram} GiB Grafikspeicher. Dieser Rechner hat {vram / GIB:.0f} GiB."
BY_PROFILE = {entry.profile: entry for entry in ENTRIES}


def needs(entry):
    """Graphics memory in GiB from which the entry is set up."""
    low = LOW_VRAM if device_resources.MEASURED else START_VRAM[entry.profile]
    return low if entry.profile in TEXT_PROFILES else START_VRAM.get(entry.profile, 0)


def fits(entry, vram, ram=None):
    """Whether this computer's graphics memory and memory in bytes admit the entry. ram None skips the memory rule."""
    return bool(text_tier(vram, ram)) if entry.profile in TEXT_PROFILES else vram >= needs(entry) * GIB


def lacking(entry, vram, ram=None):
    """What an entry that does not fit needs, as a sentence for the window."""
    if not vram:
        return "Braucht eine NVIDIA-Grafikkarte."
    if entry.profile in TEXT_PROFILES and low_memory(vram):
        return (f"Braucht mit dieser Karte {LOW_RAM + 1} GiB Arbeitsspeicher. "
                f"Dieser Rechner hat {round((ram or 0) / GIB)} GiB.")
    return f"Braucht {math.ceil(needs(entry))} GiB Grafikspeicher. Dieser Rechner hat {vram / GIB:.0f} GiB."


def blocked(entry):
    """Why an entry that fits the hardware cannot be switched on yet. Empty if it can."""
    if entry.kind != COMFY or entry.profile in device_media.RELEASED:
        return ""
    if entry.profile in device_media.GATED:
        return "Die Modelldateien sind beim Hersteller noch zugangsbeschränkt."
    return "Die Laufzeit für dieses System ist noch nicht freigegeben."
