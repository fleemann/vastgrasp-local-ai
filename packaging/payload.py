"""Stage the allowlisted Python payload shared by all native installers."""
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
FILES = ("setup.py", "draft_device.py", "compute_device.py", "compute_graphs.py",
         "compute_profiles.py", "cpu_scene.py", "device_http.py", "device_history.py", "device_link.py", "device_resources.py",
         "macos_cpu.py", "windows_cpu.py", "windows_store.py", "windows_startup.py", "browser_desktop.py", "linux_window.py", "device_settings.py", "device_text.py", "device_setup.py", "device_models.py", "device_desktop.py", "device_supervisor.py", "device_media.py", "device_choices.py", "device_catalog.py", "packaging/device.py")


def stage(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        path = destination / Path(name).name
        shutil.copyfile(ROOT / name, path)
        path.chmod(0o644)


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
