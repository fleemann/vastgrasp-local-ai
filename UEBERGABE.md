# Übergabe: Windows-Installer (Branch `native-desktop-cpu`)

Stand: 05.12.2026. Getestet auf Windows 11 Home, Build 26100, x64, 12 logische CPUs, ohne NVIDIA-Modelle.
Das MSI wurde unter WSL (Ubuntu 24.04) mit `wixl` 0.103 gebaut, nicht mit WiX 3.

## Behoben

### 1. CPU-Encoder startet unter Windows 11 nicht (`windows_cpu.py`)

- **Symptom:** `--check` meldet keine Profile, jeder Encoder-Start endet mit `OSError: [WinError 87] Falscher Parameter`.
- **Ursache:** Die Job-Limits setzten `flags=0x211C`. Das Bit `0x4` ist `JOB_OBJECT_LIMIT_JOB_TIME`, gefüllt wird aber nur `process_time`. Windows 11 (26100) lehnt ein Job-Zeitlimit von 0 ab.
- **Korrektur:** `flags=0x211A` (`0x2` = `JOB_OBJECT_LIMIT_PROCESS_TIME`), wie im Kommentar darüber beschrieben.
- **Test angepasst:** `tests/test_windows_cpu.py` prüft jetzt `flags & 0x211e == 0x211a`, also auch, dass das Job-Zeitlimit nicht gesetzt ist.

### 2. Kopplungsseite endet in einer Sackgasse (`device_link.py`)

- **Symptom:** Nach der Anmeldung zeigt der Browser nur die Textzeile „Zurueck zur VastGrasp-App." auf `127.0.0.1`. Unter Windows und macOS ist die App selbst ein Browser-Tab, die Zeile führt also nirgends hin.
- **Korrektur:** Der lokale Callback antwortet bei Erfolg mit `303 See Other` und leitet auf die Webseite der jeweiligen Umgebung weiter (`https://vastgrasp.com/` bzw. die Staging-Adresse). `Referrer-Policy: no-referrer` bleibt gesetzt, der Einmalcode wird nicht mitgeschickt.
- **Gilt für alle Plattformen**, auch für das Linux-Gerätefenster.
- **Test angepasst:** `tests/test_desktop.py` erwartet 303 und prüft das `Location`-Ziel.

### 3. Upgrade über eine ältere Version löscht die Python-Laufzeit (`packaging/windows/build.py`)

- **Symptom:** Upgrade von 1.1.0 auf 1.4.0 meldet Erfolg, danach fehlen `python.exe`, `pythonw.exe`, `python314.dll` und die `.pyd`-Dateien. Im MSI-Protokoll steht 62-mal „Disallowing installation of component … since the same component with higher versioned keyfile exists".
- **Ursache:** `wixl` schreibt keine Dateiversionen in die File-Tabelle. Windows Installer hält die vorhandenen Dateien deshalb für neuer, überspringt sie und entfernt sie anschließend mit der alten Version.
- **Korrektur:** Das MSI setzt `REINSTALLMODE=amus`, damit bei jedem Upgrade alle Dateien neu geschrieben werden.
- **Noch nicht auf einem echten Upgrade geprüft**, siehe „Offen".

## Testergebnisse mit den Korrekturen

Geprüft wurde der Inhalt des korrigierten MSI, entpackt mit `msiexec /a` (ohne Installation unter „Programme").

| Test | Ergebnis |
|---|---|
| `device.py --check` | `cpu_scene_v1` erkannt |
| `tests/test_windows_cpu.py` | 8 von 8 bestanden |
| `tests/native_acceptance.py` (echter CPU-Szenenauftrag gegen lokale Test-API) | bestanden |
| `tests/native_pairing.py` | bestanden |
| `tests/test_native_desktop.py` | 3 von 3 bestanden |
| `tests/test_desktop.py` unter Linux (WSL) | 12 bestanden, 1 übersprungen, 2 Fehler wegen fehlendem Gtk in WSL (vorher schon so) |
| `tests/test_compute.py`, `tests/test_cpu_scene.py` unter Linux (WSL) | bestanden |

Vor den Korrekturen: `test_windows_cpu.py` 1 von 8, `native_acceptance.py` scheitert am Encoder-Probe.

## Offen

1. **Upgrade-Korrektur prüfen.** 1.1.0 installieren, dann das neue 1.4.0-MSI darüber installieren und kontrollieren, dass `runtime\python.exe` vorhanden ist. Der Testlauf scheiterte an der nicht bestätigten Administrator-Abfrage.
2. **Mit WiX 3 bauen und prüfen.** Alle Tests liefen mit einem `wixl`-Build. Der Windows-Runner nutzt laut `packaging/windows/README.md` `candle.exe`/`light.exe`. Dort kann `REINSTALLMODE` in der Property-Tabelle eine ICE-Warnung auslösen.
3. **Weiterleitungsziel festlegen.** Die Kopplungsseite leitet auf die Startseite weiter. Besser wäre die Seite „Meine Geräte"; deren Adresse steht nicht im Repository.
4. **Echte Kopplung mit dem korrigierten Build wiederholen.** Die Weiterleitung ist nur über die Tests geprüft, nicht mit einer echten Anmeldung auf vastgrasp.com.
5. **`--check-text-model` und `--install-text-model` unter Windows prüfen.** In 1.4.0 antwortet die Prüfung mit „Der Modelldownload benötigt 8 GiB verfügbaren RAM" (frei waren 7,2 GiB). `device_models.model_space()` importiert weiterhin `pwd` und nutzt `os.O_DIRECTORY`, `dir_fd` und `os.fstatvfs`, die es unter Windows nicht gibt. Mit genug freiem RAM dürfte die Speicherprüfung dort scheitern. Nicht getestet.
6. **Fehlermeldungen unterscheiden.** Ungültiger Schlüssel, fehlende Schlüsseldatei und fehlendes Profil enden alle in „Auftrag fehlgeschlagen. Prüfe Gerätefreigabe, lokale Dienste und Profilgrenzen."
7. **Abnahmetest braucht Port 11434.** `tests/native_acceptance.py` startet ein Test-Ollama auf 11434 und scheitert mit `WinError 10013`, wenn ein echtes Ollama läuft. Für den Lauf wurde Ollama kurz beendet.
8. **Text- und Medienprofile sind ungetestet.** Auf dem Testrechner ist kein Ollama-Modell installiert (Ollama 0.5.7, `ollama_text_v2` verlangt 0.12.6), ComfyUI läuft nicht.
9. **Signatur und Freigabe.** Das MSI ist unsigniert; `release.ps1` und die Abnahme auf einem frischen Windows stehen aus.
10. **Deinstallation** wurde nur als Zwischenschritt ausgeführt, nicht auf Rückstände geprüft.

## MSI lokal nachbauen (WSL)

```sh
sudo apt install msitools wixl
curl -fsSLO https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip
curl -fsSLO https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip
python3 packaging/windows/build.py python-3.14.10-embed-amd64.zip VastGrasp-x64-test.msi
```

Tests gegen eine Installation oder einen mit `msiexec /a` entpackten Ordner stehen in `packaging/windows/README.md`. Sie laufen mit der mitgelieferten `runtime\python.exe`; `ffprobe.exe` stammt aus demselben FFmpeg-Archiv.
