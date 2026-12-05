"""Start the requested loopback APIs, keeping existing compatible services."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from urllib import error, request

from compute_profiles import OUTPUTS, TEXT, TEXT2, FLUX, LTX, ready_profiles
import cpu_scene
from device_http import NoRedirect, local_origin
from draft_device import OWN_PROFILE, PROFILE, earn

ROOT = Path(__file__).resolve().parent
SERVICES = {
    "ollama": ("http://127.0.0.1:11434/api/version", "version"),
    "comfyui": ("http://127.0.0.1:8188/system_stats", "system"),
}


def available(service):
    url, field = SERVICES[service]
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(url, timeout=3) as reply:
            data = json.loads(reply.read(65536))
        if isinstance(data, dict) and data.get(field):
            return True
    except error.HTTPError:
        pass
    except error.URLError as exc:
        if isinstance(exc.reason, ConnectionRefusedError):
            return False
        raise
    raise ValueError(f"{url} liefert keine passende Dienstantwort. Bitte die Portbelegung prüfen.")


def add_work_options(parser):
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--own", action="store_true", help="Aufträge ausschließlich für das eigene Konto berechnen")
    mode.add_argument("--earn", action="store_true", help="Eigene und freigegebene Aufträge übernehmen")
    mode.add_argument("--check-text-model", action="store_true", help="Ressourcen für den optionalen Modelldownload prüfen")
    mode.add_argument("--install-text-model", action="store_true", help="Das geprüfte lokale V1-Textmodell herunterladen")
    parser.add_argument("--staging", action="store_true", help="Mit der VastGrasp-Testplattform koppeln")
    parser.add_argument("--once", action="store_true", help="Einmal nach einem Auftrag sehen")
    parser.add_argument("--check", action="store_true", help="Installierte Profile als JSON ausgeben")
    parser.add_argument("--token-file", "--secret-file", metavar="DATEI", help="Geräteschlüssel aus einer gemounteten Datei lesen")
    parser.add_argument("--profile", action="append", choices=[*OUTPUTS, PROFILE], help="Nur dieses Profil abfragen (wiederholbar)")
    parser.add_argument("--local-api", type=local_origin, metavar="LOOPBACK", help="Isolierte Test-API auf 127.0.0.1")


def run_worker(args):
    earn("staging" if args.staging else "pilot", args.once, own=args.own, token_file=args.token_file,
         local_api=args.local_api, profiles=args.profile)


def report_profiles():
    ready = ready_profiles()
    print(json.dumps({"profiles": ready, "draft_profiles": [OWN_PROFILE, PROFILE] if TEXT in ready else []}))


def validate_options(parser, args, *, desktop=False):
    if args.staging and args.local_api:
        parser.error("--staging und --local-api schließen sich aus")
    if any((args.once, args.staging and not desktop, args.local_api, args.token_file, args.profile)) and not (args.own or args.earn):
        parser.error("Arbeitsoptionen benötigen --own oder --earn")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service", choices=SERVICES, action="append", help="Nur diesen Dienst starten")
    parser.add_argument("--nvidia", action="store_true", help="NVIDIA-GPU in neuen Containern verwenden")
    add_work_options(parser)
    args = parser.parse_args()
    validate_options(parser, args)
    if args.check_text_model or args.install_text_model:
        from device_models import text_model
        try:
            print(text_model(install=args.install_text_model))
        except RuntimeError as exc:
            sys.exit(str(exc))
        return
    if args.check:
        return report_profiles()
    work = args.earn or args.own
    services = args.service
    if work and not services:
        desired = []
        if (not args.profile and not cpu_scene.available()) or set(args.profile or ()).intersection((TEXT, TEXT2, PROFILE)):
            desired.append("ollama")
        if set(args.profile or ()).intersection((FLUX, LTX)):
            desired.append("comfyui")
        services = desired
    services = list(dict.fromkeys(SERVICES if services is None else services))
    pending = [service for service in services if not available(service)]
    if pending:
        compose = ["docker", "compose", "-f", "compose.yaml"]
        if args.nvidia:
            compose += ["-f", "compose.nvidia.yaml"]
        subprocess.run(compose + ["up", "--detach", "--build", "--wait", *pending], cwd=ROOT, check=True)
    for name in services:
        if not available(name):
            raise RuntimeError(f"{name} ist nach dem Start nicht erreichbar.")
        print(f"{name} bereit: {SERVICES[name][0]}")
    if work:
        run_worker(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Installation abgebrochen: {exc}")
