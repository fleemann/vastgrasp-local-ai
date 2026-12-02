# VastGrasp · Lokale KI

Mit diesem Paket kannst du einen Kursentwurf auf deinem Rechner erzeugen. Es enthält Installationsanleitungen, zwei Beispielworkflows und die lokalen HTTP-Schnittstellen. Zum Ausprobieren brauchst du kein VastGrasp-Konto.

## Schnellstart

Lade das [Installationspaket als ZIP](https://github.com/fleemann/vastgrasp-local-ai/archive/refs/heads/main.zip) herunter und entpacke es. Für neue Dienste brauchst du Docker mit Compose, unter Windows Docker Desktop mit Linux-Containern. Starte Docker und dann den Installer.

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

Lass die Modelle an die lokale Loopback-Adresse gebunden. Beide Beispiele laufen ohne freigegebenen Routerport und ohne Übermittlung deiner Eingabe an VastGrasp. Für dein Plattformkonto verwende den Anmeldedialog in VastGrasp. Trage dort erhaltene Sitzungsdaten niemals in eine Workflowdatei ein. Diese lokalen Beispielaufrufe verbuchen keine Tokens. Die Verteilung bezahlter Rechenaufträge ist ein späterer Plattformschritt.

[Beschreibung der Schnittstellen](interfaces/README.md)
