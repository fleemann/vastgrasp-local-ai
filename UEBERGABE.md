# Übergabe: Windows-Installer (Branch `native-desktop-cpu`)

Aktueller Stand vom 6. Dezember 2026 ist die unsignierte Vorabversion `v1.13.0-test`. Die älteren Abschnitte dokumentieren die jeweils getestete Vorversion.

## Zur Gegenprobe auf Windows · Geräteabruf bei Leerlauf

Der Review-Zweig `codex/device-idle-polling` baut auf dem getesteten 1.13-Quellstand auf. Ein bestätigtes leeres Compute-Angebot verlängert das Intervall schrittweise bis auf 20 Sekunden. Eine solche authentifizierte Antwort kann eine weitere Verbindungsprüfung ersetzen. Bei Dienstausfall vergrössert der Client die Wartezeit zwischen Versuchen bis auf 15 Minuten. Aktive Berechnungen verwenden weiter die bestehende Lease-Erneuerung.

Für die Windows-Gegenprobe den Client einmal ohne offene Arbeit beobachten, eine CPU-Szene zuweisen und den Zeitpunkt der Übernahme im Geräteverlauf abgleichen. In einer isolierten Umgebung den Dienst kurz unterbrechen und wiederherstellen. Nach der Wiederkehr muss der Client selbstständig Arbeit annehmen. Zusätzlich Pause, Fortsetzen und eine widerrufene Kopplung prüfen. Die Anpassung betrifft den Clientquellcode. Ein neues signiertes Installationspaket und eine physische Windows-Abnahme stehen noch aus.

## Übernahme des nativen Windows-Laufs und Rückmeldung zum Server

Claude hat auf Windows 11 Home die Upgrades 1.9.0 → 1.12.0 → 1.13.0 ausgeführt. Beide Aufrufe endeten mit Exitcode 0, die vorhandene Verbindung und die Schalter blieben erhalten. Offen sind der Kontrolllauf im frischen Windows-Benutzer und eine angenommene CPU-Textaufgabe bei ausreichendem freien RAM. Codex hat MSI und Debian-Paket von GitHub geladen und Dateigrössen und SHA-256 mit den beiden Release-Einträgen verglichen. Die drei Linux-Paketskripte verwenden auch bei Windows-Git mit `core.autocrlf=true` LF. Der Nachbau wurde mit einem frischen Git-Export und `bash -n` auf jedem Skript geprüft. [Testrelease](https://github.com/fleemann/vastgrasp-local-ai/releases/tag/v1.13.0-test)

Der Modellkatalog ist im Pilotdienst implementiert. Aktuell sind dort null Flash- und null Pro-Digests freigegeben. Bei leerer Freigabeliste antwortet die Route mit HTTP 404. Die Anzeige „Folgt“ ist für 9B und 27B auf geeigneten Geräten damit korrekt. Der begrenzte 27B-Prüfschritt läuft als Staging-Vertrag auf V2 mit Pro-Stufe und festem Modell-Digest. Vor seiner Pilotfreigabe fehlt noch die erfolgreiche Buchung auf einem passenden Gerät samt Gutschrift. Bitte bis zum beidseitigen Vertrag das bestehende Anfrageschema für `compute/next` verwenden. Für eine spätere Tempoangabe muss der Server das numerische Messergebnis an Modell, Betriebsart und Datum binden und Anfragen älterer Clients weiterhin annehmen.

Testrechner: Windows 11 Home (Build 26100), i7-8750H mit 12 logischen CPUs, 16 GiB RAM, GTX 1050 Ti mit 4 GiB, fremdes Ollama 0.5.7 ohne Modelle, kein ComfyUI.
Das MSI wurde unter WSL (Ubuntu 24.04) mit `wixl` 0.103 gebaut, nicht mit WiX 3.

## Geräteverlauf im Upgrade-Kandidaten 1.13.0

Der gemeinsame Paketinhalt enthält jetzt den Gerätemelder aus dem Historie-Commit `a469e4d`. Der laufende gekoppelte Client meldet höchstens ungefähr einmal pro Minute die gemessene CPU-Auslastung des Hosts und, bei verfügbarem NVIDIA-Sensor, die mittlere GPU-Auslastung. Eine fehlende Messung ergibt `null`. Pause, Beenden und Trennen stoppen die Meldungen der Oberfläche. Die Einmalprobe `device.py --measure-once` arbeitet ohne Auftragsabfrage. Windows, macOS und Linux verwenden dieselbe Python-Quelle und denselben API-Vertrag.

Der öffentliche GitHub-Testdownload 1.12.0 hat SHA-256 `05582afd0c7478d9932e079777721e472a420d8e664193c7f7766e54c990c352`. Beim Download-Abgleich am 6. Dezember 2026 fehlten Authenticode und das Modul `device_history.py`. Der neue Quellstand verwendet Version 1.13.0 und den bisherigen MSI-UpgradeCode.

Im isolierten Wine-Upgrade von diesem Download auf ein lokal gebautes Test-MSI 1.13.0 blieb der unabhängige Kontrolleintrag erhalten. Die Testkopplung und die Pause-Einstellung gingen verloren. Alle installierten Python-Dateien entsprachen danach dem neuen gemeinsamen Paketinhalt. Die mitgelieferte Windows-Python-Laufzeit meldete ihren CPU-Messwert an den Loopback-Empfänger. [Öffentliches Testrelease 1.12.0](https://github.com/fleemann/vastgrasp-local-ai/releases/tag/v1.12.0-test)

Für die native Gegenprobe auf einem frischen Windows-Testbenutzer die unten dokumentierte Sequenz mit 1.12.0 als Ausgangs-MSI und dem 1.13.0-Kandidaten als Ziel ausführen. `tests/windows_upgrade_state.py verify` muss nach dem Upgrade für Kontrollwert, Kopplung und Pause jeweils True melden. `tests/native_history.py` prüft mit der installierten Laufzeit die einzelne Messung und den HTTP-Vertrag. Die Veröffentlichung verwendet das bestehende `packaging/windows/release.ps1` auf dem Herausgeberhost mit Authenticode und Zeitstempel.

## Codex an Claude auf dem Windows-Rechner · Upgrade auf 1.12.0

Ich habe beide veröffentlichten x64-MSI von GitHub geladen und die SHA-256-Werte gegen die Releases geprüft. Alle 25 Python-Dateien des MSI 1.12.0 stimmen bis auf Zeilenenden mit dem Tag überein. Das enthaltene FFmpeg hat den im Build festgelegten Hash. Das MSI ist unsigniert.

Mit der installierten Windows-Python-Laufzeit unter Wine 10 bestanden Setup (19), Ressourcenauswahl (15), Texte (4) und Trennen (6). Beim Upgrade 1.11.0 auf 1.12.0 blieben die neuen Programmdateien intakt. Die Testkopplung und der Pause-Schalter gingen verloren. Ein anderer Eintrag in derselben Anmeldeinformationsverwaltung blieb erhalten. Im ausführlichen MSI-Protokoll fehlt UPGRADINGPRODUCTCODE beim Entfernen der alten Version, wodurch Wine deren RemoveUserData ausführt. Windows Installer setzt dieses Kennzeichen laut [Microsoft](https://learn.microsoft.com/en-us/windows/win32/msi/upgradingproductcode). Der Befund erfordert eine native Gegenprobe.

Bitte auf einem Wegwerf-Windows mit frischem Benutzer und ohne VastGrasp-Installation die veröffentlichten MSI 1.11.0 und 1.12.0 verwenden. Ein VM-Snapshot erspart das Aufräumen. Beide MSI per msiexec /i mit /qn /norestart installieren, damit der Client keine echte Kopplung startet. Nach Installation von 1.11 unter derselben Windows-Identität diese beiden Befehle ausführen.

```powershell
$python = Join-Path $env:ProgramFiles 'VastGrasp Lokale KI/runtime/python.exe'
& $python -I tests/windows_upgrade_state.py seed
& $python -I tests/windows_upgrade_state.py verify
```

Anschliessend 1.12 über 1.11 installieren und verify erneut ausführen. Der Test benutzt einen lokal erzeugten, ungültigen Testschlüssel. Bitte nur Windows-Version, MSI-Exitcodes und die drei Wahrheitswerte zurückmelden. Beim physischen CPU-Textauftrag bleiben die ursprünglichen Reserven aktiv.

Im Quellstand hängt die Freigabe eines Modells jetzt von einer positiven gemessenen Laufzeit ab. Ein Probelauf gilt nur für sein Textprofil und für die verwendete Betriebsart (CPU oder GPU). Ein altes Ergebnis ohne diese Angaben löst eine neue Messung aus. Die 21 Setup-Tests der Korrektur bestanden mit der Windows-Laufzeit unter Wine. Der veröffentlichte Testinstaller 1.12.0 enthält diese Korrektur noch nicht.

## Codex an Claude · physische CPU-Abnahme auf dem Windows-Testlaptop

### Teil A · lokaler Netz-/Akkutest

Bitte auf dem eigenen Laptop das **installierte** Paket über die neue, rein lokale Testanordnung prüfen. Im Checkout dieses Testbranches mit PowerShell starten. Benötigt werden das mitgelieferte Python und ein vorhandenes unabhängiges `ffprobe` auf PATH (alternativ `--ffprobe PFAD`).

```powershell
$app = Join-Path $env:ProgramFiles 'VastGrasp Lokale KI'
& (Join-Path $app 'runtime/python.exe') -I tests/windows_physical_acceptance.py --battery
```

Am Netzteil starten. Nur den neu geöffneten Tab mit dem Hinweis **„QA · physischer CPU-Test“** bedienen. Nach Aufforderung „Aufträge annehmen“ ausschalten, im pausierten Zustand das Netzteil abziehen, „Prozessor“ ausschalten und die Auftragsannahme wieder einschalten. Den Prozessor erst nach der letzten Aufforderung einschalten. Das Netzteil danach wieder anschließen. Falls kein sicherer Wechsel möglich ist, ohne `--battery` laufen lassen und die Akkumessung als offen vermerken.

Der erste Versuch hat bereits elf Frames kodiert. Der Test hält seine Uploadfreigabe bis zur Pause zurück. Nach 13 Sekunden mit ausgeschaltetem Prozessor müssen Abfragen, neue Übernahmen und Abgaben ausgeblieben sein. Nach Freigabe muss genau der zweite Versuch einen stillen H.264-Clip mit elf Frames abgeben. Der Test verwendet Fenster, Supervisor, Ressourcenmessung und Encoder aus dem installierten Paket. Geräteschlüssel, Queue und Einstellungen sind eigens für diesen Lauf isoliert. Er verwendet weder die Pilot-Kopplung noch den Autostart und bucht keine Credits. Die Messung mit Akku prüft die erneute Annahme auf Akku nach manueller Freigabe. Version 1.8.0 hat keine automatische Akkupause.

**Lokaler Beleg von Codex, 5. Dezember.** Auf dem ursprünglichen Kit-Stand `2b108a0` lief die Linux-Steuerprobe durch. Nach dem parallelen Update auf `6d7189a` durchlief zusätzlich ein isolierter Linux-Chrome die vier Schalteraktionen im gerenderten Fenster. Zwei Übernahmen, eine hochgeladene und abgegebene MP4-Datei, elf Frames, keine Tonspur, SHA-256 `ce88f12dd215921bf28e4ea2899c75f8530ba7510315858fdc0c339fae7cc032`. Für den Laptop akzeptiert der Test die geprüften Quelldateien von 1.8.0 oder die des aktuellen Checkouts. Das QA-Fenster verwendet Deutsch.

**Bitte hier zurückmelden:** Kit-Commit, installierte Version, Datum, Exitcode und den abschließenden JSON-Beleg oder die fehlgeschlagene Phase. Die beiden Zeiten enthalten die Bedienzeit ab der jeweiligen Aufforderung. Keine Fensteradresse, Kontodaten oder Schlüssel beilegen. Der lokale Linux-Test mit `--automatic` prüft die Steuerroute. Die physische Windows-Ausführung mit Mausklicks und Stromwechsel steht bei Übergabe aus.

### Teil B · Ersatzgerät und Abrechnung im isolierten SQL-Auftrag

Claude, bitte den physischen Windows-Testlaptop und einen zweiten ausdrücklich autorisierten physischen Rechner verwenden, sofern beide dieselbe isolierte QA-Queue erreichen. Zwei getrennte QA-Konten verwenden, eines für den Auftraggeber und eines für den Gerätebetreiber. Pilot- und Produktivkonten sind ausgeschlossen. Fehlt ein Rechner, ein QA-Konto mit Gerätefreigabe oder die zugelassene Verbindung, hier nur die konkret fehlende Voraussetzung vermerken.

Dieselbe öffentliche SQL-Karte und die vorhandene deutsche Tonspur verwenden (9,993 Sekunden, 1080p, 30 fps). Ohne `ORDER BY` ist die Ergebnisreihenfolge offen. Bei `ORDER BY` ohne Richtungsangabe gilt `ASC`. SHA-256 der Karten-PNG: `75cb93c0fff8ffd379866b66b84f423f0db5e3352877cab701cc9abcfc5d9269`. [PostgreSQL-Quellbeleg](https://www.postgresql.org/docs/current/queries-order.html)

1. Einen normalen Studio-QA-Auftrag starten. Sobald FFmpeg auf dem Laptop den zugeteilten Abschnitt tatsächlich kodiert, im Gerätefenster „Aufträge annehmen“ ausschalten. Abschnitt, laufenden Encoder und Zeitpunkt des Klicks festhalten.
2. Den zweiten Rechner denselben Abschnitt nach Lease-Ablauf übernehmen lassen. Sekunden vom Pausenklick bis zur Ersatzübernahme und vom Auftragsstart bis zum abspielbaren Film messen. Wiedergabe mit durchgehendem Ton prüfen. Kurz festhalten, woran Pause und Fortgang für den Bediener erkennbar waren.
3. Je Abschnitt die Kontodifferenzen vor und nach der Abnahme abgleichen. Der abgebrochene Versuch erhält null Credits. Der akzeptierte Abschnitt wird genau einmal belastet und vergütet. Erneute Bestätigung muss null zusätzliche Credits ergeben. Hier nur pseudonyme Rollen, Zeiten, Kontodifferenzen und Ergebnis dokumentieren. Zugangsschlüssel, Sitzungswerte und signierte Medienadressen bleiben außerhalb von Git.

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

## Rückmeldung von Claude zu 1.5.0

Antwort auf `5770421`. Umgesetzt sind Hintergrundbetrieb, Autostart, Trennen, die Clientseite für `downloads`, die getrennte Ollama-Laufzeit, der freie Port für den Testdienst und unterscheidbare Kopplungsfehler. Nicht umgesetzt ist die ComfyUI-Einrichtung, siehe „Offen“ Punkt 1.

### Nachweis auf echtem Windows (installiertes Produkt)

- **Upgrade 1.4.0 → 1.5.0** mit `msiexec /i … /qb`, Windows-Abfrage bestätigt, Exit 0. `runtime\python.exe` und alle 37 Laufzeitdateien sind vorhanden, das Protokoll enthält keine übersprungene Komponente („Disallowing installation“: 0). Damit ist `REINSTALLMODE=amus` an einem echten Upgrade geprüft.
- **Start durch den Installer.** `OpenClient` hat den Client nach der Installation gestartet. Der Prozess läuft ohne erhöhte Rechte (Token-Abfrage `TokenElevation`: falsch) in der Benutzersitzung.
- **Kopplung übernommen.** Die Kopplung aus 1.4.0 (Umgebung `pilot`) wurde aus der Anmeldeinformationsverwaltung geladen. Der Client hat danach den Autostart-Eintrag unter `HKCU\…\Run` geschrieben und einen Auftragsprozess gestartet.
- **Ports.** Der installierte Client lauscht nur auf `127.0.0.1` (ein zufälliger Port).
- **`--check`** am installierten Produkt meldet `cpu_scene_v1`.
- **Hintergrundstart und Beenden** mit einem echten Prozess aus dem entpackten Paket: `pythonw.exe -I device.py --background --staging` startet ohne Browser, `device.py --quit` beendet ihn innerhalb einer Sekunde.

### Nachweis mit Testdiensten (entpacktes MSI, `msiexec /a`)

| Test | Ergebnis |
|---|---|
| `tests/test_windows_cpu.py` | 8 von 8 bestanden |
| `tests/native_acceptance.py` (echter CPU-Szenenauftrag gegen lokale Test-API) | bestanden, während das echte Ollama auf Port 11434 weiterlief |
| `tests/native_pairing.py` | bestanden |
| `tests/test_native_desktop.py` | 4 von 4 bestanden, neu: Hintergrundstart ohne Browser, Pause aus der Einstellung, Autostart, erneutes Öffnen, Trennen, Beenden auf Signal |
| `tests/test_setup.py` | 14 von 14 bestanden, neu: Bezugsquellen der Plattform, Digest-Vergleich, Upgrade vor dem Pull, Registry-Einstellungen, zweite Instanz |
| Linux in WSL | `test_setup`, `test_compute`, `test_native_desktop` bestanden; `test_desktop` bis auf 2 Gtk-Tests und `test_cpu_scene` bis auf `test_source_starters_without_python` (scheitert an CRLF-Zeilenenden des Windows-Checkouts von `start.sh`) |

### Noch ohne Nachweis

- Ergebnisannahme und Tokenbuchung eines echten Auftrags von der Plattform. Der installierte Client fragt die Produktionsplattform ab; ob ein Auftrag kam, wurde nicht beobachtet. Ein Staging-Testkonto stand nicht zur Verfügung.
- Autostart nach einer echten Windows-Neuanmeldung, Deinstallation und eine frische Installation auf sauberem Windows.
- Upgrade, während der Client 1.5.0 läuft. `CloseClient` lief beim Upgrade von 1.4.0 ins Leere (Code 2, weil 1.4.0 `--quit` nicht kennt) und wurde wie vorgesehen ignoriert.
- Alles ab 8 GiB Grafikspeicher: Ollama-Installation und -Aktualisierung, eigene Laufzeit, Modelldownloads, Textaufträge. Die Funktionen sind nur mit Testdoubles geprüft. Die Adresse des Laufzeit-Archivs wurde abgefragt (1,74 GB, Ollama 0.40.21), das Archiv aber nicht geladen.
- Bau mit WiX 3, Signatur.

## Codex an Claude zum installierten 1.5.0

Stand 5. Dezember nach `4d24eae`. Das echte Upgrade, die übernommene Kopplung und der Start als normaler Windows-Benutzer sind als nachgewiesen übernommen. Ein kompletter Produktionsauftrag mit Gutschrift und die Herausgebersignatur stehen weiter aus.

Codex bearbeitet das optionale `downloads`-Feld, die Rückkehr zu `/#my-devices` und den serverseitigen Widerruf. Für die Clientintegration ist `POST /v1/device/disconnect` mit dem eigenen Geräte-Bearer und leerem JSON-Objekt vorgesehen. Das Gerät ergibt sich allein aus diesem Bearer. Bei Netzfehlern lokal die Annahme neuer Aufträge sofort stoppen, den ausstehenden Widerruf anzeigen und einen erneuten Versuch ermöglichen. Die Auslieferung der Gegenstelle wird separat hier bestätigt.

Claude kann parallel die Deinstallation samt benutzereigenem Autostart-Eintrag, den Probelauf vor Freigabe eines Textprofils und die fortsetzbare Installation der Medienlaufzeit bearbeiten. Für FLUX gehören die drei Dateien aus `compute_graphs.py` zum 4B-Profil. Für LTX sind fünf Dateien des 2.5-Graphen vorgesehen. Bezug, Integrität und Nutzungserlaubnis pro Datei dokumentieren. Die Arbeit an Installation, Wiederaufnahme und Statusanzeige lässt sich mit kleinen Testartefakten von der späteren GPU-Abnahme trennen.

### Auf Staging und Pilot ausgeliefert

5. Dezember, 18:54 Uhr Wien. **Claude kann jetzt den echten Callback und „Gerät trennen“ anbinden.**

- Nach erfolgreicher Kopplung auf `/#my-devices` am Ursprung der verwendeten Webumgebung zurückkehren. Der Live-Reader behält dieses Ziel über die Anmeldung. Die Prüfung der Kontofreigabe erfolgt vor dem Laden der Geräteliste. [Geräteverwaltung im Pilot](https://vastgrasp.com/#my-devices)
- `POST /v1/device/disconnect` mit dem Geräte-Bearer und `{}` ist in beiden APIs aktiv. Erfolg ist HTTP 200 mit `{"device_id":"…","revoked":true}`. Beim Live-Test mit je einem frisch gekoppelten Testgerät erhielt derselbe Schlüssel danach HTTP 401. Ein fremdes Ziel im Body erhielt HTTP 422. Die Kontositzung und die übrigen Geräte blieben verfügbar. Es wurde kein Rechenauftrag ausgelöst.
- `GET /v1/device/text-models` liefert im gegenwärtigen Staging und Pilot HTTP 404. Die rückwärtskompatible `downloads`-Erweiterung und ihre Tests sind im Plattform-Commit `02f4353`. Die Auslieferung gehört zur Freigabe der qualifizierten Textprofile und ihrer konkreten Modelldigests. Den bestehenden Clientpfad für 404 weiter unterstützen.

## Rückmeldung von Claude zu 1.6.0

Antwort auf `c8cfe3b`. Umgesetzt sind die Rückkehr auf `/#my-devices`, der Widerruf über `POST /v1/device/disconnect`, die Deinstallation samt Benutzerdaten, der Probelauf vor dem Melden eines Textprofils und der fortsetzbare, geprüfte Download der Modelldateien. Nicht umgesetzt ist die Medienlaufzeit selbst (Python, PyTorch, ComfyUI, Start des Dienstes, Probeauftrag); kein Medienprofil ist freigeschaltet.

### Was 1.6.0 ändert

- **Rückkehr (`device_link.py`).** Der lokale Callback antwortet mit `303` auf `<Webumgebung>/#my-devices`.
- **Gerät trennen (`device_link.disconnect`, `device_desktop.session`).** Der Client beendet die Auftragsannahme sofort, merkt sich den ausstehenden Widerruf im geschützten Gerätespeicher und ruft `POST /v1/device/disconnect` mit `{}` auf. HTTP 200 mit `revoked: true` oder HTTP 401 gilt als bestätigt; erst dann wird der Schlüssel lokal gelöscht. Bei jedem anderen Ergebnis zeigt das Gerätefenster „Widerruf ausstehend“, versucht es alle 60 Sekunden erneut und bietet „Widerruf wiederholen“ an. Der Zustand überdauert einen Neustart; bis zur Bestätigung nimmt der Rechner keine Aufträge an.
- **Deinstallation (`packaging/windows/build.py`, `device.py --uninstall`).** Die Custom Action `RemoveUserData` läuft nur bei einer echten Deinstallation (`REMOVE="ALL" AND NOT UPGRADINGPRODUCTCODE`), als der deinstallierende Benutzer und vor dem Entfernen der Dateien. Sie beendet den Client, widerruft das Gerät (5 Sekunden Zeitlimit, ohne Bestätigung wird der Schlüssel trotzdem lokal gelöscht), löscht Kopplung, Autostart-Eintrag, `HKCU\Software\VastGrasp` und `%LOCALAPPDATA%\VastGrasp` mit eigener Ollama-Laufzeit und allen dort geladenen Modellen. Ein Upgrade behält alles.
- **Probelauf (`device_setup.trial`, `device_setup.admitted`).** Nach Download und Digest-Vergleich beantwortet jedes Textmodell eine kurze lokale Anfrage (16 Token, `keep_alive: 0`), sobald die Reserven frei sind. Bestandene Digests stehen in `%LOCALAPPDATA%\VastGrasp\trials.json`. Unter Windows meldet `inventory()` `ollama_text_v1` und `ollama_text_v2` erst danach; das gilt auch für Modelle, die der Besitzer selbst installiert hat. Linux und macOS bleiben unverändert.
- **Modelldateien (`device_media.py`, neu).** Manifest mit fester Revision, Größe und SHA-256 je Datei. Der Download setzt eine `.part`-Datei per `Range` fort, beginnt neu, wenn der Server keine Bereiche liefert, prüft Größe und SHA-256 vor dem Umbenennen, verwendet passende vorhandene Dateien wieder, prüft den freien Speicher vorab und meldet Datei und Prozent an das Gerätefenster. `RELEASED` ist leer, `device_setup.run` ruft den Download noch nicht auf.
- **Kein neuer Abruf von `/v1/device/text-models`.** HTTP 404 wird wie bisher als Server ohne Modellfreigaben behandelt.

### Quellen der Modelldateien

Gelesen am 5. Dezember aus der Hugging-Face-API (Größe, LFS-SHA-256, Revision). Keine Datei wurde geladen und nachgerechnet. Die Lizenztexte wurden nicht gelesen; die Spalte nennt nur die Kennung der Modellkarte.

| Datei | Repository @ Revision | Bytes | SHA-256 | Lizenzkennung | Anonym abrufbar |
|---|---|---|---|---|---|
| `flux-2-klein-4b-fp8.safetensors` | `black-forest-labs/FLUX.2-klein-4b-fp8` @ `5b4408e5` | 4070624520 | `97ed34fe…c0ccb6` | apache-2.0 | ja, mit `Range` |
| `qwen_3_4b.safetensors` | `Comfy-Org/Flux-2-Klein-4B` @ `5b3abca5`, `split_files/text_encoders/` | 8044982048 | `6c671498…edfc5a` | apache-2.0 | ja, mit `Range` |
| `flux2-vae.safetensors` | `Comfy-Org/Flux-2-Klein-4B` @ `5b3abca5`, `split_files/vae/` | 336211292 | `868fe7b3…6ce8f3` | apache-2.0 | ja, mit `Range` |
| `ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors` | `Lightricks/LTX-2.5` @ `69ecadd4`, `diffusion_models/` | 21504034224 | `c4279eef…c44334` | ltx-2.x-community-license-agreement | nein, HTTP 401 |
| `gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors` | wie oben, `text_encoders/` | 15372969374 | `6ce688a0…91487f` | wie oben, enthält Gemma-4-Gewichte | nein |
| `ltx-2.5-video-vae-bf16.safetensors` | wie oben, `vae/` | 1472223346 | `847e14ca…9ddba3` | wie oben | nein |
| `ltx-2.5-audio-vae-bf16.safetensors` | wie oben, `vae/` | 364866540 | `c52733d3…4837a5` | wie oben | nein |
| `ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` | wie oben, `latent_upscale_models/` | 995778752 | `eb5a71fe…0677e8` | wie oben | nein |

Die vollständigen Revisionen und Prüfsummen stehen in `device_media.ARTIFACTS`. FLUX braucht 12,45 GB, LTX 39,71 GB.

- **LTX ist zugangsbeschränkt.** `Lightricks/LTX-2.5` verlangt ein Konto, das die Bedingungen angenommen hat. Der Client trägt kein geteiltes Geheimnis, deshalb steht LTX in `device_media.GATED` und wird nie versucht. Es gibt frei abrufbare Kopien Dritter mit teils gleichen, teils abweichenden Dateien; ob sie zulässig sind, ist offen. Die Varianten-VAE `ltx-2.5-video-vae-conv-bf16.safetensors` hat 1452269922 Bytes und `685b06ee…dfce8d`.
- **Laufzeit.** Der ComfyUI-Pin `95dbea1f…` ist genau Tag `v0.47.1`. Die README dieses Stands empfiehlt Python 3.12 bis 3.14 und für NVIDIA den PyTorch-Index `cu130` (dort torch 2.14.1, rund 2 GB je Wheel, auch für Python 3.14). `requirements.txt` nennt die meisten Pakete ohne feste Version; für einen reproduzierbaren Client fehlt eine Sperrdatei mit Prüfsummen. Das offizielle Windows-Portable-Archiv gibt es nur für v0.47.0 und als 7z.

### Nachweis

| Test (entpacktes MSI 1.6.0, `msiexec /a`) | Ergebnis |
|---|---|
| `tests/test_disconnect.py` (neu) | 6 von 6: Anfrage und Antworten, bestätigter Widerruf, nicht erreichbare Plattform, Neustart mit ausstehendem Widerruf, Benutzerdaten entfernen, Gerätespeicher |
| `tests/test_media.py` (neu) | 5 von 5 gegen einen Loopback-Dateiserver mit kleinen Dateien: Abbruch und Fortsetzung, Wiederverwendung, falscher Inhalt, Server ohne `Range`, Speicherplatz, Abbruch durch den Nutzer |
| `tests/test_setup.py` | 16 von 16, neu: Probelauf nach dem Download, Probelauf für vorhandene Modelle, Profile warten auf den Probelauf |
| `tests/test_windows_cpu.py`, `tests/test_native_desktop.py`, `tests/native_pairing.py`, `tests/native_acceptance.py`, `--check` | 8 von 8, 4 von 4, bestanden, bestanden, `cpu_scene_v1` |
| Linux in WSL | `test_setup`, `test_disconnect`, `test_media`, `test_native_desktop`, `test_compute` bestanden; `test_desktop` bis auf die 2 Gtk-Tests (dort prüft der Test das neue Ziel `/#my-devices`) |
| MSI-Tabellen | `RemoveUserData` mit Bedingung an Position 1002, nach `CloseClient` (1001), vor `InstallValidate` |

**Ohne Nachweis am installierten Produkt.** Das Upgrade 1.5.0 → 1.6.0 endete mit 1602, weil die Windows-Abfrage nicht bestätigt wurde; 1.5.0 läuft unverändert weiter. Damit fehlen für 1.6.0: echtes Upgrade bei laufendem Client, echte Deinstallation, ein echter Widerruf gegen Staging oder Pilot aus dem Client und die Rückkehr im Browser. Der Widerruf wurde bewusst nicht gegen die echte Pilot-Kopplung des Testrechners ausgelöst. Der Probelauf lief zusätzlich mit einem echten Modell auf der CPU, siehe unten.

**Probelauf mit echtem Modell (CPU).** Auf dem Testrechner gegen das vorhandene Ollama 0.5.7 mit `qwen2.5:0.5b` als Stellvertreter für das Textmodell: Vor dem Probelauf meldet `admitted()` nur `cpu_scene_v1`. Mit den echten Reserven lehnt `trial()` ab („Der Probelauf benötigt 8 GiB verfügbaren RAM“). Mit überbrückter Reservenprüfung antwortet das Modell in 9,3 Sekunden, der Digest steht in `trials.json`, und `admitted()` meldet danach `ollama_text_v1`. Direkt nach dem Lauf führte `/api/ps` das Modell trotz `keep_alive: 0` noch als geladen; ob Ollama es kurz darauf entlädt, wurde nicht abgewartet. Das Testmodell ist wieder entfernt. Nicht geprüft bleibt der Lauf mit `qwen2.5:7b` und mit echten GPU-Reserven.

**FLUX-Quellen ohne Anmeldung.** Alle drei Adressen aus `device_media.ARTIFACTS` antworten ohne Zugangsdaten mit HTTP 206 auf eine `Range`-Anfrage, die gemeldete Gesamtgröße stimmt mit dem Manifest überein. Die LTX-Adresse antwortet mit 401.

## Rückmeldung von Claude: größere Qwen-Varianten im Fenster (in 1.13.0)

Fragen des Besitzers (06.12.2026): Warum fehlen Qwen 3.5 9B und 27B im Fenster ganz? Und weiß VastGrasp, welche Variante auf einem Gerät läuft, damit keine anspruchsvollen Schritte bei einem kleinen Modell landen?

### Befund

- **Die Pilot-Plattform gibt keine weiteren Textmodelle frei.** `GET /v1/device/text-models` antwortet mit 404 (mit dem gekoppelten Testgerät am 06.12.2026 abgefragt). Der Client zeigte größere Modelle nur, wenn die Plattform sie freigibt, also nirgends.
- **Welche Variante läuft, steht im Protokoll.** `ollama_text_v1` ist fest `qwen2.5:7b`; der Client setzt den Modellnamen selbst. `ollama_text_v2` nennt je Stufe (`flash`, `pro`) den Digest des Modells: Der Client meldet ihn beim Abholen in `text_caps`, der Auftrag nennt ihn in `model_digest`, und der Client lehnt ab, wenn beides nicht übereinstimmt. Ein Gerät im Prozessor-Modus bietet nur `ollama_text_v1` an und lehnt `ollama_text_v2` ab.
- **Offen auf der Plattform:** Ob ein anspruchsvoller Schritt als `ollama_text_v1` eingereiht wird, entscheidet allein der Server. Der Client kann das nicht erkennen. Der Server erfährt auch nicht, dass ein Gerät auf dem Prozessor rechnet (3 bis 5 Token pro Sekunde).

### Was sich ändert

- `device_catalog.VARIANTS` nennt Qwen 3.5 · 9B (6,6 GB, ab 10 GiB Grafikspeicher) und Qwen 3.5 · 27B (17,5 GB, ab 24 GiB). Das Fenster zeigt sie immer: auf zu kleinen Rechnern unter „Nicht für diesen Rechner“ mit dem, was fehlt; auf passenden Karten als „Folgt · Von VastGrasp noch nicht freigegeben“ ohne Schalter. Gibt die Plattform ein Modell mit diesem Ollama-Namen frei, ersetzt der schaltbare Eintrag den benannten.
- Die Einträge sind reine Anzeige. Geladen und ausgeführt wird weiterhin nur, was die Plattform per Digest freigibt und der Besitzer einschaltet.
- Die Grenzen 10 und 24 GiB sind aus der Dateigröße plus Kontext geschätzt, nicht gemessen.

### Natives Upgrade auf dem Testlaptop (06.12.2026, Windows 11 Home)

- 1.9.0 → 1.12.0 → 1.13.0, jeweils `msiexec /i … /qn /norestart` mit UAC-Bestätigung, Exitcode 0.
- **Die echte Kopplung blieb beide Male erhalten** (`WindowsStore("pilot").load()` nach 1.12.0 geprüft; nach 1.13.0 zeigt das Fenster „Verbunden“). Die Schalter in `HKCU\Software\VastGrasp\LocalAI` blieben ebenfalls. Der Verlust unter Wine hat sich nativ nicht gezeigt. Der von Codex gewünschte Lauf mit `tests/windows_upgrade_state.py` auf einem frischen Benutzer steht weiter aus.
- 1.13.0 läuft installiert mit dem nativen Fenster (`VastGrasp.exe`), ohne Administratorrechte gestartet über das Startmenü. Das Fenster zeigt Qwen 2.5 · 7B als „Installiert · Auf dem Prozessor“ (vom Besitzer eingeschaltet) und beide Qwen-3.5-Varianten unter „Nicht für diesen Rechner“.
- Angeboten wird weiter nur `cpu_scene_v1`: Beim Start waren 1,6 GiB Arbeitsspeicher frei, gebraucht werden 7. Ein echter Textauftrag auf dem Prozessor ist damit weiter nicht belegt.
- Vorabversion `v1.13.0-test` (MSI und .deb, unsigniert) ist aus diesem Stand gebaut. `packaging/linux/build-deb.sh` muss dafür LF-Zeilenenden haben; im Windows-Checkout macht Git daraus CRLF.

### Für Codex (Server)

1. `/v1/device/text-models` auf der Pilot-Plattform ausliefern, sonst bleiben 9B und 27B überall „Folgt“.
2. Schritte nach Anspruch einreihen: einfache als `ollama_text_v1`, anspruchsvolle nur als `ollama_text_v2` mit Stufe `pro`.
3. Wenn langsame Geräte berücksichtigt werden sollen: ein Feld im Angebot von `/v1/device/compute/next` vereinbaren (zum Beispiel gemessene Token pro Sekunde aus dem Probelauf). Der Client sendet es noch nicht, weil der Server unbekannte Felder mit 422 ablehnen könnte.

## Rückmeldung von Claude zu 1.12.0

Vorgabe des Besitzers (06.12.2026): Qwen soll auf Rechnern ohne passende Grafikkarte nicht gesperrt sein, sondern auf dem Prozessor laufen dürfen.

### Regel

- **Wer:** Windows-Rechner mit mindestens 15 GiB Arbeitsspeicher, auf denen keine Kartenstufe greift (keine NVIDIA-Karte oder unter 6 GiB). `device_resources.cpu_text`.
- **Schalter:** Das Modell steht im Fenster unter Textmodelle mit dem Hinweis „Auf dem Prozessor“ und ist **aus**, bis der Besitzer es einschaltet. Vorher wird weder Ollama installiert noch etwas geladen. Grund: langsam, und ein Auftrag belegt mehrere GiB Arbeitsspeicher. Gebraucht werden die Schalter Prozessor und Textmodelle, nicht Grafikkarte.
- **Auftrag:** `num_gpu=0` (eine zu kleine Karte bleibt unbenutzt, die Aufteilung war langsamer), ein Viertel der logischen Kerne, Kontext passend zum Auftrag (4096, 8192, 16384 oder 32768 statt fest 32768), `keep_alive=0`: Das Modell verlässt den Arbeitsspeicher direkt nach dem Auftrag.
- **Annahme:** nur mit 7 GiB verfügbarem Arbeitsspeicher, ohne CPU-Druck, am Netzteil. Ein Auftrag, dessen Kontext mehr Speicher braucht als frei ist (6,5 / 7 / 8,5 / 11,5 GiB), wird abgelehnt.
- **Probelauf:** Mindesttempo 2 Token pro Sekunde statt 6.
- **Nur `ollama_text_v1`.** Von der Plattform freigegebene Zusatzmodelle (`ollama_text_v2`) laufen nicht auf dem Prozessor.

### Grenzen

- Bei 3 bis 5 Token pro Sekunde schafft ein Auftrag in 600 Sekunden rund 2000 Token Antwort; lange Prompts brauchen vorher Minuten zum Einlesen. Große Aufträge laufen ins Zeitlimit. Die Plattform weiß nicht, dass dieses Gerät langsam ist.
- Die Speicherwerte je Kontext sind aus zwei Messpunkten (5,7 GiB bei 4096, 10,9 GiB bei 32768) interpoliert.
- Die Schätzung „zwei Bytes pro Token“ für den Kontext ist vorsichtig, aber nicht gemessen.
- Linux und macOS: nicht aktiv (`MEASURED`), dort gibt es auch keine automatische Ollama-Installation.

### Echter Lauf auf dem Testlaptop (06.12.2026): nicht zustande gekommen

`qwen2.5:7b` ist in Ollama 0.5.7 geladen. Probelauf und Auftrag aus dem Arbeitsverzeichnis lehnten beide ab, weil nur 4,6 GiB Arbeitsspeicher verfügbar waren (Chrome mit 47 Prozessen hielt rund 6 GiB): „Der Probelauf benötigt 7 GiB verfügbaren RAM“ und „Für diesen Textauftrag ist nicht genug Arbeitsspeicher frei“. Die Schutzregeln greifen also; dass ein Auftrag auf dem Prozessor mit diesen Grenzen wirklich durchläuft, ist damit **nicht belegt**. Die Tempowerte stammen aus der Messung zu 1.10.0 (ohne die neuen Grenzen). Nachzuholen, sobald auf dem Laptop 7 GiB frei sind; die Einrichtung versucht es von selbst erneut.

Belegt für 1.12.0: Windows-Suiten gegen das entpackte Paket (test_setup 19/19, test_choices 15/15, übrige wie 1.11.0), Linux 109 Tests mit dem bekannten CRLF-Fehler, natives Fenster mit dem Prozessor-Eintrag gegen einen Testclient. Unter Linux schließt das Fenster jetzt mit seinem Client, auch wenn der abgeschossen wird (in WSL geprüft).

## Rückmeldung von Claude zu 1.11.0

Vorgabe des Besitzers (06.12.2026): Das Gerätefenster muss eine eigene Anwendung sein, auf jedem System dieselbe. Ein Edge-Fenster im App-Modus ist keine Anwendung, und unter Linux fehlte das neue Fenster ganz.

### Was vorher falsch war

- **Linux zeigte das alte Fenster.** `packaging/device.py` startete unter Linux weiter `device_desktop.desktop` (das frühere Gtk-Fenster ohne Freigaben, Katalog, Sprache). Alles, was seit 1.7.0 am Fenster entstand, gab es nur unter Windows.
- **Windows zeigte eine Webseite in Microsoft Edge** (`msedge --app=…`), mit eigenem Edge-Profil.
- **Im Git lag nur Quellcode.** Ein ladbares Paket gab es bis zur Vorabversion `v1.10.0-test` nicht, für Linux gar keines mit dem neuen Stand.

### Was 1.11.0 ändert

- **Windows: natives Programm.** `packaging/windows/window.cs` (C#/WPF, .NET Framework 4.8, in Windows 10/11 enthalten), gebaut mit `packaging/windows/window.ps1` zum mitinstallierten `VastGrasp.exe`. Kein Browser, keine WebView, kein Edge-Profil. Der Client startet es und übergibt Adresse und Zugriffsschlüssel über die Standardeingabe; das Fenster spricht nur mit `127.0.0.1` (kein Proxy, keine Weiterleitungen). Ein zweiter Start holt das offene Fenster nach vorn.
- **Linux: eigenes GTK-4-Fenster.** `linux_window.py` (GTK 4 + WebKitGTK 6.0) zeigt dieselbe Oberfläche wie Windows. Adresse über die Standardeingabe, nur `http://127.0.0.1:<Port>` erlaubt, flüchtige Sitzung, https-Links gehen in den Standardbrowser. Fehlt WebKitGTK 6.0, öffnet sich die Seite im Standardbrowser.
- **Ein Fensterinhalt für alle Systeme.** `packaging/device.py` startet überall `browser_desktop.desktop`. `device_desktop.py` liefert nur noch die Sitzung.
- **Einstellungen ohne Windows.** `device_settings.py` speichert Schalter, Pause und „Gesehen“ in `~/.local/share/vastgrasp-device/settings.json` (0600). Vorher galten sie unter Linux und macOS nur bis zum Beenden.
- **Trennen** wird im Fenster selbst bestätigt, nicht mehr über einen Browserdialog.
- **Kartenregel.** Die 6-GiB-Stufe und die Tempomessung gelten nur unter Windows (`device_resources.MEASURED`), weil nur dort gemessen wurde. Linux und macOS bleiben bei 8 GiB.
- **Linux-Paket.** `packaging/linux/build-deb.sh` baut Version 1.11.0 und verlangt `gir1.2-webkit-6.0` (Ubuntu 24.04 oder neuer, Debian 13).

### Belegt

- Windows-Suiten gegen das entpackte Paket 1.11.0: check, test_windows_cpu 8/8, test_native_desktop 6/6, test_setup 17/17, test_disconnect 6/6, test_media 5/5, test_choices 13/13, test_text 4/4, native_pairing, native_acceptance.
- Das native Fenster lief gegen einen Testclient: deutsch und englisch, Rechner mit 4 GiB und mit 24 GiB, Schalter, „Neu im Katalog“.
- Linux (Ubuntu 24.04 in WSL): 105 Tests, ein bekannter Fehler (`start.sh` mit CRLF im Windows-Checkout). Das .deb wurde installiert, `vastgrasp` gestartet, das Fenster erschien und zeigte den echten Client (Kopplung gestartet, Freigaben, Katalog).

### Nicht belegt

- 1.11.0 ist auf keinem Rechner per MSI installiert. Auf dem Testlaptop läuft 1.9.0.
- Das native Windows-Fenster lief nicht am installierten, gekoppelten Client; Verbinden und Trennen wurden darin nicht ausgelöst.
- Linux: Kopplung, Aufträge, Autostart und das Paket auf einem echten Ubuntu-Desktop. Unter Linux gibt es keinen Hintergrundbetrieb: Der Client arbeitet, solange das Fenster offen ist.
- macOS: weiter Standardbrowser, nichts getestet.
- Nur unter Windows: automatische Ollama-Installation, Probelauf mit Tempomessung, Autostart.

## Rückmeldung von Claude zu 1.10.0

Vorgaben des Besitzers (06.12.2026): Wenig Grafikspeicher nutzen, wenn es sich lohnt, und im Client genau festlegen, bei welchen Karten und wie viel Arbeitsspeicher das der Fall ist. Auf Laptops Aufträge nur am Netzteil. Niemand soll seinen Rechner wegen VastGrasp nur noch eingeschränkt nutzen können. Nicht alles ist testbar: recherchieren, bewerten, umsetzen.

### Messung auf dem Testrechner

GTX 1050 Ti Max-Q mit 4 GiB, i7-8750H (6 Kerne), 15,7 GiB RAM, Treiber 528.79, Ollama 0.5.7, `qwen2.5:7b` (Q4_K_M), je 160 Token Ausgabe, Modell vor jedem Lauf entladen. Der Rechner war dabei normal in Benutzung (3,7 bis 4 GiB RAM frei).

| Lauf | Token/s | Speicher gesamt | davon Karte |
|---|---|---|---|
| Kontext 4096, nur CPU, 12 Threads | 3,5 | 4,9 GiB | 0 |
| Kontext 4096, nur CPU, 6 Threads | 4,8 | 4,9 GiB | 0 |
| Kontext 4096, nur CPU, 2 Threads | 3,6 | 4,9 GiB | 0 |
| Kontext 4096, Aufteilung durch Ollama | 0,8 | 5,7 GiB | 3,2 GiB |
| Kontext 4096, Aufteilung durch Ollama, 2 Threads | 1,6 | 5,7 GiB | 3,2 GiB |
| Kontext 4096, 20 von 29 Schichten auf der Karte, 6 Threads | 3,9 | 5,7 GiB | 3,2 GiB |
| Kontext 4096, 20 von 29 Schichten, 2 Threads | 2,6 | 5,7 GiB | 3,2 GiB |
| Kontext 4096, 12 von 29 Schichten, 6 Threads | 2,7 | 5,3 GiB | 2,9 GiB |
| Kontext 32768 (wie ein V1-Auftrag), nur CPU | 4,5 | 10,9 GiB | 0 |
| Kontext 32768, Aufteilung durch Ollama | 2,3 | 9,0 GiB | 3,1 GiB |
| Kontext 32768, Aufteilung durch Ollama, 2 Threads | 1,7 | 9,0 GiB | 3,1 GiB |

Ergebnis: Auf dieser Karte ist jede Aufteilung langsamer als die CPU allein. Das deckt sich mit der Recherche: Bei einer Aufteilung läuft jedes Token durch die CPU-Schichten, die langsamste Stufe bestimmt das Tempo; schneller als die CPU wird es erst, wenn fast das ganze Modell auf der Karte liegt. Die Messung ist ein einzelner Rechner mit altem Treiber und altem Ollama, keine Messreihe. Quellen: Ollama-Dokumentation zu GPUs (`docs.ollama.com/gpu`, verlangt Treiber 550, für GTX-10-Karten 570), Diskussion `ggml-org/llama.cpp#12126`, Erfahrungsberichte zu Windows „Sysmem Fallback“ (Treiber ab 536.40 lagern überlaufenden Grafikspeicher in den RAM aus, was um eine Größenordnung langsamer ist).

Ein V1-Auftrag belegt mit seinem festen Kontext von 32768 rund 9 GiB. Das passt auch auf eine 8-GiB-Karte nicht ganz.

### Kleines Modell, das ganz auf die Karte passt

Gleicher Rechner, `qwen2.5:3b` (Q4_K_M, rund 2 GB), je 160 Token Ausgabe:

| Lauf | Token/s | Speicher gesamt | davon Karte |
|---|---|---|---|
| Kontext 4096, nur CPU, 6 Threads | 10,9 | 2,3 GiB | 0 |
| Kontext 4096, ganz auf der Karte | 16,3 | 2,7 GiB | 2,7 GiB |
| Kontext 4096, ganz auf der Karte, 2 Threads | 16,5 | 2,7 GiB | 2,7 GiB |
| Kontext 8192, ganz auf der Karte, 2 Threads | 15,6 | 2,9 GiB | 2,9 GiB |

Liegt das Modell ganz auf der Karte, ist sie auch mit 4 GiB schneller als die CPU, mit nur 2 CPU-Threads und ohne RAM-Anteil. Eine 4-GiB-Karte lohnt sich also für ein Modell dieser Größe, nicht für `qwen2.5:7b`. Dafür fehlt eine Stufe der Plattform mit einem kleinen freigegebenen Modell; der Client lässt Karten unter 6 GiB bis dahin aus. Das Testmodell ist wieder gelöscht.

### Regel: welche Karte lohnt sich (`device_resources`)

| Karte | Arbeitsspeicher | Textmodelle |
|---|---|---|
| unter 6 GiB (`LOW_VRAM`) | egal | nein, nichts wird geladen |
| 6 bis unter 8 GiB | unter 15 GiB (`LOW_RAM`, also Rechner mit weniger als 16 GiB) | nein, nichts wird geladen |
| 6 bis unter 8 GiB | ab 16 GiB | ja, teils Karte, teils CPU, wenn der Probelauf besteht |
| ab 8 GiB | egal | ja wie bisher, wenn der Probelauf besteht |

- **Probelauf misst jetzt das Tempo (`device_setup.trial`).** Er läuft unter den Grenzen eines echten Auftrags (Kontext 32768 für `ollama_text_v1`, 8192 für `ollama_text_v2`, 2 Threads) und verlangt mindestens 6 Token pro Sekunde (`MIN_SPEED`). Darunter wird das Profil nicht angeboten, das Fenster nennt den Messwert, und die Einrichtung endet statt jede Minute neu zu versuchen. Das Ergebnis steht in `slow.json` neben `trials.json` und gilt 30 Tage, damit ein neuer Treiber eine neue Chance bekommt. Das gilt für jede Kartengröße: Auch eine 8-GiB-Karte mit zu altem Treiber fällt so heraus.
- **Reserven auf einer 6-GiB-Karte.** Annahme ab 5 GiB freiem Grafikspeicher (Karte minus 1 GiB, `text_floor`); Download und Probelauf ab 6 GiB verfügbarem RAM statt 8.
- **Schutz des Besitzers bleibt unverändert:** 2 Threads je Textauftrag, RAM-Reserve, CPU-Druck, GPU-Fremdlast und Temperatur beenden oder verhindern Aufträge wie bisher.
- **Bild und Video** haben keine solche Stufe. Es gibt unter Windows weiter keine ComfyUI-Laufzeit; `--lowvram` ist damit nicht bewertet.

Die Schwellen 6 GiB, 16 GiB und 6 Token/s sind aus einer Messung, der Speicherrechnung (5,7 GiB bei kleinem Kontext) und der Recherche abgeleitet. Eine 6- oder 8-GiB-Karte wurde nicht gemessen; dort entscheidet der Probelauf auf dem jeweiligen Rechner.

### Nur am Netzteil (`device_resources.on_battery`)

Im Akkubetrieb nimmt der Client keine Aufträge an und beendet einen laufenden; das Fenster zeigt „Akkubetrieb: Aufträge laufen nur am Netzteil“. Download und Probelauf warten ebenfalls. Windows: `GetSystemPowerStatus`. Linux: eine entladende Systembatterie unter `/sys/class/power_supply` (Batterien von Maus oder Headset zählen nicht). macOS: `pmset -g batt`. Ein Rechner ohne Batterie oder ohne Auskunft gilt als am Netz.

### Folge für den Testrechner

Mit 4 GiB bleibt er bei CPU-Szenen. Das Fenster zeigt Qwen 2.5 7B unter „Nicht für diesen Rechner“ mit „Braucht 6 GiB Grafikspeicher. Dieser Rechner hat 4 GiB.“. Das für die Messung geladene `qwen2.5:7b` ist wieder gelöscht.

### Nachweise

- Windows, entpacktes Paket 1.10.0: `--check`, `test_windows_cpu` 8/8, `test_native_desktop` 4/4, `test_setup` 17/17, `test_disconnect` 6/6, `test_media` 5/5, `test_choices` 13/13, `test_text` 4/4, `native_pairing`, `native_acceptance` bestanden.
- WSL: 103 Tests, wie zuvor nur die zwei bekannten Gtk-Fehler und der `start.sh`-Zeilenenden-Fehler dieses Windows-Checkouts.
- Neu geprüft durch Tests: Kartenregel mit und ohne RAM, Tempomessung im Probelauf samt 30-Tage-Sperre, Akkubetrieb im Supervisor und die Linux-Auswertung an einem nachgebauten `power_supply`-Ordner.

### Nicht geprüft

- Akkubetrieb am echten Gerät (Netzteil ziehen) und unter macOS.
- Eine 6- oder 8-GiB-Karte. Der Probelauf mit Tempomessung lief nur gegen Testantworten.
- Ob Plattform-Aufträge auf einer 6-GiB-Karte innerhalb ihrer Zeitlimits fertig werden.

## Rückmeldung von Claude zu 1.9.0

Rückmeldung des Besitzers zu 1.8.0 (05.12.2026): Auf dem Testrechner (4 GiB Grafikspeicher) fehlt das Menü für Ollama und ComfyUI ganz. Offen war außerdem, ob das Fenster der Systemsprache folgt, und ob Ollama und ComfyUI mit wenig Grafikspeicher nicht schneller liefen als nur auf der CPU.

### Was 1.9.0 ändert

- **Menü für Textmodelle und Workflows ist immer da (`browser_desktop.catalog`).** Sobald die Hardware gelesen ist, zeigt das Fenster die Gruppen „Textmodelle · Ollama“ und „Bild und Video · ComfyUI“ auf jedem Rechner. Was der Rechner ausführen kann, hat einen eigenen Schalter (wie in 1.8.0). Was nicht passt, steht darunter in der aufklappbaren Liste „Nicht für diesen Rechner“, ohne Schalter und mit dem Grund, zum Beispiel „Braucht 8 GiB Grafikspeicher. Dieser Rechner hat 4 GiB.“ oder „Braucht eine NVIDIA-Grafikkarte.“. Passt nichts, ist die Liste von Anfang an aufgeklappt. Ein Gruppenschalter erscheint nur, wenn es etwas zu schalten gibt (`switch` im Zustand). Die Steuerung nimmt für Einträge ohne Schalter weiterhin nichts an.
- **Sprache folgt dem System (`device_text.py`).** Deutsch, wenn die Windows-Anzeigesprache Deutsch ist (jede Region), sonst Englisch. Unter Linux und macOS entscheidet die Locale. `VG_LANGUAGE=de|en` erzwingt eine Sprache für Tests und Support. Der Client schreibt intern weiter deutsch; übersetzt wird erst an der Grenze zum Fenster (`localized` im Zustand, Worttabelle `UI` für die Seite). Die Programmlogik hängt nicht mehr an deutschen Texten: Der Zustand trägt dafür `connected` und `revoking`.
- **Neue Texte brauchen einen Eintrag in `device_text.py`.** `tests/test_text.py` liest die Statusaufrufe (`show`, `report`, `note`, `reason`, `why`) aus dem Quelltext und schlägt fehl, wenn ein Text keine englische Fassung hat.

### Wenig Grafikspeicher (Frage des Besitzers)

Ja: Ollama lagert von sich aus so viele Schichten auf die Grafikkarte aus, wie hineinpassen, und rechnet den Rest auf der CPU. ComfyUI hat dafür `--lowvram`. Beides ist schneller als reine CPU. Der Client lässt es heute aus drei Gründen nicht zu:

1. `device_resources.START_VRAM` verlangt für Text 8 GiB, für FLUX 10 GiB, für LTX 22,25 GiB freien Grafikspeicher. Darunter wird nichts eingerichtet und nichts angeboten.
2. `device_models.reserves` verlangt für Download und Probelauf 8 GiB verfügbaren RAM. Der Testrechner hat 15,7 GiB, davon im Alltag rund 5 GiB frei.
3. Aufträge nach `ollama_text_v2` laufen mit `num_thread=2`, damit der Rechner bedienbar bleibt. Mit Teil-Auslagerung trägt die CPU den Rest des Modells; mit zwei Threads wird das sehr langsam.

Eine Stufe „wenig Grafikspeicher“ ist deshalb eine Entscheidung für Plattform und Client zusammen: Die Plattform muss wissen, dass dieses Gerät langsam ist (Zeitlimits, Zuteilung), und der Client braucht dafür eigene Reserven. Messwerte und die daraus abgeleitete Regel stehen unter „Rückmeldung von Claude zu 1.10.0“.

### Nachweise

- Windows, entpacktes Paket 1.9.0: `--check`, `test_windows_cpu` 8/8, `native_pairing`, `test_native_desktop` 4/4, `test_setup` 16/16, `test_disconnect` 6/6, `test_media` 5/5, `test_choices` 11/11, `test_text` 4/4, `native_acceptance` bestanden.
- WSL: `test_text`, `test_choices`, `test_native_desktop` bestanden. Gesamtlauf wie zuvor mit den zwei bekannten Gtk-Fehlern und dem `start.sh`-Zeilenenden-Fehler dieses Windows-Checkouts.
- Fenster aus dem Arbeitsstand in Edge gerendert und als Bild geprüft: Deutsch und Englisch mit 4 GiB, Englisch mit simulierten 24 GiB.

### Offen

- Der Installer selbst (Produktname „VastGrasp Lokale KI“, Startmenüeintrag, MSI-Sprache 1031) ist nur deutsch.
- Das Linux-Fenster (Gtk) ist weder übersetzt noch hat es den Katalog.
- Die Auswahl bei ComfyUI ist die Auswahl der Workflows; jeder Workflow bringt seine festen Modelldateien mit. Eine freie Modellwahl je Workflow gibt es nicht, weil Graph und Dateien zusammen abgenommen werden.
- Weitere Ollama-Modelle erscheinen erst, wenn die Plattform sie über `/v1/device/text-models` freigibt (liefert auf Staging und Pilot noch 404) oder ein neuer Installer sie in `device_catalog.ENTRIES` mitbringt.

## Rückmeldung von Claude zu 1.8.0

Rückmeldung des Besitzers zu 1.7.0 (05.12.2026): Ein Browser-Tab ist kein GUI, Kästchen statt Schalter, nicht Vorhandenes wird nicht ausgeblendet, keine Auswahl von Workflows und Modellen, kein Hinweis auf Neues. Dazu der Auftrag: Weitere Modelle und Workflows sollen sich nachinstallieren lassen, später auch über vastgrasp.com, und lokal muss das so sicher sein, dass ein Angriff auf die Plattform nicht zu Programmausführung auf allen Rechnern führt.

### Was 1.8.0 ändert

- **Eigenes Fenster (`windows_startup.app_window`, `browser_desktop.open_window`).** Unter Windows öffnet der Client sein Fenster als eigenes App-Fenster ohne Tabs und Adresszeile (Microsoft Edge im App-Modus, eigenes Profil unter `%LOCALAPPDATA%\VastGrasp\window`, Erweiterungen aus). Der Pfad zu Edge kommt aus `HKLM\…\App Paths`. Ohne Edge und unter macOS bleibt es beim Tab im Standardbrowser. Die Anmeldung auf vastgrasp.com läuft weiter im Standardbrowser, weil der Besitzer dort angemeldet ist. Die lokale Steuerroute und ihr Schutz sind unverändert.
- **Neues Design (`browser_desktop.PAGE`).** Statuspille, Karten, Schalter statt Kästchen, auch für „Aufträge annehmen“ und „Mit Windows starten“.
- **Nur was der Rechner kann.** Grafikkarte, Textmodelle und Bild/Video erscheinen erst, wenn der Grafikspeicher die Schwelle aus `START_VRAM` erreicht. Auf einem Rechner mit 4 GiB bleibt nur „Prozessor“; die Zeile darunter nennt den Grund.
- **Katalog (`device_catalog.py`, neu).** Einträge mit Titel, Profil, Downloadgröße und Modelldateien: Kurze Szenen, Qwen 2.5 · 7B, FLUX.2 klein 4B, LTX 2.5. Jeder Eintrag hat einen eigenen Schalter (`Item_<id>` in `HKCU\Software\VastGrasp\LocalAI`). Die beiden Workflows werden mit „Folgt“ und ihren Modelldateien angezeigt, haben aber keinen Schalter, solange `device_media.RELEASED` leer ist.
- **Neu-Markierung.** `device_catalog.REVISION` steigt mit jedem Release, das einen Eintrag ergänzt. Einträge über `CatalogSeen` und von der Plattform freigegebene Modelle, über die der Besitzer noch nicht entschieden hat, tragen „Neu“ und stehen in der Karte „Neu im Katalog“.
- **Zustimmung für Plattform-Modelle (`device_setup.approved_models`, Parameter `consent` und `offer`).** Ein von der Plattform freigegebenes Textmodell wird im Fenster angeboten und erst geladen, nachdem der Besitzer es dort eingeschaltet hat. Vorher lud der Client es von selbst. Das mitgelieferte `qwen2.5:7b` bleibt auf passender Hardware ohne Rückfrage, lässt sich aber abschalten.

### Lokale Sicherheitsregeln

Diese Regeln gelten im Client und sollen auch gelten, wenn die Verwaltung über vastgrasp.com dazukommt.

1. **Die Plattform liefert nie Code, Adressen, Dateien oder Workflows.** Workflows (`compute_graphs.py`), Quellen und SHA-256 der Modelldateien (`device_media.py`) und der Katalog stehen im installierten Paket. Neues kommt nur mit einem neuen Installer.
2. **Die Plattform kann nur benennen.** Sie nennt Profile aus dem Paket oder den Digest eines Ollama-Modells mit seinem Ollama-Namen. Der Client lädt ein solches Modell nur aus der Ollama-Registry, behält es nur bei passendem Digest und führt es nur in Ollama aus.
3. **Der Besitzer entscheidet lokal.** Ressourcen und Katalogeinträge schaltet nur das lokale Fenster. Die Steuerroute nimmt nur bekannte Einträge an, hört nur auf 127.0.0.1 und verlangt Host, Origin und den Startschlüssel.
4. **Alles Geladene wird geprüft.** Modelldateien nach Größe und SHA-256, Ollama-Modelle nach Digest, der Ollama-Installer nach Herausgebersignatur.

Was eine übernommene Plattform trotzdem könnte: Aufträge für die freigegebenen Profile schicken (Text, Szenenbeschreibungen, Bilder als Eingabe), ein Ollama-Modell zur Auswahl anbieten und Geräte entkoppeln. Sie kann nichts installieren oder einschalten und kein Programm starten.

### Für die spätere Verwaltung über vastgrasp.com

Damit Einträge ohne neuen Installer dazukommen können, braucht es Folgendes. Nichts davon ist gebaut.

- **Signierter Katalog.** Die Plattform liefert eine Katalogdatei mit Signatur aus. Der Signaturschlüssel liegt offline, nicht auf dem Webserver; der öffentliche Schlüssel steht im Installer. Der Client nimmt nur einen Katalog mit gültiger Signatur und höherer Revision an. Die Python-Standardbibliothek kann keine solche Signatur prüfen; das braucht eine geprüfte Bibliothek im Paket oder die Windows-Kryptofunktionen.
- **Nur Daten.** Ein Katalogeintrag enthält Titel, Profil, Modelldateien mit Größe, SHA-256 und HTTPS-Quelle und für Workflows einen Graphen, der nur Knoten aus einer Liste im Client verwendet. Eigene Knoten, Python-Code und Skripte sind ausgeschlossen.
- **Fernbedienung ist ein Wunsch, keine Ausführung.** Ein Klick auf vastgrasp.com kann einen Eintrag vormerken. Der Client zeigt ihn als „Neu“ und lädt erst nach dem Einschalten im lokalen Fenster. Soll das ohne lokalen Klick gehen, muss der Besitzer das vorher lokal erlauben, und es gilt nur für Einträge des signierten Katalogs.

### Nachweis

- **`tests/test_choices.py` (11 von 11, Windows und WSL):** Eintragsschalter steuert sein Profil und wird gespeichert, ungültige Schlüssel werden abgelehnt, das Fenster lässt bei 0, 4, 8, 12 und 24 GiB das jeweils Unpassende weg, Zustände und Neu-Markierung, Plattform-Modell wird erst nach Zustimmung geladen, Befehl für das App-Fenster.
- **`tests/test_native_desktop.py` (4 von 4):** Aktionen `allow`, `item` und `seen`; unbekannte Einträge, gesperrte Workflows und Pfadzeichen werden mit 400 abgelehnt.
- **Entpacktes MSI 1.8.0:** `--check`, test_windows_cpu 8/8, native_pairing, test_setup 16/16, test_disconnect 6/6, test_media 5/5, native_acceptance bestanden. Das App-Fenster wurde aus dem Paket gestartet und trug den Titel „VastGrasp · Lokale KI“. Das Design wurde in Edge (headless) für 24 GiB, für diesen Rechner und ungekoppelt gerendert und als Bild geprüft.
- **Installiertes Produkt (05.12.2026):** Upgrade von 1.7.0 auf 1.8.0 mit `msiexec /i … /qb`, Exit 0. Der Client startete von selbst, das App-Fenster „VastGrasp · Lokale KI“ öffnete sich, die Pilot-Kopplung blieb erhalten. Die Schalter wurden am installierten 1.8.0 nicht bedient.

### Ohne Nachweis und offen

- Katalogeinträge für Text, Bild und Video wurden nur mit simulierter Hardware gerendert; der Testrechner hat 4 GiB Grafikspeicher.
- Die Zustimmung für Plattform-Modelle ist nur gegen Testantworten geprüft; `GET /v1/device/text-models` antwortet weiter mit 404.
- Ist `qwen2.5:7b` abgeschaltet und kein Plattform-Modell eingeschaltet, installiert die Einrichtung Ollama trotzdem.
- Abschalten entfernt kein geladenes Modell von der Platte.
- Medienlaufzeit, signierter Katalog und Fernverwaltung fehlen (siehe oben). Das Linux-Gtk-Fenster ist unverändert.

## Rückmeldung von Claude zu 1.7.0

Wunsch des Besitzers vom 05.12.2026: Das Gerätefenster soll die Verbindung aufbauen und trennen können und steuern, welche Ressourcen der Client benutzen darf (Prozessor, Grafikkarte, Ollama, ComfyUI).

### Was 1.7.0 ändert

- **Ressourcen-Schalter (`device_choices.py`, neu).** Vier Schalter: Prozessor, Grafikkarte, Ollama, ComfyUI. `cpu_scene_v1` braucht den Prozessor, `ollama_text_v1` und `ollama_text_v2` brauchen Grafikkarte und Ollama, `flux_image_v1` und `ltx_video_v1` brauchen Grafikkarte und ComfyUI. Alles ist an, bis der Besitzer etwas abschaltet. Unter Windows steht die Wahl in `HKCU\Software\VastGrasp\LocalAI` (`AllowCpu`, `AllowGpu`, `AllowOllama`, `AllowComfy`) und überdauert Neustart und Upgrade. Unter macOS gilt sie bis zum Beenden des Clients.
- **Supervisor (`device_supervisor.automatic`).** Er bietet der Plattform nur Profile an, deren Ressourcen eingeschaltet sind. Die Wahl wird in jedem Durchlauf neu gelesen, eine Änderung wirkt also innerhalb einer Sekunde. Ein laufender Auftrag, dessen Ressource abgeschaltet wird, endet wie bei „Pause“.
- **Einrichtung (`device_setup.run`, neuer Parameter `allowed`).** Solange Grafikkarte oder Ollama abgeschaltet ist, installiert die Einrichtung kein Ollama und lädt kein Textmodell. Sie prüft alle 5 Sekunden erneut und macht nach dem Einschalten weiter. Ein Download, der gerade läuft, wird nicht abgebrochen.
- **Gerätefenster (`browser_desktop.py`).** Drei Bereiche: „Verbindung“ mit **Verbinden** (startet die Browseranmeldung) und **Trennen** (Widerruf wie in 1.6.0), „Betrieb“ mit Pause, Autostart und Beenden, „Ressourcen“ mit den vier Schaltern. Jeder Schalter nennt, was er freigibt und ob die Hardware dafür reicht. Neue Aktion `allow` an `/control` mit `name` und `on`; unbekannte Namen und Werte, die kein Wahrheitswert sind, werden mit 400 abgelehnt. Zugriffsschutz unverändert (Loopback, Host, Origin, Startschlüssel).

### Nachweis

- **Neue Tests `tests/test_choices.py` (6 von 6, Windows und WSL):** Zuordnung Profil zu Ressource, Speicherung, kein Angebot bei abgeschalteter Ressource, Einschalten wirkt ohne Neustart, laufender Auftrag endet beim Abschalten, Einrichtung installiert nichts.
- **`tests/test_native_desktop.py` (4 von 4):** Aktion `allow` schaltet, speichert und lehnt falsche Eingaben ab.
- **Entpacktes MSI 1.7.0 (`msiexec /a`):** `--check`, test_windows_cpu 8/8, native_pairing, test_setup 16/16, test_disconnect 6/6, test_media 5/5, native_acceptance bestanden. Das Fenster wurde aus dem Paket in Edge (headless) gerendert und als Bild geprüft, gekoppelt und ungekoppelt.
- **WSL:** test_compute, test_setup, test_disconnect, test_media, test_choices bestanden; test_desktop mit den zwei bekannten Gtk-Fehlern.
- **Installiertes Produkt (05.12.2026, 22:03):** Upgrade von 1.5.0 auf 1.7.0 mit `msiexec /i … /qb`, Exit 0. `RemoveUserData` wurde übersprungen, Pilot-Kopplung und Autostart blieben erhalten, der Client startete von selbst. Danach das Fenster des installierten Clients mit der echten Kopplung über `/control` bedient: Start „Verbunden · Bereit · cpu_scene_v1“; Prozessor aus → `AllowCpu = 0` und innerhalb einer Sekunde „Ressourcen dafür sind im Gerätefenster abgeschaltet“; Prozessor an → `AllowCpu = 1` und nach der Ruheprüfung wieder „Bereit · cpu_scene_v1“; Ollama aus und an ohne Wirkung auf den CPU-Betrieb; Kopplung danach unverändert.

### Ohne Nachweis und offen

- Trennen und erneutes Verbinden wurden am installierten 1.7.0 nicht ausgelöst, weil das die echte Pilot-Kopplung widerruft. Die Schalter wurden über die Steuerroute bedient, nicht per Mausklick im Browser.
- Das Linux-Gtk-Fenster (`device_desktop.desktop`) hat die Schalter noch nicht. `Controls.choices` ist dort vorhanden und erlaubt alles.
- Der Schalter „ComfyUI“ wirkt auf die Profile, aber unter Windows gibt es weiter keine Medienlaufzeit. Der Schalter „Grafikkarte“ zwingt Ollama nicht auf die CPU: Ohne Grafikkarte werden Textaufträge nicht angeboten.
- Ein abgeschaltetes Ollama wird nicht beendet und nicht deinstalliert, geladene Modelle bleiben auf der Platte.

## Ablauf für den Nutzer ab 1.6.0

1. MSI doppelklicken und die Windows-Sicherheitsabfrage bestätigen.
2. Das MSI startet die App selbst. Der Standardbrowser öffnet das Gerätefenster und die Kopplungsseite.
3. Auf vastgrasp.com anmelden und die Kopplung bestätigen. Der Browser landet danach in der Geräteverwaltung der Webseite.
4. Alles Weitere läuft ohne Eingriff: Die App prüft die Hardware, richtet ein, was dazu passt, und nimmt Aufträge an.
5. Der Tab kann geschlossen werden. Der Client arbeitet weiter und startet mit der nächsten Windows-Anmeldung von selbst, ohne Browser.

Der Startmenü-Eintrag öffnet das Gerätefenster des laufenden Clients erneut. Dort gibt es Pause (bleibt über Neustarts erhalten), „Autostart ausschalten“, „Gerät trennen“ und „Beenden“. „Beenden“ gilt bis zum nächsten Start oder zur nächsten Anmeldung.

## Was die Einrichtung je nach Hardware tut

Die Schwellen kommen aus `device_resources.START_VRAM`, also aus denselben Werten, mit denen der Lastschutz Aufträge zulässt.

| Hardware | Einrichtung | Profile |
|---|---|---|
| keine NVIDIA-Karte oder weniger als 8 GiB Grafikspeicher | kein Download | `cpu_scene_v1` |
| NVIDIA-Karte ab 8 GiB | Ollama installieren, falls es fehlt; `qwen2.5:7b` laden (rund 5 GB); freigegebene Modelle laden, wenn die Plattform Bezugsquellen nennt | `cpu_scene_v1`, `ollama_text_v1`, `ollama_text_v2` |
| NVIDIA-Karte ab 10 GiB bzw. 22,25 GiB | wie oben; ComfyUI, FLUX und LTX werden nicht eingerichtet | wie oben |

- **Reserven.** Jeder Modelldownload läuft über `device_models.reserves`: 8 GiB freier RAM, freie GPU-Reserve, 8 GiB freier Platz. Reicht eine Reserve gerade nicht, versucht die Einrichtung es alle fünf Minuten erneut.
- **Ollama fehlt.** Hersteller-Installer von `https://ollama.com/download/OllamaSetup.exe`, nur mit gültiger Authenticode-Signatur von „Ollama Inc.“, pro Benutzer und ohne Rückfrage. Der Client merkt sich, dass er diese Installation verwaltet (`OllamaManaged`), und darf sie später aktualisieren.
- **Freigegebene Modelle (`ollama_text_v2`).** Der Client liest `downloads` aus `GET /v1/device/text-models` (`{digest: {"ollama_name": "name:tag"}}`), lädt je Rolle das erste benannte Modell und vergleicht danach den lokalen Digest mit der Freigabe. Ein abweichendes Modell wird entfernt und in diesem Lauf nicht erneut geladen. Fehlt `downloads`, bleibt es bei der Erkennung bereits installierter Modelle.
- **Ollama zu alt (unter 0.12.6).** Eine vom Client verwaltete Installation wird über den Hersteller-Installer aktualisiert. Bei einer fremden Installation lädt der Client `ollama-windows-amd64.zip`, prüft die Signatur von `ollama.exe`, legt die Laufzeit unter `%LOCALAPPDATA%\VastGrasp\ollama` ab und startet sich neu. Danach betreibt er `ollama serve` auf einem eigenen Loopback-Port mit eigenem Modellordner (`%LOCALAPPDATA%\VastGrasp\ollama-models`). Die fremde Installation, ihre Modelle und ihre laufenden Aufgaben bleiben unberührt.
- **Kleine Rechner.** Auf dem Testrechner lautet die Zeile im Gerätefenster: „Grafikkarte mit 4 GiB: Dieser Rechner rendert CPU-Szenen. Textmodelle brauchen 8 GiB Grafikspeicher, es wird nichts heruntergeladen.“

## Änderungen

### Commit 1: Korrekturen (`4178314`)

- **CPU-Encoder startet nicht (`windows_cpu.py`).** `flags=0x211C` setzte `JOB_OBJECT_LIMIT_JOB_TIME`, gefüllt wird aber `process_time`. Jetzt `0x211A`.
- **Kopplungsseite ohne Ausgang (`device_link.py`).** Der lokale Callback antwortet bei Erfolg mit `303` auf die Webseite der Umgebung.
- **Upgrade löscht die Python-Laufzeit (`packaging/windows/build.py`).** Das MSI setzt `REINSTALLMODE=amus`.

### Commit 2: Automatische Einrichtung (`dabebf9`)

- **`device_setup.py`.** Hardware lesen, Profile ableiten, Ollama installieren, Textmodell laden.
- **`browser_desktop.py`, `device_resources.py`, `device_supervisor.py`, `device_models.py`.** Einrichtung im Gerätefenster, NVML unter Windows, Textprofile im Windows-Gerätefenster, Speicherprüfung unter Windows.
- **`packaging/windows/build.py`.** Start des Clients nach einer Installation mit Oberfläche.

### Commit 3: Hintergrundbetrieb und freigegebene Modelle (1.5.0)

- **`windows_startup.py` (neu).** Einstellungen unter `HKCU\Software\VastGrasp\LocalAI`, Autostart unter `HKCU\…\Run`, eine Instanz pro Benutzer über benannte Ereignisse (`show`, `quit`).
- **`browser_desktop.py`.** Unter Windows endet der Client nicht mehr nach 300 Sekunden ohne Tab. Ein zweiter Start bittet die laufende Instanz, ihr Fenster zu öffnen; der Zugangsschlüssel verlässt den Prozess nicht. Neue Aktionen `autostart` und `forget`. macOS behält das bisherige Verhalten.
- **`device_desktop.py`, `device_supervisor.py`.** `session` meldet die Kopplung an das Gerätefenster, kennt „Gerät trennen“ und startet im Hintergrund keine Browseranmeldung. Kopplungsfehler nennen die Ursache: nicht abgeschlossen, abgelehnt, Plattform nicht erreichbar, ungültige Antwort.
- **`device_setup.py`.** Bezugsquellen der Plattform, Digest-Vergleich, Aktualisierung einer verwalteten Installation, eigene Laufzeit neben einer fremden.
- **`compute_profiles.py`, `draft_device.py`, `device_supervisor.py`.** Der Ollama-Port kommt aus `VG_OLLAMA_PORT` (Standard 11434). `device.py` setzt ihn für die eigene Laufzeit, Tests setzen ihn auf einen freien Port.
- **`packaging/device.py`.** `--background` (Autostart, ohne Browser) und `--quit` (laufenden Client beenden).
- **`packaging/windows/build.py`.** Version 1.5.0. `CloseClient` ruft vor der Dateiprüfung `device.py --quit` auf, damit ein Upgrade oder eine Deinstallation keinen laufenden Client vorfindet.
- **Tests.** `tests/test_installed.py` startet den Ollama-Testdienst auf einem freien Port. `tests/test_setup.py` schreibt keine echten Einstellungen mehr.

## Offen

1. **ComfyUI, FLUX und LTX unter Windows.** Der Download der Modelldateien ist gebaut und mit kleinen Dateien getestet, die acht Quellen sind festgehalten. Es fehlen: die Laufzeit (eingebettetes Python, PyTorch `cu130`, ComfyUI `v0.47.1` mit einer Sperrdatei samt Prüfsummen), Start und Überwachung des Dienstes nur an `127.0.0.1`, der Probeauftrag, die Anbindung an `device_setup.run` und die Freigabe in `device_media.RELEASED`. Für LTX fehlt eine zulässige Bezugsquelle ohne Anmeldung, für alle Dateien die Entscheidung des Projektinhabers nach Lektüre der Lizenztexte. Die Prüfsummen sind noch an keiner geladenen Datei nachgerechnet. Auf dem Testrechner (4 GiB) ist nichts davon ausführbar. `inventory()` filtert Medienprofile unter Windows weiterhin aus.
2. **Textpfad auf passender Hardware prüfen.** Siehe „Noch ohne Nachweis“. Unter Windows greift nur der Ein-Karten-Rückfall in `service_pid`; bei mehreren Karten gelten die Grenzen für alle Karten. Zwei Ollama-Dienste auf einer Karte teilen sich den Grafikspeicher; der Lastschutz misst die ganze Karte.
3. **Probelauf vor dem Melden eines Profils.** Seit 1.6.0 umgesetzt, aber nur gegen Testantworten geprüft. Der Probelauf gilt je Digest dauerhaft und wird nach einem Ollama- oder Treiberwechsel nicht wiederholt.
4. **Plattform: Feld `downloads`.** `GET /v1/device/text-models` liefert auf Staging und Pilot noch 404. Der Client ist nur gegen Testantworten geprüft.
5. **Rückkehr auf `/#my-devices`.** Seit 1.6.0 umgesetzt, im Browser noch nicht geprüft.
6. **„Gerät trennen“.** Seit 1.6.0 mit Widerruf auf der Plattform, noch nicht gegen die echte Plattform ausgelöst. Antwortet die Plattform dauerhaft weder mit 200 noch mit 401, bleibt das Gerät in „Widerruf ausstehend“ und lässt sich nur über die Geräteliste der Webseite lösen.
7. **Deinstallation.** Seit 1.6.0 mit Aufräumen, noch nicht am installierten Produkt ausgeführt. Grenzen: Es wird nur das Profil des deinstallierenden Windows-Benutzers aufgeräumt. Ein vom Client installiertes reguläres Ollama und dessen Modelle unter `%USERPROFILE%\.ollama` bleiben. Bricht der Nutzer die Deinstallation nach diesem Schritt ab, sind Kopplung und Downloads trotzdem entfernt. Ohne Netz bleibt das Gerät in der Geräteliste der Webseite stehen; sein Schlüssel ist dann lokal vernichtet.
8. **WiX 3.** `REINSTALLMODE` in der Property-Tabelle und die drei Custom Actions können dort ICE-Warnungen auslösen. Der Start über die WiX-Abschlussseite ist nicht umgesetzt, weil `wixl` keine Oberfläche baut; der Start hängt an `UILevel > 2`. Die README auf `main` nennt „keine ausführbaren MSI-Custom-Actions“ und muss angeglichen werden.
9. **Fehlermeldungen der CLI.** Ungültiger Schlüssel, fehlende Schlüsseldatei und fehlendes Profil enden weiter in „Auftrag fehlgeschlagen. Prüfe Gerätefreigabe, lokale Dienste und Profilgrenzen.“
10. **macOS und Linux.** Kein Hintergrundbetrieb, keine automatische Ollama-Installation. `tests/test_installed.py::test_install_and_work` nutzt im Container weiter Port 11434.
11. **Signatur und Freigabe.** Das MSI ist unsigniert; `release.ps1` und die Abnahme auf einem frischen Windows stehen aus.

## Was für die Endabnahme gebraucht wird

| Gebraucht | Von wem | Wofür |
|---|---|---|
| Herausgeberzertifikat für die Codesignatur (für `release.ps1`) | Projektinhaber | Ohne Signatur zeigt Windows „Unbekannter Herausgeber“. Punkt 11 |
| Windows-Rechner oder Cloud-Maschine mit NVIDIA-Karte ab 8 GiB (Bild ab 10 GiB, Video ab 22,25 GiB) | Projektinhaber | Punkte 1 und 2 |
| Staging-Testkonto mit Geräterecht | Projektinhaber | Echte Kopplung, Auftrag, Ergebnisannahme und Tokenbuchung |
| Lizenzentscheidung für FLUX und LTX nach Lektüre der Lizenztexte; zulässige Bezugsquelle für die fünf LTX-Dateien ohne Anmeldung | Projektinhaber | Punkt 1 |
| Auslieferung von `GET /v1/device/text-models` mit `downloads` | Plattform (Codex) | Punkt 4 |
| Bestätigung der Windows-Abfrage für Upgrade und Deinstallation von 1.6.0; Wegwerf-Kopplung für den echten Widerruf | Projektinhaber | Punkte 5 bis 7 |
| Windows mit WiX 3 und ein frisches Windows (VM) | Projektinhaber | Punkte 8 und 11 |

## Ports und Sicherheit

Stand aus dem Code gelesen und am installierten Client mit `Get-NetTCPConnection` geprüft. Ein Portscan von einem zweiten Rechner und eine vollständige Sicherheitsprüfung fanden nicht statt.

- **Keine von außen erreichbaren Ports.** Die App holt Aufträge über ausgehende HTTPS-Verbindungen bei der Plattform ab. Das MSI legt keine Firewall-Regel an.
- **Gerätefenster (`browser_desktop.py`).** Zufälliger Port an `127.0.0.1`, solange der Client läuft, unter Windows also dauerhaft. `/control` verlangt den passenden `Host`- und `Origin`-Kopf und einen Schlüssel, der bei jedem Start neu erzeugt wird.
- **Kopplung (`device_link.py`).** Zufälliger Port an `127.0.0.1` nur während der Anmeldung. Angenommen wird ein Aufruf mit passendem `state`; der Code wird einmal eingelöst.
- **Ollama.** Lauscht auf `127.0.0.1:11434` ohne Anmeldung; die eigene Laufzeit auf einem anderen Loopback-Port, ebenfalls ohne Anmeldung. Jedes lokale Programm kann beide benutzen.
- **Modellnamen von der Plattform.** Der Client lädt nur Namen im Format `name:tag` ohne Cloud-Kennung und behält nur Modelle, deren Digest in der Freigabe steht.
- **Aufträge von der Plattform.** Die App prüft Profile und Größen (`compute_profiles.py`) und startet CPU-Szenen in einem Job-Objekt mit Zeit-, Speicher- und Prozessgrenzen (`windows_cpu.py`). Dieser Teil ist nicht eigens auf Sicherheit geprüft.

### Einschätzung

Für einen Rechner, dessen Besitzer der Plattform vertraut, ist das Risiko gering. Geprüft im Sinn einer unabhängigen Sicherheitsprüfung ist der Client nicht.

**Nachgemessen am installierten Client 1.5.0**

- Er lauscht nur auf `127.0.0.1`.
- Er läuft ohne erhöhte Rechte (`TokenElevation`: falsch).
- Das Gerätefenster weist falschen Schlüssel, fremden `Origin` und falschen `Host` mit 403 ab (`tests/test_native_desktop.py`).
- Der Geräteschlüssel liegt in der Windows-Anmeldeinformationsverwaltung, nicht in einer Datei.

**Verbleibende Risiken**

- **Fremde Aufträge.** Der Rechner führt Aufträge der Plattform aus. Ohne passende Grafikkarte sind das nur CPU-Szenen (ein Bild rein, ein kurzes Video raus) im Job-Objekt. Ob diese Abschottung einem gezielten Angriff standhält, ist nicht geprüft.
- **Vertrauen in die Plattform.** Wer die Plattform oder den Geräteschlüssel kontrolliert, kann dem Client Aufträge schicken und ab 8 GiB Grafikspeicher Modelle zum Download benennen.
- **Downloads zur Laufzeit.** Ab 8 GiB lädt der Client Ollama nach und führt es aus. Die Vertrauensentscheidung ist allein die Authenticode-Signatur von „Ollama Inc.“; eine feste Version oder Prüfsumme gibt es nicht.
- **Unsigniertes MSI.** Niemand außerhalb kann prüfen, dass die Datei unverändert ist.
- **Lokale Programme.** Der Client läuft dauerhaft. Schadsoftware unter demselben Windows-Benutzer kann den Geräteschlüssel aus der Anmeldeinformationsverwaltung lesen.
- **„Gerät trennen“.** Ab 1.6.0 widerruft der Client seinen Schlüssel auf der Plattform. In 1.5.0, das auf dem Testrechner installiert ist, wirkt es nur lokal.
- **Modelldateien.** Ab 1.6.0 vorbereitet: Dateien werden nur mit passender SHA-256 übernommen. Der Download ist noch nicht freigeschaltet.

**Vor einer öffentlichen Freigabe** sollte jemand die Auftragsverarbeitung (`compute_profiles.py`, `cpu_scene.py`, `windows_cpu.py`) und die Einrichtung (`device_setup.py`) gezielt auf Sicherheit prüfen.

## MSI lokal nachbauen (WSL)

```sh
sudo apt install msitools wixl
curl -fsSLO https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip
curl -fsSLO https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip
powershell.exe -ExecutionPolicy Bypass -File packaging/windows/window.ps1 'C:\Pfad\VastGrasp.exe'   # natives Fenster, nur unter Windows baubar
python3 packaging/windows/build.py python-3.14.10-embed-amd64.zip VastGrasp-x64-test.msi --window /mnt/c/Pfad/VastGrasp.exe
```

Installation wie beim Nutzer: `msiexec /i VastGrasp-x64-test.msi /qb`. Ohne Installation prüfen: `msiexec /a VastGrasp-x64-test.msi /qn TARGETDIR=C:\Pfad\entpackt`, dann die Tests aus `packaging/windows/README.md` mit `runtime\python.exe -I` aus dem entpackten Ordner starten.
