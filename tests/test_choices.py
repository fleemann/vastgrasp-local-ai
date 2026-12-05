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
        # Text models and workflows are always listed. What does not fit has no switch and names what it needs.
        beyond = lambda vram: [(g["id"], [(i["id"], i["need"]) for i in g["more"]]) for g in groups(vram)[1:]]
        self.assertEqual(beyond(0), [("ollama", [("qwen2.5-7b", "Braucht eine NVIDIA-Grafikkarte.")]),
                                     ("comfy", [(i, "Braucht eine NVIDIA-Grafikkarte.") for i in ("flux2-klein-4b", "ltx-2.5")])])
        self.assertEqual(beyond(4 * G)[0][1], [("qwen2.5-7b", "Braucht 8 GiB Grafikspeicher. Dieser Rechner hat 4 GiB.")])
        self.assertEqual(beyond(12 * G)[-1], ("comfy", [("ltx-2.5", "Braucht 23 GiB Grafikspeicher. Dieser Rechner hat 12 GiB.")]))
        self.assertFalse(any("on" in i for g in groups(4 * G) for i in g["more"]))
        self.assertEqual(ids(8 * G), [("cpu", []), ("gpu", []), ("ollama", ["qwen2.5-7b"])])
        self.assertEqual(ids(12 * G), [("cpu", []), ("gpu", []), ("ollama", ["qwen2.5-7b"]), ("comfy", ["flux2-klein-4b"])])
        self.assertEqual(ids(24 * G)[-1], ("comfy", ["flux2-klein-4b", "ltx-2.5"]))

    def test_window_states_and_news(self):
        G = setup.GIB
        digest = "d" * 64
        choices = Choices(Settings())
        groups, news = window.catalog(choices, 24 * G, {"qwen2.5:7b": "a" * 64}, {digest: ("qwen3.5:9b", "pro")}, 1)
        text, media = groups[2]["items"], groups[3]["items"]
        self.assertEqual([(i["title"], i["state"], i["on"], i["fresh"]) for i in text],
                         [("Qwen 2.5 · 7B", "ready", True, False), ("qwen3.5:9b", "", False, True)])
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

    def test_edge_window_command(self):
        if sys.platform != "win32":
            self.skipTest("Windows only")
        import windows_startup
        command = windows_startup.app_window("http://127.0.0.1:1/#k")
        if command:  # Edge is part of Windows 11. Without it the window opens as a browser tab.
            self.assertTrue(Path(command[0]).is_file())
            self.assertIn("--app=http://127.0.0.1:1/#k", command)
            self.assertTrue(any(part.startswith("--user-data-dir=") and "VastGrasp" in part for part in command))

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
