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
