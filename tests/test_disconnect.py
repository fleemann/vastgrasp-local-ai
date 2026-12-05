"""Device revocation from the client and removal of per-user data. No platform and no real credentials."""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

installed = Path(sys.executable).resolve().parent.parent
sys.path.insert(0, str(installed if (installed / "device_link.py").exists() else Path(__file__).resolve().parents[1]))
import device_desktop as ui
import device_link as link

ID = {"device_id": "dvc_example", "device_token": "dev_" + "x" * 43}


class Memory:
    """Stands in for the protected per-user store."""
    def __init__(self, identity=ID, revoking=False):
        self.identity, self.pending, self.closed = identity, revoking, False

    def load(self):
        return self.identity

    def save(self, identity):
        self.identity = identity

    def forget(self):
        self.identity, self.pending = None, False

    def revoking(self):
        return self.pending

    def set_revoking(self):
        self.pending = True

    def rest_left(self):
        return 0

    def close(self):
        self.closed = True


def refused(code):
    return HTTPError("http://127.0.0.1:9/v1/device/disconnect", code, "", {}, io.BytesIO(b""))


class Disconnect(unittest.TestCase):
    def test_request_and_accepted_answers(self):
        calls = []
        def send(url, body, **options):
            calls.append((url, body, options["token"]))
            return {"device_id": "dvc_example", "revoked": True}
        link.disconnect("staging", ID["device_token"], send=send)
        self.assertEqual(calls, [(link.STAGING + "/v1/device/disconnect", {}, ID["device_token"])])
        def gone(*args, **options):
            raise refused(401)
        link.disconnect("pilot", ID["device_token"], send=gone)  # Already revoked on the website.
        def busy(*args, **options):
            raise refused(503)
        with self.assertRaises(HTTPError):
            link.disconnect("pilot", ID["device_token"], send=busy)
        with self.assertRaises(ValueError):
            link.disconnect("pilot", ID["device_token"], send=lambda *args, **options: {"revoked": False})

    def session(self, store, answers, automatic=("forgotten",)):
        """Run the session until it has shown the wanted number of states."""
        controls = ui.Controls()
        shown, pairs, engine = [], [], list(automatic)
        attempts = []
        def disconnect(environment, token):
            attempts.append((environment, token))
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
        def run(*args, **options):
            return engine.pop(0)
        def show(title, text, retry):
            shown.append((title, retry))
            if title in ("Gerät getrennt",) or not answers and title == "Widerruf ausstehend":
                controls.end()
        with patch.object(ui, "Store", return_value=store), patch.object(ui, "disconnect", disconnect), \
             patch.object(ui, "automatic", side_effect=run) as worker, patch.object(ui, "REVOKE_RETRY", 0), \
             patch.object(ui, "pair", side_effect=AssertionError("no new pairing")):
            ui.session("staging", controls, show, paired=pairs.append, idle=True)
        return shown, pairs, attempts, worker.call_count

    def test_confirmed_revocation_deletes_the_local_key(self):
        store = Memory()
        shown, pairs, attempts, jobs = self.session(store, [None])
        self.assertEqual(attempts, [("staging", ID["device_token"])])
        self.assertEqual((store.identity, store.pending, store.closed), (None, False, True))
        self.assertEqual(shown[-1], ("Gerät getrennt", True))
        self.assertEqual((pairs[0], pairs[-1], jobs), (ID, None, 1))

    def test_unreachable_platform_keeps_the_key_and_stops_work(self):
        store = Memory()
        shown, pairs, attempts, jobs = self.session(store, [OSError(), refused(503)])
        self.assertEqual(len(attempts), 2)  # Retried without accepting work in between.
        self.assertEqual((store.identity, store.pending, jobs), (ID, True, 1))
        self.assertEqual(shown[-1], ("Widerruf ausstehend", True))

    def test_pending_revocation_survives_a_restart(self):
        store = Memory(revoking=True)
        shown, pairs, attempts, jobs = self.session(store, [OSError(), None], automatic=())
        self.assertEqual((jobs, store.identity, len(attempts)), (0, None, 2))
        self.assertEqual([title for title, retry in shown if retry], ["Widerruf ausstehend", "Gerät getrennt"])


@unittest.skipUnless(sys.platform == "win32", "Windows registry and credential store")
class Uninstall(unittest.TestCase):
    def test_user_data_is_removed(self):
        import winreg
        import windows_startup as startup
        base = "Software\\VastGraspTest-" + os.urandom(6).hex()
        key = base + "\\LocalAI"
        with tempfile.TemporaryDirectory() as home:
            data = Path(home) / "VastGrasp"
            (data / "ollama-models").mkdir(parents=True)
            (data / "trials.json").write_text("[]")
            winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + "\\Run").Close()
            try:
                with patch.object(startup, "KEY", key), patch.object(startup, "RUN", base + "\\Run"), \
                     patch.object(startup, "NAME", "VastGrasp Test"), patch.dict(os.environ, {"LOCALAPPDATA": home}):
                    startup.put("Paused", 1)
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + "\\Run", 0, winreg.KEY_SET_VALUE) as run:
                        winreg.SetValueEx(run, "VastGrasp Test", 0, winreg.REG_SZ, "client")
                    self.assertEqual(startup.data_folder(), data)
                    startup.remove()
                    self.assertFalse(startup.autostart_enabled())
                    self.assertFalse(data.exists())
                    with self.assertRaises(OSError):
                        winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)
                with patch.dict(os.environ, {"LOCALAPPDATA": "relative"}):
                    self.assertIsNone(startup.data_folder())
            finally:
                for name in (base + "\\Run", key, base):
                    try:
                        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, name)
                    except OSError:
                        pass

    def test_store_marks_and_clears_a_pending_revocation(self):
        from windows_store import WindowsStore
        with patch.dict(link.SITES, {"selftest": link.SITES["staging"]}):
            try:
                store = WindowsStore("selftest")
            except BlockingIOError:
                self.skipTest("A device client of this user is running.")
            try:
                self.assertFalse(store.revoking())
                store.save(ID)
                store.set_revoking()
                self.assertTrue(store.revoking())
                store.forget()
                self.assertEqual((store.load(), store.revoking()), (None, False))
                store.save(ID)
                store.save_rest(30)
                store.clear()
                self.assertEqual((store.load(), store.get("rest")), (None, None))
            finally:
                store.clear()
                store.close()


if __name__ == "__main__":
    unittest.main()
