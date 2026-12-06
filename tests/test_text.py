"""Window language: German on a German system, English everywhere else, and no text left behind."""
import ast
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

installed = Path(sys.executable).resolve().parent.parent
ROOT = installed if (installed / "device_text.py").exists() else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import browser_desktop as window
import device_text as text
from device_choices import Choices
import device_resources

device_resources.MEASURED = True

GERMAN = re.compile(r"[äöüßÄÖÜ]|\b(der|die|das|und|oder|wird|nicht|für|mit|ist)\b")


def shown(name, calls=("show", "report", "note"), names=("reason", "why")):
    """Text literals a module hands to the window: arguments of the status calls and the pause reasons."""
    tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        values = []
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in calls:
            values = node.args
        elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in names:
            values = [node.value]
        elif isinstance(node, ast.Return) and name == "device_resources.py":
            values = [node.value] if node.value else []
        for value in values:
            # Pieces of an f-string are covered by the composed texts below.
            pieces = {id(part) for joined in ast.walk(value) if isinstance(joined, ast.JoinedStr) for part in joined.values}
            found += [part.value for part in ast.walk(value) if id(part) not in pieces
                      and isinstance(part, ast.Constant) and isinstance(part.value, str) and " " in part.value.strip()]
    return found


class Language(unittest.TestCase):
    def test_system_language_selects_the_window_language(self):
        with patch.dict(os.environ, {"VG_LANGUAGE": "en"}):
            self.assertEqual(text.language(), "en")
        with patch.dict(os.environ, {"VG_LANGUAGE": "de"}):
            self.assertEqual(text.language(), "de")
        with patch.dict(os.environ, {"VG_LANGUAGE": ""}):
            if sys.platform == "win32":
                import ctypes
                for code, expected in ((0x0407, "de"), (0x0807, "de"), (0x0409, "en"), (0x040C, "en")):
                    with patch.object(ctypes.windll.kernel32, "GetUserDefaultUILanguage", lambda: code):
                        self.assertEqual(text.language(), expected)
            else:
                for tag, expected in (("de_CH.UTF-8", "de"), ("en_US.UTF-8", "en"), ("fr_FR.UTF-8", "en")):
                    with patch.dict(os.environ, {"LC_ALL": tag}), patch.object(sys, "platform", "linux"):
                        self.assertEqual(text.language(), expected)

    def test_composed_texts_are_translated_part_by_part(self):
        for german, english in (
            ("Bereit · cpu_scene_v1", "Ready · cpu_scene_v1"),
            ("Berechnet ollama_text_v1", "Working on ollama_text_v1"),
            ("Gekoppelt · Plattform nicht erreichbar", "Paired · platform cannot be reached"),
            ("Die Plattform ist nicht erreichbar. Prüfe die Internetverbindung. Starte die Anmeldung erneut.",
             "The platform cannot be reached. Check your internet connection. Start the sign-in again."),
            ("Warte auf Plattform · zuvor erkannt: ollama", "Waiting for the platform · seen before: ollama"),
            ("Von VastGrasp freigegeben für schnelle Antworten.", "Approved by VastGrasp for quick answers."),
            ("Braucht 8 GiB Grafikspeicher. Dieser Rechner hat 4 GiB.", "Needs 8 GiB of graphics memory. This computer has 4 GiB."),
            ("Probelauf mit qwen2.5:7b.", "Trial run with qwen2.5:7b."),
            ("Der Probelauf benötigt 6 GiB verfügbaren RAM. Die Einrichtung versucht es automatisch erneut.",
             "The trial run needs 6 GiB of available memory. Setup tries again automatically."),
            ("Grafikkarte mit 6 GiB: CPU-Szenen und Textmodelle. Textmodelle laufen teils auf der Karte, teils auf dem Prozessor.",
             "Graphics card with 6 GiB: CPU scenes and text models. Text models run partly on the card and partly on the processor."),
            ("Grafikkarte mit 6 GiB: Dieser Rechner rendert CPU-Szenen. Textmodelle brauchen mit dieser Karte 16 GiB Arbeitsspeicher, es wird nichts heruntergeladen.",
             "Graphics card with 6 GiB: this computer renders CPU scenes. With this card text models need 16 GiB of memory, nothing is downloaded."),
            ("Braucht mit dieser Karte 16 GiB Arbeitsspeicher. Dieser Rechner hat 8 GiB.", "With this card it needs 16 GiB of memory. This computer has 8 GiB."),
            ("qwen2.5:7b ist auf diesem Rechner zu langsam für Aufträge (4 statt 6 Token pro Sekunde) und wird nicht angeboten.",
             "qwen2.5:7b is too slow on this computer for jobs (4 instead of 6 tokens per second) and is not offered."),
            ("Akkubetrieb: Aufträge laufen nur am Netzteil", "On battery: jobs run only on mains power"),
            ("Freigegebenes Textmodell qwen3.5:9b wird geladen.", "Downloading the approved text model qwen3.5:9b."),
            ("Das geladene Modell qwen3.5:9b stimmt nicht mit der Freigabe überein und wurde entfernt.",
             "The downloaded model qwen3.5:9b does not match the approval and was removed."),
            ("Textmodell qwen2.5:7b wird geprüft und bei Bedarf geladen (rund 5 GB).",
             "Checking the text model qwen2.5:7b and downloading it if needed (about 5 GB)."),
            ("Grafikkarte mit 4 GiB: Dieser Rechner rendert CPU-Szenen. Textmodelle brauchen 6 GiB Grafikspeicher, es wird nichts heruntergeladen.",
             "Graphics card with 4 GiB: this computer renders CPU scenes. Text models need 6 GiB of graphics memory, nothing is downloaded."),
            ("Der Modelldownload wartet auf GPU- und Systemreserven: GPU-Temperatur Die Einrichtung versucht es automatisch erneut.",
             "Waiting for GPU and system reserves: GPU temperature. Setup tries again automatically."),
        ):
            self.assertEqual(text.english(german), english)
        # Names of models, profiles and files pass unchanged.
        for name in ("Qwen 2.5 · 7B", "qwen3.5:9b", "flux2-vae.safetensors", "cpu_scene_v1"):
            self.assertEqual(text.english(name), name)

    def test_every_status_text_has_an_english_wording(self):
        missing = []
        for name in ("device_desktop.py", "device_supervisor.py", "device_setup.py", "device_resources.py", "browser_desktop.py"):
            for german in shown(name):
                if GERMAN.search(text.english(german.strip())):
                    missing.append((name, german))
        self.assertEqual(missing, [])
        for note in window.NOTES.values():
            self.assertFalse(GERMAN.search(text.english(note)), note)

    def test_page_and_catalog_leave_in_english(self):
        # Every fixed text of the page has an entry, and the page asks for each dynamic one by its German wording.
        page = window.PAGE
        for german in re.findall(r'\bt\("([^"]+)"\)', page):
            self.assertIn(german, text.UI)
        for german in re.findall(r">([^<>{}]*[a-zäöü][^<>{}]*)<", page.split("<script")[0].split("</style>")[1]):
            self.assertIn(german.strip(), dict(text.UI, VastGrasp=""))
        G = 1024**3
        for vram in (0, 4 * G, 24 * G):
            groups = text.localized(window.catalog(Choices(), vram, {}, {"d" * 64: ("qwen3.5:9b", "pro")}, 0)[0], "en")
            for group in groups:
                for value in [group["label"], group["note"]] + [entry[key] for entry in group["items"] + group["more"]
                                                                   for key in ("text", "size", "need") if key in entry]:
                    self.assertFalse(GERMAN.search(value), value)
            self.assertEqual([group["id"] for group in groups][0], "cpu")  # Identifiers stay.
        self.assertEqual(text.localized({"link": "Verbunden"}, "de"), {"link": "Verbunden"})


if __name__ == "__main__":
    unittest.main()
