"""Window language. The client writes German; every other system language reads English.

Texts are translated where they leave for the window, so the program logic never depends on the language.
"""
import os
import re
import sys


def language():
    """"de" on a German system, otherwise "en". VG_LANGUAGE overrides it for tests and support."""
    chosen = os.getenv("VG_LANGUAGE", "")
    if chosen in ("de", "en"):
        return chosen
    try:
        if sys.platform == "win32":
            import ctypes
            return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07 else "en"
        tag = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG") or ""
        if sys.platform == "darwin" and not tag:
            import subprocess
            tag = subprocess.run(["defaults", "read", "-g", "AppleLocale"], capture_output=True, text=True, timeout=3).stdout
        return "de" if tag.strip().lower().startswith("de") else "en"
    except (OSError, AttributeError, ValueError):
        return "en"


# Fixed texts of the page. The page looks them up by their German wording.
UI = {
    "VastGrasp · Lokale KI": "VastGrasp · Local AI",
    "Lokale KI auf diesem Rechner": "Local AI on this computer",
    "Startet": "Starting",
    "Verbindung": "Connection",
    "Verbindung wird geprüft": "Checking connection",
    "Geräteclient startet.": "The device client is starting.",
    "Verbinden": "Connect",
    "Trennen": "Disconnect",
    "Widerruf wiederholen": "Retry revocation",
    "Neu im Katalog": "New in the catalog",
    "Gesehen": "Got it",
    "Freigaben": "Permissions",
    "Lege fest, was dieser Rechner für Aufträge verwenden darf. Eine Änderung gilt sofort.":
        "Choose what this computer may use for jobs. A change applies at once.",
    "Hardware wird geprüft.": "Checking hardware.",
    "Betrieb": "Operation",
    "Aufträge annehmen": "Accept jobs",
    "Ausgeschaltet pausiert der Rechner, bleibt aber verbunden.": "When off, this computer pauses but stays connected.",
    "Mit Windows starten": "Start with Windows",
    "Der Client arbeitet nach der Anmeldung im Hintergrund.": "The client works in the background after you sign in.",
    "Client beenden": "Quit the client",
    "Stoppt alle Aufträge bis zum nächsten Start.": "Stops all jobs until the next start.",
    "Beenden": "Quit",
    "Beendet": "Stopped",
    "Pausiert": "Paused",
    "Verbunden": "Connected",
    "Gekoppelt": "Paired",
    "Nicht verbunden": "Not connected",
    "Neu": "New",
    "Installiert": "Installed",
    "Wird eingerichtet": "Setting up",
    "Folgt": "Coming",
    "Dateien": "Files",
    "Nicht für diesen Rechner": "Not for this computer",
    "Wenig Grafikspeicher": "Low graphics memory",
    "Auf dem Prozessor": "On the processor",
    "Der Client läuft nicht mehr. Öffne VastGrasp Lokale KI erneut.": "The client is no longer running. Open VastGrasp Lokale KI again.",
    "Dieses Gerät trennen? Der Geräteschlüssel wird auf der Plattform widerrufen und von diesem Rechner gelöscht.":
        "Disconnect this device? Its key is revoked on the platform and deleted from this computer.",
    "Gerät trennen": "Disconnect device",
    "Abbrechen": "Cancel",
}

EN = {
    # Connection
    "Geräteclient": "Device client",
    "Starte Geräteverbindung.": "Starting the device connection.",
    "Bereits geöffnet": "Already open",
    "Das Gerätefenster läuft bereits.": "The device window is already running.",
    "Nicht gekoppelt": "Not paired",
    "Melde dich an, damit dieser Rechner Aufträge übernimmt.": "Sign in so this computer can take jobs.",
    "Browseranmeldung": "Browser sign-in",
    "Bestätige die Kopplung im Browser.": "Confirm the pairing in your browser.",
    "Kopplung ausstehend": "Pairing pending",
    "Die Anmeldung im Browser wurde nicht abgeschlossen.": "The sign-in in the browser was not completed.",
    "Die Plattform hat die Kopplung abgelehnt.": "The platform refused the pairing.",
    "Die Plattform ist nicht erreichbar.": "The platform cannot be reached.",
    "Prüfe die Internetverbindung.": "Check your internet connection.",
    "Die Antwort der Plattform war ungültig.": "The platform's answer was invalid.",
    "Starte die Anmeldung erneut.": "Start the sign-in again.",
    "Widerruf läuft": "Revoking",
    "Der Geräteschlüssel wird auf der Plattform widerrufen.": "The device key is being revoked on the platform.",
    "Widerruf ausstehend": "Revocation pending",
    "Die Plattform hat den Widerruf noch nicht bestätigt.": "The platform has not confirmed the revocation yet.",
    "Dieser Rechner nimmt keine Aufträge mehr an.": "This computer accepts no more jobs.",
    "Der nächste Versuch folgt automatisch.": "The next attempt follows automatically.",
    "Gerät getrennt": "Device disconnected",
    "Der Geräteschlüssel ist widerrufen und von diesem Rechner gelöscht.": "The device key is revoked and deleted from this computer.",
    "Für weitere Aufträge erneut koppeln.": "Pair again to take jobs.",
    "Gekoppelt": "Paired",
    "Verbunden": "Connected",
    "Prüfe Verbindung und Modelle.": "Checking connection and models.",
    "Gerätezugang widerrufen": "Device access revoked",
    "Für weitere Aufträge erneut im Browser koppeln.": "Pair again in the browser to take jobs.",
    "Gerätebetrieb angehalten": "Device operation halted",
    "Prüfe das private Geräteverzeichnis und starte die App erneut.": "Check the private device folder and start the app again.",
    "Prüfe den Zugang zum geschützten Gerätespeicher und starte die App erneut.":
        "Check access to the protected device store and start the app again.",
    "Gerät beendet": "Device stopped",
    "Dieser Rechner übernimmt keine weiteren Aufträge.": "This computer takes no further jobs.",
    "Verbindung wird geprüft": "Checking connection",
    "Auftrag unterbrochen, erneute Prüfung": "job interrupted, checking again",
    "Plattformzugriff vorübergehend gesperrt": "platform access temporarily blocked",
    "Plattform nicht erreichbar": "platform cannot be reached",
    # Work
    "Manuell pausiert": "Paused by you",
    "Akkubetrieb: Aufträge laufen nur am Netzteil": "On battery: jobs run only on mains power",
    "Der Modelldownload wartet auf das Netzteil.": "The model download waits for mains power.",
    "Der Probelauf wartet auf das Netzteil.": "The trial run waits for mains power.",
    "Ressource im Gerätefenster abgeschaltet": "Resource switched off in the device window",
    "Ressourcen dafür sind im Gerätefenster abgeschaltet": "The resources for it are switched off in the device window",
    "Zeitlimit erreicht": "Time limit reached",
    "Modelle fehlen oder GPU-Dienst noch nicht bereit": "Models are missing or the GPU service is not ready yet",
    "Warte auf Plattform": "Waiting for the platform",
    "Bereit": "Ready",
    "prüft Aufträge": "checking for jobs",
    "Erholung nach Fremdauftrag": "Resting after a job",
    "Mitgelieferter Video-Encoder nicht bereit": "The bundled video encoder is not ready",
    "Lokale Dienste nicht erreichbar": "Local services cannot be reached",
    "Ressourcenprüfung": "Resource check",
    "wartet auf 10 ruhige Sekunden": "waiting for 10 quiet seconds",
    "Ressourcen werden erneut geprüft": "Checking resources again",
    "Erforderliche Gerätemesswerte fehlen": "Required device readings are missing",
    "Erforderliche GPU- oder Linux-Messwerte fehlen": "Required GPU or Linux readings are missing",
    "CPU-Druck, RAM-Reserve oder freier Speicher": "CPU load, memory reserve or free disk space",
    "Arbeitsspeicher für das Textmodell oder CPU-Druck": "Memory for the text model or CPU load",
    "Dieser Rechner rendert CPU-Szenen.": "This computer renders CPU scenes.",
    "Das Textmodell kann auf dem Prozessor laufen, sobald du es im Gerätefenster einschaltest.":
        "The text model can run on the processor once you switch it on in the device window.",
    "Ohne passende Grafikkarte rechnet der Prozessor: langsam, und ein Auftrag belegt mehrere GiB Arbeitsspeicher.":
        "Without a suitable graphics card the processor computes: slowly, and a job takes several GiB of memory.",
    "Deshalb ist das Modell aus, bis du es einschaltest.": "So the model is off until you switch it on.",
    "Für diesen Textauftrag ist nicht genug Arbeitsspeicher frei.": "Not enough free memory for this text job.",
    "VRAM-Reserve für installierte Modelle": "Graphics memory reserve for installed models",
    "Messwerte fehlen": "Readings are missing",
    "RAM-Reserve oder Speicherdruck": "Memory reserve or memory pressure",
    "CPU-Druck": "CPU load",
    "GPU-Temperatur": "GPU temperature",
    "GPU-Fremdlast": "GPU in use by other programs",
    "VRAM-Reserve": "Graphics memory reserve",
    # Setup
    "Hardware wird geprüft.": "Checking hardware.",
    "Keine NVIDIA-Grafikkarte erkannt: Dieser Rechner rendert CPU-Szenen, es wird nichts heruntergeladen.":
        "No NVIDIA graphics card found: this computer renders CPU scenes, nothing is downloaded.",
    "Ollama antwortet nach der Installation nicht.": "Ollama does not answer after the installation.",
    "Das vorhandene Ollama ist zu alt.": "The installed Ollama is too old.",
    "Eine eigene Laufzeit wird heruntergeladen (rund 1,7 GB).": "A private runtime is being downloaded (about 1.7 GB).",
    "Ollama wird heruntergeladen.": "Downloading Ollama.",
    "Ollama wird installiert.": "Installing Ollama.",
    "Für die eigene Ollama-Laufzeit werden 8 GiB freier Speicher benötigt.": "The private Ollama runtime needs 8 GiB of free disk space.",
    "Für die freigegebenen Textmodelle wird Ollama ab Version 0.12.6 benötigt.": "The approved text models need Ollama 0.12.6 or newer.",
    "Ollama bleibt nach der Aktualisierung zu alt für die freigegebenen Textmodelle.":
        "After the update Ollama is still too old for the approved text models.",
    "Unbekanntes lokales Modell.": "Unknown local model.",
    "Das Modell hat sich während des Probelaufs geändert.": "The model changed during the trial run.",
    "Die freigegebenen Textmodelle sind eingerichtet.": "The approved text models are set up.",
    "Unerwartete Downloadadresse.": "Unexpected download address.",
    "Einrichtung abgebrochen.": "Setup cancelled.",
    "Download abgebrochen.": "Download cancelled.",
    "Die Signatur der Ollama-Laufzeit ist ungültig.": "The signature of the Ollama runtime is invalid.",
    "Die Signatur des Ollama-Installers ist ungültig.": "The signature of the Ollama installer is invalid.",
    "Unerwarteter Aufbau des Ollama-Archivs.": "Unexpected layout of the Ollama archive.",
    "Ollama konnte die Modellinstallation nicht bestätigen.": "Ollama could not confirm the model installation.",
    "Grafikkarte oder Ollama ist abgeschaltet: Es wird nichts installiert oder heruntergeladen.":
        "Graphics card or Ollama is switched off: nothing is installed or downloaded.",
    "Installiere und starte Ollama, dann lädt die App das Textmodell selbst.":
        "Install and start Ollama, then the app downloads the text model itself.",
    "Textmodelle noch nicht eingerichtet.": "Text models are not set up yet.",
    "Die Einrichtung versucht es automatisch erneut.": "Setup tries again automatically.",
    "Das Textmodell ist installiert.": "The text model is installed.",
    "Das Textmodell ist bereits installiert.": "The text model is already installed.",
    "Die Reserven für den Modelldownload reichen aus.": "The reserves for the model download are sufficient.",
    "Textmodelle laufen teils auf der Karte, teils auf dem Prozessor.": "Text models run partly on the card and partly on the processor.",
    "Diese Karte hält nur einen Teil des Modells, den Rest rechnet der Prozessor.":
        "This card holds only part of the model, the processor computes the rest.",
    "Das lokale Ollama-Volume ist für die Speicherprüfung nicht zugänglich.": "The local Ollama volume cannot be read for the disk check.",
    "Der Modelldownload ist gesperrt.": "The model download is blocked.",
    "CPU-Szenen bleiben verfügbar.": "CPU scenes stay available.",
    "Im Ollama-Modellordner werden 8 GiB freier Speicher benötigt.": "The Ollama model folder needs 8 GiB of free disk space.",
    "GPU-, RAM- oder Speicherreserven lassen sich nicht bestätigen.": "GPU, memory or disk reserves cannot be confirmed.",
    "Der lokale Ollama-Dienst ist nicht erreichbar.": "The local Ollama service cannot be reached.",
    "Der Download wurde unterbrochen.": "The download was interrupted.",
    "Der Download wird neu begonnen.": "The download starts again.",
    "Für dieses Profil ist keine frei zugängliche, geprüfte Quelle festgelegt.": "No freely accessible, verified source is set for this profile.",
    # Window
    "Prozessor": "Processor",
    "Rendert kurze Videoszenen mit dem mitgelieferten Encoder.": "Renders short video scenes with the bundled encoder.",
    "Braucht kein KI-Modell.": "Needs no AI model.",
    "Grafikkarte": "Graphics card",
    "Ohne sie bleiben nur Prozessor-Aufträge.": "Without it only processor jobs remain.",
    "Textmodelle": "Text models",
    "Laufen lokal mit Ollama.": "Run locally with Ollama.",
    "Bild und Video": "Image and video",
    "Workflows laufen lokal mit ComfyUI.": "Workflows run locally with ComfyUI.",
    "Kurze Szenen": "Short scenes",
    "Textaufträge und Tutor-Antworten.": "Text jobs and tutor answers.",
    "Ausführlichere Antworten.": "More detailed answers.",
    "Anspruchsvolle Schritte.": "Demanding steps.",
    "Von VastGrasp noch nicht freigegeben.": "Not approved by VastGrasp yet.",
    "Workflow für Bilder aus Text.": "Workflow for images from text.",
    "Workflow für Videos aus Text und Bild.": "Workflow for videos from text and image.",
    "Die Modelldateien sind beim Hersteller noch zugangsbeschränkt.": "The publisher still restricts access to the model files.",
    "Die Laufzeit für dieses System ist noch nicht freigegeben.": "The runtime for this system is not released yet.",
    "Braucht eine NVIDIA-Grafikkarte.": "Needs an NVIDIA graphics card.",
    "Für diesen Rechner ist noch nichts dabei.": "Nothing here fits this computer yet.",
    "schnelle Antworten": "quick answers",
    "ausführliche Antworten": "detailed answers",
    "den eigenen Tutor": "your own tutor",
    "Der Client arbeitet im Hintergrund weiter, auch wenn dieses Fenster geschlossen ist.":
        "The client keeps working in the background, even when this window is closed.",
    "Über das Startmenü öffnest du dieses Fenster erneut.": "Open this window again from the Start menu.",
    "„Beenden“ stoppt die Aufträge bis zum nächsten Start.": "“Quit” stops the jobs until the next start.",
    "„Trennen“ widerruft den Geräteschlüssel auf der Plattform.": "“Disconnect” revokes the device key on the platform.",
    "Die Einrichtung läuft automatisch und richtet sich nach der Hardware dieses Rechners.":
        "Setup runs automatically and follows this computer's hardware.",
    "„Beenden“ stoppt die Aufträge auf diesem Gerät.": "“Quit” stops the jobs on this device.",
    "Der Client arbeitet, solange dieses Fenster offen ist.": "The client works as long as this window is open.",
}

RULES = [(re.compile(pattern), text) for pattern, text in (
    (r"Berechnet (\S+)", r"Working on \1"),
    (r"(.+[^.]) Die Einrichtung versucht es automatisch erneut\.", r"\1. Setup tries again automatically."),
    (r"zuvor erkannt: (.+)", r"seen before: \1"),
    (r"Grafikkarte mit (\d+) GiB: CPU-Szenen und Textmodelle\.", r"Graphics card with \1 GiB: CPU scenes and text models."),
    (r"Grafikkarte mit (\d+) GiB: Dieser Rechner rendert CPU-Szenen\.", r"Graphics card with \1 GiB: this computer renders CPU scenes."),
    (r"Textmodelle brauchen ([\d.,]+) GiB Grafikspeicher, es wird nichts heruntergeladen\.",
     r"Text models need \1 GiB of graphics memory, nothing is downloaded."),
    (r"Probelauf mit (\S+)\.", r"Trial run with \1."),
    (r"(\S+) ist auf diesem Rechner zu langsam für Aufträge \((\d+) statt (\d+) Token pro Sekunde\) und wird nicht angeboten\.",
     r"\1 is too slow on this computer for jobs (\2 instead of \3 tokens per second) and is not offered."),
    (r"Textmodelle brauchen mit dieser Karte (\d+) GiB Arbeitsspeicher, es wird nichts heruntergeladen\.",
     r"With this card text models need \1 GiB of memory, nothing is downloaded."),
    (r"Braucht mit dieser Karte (\d+) GiB Arbeitsspeicher\.", r"With this card it needs \1 GiB of memory."),
    (r"Der Modelldownload benötigt (\d+) GiB verfügbaren RAM\.", r"The model download needs \1 GiB of available memory."),
    (r"Der Probelauf benötigt (\d+) GiB verfügbaren RAM\.", r"The trial run needs \1 GiB of available memory."),
    (r"Der Probelauf mit (\S+) lieferte keine Antwort\.", r"The trial run with \1 gave no answer."),
    (r"Freigegebenes Textmodell (\S+) wird geladen\.", r"Downloading the approved text model \1."),
    (r"Das geladene Modell (\S+) stimmt nicht mit der Freigabe überein und wurde entfernt\.",
     r"The downloaded model \1 does not match the approval and was removed."),
    (r"Textmodell (\S+) wird geprüft und bei Bedarf geladen \(rund (\d+) GB\)\.",
     r"Checking the text model \1 and downloading it if needed (about \2 GB)."),
    (r"Der (?:Modelldownload|Probelauf) wartet auf GPU- und Systemreserven: (.+)", r"Waiting for GPU and system reserves: \1"),
    (r"Ollama-Modell (\S+)\.", r"Ollama model \1."),
    (r"NVIDIA-Karte mit (\d+) GiB\.", r"NVIDIA card with \1 GiB."),
    (r"rund (\d+) GB", r"about \1 GB"),
    (r"Braucht ([\d.,]+) GiB Grafikspeicher\.", r"Needs \1 GiB of graphics memory."),
    (r"Braucht eine NVIDIA-Grafikkarte mit (\d+) GiB\.", r"Needs an NVIDIA graphics card with \1 GiB."),
    (r"Dieser Rechner hat (\d+) GiB\.", r"This computer has \1 GiB."),
    (r"Von VastGrasp freigegeben für (.+)\.", r"Approved by VastGrasp for \1."),
    (r"(.+) wird geladen: Datei (.+)", r"Downloading \1: file \2"),
    (r"(\d+) Dateien sind geprüft vorhanden\.", r"\1 files are present and verified."),
    (r"(.+) stimmt nicht mit der festgelegten Prüfsumme überein\.", r"\1 does not match the pinned checksum."),
    (r"Für (.+) werden ([\d.,]+) GiB freier Speicher benötigt\.", r"\1 needs \2 GiB of free disk space."),
)]
BREAK = re.compile(r"(?<=\.) | · ")
GROUP = re.compile(r"\\(\d)")


def piece(text):
    if text in EN:
        return EN[text]
    for pattern, template in RULES:
        found = pattern.fullmatch(text)
        if found:
            return GROUP.sub(lambda ref: english(found.group(int(ref.group(1)))), template)
    return None


def english(text):
    """The English wording of a client text. A part without a translation stays as it is."""
    whole = piece(text)
    if whole is not None:
        return whole
    parts, marks = BREAK.split(text), BREAK.findall(text)
    if len(parts) == 1:
        return text
    done = [piece(part) or part for part in parts]
    return "".join(a + b for a, b in zip(done, marks + [""]))


def localized(value, lang):
    """Translate every string inside a snapshot value. Keys and identifiers stay."""
    if lang == "de":
        return value
    if isinstance(value, str):
        return english(value)
    if isinstance(value, list):
        return [localized(entry, lang) for entry in value]
    if isinstance(value, dict):
        return {key: entry if key == "id" else localized(entry, lang) for key, entry in value.items()}
    return value
