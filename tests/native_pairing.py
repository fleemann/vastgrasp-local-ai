"""Exercise pairing, persistent storage, single-instance protection and revocation on a disposable test user."""
from pathlib import Path
import secrets
import socket
import sys
from urllib.parse import parse_qs, urlsplit


def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    sys.path.insert(0, str(root))
    from device_link import Store, pair, challenge, CALLBACK
    proof = {}
    code = "vdl_" + secrets.token_urlsafe(32)
    identity = {"device_id": "dvc_test", "device_token": "dev_" + secrets.token_urlsafe(32)}

    def browser(url):
        parts = urlsplit(url)
        assert parts.scheme == "https" and parts.path == "/device-connect"
        fields = parse_qs(parts.query)
        proof["challenge"] = fields["challenge"][0]
        port = int(fields["port"][0])
        with socket.create_connection(("127.0.0.1", port), timeout=3) as connection:
            message = f"GET {CALLBACK}?state={fields['state'][0]}&code={code} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n"
            connection.sendall(message.encode("ascii"))

    def redeem(url, request, **kwargs):
        assert url.startswith("https://") and request["code"] == code
        assert challenge(request["verifier"]) == proof["challenge"]
        return identity

    store = Store("staging")
    own = False
    try:
        if store.load() is not None:
            raise RuntimeError("Use a disposable OS test account with an empty staging device store.")
        try:
            second = Store("staging")
        except BlockingIOError:
            pass
        else:
            second.close()
            raise AssertionError("Second client obtained the same worker slot.")
        store.save(pair("staging", launch=browser, redeem=redeem, timeout=4))
        own = True
        store.close()
        store = Store("staging")
        assert store.load() == identity
        store.forget()
        own = False
        assert store.load() is None
    finally:
        if own:
            store.forget()
        store.close()
    print("Browser callback, PKCE, persistent device credential, restart, worker lock and revocation passed.")


if __name__ == "__main__":
    main()
