"""The owner's choices on Linux and macOS: small whole numbers in one private file. Windows keeps them in the registry."""
import json
import os
from pathlib import Path
import re
import sys


class FileSettings:
    """get and put like windows_startup. A file that cannot be read or written leaves the defaults in place."""
    def __init__(self, folder=None):
        if folder is None:
            base = (Path.home() / "Library" / "Application Support" if sys.platform == "darwin"
                    else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"))
            folder = base / "vastgrasp-device"  # The private folder of the device pairing.
        self.path = Path(folder) / "settings.json"

    def read(self):
        try:
            data = json.loads(self.path.read_text(encoding="ascii"))
            return {name: value for name, value in data.items()
                    if re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name) and type(value) is int} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def get(self, name, default=0):
        return self.read().get(name, default)

    def put(self, name, value):
        data = dict(self.read(), **{name: int(value)})
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            staged = self.path.with_suffix(".tmp")
            descriptor = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w", encoding="ascii") as handle:
                json.dump(data, handle)
            os.replace(staged, self.path)
        except OSError:
            pass
