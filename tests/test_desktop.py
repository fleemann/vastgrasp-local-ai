"""Linux desktop contract. Runs unchanged against the installed Ubuntu and Flatpak payloads."""
import dataclasses
import http.client
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib import parse

sys.path.insert(0, ("/app/lib/vastgrasp" if Path("/app/lib/vastgrasp").is_dir() else "/usr/lib/vastgrasp")
                if sys.flags.isolated else str(Path(__file__).resolve().parents[1]))
import device_desktop as ui
import device_link as link
import device_resources as guard
import device_supervisor as supervisor

ID = {"device_id": "dvc_example", "device_token": "dev_"+"x"*43}
CODE = "vdl_"+"a"*43
CARD = guard.GPU(12*guard.GIB, 60, 0, frozenset(), frozenset(), {})
HOST = (16*guard.GIB, 0, 0)


class Pairing(unittest.TestCase):
    def test_real_listener_and_single_redemption(self):
        requests = []
        errors = []
        thread = None
        challenge = None
        old_port = None
        def launch(url):
            nonlocal thread, challenge, old_port
            u = parse.urlsplit(url)
            self.assertEqual((u.scheme, u.hostname, u.path), ("https", "vastgrasp-web-production.up.railway.app", "/device-connect"))
            q = parse.parse_qs(u.query)
            self.assertEqual(set(q), {"state", "port", "challenge"})
            state, challenge, old_port = q["state"][0], q["challenge"][0], int(q["port"][0])
            self.assertEqual(len(state), 43)
            target = link.CALLBACK+"?"+parse.urlencode({"state":state,"code":CODE})
            def call(path, host, expected):
                c = http.client.HTTPConnection("127.0.0.1", old_port, timeout=2)
                c.request("GET", path, headers={"Host":host})
                reply = c.getresponse()
                self.assertEqual(reply.status, expected)
                self.assertEqual(reply.getheader("Location"), link.SITES["staging"][0]+"/#my-devices" if expected == 303 else None)
                self.assertNotIn(CODE.encode(), reply.read())
                c.close()
            def browser():
                try:
                    host = "127.0.0.1:"+str(old_port)
                    for path, authority in [(target,"localhost"),(target.replace(state,"bad"),host),
                                            (target.replace(link.CALLBACK,"/wrong"),host),
                                            (target+"&state="+state,host),("/%2f"+target,host)]:
                        call(path, authority, 400)
                    call(target, host, 303)
                except Exception as exc:
                    errors.append(exc)
            thread = threading.Thread(target=browser)
            thread.start()
        def redeem(url, body, **_):
            requests.append(url)
            self.assertEqual(url, link.STAGING+"/v1/device-links/redeem")
            self.assertEqual(set(body), {"code", "verifier"})
            self.assertEqual(body["code"], CODE)
            self.assertEqual(len(body["verifier"]), 43)
            self.assertEqual(link.challenge(body["verifier"]), challenge)
            with self.assertRaises(OSError):
                socket.create_connection(("127.0.0.1", old_port), timeout=1)
            return ID
        self.assertEqual(link.pair("staging", launch=launch, redeem=redeem, timeout=4), ID)
        thread.join()
        self.assertFalse(errors, errors)
        self.assertEqual(len(requests), 1)

    def test_timeout_never_redeems(self):
        with self.assertRaises(TimeoutError):
            link.pair("pilot", launch=lambda _: None, redeem=lambda *_: self.fail(), timeout=.02)

    def test_private_store_and_lock(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_DATA_HOME=tmp):
            db = link.Store("pilot")
            try:
                self.assertIsNone(db.load())
                with self.assertRaises(BlockingIOError):
                    link.Store("staging")
                db.save(ID)
                db.save_rest(30)
                self.assertTrue(29 < db.rest_left() <= 30)
                self.assertEqual(db.load(), ID)
                path = Path(tmp)/"vastgrasp-device"/"pilot.json"
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                path.chmod(0o644)
                with self.assertRaises(ValueError):
                    db.load()
                db.forget()
                path.symlink_to("/dev/null")
                with self.assertRaises(OSError):
                    db.load()
            finally:
                db.close()

    def test_pair_without_models_resume_and_reauthenticate(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_DATA_HOME=tmp):
            def run(outcome):
                controls = ui.Controls()
                def engine(*args, **kwargs):
                    controls.end()
                    return outcome
                with patch.object(ui, "pair", return_value=ID) as pair, patch.object(ui, "automatic", side_effect=engine):
                    ui.session("staging", controls, lambda *args: None)
                    return pair.call_count
            self.assertEqual(run(None), 1)
            self.assertEqual(run(None), 0)
            self.assertEqual(run("revoked"), 0)
            self.assertEqual(run(None), 1)


class Protection(unittest.TestCase):
    def test_boundaries_and_recovery(self):
        for active in (False, True):
            floor = 2 if active else 4
            self.assertTrue(guard.allowed((floor*guard.GIB,0,0), [CARD], active)[0])
            for host, gpu in [((floor*guard.GIB-1,0,0),CARD), ((HOST[0],25,0),CARD),
                              ((HOST[0],0,5),CARD), (HOST,dataclasses.replace(CARD,temp=82)),
                              (HOST,dataclasses.replace(CARD,busy=40)), (HOST,dataclasses.replace(CARD,free=2*guard.GIB-1))]:
                self.assertFalse(guard.allowed(host,[gpu],active)[0])
        self.assertFalse(guard.allowed(HOST,[])[0])
        self.assertFalse(guard.allowed((float("nan"),0,0),[CARD])[0])
        self.assertIn(supervisor.TEXT, guard.allowed(HOST,[dataclasses.replace(CARD,free=4*guard.GIB)],cached_text=5*guard.GIB)[0])
        rec = guard.Recovery()
        self.assertEqual([rec.ready(ok,t) for ok,t in [(True,1),(True,10),(False,11),(True,12),(True,21),(True,22)]],
                         [False,False,False,False,False,True])

    def test_warm_text_model_only_counts_for_matching_profiles(self):
        profile = supervisor.TEXT2
        resident = {"name": "qa", "size_vram": 5 * guard.GIB}
        with (
            patch.object(supervisor, "probe_services", return_value=([profile], ["Ollama"])),
            patch.object(supervisor, "exchange", return_value={"models": [resident]}),
            patch.object(supervisor, "tier_models", return_value={"flash": "qa"}) as models,
        ):
            cached = supervisor.inventory()[2]
            self.assertEqual(cached, {profile: 5 * guard.GIB})
            gpu = dataclasses.replace(CARD, free=4 * guard.GIB)
            self.assertIn(profile, guard.allowed(HOST, [gpu], cached_text=cached[profile])[0])
            models.return_value["pro"] = "other"
            self.assertEqual(supervisor.inventory()[2], {})

    def test_native_ltx_3090_and_service_topology(self):
        # 512x384, 49-frame native two-stage fixture on a 24-GiB RTX 3090;
        # Comfy reports 20,484 MiB staged for the INT8 LTXAV diffusion model.
        mib = 1024**2
        floor = 22784*mib
        card = dataclasses.replace(CARD, name="NVIDIA GeForce RTX 3090", total=24576*mib,free=23400*mib)
        other = dataclasses.replace(CARD,name="NVIDIA GeForce RTX 3080 Ti",total=12288*mib,free=512*mib,busy=99)
        info = {"type":"cuda","name":"cuda:0 NVIDIA GeForce RTX 3090 : cudaMallocAsync","vram_total":25294995456}
        self.assertEqual(supervisor.comfy_cards([other,card],[info]),[card])
        self.assertIn("ltx_video_v1",guard.allowed(HOST,[card])[0])
        self.assertIn("ltx_video_v1",guard.allowed(HOST,[dataclasses.replace(card,free=floor)])[0])
        self.assertNotIn("ltx_video_v1",guard.allowed(HOST,[dataclasses.replace(card,free=floor-1)])[0])
        self.assertEqual(len(supervisor.comfy_cards([card,card],[info])),2)
        self.assertEqual(len(supervisor.comfy_cards([card,other],[dict(info,name="cuda:1 unknown")])),2)
        self.assertFalse(guard.allowed(HOST,[dataclasses.replace(card,free=2*guard.GIB-1)],True)[0])

    def test_foreign_contexts(self):
        g = dataclasses.replace(CARD,busy=98,compute={99,100},graphics={101},loads={99:90,100:4,101:6})
        self.assertEqual(guard.foreign_load(g,None),98)
        self.assertEqual(guard.foreign_load(g,99),10)
        self.assertGreaterEqual(guard.foreign_load(dataclasses.replace(g,loads={100:60}),99),60)
        self.assertEqual(guard.foreign_load(g,101),98)

    def test_cpu_permit_survives_unavailable_gpu(self):
        controls = ui.Controls()
        shifts = []
        clock = [0]
        def wait(_):
            clock[0] += 1
            if clock[0] == 14:
                controls.end()
        def start(origin, token, profiles, models):
            shifts.append(profiles)
            controls.end()
        controls.wait = wait
        cpu = supervisor.cpu_scene.PROFILE
        with (patch.object(supervisor.time, "monotonic", side_effect=lambda: clock[0]),
              patch.object(supervisor, "inventory", return_value=([cpu, supervisor.TEXT], [], {}, [])),
              patch.object(supervisor, "discover_models", return_value={}),
              patch.object(supervisor, "Nvidia", side_effect=OSError),
              patch.object(supervisor, "host_memory_cpu", return_value=(2*guard.GIB, 0, 0)),
              patch.object(supervisor, "Worker", side_effect=start)):
            supervisor.automatic("staging", ID["device_token"], controls, lambda *_: None)
        self.assertEqual(shifts, [[cpu]])

    def test_pressure_stops_active_job_and_missing_measurements_hold(self):
        controls = ui.Controls()
        statuses = []
        stopped = []
        clock = [0]
        class FakeWorker:
            paid_seconds = 0
            result = "finished"
            profile = last_profile = supervisor.TEXT
            started_job = True
            prompt = None
            def __init__(self,*args):
                self.proc = self
                self.started = clock[0]
            def drain(self): pass
            def is_alive(self): return True
            def close(self): stopped.append(clock[0])
        class Sensor:
            def sample(self):
                if 13 <= clock[0] < 18:
                    raise OSError("sensor")
                return [dataclasses.replace(CARD,temp=88 if clock[0]==12 else 55)]
        def wait(_):
            clock[0] += 1
            if clock[0]==31: controls.end()
        controls.wait = wait
        with patch.object(supervisor.time,"monotonic",side_effect=lambda:clock[0]), \
             patch.object(supervisor,"inventory", return_value=([supervisor.TEXT],["Ollama"],{},[])), \
             patch.object(supervisor,"discover_models",return_value=None), \
             patch.object(supervisor,"exchange",return_value={"job":None}), \
             patch.object(supervisor,"Nvidia",Sensor), patch.object(supervisor,"Worker",FakeWorker), \
             patch.object(supervisor,"service_pid",return_value=None), patch.object(supervisor,"host_memory_cpu",return_value=HOST):
            supervisor.automatic("staging",ID["device_token"],controls,lambda _,s:statuses.append(s))
        self.assertEqual(stopped,[12,31])
        self.assertIn("GPU-Temperatur",statuses)
        self.assertIn("Erforderliche GPU- oder Linux-Messwerte fehlen",statuses)

    def test_paid_backlog_cooldown_and_empty_poll(self):
        from unittest.mock import Mock
        controls, clock, calls, states = ui.Controls(), [0], [], []
        class Backlog:
            profile = last_profile = supervisor.TEXT
            started_job = True
            prompt = None
            result = "finished"
            def __init__(self,*args):
                self.proc = self
                self.started = clock[0]
                calls.append(self.started)
                self.number = len(calls)
                self.paid_seconds = 40 if self.number == 1 else 0
            def drain(self): pass
            def is_alive(self):
                return clock[0] < self.started + (40 if self.number == 1 else 1)
            def close(self): pass
        def wait(_):
            clock[0] += 1
            if clock[0] >= 82: controls.end()
        controls.wait = wait
        store = Mock()
        store.rest_left.return_value = 0
        with patch.object(supervisor.time,"monotonic",side_effect=lambda:clock[0]), \
             patch.object(supervisor,"inventory",return_value=([supervisor.TEXT],["Ollama"],{},[])), \
             patch.object(supervisor,"discover_models",return_value={}), \
             patch.object(supervisor,"exchange",side_effect=AssertionError("legacy poll")), \
             patch.object(supervisor.Nvidia,"__init__",return_value=None), \
             patch.object(supervisor.Nvidia,"sample",return_value=[CARD]), patch.object(supervisor,"Worker",Backlog), \
             patch.object(supervisor,"service_pid",return_value=None), patch.object(supervisor,"host_memory_cpu",return_value=HOST):
            supervisor.automatic("staging",ID["device_token"],controls,lambda _,s:states.append((clock[0],s)),store=store)
        self.assertEqual(calls,[10,70,81])
        self.assertIn((65,"Erholung nach Fremdauftrag"),states)
        store.save_rest.assert_called_once_with(20)

    def test_supervised_compute_stops_blocked_ollama_request(self):
        import json
        from contextlib import ExitStack
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        entered, disconnected = threading.Event(), threading.Event()
        operations = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                self.respond({"job": None})
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/chat":
                    self.assert_local(data)
                    entered.set()
                    self.connection.settimeout(6)
                    if not self.connection.recv(1):
                        disconnected.set()
                    return
                op = self.path.rsplit("/",1)[1]
                operations.append(op)
                if op == "next":
                    self.respond({"job":{"profile":supervisor.TEXT, "task_id":"ct_slow", "credits":5}})
                elif op == "claim":
                    self.respond({"attempt_id":"ca_slow", "profile":supervisor.TEXT, "inputs":[],
                                  "deadline":time.time()+60, "spec":{"messages":[{"role":"user","content":"Test"}],
                                  "max_tokens":16,"json_mode":False,"temperature":0}})
                else:
                    self.respond({})
            def assert_local(self, data):
                assert "Authorization" not in self.headers and data["options"]["num_thread"] == 2
            def respond(self, value):
                payload = json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        # Only the network-isolated installed test image may bind the real inference port.
        if not Path("/opt/tests/test_desktop.py").is_file():
            self.skipTest("installed, network-isolated Ubuntu fixture")
        with ExitStack() as stack:
            for port in (11434,0):
                server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1",port),Handler))
                threading.Thread(target=server.serve_forever,daemon=True).start()
                stack.callback(server.shutdown)
            origin = "http://127.0.0.1:"+str(server.server_port)
            worker = supervisor.Worker(origin,ID["device_token"],[supervisor.TEXT])
            try:
                self.assertTrue(entered.wait(8))
            finally:
                worker.close()
            self.assertTrue(disconnected.wait(2))
            self.assertEqual(operations,["next","claim"])

    def test_blocked_child_stops_and_only_its_prompt_is_cancelled(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        w = supervisor.Worker.__new__(supervisor.Worker)
        w.events, sender = ctx.Pipe(duplex=False)
        w.proc = ctx.Process(target=time.sleep,args=(60,))
        w.proc.start()
        prompt = "114d1f5a-5f83-42fc-a33e-623c26544898"
        w.profile = w.prompt = None
        w.started_job = False
        w.paid_start = None
        w.paid_seconds = 0
        sender.send(("active","flux_image_v1",prompt,True,time.monotonic()-30))
        sender.close()
        with patch.object(supervisor,"exchange",return_value={"cancelled":True}) as api:
            w.close()
        self.assertGreaterEqual(w.paid_seconds,30)
        api.assert_called_once_with(supervisor.COMFY+"/api/jobs/"+prompt+"/cancel",{},timeout=1)


@unittest.skipUnless(os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"), "requires a graphical session")
class Window(unittest.TestCase):
    def test_model_help_click_checks_resources_before_pull(self):
        import device_models
        from gi import require_version
        require_version("Gtk", "4.0")
        from gi.repository import GLib, Gtk
        messages = []
        def session(_, controls, show):
            def inspect():
                win = next(w for w in Gtk.Window.list_toplevels() if w.get_title().endswith("Staging"))
                actions = win.get_child().get_last_child()
                actions.get_last_child().get_prev_sibling().emit("clicked")
                help_window = next(w for w in Gtk.Window.list_toplevels() if w.get_title()=="Modelle einrichten")
                note = help_window.get_child().get_first_child()
                note.get_next_sibling().emit("clicked")
                def finished():
                    if "CPU-Szenen bleiben verfügbar" not in note.get_text():
                        return True
                    messages.append(note.get_text())
                    help_window.close()
                    actions.get_last_child().emit("clicked")
                    return False
                GLib.timeout_add(20, finished)
                GLib.timeout_add_seconds(5, lambda: (actions.get_last_child().emit("clicked"), False)[1] if not messages else False)
                return False
            GLib.idle_add(inspect)
        with (patch.object(ui, "session", side_effect=session),
              patch.object(device_models, "exchange", return_value={"models": []}) as backend,
              patch.object(device_models, "host_memory_cpu", return_value=HOST),
              patch.object(device_models, "Nvidia") as sensor, patch.object(device_models, "model_space", return_value=None)):
            sensor.return_value.sample.return_value = [CARD]
            ui.desktop("staging")
        self.assertEqual(len(messages), 1)
        self.assertIn("Ollama-Volume", messages[0])
        backend.assert_called_once_with(device_models.OLLAMA+"/tags", timeout=3)

    def test_graphical_controls(self):
        from gi import require_version
        require_version("Gtk","4.0")
        from gi.repository import Gtk,GLib
        clicked = []
        def session(_, controls, show):
            show("Verbunden","Modelle fehlen",False)
            def inspect():
                win = next(w for w in Gtk.Window.list_toplevels() if w.get_title()=="VastGrasp · Lokale KI · Staging")
                actions = win.get_child().get_last_child()
                toggle = actions.get_first_child()
                toggle.emit("clicked")
                clicked.append((toggle.get_label(),controls.paused.is_set()))
                actions.get_last_child().emit("clicked")
                return False
            GLib.idle_add(inspect)
        with patch.object(ui,"session",side_effect=session):
            ui.desktop("staging")
        self.assertEqual(clicked,[("Fortsetzen",True)])


if __name__=="__main__":
    unittest.main()

