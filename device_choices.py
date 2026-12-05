"""Resources the owner lets this computer use. Switched in the device window."""
from compute_profiles import FLUX, LTX, TEXT, TEXT2

CPU, GPU, OLLAMA, COMFY = NAMES = ("cpu", "gpu", "ollama", "comfy")
# Every other profile is CPU work.
NEEDS = {TEXT: (GPU, OLLAMA), TEXT2: (GPU, OLLAMA), FLUX: (GPU, COMFY), LTX: (GPU, COMFY)}
SETTING = {name: "Allow" + name.capitalize() for name in NAMES}


class Choices:
    """Everything is allowed until the owner switches it off. With a settings store the choice survives a restart."""
    def __init__(self, settings=None):
        self.settings = settings
        self.on = {name: bool(settings.get(SETTING[name], 1)) if settings else True for name in NAMES}

    def set(self, name, enabled):
        self.on[name] = bool(enabled)
        if self.settings:
            self.settings.put(SETTING[name], self.on[name])

    def allows(self, profile):
        return all(self.on[name] for name in NEEDS.get(profile, (CPU,)))

    def filter(self, profiles):
        return [profile for profile in profiles if self.allows(profile)]
