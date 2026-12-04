"""Linux graphical launcher for browser pairing and supervised earning."""
import os
import threading
from compute_profiles import OLLAMA, MODEL
from device_http import exchange

from device_link import Store, pair, open_browser
from device_supervisor import automatic

HELP = "https://github.com/fleemann/vastgrasp-local-ai#gekoppeltes-gerät-für-generierungsaufträge"


class Controls:
    def __init__(self):
        self.stop = threading.Event()
        self.paused = threading.Event()
        self.connect = threading.Event()
        self.changed = threading.Event()

    def wait(self, seconds):
        self.changed.wait(seconds)
        self.changed.clear()

    def end(self):
        self.stop.set()
        self.changed.set()


def session(environment, controls, show):
    try:
        store = Store(environment)
    except BlockingIOError:
        show("Bereits geöffnet", "Das Gerätefenster läuft bereits.", False)
        return
    try:
        identity = store.load()
        reconnect = False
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
                except (OSError, RuntimeError, ValueError):
                    show("Kopplung ausstehend", "Browserkopplung erneut starten.", True)
                    reconnect = True
                    continue
            if controls.stop.is_set():
                break
            show("Gekoppelt", "Prüfe Verbindung und Modelle.", False)
            outcome = automatic(environment, identity["device_token"], controls,
                                lambda link, status: show(link, status, False), store=store)
            if outcome == "revoked":
                store.forget()
                identity = None
                reconnect = True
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
        note = Gtk.Label(label="Für Textaufträge braucht dieser Rechner Ollama und qwen2.5:7b. "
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
            note.set_text("Ollama wird geprüft. Der Download läuft auf diesem Rechner.")
            def pull():
                try:
                    available = exchange(OLLAMA+"/tags", timeout=3)["models"]
                    if not any(m.get("name")==MODEL for m in available):
                        reply = exchange(OLLAMA+"/pull", {"model": MODEL, "stream": False}, timeout=3600)
                        if reply.get("status") != "success":
                            raise ValueError("Modellinstallation")
                    message = "Das Textmodell ist installiert. Das Gerätefenster erkennt es automatisch."
                except (OSError, ValueError, KeyError, TypeError):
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

