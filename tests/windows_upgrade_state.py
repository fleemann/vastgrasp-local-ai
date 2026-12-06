"""Run with the installed runtime on an isolated Windows test profile before and after an MSI upgrade."""
from pathlib import Path
import secrets
import sys

if __name__ == "__main__":
    if sys.platform != "win32" or sys.argv[1:] not in (["seed"], ["verify"]):
        raise SystemExit("Use the installed Windows python.exe with seed or verify.")
    sys.path.insert(0, str(Path(sys.executable).resolve().parents[1]))
    import windows_startup
    from windows_store import WindowsStore

    store = WindowsStore("staging")
    try:
        if sys.argv[1] == "seed":
            if store.load() is not None or store.get("upgrade-probe") is not None or windows_startup.get("Paused", -1) != -1:
                raise SystemExit("An existing pairing or pause setting requires a fresh test user.")
            pairing = {"device_id": "dvc_upgrade_probe", "device_token": "dev_" + secrets.token_hex(24)}
            store.put("upgrade-probe", pairing)
            store.save(pairing)
            windows_startup.put("Paused", 1)
        control = store.get("upgrade-probe")
        pairing_ok = control is not None and store.load() == control
        pause_ok = windows_startup.get("Paused", -1) == 1
        print(f"Separate control present: {control is not None}. Pairing preserved: {pairing_ok}. Pause preserved: {pause_ok}.")
        if not pairing_ok or not pause_ok:
            raise SystemExit(1)
    finally:
        store.close()
