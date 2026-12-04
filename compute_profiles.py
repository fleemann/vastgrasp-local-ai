"""Wire limits, readiness probes and fixed loopback generators for compute jobs."""
import json
import re
import struct
import time
import uuid
import zlib
from http.client import HTTPException
from urllib import parse, request

from compute_graphs import flux_graph, video_graph
from device_http import direct_open, exchange, transfer

FLUX = "flux_image_v1"
LTX = "ltx_video_v1"
TEXT = "ollama_text_v1"
MODEL = "qwen2.5:7b"
OLLAMA = "http://127.0.0.1:11434/api"
COMFY = "http://127.0.0.1:8188"
MIB = 1024 * 1024
INPUT_LIMIT = 16 * MIB
OUTPUTS = {FLUX: ("image/png", 16 * MIB), LTX: ("video/mp4", 64 * MIB), TEXT: ("text/plain", 256 * 1024)}
PNG = b"\x89PNG\r\n\x1a\n"


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def plain(value, maximum, empty=False):
    return (isinstance(value, str) and len(value) <= maximum and (empty or bool(value.strip()))
            and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value))


def output_limit(profile, spec):
    maximum = OUTPUTS[profile][1]
    if profile == TEXT:
        return min(maximum, 256 + 32 * spec["max_tokens"])
    return maximum


def validate(profile, spec, inputs):
    if profile not in OUTPUTS or not isinstance(spec, dict) or not isinstance(inputs, list):
        raise ValueError("Ungültiger Auftrag.")
    if profile == TEXT:
        if (inputs or spec.keys() != {"messages", "max_tokens", "temperature", "json_mode"}
                or not integer(spec["max_tokens"], 1, 16384) or type(spec["json_mode"]) is not bool
                or type(spec["temperature"]) not in (int, float) or not 0 <= spec["temperature"] <= 2):
            raise ValueError("Ungültige Textparameter.")
        messages = spec["messages"]
        if (not isinstance(messages, list) or not 1 <= len(messages) <= 64
                or not all(isinstance(m, dict) and m.keys() == {"role", "content"}
                           and m["role"] in ("system", "user", "assistant") and plain(m["content"], 65536)
                           for m in messages)
                or sum(len(m["content"].encode()) for m in messages) > 98304):
            raise ValueError("Ungültige Nachrichten.")
        return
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


def probe_services():
    ready = []
    services = []
    try:
        models = exchange(OLLAMA + "/tags", timeout=3)["models"]
        services.append("Ollama")
        if any(isinstance(m, dict) and m.get("name") == MODEL for m in models):
            ready.append(TEXT)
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
    return ready, services


def ready_profiles():
    return probe_services()[0]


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


def chat_events(response, check):
    end = time.monotonic() + 600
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


def generate_text(spec, check, *, guarded=False):
    body = {"model": MODEL, "stream": True, "messages": spec["messages"],
            "options": {"num_predict": spec["max_tokens"], "temperature": spec["temperature"], "num_ctx": 32768}}
    if guarded:
        body["options"].update(num_thread=2, num_batch=128, num_gpu=-1)
    if spec["json_mode"]:
        body["format"] = "json"
    req = request.Request(OLLAMA + "/chat", data=json.dumps(body, allow_nan=False).encode(),
                          headers={"Content-Type": "application/json"})
    limit = output_limit(TEXT, spec)
    result = bytearray()
    check()
    # Closing the streaming request also disconnects from a cancelled Ollama generation.
    with direct_open(req, timeout=90) as response:
        for row in chat_events(response, check):
            piece = row.get("message", {}).get("content")
            if not plain(piece, limit, empty=True):
                raise ValueError("Ungültige Textausgabe.")
            result.extend(piece.encode())
            if len(result) > limit:
                raise ValueError("Textausgabe zu groß.")
            if row.get("done") is True:
                if row.get("done_reason") == "length" or not result.strip():
                    raise ValueError("Textausgabe unvollständig.")
                break
        else:
            raise ValueError("Ollama-Datenstrom unvollständig.")
    if spec["json_mode"]:
        json.loads(result)
    return bytes(result)
