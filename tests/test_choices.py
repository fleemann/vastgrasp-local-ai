"""The owner's resource switches: what is offered, what is set up, and that a change acts at once."""
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

installed = Path(sys.executable).resolve().parent.parent
sys.path.insert(0, str(installed if (installed / "device_choices.py").exists() else Path(__file__).resolve().parents[1]))
import device_models
import device_resources as guard
import device_setup as setup
import device_supervisor as supervisor
import browser_desktop as window
import device_catalog
from device_choices import COMFY, CPU, GPU, OLLAMA, Choices
from device_desktop import Controls

SCENE = supervisor.cpu_scene.PROFILE
guard.MEASURED = True  # The card rule of the systems with a measured trial run.
guard._cpu_text[:] = [False]  # Not this computer's hardware. The tests name theirs.
# The test computer may be a laptop on its battery. Each test states the power source it means.
supervisor.on_battery = device_models.on_battery = lambda: False
TOKEN = "dev_" + "a" * 40


class Settings:
    def __init__(self, **values):
        self.values = values

    def get(self, name, default=0):
        return self.values.get(name, default)

    def put(self, name, value):
        self.values[name] = int(value)


class Switches(unittest.TestCase):
    def test_each_profile_needs_its_resources(self):
        choices = Choices()
        everything = [SCENE, "ollama_text_v1", "ollama_text_v2", "flux_image_v1", "ltx_video_v1"]
        self.assertEqual(choices.filter(everything), everything)
        choices.set(OLLAMA, False)
        self.assertEqual(choices.filter(everything), [SCENE, "flux_image_v1", "ltx_video_v1"])
        choices.set(COMFY, False)
        self.assertEqual(choices.filter(everything), [SCENE])
        choices.set(OLLAMA, True)
        choices.set(COMFY, True)
        choices.set(GPU, False)
        self.assertEqual(choices.filter(everything), [SCENE])
        choices.set(CPU, False)
        self.assertEqual(choices.filter(everything), [])

    def test_choice_survives_a_restart(self):
        store = Settings(AllowGpu=0)
        choices = Choices(store)
        self.assertEqual(choices.on, {CPU: True, GPU: False, OLLAMA: True, COMFY: True})
        choices.set(CPU, False)
        self.assertEqual(store.values, {"AllowGpu": 0, "AllowCpu": 0})
        self.assertFalse(Choices(store).on[CPU])

    def test_catalog_entry_switches_its_profile(self):
        store = Settings()
        choices = Choices(store)
        self.assertTrue(choices.allows("ollama_text_v1"))
        self.assertFalse(choices.decided("qwen2.5-7b"))
        choices.set_item("qwen2.5-7b", False)
        self.assertEqual(choices.filter([SCENE, "ollama_text_v1", "ollama_text_v2"]), [SCENE, "ollama_text_v2"])
        self.assertEqual(store.values, {"Item_qwen2.5-7b": 0})
        self.assertFalse(Choices(store).allows("ollama_text_v1"))
        self.assertTrue(Choices(store).decided("qwen2.5-7b"))
        for bad in ("", "A", "a b", "x" * 65, "..\\Run"):
            with self.assertRaises(ValueError):
                choices.set_item(bad, True)

    def test_window_sets_apart_what_the_hardware_cannot_run(self):
        G = setup.GIB
        groups = lambda vram: window.catalog(Choices(), vram, {}, {}, 1)[0]
        ids = lambda vram: [(g["id"], [i["id"] for i in g["items"]]) for g in groups(vram) if g["switch"]]
        self.assertEqual([g["id"] for g in groups(None)], ["cpu"])  # Hardware not read yet.
        self.assertEqual(ids(0), [("cpu", [])])
        self.assertEqual(ids(4 * G), [("cpu", [])])
        # A 6 GiB card runs text models partly on the processor, and the window says so.
        self.assertEqual(ids(6 * G), [("cpu", []), ("gpu", []), ("ollama", ["qwen2.5-7b"])])
        self.assertTrue(groups(6 * G)[2]["items"][0]["slow"])
        self.assertFalse(groups(8 * G)[2]["items"][0]["slow"])
        small = window.catalog(Choices(), 6 * G, {}, {}, 1, 8 * G)[0]  # The same card in a computer with 8 GiB.
        self.assertEqual([(g["id"], g["switch"]) for g in small], [("cpu", True), ("ollama", False), ("comfy", False)])
        self.assertEqual(small[1]["more"][0]["need"], "Braucht mit dieser Karte 16 GiB Arbeitsspeicher. Dieser Rechner hat 8 GiB.")
        # Text models and workflows are always listed. What does not fit has no switch and names what it needs.
        beyond = lambda vram: [(g["id"], [(i["id"], i["need"]) for i in g["more"]]) for g in groups(vram)[1:]]
        self.assertEqual(beyond(0), [("ollama", [("qwen2.5-7b", "Braucht eine NVIDIA-Grafikkarte."),
                                                 ("qwen3.5-9b", "Braucht eine NVIDIA-Grafikkarte mit 10 GiB."),
                                                 ("qwen3.5-27b", "Braucht eine NVIDIA-Grafikkarte mit 24 GiB.")]),
                                     ("comfy", [(i, "Braucht eine NVIDIA-Grafikkarte.") for i in ("flux2-klein-4b", "ltx-2.5")])])
        self.assertEqual(beyond(4 * G)[0][1][0], ("qwen2.5-7b", "Braucht 6 GiB Grafikspeicher. Dieser Rechner hat 4 GiB."))
        self.assertEqual(beyond(4 * G)[-1][1][0], ("flux2-klein-4b", "Braucht 10 GiB Grafikspeicher. Dieser Rechner hat 4 GiB."))
        self.assertEqual(beyond(12 * G)[-1], ("comfy", [("ltx-2.5", "Braucht 23 GiB Grafikspeicher. Dieser Rechner hat 12 GiB.")]))
        self.assertFalse(any("on" in i for g in groups(4 * G) for i in g["more"]))
        # The larger text models are named everywhere: with what they need, or as not approved yet.
        self.assertEqual(dict(beyond(8 * G))["ollama"], [("qwen3.5-9b", "Braucht 10 GiB Grafikspeicher. Dieser Rechner hat 8 GiB."),
                                                    ("qwen3.5-27b", "Braucht 24 GiB Grafikspeicher. Dieser Rechner hat 8 GiB.")])
        big = groups(24 * G)[2]["items"]
        self.assertEqual([(i["id"], i["state"], i["text"]) for i in big[1:]],
                         [(v, "soon", "Von VastGrasp noch nicht freigegeben.") for v in ("qwen3.5-9b", "qwen3.5-27b")])
        self.assertEqual(ids(8 * G), [("cpu", []), ("gpu", []), ("ollama", ["qwen2.5-7b"])])
        self.assertEqual(ids(12 * G), [("cpu", []), ("gpu", []), ("ollama", ["qwen2.5-7b", "qwen3.5-9b"]), ("comfy", ["flux2-klein-4b"])])
        self.assertEqual(ids(24 * G)[-1], ("comfy", ["flux2-klein-4b", "ltx-2.5"]))

    def test_small_card_is_admitted_with_its_own_floor(self):
        G = setup.GIB
        host = (6 * G, 0, 0)
        card = lambda total, free: guard.GPU(free, 45, 0, frozenset(), frozenset(), {}, total=total)
        text = lambda total, free, **more: "ollama_text_v1" in guard.allowed(host, [card(total, free)], **more)[0]
        self.assertTrue(text(6 * G, 5 * G))        # A 6 GiB card with 5 GiB free takes most of the model.
        self.assertFalse(text(6 * G, 5 * G - 1))   # Another program holds too much of it.
        self.assertFalse(text(4 * G, 4 * G))       # Too small: slower than the CPU alone.
        self.assertFalse(text(12 * G, 7 * G))      # A full card keeps its floor of 8 GiB.
        self.assertTrue(text(12 * G, 8 * G))
        self.assertTrue(text(6 * G, 2 * G, cached_text=3 * G))  # The loaded model counts as reusable.
        self.assertNotIn("flux_image_v1", guard.allowed(host, [card(6 * G, 6 * G)])[0])
        # Download and trial run wait for 6 GiB of memory on such a card, for 8 GiB on a full one.
        for total, free, expected in ((6 * G, 7 * G, ""), (6 * G, 5 * G, "6 GiB"), (12 * G, 7 * G, "8 GiB")):
            with patch.object(device_models, "host_memory_cpu", return_value=(free, 0, 0)), \
                 patch.object(device_models, "Nvidia", return_value=type("N", (), {"sample": lambda self: [card(total, total)]})()), \
                 patch.object(device_models, "model_space", return_value=50 * G):
                reason = device_models.reserves()
            self.assertTrue(expected in reason and bool(expected) == bool(reason), reason)

    def test_text_on_the_processor_is_the_owners_switch(self):
        G = setup.GIB
        rule = guard.cpu_text
        self.assertEqual([rule(4 * G, 16 * G), rule(0, int(15.7 * G)), rule(4 * G, 8 * G), rule(6 * G, 16 * G), rule(12 * G, 32 * G),
                          rule(0, 0)], [True, True, False, False, False, False])
        choices = Choices(Settings(), True)
        self.assertEqual(choices.filter(["cpu_scene_v1", "ollama_text_v1", "ollama_text_v2"]), ["cpu_scene_v1"])
        groups, news = window.catalog(choices, 4 * G, {}, {"d" * 64: ("qwen3.5:9b", "pro")}, 1, 16 * G)
        self.assertEqual([group["id"] for group in groups], [CPU, OLLAMA, COMFY])  # No card switch without a card job.
        (item,) = groups[1]["items"]
        self.assertEqual((item["id"], item["on"], item["cpu"], item["state"], groups[1]["switch"]),
                         ("qwen2.5-7b", False, True, "", True))
        self.assertIn("bis du es einschaltest", groups[1]["note"])
        choices.set_item("qwen2.5-7b", True)
        self.assertEqual(choices.filter(["ollama_text_v1", "ollama_text_v2"]), ["ollama_text_v1"])
        self.assertEqual(window.catalog(choices, 4 * G, {}, {}, 1, 16 * G)[0][1]["items"][0]["state"], "loading")
        choices.set(CPU, False)
        self.assertFalse(choices.allows("ollama_text_v1"))
        # A job is taken with 7 GiB of memory available, and kept while 1 GiB is left.
        self.assertEqual([guard.cpu_text_allowed((7 * G, 5, 0)), guard.cpu_text_allowed((6 * G, 5, 0)),
                          guard.cpu_text_allowed((2 * G, 20, 0), True), guard.cpu_text_allowed((9 * G, 95, 0))],
                         [True, False, True, False])
        # The download asks for memory only, not for a card.
        with patch.object(guard, "_cpu_text", [True]), patch.object(device_models, "model_space", return_value=50 * G), \
             patch.object(device_models, "Nvidia", side_effect=OSError):
            with patch.object(device_models, "host_memory_cpu", return_value=(9 * G, 0, 0)):
                self.assertEqual(device_models.reserves(), "")
            with patch.object(device_models, "host_memory_cpu", return_value=(6 * G, 0, 0)):
                self.assertIn("7 GiB", device_models.reserves())

    def test_processor_job_is_sized_and_leaves_memory(self):
        import io, json
        import compute_profiles as p
        G = setup.GIB
        spec = {"messages": [{"role": "user", "content": "Hallo"}], "max_tokens": 400, "temperature": 0.2, "json_mode": False}
        answer = lambda: io.BytesIO(b'{"message":{"content":"Hi"},"done":true,"done_reason":"stop"}\n')
        with patch.object(p, "direct_open", side_effect=lambda req, timeout: answer()) as sent:
            with patch.object(guard, "_cpu_text", [True]), patch.object(guard, "host_memory_cpu", return_value=(9 * G, 0, 0)):
                self.assertEqual(p.generate_text(spec, lambda: None, guarded=True), b"Hi")
                body = json.loads(sent.call_args.args[0].data)
                self.assertEqual((body["options"]["num_gpu"], body["options"]["num_ctx"], body["keep_alive"]), (0, 4096, 0))
                self.assertEqual(sent.call_args.kwargs["timeout"], 600)
                long = dict(spec, messages=[{"role": "user", "content": "x" * 40000}])
                with self.assertRaises(RuntimeError):  # 32768 tokens of context need more memory than is free.
                    p.generate_text(long, lambda: None, guarded=True)
                with self.assertRaises(p.TextRejected):
                    p.generate_text(dict(spec, version=2, tier="pro", num_ctx=8192, effort=None, timeout=60,
                                         model_digest="a" * 64), lambda: None, guarded=True)
            p.generate_text(spec, lambda: None, guarded=True)  # With a card the job keeps its fixed limits.
            body = json.loads(sent.call_args.args[0].data)
            self.assertEqual((body["options"]["num_gpu"], body["options"]["num_ctx"], "keep_alive" in body), (-1, 32768, False))
        self.assertEqual([guard.cpu_context([{"content": "x" * n}], 400) for n in (100, 9000, 20000, 60000)], [4096, 8192, 16384, 32768])

    def test_window_states_and_news(self):
        G = setup.GIB
        digest = "d" * 64
        choices = Choices(Settings())
        groups, news = window.catalog(choices, 24 * G, {"qwen2.5:7b": "a" * 64}, {digest: ("qwen3.5:9b", "pro")}, 1)
        text, media = groups[2]["items"], groups[3]["items"]
        self.assertEqual([(i["title"], i["state"], i["on"], i["fresh"]) for i in text],
                         [("Qwen 2.5 · 7B", "ready", True, False), ("qwen3.5:9b", "", False, True),
                          ("Qwen 3.5 · 27B", "soon", False, False)])  # Approved models replace their named variant.
        self.assertEqual(news, ["qwen3.5:9b"])
        # No media runtime is released: both workflows are announced without a switch.
        self.assertEqual([i["state"] for i in media], ["soon", "soon"])
        self.assertEqual(len(media[0]["parts"]), 3)
        choices.set_item(digest, True)
        offered = window.catalog(choices, 24 * G, {}, {digest: ("qwen3.5:9b", "pro")}, 1)[0][2]["items"][1]
        self.assertEqual((offered["state"], offered["on"], offered["fresh"]), ("loading", True, False))
        # A later release with a new entry marks it until the owner has seen it.
        self.assertEqual(window.catalog(choices, 24 * G, {}, {}, 0)[1], ["Qwen 2.5 · 7B", "FLUX.2 klein 4B", "LTX 2.5"])

    def test_platform_model_is_pulled_only_after_the_owner_switched_it_on(self):
        digest = "c" * 64
        reply = {"models": {"pro": [digest]}, "downloads": {digest: {"ollama_name": "qwen3.5:9b"}}}
        pulls, offers = [], []
        local = {}

        def exchange(url, body=None, **options):
            if url.endswith("/pull"):
                pulls.append(body["model"])
                local[body["model"]] = digest
                return {"status": "success"}
            return reply

        consent = set()
        with patch.object(setup, "exchange", exchange), patch.object(setup, "installed_digests", lambda: dict(local)), \
             patch.object(setup, "ollama_version", return_value=setup.MINIMUM), patch.object(setup, "trial"), \
             patch.object(device_models, "reserves", return_value=""):
            args = (lambda line: None, threading.Event(), "https://example.invalid", "t")
            self.assertEqual(setup.approved_models(*args, consent.__contains__, lambda *offer: offers.append(offer)), "pending")
            self.assertEqual((pulls, offers), ([], [("qwen3.5:9b", digest, "pro")]))
            consent.add(digest)
            self.assertIs(setup.approved_models(*args, consent.__contains__, lambda *offer: None), True)
            self.assertEqual(pulls, ["qwen3.5:9b"])

    def test_native_window_program(self):
        if sys.platform != "win32":
            self.skipTest("Windows only")
        import windows_startup
        program = windows_startup.window_program()
        # The installed package carries its own window. No browser is involved.
        self.assertEqual(program, windows_startup.ENTRY.with_name("VastGrasp.exe") if program else None)
        if (windows_startup.ENTRY.parent / "runtime").is_dir():
            self.assertTrue(program and program.is_file())
        self.assertFalse(hasattr(windows_startup, "app_window"))

    def supervise(self, controls, found, events):
        """Run the supervisor on a fake clock. events maps a second to a callable."""
        offers, states = [], []
        clock = [0]

        def wait(_):
            clock[0] += 1
            if clock[0] in events:
                events[clock[0]]()

        def start(origin, token, profiles, models):
            offers.append((clock[0], list(profiles)))
            controls.end()

        controls.wait = wait
        with patch.object(supervisor.time, "monotonic", side_effect=lambda: clock[0]), \
             patch.object(supervisor, "inventory", return_value=(found, [], {}, [])), \
             patch.object(supervisor, "discover_models", return_value={}), \
             patch.object(supervisor, "Nvidia", side_effect=OSError), \
             patch.object(supervisor, "host_memory_cpu", return_value=(2 * guard.GIB, 0, 0)), \
             patch.object(supervisor, "Worker", side_effect=start):
            supervisor.automatic("staging", TOKEN, controls, lambda link, status: states.append((clock[0], status)))
        return offers, states

    def test_jobs_run_only_on_mains_power(self):
        controls = Controls()
        battery = [True]
        with patch.object(supervisor, "on_battery", lambda: battery[0]):
            offers, states = self.supervise(controls, [SCENE], {20: lambda: battery.__setitem__(0, False), 80: controls.end})
        self.assertEqual([profiles for _, profiles in offers], [[SCENE]])
        self.assertGreater(offers[0][0], 20)  # Offered only after the charger is back.
        self.assertTrue(all("Akkubetrieb" in status for second, status in states if second < 20))
        with patch.object(device_models, "on_battery", lambda: True):
            self.assertIn("Netzteil", device_models.reserves())
        # The reading itself: a bool on every system, and the Linux rule on a made-up power supply folder.
        self.assertIs(type(guard.on_battery()), bool)
        import tempfile
        with tempfile.TemporaryDirectory() as folder, patch.object(guard.sys, "platform", "linux"), \
             patch.object(guard, "Path", lambda *_: Path(folder)):
            def supply(name, kind, **more):
                (Path(folder) / name).mkdir(exist_ok=True)
                for key, value in dict(more, type=kind).items():
                    (Path(folder) / name / key).write_text(value + "\n")
            supply("AC", "Mains", online="1")
            supply("BAT0", "Battery", status="Charging")
            supply("mouse", "Battery", status="Discharging", scope="Device")
            self.assertFalse(guard.on_battery())
            supply("BAT0", "Battery", status="Discharging")
            self.assertTrue(guard.on_battery())

    def test_supervisor_offers_nothing_that_is_switched_off(self):
        controls = Controls()
        controls.choices.set(CPU, False)
        offers, states = self.supervise(controls, [SCENE], {20: controls.end})
        self.assertEqual(offers, [])
        self.assertTrue(all("abgeschaltet" in status for _, status in states))

    def test_switching_on_takes_effect_without_a_restart(self):
        controls = Controls()
        controls.choices.set(CPU, False)
        offers, states = self.supervise(controls, [SCENE], {5: lambda: controls.choices.set(CPU, True), 60: controls.end})
        self.assertEqual([profiles for _, profiles in offers], [[SCENE]])
        self.assertGreater(offers[0][0], 5)

    def test_running_job_stops_when_its_resource_is_switched_off(self):
        controls = Controls()
        closed = []

        class Job:
            paid_seconds = 0
            result = "retry"
            profile = last_profile = SCENE
            prompt = None
            offered_profiles = {SCENE}
            started = 0

            def __init__(self, *args):
                self.proc = self

            def is_alive(self):
                return True

            def drain(self):
                pass

            def close(self):
                closed.append(clock[0])
                controls.end()

        clock = [0]

        def wait(_):
            clock[0] += 1
            if clock[0] == 30:
                controls.choices.set(CPU, False)
            if clock[0] == 60:
                controls.end()

        controls.wait = wait
        with patch.object(supervisor.time, "monotonic", side_effect=lambda: clock[0]), \
             patch.object(supervisor, "inventory", return_value=([SCENE], [], {}, [])), \
             patch.object(supervisor, "discover_models", return_value={}), \
             patch.object(supervisor, "host_memory_cpu", return_value=(2 * guard.GIB, 0, 0)), \
             patch.object(supervisor, "Worker", Job):
            supervisor.automatic("staging", TOKEN, controls, lambda *_: None)
        self.assertEqual(closed[:1], [30])

    def test_setup_installs_nothing_while_text_is_switched_off(self):
        stop = threading.Event()
        lines, asked = [], []

        def allowed(profile):
            asked.append(profile)
            if len(asked) == 3:
                stop.set()
            return False

        with patch.object(setup, "gpu_memory", return_value=12 * setup.GIB), patch.object(setup, "settings", None), \
             patch.object(stop, "wait", return_value=False), patch.object(setup, "private_mode") as private, \
             patch.object(setup, "ollama_running") as running, patch.object(setup, "install_ollama") as install, \
             patch.object(device_models, "text_model") as model:
            setup.run(lines.append, stop, None, allowed)
        self.assertEqual(asked, ["ollama_text_v2"] * 3)
        self.assertIn("abgeschaltet", lines[-1])
        for call in (private, running, install, model):
            call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
