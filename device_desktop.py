"""Linux graphical launcher for browser pairing and supervised earning."""
import os
from http.client import HTTPException
import threading
from urllib.error import HTTPError
from device_models import text_model

from device_choices import Choices
from device_link import Store, disconnect, pair, open_browser
from device_supervisor import automatic

REVOKE_RETRY = 60  # Seconds between automatic attempts to revoke the key.
HELP = "https://github.com/fleemann/vastgrasp-local-ai#gekoppeltes-gerät-für-generierungsaufträge"


class Controls:
    def __init__(self):
        self.stop = threading.Event()
        self.paused = threading.Event()
        self.connect = threading.Event()
        self.changed = threading.Event()
        self.forget = threading.Event()
        self.choices = Choices()

    def wait(self, seconds):
        self.changed.wait(seconds)
        self.changed.clear()

    def end(self):
        self.stop.set()
        self.changed.set()


def session(environment, controls, show, paired=lambda identity: None, idle=False):
    try:
        store = Store(environment)
    except BlockingIOError:
        show("Bereits geöffnet", "Das Gerätefenster läuft bereits.", False)
        return
    try:
        identity = store.load()
        reconnect = idle
        if idle and identity is None:
            show("Nicht gekoppelt", "Melde dich an, damit dieser Rechner Aufträge übernimmt.", True)
        while not controls.stop.is_set():
            if identity is None:
                if reconnect and not controls.connect.is_set():
                    controls.wait(1)
                    continue
                controls.connect.clear()
                show("Browseranmeldung", "Bestätige die Kopplung im Browser.", False)
                def tick():
                    if controls.stop.is_set():
                        raise InterruptedError
                try:
                    identity = pair(environment, tick=tick)
                    store.save(identity)
                except InterruptedError:
                    return
                except (OSError, RuntimeError, ValueError) as exc:
                    # Name the cause without passing exception text, URLs or codes to the window.
                    if isinstance(exc, TimeoutError):
                        why = "Die Anmeldung im Browser wurde nicht abgeschlossen."
                    elif isinstance(exc, HTTPError):
                        why = "Die Plattform hat die Kopplung abgelehnt."
                    elif isinstance(exc, OSError):
                        why = "Die Plattform ist nicht erreichbar. Prüfe die Internetverbindung."
                    else:
                        why = "Die Antwort der Plattform war ungültig."
                    show("Kopplung ausstehend", why + " Starte die Anmeldung erneut.", True)
                    reconnect = True
                    continue
            if controls.stop.is_set():
                break
            if store.revoking():
                # The key stays here until the platform confirms. No job is accepted in the meantime.
                show("Widerruf läuft", "Der Geräteschlüssel wird auf der Plattform widerrufen.", False)
                try:
                    disconnect(environment, identity["device_token"])
                except (OSError, HTTPException, RuntimeError, ValueError):
                    show("Widerruf ausstehend", "Die Plattform hat den Widerruf noch nicht bestätigt. Dieser Rechner nimmt keine "
                         "Aufträge mehr an. Der nächste Versuch folgt automatisch.", True)
                    controls.connect.clear()
                    for _ in range(REVOKE_RETRY):
                        if controls.stop.is_set() or controls.connect.is_set():
                            break
                        controls.wait(1)
                    controls.connect.clear()
                    continue
                store.forget()
                identity = None
                reconnect = True
                paired(None)
                show("Gerät getrennt", "Der Geräteschlüssel ist widerrufen und von diesem Rechner gelöscht. "
                     "Für weitere Aufträge erneut koppeln.", True)
                continue
            controls.forget.clear()
            paired(identity)
            show("Gekoppelt", "Prüfe Verbindung und Modelle.", False)
            outcome = automatic(environment, identity["device_token"], controls,
                                lambda link, status: show(link, status, False), store=store)
            if outcome == "forgotten":
                store.set_revoking()  # Survives a restart: an unconfirmed revocation never resumes earning.
            elif outcome == "revoked":
                store.forget()
                identity = None
                reconnect = True
                paired(None)
                show("Gerätezugang widerrufen", "Für weitere Aufträge erneut im Browser koppeln.", True)
    finally:
        store.close()


def desktop(environment):
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk
    if not Gtk.init_check() or not os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY"):
        raise RuntimeError("Grafische Linux-Sitzung erforderlich.")
    controls = Controls()
    loop = GLib.MainLoop()
    window = Gtk.Window(title="VastGrasp · Lokale KI" + (" · Staging" if environment == "staging" else ""))
    window.set_default_size(470, 220)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    for side in ("top", "bottom", "start", "end"):
        getattr(box, "set_margin_"+side)(20)
    window.set_child(box)
    link = Gtk.Label(label="Gerätekopplung", xalign=0)
    link.add_css_class("title-3")
    status = Gtk.Label(label="Der Rechner startet im Verdienstmodus.", xalign=0, wrap=True)
    box.append(link)
    box.append(status)
    actions = Gtk.Box(spacing=8)
    box.append(actions)
    def button(name, click):
        control = Gtk.Button(label=name)
        control.connect("clicked", lambda *_: click())
        actions.append(control)
        return control
    def pause():
        if controls.paused.is_set():
            controls.paused.clear()
            toggle.set_label("Pause")
        else:
            controls.paused.set()
            toggle.set_label("Fortsetzen")
            status.set_text("Pausiert · laufende Arbeit wird angehalten")
        controls.changed.set()
    def again():
        controls.connect.set()
        controls.changed.set()
    def quit_app(*_):
        controls.end()
        loop.quit()
        return True
    toggle = button("Pause", pause)
    retry = button("Erneut koppeln", again)
    retry.set_visible(False)
    help_window = None
    downloading = threading.Event()
    def model_help():
        nonlocal help_window
        if help_window and help_window.get_visible():
            help_window.present()
            return
        help_window = Gtk.Window(title="Modelle einrichten", transient_for=window)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(panel, "set_margin_"+side)(18)
        help_window.set_child(panel)
        note = Gtk.Label(label="CPU-Szenen funktionieren ohne Modell. Für V1-Textaufträge braucht dieser Rechner Ollama und qwen2.5:7b. "
                         "Der optionale Download belegt rund 5 GB im Modellordner von Ollama.",
                         wrap=True, max_width_chars=48, xalign=0)
        panel.append(note)
        def help_button(label, callback):
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda *_: callback())
            panel.append(b)
            return b
        def download():
            if downloading.is_set():
                return
            downloading.set()
            download_button.set_sensitive(False)
            note.set_text("GPU, RAM und der freie Platz im Ollama-Modellordner werden geprüft.")
            def pull():
                try:
                    message = text_model(install=True)
                except RuntimeError as exc:
                    message = str(exc)
                except (OSError, ValueError, TypeError):
                    message = "Ollama konnte den Download nicht bestätigen. Prüfe Dienst und freien Speicher."
                downloading.clear()
                def done():
                    note.set_text(message)
                    download_button.set_sensitive(True)
                    return False
                GLib.idle_add(done)
            threading.Thread(target=pull, daemon=True).start()
        download_button = help_button("Textmodell herunterladen (ca. 5 GB)", download)
        download_button.set_sensitive(not downloading.is_set())
        help_button("Ollama-Installation öffnen", lambda: open_browser("https://ollama.com/download"))
        help_button("Bild- und Videomodelle einrichten", lambda: open_browser(HELP))
        help_window.present()
    button("Modellhilfe", model_help)
    button("Beenden", quit_app)
    toggle.set_sensitive(False)
    last = None
    def show(title, text, can_connect):
        nonlocal last
        value = title, text, can_connect
        if last == value:
            return
        last = value
        def update():
            link.set_text(title)
            status.set_text(text)
            retry.set_label("Widerruf wiederholen" if title.startswith("Widerruf") else "Erneut koppeln")
            retry.set_visible(can_connect)
            toggle.set_sensitive(title.startswith(("Verbunden", "Gekoppelt", "Verbindung wird")))
            return False
        GLib.idle_add(update)
    def run():
        try:
            session(environment, controls, show)
        except Exception:
            # Do not pass exception strings, URLs or secrets to the desktop/log.
            show("Gerätebetrieb angehalten", "Prüfe das private Geräteverzeichnis und starte die App erneut.", False)
    thread = threading.Thread(target=run)
    window.connect("close-request", quit_app)
    window.present()
    thread.start()
    try:
        loop.run()
    finally:
        controls.end()
        window.destroy()
        thread.join()

