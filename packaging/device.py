"""Desktop and noninteractive entry point for installed VastGrasp clients."""
import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform == "win32":
    # The service address is fixed before any module reads it. Tests and operators may set it themselves.
    import os
    import windows_startup
    if windows_startup.private_port() and "VG_OLLAMA_PORT" not in os.environ:
        os.environ["VG_OLLAMA_PORT"] = str(windows_startup.private_port())
        os.environ["OLLAMA_MODELS"] = str(windows_startup.private_runtime().with_name("ollama-models"))
from setup import add_work_options, report_profiles, run_worker, validate_options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_work_options(parser)
    parser.add_argument("--background", action="store_true", help="Ohne Browserfenster starten (Autostart)")
    parser.add_argument("--quit", action="store_true", help="Den laufenden Geräteclient dieses Benutzers beenden")
    parser.add_argument("--uninstall", action="store_true",
                        help="Gerät trennen sowie Autostart, Einstellungen und Downloads dieses Benutzers entfernen")
    args = parser.parse_args()
    validate_options(parser, args, desktop=True)
    if args.uninstall:
        return remove_user_data()
    if args.quit:
        return quit_running()
    if args.check_text_model or args.install_text_model:
        from device_models import text_model
        try:
            print(text_model(install=args.install_text_model))
        except RuntimeError as exc:
            sys.exit(str(exc))
        return
    if args.check:
        return report_profiles()
    if args.own or args.earn or args.measure_once:
        return run_worker(args)
    # Every system shows the same device window. On Linux it is a GTK window of its own.
    from browser_desktop import desktop
    if sys.platform == "win32":
        if desktop("staging" if args.staging else "pilot", args.background) == "restart":
            import subprocess
            subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), "--background",
                              *(["--staging"] if args.staging else [])], close_fds=True,
                             creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        return None
    return desktop("staging" if args.staging else "pilot")


def quit_running():
    """Used by the installer before files are replaced or removed. Never waits longer than 20 seconds."""
    if sys.platform != "win32":
        return
    import time
    for attempt in range(40):
        instance = windows_startup.Instance()
        running = not instance.first
        if running:
            instance.signal("quit")
        instance.close()
        if not running:
            return
        time.sleep(.5)


def remove_user_data():
    """Run by the installer for the uninstalling user while the program files still exist."""
    if sys.platform != "win32":
        return
    quit_running()
    from device_link import SITES, Store, disconnect
    for environment in SITES:
        try:
            store = Store(environment)
        except (OSError, ValueError):
            continue
        try:
            identity = store.load()
            if identity:
                try:
                    # Without a confirmation the key is still destroyed here. The device list on the website removes the rest.
                    disconnect(environment, identity["device_token"], timeout=5)
                except Exception:
                    pass
        except (OSError, ValueError):
            pass
        finally:
            try:
                store.clear()
            except OSError:
                pass
            store.close()
    windows_startup.remove()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except HTTPError as exc:
        sys.exit(f"Verbindung abgewiesen (HTTP {exc.code}). Prüfe die Gerätefreigabe.")
    except (OSError, ValueError, RuntimeError):
        sys.exit("Auftrag fehlgeschlagen. Prüfe Gerätefreigabe, lokale Dienste und Profilgrenzen.")
