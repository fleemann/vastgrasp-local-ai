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
        self.assertEqual(asked, ["ollama_text_v1"] * 3)
        self.assertIn("abgeschaltet", lines[-1])
        for call in (private, running, install, model):
            call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
