# VastGrasp · Lokale KI

Mit diesem Paket kannst du Kursentwürfe erstellen und deinen Rechner für Text-, Bild- und Videoaufträge koppeln. Es enthält Installationsanleitungen, zwei Beispielworkflows und die lokalen HTTP-Schnittstellen. Zum Ausprobieren brauchst du kein VastGrasp-Konto.

## Installation

Die stabile Linux-Version ist **1.3.0**. Unter Linux x86-64 öffnest du den [VastGrasp-Installer](https://vastgrasp.com/downloads/VastGrasp.flatpakref) mit einer Flatpak-fähigen Softwareverwaltung und bestätigst die Installation. Den Client findest du im Anwendungsmenü unter **VastGrasp Lokale KI**. Flatpak installiert die GNOME-Laufzeit für das Gerätefenster. CPU-Szenen laufen mit dem mitgelieferten Software-Encoder. Textaufträge brauchen zusätzlich [Ollama](https://ollama.com/download) auf demselben Rechner. Die Browserkopplung öffnet kurzzeitig einen zufälligen Port auf 127.0.0.1. Für den Lastschutz liest die App GPU-Messwerte und die Linux-cgroup-Grenzen.

So installierst und startest du die App im Terminal.

```sh
flatpak install --user --from https://vastgrasp.com/downloads/VastGrasp.flatpakref
flatpak run com.vastgrasp.LocalAI
```

Eine bereits installierte Version aktualisierst du mit `flatpak update --user com.vastgrasp.LocalAI`. Mit `flatpak info --user com.vastgrasp.LocalAI` siehst du die installierte Version. Für die Einzeldatei stehen das [signierte Flatpak-Bundle](https://raw.githubusercontent.com/fleemann/vastgrasp-local-ai/flatpak-stable/packages/VastGrasp-1.3.0-x86_64.flatpak) und die [abgetrennte Signatur](https://raw.githubusercontent.com/fleemann/vastgrasp-local-ai/flatpak-stable/packages/VastGrasp-1.3.0-x86_64.flatpak.asc) bereit.

Öffne **VastGrasp Lokale KI**. Der Standardbrowser öffnet die Geräteanmeldung auf vastgrasp.com. Melde dich dort an und bestätige die Kopplung. Das Gerätefenster zeigt anschließend **Verbunden**. Die Kopplung funktioniert auch auf einem Rechner ohne Modelle. Beim Wiederöffnen verwendet die App den gespeicherten Geräteschlüssel und übernimmt im Verdienstmodus eigene und freigegebene Aufträge. Mit **Pause**, **Fortsetzen** und **Beenden** steuerst du die Arbeit.

Unter **Modellhilfe** findest du die Ollama-Installation und die Anleitung für Bild- und Videomodelle. Wenn Ollama läuft, kannst du dort den Download von **qwen2.5:7b** ausdrücklich bestätigen (rund 5 GB). Vor dem Download prüft der Client GPU- und RAM-Reserven und 8 GiB freien Platz im tatsächlichen Ollama-Modellordner. Eine temporäre 32-Byte-Probe im Blob-Verzeichnis prüft per Loopback, ob der laufende Dienst dasselbe Volume sieht. Sind die Messwerte im Sandbox- oder Dienstkontext unzugänglich, wird der Download gesperrt. Mit `--check-text-model` kannst du denselben Vorcheck im Terminal ausführen. Modelle und Resultate liegen beim jeweiligen lokalen Dienst. Das Gerätefenster prüft wiederkehrend, welche Profile einsatzbereit sind.

Der Browser verwendet einen kurzlebigen Einmalcode mit PKCE. Die App speichert ausschließlich Gerätekennung und Geräteschlüssel in ihrem privaten Datenverzeichnis (0700, Gerätedatei 0600). Beim Flatpak liegt es unter `~/.var/app/com.vastgrasp.LocalAI/data/vastgrasp-device/`. Pilot und Staging verwenden separate Schlüssel. Unter „Meine Geräte“ kannst du den Zugriff widerrufen. Beim nächsten bestätigten HTTP 401 verwirft die App den widerrufenen Schlüssel und bietet **Erneut koppeln** an. Netzwerk- und Dienstausfälle übersteht die bestehende Kopplung. Deinstalliere die App über die Softwareverwaltung.

Flatpak prüft Pakete und Updates gegen den Linux-Releaseschlüssel. Den ersten Vertrauensanker erhält die Softwareverwaltung mit der über HTTPS geladenen Installerdatei. Öffentlicher Fingerabdruck: `781E BBEF CE33 5EB9 6508 25E8 3C49 6CCF 853C CB74`. [Öffentlicher Schlüssel](packaging/linux/release-key.asc) · [Videoanleitung](https://vastgrasp.com/#lokale-ki)

Die Pakete für Windows x64 und macOS (Apple Silicon und Intel) enthalten eine eigene Python-Laufzeit und einen CPU-Encoder. Beim ersten Start öffnet sich die Gerätekopplung im Standardbrowser. Im Gerätefenster kannst du die Arbeit pausieren oder beenden. Das Windows-Paket kodiert mit FFmpeg 9.1 und libx264. Windows speichert die Kopplung in der Windows-Anmeldeinformationsverwaltung, macOS im privaten Benutzerverzeichnis unter `~/Library/Application Support/vastgrasp-device/`. Kurze CPU-Szenen benötigen auf beiden Systemen kein KI-Modell. Die öffentlichen Downloads folgen nach nativer Installationsprüfung und Herausgebersignatur. [Paketbau und Abnahme](packaging/README.md)

Unter Windows öffnet sich das Gerätefenster nach der Installation von selbst. Die Einrichtung richtet sich nach der Hardware: CPU-Szenen sind sofort bereit. Hat der Rechner eine NVIDIA-Grafikkarte mit mindestens 8 GiB Speicher, installiert die App bei Bedarf Ollama (signierter Hersteller-Installer, ohne Rückfrage) und lädt das Textmodell `qwen2.5:7b` (rund 5 GB), sobald RAM-, GPU- und Speicherreserven ausreichen. Auf kleineren Rechnern wird nichts heruntergeladen. Den Stand zeigt die Zeile unter dem Verbindungsstatus. Nennt die Plattform für freigegebene Textmodelle eine Bezugsquelle, lädt die App auch diese und behält nur Modelle, deren lokaler Digest zur Freigabe passt. Ist ein vorhandenes fremdes Ollama dafür zu alt, betreibt die App eine eigene Ollama-Laufzeit auf einem eigenen lokalen Port und lässt die vorhandene Installation unverändert.

Nach der Kopplung startet der Windows-Client mit der Windows-Anmeldung und arbeitet im Hintergrund weiter, auch wenn das Gerätefenster geschlossen ist. Das Gerätefenster ist unter Windows ein eigenes Programm (`VastGrasp.exe`, WPF) und unter Linux ein eigenes GTK-Fenster; ein Browser wird nur für die Anmeldung bei der Kopplung geöffnet. Der Startmenü-Eintrag öffnet das Gerätefenster des laufenden Clients erneut. Dort lassen sich das Gerät verbinden und trennen, die Arbeit pausieren (bleibt über einen Neustart erhalten), der Autostart ausschalten und der Client beenden. Unter **Freigaben** legst du mit Schaltern fest, was der Rechner verwenden darf: Prozessor, Grafikkarte, Textmodelle (Ollama) und Bild und Video (ComfyUI), dazu jedes Modell und jeden Workflow einzeln. Das Fenster zeigt nur, was die Hardware des Rechners ausführen kann, und markiert neue Einträge mit **Neu**. Eine Änderung gilt sofort und bleibt gespeichert. Für Abgeschaltetes wird nichts heruntergeladen. Modelle, die VastGrasp zusätzlich freigibt, lädt der Client erst, nachdem du sie im Fenster eingeschaltet hast. Die Plattform kann auf dem Rechner nichts installieren, einschalten oder ausführen. Textmodelle und Workflows, die der Rechner nicht ausführen kann, stehen dort ohne Schalter unter „Nicht für diesen Rechner“. Das Fenster ist deutsch, wenn das System deutsch ist, sonst englisch. Auf einem Laptop laufen Aufträge nur am Netzteil. Textmodelle richtet der Client ab einer NVIDIA-Karte mit 6 GiB ein (unter 8 GiB nur mit 16 GiB Arbeitsspeicher) und bietet sie erst an, wenn ein Probelauf mindestens 6 Token pro Sekunde erreicht. Ohne passende Karte kann ein Windows-Rechner mit 16 GiB Arbeitsspeicher das eingebaute Textmodell auf dem Prozessor rechnen: Der Schalter dafür steht im Gerätefenster und ist aus, bis der Besitzer ihn einschaltet.

## Gekoppeltes Gerät für Generierungsaufträge

Der Paketstand aus diesem Checkout enthält die unten aufgeführten Profile. Der Client prüft die lokalen Dienste vor jeder Abfrage. `vastgrasp --check` im Ubuntu-Paket und `python3 setup.py --check` im Quellpaket geben die verfügbaren Compute- und Entwurfsprofile als JSON aus. Die Prüfung braucht keinen Geräteschlüssel.

Wenn du deine NVIDIA-GPU für V1-Textaufträge einsetzen möchtest, installiere das Modell über den geprüften Download. Führe danach auf dem gekoppelten Rechner `ollama run qwen2.5:7b "Antworte nur mit OK."` und danach `ollama ps` aus. Die Spalte **PROCESSOR** zeigt den tatsächlich verwendeten GPU-Anteil. Bei `100% CPU` prüfe die unterstützte Treiberversion und bei Docker die GPU-Freigabe des Ollama-Containers. [Ollama-Hardwareunterstützung](https://docs.ollama.com/gpu) · [Ollama in Docker](https://docs.ollama.com/docker)

| Profil | Lokaler Dienst | Bereitzustellende Modelle |
|---|---|---|
| `cpu_scene_v1` | Linux, Windows x64 oder macOS mit Paket-Encoder | Kein Modell. Eine PNG-Vorlage ergibt bis zu 180 stumme H.264-Frames. |
| `ollama_text_v1` und Kursentwürfe | Ollama auf Port 11434 | `vastgrasp --install-text-model` |
| `ollama_text_v2` | Ollama ab 0.12.6 auf Port 11434 | Lokal installiertes Modell mit serverseitiger Digest-Freigabe für Flash oder Pro |
| `flux_image_v1` | ComfyUI auf Port 8188 | `diffusion_models/flux-2-klein-4b-fp8.safetensors`, `text_encoders/qwen_3_4b.safetensors`, `vae/flux2-vae.safetensors` |
| `ltx_video_v1` | ComfyUI auf Port 8188 | `diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors`, `text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors`, `vae/ltx-2.5-video-vae-bf16.safetensors`, `vae/ltx-2.5-audio-vae-bf16.safetensors`, `latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` |

Die Dateipfade beziehen sich auf den Modellordner von ComfyUI, im Compose-Paket auf `models/`. Der Client erkennt auch die lokale Video-VAE `vae/ltx-2.5-video-vae-conv-bf16.safetensors`. Verwende die Kernknoten der im Kit festgelegten ComfyUI-Version. Der Betreiber stellt die lizenzierten Modellgewichte selbst bereit. Für einen neuen GPU-Dienst im Quellpaket eignet sich `sh start.sh --service comfyui --nvidia`. Bereits laufende Dienste bleiben über Loopback erreichbar. ComfyUI verwaltet die hochgeladenen Referenzen und die erzeugten Dateien in seinen lokalen Eingabe- und Ausgabeverzeichnissen. Plane dort freien Speicher und die gewünschte Aufbewahrung ein.

Mit `--own` bearbeitet das Gerät ausschließlich eigene Aufträge. `--earn` umfasst auch ausdrücklich freigegebene Fremdaufträge. Fremde erhalten den zugeteilten Prompt und die zugehörigen freigegebenen PNG-Referenzen. Über die Gutschrift entscheidet die Plattform nach Abnahme durch den Koordinator. Die Berechnung verwendet die lokalen Dienste. Das Kit enthält keine Cloud-Buchung.

Für eine einzelne Installation oder einen Container sind Geräteprüfung und einmalige Abfrage getrennt nutzbar. Das zweite Beispiel verwendet eine außerhalb des Repositorys bereitgestellte, lesbar gemountete Secret-Datei. Die Dateivariante lädt keine Modellgewichte nach.

```sh
vastgrasp --check
vastgrasp --own --profile flux_image_v1 --once --secret-file /run/secrets/device-token
```

Nach dem Koppeln fragt das Gerät die freigegebenen Manifest-Digests unter `GET /v1/device/text-models` ab. Es ordnet Flash und Pro automatisch bereits installierten lokalen Ollama-Modellen zu. Für eine bestätigte private Tutorfrage des eigenen Kontos gilt eine eigene Modellfreigabe. Optional legen `VG_OLLAMA_FLASH_MODEL`, `VG_OLLAMA_PRO_MODEL` und `VG_OLLAMA_TUTOR_MODEL` den lokalen Modellnamen für die jeweilige Aufgabe fest. `VG_OLLAMA_MAX_CONTEXT` begrenzt den angebotenen Kontext. Die Plattform prüft den Digest bei der Zuteilung und Abnahme. Die automatische Erkennung lädt keine Modelle herunter.

Ohne `--profile` berücksichtigt der Client alle erkannten Profile einschließlich der bisherigen Kursentwürfe. Ohne `--once` läuft die Abfrage weiter. Für die Testplattform ergänze `--staging`. Das Ubuntu-Paket und den isolierten Container-Test beschreibt die [Paketbauanleitung](packaging/README.md).

## Lastschutz im Linux-Gerätefenster

Die Automatik verarbeitet pro geöffneter Geräteinstallation höchstens einen Auftrag gleichzeitig. Für NVIDIA benötigt sie NVML, für Linux PSI und cgroup v2. Bei mehreren GPUs verwendet sie die eindeutig zuordenbaren Dienstkarten. Für ComfyUI gleicht sie die gemeldete UUID oder eindeutigen Namen und Speicherausbau mit NVML ab. Für einen bereits geladenen Ollama-Runner prüft sie die Zugehörigkeit zum lokalen Dienstprozess. Bei mehrdeutigen Angaben gelten die Grenzen für alle sichtbaren Karten. Für gemeinsam mit anderen Diensten verwendete Rechner empfiehlt sich eine eigene, auf die gewünschte GPU begrenzte Ollama- oder ComfyUI-Instanz. Die lokalen Dienstadressen sind fest auf 127.0.0.1:11434 und 127.0.0.1:8188 begrenzt. Nach zehn durchgehend ruhigen Sekunden darf das Gerät Arbeit annehmen.

| Messwert | Vor Auftragsbeginn | Während der Berechnung |
|---|---|---|
| Freier RAM, einschließlich sichtbarer cgroup-Grenzen | mindestens 4 GiB | mindestens 2 GiB |
| Speicher-PSI, „some avg10“ | unter 1 % | unter 5 % |
| CPU-PSI oder Anteil gedrosselter cgroup-Perioden | unter 10 % | unter 25 % |
| Freier VRAM je sichtbarer Karte | Text 8 GiB, FLUX 10 GiB, LTX 22,25 GiB | mindestens 2 GiB |
| GPU-Temperatur | unter 74 °C | unter 82 °C |
| GPU-Fremdlast | unter 20 % | unter 40 % |

Für CPU-Szenen gelten eigene Grenzen. Die Aufnahme erfordert 2 GiB verfügbaren RAM und 64 MiB freien temporären Speicher. Während der Ausführung muss mindestens 1 GiB RAM frei bleiben. Der Encoder nutzt bis zu zwei CPU-Kerne, höchstens 768 MiB virtuellen Adressraum und 60 CPU-Sekunden. Nach 90 Sekunden Laufzeit bricht der Client ab. CPU-Szenen benötigen keine NVIDIA-Messwerte.

Der native LTX-2.5-Testclip auf einer RTX 3090 hatte 512 × 384 Pixel und 49 Frames. ComfyUI meldete für das dynamisch geladene INT8-Diffusionsmodell 20.484 MiB. Die Startschwelle von 22.784 MiB enthält dafür rund 2,25 GiB Reserve und lässt Platz für Treiber und Desktop einer nominellen 24-GiB-Karte. Die gestagte Modellgröße ist keine Spitzenverbrauchsmessung. Bei längeren Clips und höherer Auflösung greift dieselbe laufende Notbremse.

Auf einer einzelnen GPU zählt bereits vom lokalen Qwen-Modell belegter VRAM beim Start zum Textmodellbudget. 2 GiB müssen frei bleiben. Bei unklarer Prozesszuordnung gilt die gesamte GPU-Last als Fremdlast. Fehlende Pflichtmesswerte, ein ausgelasteter Rechner oder eine Benutzerpause stoppen den lokalen Auftragsprozess. Er beendet damit seine Ollama-Verbindung und Heartbeats. Bei ComfyUI fordert der Client den Abbruch ausschließlich für die von ihm erzeugte Prompt-ID an. Vor Medienaufträgen prüft er die leere Queue, CUDA und den gezielten Abbruchendpunkt. Die Plattform kann einen unterbrochenen Auftrag nach Lease-Ablauf erneut vergeben.

**Grenzen des Schutzes.** 768 MiB virtueller Adressraum, 300 CPU-Sekunden (hart 305) und 30 Minuten Laufzeit begrenzen den Auftragsprozess. Die separaten Modelldienste verwalten ihren eigenen Speicher. Die App setzt für Ollama zwei CPU-Threads und Batchgröße 128 und fragt im Betrieb etwa sekündlich nach Messwerten. VRAM-Spitzen zwischen zwei Messungen, bereits gestartete GPU-Kernel, der Speicher des Modellcaches und die tatsächliche Reaktionszeit eines Modelldienstes lassen sich so nicht hart begrenzen. Gleichzeitige Fremdanfragen im selben Inferenzprozess lassen sich auf der GPU nicht sicher voneinander trennen. Der Client sendet keinen globalen GPU-Reset, Prozess-Kill an einen Modelldienst oder globalen ComfyUI-Interrupt. Für harte Dienst-RAM-/CPU-Grenzen muss der Betreiber sie am Modelldienst bzw. dessen Container setzen. Ohne unterstützte Telemetrie bleibt der Desktop gekoppelt und pausiert.

Für automatisierte Bestandsinstallationen behalten die expliziten Betriebsarten `--own` und `--earn` ihre Bedienung mit Secret-Datei und ihrem eigenen Modellserver. Diese betreibergeführten CLI-Modi verwenden die bisherigen Auftrags- und Wire-Limits; der oben beschriebene Linux-Sensorwächter gehört zum grafischen Automatikbetrieb. Für die Browserkopplung des Testsystems startet `vastgrasp --staging` dasselbe Fenster.

Nach jeder erfolgreichen oder abgebrochenen aktiven Fremdberechnung zeigt das Fenster **Erholung nach Fremdauftrag**. Die früheste nächste Annahme liegt eine halbe gemessene Inferenzdauer später, maximal 15 Minuten. Vier Minuten Fremdarbeit ergeben zwei Minuten Erholung. Leere Abfragen, eigene Aufträge und Uploadzeiten zählen nicht als Fremdarbeit. Der Zeitpunkt bleibt beim regulären Beenden und Wiederöffnen erhalten. Die Sensorprüfung läuft während der Erholung weiter.

## Workflows aus dem Quellcode ausführen

Lade die [Quelldateien als ZIP](https://github.com/fleemann/vastgrasp-local-ai/archive/refs/heads/main.zip) herunter und entpacke es. Für die Bestandsprüfung brauchst du Python 3. Wenn du einen neuen Modellserver einrichten möchtest, brauchst du zusätzlich Docker mit Compose, unter Windows Docker Desktop mit Linux-Containern.

- **Windows** · Doppelklicke auf `start.cmd`.
- **Linux oder macOS** · Öffne im entpackten Ordner ein Terminal und führe `sh start.sh` aus.

Der Start ohne Argumente prüft mit Python 3 die vorhandenen Dienste und den lokalen CPU-Encoder. Ohne Python weist der Starter auf den nativen Installer hin. Einen gewünschten Dienst startest du gezielt mit `--service ollama` oder `--service comfyui`. Für neue GPU-Container ergänze `--nvidia`, zum Beispiel `sh start.sh --service comfyui --nvidia` oder `start.cmd --service comfyui --nvidia`.

**Textmodell für den Beispielworkflow laden** (mehrere GB):

```sh
docker compose exec ollama ollama pull llama3.2:3b
```

Bei einem bereits nativ installierten Ollama genügt `ollama pull llama3.2:3b`. Für den Bildworkflow lege einen kompatiblen SD-1.5-Checkpoint im Safetensors-Format unter `models/checkpoints/` ab und trage seinen Dateinamen in `workflows/kursbild.json` ein. Bei einem bereits laufenden ComfyUI verwende dessen Checkpoint-Ordner. Die Bildoberfläche liegt unter <http://127.0.0.1:8188>. Die Docker-Dienste lassen sich im Paketordner mit `docker compose stop` anhalten und mit `docker compose start` wieder starten. Modelle und Ergebnisse bleiben dabei erhalten.

## Textmodell manuell starten

1. Installiere [Ollama für dein Betriebssystem](https://ollama.com/download). Starte die Anwendung. Unter Linux kannst du den Dienst alternativ mit `ollama serve` im Terminal starten, wenn er noch nicht läuft.
2. Lade ein Modell, zum Beispiel mit `ollama pull llama3.2:3b`. Der erste Download benötigt Internetzugang und mehrere GB Speicher. Prüfe vor der Weitergabe generierter Inhalte die Lizenz deines Modells.
3. Teste die Installation mit `ollama run llama3.2:3b`. Schreibe zum Beispiel „Erstelle drei Lernziele zum Thema Funktionen“. Beende die Unterhaltung mit `/bye`.
4. Für den reproduzierbaren Beispielaufruf öffne ein Terminal im entpackten Paket. Unter Linux oder macOS führe den folgenden Befehl aus. Unter Windows verwende dafür `curl.exe`.

```sh
curl --fail-with-body http://127.0.0.1:11434/api/chat -H "Content-Type: application/json" --data-binary @workflows/kursentwurf.json
```

Die Antwort steht in `message.content`. Ändere Thema, Sprache und Zielgruppe in der JSON-Datei. Mit `ollama list` siehst du installierte Modellnamen. [Ollama-API](https://docs.ollama.com/api/chat)

## Ein Bild für einen Kurs erzeugen

Installiere [ComfyUI nach der offiziellen Anleitung](https://docs.comfy.org/installation). Installiere ein für deine Hardware und Nutzung lizenziertes Stable-Diffusion-1.5-Checkpointmodell im Ordner `models/checkpoints`. Öffne ComfyUI, wähle das Modell und ersetze in `workflows/kursbild.json` den Wert von `ckpt_name` durch dessen exakten Dateinamen.

Sende den Workflow an den lokalen Server. Passe den Port an die Adresse an, die ComfyUI beim Start anzeigt.

```sh
curl --fail-with-body http://127.0.0.1:8188/prompt -H "Content-Type: application/json" --data-binary @workflows/kursbild.json
```

Bei Erfolg erhältst du eine `prompt_id`. Öffne anschließend in ComfyUI den Ausgabeverlauf. Das Bild wird unter `output` gespeichert. Der Workflow verwendet eingebaute Knoten.

## Verbindung und Konto

Lass die Modelle an die lokale Loopback-Adresse gebunden. Beide Beispiele laufen ohne freigegebenen Routerport und ohne Übermittlung deiner Eingabe an VastGrasp. Für dein Plattformkonto verwende den Anmeldedialog in VastGrasp. Trage dort erhaltene Sitzungsdaten niemals in eine Workflowdatei ein. Diese lokalen Beispielaufrufe verbuchen keine Tokens. Mit dem unten beschriebenen Bereitstellungsmodus kannst du im Pilotbetrieb zugewiesene Kursentwürfe übernehmen und bei Abnahme Credits erhalten.

[Beschreibung der Schnittstellen](interfaces/README.md)

## Kursentwürfe für andere Konten erstellen

Für **vastgrasp.com** öffne ein Terminal im entpackten Verzeichnis und starte unter Linux oder macOS `sh start.sh --earn`, unter Windows `start.cmd --earn`. Für die getrennte Testumgebung ergänze `--staging`. Dieser Modus benötigt Python 3. Ein vorhandenes Ollama wird weiterverwendet. Für die bisherigen Kursentwürfe benötigt es das installierte Modell `qwen2.5:7b`. Einen neuen GPU-Dienst richtest du ausdrücklich mit `--service ollama --nvidia` oder `--service comfyui --nvidia` ein.

Dein Konto braucht die Freigabe „Eigene Geräte“ im Adminbereich. Melde dich im angezeigten Webchat an, öffne **Meine Geräte**, kopple deinen Rechner und gib den einmaligen Schlüssel im Terminal ein. Er bleibt für diesen Start im Arbeitsspeicher. Der Client holt freigegebene Kursthemen ab, solange er läuft. Mit Strg+C beendest du die Bereitstellung. In **Meine Geräte** kannst du einen Schlüssel widerrufen. Für einen späteren Start verwende deinen im Passwortmanager verwahrten Schlüssel oder kopple den Rechner neu.

Ein anderes Konto mit der Freigabe „Kursentwürfe auf eigenen oder freigegebenen Rechnern bestellen“ oder mit Erstellrecht kann im Chat „Kursentwurf: Grundlagen der Statistik“ eingeben und „Kursentwurf starten“ drücken. VastGrasp übernimmt die Zuteilung. Nur das eingegebene Thema geht an einen fremden Rechner. Nach der Abgabe sieht der Besteller drei Kapitel mit Lernzielen, Beispielen und Kontrollfragen. Bei der Abnahme bucht VastGrasp die serverseitig gezählten Tokens der Textfelder, höchstens 1200 je Entwurf. Rund 80 Prozent erhält der Anbieter, der Rest geht auf das Förderkonto. Nach der Reservierung bleiben 24 Stunden für die Abnahme. Lehnt der Besteller den eingereichten Entwurf ab oder verstreicht die Frist, wird die Reservierung zurückgegeben. In beiden Fällen erhält der Anbieter keine Credits. Das bloße Bereithalten eines Rechners verdient keine Credits.

## Eigene Aufträge lokal rechnen

Kopple den Rechner unter „Meine Geräte“ und starte im entpackten Paket `sh start.sh --own` (Linux/macOS) oder `start.cmd --own` (Windows). Gib den Geräteschlüssel im Terminal ein. Im Webchat startest du den Kursentwurf. VastGrasp teilt ihn automatisch einem freien eigenen Rechner zu. Ist keiner verfügbar, wartet das Thema auf einen freigegebenen Rechner. Wenn mehrere eigene Rechner in diesem Modus verbunden sind, übernimmt einer den Auftrag. Ein ausgeschalteter Rechner kann den Auftrag später innerhalb der Reservierungsfrist abholen. Im Modus `--own` bearbeitet dein Gerät ausschließlich eigene Themen. Eigene Rechenarbeit kostet und verdient null Credits. Mit `--once` beendet sich der Client nach einer Abfrage oder einem Auftrag.

Ein mit `--earn` gestarteter Client fragt zuerst nach Aufträgen des eigenen Kontos und anschließend nach freigegebenen Aufträgen anderer Konten. Sobald die gemeinsame Warteschlange voraussichtlich oder tatsächlich mehr als eine Minute Wartezeit verursacht, zeigt der Webchat Alternativen an.
