"""What the owner lets this computer use. Switched in the device window, never by the platform."""
import re

from compute_profiles import FLUX, LTX, TEXT, TEXT2

CPU, GPU, OLLAMA, COMFY = NAMES = ("cpu", "gpu", "ollama", "comfy")
# Every other profile is CPU work.
NEEDS = {TEXT: (GPU, OLLAMA), TEXT2: (GPU, OLLAMA), FLUX: (GPU, COMFY), LTX: (GPU, COMFY)}
SETTING = {name: "Allow" + name.capitalize() for name in NAMES}
ITEM = "Item_"
KEY = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")  # Catalog entry or model digest


class Choices:
    """Resources and catalog entries. With a settings store the choice survives a restart."""
    def __init__(self, settings=None, cpu_text=False):
        self.settings = settings
        self.cpu_text = cpu_text  # No card for text models: the processor runs them, once the owner switches it on.
        self.on = {name: bool(settings.get(SETTING[name], 1)) if settings else True for name in NAMES}
        self.items = {}

    def set(self, name, enabled):
        self.on[name] = bool(enabled)
        if self.settings:
            self.settings.put(SETTING[name], self.on[name])

    def decided(self, key):
        """Whether the owner has ever switched this entry."""
        return key in self.items or bool(self.settings) and self.settings.get(ITEM + key, 2) != 2

    def item(self, key, default=True):
        if key not in self.items and self.settings:
            stored = self.settings.get(ITEM + key, 2)
            if stored != 2:
                self.items[key] = bool(stored)
        return self.items.get(key, default)

    def set_item(self, key, enabled):
        if not KEY.fullmatch(key):
            raise ValueError(key)
        self.items[key] = bool(enabled)
        if self.settings:
            self.settings.put(ITEM + key, self.items[key])

    def allows(self, profile):
        from device_catalog import BY_PROFILE
        entry = BY_PROFILE.get(profile)
        if self.cpu_text and profile in (TEXT, TEXT2):
            return profile == TEXT and self.on[CPU] and self.on[OLLAMA] and self.item(entry.id, False)
        return all(self.on[name] for name in NEEDS.get(profile, (CPU,))) and (entry is None or self.item(entry.id))

    def filter(self, profiles):
        return [profile for profile in profiles if self.allows(profile)]
