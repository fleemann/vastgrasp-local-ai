# Lokale Schnittstellen

| Dienst | Aufruf | Ergebnis |
|---|---|---|
| Ollama | GET /api/tags | Installierte Modelle im Array models |
| Ollama | POST /api/chat | Bei stream=false ein JSON-Objekt mit message.content und done |
| ComfyUI | GET /object_info/CheckpointLoaderSimple | Verfügbare Checkpoints |
| ComfyUI | POST /prompt | prompt_id bei angenommener Ausführung oder Validierungsfehler |
| ComfyUI | GET /history/{prompt_id} | Ausgabedateien und Status der angeforderten Ausführung |

Ein erfolgreicher lokaler Aufruf bestätigt keine Leistung für das Tokenkonto. Dafür braucht es einen zuvor von der Plattform zugewiesenen und anschließend geprüften Auftrag.
