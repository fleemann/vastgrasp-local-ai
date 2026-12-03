"""Interactive launcher installed by the native VastGrasp packages."""
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from draft_device import earn
from setup import available


def main():
    print("VastGrasp · Lokale KI")
    if len(sys.argv) == 2 and sys.argv[1] == "--check":
        if not available("ollama"):
            sys.exit("Ollama ist auf diesem Rechner noch nicht gestartet.")
        print("Ollama ist erreichbar.")
        return
    print("1  Nur eigene Kursentwürfe berechnen")
    print("2  Auch fremde Kursentwürfe berechnen und Tokens verdienen")
    print("0  Beenden")
    choice = input("Auswahl: ").strip()
    if choice not in {"1", "2"}:
        return
    if not available("ollama"):
        print("Installiere und starte Ollama von https://ollama.com/download.")
        print("Öffne VastGrasp anschließend erneut.")
        return
    print("Beim ersten Auftrag kann das Textmodell mehrere GB Speicher benötigen.")
    earn("pilot", once=False, own=choice == "1")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
    except HTTPError as exc:
        print(f"Verbindung abgewiesen (HTTP {exc.code}). Prüfe die Gerätefreigabe.")
    except (URLError, OSError, ValueError, RuntimeError) as exc:
        print(f"VastGrasp konnte den Client nicht starten: {exc}")
    if len(sys.argv) == 1 and sys.stdin.isatty():
        try:
            input("Eingabetaste zum Schließen.")
        except (EOFError, KeyboardInterrupt):
            pass
