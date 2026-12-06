"""Trust boundaries and Studio regression fixtures. Also run against the installed payload."""
import hashlib
import io
import json
import os
import struct
import sys
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import Mock, patch
from urllib import error, parse

if sys.flags.isolated:
    sys.path.insert(0, "/usr/lib/vastgrasp")
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import compute_device as device
import compute_profiles as p
from compute_graphs import flux_graph, video_graph
from device_http import PILOT, R2_HOST, signed_url

IMAGE = dict(prompt="Bild", seed=1, width=1920, height=1088)
VIDEO = dict(IMAGE, negative="", width=1280, height=736, fps=24, frames=289)
TEXT = dict(messages=[{"role": "user", "content": "Grün?"}], temperature=0, max_tokens=16384, json_mode=False)
REF = {"url": None, "sha256": "0"*64, "size": p.INPUT_LIMIT, "media_type": "image/png"}


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Profiles(unittest.TestCase):
    def test_idle_offer_requires_an_authenticated_empty_reply(self):
        on_empty = Mock()
        with patch("device_resources.cpu_scene_admitted", return_value=False), patch.object(device, "exchange") as send:
            self.assertFalse(device.one(PILOT, "local-qa", [device.cpu_scene.PROFILE], False, on_empty=on_empty))
            send.assert_not_called()
        on_empty.assert_not_called()
        with patch("device_resources.cpu_scene_admitted", return_value=True), patch.object(device, "exchange", return_value={"job": None}):
            self.assertFalse(device.one(PILOT, "local-qa", [device.cpu_scene.PROFILE], False, on_empty=on_empty))
        on_empty.assert_called_once_with()

    def test_unavailable_queue_does_not_report_an_idle_device(self):
        on_empty = Mock()
        failure = error.HTTPError(PILOT + "/v1/device/compute/next", 500, "Server error", {}, None)
        with patch("device_resources.cpu_scene_admitted", return_value=True), patch.object(device, "exchange", side_effect=failure):
            with self.assertRaises(error.HTTPError):
                device.one(PILOT, "local-qa", [device.cpu_scene.PROFILE], False, on_empty=on_empty)
        on_empty.assert_not_called()

    def test_device_discovery_cannot_grant_a_tier_or_download_a_model(self):
        import draft_device
        flash, private, other = "a"*64, "b"*64, "c"*64
        tags = [{"name": name, "digest": digest} for name, digest in
                (("z", flash), ("a", flash), ("private", private), ("unqualified", other), ("cloud/x", flash))]
        policy = {"flash": [flash], "pro": ["d"*64], "owner_tutor": [private]}
        info = {"capabilities": ["completion"], "model_info": {"general.architecture": "qa", "qa.context_length": 8192}}
        endpoint = PILOT + "/v1/device/text-models"
        def probe(url, body=None, **kwargs):
            if url == endpoint:
                self.assertEqual((body, kwargs["token"]), (None, "device"))
                return {"models": policy}
            self.assertNotIn("token", kwargs)
            return {"/tags": {"models": tags}, "/version": {"version": "0.12.6"}, "/show": info}[url.removeprefix(p.OLLAMA)]
        with patch.dict(os.environ, clear=True), patch.object(p, "exchange", side_effect=probe):
            selected = p.discover_models(PILOT, "device")
            self.assertEqual(selected, {"flash": ("a", flash), "owner_tutor": ("private", private)})
            self.assertEqual(set(p.text_capabilities(selected=selected)), {"flash"})
            self.assertEqual(p.text_capabilities(selected=p.tutor_selection(selected))["pro"]["digest"], private)
            with patch.dict(os.environ, VG_OLLAMA_FLASH_MODEL="z", VG_OLLAMA_PRO_MODEL="unqualified"):
                self.assertEqual(p.discover_models(PILOT, "device"), {**selected, "flash": ("z", flash)})
            with patch.dict(os.environ, VG_OLLAMA_FLASH_MODEL="unqualified"):
                self.assertNotIn("flash", p.discover_models(PILOT, "device"))
            tags[1]["digest"] = other  # The alias changed after discovery.
            self.assertEqual(p.text_capabilities(selected=selected), {})
            with patch.object(device, "exchange", side_effect=AssertionError("compute poll")):
                self.assertFalse(device.one(PILOT, "device", [p.TEXT2], False, selected=selected))
            policy.clear()
            with patch.dict(os.environ, VG_OLLAMA_PRO_MODEL="private"):
                self.assertEqual(p.discover_models(PILOT, "device"), {})
                with patch.object(draft_device, "exchange", side_effect=AssertionError("private poll")):
                    self.assertFalse(draft_device.owner_tutor(PILOT, "device", selected={}))
        missing = error.HTTPError(endpoint, 404, "", {}, None)
        with patch.dict(os.environ, clear=True), patch.object(p, "exchange", side_effect=missing) as network:
            self.assertIsNone(p.discover_models(PILOT, "device"))
            self.assertEqual(p.text_capabilities(), {})
            network.assert_called_once()
            with patch.dict(os.environ, VG_OLLAMA_PRO_MODEL="legacy-alias"):
                self.assertEqual(p.tier_models(), {"pro": "legacy-alias"})

    def test_supervisor_uses_private_binding_only_for_owner_tutor(self):
        import device_supervisor as supervisor
        import draft_device
        digest = "b"*64
        models = {"pro": ("general", "a"*64), "owner_tutor": ("private", digest)}
        job = dict(answer_id="ans_private", attempt=1, model_digest=digest, timeout=60,
                   language="de", question="Welche Farbe?", passages=["Der Ball ist rot."])
        def api(url, body, token):
            if url.endswith("/tutor/next"):
                self.assertEqual(body, {"model_digest": digest})
                return {"job": job}
            self.assertTrue(url.endswith("/tutor/ans_private/submit"))
            self.assertEqual(body, {"attempt": 1, "outcome": "ready", "answer": "Rot.", "passage": 0})
            return {"accepted": True}
        def ollama(url, body=None, **kwargs):
            if url.endswith("/tags"):
                return {"models": [{"name": n, "digest": d} for n,d in models.values()]}
            if url.endswith("/version"):
                return {"version": "0.12.6"}
            self.assertEqual((url, body), (p.OLLAMA+"/show", {"model": "private"}))
            return {"capabilities": ["completion"], "model_info": {"general.architecture":"qa", "qa.context_length":8192}}
        stream = io.BytesIO(b'{"message":{"content":"{\\"answer\\":\\"Rot.\\",\\"passage\\":0}"},"done":true,"done_reason":"stop"}')
        send = Mock()
        with (patch.dict(os.environ, clear=True), patch.object(p, "exchange", side_effect=ollama),
              patch.object(draft_device, "exchange", side_effect=api), patch.object(p, "local_chat", return_value=stream) as chat,
              patch.object(supervisor.ctypes, "CDLL", return_value=Mock(prctl=Mock(return_value=0))),
              patch.object(os, "nice"), patch.object(supervisor.resource, "setrlimit"),
              patch.object(device, "one", side_effect=AssertionError("community queue"))):
            supervisor.do_work(send, os.getppid(), PILOT, "fixture-token", [p.TEXT2], models)
        self.assertEqual(json.loads(chat.call_args.args[0].data)["model"], "private")
        self.assertEqual(send.send.call_args.args, (("finished", True),))

    def test_native_graphs(self):
        # Hashes of the original Studio graphs for these inputs, including all sampler edges.
        flux = flux_graph("prompt", 777, 1920, 1088, ["a.png", "b.png", "c.png"], "story")
        self.assertEqual(digest(flux), "0cd9a458c30c1c9eb286153404779ed6692ddb02fe5ec99faa5227eb83a7f6a1")
        ltx = video_graph("move", "negative", 777, 1280, 720, 289, 24, ["a.png"], "course_ltx25_i2v")
        self.assertEqual(digest(ltx), "a7e4c01b48512815ba4972d4fd3a0eee04121ab10b097a6f0af842c3e127d710")

    def test_wire_limits(self):
        p.validate(p.FLUX, dict(IMAGE, prompt="陽"*16000, seed=2**53-1), [REF]*3)
        p.validate(p.FLUX, dict(IMAGE, width=128, height=128), [])
        p.validate(p.LTX, dict(VIDEO, width=128, height=128), [REF])
        p.validate(p.LTX, dict(VIDEO, negative="陽"*8000), [REF])
        p.validate(p.TEXT, dict(TEXT, messages=[{"role": "user", "content": "ö"*49152}]), [])
        self.assertEqual(p.output_limit(p.LTX, VIDEO), 64*1024**2)
        self.assertEqual(p.output_limit(p.FLUX, IMAGE), 16*1024**2)
        self.assertEqual(p.output_limit(p.TEXT, TEXT), 256*1024)
        self.assertEqual(p.output_limit(p.TEXT, dict(TEXT, max_tokens=1)), 288)
        for profile, spec, inputs in [
            (p.FLUX, dict(IMAGE, width=1936), []), (p.FLUX, dict(IMAGE, height=1104), []),
            (p.FLUX, dict(IMAGE, width=112), []), (p.FLUX, dict(IMAGE, seed=True), []),
            (p.FLUX, dict(IMAGE, seed=2**53), []), (p.FLUX, dict(IMAGE, prompt="\0"), []),
            (p.FLUX, IMAGE, [REF]*4), (p.FLUX, IMAGE, [dict(REF, path="image.png")]),
            (p.LTX, dict(VIDEO, height=752), [REF]), (p.LTX, VIDEO, []),
            (p.LTX, dict(VIDEO, fps=23), [REF]), (p.LTX, dict(VIDEO, frames=18), [REF]),
            (p.LTX, dict(VIDEO, fps=31), [REF]), (p.LTX, dict(VIDEO, negative="a"*8001), [REF]),
            (p.FLUX, dict(IMAGE, workflow={}), []), (p.TEXT, dict(TEXT, model="another"), []),
            (p.TEXT, dict(TEXT, max_tokens=16385), []), (p.TEXT, dict(TEXT, temperature=float("nan")), []),
            (p.TEXT, dict(TEXT, messages=[{"role": "tool", "content": "OK"}]), []),
            (p.TEXT, dict(TEXT, messages=[{"role": "user", "content": "a"*65537}]), []),
            (p.TEXT, dict(TEXT, messages=[{"role": "user", "content": "ö"*49153}]), []),
        ]:
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                p.validate(profile, spec, inputs)

    def test_incomplete_inventory(self):
        graph = flux_graph("x", 0, 256, 256, ["a.png"], "sample")
        info = {n["class_type"]: {"input": {"required": {}}} for n in graph.values()}
        for n in graph.values():
            for key, name in n["inputs"].items():
                if isinstance(name, str) and name.endswith(".safetensors"):
                    info[n["class_type"]]["input"]["required"][key] = ["COMBO", {"options": [name]}]
        def probe(url, **kwargs):
            if url.endswith("/tags"):
                return {"models": [{"name": "other"}]}
            return info
        with patch.object(p, "exchange", side_effect=probe), patch.object(p.cpu_scene, "available", return_value=False):
            self.assertEqual(p.ready_profiles(), [p.FLUX])
            del info["ReferenceLatent"]
            self.assertEqual(p.ready_profiles(), [])
            info["ReferenceLatent"] = {}
            del info["CLIPLoader"]["input"]["required"]["clip_name"]
            self.assertEqual(p.ready_profiles(), [])

    def test_digest_replaced_during_generation_discards_the_result(self):
        spec = dict(TEXT, version=2, tier="pro", num_ctx=65536, effort="high", max_tokens=64000,
                    timeout=120, json_mode={"type": "object"}, model_digest="a"*64)
        cap = {"digest": "a"*64, "efforts": ["low", "medium", "high"], "num_ctx": 65536}
        replacement = dict(cap, digest="b"*64)
        response = io.BytesIO(b'{"message":{"content":"{}"},"done":true,"done_reason":"stop"}')
        with (
            patch.object(p, "tier_models", return_value={"pro": "fixture"}),
            patch.object(p, "text_capabilities", side_effect=[{"pro": cap}, {"pro": replacement}]),
            patch.object(p, "local_chat", return_value=response) as chat,
            self.assertRaises(p.TextRejected) as rejected,
        ):
            p.generate_text(spec, lambda: None)
        self.assertEqual(rejected.exception.reason, "unavailable")
        request = json.loads(chat.call_args.args[0].data)
        self.assertEqual(request["model"], "fixture")
        self.assertEqual(request["think"], "high")
        self.assertEqual(request["format"], spec["json_mode"])
        self.assertEqual(request["options"]["num_ctx"], 65536)
        self.assertEqual(request["options"]["num_predict"], 64000)
        self.assertIs(request["truncate"], False)
        self.assertIs(request["shift"], False)

    def test_strict_tiers_require_local_manifest_and_keep_exact_context(self):
        tags = [{"name": "tested-model", "digest": "a" * 64}]
        info = {
            "version": "0.12.6",
            "capabilities": ["completion", "thinking"],
            "model_info": {"general.architecture": "gptoss", "gptoss.context_length": 131072},
        }
        with patch.dict(os.environ, VG_OLLAMA_PRO_MODEL="", VG_OLLAMA_FLASH_MODEL=""):
            self.assertEqual(p.text_capabilities(tags), {})
        with (
            patch.dict(
                os.environ, VG_OLLAMA_PRO_MODEL="tested-model", VG_OLLAMA_FLASH_MODEL="", VG_OLLAMA_MAX_CONTEXT="65536"
            ),
            patch.object(p, "exchange", return_value=info),
        ):
            self.assertEqual(
                p.text_capabilities(tags),
                {"pro": {"num_ctx": 65536, "digest": "a" * 64, "efforts": ["low", "medium", "high"]}},
            )
            spec = dict(
                TEXT,
                version=2,
                tier="pro",
                num_ctx=65536,
                effort="high",
                max_tokens=64000,
                timeout=1800,
                json_mode={"type": "object"},
                model_digest="a" * 64,
            )
            p.validate(p.TEXT2, spec, [])
            with self.assertRaises(ValueError):
                p.validate(p.TEXT2, dict(spec, num_ctx=64000), [])
            with patch.object(p, "exchange", return_value=dict(info, version="0.12.5")):
                self.assertEqual(p.text_capabilities(tags), {})
            with patch.object(p, "exchange", return_value=dict(info, remote_host="cloud.example")):
                self.assertEqual(p.text_capabilities(tags), {})
            with (
                patch.object(p, "text_capabilities", return_value={"pro": {"digest": "b" * 64}}),
                self.assertRaises(p.TextRejected),
            ):
                p.generate_text(spec, lambda: None)
        with patch.object(device, "text_capabilities", return_value={}), patch.object(device, "exchange") as net:
            self.assertFalse(device.one(PILOT, None, [p.TEXT2], True))
            net.assert_not_called()

    def test_safe_storage(self):
        key = "compute/ct_demo/in-0.blob"
        query = {"X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": "test/20261204/auto/s3/aws4_request",
                 "X-Amz-Date": "20261204T010000Z", "X-Amz-Expires": "120", "X-Amz-SignedHeaders": "host",
                 "X-Amz-Signature": "a"*64}
        url = f"https://{R2_HOST}/bucket/{key}?" + parse.urlencode(query)
        self.assertEqual(signed_url(url, PILOT, "GET", key), url)
        for candidate in (url.replace(R2_HOST, "127.0.0.1"), url.replace(R2_HOST, "user@" + R2_HOST),
                          url.replace(R2_HOST, R2_HOST + ".example"), url.replace("https:", "http:"),
                          url.replace(key, "elsewhere"), url.replace("in-0", "..%2Fin-0"),
                          url + "#extra", url + "\n", url.split("?")[0]):
            with self.assertRaises(ValueError):
                signed_url(candidate, PILOT, "GET", key)
        with self.assertRaises(ValueError):
            signed_url(url, PILOT, "PUT", key, 10)

    def test_png_and_ref_integrity(self):
        def chunk(kind, payload):
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind+payload))
        header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        tail = chunk(b"IDAT", zlib.compress(b"\0"*4)) + chunk(b"IEND", b"")
        clean = p.PNG + header + tail
        self.assertEqual(p.still_png(p.PNG + header + chunk(b"tEXt", b"notes\0sample") + tail), clean)
        for data in (clean[:-1], p.PNG + header + chunk(b"acTL", b"\0"*8) + tail, clean + b"tail"):
            with self.assertRaises(ValueError):
                p.still_png(data)
        with self.assertRaises(ValueError):
            p.still_png(clean, (256, 256))
        offer = {"job": {"profile": p.FLUX, "task_id": "ct_test", "credits": 0}}
        claim = {"attempt_id": "ca_test", "profile": p.FLUX, "inputs": [dict(REF, size=len(clean))],
                 "spec": IMAGE, "deadline": time.time()+60}
        with (patch.object(device, "exchange", side_effect=[offer, claim]) as api,
              patch.object(device, "signed_url"), patch.object(device, "blob", return_value=clean),
              patch.object(device, "upload_ref") as upload, self.assertRaises(ValueError)):
            device.one(PILOT, None, [p.FLUX], True)
        upload.assert_not_called()
        self.assertEqual(api.call_count, 2)

    def test_revoked_lease(self):
        def revoke():
            raise RuntimeError("closed")
        with device.Lease(revoke, time.time() + 0.3) as lease:
            self.assertTrue(lease.failed.wait(1))
            with self.assertRaises(RuntimeError):
                lease.check()


if __name__ == "__main__":
    unittest.main()
