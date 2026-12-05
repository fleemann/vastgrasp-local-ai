"""Device controls in the default browser for the Windows and macOS installers."""
import hmac
import json
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import device_setup
from device_desktop import Controls, session
from device_link import open_browser

PAGE = """<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VastGrasp · Mein Gerät</title><style>
*{box-sizing:border-box}body{margin:3rem auto;padding:0 1rem;max-width:36rem;background:#f4f6f5;color:#172f2a;font:1rem/1.5 system-ui}
main{padding:1.5rem;border:1px solid #c9d3cf;border-radius:1rem;background:white}h1{font-size:1.55rem;margin-top:0}
button{font:inherit;color:inherit;padding:.5rem 1rem;border:1px solid #839b92;border-radius:.5rem;background:#fff;cursor:pointer}
button:first-of-type{background:#184d40;color:white}small{display:block;margin-top:1rem}</style>
<main><h1>VastGrasp · Mein Gerät</h1><strong id="link">Verbindung wird geprüft</strong>
<p role="status" id="status">Geräteclient startet.</p>
<button id="retry" hidden>Erneut anmelden</button> <button id="pause" disabled>Pause</button> <button id="stop">Beenden</button>
<p id="setup">Hardware wird geprüft.</p>
<small>Die Einrichtung läuft automatisch und richtet sich nach der Hardware dieses Rechners. „Beenden“ stoppt die Aufträge auf diesem Gerät.</small></main>
<script nonce="NONCE">
const key=location.hash.slice(1)||sessionStorage.getItem("device-control");
history.replaceState(null,"",location.pathname);
if(key) sessionStorage.setItem("device-control",key);
const find=id=>document.getElementById(id);
async function request(action){
 const r=await fetch("/control",{method:"POST",cache:"no-store",headers:{"Authorization":"Bearer "+key,"Content-Type":"application/json"},body:JSON.stringify({action})});
 if(!r.ok)throw Error();
 const data=await r.json();
 find("link").textContent=data.link;
 find("status").textContent=data.status;
 find("setup").textContent=data.setup;
 find("retry").hidden=!data.retry;
 find("pause").textContent=data.paused?"Fortsetzen":"Pause";
 find("pause").disabled=!data.running;
 find("stop").disabled=data.stopped;
 return !data.stopped;
}
let timer;
async function refresh(action){
 clearTimeout(timer);
 try {if(await request(action))timer=setTimeout(()=>refresh("status"),1500);}
 catch {find("status").textContent="Gerätefenster geschlossen oder nicht erreichbar. Öffne die VastGrasp-App erneut.";find("pause").disabled=true;}
}
for (const action of ["retry","pause","stop"])find(action).onclick=()=>refresh(action);
refresh("status");
</script></html>"""


class Loopback(HTTPServer):
    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self.allow_reuse_address = False
        super().server_bind()

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(2)
        return sock, addr


def desktop(environment):
    controls = Controls()
    lock = threading.Lock()
    state = {"link": "Geräteclient", "status": "Starte Geräteverbindung.", "retry": False,
             "setup": "Hardware wird geprüft."}
    key = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(24)
    activity = time.monotonic()
    first_contact = threading.Event()

    def show(title, status, retry):
        with lock:
            state.update(link=title, status=status, retry=retry)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, kind, body=b""):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                             + f"script-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/" or self.headers.get_all("Host") != [host]:
                return self.reply(404, "text/plain")
            self.reply(200, "text/html; charset=utf-8", PAGE.replace("NONCE", nonce).encode())

        def do_POST(self):
            nonlocal activity
            if (self.path != "/control" or self.headers.get_all("Host") != [host]
                    or self.headers.get_all("Origin") != ["http://" + host]
                    or not hmac.compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + key).encode())):
                return self.reply(403, "text/plain")
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 64 or self.headers.get("Content-Type") != "application/json":
                    raise ValueError()
                action = json.loads(self.rfile.read(length))["action"]
                if action not in ("status", "stop", "pause", "retry"):
                    raise ValueError()
            except (KeyError, ValueError, TypeError):
                return self.reply(400, "text/plain")
            activity = time.monotonic()
            first_contact.set()
            if action == "stop":
                controls.end()
                show("Gerät beendet", "Dieser Rechner übernimmt keine weiteren Aufträge.", False)
            elif action == "pause":
                if controls.paused.is_set():
                    controls.paused.clear()
                else:
                    controls.paused.set()
                controls.changed.set()
            elif action == "retry":
                controls.connect.set()
                controls.changed.set()
            with lock:
                snapshot = dict(state, paused=controls.paused.is_set(), stopped=controls.stop.is_set(),
                                running=state["link"].startswith(("Verbunden", "Gekoppelt", "Verbindung wird")))
            self.reply(200, "application/json", json.dumps(snapshot).encode())

    def run():
        while not first_contact.wait(.25):
            if controls.stop.is_set():
                return
        def note(text):
            with lock:
                state["setup"] = text
        # Downloads continue beside pairing. A daemon thread never delays closing the app.
        threading.Thread(target=device_setup.run, args=(note, controls.stop), daemon=True).start()
        try:
            session(environment, controls, show)
        except Exception:
            show("Gerätebetrieb angehalten", "Prüfe den Zugang zum geschützten Gerätespeicher und starte die App erneut.", False)

    with Loopback(("127.0.0.1", 0), Handler) as server:
        host = "127.0.0.1:" + str(server.server_port)
        server.timeout = .25
        thread = threading.Thread(target=run)
        thread.start()
        try:
            open_browser("http://" + host + "/#" + key)
            while not controls.stop.is_set() and time.monotonic() - activity < 300:
                server.handle_request()
        finally:
            controls.end()
            thread.join()
