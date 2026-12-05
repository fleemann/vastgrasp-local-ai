"""Desktop and noninteractive entry point for installed VastGrasp clients."""
import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from setup import add_work_options, available, report_profiles, run_worker, validate_options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_work_options(parser)
    args = parser.parse_args()
    validate_options(parser, args, desktop=sys.platform.startswith("linux"))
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
    if sys.platform.startswith("linux"):
        from device_desktop import desktop
        return desktop("staging" if args.staging else "pilot")
    print("VastGrasp · Lokale KI")
    print("1  Nur eigene Entwürfe und Generierungsaufträge berechnen")
    print("2  Auch freigegebene Fremdaufträge berechnen und Credits verdienen")
    print("0  Beenden")
    choice = input("Auswahl: ").strip()
    if choice not in {"1", "2"}:
        return
    args.own = choice == "1"
    ollama = available("ollama")
    if not ollama and not available("comfyui"):
        sys.exit("Starte Ollama oder ComfyUI auf diesem Rechner und öffne VastGrasp erneut.")
    run_worker(args)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except HTTPError as exc:
        sys.exit(f"Verbindung abgewiesen (HTTP {exc.code}). Prüfe die Gerätefreigabe.")
    except (OSError, ValueError, RuntimeError):
        sys.exit("Auftrag fehlgeschlagen. Prüfe Gerätefreigabe, lokale Dienste und Profilgrenzen.")
    if not sys.platform.startswith("linux") and len(sys.argv) == 1 and sys.stdin.isatty():
        try:
            input("Eingabetaste zum Schließen.")
        except (EOFError, KeyboardInterrupt):
            pass
