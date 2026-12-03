"""Contribute structured course drafts through outbound requests to VastGrasp."""

import getpass
import json
import re
import sys
import time
import warnings
from http.client import IncompleteRead
from urllib import error, request

MODEL = "qwen2.5:7b"
PROFILE = "ollama_draft_v1"
OWN_PROFILE = "ollama_own_draft_v1"
ORIGINS = {
    "pilot": "https://pilot-api-production-64ac24a3.up.railway.app",
    "staging": "https://library-api-production-7a2e5fae.up.railway.app",
}
SITES = {"pilot": "https://vastgrasp.com", "staging": "https://vastgrasp-web-production.up.railway.app"}
FIELDS = ("title", "objective", "example", "question", "answer")
CHAPTER = {
    "type": "object",
    "properties": {k: {"type": "string"} for k in FIELDS},
    "required": list(FIELDS),
    "additionalProperties": False,
}
FORMAT = {
    "type": "object",
    "properties": {"chapters": {"type": "array", "items": CHAPTER, "minItems": 3, "maxItems": 3}},
    "required": ["chapters"],
    "additionalProperties": False,
}


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange(url, body=None, token=None, timeout=25):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers)
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=timeout) as reply:
        data = reply.read(262145)
        if len(data) > 262144:
            raise ValueError("Antwort ist zu groß.")
        return json.loads(data)


def ensure_model():
    api = "http://127.0.0.1:11434/api/"
    if MODEL not in {m["name"] for m in exchange(api + "tags")["models"]}:
        print("Lade das lokale Textmodell " + MODEL + " (mehrere GB).", flush=True)
        exchange(api + "pull", {"model": MODEL, "stream": False}, timeout=1800)


def generate(topic):
    system = (
        "Erstelle einen fachlich richtigen deutschen Kursentwurf für Anfänger zum genannten Thema. "
        "Genau drei aufeinander aufbauende Kapitel. Pro Kapitel: Titel, konkretes Lernziel, "
        "ein anschauliches Beispiel, eine dazu passende Kontrollfrage und die Musterantwort. "
        "Je Feld ein kurzer Satz. Antworte im vorgegebenen JSON-Format."
    )
    body = {
        "model": MODEL,
        "stream": False,
        "format": FORMAT,
        "options": {"temperature": 0.2, "num_predict": 1500},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": topic}],
    }
    row = exchange("http://127.0.0.1:11434/api/chat", body, timeout=220)
    if row.get("done") is not True or row.get("done_reason") == "length":
        raise ValueError("Ollama hat den Entwurf nicht vollständig ausgegeben.")
    return json.loads(row["message"]["content"])


def one(origin, token, profile=PROFILE):
    if origin not in ORIGINS.values():
        raise ValueError("Unbekannte Plattform.")
    base = origin + "/v1/device/"
    job = exchange(base + "jobs/next?profiles=" + profile, token=token)["job"]
    if job is None:
        return False
    if job["profile"] != profile or not re.fullmatch(r"job_[A-Za-z0-9_-]{1,116}", job["job_id"]):
        raise ValueError("Unbekannter Auftrag.")
    accepted = exchange(base + "jobs/" + job["job_id"] + "/accept", {"profiles": [profile]}, token)
    attempt = accepted["attempt_id"]
    if (
        accepted.get("profile") != profile
        or accepted.get("job_id") != job["job_id"]
        or not re.fullmatch(r"att_[A-Za-z0-9_-]{1,116}", attempt)
        or not isinstance(accepted.get("topic"), str)
        or not 1 <= len(accepted["topic"]) <= 180
    ):
        raise ValueError("Ungültige Zuteilung.")
    print("Auftrag angenommen. Ollama erstellt den Entwurf.", flush=True)
    result = generate(accepted["topic"])
    for delay in (0, 2, 5, 10):
        time.sleep(delay)
        try:
            receipt = exchange(base + "attempts/" + attempt + "/result", result, token)
            break
        except error.HTTPError as exc:
            if exc.code < 500 and exc.code != 429 or delay == 10:
                raise
        except (error.URLError, ConnectionError, TimeoutError, IncompleteRead):
            if delay == 10:
                raise
    if receipt.get("received") is not True:
        raise ValueError("Abgabe nicht bestätigt.")
    note = "Eigener Auftrag · 0 Credits." if profile == OWN_PROFILE else "Gutschrift nach Abnahme."
    print(
        f"Entwurf abgegeben. {receipt['tokens']} geprüfte Ausgabetokens. {note}", flush=True
    )
    return True


def earn(environment, once=False, own=False):
    print(
        "Öffne " + SITES[environment] + ", melde dich an und wähle „Meine Geräte“. "
        "Kopple diesen Rechner und gib hier den einmaligen Geräteschlüssel ein."
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = getpass.getpass("Geräteschlüssel (unsichtbar): ").strip()
    if not re.fullmatch(r"dev_[A-Za-z0-9_-]{32,120}", token):
        raise ValueError("Ungültiger Geräteschlüssel.")
    origin = ORIGINS[environment]
    ensure_model()
    scope = "deines Kontos" if own else "deines Kontos und freigegebene Fremdaufträge"
    print(f"Verbunden. Der Rechner nimmt Entwurfsaufträge {scope} an. Beenden mit Strg+C.", flush=True)
    while True:
        try:
            processed = one(origin, token, OWN_PROFILE)
            if not own and not processed:
                processed = one(origin, token, PROFILE)
        except error.HTTPError as exc:
            if once or exc.code in (401, 403) or exc.code not in (409, 429, 500, 502, 503, 504):
                raise
            processed = False
        except (error.URLError, TimeoutError, ConnectionError, IncompleteRead):
            if once:
                raise
            processed = False
        if once:
            return
        if not processed:
            time.sleep(10)
