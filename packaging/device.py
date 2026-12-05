"""Desktop and noninteractive entry point for installed VastGrasp clients."""
import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from setup import add_work_options, report_profiles, run_worker, validate_options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_work_options(parser)
    args = parser.parse_args()
    validate_options(parser, args, desktop=True)
    if args.check_text_model or args.install_text_model:
        from device_models import text_model
        try:
            print(text_model(install=args.install_text_model))
        except RuntimeError as exc:
            sys.exit(str(exc))
        return
    if args.check:
        return report_profiles()
    if args.own or args.earn:
        return run_worker(args)
    if sys.platform in ("win32", "darwin"):
        from browser_desktop import desktop
    else:
        from device_desktop import desktop
    return desktop("staging" if args.staging else "pilot")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except HTTPError as exc:
        sys.exit(f"Verbindung abgewiesen (HTTP {exc.code}). Prüfe die Gerätefreigabe.")
    except (OSError, ValueError, RuntimeError):
        sys.exit("Auftrag fehlgeschlagen. Prüfe Gerätefreigabe, lokale Dienste und Profilgrenzen.")
