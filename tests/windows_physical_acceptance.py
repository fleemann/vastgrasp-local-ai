"""Pause, CPU permission and a complete render in the installed device dashboard."""
import argparse
import base64
import ctypes
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import time
from unittest.mock import patch
from urllib.parse import urlsplit

TESTS = Path(__file__).resolve().parent
KIT = TESTS.parent
WINDOWS = sys.platform == "win32"
PACKAGE = Path(sys.executable).resolve().parent.parent if WINDOWS else KIT
sys.path[:0] = [str(PACKAGE), str(TESTS)]

import test_installed
import browser_desktop as window
import cpu_scene
import device_supervisor as supervisor

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC")
PROFILE = cpu_scene.PROFILE
SPEC = dict(width=640, height=360, fps=30, frames=11, offset=109, total_frames=120, motion=2)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


# LF-normalized files exercised by this test in kit revision 2b108a0.
SOURCE_180 = "e916d33f76e44d1b90b042623ae85cf927f6ef4577e2aaef663549905235328e"


def source_digest(folder):
    h = hashlib.sha256()
    for name in ("browser_desktop.py", "device_choices.py", "device_supervisor.py", "compute_device.py",
                 "device_resources.py", "cpu_scene.py", "windows_cpu.py", "device_text.py"):
        file = folder/name
        if file.is_file():
            h.update(name.encode() + b"\0" + file.read_text("utf-8").encode() + b"\0")
    return h.hexdigest()


def power_source():
    if not WINDOWS:
        return "not_windows"
    # SYSTEM_POWER_STATUS has four BYTEs followed by two DWORDs. ACLineStatus is the first byte.
    status = (ctypes.c_ubyte * 12)()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return {0: "battery", 1: "AC"}.get(status[0], "unknown")
    return "unknown"


class QueueServer(test_installed.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # The paused worker closes its socket while the first ticket is held.
        if not isinstance(sys.exception(), (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            super().handle_error(request, client_address)


class SceneQueue:
    """One synthetic task, two attempts. Hold only the first ticket after real encoding."""
    def __init__(self):
        self.token = "dev_" + secrets.token_urlsafe(36)
        self.encoded = threading.Event()
        self.release = threading.Event()
        self.claims = []
        self.polls = 0
        self.uploads = {}
        self.submits = []
        self.origin = ""

    def ticket(self, op, key, size):
        grant = {"op": op, "key": key, "len": size}
        value = base64.urlsafe_b64encode(json.dumps(grant).encode()).decode().rstrip("=")
        return self.origin + "/media/" + value + "." + "b" * 64

    def handle(self, method, path, headers, body):
        task = "ct_physical"
        if path.startswith("/media/"):
            if "Authorization" in headers:
                return 403, {}
            if method == "GET" and self.origin + path == self.ticket("get", f"compute/{task}/in-0.blob", len(PNG)):
                return 200, PNG
            for attempt in self.claims:
                url = self.ticket("put", f"compute/{task}/{attempt}.part", len(body))
                if method == "PUT" and self.origin + path == url and attempt not in self.uploads:
                    self.uploads[attempt] = body
                    return 200, {}
            return 400, {}
        if headers.get("Authorization") != "Bearer " + self.token:
            return 403, {}
        if path == "/v1/device/text-models" and method == "GET":
            return 200, {"models": {}}
        prefix = "/v1/device/compute/"
        if method != "POST" or not path.startswith(prefix):
            return 404, {}
        action = path[len(prefix):]
        data = json.loads(body)
        if action in ("next", task + "/claim") and data.get("profiles") != [PROFILE]:
            return 400, {}
        if action == "next":
            self.polls += 1
            job = None if self.submits else {"task_id": task, "profile": PROFILE, "credits": 0}
            return 200, {"job": job}
        if action == task + "/claim":
            attempt = f"ca_qa{len(self.claims) + 1}"
            self.claims.append(attempt)
            ref = dict(size=len(PNG), media_type="image/png", sha256=hashlib.sha256(PNG).hexdigest(),
                       url=self.ticket("get", f"compute/{task}/in-0.blob", len(PNG)))
            return 200, dict(attempt_id=attempt, profile=PROFILE, spec=SPEC, inputs=[ref], deadline=time.time()+90)
        attempt, _, stage = action.partition("/")
        if attempt not in self.claims:
            return 404, {}
        if stage == "heartbeat":
            return 200, {"deadline": time.time()+90}
        if stage == "upload":
            if attempt == "ca_qa1":
                self.encoded.set()
                self.release.wait(90)
            return 200, {"url": self.ticket("put", f"compute/{task}/{attempt}.part", data["size"])}
        if stage == "submit" and attempt in self.uploads:
            self.submits.append(attempt)
            return 200, {"received": True}
        return 400, {}


def control(url, action="status", **fields):
    headers = {"Content-Type": "application/json", "Origin": "http://" + url.netloc,
               "Authorization": "Bearer " + url.fragment}
    conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=3)
    try:
        conn.request("POST", "/control", json.dumps(dict(action=action, **fields)), headers)
        response = conn.getresponse()
        require(response.status == 200, "QA-Fenster antwortete nicht mit 200")
        return json.loads(response.read())
    finally:
        conn.close()


def wait_for(predicate, label, timeout=90):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(.2)
    raise RuntimeError("Zeitlimit: " + label)


def exercise(url, queue, automatic, battery):
    def switch(prompt, action, predicate, **fields):
        print(prompt, flush=True)
        if automatic:
            control(url, action, **fields)
        wait_for(lambda: predicate(control(url)), prompt)

    wait_for(lambda: queue.encoded.is_set(), "erster kodierter Versuch am Upload")
    start = time.monotonic()
    power = {"first_attempt": power_source()}
    if battery:
        require(power["first_attempt"] == "AC", "Für die Akkumessung am Netzteil starten")
    switch("1. Aufträge annehmen ausschalten.", "pause",
           lambda state: state["paused"] and state["status"] == "Manuell pausiert")
    stopped = time.monotonic()
    queue.release.set()
    if battery:
        print("Jetzt im pausierten Zustand das Netzteil abziehen.", flush=True)
        wait_for(lambda: power_source() == "battery", "Windows meldet Akkubetrieb")
    switch("2. Bei pausiertem Gerät Prozessor ausschalten.", "allow",
           lambda state: not state["groups"][0]["on"] and state["paused"], name="cpu", on=False)
    switch("3. Aufträge annehmen einschalten, Prozessor noch aus lassen.", "pause",
           lambda state: not state["paused"] and "abgeschaltet" in state["status"])
    polls = queue.polls
    disabled_at = time.monotonic()
    time.sleep(13)  # Longer than the real ten-second admission interval.
    require(queue.polls == polls and len(queue.claims) == 1 and not queue.uploads and not queue.submits,
            "Gerät hat trotz Sperre Arbeit abgefragt, hochgeladen oder abgegeben")
    require(not control(url)["groups"][0]["on"], "Prozessor wurde zu früh eingeschaltet")
    start_final = time.monotonic()
    power["before_resume"] = power_source()
    switch("4. Prozessor einschalten.", "allow", lambda state: state["groups"][0]["on"], name="cpu", on=True)
    wait_for(lambda: bool(queue.submits), "Abgabe nach erneuter Freigabe")
    power["after_submit"] = power_source()
    if battery:
        require(power["before_resume"] == power["after_submit"] == "battery", "Abgabe nicht auf Akku belegt")
    return dict(power=power, first_ticket_to_paused_s=round(stopped-start, 2),
                cpu_off_observation_s=round(start_final-disabled_at, 2), resume_prompt_to_submit_s=round(time.monotonic()-start_final, 2))


def run(automatic, ffprobe, battery):
    require(WINDOWS or automatic, "Manuelle Laptopmessung nur unter Windows")
    require(not battery or WINDOWS and not automatic, "Akkumessung nur manuell unter Windows")
    require(shutil.which(ffprobe), "Unabhängiges ffprobe auf PATH oder mit --ffprobe angeben")
    digest = source_digest(PACKAGE)
    require(digest in (SOURCE_180, source_digest(KIT)), "Abweichender installierter Prüfumfang")
    require(cpu_scene.available(), "Lokaler Softwareencoder hat den Probelauf nicht bestanden")
    queue = SceneQueue()
    urls = []

    def open_qa(url):
        urls.append(urlsplit(url))

    def paired_session(environment, controls, show, paired, idle):
        paired({"device_token": queue.token})
        supervisor.automatic(environment, queue.token, controls, lambda link, state: show(link, state, False))

    with patch.object(test_installed, "ThreadingHTTPServer", QueueServer), test_installed.serve(0, queue.handle) as origin:
        queue.origin = origin
        # No Windows instance lock, owner credentials, autostart, setup or platform endpoints.
        with (patch.dict(os.environ, {"VG_LANGUAGE": "de"}), patch.object(window, "startup", None), patch.object(window, "open_window", open_qa),
              patch.object(window, "session", paired_session),
              patch.dict(supervisor.SITES, {"physical-qa": (origin, origin)}, clear=True),
              patch.object(window.device_setup, "run", lambda note, *args: note("QA · physischer CPU-Test")),
              patch.object(window.device_setup, "gpu_memory", return_value=0),
              patch.object(supervisor, "inventory", return_value=([PROFILE], [], {}, []))):
            thread = threading.Thread(target=window.desktop, args=("physical-qa",), daemon=True)
            thread.start()
            wait_for(lambda: bool(urls), "QA-Fenster")
            url = urls[0]
            try:
                if not automatic:
                    os.startfile(url.geturl())  # Private loopback URL, never print or persist it.
                control(url)
                receipt = exercise(url, queue, automatic, battery)
            finally:
                try:
                    control(url, "stop")
                finally:
                    queue.release.set()
                    thread.join(10)
            require(not thread.is_alive(), "QA-Client läuft weiter")
    require(queue.claims == ["ca_qa1", "ca_qa2"] and queue.submits == ["ca_qa2"]
            and set(queue.uploads) == {"ca_qa2"}, "Erwartet: nur der zweite Versuch liefert genau einen Clip")
    clip = queue.uploads["ca_qa2"]
    stream, = json.loads(subprocess.check_output([ffprobe, "-v", "error", "-count_frames",
                         "-show_streams", "-of", "json", "-i", "pipe:0"], input=clip, timeout=20))["streams"]
    require([stream[k] for k in ("codec_name", "pix_fmt", "width", "height", "r_frame_rate", "nb_read_frames")]
            == ["h264", "yuv420p", 640, 360, "30/1", "11"], "Unerwartetes MP4-Format")
    return dict(receipt, os=sys.platform, source_sha256=digest, controls="automatic" if automatic else "manual",
                claims=len(queue.claims), uploads=1, submits=1, frames=11, audio_streams=0,
                sha256=hashlib.sha256(clip).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--automatic", action="store_true", help="Bediene die lokale Steuerroute ohne Mausklicks.")
    parser.add_argument("--battery", action="store_true", help="Netzstart und erneute Auftragsannahme auf Akku messen.")
    parser.add_argument("--ffprobe", default="ffprobe", help="Pfad zum unabhängigen lokalen ffprobe.")
    args = parser.parse_args()
    print(json.dumps(run(args.automatic, args.ffprobe, args.battery), indent=2))
