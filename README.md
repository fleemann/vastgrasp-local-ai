# VastGrasp · Lokale KI

Mit diesem Paket kannst du Kursentwürfe erstellen und deinen Rechner für Text-, Bild- und Videoaufträge koppeln. Es enthält Installationsanleitungen, zwei Beispielworkflows und die lokalen HTTP-Schnittstellen. Zum Ausprobieren brauchst du kein VastGrasp-Konto.

## Installation

Unter Linux x86-64 öffnest du den [VastGrasp-Installer](https://vastgrasp.com/downloads/VastGrasp.flatpakref) mit einer Flatpak-fähigen Softwareverwaltung und bestätigst die Installation. Den Client findest du im Anwendungsmenü unter **VastGrasp Lokale KI**. Flatpak installiert die Python-Laufzeit. Zum Rechnen muss [Ollama](https://ollama.com/download) auf demselben Rechner laufen. Der Client öffnet ausgehende Verbindungen und benötigt weder Zugriff auf deine persönlichen Dateien noch den Docker-Socket.

Alternativ kannst du den gleichen signierten Installer aus dem Terminal starten:

```sh
flatpak install --user --from https://vastgrasp.com/downloads/VastGrasp.flatpakref
flatpak run com.vastgrasp.LocalAI
```

Wähle beim Start **1** für eigene Aufträge oder **2**, um auch freigegebene Aufträge anderer Konten zu bearbeiten. Melde dich auf VastGrasp an, kopple den Rechner unter „Meine Geräte“ und füge den Schlüssel bei der verdeckten Abfrage ein. Dafür muss dein Konto die Gerätefreigabe haben. Das Modell benötigt beim ersten Start mehrere GB. Mit Strg+C kannst du den Client beenden und unter „Meine Geräte“ den Schlüssel widerrufen. Deinstalliere die Anwendung in der Softwareverwaltung oder mit `flatpak uninstall --user com.vastgrasp.LocalAI`.

Flatpak prüft Pakete und Updates gegen den Linux-Releaseschlüssel. Den ersten Vertrauensanker erhält die Softwareverwaltung mit der über HTTPS geladenen Installerdatei. Öffentlicher Fingerabdruck: `781E BBEF CE33 5EB9 6508 25E8 3C49 6CCF 853C CB74`. [Öffentlicher Schlüssel](packaging/linux/release-key.asc) · [Videoanleitung](https://vastgrasp.com/#lokale-ki)

Für Windows ist ein MSI für x64 vorbereitet. Für macOS ist der Paketbau vorbereitet. Die Downloadlinks erscheinen nach der jeweiligen nativen Signaturprüfung und Installationsabnahme.

## Gekoppeltes Gerät für Generierungsaufträge

Der Paketstand aus diesem Checkout enthält die drei Profile unten. Der Client prüft die lokalen Dienste vor jeder Abfrage. `vastgrasp --check` im Ubuntu-Paket und `python3 setup.py --check` im Quellpaket geben die verfügbaren Compute- und Entwurfsprofile als JSON aus. Die Prüfung braucht keinen Geräteschlüssel.

Wenn du deine NVIDIA-GPU für Textaufträge einsetzen möchtest, führe auf dem gekoppelten Rechner einmal `ollama run qwen2.5:7b "Antworte nur mit OK."` und danach `ollama ps` aus. Die Spalte **PROCESSOR** zeigt den tatsächlich verwendeten GPU-Anteil. Bei `100% CPU` prüfe die unterstützte Treiberversion und bei Docker die GPU-Freigabe des Ollama-Containers. [Ollama-Hardwareunterstützung](https://docs.ollama.com/gpu) · [Ollama in Docker](https://docs.ollama.com/docker)

| Profil | Lokaler Dienst | Bereitzustellende Modelle |
|---|---|---|
| `ollama_text_v1` und Kursentwürfe | Ollama auf Port 11434 | `ollama pull qwen2.5:7b` |
| `flux_image_v1` | ComfyUI auf Port 8188 | `diffusion_models/flux-2-klein-4b-fp8.safetensors`, `text_encoders/qwen_3_4b.safetensors`, `vae/flux2-vae.safetensors` |
| `ltx_video_v1` | ComfyUI auf Port 8188 | `diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors`, `text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors`, `vae/ltx-2.5-video-vae-bf16.safetensors`, `vae/ltx-2.5-audio-vae-bf16.safetensors`, `latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` |

Die Dateipfade beziehen sich auf den Modellordner von ComfyUI, im Compose-Paket auf `models/`. Der Client erkennt auch die lokale Video-VAE `vae/ltx-2.5-video-vae-conv-bf16.safetensors`. Verwende die Kernknoten der im Kit festgelegten ComfyUI-Version. Der Betreiber stellt die lizenzierten Modellgewichte selbst bereit. Für einen neuen GPU-Dienst im Quellpaket eignet sich `sh start.sh --service comfyui --nvidia`. Bereits laufende Dienste bleiben über Loopback erreichbar. ComfyUI verwaltet die hochgeladenen Referenzen und die erzeugten Dateien in seinen lokalen Eingabe- und Ausgabeverzeichnissen. Plane dort freien Speicher und die gewünschte Aufbewahrung ein.

Mit `--own` bearbeitet das Gerät ausschließlich eigene Aufträge. `--earn` umfasst auch ausdrücklich freigegebene Fremdaufträge. Fremde erhalten den zugeteilten Prompt und die zugehörigen freigegebenen PNG-Referenzen. Über die Gutschrift entscheidet die Plattform nach Abnahme durch den Koordinator. Die Berechnung verwendet die lokalen Dienste. Das Kit enthält keine Cloud-Buchung.

Für eine einzelne Installation oder einen Container sind Geräteprüfung und einmalige Abfrage getrennt nutzbar. Das zweite Beispiel verwendet eine außerhalb des Repositorys bereitgestellte, lesbar gemountete Secret-Datei. Die Dateivariante lädt keine Modellgewichte nach.

```sh
vastgrasp --check
vastgrasp --own --profile flux_image_v1 --once --secret-file /run/secrets/device-token
```

Ohne `--profile` berücksichtigt der Client alle erkannten Profile einschließlich der bisherigen Kursentwürfe. Ohne `--once` läuft die Abfrage weiter. Für die Testplattform ergänze `--staging`. Das Ubuntu-Paket und den isolierten Container-Test beschreibt die [Paketbauanleitung](packaging/README.md).

## Workflows aus dem Quellcode ausführen

Lade die [Quelldateien als ZIP](https://github.com/fleemann/vastgrasp-local-ai/archive/refs/heads/main.zip) herunter und entpacke es. Für neue Dienste brauchst du Docker mit Compose, unter Windows Docker Desktop mit Linux-Containern. Starte Docker und dann den Installer.

- **Windows** · Doppelklicke auf `start.cmd`.
- **Linux oder macOS** · Öffne im entpackten Ordner ein Terminal und führe `sh start.sh` aus.

Ist Python 3 installiert, erkennt der Installer ein bereits laufendes Ollama oder ComfyUI und verwendet es weiter. Ohne Python startet Docker beide Dienste und benötigt dafür freie Ports 11434 und 8188. Für einen Rechner mit NVIDIA-GPU und eingerichtetem Docker-GPU-Zugriff ergänze beim ersten Start `--nvidia`. Unter Windows funktioniert das im Terminal mit `start.cmd --nvidia`, unter Linux mit `sh start.sh --nvidia`. Die Grundeinstellung nutzt die CPU. Mit `--service ollama` oder `--service comfyui` installierst du nur einen Dienst. Plane für die Software mehrere GB Download und freien Speicher ein. Beim ersten Start baut Docker das ComfyUI-Image. Der Befehl meldet für jeden Dienst seine geprüfte API-Adresse.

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

Für **vastgrasp.com** öffne ein Terminal im entpackten Verzeichnis und starte unter Linux oder macOS `sh start.sh --earn`, unter Windows `start.cmd --earn`. Für die getrennte Testumgebung ergänze `--staging`. Dieser Modus benötigt Python 3. Ein vorhandenes Ollama wird weiterverwendet. Beim ersten Einsatz lädt der Client bei Bedarf das Modell `qwen2.5:7b` (mehrere GB). Für GPU-Container bei der ersten Einrichtung zusätzlich `--nvidia` angeben.

Dein Konto braucht die Freigabe „Eigene Geräte“ im Adminbereich. Melde dich im angezeigten Webchat an, öffne **Meine Geräte**, kopple deinen Rechner und gib den einmaligen Schlüssel im Terminal ein. Er bleibt für diesen Start im Arbeitsspeicher. Der Client holt freigegebene Kursthemen ab, solange er läuft. Mit Strg+C beendest du die Bereitstellung. In **Meine Geräte** kannst du einen Schlüssel widerrufen. Für einen späteren Start verwende deinen im Passwortmanager verwahrten Schlüssel oder kopple den Rechner neu.

Ein anderes Konto mit der Freigabe „Kursentwürfe auf eigenen oder freigegebenen Rechnern bestellen“ oder mit Erstellrecht kann im Chat „Kursentwurf: Grundlagen der Statistik“ eingeben und „Kursentwurf starten“ drücken. VastGrasp übernimmt die Zuteilung. Nur das eingegebene Thema geht an einen fremden Rechner. Nach der Abgabe sieht der Besteller drei Kapitel mit Lernzielen, Beispielen und Kontrollfragen. Bei der Abnahme bucht VastGrasp die serverseitig gezählten Tokens der Textfelder, höchstens 1200 je Entwurf. Rund 80 Prozent erhält der Anbieter, der Rest geht auf das Förderkonto. Nach der Reservierung bleiben 24 Stunden für die Abnahme. Lehnt der Besteller den eingereichten Entwurf ab oder verstreicht die Frist, wird die Reservierung zurückgegeben. In beiden Fällen erhält der Anbieter keine Credits. Das bloße Bereithalten eines Rechners verdient keine Credits.

## Eigene Aufträge lokal rechnen

Kopple den Rechner unter „Meine Geräte“ und starte im entpackten Paket `sh start.sh --own` (Linux/macOS) oder `start.cmd --own` (Windows). Gib den Geräteschlüssel im Terminal ein. Im Webchat startest du den Kursentwurf. VastGrasp teilt ihn automatisch einem freien eigenen Rechner zu. Ist keiner verfügbar, wartet das Thema auf einen freigegebenen Rechner. Wenn mehrere eigene Rechner in diesem Modus verbunden sind, übernimmt einer den Auftrag. Ein ausgeschalteter Rechner kann den Auftrag später innerhalb der Reservierungsfrist abholen. Im Modus `--own` bearbeitet dein Gerät ausschließlich eigene Themen. Eigene Rechenarbeit kostet und verdient null Credits. Mit `--once` beendet sich der Client nach einer Abfrage oder einem Auftrag.

Ein mit `--earn` gestarteter Client fragt zuerst nach Aufträgen des eigenen Kontos und anschließend nach freigegebenen Aufträgen anderer Konten. Sobald die gemeinsame Warteschlange voraussichtlich oder tatsächlich mehr als eine Minute Wartezeit verursacht, zeigt der Webchat Alternativen an.
