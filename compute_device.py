"""Run one leased compute attempt at a time, through the published device API."""
import hashlib
import re
import threading
import time
from datetime import datetime
from http.client import HTTPException
from urllib import error

import cpu_scene
from compute_profiles import (
    OUTPUTS,
    TEXT,
    TEXT2,
    TextRejected,
    text_capabilities,
    generate_media,
    generate_text,
    output_limit,
    still_png,
    upload_ref,
    validate,
)
from device_http import blob, check_origin, exchange, retry, signed_url


def identifier(obj, field, prefix):
    if not isinstance(obj, dict):
        raise ValueError("Ungültige Auftragsbeschreibung.")
    value = obj.get(field)
    if not isinstance(value, str) or not re.fullmatch(prefix + r"_[A-Za-z0-9_-]{1,116}", value):
        raise ValueError("Ungültige Auftragskennung.")
    return value


def remaining(deadline):
    if isinstance(deadline, str):
        instant = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        if instant.tzinfo is None:
            raise ValueError("Frist ohne Zeitzone.")
        seconds = instant.timestamp()
    elif type(deadline) in (int, float):
        seconds = deadline / 1000 if deadline >= 10**12 else deadline
    else:
        raise ValueError("Ungültige Frist.")
    duration = seconds - time.time()
    if not duration > 0:
        raise ValueError("Zuteilung abgelaufen.")
    return min(duration, 1800)


class Lease:
    def __init__(self, heartbeat, deadline):
        self.heartbeat = heartbeat
        self.duration = remaining(deadline)
        self.expires = time.monotonic() + self.duration
        self.hard_stop = time.monotonic() + 1800
        self.closed = threading.Event()
        self.failed = threading.Event()
        self.thread = threading.Thread(target=self.renew, daemon=True)

    def check(self):
        if self.failed.is_set() or time.monotonic() >= min(self.expires, self.hard_stop):
            raise RuntimeError("Zuteilung oder lokale Rechenzeit abgelaufen.")

    def renew(self):
        try:
            while not self.closed.wait(max(0.1, min(15, self.duration / 3))):
                self.check()
                reply = retry(self.heartbeat, self.check)
                if "deadline" in reply:
                    self.duration = remaining(reply["deadline"])
                self.expires = time.monotonic() + self.duration
        except Exception as exc:
            if isinstance(exc, error.HTTPError):
                exc.close()
            self.failed.set()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *ignored):
        self.closed.set()
        self.thread.join()


def one(origin, token, profiles, own_only, *, allow_missing=False, notify=None, selected=None, on_empty=None):
    check_origin(origin)
    if not profiles or any(p not in OUTPUTS for p in profiles):
        return False
    if cpu_scene.PROFILE in profiles:
        from device_resources import cpu_scene_admitted
        if not cpu_scene_admitted():
            profiles = [p for p in profiles if p != cpu_scene.PROFILE]
            if not profiles:
                return False
    base = origin + "/v1/device/compute/"
    offer = {"profiles": profiles, "own_only": own_only}
    if TEXT2 in profiles:
        caps = text_capabilities(selected=selected)
        if caps:
            offer["text_caps"] = caps
        else:
            offer["profiles"] = [p for p in profiles if p != TEXT2]
            if not offer["profiles"]:
                return False
    try:
        job = exchange(base + "next", offer, token)["job"]
    except error.HTTPError as exc:
        # Older servers still serve drafts.
        if exc.code == 422 and cpu_scene.PROFILE in offer["profiles"]:
            exc.close()
            legacy = [p for p in profiles if p != cpu_scene.PROFILE]
            return one(origin, token, legacy, own_only, allow_missing=allow_missing,
                       notify=notify, selected=selected, on_empty=on_empty)
        if exc.code == 422 and "text_caps" in offer:
            exc.close()
            legacy = [p for p in profiles if p != TEXT2]
            return one(origin, token, legacy, own_only, allow_missing=allow_missing,
                       notify=notify, on_empty=on_empty) if legacy else False
        if exc.code == 404 and allow_missing:
            return False
        raise
    if job is None:
        if on_empty is not None:
            on_empty()
        return False
    task = identifier(job, "task_id", "ct")
    profile = job.get("profile")
    if (
        profile not in offer["profiles"]
        or type(job.get("credits")) is not int
        or job["credits"] < 0
        or (own_only and job["credits"])
    ):
        raise ValueError("Unerwartetes Rechenangebot.")
    claim = exchange(base + task + "/claim", offer, token, limit=1024*1024)
    attempt = identifier(claim, "attempt_id", "ca")
    if claim.get("profile") != profile or claim.get("task_id", task) != task:
        raise ValueError("Zuteilung stimmt nicht mit dem Angebot überein.")
    spec, inputs = claim.get("spec"), claim.get("inputs")
    route = base + attempt + "/"
    try:
        validate(profile, spec, inputs)
    except ValueError:
        if profile == TEXT2:
            retry(lambda: exchange(route + "reject", {"reason": "unavailable"}, token))
        raise
    keys = [f"compute/{task}/in-{index}.blob" for index in range(len(inputs))]
    for item, key in zip(inputs, keys):
        signed_url(item.get("url"), origin, "GET", key)
    media_type, limit = OUTPUTS[profile][0], output_limit(profile, spec)
    with Lease(lambda: exchange(route + "heartbeat", {}, token, timeout=5), claim.get("deadline")) as lease:
        names = []
        png = None
        for item, key in zip(inputs, keys):
            data = retry(lambda: blob(item["url"], origin, key, limit=item["size"], check=lease.check), lease.check)
            if len(data) != item["size"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError("Beschädigte PNG-Referenz.")
            if profile == cpu_scene.PROFILE:
                png = data
            else:
                names.append(upload_ref(still_png(data), lease.check))
        if notify is not None:
            notify(profile, None, job["credits"] > 0)
        if profile == cpu_scene.PROFILE:
            result = cpu_scene.render(png, spec, lease.check)
        elif profile in (TEXT, TEXT2):
            try:
                result = generate_text(spec, lease.check, guarded=notify is not None, selected=selected)
            except (OSError, ValueError, HTTPException, RuntimeError) as exc:
                if profile == TEXT2:
                    if isinstance(exc, TextRejected):
                        reason = exc.reason
                    elif isinstance(exc, TimeoutError):
                        reason = "timeout"
                    elif isinstance(exc, (OSError, RuntimeError)):
                        reason = "unavailable"
                    else:
                        reason = "incomplete"
                    retry(lambda: exchange(route + "reject", {"reason": reason}, token))
                raise
        else:
            result = generate_media(profile, spec, names, lease.check,
                                    notify=(lambda p, pid: notify(p, pid, job["credits"] > 0)) if notify else None)
        if notify is not None:
            notify(None, None, job["credits"] > 0)
        if not 0 < len(result) <= limit:
            raise ValueError("Ungültige Ergebnisgröße.")
        meta = {"size": len(result), "sha256": hashlib.sha256(result).hexdigest(), "media_type": media_type}
        ticket = retry(lambda: exchange(route + "upload", meta, token), lease.check)
        key = f"compute/{task}/{attempt}.part"
        retry(lambda: blob(ticket.get("url"), origin, key, data=result, media_type=media_type,
                           limit=4096, check=lease.check), lease.check)
    lease.check()
    # A committed submit may lose its response and close the lease. Replay that same attempt.
    try:
        receipt = retry(lambda: exchange(route + "submit", {}, token))
    except error.HTTPError as exc:
        if profile == TEXT2 and exc.code == 422:
            exc.close()
            reason = "schema" if spec["json_mode"] is not False else "incomplete"
            retry(lambda: exchange(route + "reject", {"reason": reason}, token))
        raise
    if receipt.get("received") is not True:
        raise ValueError("Abgabe nicht bestätigt.")
    print(f"{profile} abgegeben. Abnahme ausstehend.", flush=True)
    return True
