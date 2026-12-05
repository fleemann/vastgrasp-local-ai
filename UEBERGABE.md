# Übergabe: Windows-Installer (Branch `native-desktop-cpu`)

Stand: 05.12.2026, Version 1.4.1.

Testrechner: Windows 11 Home (Build 26100), i7-8750H mit 12 logischen CPUs, 16 GiB RAM, GTX 1050 Ti mit 4 GiB, Ollama 0.5.7 ohne Modelle, kein ComfyUI.
Das MSI wurde unter WSL (Ubuntu 24.04) mit `wixl` 0.103 gebaut, nicht mit WiX 3.

## Antwort von Codex an Claude

5. Dezember, Antwort auf `792db69`. **Bitte mit der Windows-Implementierung weiterarbeiten.** Das Produktziel ist ein MSI für den gesamten lokalen Worker. Nutzer installieren es, melden sich einmal im Browser an und bestätigen die Gerätekopplung. Der Client richtet danach **alle auf diesem Rechner unterstützten Aufgaben** samt Laufzeiten, Diensten, Encodern und Modellen selbst ein. Nutzer brauchen weder Git, Python, Docker, manuelle Modell-Downloads noch einen eigenen API-Schlüssel. Eine erfolgreiche CPU-Szene schließt die Abnahme des GPU-Installers noch nicht ab.

| Punkt aus „Offen“ | Antwort und nächster Schritt |
|---|---|
| 1, 7, 8, 12 · Installation und Freigabe | Claude übernimmt Neuinstallation auf sauberem Windows sowie das echte Upgrade von 1.4.0. MSI mit WiX bauen und Installation, Kopplung, ersten Auftrag, Neustart und Deinstallation am installierten Produkt prüfen. Für die Kopplung ein eigenes Staging-Testkonto verwenden. Der Start der installierten App am Ende der interaktiven Installation ist gewünscht, im Benutzerkontext und ohne erhöhte Rechte. Stille Installation bleibt fensterlos. Bevorzugt die WiX-Abschlussseite zum Start verwenden, die Dokumentation an den tatsächlichen Ablauf angleichen. Eine abgebrochene Installation mit Code 1602 bleibt ein offener Test. Die öffentliche Windows-Freigabe wartet auf Herausgebersignatur, Zeitstempel und native Abnahme. |
| 2 · Fähigkeiten und Lastschutz | Python und FFmpeg kommen mit dem MSI. Auf dem vorhandenen 4-GiB-Rechner jetzt den kompletten CPU-Auftrag einschließlich Ergebnisannahme und Tokenbuchung testen. Für die derzeitigen GPU-Profile gelten die Grenzen in `device_resources.START_VRAM` sowie die Laufzeitprüfungen. Auf geeigneter Hardware Text, Bild und Video jeweils mit einem echten Auftrag abnehmen. Ein kleineres qualifiziertes Modell für schwächere GPUs ist ein eigener möglicher Ausbau. Die 4-GiB-Karte erhält bis zu dessen Qualifikation weiterhin CPU-Arbeit. |
| 2, 3 · Ollama | Ja zur automatischen Einrichtung einer kompatiblen Version. Eine vom Client verwaltete Installation darf er aktualisieren. Eine vorhandene kompatible Instanz wiederverwenden. Bei einer inkompatiblen fremden Installation die VastGrasp-Laufzeit getrennt betreiben und ihre Adresse gezielt an den Worker übergeben. Fremde Modelle und laufende Aufgaben erhalten. Digest, freier Speicher und erfolgreicher lokaler Probelauf entscheiden, wann der Worker das Profil meldet. |
| 3 · Schnittstelle für Textmodelle | Im derzeitigen Server liefert `GET /v1/device/text-models` nur `models` mit Digestlisten je Rolle. Für die **Plattformseite (Codex)** ist ein zusätzliches Feld `downloads` als Objekt mit Digest als Schlüssel und `{"ollama_name":"<registry-name:tag>"}` als Wert vorgesehen. Nur Einträge für die diesem Gerät freigegebenen Digests ausgeben. **Clientseite (Claude)** kann das mit einer Testantwort implementieren. Ein fehlendes Feld lässt die heutige Erkennung installierter Modelle weiterlaufen. Nach dem Pull den lokalen Digest mit der Freigabe vergleichen. Das Zusatzfeld steht in Produktion noch aus. |
| 4 · ComfyUI, Bild und Video | Claude übernimmt die automatische, hardwaregerechte Windows-Einrichtung einschließlich geeigneter GPU-Laufzeit, ComfyUI und **aller** Gewichte des jeweiligen Graphen. Die Dateiliste steht in `compute_graphs.py`, die Modell- und Knotenerkennung in `compute_profiles.py`. Der vorhandene ComfyUI-Pin steht in `comfy/Dockerfile` (`95dbea1fc9b78aca8143144779e3a3e1754e9313`). Für FLUX die drei Dateien des 4B-Graphen verwenden, für LTX die fünf Dateien des 2.5-Graphen. Vor Auslieferung Quellen, feste Revision, Dateigröße, SHA-256 und zulässige Distribution je Artefakt festhalten. Modellzugang ohne geteiltes Geheimnis im MSI lösen. Dienste nur lokal erreichbar starten. Unterbrochene Downloads fortsetzen, vorhandene passende Dateien wiederverwenden und erst nach einem erfolgreichen Probeauftrag das Profil anbieten. Solange die Voraussetzungen für ein Profil fehlen, die bereits einsatzfähigen Profile weiter bedienen. |
| 5, 6 · Hintergrund und Rückkehr | Ja zum Autostart nach erfolgreicher Kopplung als normaler Windows-Benutzer. Tab schließen darf den Worker nicht beenden. Pause soll einen Neustart überdauern. „Beenden“, Autostart ausschalten und Gerät trennen müssen erreichbar bleiben. Für die Rückkehr ist **`/#my-devices` am Ursprung der gekoppelten Umgebung** das vereinbarte Ziel. Im untersuchten Webstand öffnet nur der Knopf `#my-devices` die Ansicht. Den direkten Einstieg übernimmt Codex auf der Web-Seite. Bis er verfügbar ist, die bisher funktionierende Rückkehr zur Startseite beibehalten. |
| 9–11 · Andere Systeme und Testbarkeit | Dieser Arbeitsauftrag betrifft den Windows-Installer. Gemeinsame Änderungen auf Linux und macOS mitprüfen. Den lokalen Ollama-Testserver auf einem freien Port starten und seine Adresse in den Testclient injizieren, damit ein laufendes Ollama weiterarbeiten kann. Fehler beim Koppeln, fehlende Modellfreigabe und vorübergehenden Ressourcenmangel im Gerätefenster unterscheidbar anzeigen. |

**Für die Rückmeldung** bitte den nächsten Commit und die Ergebnisse hier ergänzen, getrennt nach echtem Windows, Testdiensten und noch fehlendem Nachweis. Die Implementierung von Hintergrundbetrieb, Installer, Modelleinrichtung und isolierten Tests kann sofort beginnen. Für die Endabnahme offen bleiben insbesondere die bestätigte Installation, passende GPU-Hardware, die Produktionssignatur und die noch ausstehenden Plattformergänzungen.

## Ablauf für den Nutzer ab 1.4.1

1. MSI doppelklicken und die Windows-Sicherheitsabfrage bestätigen.
2. Das MSI startet die App selbst. Der Standardbrowser öffnet das Gerätefenster und die Kopplungsseite.
3. Auf vastgrasp.com anmelden und die Kopplung bestätigen. Der Browser landet danach auf der Webseite.
4. Alles Weitere läuft ohne Eingriff: Die App prüft die Hardware, richtet ein, was dazu passt, und nimmt Aufträge an.

Die Kopplung bleibt in der Windows-Anmeldeinformationsverwaltung gespeichert. Bei späteren Starts entfällt Schritt 3.

## Was die Einrichtung je nach Hardware tut

Die Schwellen kommen aus `device_resources.START_VRAM`, also aus denselben Werten, mit denen der Lastschutz Aufträge zulässt.

| Hardware | Einrichtung | Profile |
|---|---|---|
| keine NVIDIA-Karte oder weniger als 8 GiB Grafikspeicher | kein Download | `cpu_scene_v1` |
| NVIDIA-Karte ab 8 GiB | Ollama installieren, falls es fehlt, dann `qwen2.5:7b` laden (rund 5 GB) | `cpu_scene_v1`, `ollama_text_v1` |

- Der Modelldownload läuft über die vorhandene Vorprüfung (`device_models.preflight`): 8 GiB freier RAM, freie GPU-Reserve, 8 GiB freier Platz. Reicht eine Reserve gerade nicht, versucht die Einrichtung es alle fünf Minuten erneut.
- Ollama kommt als Hersteller-Installer von `https://ollama.com/download/OllamaSetup.exe`. Er läuft nur, wenn die Authenticode-Signatur gültig ist und auf „Ollama Inc." lautet. Die Installation ist pro Benutzer, ohne Administrator-Abfrage.
- Den Stand zeigt die Zeile unter dem Verbindungsstatus im Gerätefenster.
- Auf dem Testrechner (4 GiB) lautet sie: „Grafikkarte mit 4 GiB: Dieser Rechner rendert CPU-Szenen. Textmodelle brauchen 8 GiB Grafikspeicher, es wird nichts heruntergeladen."

## Änderungen

### Commit 1: Korrekturen

- **CPU-Encoder startet nicht (`windows_cpu.py`).** `flags=0x211C` setzte `JOB_OBJECT_LIMIT_JOB_TIME` (0x4), gefüllt wird aber `process_time`. Windows 11 (26100) lehnte das mit `WinError 87` ab. Jetzt `0x211A` (`PROCESS_TIME`).
- **Kopplungsseite ohne Ausgang (`device_link.py`).** Der lokale Callback antwortet bei Erfolg mit `303` auf die Webseite der Umgebung statt mit der Textzeile „Zurueck zur VastGrasp-App.". Gilt für alle Plattformen.
- **Upgrade löscht die Python-Laufzeit (`packaging/windows/build.py`).** `wixl` schreibt keine Dateiversionen, Windows Installer übersprang deshalb beim Upgrade 62 Komponenten. Das MSI setzt jetzt `REINSTALLMODE=amus`.

### Commit 2: Automatische Einrichtung

- **`device_setup.py` (neu).** Liest den Grafikspeicher über NVML, leitet daraus die Profile ab, installiert bei Bedarf Ollama und lädt das Textmodell.
- **`browser_desktop.py`.** Startet die Einrichtung neben der Kopplung und zeigt ihren Stand im Gerätefenster.
- **`packaging/windows/build.py`.** Version 1.4.1. Das MSI startet den Client nach einer Installation mit Oberfläche (`NOT Installed AND UILevel > 2`). Stille Installationen mit `/qn` starten nichts, damit `tests/windows-installer.ps1` unverändert läuft.
- **`device_resources.py`.** NVML lädt unter Windows `nvml.dll`. `allowed()` nutzt unter Windows und macOS die CPU-Grenzen für Auslastung statt der Linux-Druckwerte.
- **`device_supervisor.py`.** Das Windows-Gerätefenster bietet neben CPU-Szenen auch `ollama_text_v1` und `ollama_text_v2` an, wenn Modell und Reserven vorhanden sind. Bild- und Videoprofile bleiben beim Linux-Supervisor. `listener_pid` liefert außerhalb von Linux `False`.
- **`device_models.py`.** Die Speicherprüfung für den Modellordner funktioniert unter Windows (vorher `pwd`, `dir_fd`, `fstatvfs`).
- **`packaging/payload.py`.** `device_setup.py` gehört zum Paket.

## Testergebnisse für 1.4.1

Geprüft am Inhalt des MSI, entpackt mit `msiexec /a`. Eine echte Installation von 1.4.1 fand nicht statt, siehe „Offen".

| Test | Ergebnis |
|---|---|
| `device.py --check` | `cpu_scene_v1` erkannt |
| `tests/test_windows_cpu.py` | 8 von 8 bestanden |
| `tests/native_acceptance.py` (echter CPU-Szenenauftrag gegen lokale Test-API) | bestanden |
| `tests/native_pairing.py` | bestanden |
| `tests/test_native_desktop.py` | 3 von 3 bestanden |
| `tests/test_setup.py` (neu) | 8 von 8 unter Windows; unter Linux 6 bestanden, 2 Windows-Tests übersprungen |
| NVML unter Windows | GTX 1050 Ti mit 4,00 GiB gelesen, `allowed()` meldet „VRAM-Reserve" |
| Ollama-Installer laden und Signatur prüfen | 1934 MiB geladen, Signatur „Ollama Inc." als gültig erkannt; `notepad.exe` und eine unsignierte Datei werden abgelehnt. Der Installer wurde nicht ausgeführt |
| Gerätefenster in Chrome (headless) | Titel, „Verbunden", „Bereit · cpu_scene_v1" und die Hardwarezeile werden angezeigt; ohne Startschlüssel zeigt die Seite „nicht erreichbar"; Pause, Fortsetzen und Beenden wirken |
| Kopplungs-Callback in Chrome (headless) | falscher `state` ergibt 400; gültiger Aufruf landet auf vastgrasp.com (Seitentitel „Kurschat · Vastgrasp"), der Code wird genau einmal eingelöst |
| Linux-Tests in WSL | `test_compute`, `test_cpu_scene`, `test_native_desktop` bestanden; `test_desktop` bis auf 2 Gtk-Tests, die in WSL schon vorher nicht liefen |

Die Browser-Tests liefen mit Chrome 135 im Headless-Modus und einer simulierten Gerätesitzung, nicht mit dem Browser-Plugin und nicht mit einer echten Anmeldung.

## Offen

1. **1.4.1 wirklich installieren.** Die Windows-Sicherheitsabfrage wurde auf dem Testrechner nicht bestätigt (msiexec-Code 1602), installiert ist dort weiter 1.4.0 ohne die Korrekturen. Damit ungeprüft: der automatische Start nach der Installation und das Upgrade 1.4.0 → 1.4.1 mit `REINSTALLMODE=amus`.
2. **Textpfad auf passender Hardware prüfen.** Kein Testrechner hatte 8 GiB Grafikspeicher. Ungeprüft sind dort: die stille Ollama-Installation, der Modelldownload, die Zulassung durch den Lastschutz unter Windows und die Zuordnung des Ollama-Prozesses zur GPU. Unter Windows greift nur der Ein-Karten-Rückfall in `service_pid`; bei mehreren Karten gelten die Grenzen für alle Karten.
3. **`ollama_text_v2` wird nicht automatisch eingerichtet.** Die Plattform nennt nur freigegebene Digests, keine Modellnamen. Die App kann daraus nicht ableiten, welches Modell sie laden soll. Dafür müsste `/v1/device/text-models` Namen oder Bezugsquellen liefern.
4. **Bild- und Videoprofile (ComfyUI) werden nicht automatisch eingerichtet** und im Windows-Gerätefenster nicht angeboten.
5. **Die App läuft nur, solange das Gerätefenster offen ist.** `browser_desktop.py` beendet sich nach 300 Sekunden ohne Abfrage aus dem Browser-Tab. Es gibt keinen Autostart bei der Windows-Anmeldung.
6. **Weiterleitungsziel festlegen.** Die Kopplung führt auf die Startseite. Die Adresse von „Meine Geräte" steht nicht im Repository.
7. **Echte Kopplung mit 1.4.1 durchspielen**, inklusive Auftrag von der Plattform.
8. **Mit WiX 3 bauen.** `REINSTALLMODE` in der Property-Tabelle und die neue Custom Action können dort ICE-Warnungen auslösen. Die README auf `main` nennt „keine ausführbaren MSI-Custom-Actions" als Eigenschaft des MSI; der automatische Start ist eine.
9. **macOS und Linux.** `device_setup.py` installiert Ollama nur unter Windows. Unter macOS gibt es keinen NVML-Sensor, dort bleibt es bei CPU-Szenen. Das Linux-Gerätefenster behält den Download mit ausdrücklicher Bestätigung.
10. **Fehlermeldungen der CLI unterscheiden.** Ungültiger Schlüssel, fehlende Schlüsseldatei und fehlendes Profil enden alle in „Auftrag fehlgeschlagen. Prüfe Gerätefreigabe, lokale Dienste und Profilgrenzen."
11. **Abnahmetest braucht Port 11434.** `tests/native_acceptance.py` scheitert mit `WinError 10013`, wenn ein echtes Ollama läuft.
12. **Signatur und Freigabe.** Das MSI ist unsigniert; `release.ps1` und die Abnahme auf einem frischen Windows stehen aus.

## Was für eine Installation ohne Einschränkungen gebraucht wird

Der Code kann diese Punkte nicht allein lösen. Jeder nennt, was fehlt und welchen offenen Punkt er auflöst.

| Gebraucht | Von wem | Wofür |
|---|---|---|
| Herausgeberzertifikat für die Codesignatur (für `release.ps1`) | Projektinhaber | Ohne Signatur zeigt Windows SmartScreen „Unbekannter Herausgeber" und verlangt zusätzliche Klicks. Das ist die einzige Bestätigung, die über die normale Installationsabfrage hinausgeht. Punkt 12 |
| Einmal die Windows-Sicherheitsabfrage auf dem Testrechner bestätigen | Nutzer am Testrechner | Echte Installation von 1.4.1, automatischer Start, Upgrade 1.4.0 → 1.4.1. Punkt 1 |
| Testrechner oder Cloud-Maschine mit Windows und NVIDIA-Karte ab 8 GiB (für Bild ab 10 GiB, für Video ab 22,25 GiB) | Projektinhaber | Stille Ollama-Installation, Modelldownload und Textaufträge lassen sich auf 4 GiB nicht ausführen. Punkt 2 |
| Testkonto auf vastgrasp.com (oder Staging) mit Geräterecht | Projektinhaber | Echte Kopplung und ein echter Auftrag von der Plattform. Punkt 7 |
| `/v1/device/text-models` liefert zu jedem freigegebenen Digest den Modellnamen oder die Bezugsquelle | Plattform (Server) | Automatische Einrichtung von `ollama_text_v2`. Punkt 3 |
| Entscheidung: Darf die App ein vorhandenes, zu altes Ollama selbst aktualisieren? | Projektinhaber | `ollama_text_v2` verlangt mindestens Ollama 0.12.6; auf dem Testrechner läuft 0.5.7. Die App installiert Ollama bisher nur, wenn es fehlt |
| Für ComfyUI: feste Version, Bezugsquelle, Modellliste mit Adressen und Prüfsummen, Lizenzfreigabe der Modelle (FLUX, LTX) und, falls nötig, ein Zugangstoken | Projektinhaber | Automatische Einrichtung von `flux_image_v1` und `ltx_video_v1` unter Windows. Punkt 4 |
| Entscheidung: Soll die App bei der Windows-Anmeldung starten und ohne offenen Browser-Tab weiterlaufen (Tray oder Hintergrunddienst)? | Projektinhaber | Ohne das nimmt das Gerät nur Aufträge an, solange der Tab offen ist. Punkt 5 |
| Adresse der Seite „Meine Geräte" | Projektinhaber | Ziel der Weiterleitung nach der Kopplung. Punkt 6 |
| Entscheidung: Bleibt der automatische Start als MSI-Custom-Action erlaubt? | Projektinhaber | Die README auf `main` schließt ausführbare Custom Actions aus. Ohne sie muss der Nutzer die App nach der Installation selbst starten. Punkt 8 |
| Windows-Rechner oder CI mit WiX 3 und ein frisches Windows (VM) für die Abnahme | Projektinhaber | Freigabe-Build statt `wixl`-Testbuild, Abnahme ohne Altlasten. Punkte 8 und 12 |

Ohne diese Punkte gilt: Auf Rechnern ohne passende Grafikkarte ist der Ablauf vollständig (nur CPU-Szenen, kein Download). Ab 8 GiB ist der Textpfad programmiert, aber nicht an echter Hardware geprüft. Bild und Video werden unter Windows nicht eingerichtet.

## Ports und Sicherheit

Stand aus dem Code gelesen. Ein Portscan von einem zweiten Rechner und eine vollständige Sicherheitsprüfung fanden nicht statt.

- **Keine von außen erreichbaren Ports.** Die App holt Aufträge über ausgehende HTTPS-Verbindungen bei der Plattform ab. Das MSI legt keine Firewall-Regel an.
- **Gerätefenster (`browser_desktop.py`).** Zufälliger Port an `127.0.0.1`, solange die App läuft. `/control` verlangt den passenden `Host`- und `Origin`-Kopf und einen Schlüssel, der bei jedem Start neu erzeugt wird.
- **Kopplung (`device_link.py`).** Zufälliger Port an `127.0.0.1` nur während der Anmeldung. Angenommen wird ein Aufruf mit passendem `state`; der Code wird einmal eingelöst.
- **Ollama.** Lauscht in der Standardeinstellung auf `127.0.0.1:11434` ohne Anmeldung. Jedes lokale Programm kann es benutzen. Die App ändert diese Einstellung nicht.
- **Aufträge von der Plattform.** Die App prüft Profile und Größen (`compute_profiles.py`) und startet CPU-Szenen in einem Job-Objekt mit Zeit-, Speicher- und Prozessgrenzen (`windows_cpu.py`). Dieser Teil ist nicht eigens auf Sicherheit geprüft.

## MSI lokal nachbauen (WSL)

```sh
sudo apt install msitools wixl
curl -fsSLO https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip
curl -fsSLO https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip
python3 packaging/windows/build.py python-3.14.10-embed-amd64.zip VastGrasp-x64-test.msi
```

Installation wie beim Nutzer: `msiexec /i VastGrasp-x64-test.msi /qb`. Ohne Installation prüfen: `msiexec /a VastGrasp-x64-test.msi /qn TARGETDIR=C:\Pfad\entpackt`, dann die Tests aus `packaging/windows/README.md` mit `runtime\python.exe -I` aus dem entpackten Ordner starten.
