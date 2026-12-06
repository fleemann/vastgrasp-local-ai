"""Device window for the Windows and macOS installers: an app window on Windows, a browser tab elsewhere."""
import hmac
import json
import math
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import device_setup
from compute_profiles import MODEL, TEXT
from device_catalog import BY_ID, BY_PROFILE, ENTRIES, PENDING, REVISION, VARIANTS, blocked, fits, lacking, variant_lacking
from device_choices import CPU, GPU, OLLAMA, COMFY, NAMES, Choices
from device_desktop import Controls, session
from device_link import SITES, open_browser
from device_resources import low_memory
from device_settings import FileSettings
from device_text import UI, language, localized

# Windows keeps the worker running without its browser tab. Other systems stop with the tab.
startup = None
if sys.platform == "win32":
    import windows_startup as startup

PAGE = """<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VastGrasp · Lokale KI</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23184d40'/%3E%3Cpath d='M8 10l8 13 8-13' fill='none' stroke='%23fff' stroke-width='3.4' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<style>
:root{--ink:#14261f;--soft:#5b6f68;--line:#e2e9e5;--brand:#184d40;--tint:#e8f2ee;--page:#f3f6f4;--warn:#9a5b00;--warn-tint:#fdf1dc}
*{box-sizing:border-box}html{background:var(--page)}
body{margin:0 auto;padding:1.25rem 1.1rem 2rem;max-width:36rem;color:var(--ink);font:15px/1.5 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
header{display:flex;align-items:center;justify-content:space-between;margin:.25rem .35rem 1.1rem}
.brand{display:flex;align-items:center;gap:.7rem;font-size:1.15rem;font-weight:650}.brand small{display:block;font-size:.8rem;font-weight:400;color:var(--soft)}
.mark{width:2.3rem;height:2.3rem;border-radius:.7rem;background:var(--brand);display:grid;place-items:center}
.mark::after{content:"";width:.8rem;height:.8rem;border:solid #fff;border-width:0 .2rem .2rem 0;transform:translateY(-.15rem) rotate(45deg);border-radius:.1rem}
.pill{display:inline-flex;align-items:center;gap:.45rem;padding:.3rem .8rem;border-radius:99px;background:#e6ebe9;color:var(--soft);font-size:.85rem;font-weight:600}
.pill::before{content:"";width:.55rem;height:.55rem;border-radius:50%;background:currentColor}
.pill.good{background:var(--tint);color:var(--brand)}.pill.wait{background:var(--warn-tint);color:var(--warn)}
section{margin-bottom:.9rem;padding:1.1rem 1.25rem;border:1px solid var(--line);border-radius:1.1rem;background:#fff;box-shadow:0 1px 2px #14261f0a}
h2{margin:0 0 .15rem;font-size:.78rem;font-weight:650;letter-spacing:.06em;text-transform:uppercase;color:var(--soft)}
h3{margin:0;font-size:1rem;font-weight:650}p{margin:.2rem 0 0;color:var(--soft)}
#link{display:block;margin-top:.2rem;font-size:1.25rem;font-weight:650}
#ask{margin-top:.9rem;padding:.9rem 1rem;border-radius:.8rem;background:var(--warn-tint)}#ask p{margin:0;color:var(--ink)}
.actions{display:flex;gap:.5rem;margin-top:.9rem}
button{font:inherit;font-weight:600;color:var(--ink);padding:.5rem 1.1rem;border:1px solid #c5d1cc;border-radius:.65rem;background:#fff;cursor:pointer}
button:hover{background:var(--page)}button.main{border-color:var(--brand);background:var(--brand);color:#fff}button.main:hover{background:#123c32}
button.quiet{border-color:transparent;color:var(--soft);padding-inline:.6rem}button:disabled{opacity:.45;cursor:default}
button:focus-visible,.switch input:focus-visible+i{outline:2px solid var(--brand);outline-offset:2px}
.row{display:flex;align-items:center;gap:1rem;padding:.8rem 0;border-top:1px solid var(--line)}.row:first-of-type{border-top:0}
.row>div{flex:1;min-width:0}.row p{font-size:.88rem}
.group{margin-top:.2rem;padding-top:.2rem;border-top:1px solid var(--line)}.group:first-child{border-top:0}
.items{margin:0 0 .7rem;border-radius:.8rem;background:var(--page);padding:.1rem .9rem}.items .row{padding:.7rem 0}
.items.off{opacity:.5}.tag{display:inline-block;margin-left:.45rem;padding:.05rem .5rem;border-radius:99px;font-size:.72rem;font-weight:650;vertical-align:.1rem}
.tag.new{background:var(--brand);color:#fff}.tag.ok{background:var(--tint);color:var(--brand)}.tag.todo{background:var(--warn-tint);color:var(--warn)}
.parts{margin-top:.3rem;font-size:.78rem;color:var(--soft);overflow-wrap:anywhere}
.kind{margin-left:.5rem;font-size:.72rem;font-weight:650;letter-spacing:.04em;color:var(--soft);text-transform:uppercase}
details{margin:0 0 .7rem}summary{cursor:pointer;padding:.35rem .1rem;font-size:.88rem;font-weight:600;color:var(--soft);list-style:none}
summary::-webkit-details-marker{display:none}summary::before{content:"";display:inline-block;margin:0 .55rem .1rem .15rem;width:.4rem;height:.4rem;border:solid var(--soft);border-width:0 .12rem .12rem 0;transform:rotate(-45deg);transition:transform .15s}
details[open] summary::before{transform:rotate(45deg)}details .items{margin:.3rem 0 0;background:none;border:1px dashed #cfd9d4}
details .row h3,details .row p{color:var(--soft)}.need{margin-top:.3rem;font-size:.82rem;font-weight:600;color:var(--warn)}
.switch{position:relative;flex:none;width:2.75rem;height:1.55rem;cursor:pointer}.switch input{position:absolute;inset:0;margin:0;opacity:0;cursor:pointer}
.switch i{position:absolute;inset:0;border-radius:99px;background:#c3cec9;transition:background .15s}
.switch i::after{content:"";position:absolute;top:.2rem;left:.2rem;width:1.15rem;height:1.15rem;border-radius:50%;background:#fff;box-shadow:0 1px 2px #0003;transition:transform .15s}
.switch input:checked+i{background:var(--brand)}.switch input:checked+i::after{transform:translateX(1.2rem)}.switch input:disabled+i{opacity:.4}
#banner{display:flex;align-items:center;gap:.8rem;border-color:var(--brand);background:var(--tint)}#banner div{flex:1}#banner[hidden]{display:none}
footer{margin:.4rem .5rem 0;font-size:.82rem;color:var(--soft)}
</style>
<header><div class="brand"><span class="mark"></span><div>VastGrasp<small>Lokale KI auf diesem Rechner</small></div></div><span class="pill" id="pill">Startet</span></header>
<main>
<section><h2>Verbindung</h2><strong id="link">Verbindung wird geprüft</strong>
<p role="status" id="status">Geräteclient startet.</p>
<div class="actions"><button id="retry" class="main" hidden>Verbinden</button><button id="forget" hidden>Trennen</button></div>
<div id="ask" hidden><p>Dieses Gerät trennen? Der Geräteschlüssel wird auf der Plattform widerrufen und von diesem Rechner gelöscht.</p>
<div class="actions"><button id="sure" class="main">Gerät trennen</button><button id="keep">Abbrechen</button></div></div></section>
<section id="banner" hidden><div><h3>Neu im Katalog</h3><p id="news"></p></div><button id="seen">Gesehen</button></section>
<section><h2>Freigaben</h2><p>Lege fest, was dieser Rechner für Aufträge verwenden darf. Eine Änderung gilt sofort.</p>
<div id="groups"></div><p id="setup">Hardware wird geprüft.</p></section>
<section><h2>Betrieb</h2>
<div class="row"><div><h3>Aufträge annehmen</h3><p>Ausgeschaltet pausiert der Rechner, bleibt aber verbunden.</p></div><label class="switch"><input type="checkbox" id="pause" disabled><i></i></label></div>
<div class="row" id="autorow" hidden><div><h3>Mit Windows starten</h3><p>Der Client arbeitet nach der Anmeldung im Hintergrund.</p></div><label class="switch"><input type="checkbox" id="autostart"><i></i></label></div>
<div class="row"><div><h3>Client beenden</h3><p>Stoppt alle Aufträge bis zum nächsten Start.</p></div><button id="stop">Beenden</button></div></section>
</main><footer id="note"></footer>
<script nonce="NONCE">
const key=location.hash.slice(1)||sessionStorage.getItem("device-control");
history.replaceState(null,"",location.pathname);
if(key) sessionStorage.setItem("device-control",key);
const T=WORDS,t=s=>T[s]||s;
if(Object.keys(T).length){
 document.title=t(document.title);document.documentElement.lang="en";
 const walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 for(let node;node=walk.nextNode();)if(node.parentNode.nodeName!=="SCRIPT"&&T[node.nodeValue.trim()])node.nodeValue=T[node.nodeValue.trim()];
}
const find=id=>document.getElementById(id);
const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;return e;};
function toggle(on,disabled,change){
 const label=make("label","switch"),input=make("input");
 input.type="checkbox";input.checked=on;input.disabled=disabled;input.onchange=()=>change(input.checked);
 label.append(input,make("i"));return label;
}
function row(title,text,control,tags){
 const line=make("div","row"),body=make("div"),head=make("h3","",title);
 for(const [cls,name] of tags||[])head.append(make("span","tag "+cls,name));
 body.append(head,make("p","",text));line.append(body);if(control)line.append(control);return line;
}
const KINDS={ollama:"Ollama",comfy:"ComfyUI"},open=new Map();
let drawn="";
function groups(list){
 const now=JSON.stringify(list);if(now===drawn)return;drawn=now;
 const box=find("groups");box.replaceChildren();
 for(const group of list){
  const part=make("div","group");
  const head=row(group.label,group.note,group.switch?toggle(group.on,false,on=>refresh("allow",{name:group.id,on})):null);
  if(KINDS[group.id])head.querySelector("h3").append(make("span","kind",KINDS[group.id]));
  part.append(head);
  if(group.items.length){
   const items=make("div","items"+(group.on?"":" off"));
   for(const item of group.items){
    const tags=[];
    if(item.fresh)tags.push(["new",t("Neu")]);
    if(item.state==="ready")tags.push(["ok",t("Installiert")]);
    if(item.state==="loading")tags.push(["todo",t("Wird eingerichtet")]);
    if(item.state==="soon")tags.push(["todo",t("Folgt")]);
    if(item.slow&&item.state!=="soon")tags.push(["todo",t("Wenig Grafikspeicher")]);
    if(item.cpu)tags.push(["todo",t("Auf dem Prozessor")]);
    const line=row(item.title,[item.text,item.size].filter(Boolean).join(" · "),
     item.state==="soon"?null:toggle(item.on,!group.on,on=>refresh("item",{id:item.id,on})),tags);
    if(item.parts.length)line.firstChild.append(make("div","parts",t("Dateien")+": "+item.parts.join(", ")));
    items.append(line);
   }
   part.append(items);
  }
  if(group.more.length){
   const fold=make("details"),items=make("div","items");
   fold.open=open.has(group.id)?open.get(group.id):!group.items.length;
   fold.ontoggle=()=>open.set(group.id,fold.open);
   fold.append(make("summary","",t("Nicht für diesen Rechner")+" ("+group.more.length+")"));
   for(const item of group.more){
    const line=row(item.title,[item.text,item.size].filter(Boolean).join(" · "),null,item.fresh?[["new",t("Neu")]]:[]);
    if(item.parts.length)line.firstChild.append(make("div","parts",t("Dateien")+": "+item.parts.join(", ")));
    line.firstChild.append(make("div","need",item.need));
    items.append(line);
   }
   fold.append(items);part.append(fold);
  }
  box.append(part);
 }
}
let pending=0;
async function request(action,extra){
 const turn=++pending;
 const r=await fetch("/control",{method:"POST",cache:"no-store",headers:{"Authorization":"Bearer "+key,"Content-Type":"application/json"},body:JSON.stringify({action,...extra})});
 if(!r.ok)throw Error();
 const data=await r.json();
 if(turn!==pending)return !data.stopped;
 const connected=data.connected;
 const pill=find("pill");
 pill.textContent=t(data.stopped?"Beendet":data.paused?"Pausiert":connected?"Verbunden":data.paired?"Gekoppelt":"Nicht verbunden");
 pill.className="pill"+(data.stopped?"":data.paused||data.paired&&!connected?" wait":connected?" good":"");
 find("link").textContent=data.link;
 find("status").textContent=data.status;
 find("setup").textContent=data.setup;
 find("retry").hidden=!data.retry;
 find("retry").textContent=t(data.revoking?"Widerruf wiederholen":"Verbinden");
 find("forget").hidden=!data.paired||data.revoking;
 if(find("forget").hidden)find("ask").hidden=true;
 find("pause").checked=!data.paused;
 find("pause").disabled=data.stopped||!data.running&&!data.paused;
 find("stop").disabled=data.stopped;
 find("autorow").hidden=data.autostart===null;
 find("autostart").checked=!!data.autostart;
 find("banner").hidden=!data.news.length;
 find("news").textContent=data.news.join(", ");
 find("note").textContent=data.note;
 groups(data.groups);
 return !data.stopped;
}
let timer;
async function refresh(action,extra){
 clearTimeout(timer);
 try {if(await request(action,extra))timer=setTimeout(()=>refresh("status"),1500);}
 catch {find("status").textContent=t("Der Client läuft nicht mehr. Öffne VastGrasp Lokale KI erneut.");find("pill").textContent=t("Beendet");find("pill").className="pill";}
}
for (const action of ["retry","stop","seen"])find(action).onclick=()=>refresh(action);
for (const action of ["pause","autostart"])find(action).onchange=()=>refresh(action);
find("forget").onclick=()=>{find("ask").hidden=false;};
find("keep").onclick=()=>{find("ask").hidden=true;};
find("sure").onclick=()=>{find("ask").hidden=true;refresh("forget");};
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


NOTES = {
    True: "Der Client arbeitet im Hintergrund weiter, auch wenn dieses Fenster geschlossen ist. Über das Startmenü öffnest du "
          "dieses Fenster erneut. „Beenden“ stoppt die Aufträge bis zum nächsten Start. „Trennen“ widerruft den "
          "Geräteschlüssel auf der Plattform.",
    False: "Die Einrichtung läuft automatisch und richtet sich nach der Hardware dieses Rechners. "
           "Der Client arbeitet, solange dieses Fenster offen ist. „Beenden“ stoppt die Aufträge auf diesem Gerät.",
}


ROLES = {"flash": "schnelle Antworten", "pro": "ausführliche Antworten", "owner_tutor": "den eigenen Tutor"}


def catalog(choices, vram, installed, offers, seen, ram=None):
    """Switch groups for the window and the titles of new entries.

    Every group lists what this computer can run, each with its own switch. What its hardware cannot run
    stands apart under "more", without a switch. vram is None until the hardware is read, installed maps
    Ollama model names to digests, offers maps platform-approved digests to (name, role).
    """
    slow = bool(vram) and low_memory(vram) and fits(BY_PROFILE[TEXT], vram, ram)
    cpu = choices.cpu_text  # No card for text models: the processor runs the built-in one after the owner's switch.

    def item(entry):
        why = blocked(entry)
        ready = entry.kind == OLLAMA and MODEL in installed
        on_cpu = cpu and entry.profile == TEXT
        return {"id": entry.id, "title": entry.title, "text": why or entry.text, "size": f"rund {entry.size / 10**9:.0f} GB",
                "parts": list(entry.parts), "on": choices.item(entry.id, not on_cpu), "fresh": entry.revision > seen,
                "slow": slow, "cpu": on_cpu,
                "state": "soon" if why else "ready" if ready else "loading" if choices.allows(entry.profile) else ""}

    def beyond(entry):
        need = lacking(entry, vram, ram)
        return {"id": entry.id, "title": entry.title, "text": entry.text, "size": f"rund {entry.size / 10**9:.0f} GB",
                "parts": list(entry.parts), "need": need,
                "fresh": entry.revision > seen}

    def offered(digest, name, role):
        on = choices.item(digest, False)
        return {"id": digest, "title": name, "text": "Von VastGrasp freigegeben für " + ROLES.get(role, role) + ".",
                "size": "", "parts": [], "on": on, "fresh": not choices.decided(digest), "slow": slow,
                "state": "ready" if digest in installed.values() else "loading" if on and choices.allows(TEXT) else ""}

    groups = [{"id": CPU, "label": "Prozessor", "note": BY_ID["cpu-scenes"].text + " Braucht kein KI-Modell.",
               "on": choices.on[CPU], "switch": True, "items": [], "more": []}]
    if vram is None:
        return groups, []
    shown = [entry for entry in ENTRIES if entry.kind != CPU and (vram and fits(entry, vram, ram)
                                                                    or cpu and entry.profile == TEXT)]
    if any(not (cpu and entry.profile == TEXT) for entry in shown):
        groups.append({"id": GPU, "label": "Grafikkarte", "on": choices.on[GPU], "switch": True, "items": [], "more": [],
                       "note": f"NVIDIA-Karte mit {vram / device_setup.GIB:.0f} GiB. Ohne sie bleiben nur Prozessor-Aufträge."})
    for kind, label, note in ((OLLAMA, "Textmodelle", "Laufen lokal mit Ollama." + (
                                  " Diese Karte hält nur einen Teil des Modells, den Rest rechnet der Prozessor." if slow else
                                  " Ohne passende Grafikkarte rechnet der Prozessor: langsam, und ein Auftrag belegt"
                                  " mehrere GiB Arbeitsspeicher. Deshalb ist das Modell aus, bis du es einschaltest." if cpu else "")),
                              (COMFY, "Bild und Video", "Workflows laufen lokal mit ComfyUI.")):
        items = [item(entry) for entry in shown if entry.kind == kind]
        if kind == OLLAMA and items and not cpu:
            items += [offered(digest, *offer) for digest, offer in offers.items()]
        more = [beyond(entry) for entry in ENTRIES if entry.kind == kind and entry not in shown]
        if kind == OLLAMA:
            # Larger models are always named. Without the platform's approval none of them can be switched on.
            named = set() if cpu else {name for name, role in offers.values()}
            for variant in VARIANTS:
                row = {"id": variant.id, "title": variant.title, "text": variant.text,
                       "size": f"rund {variant.size / 10**9:.0f} GB", "parts": [], "fresh": False}
                need = variant_lacking(variant, vram or 0)
                if need or cpu or not items:
                    more.append(dict(row, need=need or lacking(BY_PROFILE[TEXT], vram, ram)))
                elif variant.name not in named:
                    items.append(dict(row, text=PENDING, on=False, slow=False, state="soon"))
        if not items:
            note += " Für diesen Rechner ist noch nichts dabei."
        groups.append({"id": kind, "label": label, "note": note, "on": choices.on[kind], "switch": bool(items),
                       "items": items, "more": more})
    return groups, [entry["title"] for group in groups for entry in group["items"] if entry["fresh"]]


WINDOW = Path(__file__).resolve().with_name("linux_window.py")


def open_window(url):
    """Own window without browser controls where the system offers one, else a tab in the default browser.

    Returns the process of a window whose closing ends the client, else None.
    """
    program = getattr(startup, "window_program", lambda: None)() if startup else None
    if program:
        try:
            # Windows: a native program. It gets the local address and the access key through a pipe.
            native = subprocess.Popen([str(program)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, close_fds=True)
            native.stdin.write((url.replace("/#", " ", 1) + "\n").encode("ascii"))
            native.stdin.close()
            return None  # The client keeps working after this window is closed.
        except OSError:
            pass
    if sys.platform.startswith("linux") and WINDOW:
        try:
            # The address carries the access key. It goes through a pipe, not through the command line.
            window = subprocess.Popen([sys.executable, "-I", str(WINDOW)],
                                      stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
            window.stdin.write((url + "\n").encode("ascii"))
            window.stdin.close()
            try:
                window.wait(timeout=3)  # GTK or WebKit missing: the window gives up at once.
            except subprocess.TimeoutExpired:
                return window
        except OSError:
            pass
    open_browser(url)
    return None


def desktop(environment, background=False):
    """Returns "restart" if the client must start again, for example on a new local service address."""
    instance = startup.Instance() if startup else None
    if instance and not instance.first:
        instance.signal("show")  # The running client opens its own window. Its key never leaves that process.
        instance.close()
        return None
    controls = Controls()
    store = startup or FileSettings()  # The owner's choices survive a restart on every system.
    controls.choices = Choices(store, device_setup.cpu_mode())
    hardware = {"vram": None, "ram": None}
    installed, offers = {}, {}
    seen = store.get("CatalogSeen", -1)
    if seen < 0:  # First start: the whole catalog is known. Later releases mark what they add.
        seen = REVISION
        store.put("CatalogSeen", seen)
    if store.get("Paused"):
        controls.paused.set()
    access = {}
    restart = threading.Event()
    lock = threading.Lock()
    state = {"link": "Geräteclient", "status": "Starte Geräteverbindung.", "retry": False,
             "setup": "Hardware wird geprüft.", "paired": False, "note": NOTES[bool(startup)]}
    key = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(24)
    lang = language()
    page = PAGE.replace("NONCE", nonce).replace("WORDS", json.dumps({} if lang == "de" else UI)).encode()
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
                             + f"script-src 'nonce-{nonce}'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/" or self.headers.get_all("Host") != [host]:
                return self.reply(404, "text/plain")
            self.reply(200, "text/html; charset=utf-8", page)

        def do_POST(self):
            nonlocal activity, seen
            if (self.path != "/control" or self.headers.get_all("Host") != [host]
                    or self.headers.get_all("Origin") != ["http://" + host]
                    or not hmac.compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + key).encode())):
                return self.reply(403, "text/plain")
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 200 or self.headers.get("Content-Type") != "application/json":
                    raise ValueError()
                body = json.loads(self.rfile.read(length))
                action = body["action"]
                if action not in ("status", "words", "stop", "pause", "retry", "autostart", "forget", "allow", "item", "seen"):
                    raise ValueError()
                if action == "allow" and (body["name"] not in NAMES or not isinstance(body["on"], bool)):
                    raise ValueError()
                with lock:
                    known = {entry.id for entry in ENTRIES if entry.kind != CPU and not blocked(entry)} | set(offers)
                if action == "item" and (body["id"] not in known or not isinstance(body["on"], bool)):
                    raise ValueError()
            except (KeyError, ValueError, TypeError):
                return self.reply(400, "text/plain")
            activity = time.monotonic()
            first_contact.set()
            if action == "words":  # The native window carries the German texts and asks for the rest.
                return self.reply(200, "application/json", json.dumps({} if lang == "de" else UI).encode())
            if action == "stop":
                controls.end()
                show("Gerät beendet", "Dieser Rechner übernimmt keine weiteren Aufträge.", False)
            elif action == "pause":
                if controls.paused.is_set():
                    controls.paused.clear()
                else:
                    controls.paused.set()
                store.put("Paused", controls.paused.is_set())  # A pause survives a restart.
                controls.changed.set()
            elif action == "autostart" and startup:
                enabled = not startup.autostart_enabled()
                startup.put("Autostart", startup.autostart(environment, enabled))
            elif action == "forget":
                controls.forget.set()
                controls.changed.set()
            elif action == "allow":
                controls.choices.set(body["name"], body["on"])
                controls.changed.set()
            elif action == "item":
                controls.choices.set_item(body["id"], body["on"])
                controls.changed.set()
            elif action == "seen":
                seen = REVISION
                store.put("CatalogSeen", seen)
                with lock:
                    undecided = [digest for digest in offers if not controls.choices.decided(digest)]
                for digest in undecided:  # Seen and left off.
                    controls.choices.set_item(digest, False)
            elif action == "retry":
                controls.connect.set()
                controls.changed.set()
            with lock:
                groups, news = catalog(controls.choices, hardware["vram"], installed, offers, seen, hardware["ram"])
                snapshot = dict(localized(dict(state, groups=groups, news=news), lang),
                                paused=controls.paused.is_set(), stopped=controls.stop.is_set(),
                                autostart=startup.autostart_enabled() if startup else None,
                                connected=state["link"].startswith("Verbunden"), revoking=state["link"].startswith("Widerruf"),
                                running=state["link"].startswith(("Verbunden", "Gekoppelt", "Verbindung wird")))
            self.reply(200, "application/json", json.dumps(snapshot).encode())

    def paired(identity):
        with lock:
            state["paired"] = identity is not None
            access.clear()
            if identity:
                access.update(origin=SITES[environment][1], token=identity["device_token"])
        # Once paired, the worker returns with this Windows user. An explicit choice in the window wins.
        if identity and startup and startup.get("Autostart", 1):
            startup.autostart(environment, True)

    def configure():
        def note(text):
            with lock:
                state["setup"] = text
        def platform():
            with lock:
                return dict(access)
        def offer(name, digest, role):
            with lock:
                offers.setdefault(digest, (name, role))
        # A model the platform approves is loaded only after the owner switched it on in this window.
        consent = lambda digest: controls.choices.item(digest, False)
        if device_setup.run(note, controls.stop, platform, controls.choices.allows, consent, offer) == "restart":
            restart.set()
            controls.end()

    def survey():
        """Hardware once, then the installed text models while this computer can run them."""
        vram, ram = device_setup.gpu_memory(), device_setup.total_memory() or None
        with lock:
            hardware.update(vram=vram, ram=ram)
        while TEXT in device_setup.plan(vram, ram) and not controls.stop.is_set():
            try:
                names = device_setup.installed_digests()
            except (OSError, ValueError, TypeError, KeyError):
                names = {}
            with lock:
                installed.clear()
                installed.update(names)
            controls.stop.wait(8)

    def run():
        threading.Thread(target=survey, daemon=True).start()
        while not background and not first_contact.wait(.25):
            if controls.stop.is_set():
                return
        # Downloads continue beside pairing. A daemon thread never delays closing the app.
        threading.Thread(target=configure, daemon=True).start()
        try:
            # A login start never opens the browser on its own. An unpaired device waits for its window.
            session(environment, controls, show, paired=paired, idle=background)
        except Exception:
            show("Gerätebetrieb angehalten", "Prüfe den Zugang zum geschützten Gerätespeicher und starte die App erneut.", False)

    with Loopback(("127.0.0.1", 0), Handler) as server:
        host = "127.0.0.1:" + str(server.server_port)
        server.timeout = .25
        thread = threading.Thread(target=run)
        thread.start()
        window = None
        try:
            if not background:
                window = open_window("http://" + host + "/#" + key)
            while not controls.stop.is_set() and (startup or window or time.monotonic() - activity < 300):
                server.handle_request()
                if window and window.poll() is not None:
                    break  # Linux: the client runs as long as its window is open.
                if instance and instance.requested("show"):
                    open_window("http://" + host + "/#" + key)
                if instance and instance.requested("quit"):
                    controls.end()
        finally:
            controls.end()
            if window and window.poll() is None:
                window.terminate()
            thread.join()
            if instance:
                instance.close()
    return "restart" if restart.is_set() else None
