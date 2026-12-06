"""Single-child automatic worker. The desktop owns the lease worker and cancels only its requests."""
import ctypes
from http.client import HTTPException
import multiprocessing
import os
from pathlib import Path
import sys
if sys.platform.startswith("linux"):
    import resource
import re
import threading
import time
from urllib.error import HTTPError

import cpu_scene
import compute_device
import draft_device
from compute_profiles import COMFY, MODEL, OLLAMA, OLLAMA_PORT, TEXT, TEXT2, discover_models, tier_models, probe_services
from device_http import exchange
from device_link import SITES
from device_resources import Nvidia, allowed, cpu_scene_admitted, cpu_text_allowed, host_memory_cpu, on_battery, Recovery


def do_work(send, parent, origin, token, profiles, models):
    try:
        # A vanished desktop closes inference sockets even after an unclean desktop exit.
        if sys.platform.startswith("linux"):
            if ctypes.CDLL(None).prctl(1, 15, 0, 0, 0) != 0 or os.getppid() != parent:
                return
            os.nice(10)
            resource.setrlimit(resource.RLIMIT_AS, (768*1024**2, 768*1024**2))
            resource.setrlimit(resource.RLIMIT_CPU, (300, 305))
        else:
            # The sentinel is tied to this specific parent, including on Windows.
            from multiprocessing.connection import wait
            owner = multiprocessing.parent_process()
            if owner is None or owner.pid != parent or not owner.is_alive():
                return
            def stop_with_owner():
                wait([owner.sentinel])
                os._exit(0)
            threading.Thread(target=stop_with_owner, daemon=True).start()
        def notify(profile, prompt, paid):
            send.send(("active", profile, prompt, paid, time.monotonic()))

        compute_empty = False

        def empty_offer():
            nonlocal compute_empty
            compute_empty = True

        drafts = TEXT in profiles
        done = TEXT2 in profiles and draft_device.owner_tutor(origin, token, notify=notify, selected=models)
        if drafts and not done:
            done = draft_device.one(origin, token, draft_device.OWN_PROFILE, notify=notify)
        if not done:
            done = compute_device.one(origin, token, profiles, False, allow_missing=drafts,
                                      notify=notify, selected=models, on_empty=empty_offer)
        if drafts and not done:
            done = draft_device.one(origin, token, notify=notify)
        if not done and (drafts or compute_empty):
            # Either the final draft GET or the compute POST returned an authenticated empty offer.
            send.send(("idle",))
        else:
            send.send(("finished", bool(done)))
    except HTTPError as exc:
        abort = exc.code == 401 and exc.geturl().startswith(origin+"/v1/device/")
        exc.close()
        send.send(("revoked" if abort else "retry",))
    except Exception:
        send.send(("retry",))
    finally:
        send.close()


def listener_pid(pid, port):
    """Only attribute a GPU PID to a backend if it or its ancestor owns the listening socket."""
    if not sys.platform.startswith("linux"):
        return False  # Single-GPU hosts fall back to the backend's own resident-model report.
    inodes = set()
    for name in ("tcp", "tcp6"):
        for row in (Path("/proc/net")/name).read_text().splitlines()[1:]:
            fields = row.split()
            if fields[3] == "0A" and int(fields[1].split(":")[1], 16) == port:
                inodes.add("socket:["+fields[9]+"]")
    if not inodes:
        return False
    for _ in range(8):
        if pid <= 1:
            break
        proc = Path("/proc")/str(pid)
        try:
            for fd in (proc/"fd").iterdir():
                try:
                    if os.readlink(fd) in inodes:
                        return True
                except FileNotFoundError:
                    continue
            pid = int((proc/"stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError):
            return False
    return False


def comfy_cards(cards, devices):
    """CUDA ordinals are service-local. Match the complete visible set or keep all cards."""
    if not devices:
        return cards
    indices = set()
    for device in devices:
        if device.get("type") != "cuda":
            return cards
        if device.get("uuid"):
            matches = [i for i,c in enumerate(cards) if c.uuid == device["uuid"]]
        else:
            name = re.sub(r"^cuda:[0-9]+\s+", "", str(device.get("name", ""))).split(" : ")[0]
            total = device.get("vram_total")
            matches = [i for i,c in enumerate(cards) if name == c.name and type(total) is int
                       and 0 < total <= c.total and total >= c.total*0.95]
        if len(matches) != 1 or matches[0] in indices:
            return cards
        indices.add(matches[0])
    return [cards[i] for i in sorted(indices)]


def ollama_cards(cards, cached_text):
    if len(cards) < 2 or not cached_text:
        return cards
    # Only use specific cards if every computing PID can be accounted for and
    # the serving runner has the one installed target model resident.
    hits = [c for c in cards if any(listener_pid(pid, OLLAMA_PORT) for pid in c.compute-c.graphics)]
    return hits or cards


def service_pid(cards, profile, prompt, selected=None):
    if not profile:
        return None
    pids = set().union(*(g.compute - g.graphics for g in cards))
    port = OLLAMA_PORT if profile in (TEXT, TEXT2) else 8188
    for pid in pids:
        if listener_pid(pid, port):
            return pid
    # A sandbox can hide the host PID namespace. With a single visible GPU, a
    # single compute context and a live VRAM allocation on our local backend,
    # that context is identifiable without host process access.
    if len(cards) != 1 or len(cards[0].compute) != 1 or len(pids) != 1:
        return None
    if profile in (TEXT, TEXT2):
        models = exchange(OLLAMA+"/ps", timeout=1)["models"]
        accepted = {MODEL} if profile == TEXT else set(tier_models(selected).values())
        if len(models) == 1 and models[0].get("name") in accepted and models[0].get("size_vram", 0) > 0:
            return next(iter(pids))
    elif prompt:
        running = exchange(COMFY+"/queue", timeout=1, limit=1024**2)["queue_running"]
        stats = exchange(COMFY+"/system_stats", timeout=1)["devices"]
        if (len(running) == 1 and running[0][1] == prompt and len(stats) == 1
                and stats[0].get("type") == "cuda" and stats[0].get("torch_vram_total", 0) > 0):
            return next(iter(pids))
    return None


class Worker:
    def __init__(self, origin, token, profiles, models=None):
        ctx = multiprocessing.get_context("spawn")
        self.events, sender = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=do_work, args=(sender, os.getpid(), origin, token, profiles, models), daemon=True)
        self.profile = self.prompt = None
        self.paid_start = None
        self.paid_seconds = 0
        self.last_profile = None
        self.offered_profiles = set(profiles)
        self.started_job = False
        self.result = "retry"
        self.started = time.monotonic()
        self.proc.start()
        sender.close()

    def drain(self):
        while True:
            try:
                if not self.events.poll():
                    break
                kind, *args = self.events.recv()
            except (EOFError, BrokenPipeError):
                # Windows named pipes can signal EOF during poll, after the last message.
                break
            if kind == "active":
                self.profile, self.prompt, paid, when = args
                if paid and self.profile and self.paid_start is None:
                    self.paid_start = when
                if self.profile is None and self.paid_start is not None:
                    self.paid_seconds += max(0, when-self.paid_start)
                    self.paid_start = None
                if self.profile:
                    self.last_profile = self.profile
                    self.started_job = True
            else:
                self.result = kind

    def close(self):
        if self.proc.is_alive():
            self.proc.terminate()
            self.proc.join(1)
            if self.proc.is_alive():
                self.proc.kill()
        self.proc.join()
        self.drain()
        if self.paid_start is not None:
            self.paid_seconds += max(0, time.monotonic()-self.paid_start)
            self.paid_start = None
        self.events.close()
        self.proc.close()
        if self.prompt:
            # A submit might already have reached the local HTTP server.
            for delay in (0, 0.5, 1):
                time.sleep(delay)
                try:
                    r = exchange(COMFY+"/api/jobs/"+self.prompt+"/cancel", {}, timeout=1)
                    if r.get("cancelled") is True:
                        break
                except (OSError, ValueError):
                    pass


def inventory(selected=None):
    import uuid
    if sys.platform == "darwin":
        # This automatic release has native limits for the CPU encoder.
        return ([cpu_scene.PROFILE] if cpu_scene.available() else []), [], {}, []
    profiles, services = probe_services(selected)
    if sys.platform == "win32":
        # NVML guards local text models. Media graphs stay with the Linux supervisor.
        profiles = [p for p in profiles if p in (TEXT, TEXT2, cpu_scene.PROFILE)]
        # A downloaded model is offered once it has answered a local trial run.
        import device_setup
        profiles = device_setup.admitted(profiles, selected)
    devices = []
    if any(p not in (TEXT, TEXT2, cpu_scene.PROFILE) for p in profiles):
        try:
            q = exchange(COMFY+"/queue", timeout=2, limit=1024**2)
            # Verify support for ID-scoped cancellation before admitting media.
            route = COMFY+"/api/jobs/"+str(uuid.uuid4())+"/cancel"
            safe = not q["queue_running"] and not q["queue_pending"] and exchange(route, {}, timeout=2)=={"cancelled": False}
            devices = exchange(COMFY+"/system_stats", timeout=2)["devices"]
            gpu = bool(devices) and all(d["type"] == "cuda" for d in devices)
        except (OSError, ValueError, KeyError, TypeError):
            safe = gpu = False
        if not (safe and gpu):
            profiles = [p for p in profiles if p in (TEXT, TEXT2, cpu_scene.PROFILE)]
    cached_text = {}
    if TEXT in profiles or TEXT2 in profiles:
        try:
            models = exchange(OLLAMA+"/ps", timeout=2)["models"]
            if len(models) == 1:
                resident = models[0]["name"]
                size = max(0, int(models[0]["size_vram"]))
                if TEXT in profiles and resident == MODEL:
                    cached_text[TEXT] = size
                # The tier is selected on claim. Count a warm model only if either eligible tier can reuse it.
                if TEXT2 in profiles and set(tier_models(selected).values()) == {resident}:
                    cached_text[TEXT2] = size
        except (OSError, ValueError, TypeError, KeyError):
            pass
    return profiles, services, cached_text, devices


class TimedProbe:
    """A wedged driver read must not wedge the supervisor or create more reader threads."""
    def __init__(self):
        self.thread = None

    def read(self, sample):
        if self.thread and self.thread.is_alive():
            raise TimeoutError("Sensormessung steht aus.")
        value = []
        def run():
            try:
                value.append(sample())
            except Exception:
                pass
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.thread.join(4)
        if not value:
            raise OSError("Sensormessung fehlt.")
        return value[0]


def recovery_seconds(work_seconds):
    return min(900, max(0, work_seconds)/2)


def automatic(environment, token, controls, show, *, store=None):
    origin = SITES[environment][1]
    from device_history import reporting

    def participating():
        forget = getattr(controls, "forget", None)
        return not (controls.stop.is_set() or controls.paused.is_set() or (forget and forget.is_set()))

    with reporting(origin, token, participating):
        return _automatic(origin, token, controls, show, store=store)


def _automatic(origin, token, controls, show, *, store):
    sensor = worker = None
    recovery = Recovery()
    profiles, services = [], []
    found = []
    choices = getattr(controls, "choices", None)
    cpu_mode = bool(getattr(choices, "cpu_text", False))  # The processor runs the text model, no card is asked.
    models = {}
    cached_text = {}
    devices = []
    counters = {}
    last_services = set()
    next_probe = next_poll = health_at = 0
    health_delay = poll_delay = 60
    idle_interval = 10
    last_empty_start = float("-inf")
    discover_at = 0
    link = "Verbindung wird geprüft"
    rest_until = time.monotonic() + (store.rest_left() if store else 0)
    probe = TimedProbe()
    def finish():
        nonlocal worker, rest_until
        worker.close()
        rest = recovery_seconds(worker.paid_seconds)
        if rest:
            rest_until = time.monotonic()+rest
            if store:
                store.save_rest(rest)
        result = worker.result
        worker = None
        return result

    try:
        while not controls.stop.is_set():
            if getattr(controls, "forget", None) and controls.forget.is_set():
                return "forgotten"
            now = time.monotonic()
            if worker:
                worker.drain()
                if not worker.proc.is_alive():
                    poll_started = worker.started
                    result = finish()
                    if result == "revoked":
                        return result
                    if result == "idle":
                        poll_delay = 60
                        last_empty_start = poll_started
                        # The presence lifetime is 25 s. Include child/transport time in the interval.
                        idle_interval = min(20, idle_interval + 5)
                        next_poll = poll_started + idle_interval
                    else:
                        last_empty_start = float("-inf")
                        idle_interval = 10
                        if result == "retry":
                            next_poll = now + poll_delay
                            poll_delay = min(900, 2 * poll_delay)
                            link = "Gekoppelt · Auftrag unterbrochen, erneute Prüfung"
                        else:
                            poll_delay = 60
                            next_poll = now + (10 if result == "finished" else 20)
            if not worker and now >= health_at:
                try:
                    recent_empty = (link == "Verbunden" and not controls.paused.is_set()
                                    and now - last_empty_start <= 20)
                    if now >= discover_at:
                        models = discover_models(origin, token)
                        interval = 12
                        if models is None:
                            interval = 60
                        elif not models and recent_empty:
                            interval = 24
                        discover_at = now + interval
                    skip_health = models is None and recent_empty
                    if models is None and not skip_health:
                        exchange(origin+"/v1/device/jobs/next?profiles=none", token=token, timeout=4)
                    link = "Verbunden"
                except HTTPError as exc:
                    exc.close()
                    if exc.code == 401:
                        return "revoked"
                    link = "Gekoppelt · Plattformzugriff vorübergehend gesperrt"
                except (OSError, HTTPException, ValueError):
                    link = "Gekoppelt · Plattform nicht erreichbar"
                if link == "Verbunden":
                    health_delay = 60
                    health_at = discover_at
                    if skip_health:
                        health_at = min(health_at, last_empty_start + 60)
                else:
                    discover_at = 0
                    health_at = time.monotonic() + health_delay
                    health_delay = min(900, 2 * health_delay)
            if not worker and now >= next_probe:
                found, services, cached_text, devices = inventory(models)
                last_services.update(services)
                next_probe = time.monotonic()+12
            # A switch in the device window takes effect on the next pass, without a new probe.
            profiles = choices.filter(found) if choices else found
            reason = ""
            permits = []
            if controls.paused.is_set():
                reason = "Manuell pausiert"
            elif on_battery():
                reason = "Akkubetrieb: Aufträge laufen nur am Netzteil"
            elif found and not profiles:
                reason = "Ressourcen dafür sind im Gerätefenster abgeschaltet"
            elif not profiles:
                if services:
                    reason = "Modelle fehlen oder GPU-Dienst noch nicht bereit"
                else:
                    reason = ("Mitgelieferter Video-Encoder nicht bereit" if sys.platform in ("win32", "darwin")
                              else "Lokale Dienste nicht erreichbar")
                if last_services - set(services):
                    reason += " · zuvor erkannt: " + ", ".join(sorted(last_services-set(services)))
            elif not worker and link != "Verbunden":
                reason = "Warte auf Plattform"
            else:
                try:
                    snapshot_profile = worker.last_profile if worker else None
                    phase = worker.profile if worker else None
                    prompt = worker.prompt if worker else None
                    def sample():
                        nonlocal sensor
                        host = host_memory_cpu(None if snapshot_profile == cpu_scene.PROFILE else counters)
                        active = bool(snapshot_profile)
                        consider = [snapshot_profile] if active else profiles
                        permits = []
                        reasons = []
                        if cpu_scene.PROFILE in consider:
                            if cpu_scene_admitted(active, host):
                                permits.append(cpu_scene.PROFILE)
                            else:
                                reasons.append("CPU-Druck, RAM-Reserve oder freier Speicher")
                        if cpu_mode and TEXT in consider:
                            if cpu_text_allowed(host, active):
                                permits.append(TEXT)
                            else:
                                reasons.append("Arbeitsspeicher für das Textmodell oder CPU-Druck")
                        gpu_profiles = [p for p in consider if p != cpu_scene.PROFILE and not (cpu_mode and p in (TEXT, TEXT2))]
                        if not gpu_profiles:
                            return permits, reasons
                        try:
                            if sensor is None:
                                sensor = Nvidia()
                            cards = sensor.sample()
                        except (OSError, ValueError, AttributeError):
                            return permits, reasons + ["Erforderliche GPU- oder Linux-Messwerte fehlen"]
                        for profile in gpu_profiles:
                            reusable = cached_text.get(profile, 0)
                            targets = (
                                ollama_cards(cards, reusable)
                                if profile in (TEXT, TEXT2)
                                else comfy_cards(cards, devices)
                            )
                            pid = service_pid(targets, phase, prompt, models) if active and phase else None
                            acceptable, why = allowed(host, targets, active, pid, reusable)
                            if profile in acceptable:
                                permits.append(profile)
                            else:
                                reasons.append(why or "VRAM-Reserve für installierte Modelle")
                        return permits, reasons
                    permits, reasons = probe.read(sample)
                    if not permits or worker and not snapshot_profile and not worker.offered_profiles.issubset(permits):
                        reason = reasons[0] if reasons else "Ressourcen werden erneut geprüft"
                except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration, AttributeError):
                    reason = ("Erforderliche Gerätemesswerte fehlen" if sys.platform in ("win32", "darwin")
                              else "Erforderliche GPU- oder Linux-Messwerte fehlen")
            if worker and choices and not all(map(choices.allows, [worker.last_profile] if worker.last_profile
                                                  else worker.offered_profiles)):
                reason = "Ressource im Gerätefenster abgeschaltet"
            if worker and now-worker.started > 1800:
                reason = "Zeitlimit erreicht"
            if reason or controls.stop.is_set() or controls.paused.is_set():
                recovery.ready(False, now)
                if worker:
                    finish()
                show(link, reason or "Manuell pausiert")
            elif worker:
                show(link, "Berechnet " + worker.profile if worker.profile else "Bereit · prüft Aufträge")
            elif now < rest_until:
                recovery.ready(True, now)
                show(link, "Erholung nach Fremdauftrag")
            elif recovery.ready(True, now):
                show(link, "Bereit · " + ", ".join(permits))
                if now >= next_poll:
                    worker = Worker(origin, token, permits, models)
            else:
                show(link, "Ressourcenprüfung · wartet auf 10 ruhige Sekunden")
            controls.wait(1)
    finally:
        if worker:
            finish()
