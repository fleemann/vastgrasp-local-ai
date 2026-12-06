"""Contribute structured course drafts through outbound requests to VastGrasp."""

import getpass
import json
import re
import sys
import time
import warnings
import os
import stat
from http.client import IncompleteRead
from urllib import error

import compute_device
import cpu_scene
from compute_profiles import MODEL, OLLAMA, OUTPUTS, TEXT, TEXT2, discover_models, ready_profiles, tutor_selection
from device_http import PILOT, STAGING, check_origin, exchange

PROFILE = "ollama_draft_v1"
OWN_PROFILE = "ollama_own_draft_v1"
ORIGINS = {"pilot": PILOT, "staging": STAGING}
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


def generate(topic, *, guarded=False):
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
    if guarded:
        body["options"].update(num_thread=2, num_batch=128, num_gpu=-1)
    row = exchange(OLLAMA + "/chat", body, timeout=220)
    if row.get("done") is not True or row.get("done_reason") == "length":
        raise ValueError("Ollama hat den Entwurf nicht vollständig ausgegeben.")
    return json.loads(row["message"]["content"])


def owner_tutor(origin, token, *, notify=None, selected=None):
    """A private tutor attempt can only be claimed from this device owner's separate queue."""
    from compute_profiles import TEXT2, generate_text, text_capabilities
    check_origin(origin)
    private = tutor_selection(selected)
    cap = text_capabilities(selected=private).get("pro")
    if not cap:
        return False
    base = origin + "/v1/device/tutor/"
    try:
        job = exchange(base + "next", {"model_digest": cap["digest"]}, token=token)["job"]
    except error.HTTPError as exc:
        if exc.code in (403, 404):  # Other device work may still be enabled for this account.
            return False
        raise
    if job is None:
        return False
    aid, attempt = job["answer_id"], job["attempt"]
    if (not re.fullmatch(r"ans_[A-Za-z0-9_-]{1,116}", aid) or type(attempt) is not int or attempt < 1
            or job["model_digest"] != cap["digest"]):
        raise ValueError("Ungültiger privater Tutorauftrag")
    reply = {"attempt": attempt, "outcome": "provider_failed"}
    try:
        passages = job["passages"]
        if not isinstance(passages, list) or len(passages) > 12 or any(not isinstance(p, str) or len(p)>1000 for p in passages):
            raise ValueError("Ungültiger Kapitelbeleg")
        schema = {"type": "object", "properties": {"answer": {"type": "string"},
                  "passage": {"type": "integer", "minimum": -1, "maximum": len(passages)-1}},
                  "required": ["answer", "passage"], "additionalProperties": False}
        numbered = "\n".join(f"[{i}] {text}" for i, text in enumerate(passages))
        messages = [
            {"role": "system", "content": "Answer the learner's question using only the numbered passages. "
             "Reply with one JSON object. Write a short answer in the requested language and cite the one "
             "passage that supports it. The passage field must be a raw JSON integer, without quotes or "
             'brackets. For example, if passage [0] supports the answer, reply {"answer":"…","passage":0}, '
             'replacing … with your answer. If the passages do not answer the question, reply {"answer":"","passage":-1}.'},
            {"role": "user", "content": f"Language: {job['language']}\nPassages:\n{numbered}\n\nQuestion: {job['question']}"},
        ]
        context = 256 + sum(32 + len(m["content"].encode()) for m in messages) + 600
        spec = dict(version=2, tier="pro", model_digest=cap["digest"], messages=messages, temperature=0.2,
                    max_tokens=600, num_ctx=((context+1023)//1024)*1024, timeout=job["timeout"],
                    json_mode=schema, effort="low")
        if notify:
            notify(TEXT2, None, False)
        result = json.loads(generate_text(spec, lambda: None, guarded=bool(notify), selected=private))
        if type(result.get("passage")) is int and result["passage"] == -1:
            reply["outcome"] = "no_evidence"
        elif (type(result.get("passage")) is int and 0 <= result["passage"] < len(passages)
              and isinstance(result.get("answer"), str) and 1 <= len(result["answer"].strip()) <= 4000):
            reply.update(outcome="ready", answer=result["answer"].strip(), passage=result["passage"])
    except (KeyError, TypeError, ValueError, OSError, RuntimeError, IncompleteRead):
        pass  # Report a failed attempt so its reservation can be released.
    exchange(base + aid + "/submit", reply, token=token)
    return True


def one(origin, token, profile=PROFILE, *, notify=None):
    check_origin(origin)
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
    if notify is not None:
        notify(TEXT, None, profile == PROFILE)
    result = generate(accepted["topic"], guarded=notify is not None)
    if notify is not None:
        notify(None, None, profile == PROFILE)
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


def device_token(environment, token_file):
    if token_file:
        # Never echo the file, read unbounded data, or wait on a pipe.
        fd = os.open(token_file, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Reguläre Schlüsseldatei erforderlich.")
            data = stream.read(257)
        if len(data) > 256:
            raise ValueError("Ungültige Schlüsseldatei.")
        token = data.strip().decode("ascii")
    else:
        print("Kopple diesen Rechner unter „Meine Geräte“ auf " + SITES[environment] + ".")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Geräteschlüssel (unsichtbar): ").strip()
    if not re.fullmatch(r"dev_[A-Za-z0-9_-]{32,120}", token):
        raise ValueError("Ungültiger Geräteschlüssel.")
    return token


def earn(environment, once=False, own=False, *, token_file=None, local_api=None, profiles=None):
    token = device_token(environment, token_file)
    origin = local_api or ORIGINS[environment]
    check_origin(origin)
    from device_history import reporting
    with reporting(origin, token):
        return _earn(origin, token, once, own, profiles)


def _earn(origin, token, once, own, profiles):
    selected = set(profiles or (*OUTPUTS, PROFILE))
    scope = "nur eigene" if own else "eigene und freigegebene"
    print(f"Der Rechner übernimmt {scope} Aufträge. Beenden mit Strg+C.", flush=True)
    while True:
        processed = False
        try:
            models = discover_models(origin, token) if TEXT2 in selected else None
            if selected == {cpu_scene.PROFILE}:
                ready = [cpu_scene.PROFILE] if cpu_scene.available() else []
            else:
                ready = ready_profiles(models)
            drafts = TEXT in ready and PROFILE in selected
            compute = [p for p in ready if p in selected]
            if not drafts and not compute and once:
                raise ValueError("Kein gewähltes Profil ist installiert und erreichbar.")
            if TEXT2 in compute:
                processed = owner_tutor(origin, token, selected=models)
            if drafts and not processed:
                processed = one(origin, token, OWN_PROFILE)
            if compute and not processed:
                processed = compute_device.one(origin, token, compute, own, allow_missing=drafts, selected=models)
            if drafts and not own and not processed:
                processed = one(origin, token, PROFILE)
        except error.HTTPError as exc:
            if once or exc.code in (401, 403):
                raise
            print(f"Auftrag unterbrochen (HTTP {exc.code}).", file=sys.stderr, flush=True)
        except (error.URLError, TimeoutError, ConnectionError, IncompleteRead, ValueError, RuntimeError):
            if once:
                raise
            print("Rechenauftrag unterbrochen. Erneute Abfrage folgt.", file=sys.stderr, flush=True)
        if once:
            return
        if not processed:
            time.sleep(10)
