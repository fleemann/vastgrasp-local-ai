"""The device window on Linux: a GTK 4 window that shows the client's own local page. No browser, no tabs.

Started by browser_desktop as its own process. The page address arrives on standard input, never on the
command line, where other users of this computer could read its access key. Exit code 3 means GTK or
WebKit is missing; the caller then falls back to a browser.
"""
import os
import sys

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("WebKit", "6.0")
    from gi.repository import Gio, GLib, Gtk, WebKit
except (ImportError, ValueError):
    sys.exit(3)

APP = "com.vastgrasp.LocalAI"


def main():
    url = sys.stdin.readline().strip()
    origin = url.split("/#", 1)[0]
    if not origin.startswith("http://127.0.0.1:") or not origin[17:].isdigit():
        return 2
    if not Gtk.init_check():
        return 3
    app = Gtk.Application(application_id=APP, flags=Gio.ApplicationFlags.NON_UNIQUE)

    def decide(view, decision, kind):
        # This window shows the device page and nothing else. Links to the platform open in the user's browser.
        if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            target = decision.get_navigation_action().get_request().get_uri() or ""
            if not (target == origin or target.startswith(origin + "/")):
                decision.ignore()
                if target.startswith("https://"):
                    Gio.AppInfo.launch_default_for_uri(target, None)
                return True
        return False

    def activate(app):
        window = Gtk.ApplicationWindow(application=app, title="VastGrasp")
        window.set_default_size(620, 940)
        window.set_icon_name(APP)
        view = WebKit.WebView(network_session=WebKit.NetworkSession.new_ephemeral())
        settings = view.get_settings()
        settings.set_enable_developer_extras(False)
        settings.set_javascript_can_open_windows_automatically(False)
        view.connect("decide-policy", decide)
        view.connect("context-menu", lambda *_: True)  # No reload, no "inspect".
        view.connect("notify::title", lambda *_: window.set_title(view.get_title() or "VastGrasp"))
        window.set_child(view)
        view.load_uri(url)
        window.present()

    client = os.getppid()

    def alive():
        # The window belongs to the client that started it and closes with it, however that client ended.
        if os.getppid() != client:
            app.quit()
            return False
        return True

    GLib.timeout_add_seconds(2, alive)
    app.connect("activate", activate)
    return app.run(None)


if __name__ == "__main__":
    sys.exit(main())
