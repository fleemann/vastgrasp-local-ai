"""Start the requested loopback APIs, keeping existing compatible services."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from urllib import error, request

ROOT = Path(__file__).resolve().parent
SERVICES = {
    "ollama": ("http://127.0.0.1:11434/api/version", "version"),
    "comfyui": ("http://127.0.0.1:8188/system_stats", "system"),
}


class LocalOnly(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def available(service):
    url, field = SERVICES[service]
    opener = request.build_opener(request.ProxyHandler({}), LocalOnly())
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service", choices=SERVICES, action="append", help="Nur diesen Dienst starten")
    parser.add_argument("--nvidia", action="store_true", help="NVIDIA-GPU in neuen Containern verwenden")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--own", action="store_true", help="Aufträge ausschließlich für das eigene Konto berechnen")
    mode.add_argument("--earn", action="store_true", help="Ollama starten und Entwurfsaufträge übernehmen")
    parser.add_argument("--staging", action="store_true", help="Mit der VastGrasp-Testplattform koppeln")
    parser.add_argument("--once", action="store_true", help="Einmal nach einem Auftrag sehen")
    args = parser.parse_args()
    work = args.earn or args.own
    if (args.staging or args.once) and not work:
        parser.error("--staging und --once gehören zu --own oder --earn")
    if work and args.service and "ollama" not in args.service:
        parser.error("Der Arbeitsmodus benötigt Ollama")
    services = list(dict.fromkeys(args.service or (["ollama"] if work else SERVICES)))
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
        from draft_device import earn
        earn("staging" if args.staging else "pilot", args.once, own=args.own)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Installation abgebrochen: {exc}")
