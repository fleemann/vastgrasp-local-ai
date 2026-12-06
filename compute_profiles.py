"""Wire limits, readiness probes and fixed loopback generators for compute jobs."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
import re
import socket
import struct
import threading
import time
import uuid
import zlib
from http.client import HTTPException
from urllib import error, parse, request

import cpu_scene
from compute_graphs import flux_graph, video_graph
from device_http import check_origin, direct_open, exchange, transfer
import device_resources

FLUX = "flux_image_v1"
LTX = "ltx_video_v1"
TEXT = "ollama_text_v1"
TEXT2 = "ollama_text_v2"
MODEL = "qwen2.5:7b"
# A private runtime or an isolated test backend listens on another loopback port.
OLLAMA_PORT = int(os.environ["VG_OLLAMA_PORT"]) if re.fullmatch(r"[1-9][0-9]{3,4}", os.getenv("VG_OLLAMA_PORT", "")) else 11434
OLLAMA = f"http://127.0.0.1:{OLLAMA_PORT}/api"
COMFY = "http://127.0.0.1:8188"
MIB = 1024 * 1024
INPUT_LIMIT = 16 * MIB
OUTPUTS = {
    cpu_scene.PROFILE: ("video/mp4", cpu_scene.LIMIT),
    FLUX: ("image/png", 16 * MIB),
    LTX: ("video/mp4", 64 * MIB),
    TEXT: ("text/plain", 256 * 1024),
    TEXT2: ("text/plain", 2 * MIB),
}
PNG = b"\x89PNG\r\n\x1a\n"


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def plain(value, maximum, empty=False):
    return (isinstance(value, str) and len(value) <= maximum and (empty or bool(value.strip()))
            and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value))


def output_limit(profile, spec):
    maximum = OUTPUTS[profile][1]
    if profile in (TEXT, TEXT2):
        return min(maximum, 256 + 32 * spec["max_tokens"])
    return maximum


def validate(profile, spec, inputs):
    if profile not in OUTPUTS or not isinstance(spec, dict) or not isinstance(inputs, list):
        raise ValueError("Ungültiger Auftrag.")
    if profile in (TEXT, TEXT2):
        keys = {"messages", "max_tokens", "temperature", "json_mode"}
        strict = profile == TEXT2
        if strict:
            keys.update(("version", "tier", "num_ctx", "effort", "timeout", "model_digest"))
        if (
            inputs
            or spec.keys() != keys
            or not integer(spec["max_tokens"], 1, 64000 if strict else 16384)
            or not (type(spec["json_mode"]) is bool or strict and isinstance(spec["json_mode"], dict))
            or type(spec["temperature"]) not in (int, float)
            or not 0 <= spec["temperature"] <= 2
        ):
            raise ValueError("Ungültige Textparameter.")
        if strict and (
            not isinstance(spec["model_digest"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", spec["model_digest"])
            or not integer(spec["version"], 2, 2)
            or spec["tier"] not in ("pro", "flash")
            or not integer(spec["timeout"], 1, 1800)
            or not integer(spec["num_ctx"], 1, 131072)
            or spec["effort"] not in (None, "low", "medium", "high")
        ):
            raise ValueError("Ungültige Textanforderungen.")
        messages = spec["messages"]
        if (not isinstance(messages, list) or not 1 <= len(messages) <= 64
                or not all(isinstance(m, dict) and m.keys() == {"role", "content"}
                           and m["role"] in ("system", "user", "assistant") and plain(m["content"], 65536)
                           for m in messages)
                or sum(len(m["content"].encode()) for m in messages) > 98304):
            raise ValueError("Ungültige Nachrichten.")
        if strict and spec["num_ctx"] < spec["max_tokens"] + 256 + sum(
            32 + len(m["content"].encode()) for m in messages
        ):
            raise ValueError("Kontext reicht für den Auftrag nicht aus.")
        return
    if profile == cpu_scene.PROFILE:
        cpu_scene.validate_spec(spec)
        if len(inputs) != 1:
            raise ValueError("Eine CPU-Szene benötigt genau ein PNG.")
    else:
        fields = {"prompt", "seed", "width", "height"}
        if profile == LTX:
            fields.update(("negative", "frames", "fps"))
        if (spec.keys() != fields or not plain(spec["prompt"], 16000)
                or not integer(spec["seed"], 0, 2**53 - 1)):
            raise ValueError("Ungültige Bildparameter.")
        w, h = spec["width"], spec["height"]
        if (not all(integer(v, 128, 1920) and v % 16 == 0 for v in (w, h))
                or w * h > 1920 * 1088 or len(inputs) > 3):
            raise ValueError("Bildgröße oder Referenzanzahl überschreitet das Limit.")
        if profile == LTX and (len(inputs) != 1 or not plain(spec["negative"], 8000, empty=True)
                                or not integer(spec["frames"], 9, 289) or spec["frames"] % 8 != 1
                                or not integer(spec["fps"], 1, 30) or spec["frames"] - 1 > spec["fps"] * 12
                                or w * h > 1280 * 736):
            raise ValueError("Ungültige Videoparameter.")
    for item in inputs:
        if (not isinstance(item, dict) or item.keys() != {"url", "media_type", "sha256", "size"}
                or item.get("media_type") != "image/png"
                or not integer(item.get("size"), 1, INPUT_LIMIT)
                or not isinstance(item.get("sha256"), str) or not re.fullmatch("[0-9a-f]{64}", item["sha256"])):
            raise ValueError("Ungültige PNG-Referenz.")


def still_png(data, size=None):
    """Keep a single bounded raster and palette/transparency. Drop embedded metadata."""
    if data[:8] != PNG or data[8:16] != b"\0\0\0\rIHDR" or len(data) < 33:
        raise ValueError("Ungültiger PNG-Kopf.")
    w, h = struct.unpack(">II", data[16:24])
    if (not 0 < w <= 8192 or not 0 < h <= 8192 or w*h > 16*1024*1024
            or (size and (w, h) != size)):
        raise ValueError("PNG-Abmessungen außerhalb des Profils.")
    pos = 8
    clean = bytearray(PNG)
    has_data = False
    for _ in range(8192):
        if pos + 12 > len(data):
            break
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 12 + length
        if end > len(data) or zlib.crc32(memoryview(data)[pos+4:end-4]) != int.from_bytes(data[end-4:end], "big"):
            break
        if kind in (b"acTL", b"fcTL", b"fdAT") or kind == b"IHDR" and pos != 8:
            break
        if kind in (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"):
            clean.extend(memoryview(data)[pos:end])
        elif not kind[0] & 32:
            break
        has_data |= kind == b"IDAT" and length > 0
        if kind == b"IEND":
            if length == 0 and end == len(data) and has_data:
                return bytes(clean)
            break
        pos = end
    raise ValueError("Ungültiges oder animiertes PNG.")


def supports(graph, info):
    for node in graph.values():
        definition = info.get(node["class_type"])
        if not isinstance(definition, dict):
            return False
        for field, value in node["inputs"].items():
            if not isinstance(value, str) or not value.endswith(".safetensors"):
                continue
            entry = definition.get("input", {}).get("required", {}).get(field, [])
            options = entry[0] if entry and isinstance(entry[0], list) else []
            if len(entry) > 1 and isinstance(entry[1], dict):
                options = entry[1].get("options", options)
            if value not in options:
                return False
    return True


def select_local_vae(graph, info):
    # Studio's local installation uses the convolutional variant of this same LTX-2.5 VAE.
    if not supports({"vae": graph["vae"]}, info):
        graph["vae"]["inputs"]["vae_name"] = "ltx-2.5-video-vae-conv-bf16.safetensors"


def discover_models(origin, token):
    """Resolve operator digests to local aliases. None denotes a pre-discovery server."""
    check_origin(origin)
    try:
        approved = exchange(origin + "/v1/device/text-models", token=token, timeout=4).get("models")
    except error.HTTPError as exc:
        if exc.code != 404:
            raise
        exc.close()
        return None
    if not isinstance(approved, dict):
        raise ValueError("Ungültige Modellfreigaben.")
    if not approved:
        return {}
    try:
        tags = exchange(OLLAMA + "/tags", timeout=3).get("models")
    except (OSError, HTTPException, ValueError, KeyError):
        return {}  # Image and video jobs can still run without Ollama.
    if not isinstance(tags, list):
        return {}
    installed = {}
    for tag in tags:
        if not isinstance(tag, dict):
            continue
        name, digest = tag.get("name"), tag.get("digest")
        if (isinstance(name, str) and name and not name.endswith(("-cloud", ":cloud")) and not name.startswith("cloud/")
                and isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)):
            installed[name] = digest
    selected = {}
    for role, env in (("flash", "FLASH"), ("pro", "PRO"), ("owner_tutor", "TUTOR")):
        digests = approved.get(role, [])
        if not isinstance(digests, list) or any(not isinstance(d, str) for d in digests):
            raise ValueError("Ungültige Modellfreigaben.")
        override = os.getenv("VG_OLLAMA_" + env + "_MODEL")
        if role == "owner_tutor" and not override:
            pro = os.getenv("VG_OLLAMA_PRO_MODEL")
            if pro and installed.get(pro) in digests:
                override = pro
        names = [override] if override else sorted(installed)
        for digest in digests:
            name = next((n for n in names if installed.get(n) == digest), None)
            if name:
                selected[role] = (name, digest)
                break
    return selected


def tutor_selection(selected):
    if selected is None:
        return None
    return {"pro": selected["owner_tutor"]} if "owner_tutor" in selected else {}


def tier_models(selected=None):
    if selected is not None:
        return {role: binding[0] for role, binding in selected.items()}
    return {tier: name for tier in ("flash", "pro") if (name := os.getenv("VG_OLLAMA_" + tier.upper() + "_MODEL"))}


def text_capabilities(models=None, *, selected=None):
    """Only advertise local, installed models. Never forward model names or service URLs."""
    names = {tier: name for tier, name in tier_models(selected).items() if tier in ("flash", "pro")}
    if not names:
        return {}
    try:
        version = exchange(OLLAMA + "/version", timeout=3)["version"]
        parts = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", version)
        if not parts or tuple(map(int, parts.groups())) < (0, 12, 6):
            return {}  # Earlier /chat handlers silently ignore truncate=False and shift=False.
        if models is None:
            models = exchange(OLLAMA + "/tags", timeout=3)["models"]
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        return {}
    installed = {m["name"]: m.get("digest") for m in models if isinstance(m, dict) and isinstance(m.get("name"), str)}
    caps = {}
    for tier, name in names.items():
        if (
            (selected is not None and installed.get(name) != selected[tier][1])
            or not isinstance(installed.get(name), str)
            or not re.fullmatch(r"[a-f0-9]{64}", installed[name])
            or name.endswith(("-cloud", ":cloud"))
            or name.startswith("cloud/")
        ):
            continue
        try:
            info = exchange(OLLAMA + "/show", {"model": name}, timeout=3, limit=4 * MIB)
            meta = info["model_info"]
            arch = meta["general.architecture"]
            size = meta[arch + ".context_length"]
            capabilities = info.get("capabilities", [])
            if (
                info.get("remote_model")
                or info.get("remote_host")
                or "completion" not in capabilities
                or type(size) is not int
                or size < 1
            ):
                continue
            limit = min(size, int(os.getenv("VG_OLLAMA_MAX_CONTEXT", "131072")), 131072)
            if limit < 1:
                continue
            levels = ["low", "medium", "high"] if arch == "gptoss" else ["low"]
            if arch != "gptoss" and "thinking" in capabilities:
                levels.append("high")
            caps[tier] = {"num_ctx": limit, "efforts": levels, "digest": installed[name]}
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            continue
    return caps


def probe_services(selected=None):
    ready = []
    services = []
    try:
        models = exchange(OLLAMA + "/tags", timeout=3)["models"]
        services.append("Ollama")
        names = {m.get("name") for m in models if isinstance(m, dict)}
        if MODEL in names:
            ready.append(TEXT)
        if (text_capabilities(models, selected=selected)
                or selected and "owner_tutor" in selected and text_capabilities(models, selected=tutor_selection(selected))):
            ready.append(TEXT2)
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        pass
    try:
        info = exchange(COMFY + "/object_info", timeout=5, limit=24*MIB)
        services.append("ComfyUI")
        for profile, graph in (
            (FLUX, flux_graph("", 0, 128, 128, ["ref.png"], "probe")),
            (LTX, video_graph("", "", 0, 128, 128, 9, 24, ["ref.png"], "probe")),
        ):
            if profile == LTX:
                select_local_vae(graph, info)
            if supports(graph, info):
                ready.append(profile)
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        pass
    if cpu_scene.available():
        ready.append(cpu_scene.PROFILE)
    return ready, services


def ready_profiles(selected=None):
    return probe_services(selected)[0]


def upload_ref(data, check):
    name = "vg-" + uuid.uuid4().hex + ".png"
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
            f'Content-Type: image/png\r\n\r\n').encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = request.Request(COMFY + "/upload/image", body, {"Content-Type": "multipart/form-data; boundary=" + boundary})
    row = json.loads(transfer(req, timeout=30, limit=4096, check=check))
    if row.get("name") != name or row.get("subfolder") or row.get("type") != "input":
        raise ValueError("Unerwartete ComfyUI-Eingabedatei.")
    return name


def generate_media(profile, spec, refs, check, *, notify=None):
    prefix = "vg-" + uuid.uuid4().hex
    graph = (flux_graph if profile == FLUX else video_graph)(**spec, refs=refs, prefix=prefix)
    if profile == LTX:
        select_local_vae(graph, exchange(COMFY + "/object_info/VAELoader", check=check))
    node, ext = ("13", "png") if profile == FLUX else ("save", "mp4")
    # The pinned ComfyUI accepts a client-generated ID, including for targeted cancellation.
    pid = str(uuid.uuid4())
    if notify is not None:
        notify(profile, pid)
    try:
        row = exchange(COMFY + "/prompt", {"prompt": graph, "prompt_id": pid}, check=check)
        if row.get("prompt_id") != pid:
            raise ValueError("Unerwartete ComfyUI-Auftragskennung.")
        while True:
            check()
            row = exchange(COMFY + "/history/" + pid, check=check).get(pid)
            if row is not None:
                break
            time.sleep(1)
        if row.get("status", {}).get("status_str") != "success":
            raise ValueError("Lokale Ausführung fehlgeschlagen.")
        for items in row.get("outputs", {}).get(node, {}).values():
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                name = item.get("filename")
                if (item.get("type") == "output" and item.get("subfolder", "") == ""
                        and isinstance(name, str) and re.fullmatch(prefix + r"_[0-9]+_?\." + ext, name)):
                    req = request.Request(COMFY + "/view?" + parse.urlencode({"filename": name, "type": "output"}))
                    data = transfer(req, timeout=45, limit=OUTPUTS[profile][1], check=check)
                    if profile == FLUX:
                        return still_png(data, (spec["width"], spec["height"]))
                    if len(data) >= 24 and data[4:8] == b"ftyp":
                        return data
        raise ValueError("Passende Ausgabedatei fehlt.")
    except BaseException:
        try:
            exchange(COMFY + "/api/jobs/" + pid + "/cancel", {}, timeout=3)
        except (OSError, HTTPException, ValueError):
            pass
        raise


def chat_events(response, check, end):
    total = 0
    pending = bytearray()
    while True:
        check()
        if time.monotonic() >= end:
            raise TimeoutError("Zeitlimit für die Textausgabe erreicht.")
        block = response.read1(65536)
        total += len(block)
        if total > 16*MIB:
            raise ValueError("Ollama-Datenstrom zu groß.")
        parts = block.split(b"\n")
        for part in parts[:-1]:
            pending.extend(part)
            if len(pending) > 2*MIB:
                raise ValueError("Ollama-Ereignis zu groß.")
            yield json.loads(pending)
            pending.clear()
        pending.extend(parts[-1])
        if len(pending) > 2*MIB:
            raise ValueError("Ollama-Ereignis zu groß.")
        if not block:
            if pending:
                yield json.loads(pending)
            return


class TextRejected(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__("Textauftrag abgelehnt: " + reason)


@contextmanager
def local_chat(req, check, end):
    """Disconnect an expired/revoked chat, including while Ollama is still loading the model."""
    url = parse.urlsplit(req.full_url)
    if url.scheme != "http" or url.hostname != "127.0.0.1":
        raise TextRejected("unavailable")
    conn = HTTPConnection(url.hostname, url.port, timeout=max(0.01, end - time.monotonic()))
    done = threading.Event()
    interrupted = []
    try:
        conn.connect()
        sock = conn.sock

        def watch():
            while not done.wait(0.1):
                try:
                    if time.monotonic() >= end:
                        raise TimeoutError("Zeitlimit für die Textausgabe erreicht.")
                    check()
                except Exception as exc:
                    interrupted.append(exc)
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return

        monitor = threading.Thread(target=watch, daemon=True)
        monitor.start()
        try:
            conn.request("POST", url.path, req.data, {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                if response.status != 200:
                    # Read only a bounded local diagnostic. Never send its contents to the platform.
                    detail = response.read(4096).lower()
                    reason = "context" if b"context" in detail or b"too long" in detail else "unavailable"
                    raise TextRejected(reason)
                yield response
        finally:
            done.set()
            monitor.join()
            if interrupted:
                raise interrupted[0]
    finally:
        conn.close()


def generate_text(spec, check, *, guarded=False, selected=None):
    body = {"model": MODEL, "stream": True, "messages": spec["messages"],
            "options": {"num_predict": spec["max_tokens"], "temperature": spec["temperature"], "num_ctx": 32768}}
    strict = spec.get("version") == 2
    if strict:
        tier = spec["tier"]
        cap = text_capabilities(selected=selected).get(tier)
        if not cap or cap["digest"] != spec["model_digest"]:
            raise TextRejected("unavailable")
        if cap["num_ctx"] < spec["num_ctx"]:
            raise TextRejected("context")
        effort = spec["effort"]
        if effort and effort not in cap["efforts"]:
            raise TextRejected("unavailable")
        body.update(model=tier_models(selected)[tier], truncate=False, shift=False)
        body["options"]["num_ctx"] = spec["num_ctx"]
        if effort:
            body["think"] = effort if "medium" in cap["efforts"] else effort == "high"
    on_cpu = guarded and device_resources.cpu_text_here()
    if guarded:
        body["options"].update(num_thread=2, num_batch=128, num_gpu=-1)
    if on_cpu:
        if strict:
            raise TextRejected("unavailable")
        # No card for this model: the processor computes it alone, with a context sized to the job.
        context = device_resources.cpu_context(spec["messages"], spec["max_tokens"])
        if device_resources.host_memory_cpu()[0] < device_resources.CPU_CONTEXTS[context] * device_resources.GIB:
            raise RuntimeError("Für diesen Textauftrag ist nicht genug Arbeitsspeicher frei.")
        body["options"].update(num_gpu=0, num_ctx=context, num_thread=device_resources.cpu_threads())
        body["keep_alive"] = 0  # The model leaves the owner's memory right after the job.
    if spec["json_mode"] is not False:
        body["format"] = spec["json_mode"] if isinstance(spec["json_mode"], dict) else "json"
    req = request.Request(OLLAMA + "/chat", data=json.dumps(body, allow_nan=False).encode(),
                          headers={"Content-Type": "application/json"})
    limit = output_limit(TEXT2 if strict else TEXT, spec)
    result = bytearray()
    check()
    # Closing the streaming request also disconnects from a cancelled Ollama generation.
    timeout = spec.get("timeout", 600)
    end = time.monotonic() + timeout
    # The processor reads a long prompt for minutes before its first token.
    stream = local_chat(req, check, end) if strict else direct_open(req, timeout=timeout if on_cpu else 90)
    with stream as response:
        for row in chat_events(response, check, end):
            if row.get("error"):
                detail = str(row["error"]).lower()
                raise TextRejected("context" if "context" in detail else "incomplete")
            if strict and (row.get("truncated") is True or row.get("done_reason") in ("context", "context_length")):
                raise TextRejected("context")
            piece = row.get("message", {}).get("content")
            if not plain(piece, limit, empty=True):
                raise ValueError("Ungültige Textausgabe.")
            result.extend(piece.encode())
            if len(result) > limit:
                raise ValueError("Textausgabe zu groß.")
            if row.get("done") is True:
                if row.get("done_reason") == "length":
                    raise TextRejected("length")
                if strict and row.get("done_reason") != "stop" or not result.strip():
                    raise ValueError("Textausgabe unvollständig.")
                break
        else:
            raise ValueError("Ollama-Datenstrom unvollständig.")
    if time.monotonic() >= end:
        raise TimeoutError("Zeitlimit für die Textausgabe erreicht.")
    if spec["json_mode"] is not False:
        try:
            value = json.loads(result)
        except (ValueError, RecursionError):
            raise TextRejected("schema") from None
        if strict and not isinstance(value, dict):
            raise TextRejected("schema")
    if strict and text_capabilities(selected=selected).get(spec["tier"], {}).get("digest") != spec["model_digest"]:
        raise TextRejected("unavailable")
    return bytes(result)
