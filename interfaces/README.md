# Lokale Schnittstellen

| Dienst | Aufruf | Ergebnis |
|---|---|---|
| Ollama | GET /api/tags | Installierte Modelle im Array models |
| Ollama | POST /api/chat | Bei stream=false ein JSON-Objekt mit message.content und done |
| ComfyUI | GET /object_info/CheckpointLoaderSimple | Verfügbare Checkpoints |
| ComfyUI | POST /prompt | prompt_id bei angenommener Ausführung oder Validierungsfehler |
| ComfyUI | GET /history/{prompt_id} | Ausgabedateien und Status der angeforderten Ausführung |

Ein erfolgreicher lokaler Aufruf bestätigt keine Leistung für das Tokenkonto. Dafür braucht es einen zuvor von der Plattform zugewiesenen und anschließend geprüften Auftrag.

## Kursentwürfe über ein gekoppeltes Gerät

Der Client verbindet sich per HTTPS mit der in `draft_device.py` angegebenen Pilot- oder Staging-API. Jede Anfrage trägt den widerrufbaren Geräteschlüssel im HTTP-Header `Authorization` als Bearer-Token. Der Rechner braucht nur ausgehende Verbindungen.

| Schritt | Aufruf | Antwort |
|---|---|---|
| Nächsten Auftrag suchen | `GET /v1/device/jobs/next?profiles=ollama_draft_v1` | `job` enthält die Kennung und das Profil oder ist `null`. |
| Auftrag übernehmen | `POST /v1/device/jobs/{job_id}/accept` mit `{"profiles":["ollama_draft_v1"]}` | Die Zuteilung enthält das freigegebene Thema, `attempt_id` und die Frist `deadline`. |
| Entwurf abgeben | `POST /v1/device/attempts/{attempt_id}/result` | `received` bestätigt die Abgabe. `tokens` enthält die vom Server gezählte Textmenge. |

Die Abgabe enthält genau drei Einträge in `chapters`. Jeder Eintrag enthält die Textfelder `title`, `objective`, `example`, `question` und `answer`. Nach einer unterbrochenen Übertragung kann das Gerät dieselbe Abgabe mit derselben Zuteilung erneut senden. Die prüfende Person sieht den Entwurf und die zugehörigen Credits im Chat. Erst ihre Abnahme löst die Buchung aus.

Eigene Berechnungen verwenden dieselben drei Geräteschnittstellen mit dem Profil `ollama_own_draft_v1`. Der Dienst gleicht das Konto des Geräts bei Suche und Übernahme mit dem Besteller ab. Die Angebotsart `ollama_own_draft` verlangt `share_topic: false`. Fremdaufträge verwenden `ollama_draft` mit `share_topic: true`. Der Webchat verwendet `ollama_auto_draft` mit `share_topic: true`. Seine Zuteilung bevorzugt freie eigene Geräte und wechselt bei Bedarf unter derselben Auftragskennung in die gemeinsame Warteschlange. Erst die fremde Übernahme reserviert die Tokens. Der Server prüft den Vorrang und die Deckung nochmals bei jeder Übernahme.

## Generierungsaufträge am gekoppelten Gerät

Der Client meldet über `POST /v1/device/compute/next` die erkannten `profiles` und `own_only`. Ein Angebot enthält `task_id`, `profile` und `credits`. Erst `POST /v1/device/compute/{task_id}/claim` liefert `attempt_id`, `deadline`, die flache `spec` und die geordneten `inputs`. Der Client verarbeitet jeweils einen Auftrag und erneuert die Zuteilung während Berechnung und Übertragung über `/{attempt_id}/heartbeat` unter demselben Compute-Endpunkt.

| Parameter | Gerätegrenze |
|---|---|
| Bild und Video | Breite und Höhe je 256–1920, Vielfache von 16. Bild bis 1920 × 1088 Pixel Fläche, Video bis 1280 × 736 Pixel Fläche. Seed von 0 bis 2⁵³−1. |
| FLUX | Bis zu drei PNGs in der Reihenfolge der Zuteilung. Höchstens 16 MiB pro Referenz und PNG-Ergebnis. |
| LTX | Genau ein PNG. 9–289 Frames in Schritten von acht, 1–30 fps, höchstens zwölf Sekunden nach der Formel `frames - 1 <= fps * 12`. Das zweistufige Modell rundet beide Ausgabemaße auf Vielfache von 64 ab. Höchstens 64 MiB MP4. |
| Ollama | 1–64 Nachrichten der Rollen system, user, assistant. Je Nachricht maximal 65.536 Zeichen, insgesamt 96 KiB UTF-8. Temperatur 0–2, `max_tokens` 1–16.384, `json_mode` boolesch. UTF-8-Ausgabe bis `min(256 KiB, 256 + 32 × max_tokens)` Bytes. |

Für jede PNG-Referenz prüft das Gerät Größe, SHA-256, Abmessungen und PNG-Chunks und übergibt das Einzelbild unter einem lokal erzeugten Namen an ComfyUI. Der Auftrag bestimmt weder Modelle noch Dateinamen, Knoten oder Netzwerkziele. Die Modelleingaben stammen aus `spec`. Bei FLUX und LTX sind `prompt` auf 16.000 und beim Video `negative` auf 8.000 Zeichen begrenzt.

Die Ergebnisbeschreibung an `POST /v1/device/compute/{attempt_id}/upload` enthält `size`, `sha256` und `media_type`. Der Client überträgt genau diese Bytes per PUT und sendet anschließend `{}` an `/{attempt_id}/submit`. Dienstfehler und verlorene Antworten führen bei wiederholbaren Schritten zu begrenzten Wiederholungen für denselben Versuch. Das Ergebnis bleibt bis zur Prüfung und Abnahme beim Koordinator offen.

Speicheranfragen verwenden eigene HTTP-Anfragen ohne Gerätebearer, Proxy und Weiterleitungen. Zulässig sind längengebundene PUTs und GETs für den konkreten Objektschlüssel im fest hinterlegten R2-Ursprung oder beim signierten Einzelobjekt-Adapter des gewählten API-Ursprungs. Die Profile geben ausschließlich PNG, MP4 und UTF-8-Text ab. Die Ausgabedekodierung und fachliche Prüfung vor Freigabe liegen beim nativen Koordinator.
