"""Bounded JSON requests and bearer-free transfers to the platform's object store."""
import base64
import json
import re
import time
from http.client import IncompleteRead
from urllib import error, parse, request


PILOT = "https://pilot-api-production-64ac24a3.up.railway.app"
STAGING = "https://library-api-production-7a2e5fae.up.railway.app"
# Public object-store origin also used by the native pilot preview client.
R2_HOST = "5532b3402bead6ad819f933f60c1507a.eu.r2.cloudflarestorage.com"


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_origin(value):
    if not isinstance(value, str) or not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", value):
        raise ValueError("Test-API benötigt einen expliziten IPv4-Loopback-Port.")
    if parse.urlsplit(value).port is None:
        raise ValueError("Port fehlt.")
    return value


def check_origin(origin):
    if origin not in (PILOT, STAGING):
        local_origin(origin)


def read_limited(response, limit, timeout, check):
    length = response.headers.get("Content-Length")
    if length is not None and not 0 <= int(length) <= limit:
        raise ValueError("Antwort ist zu groß.")
    end = time.monotonic() + timeout
    data = bytearray()
    while True:
        check()
        if time.monotonic() > end:
            raise TimeoutError("Zeitlimit für die Übertragung erreicht.")
        chunk = response.read1(min(65536, limit - len(data) + 1))
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > limit:
            raise ValueError("Antwort ist zu groß.")
    if length is not None and len(data) != int(length):
        raise IncompleteRead(b"")
    return bytes(data)


def transfer(req, *, timeout, limit, check=lambda: None):
    check()
    with direct_open(req, timeout) as response:
        return read_limited(response, limit, timeout, check)


def direct_open(req, timeout):
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    return opener.open(req, timeout=timeout)


def exchange(url, body=None, token=None, timeout=25, limit=262144, check=lambda: None):
    headers = {"Content-Type": "application/json"}
    if token:
        parts = parse.urlsplit(url)
        check_origin(parts.scheme + "://" + parts.netloc)
        if not parts.path.startswith("/v1/device/"):
            raise ValueError("Ungültiger Geräteendpunkt.")
        headers["Authorization"] = "Bearer " + token
    req = request.Request(url, data=None if body is None else json.dumps(body, allow_nan=False).encode(), headers=headers)
    data = transfer(req, timeout=timeout, limit=limit, check=check)
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError("Ungültige JSON-Antwort.")
    return result


def signed_url(value, origin, method, key, size=None):
    """Recognize only path-style R2 SigV4 or the API's single signed /media grant."""
    check_origin(origin)
    if (not isinstance(value, str) or len(value) > 8192 or not value.isascii()
            or re.search(r"[\x00-\x20\x7f\\#]", value)):
        raise ValueError("Ungültige Speicheradresse.")
    url = parse.urlsplit(value)
    if url.scheme + "://" + url.netloc == origin and not url.query:
        match = re.fullmatch(r"/media/([A-Za-z0-9_-]+)\.[0-9a-f]{64}", url.path)
        if match:
            encoded = match[1]
            grant = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
            if (isinstance(grant, dict) and grant.get("op") == method.lower() and grant.get("key") == key
                    and (method == "GET" or grant.get("len") == size)):
                return value
    if (url.scheme != "https" or url.netloc != R2_HOST or not url.query
            or not re.fullmatch(r"/[a-zA-Z0-9._-]+/" + re.escape(key), url.path)
            or any(part in (".", "..") for part in url.path.split("/"))):
        raise ValueError("Unbekannte Speicheradresse.")
    query = parse.parse_qs(url.query, strict_parsing=True, max_num_fields=6)
    fields = {"X-Amz-" + field for field in ("Algorithm", "Credential", "Date", "Expires", "SignedHeaders", "Signature")}
    if (query.keys() != fields or any(len(v) != 1 for v in query.values())
            or query["X-Amz-Algorithm"] != ["AWS4-HMAC-SHA256"]
            or query["X-Amz-SignedHeaders"] != (["host"] if method == "GET" else ["content-length;host"])
            or not re.fullmatch("[0-9a-f]{64}", query["X-Amz-Signature"][0])):
        raise ValueError("Ungültige Speichersignatur.")
    return value


def blob(value, origin, key, *, limit, data=None, media_type=None, check=lambda: None):
    method = "GET" if data is None else "PUT"
    headers = {} if data is None else {"Content-Type": media_type, "Content-Length": str(len(data))}
    url = signed_url(value, origin, method, key, len(data) if data is not None else None)
    req = request.Request(url, method=method, data=data, headers=headers)
    return transfer(req, timeout=45, limit=limit, check=check)


def retry(operation, check=lambda: None):
    for delay in (0, 1, 3, 6):
        check()
        if delay:
            time.sleep(delay)
            check()
        try:
            return operation()
        except error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or delay == 6:
                raise
        except (error.URLError, ConnectionError, TimeoutError, IncompleteRead):
            if delay == 6:
                raise
