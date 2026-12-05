"""Test a locally installed Windows or macOS package via its actual Python entry point."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import unittest

from test_installed import InstalledClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--ffprobe", default="ffprobe")
    options = parser.parse_args()
    client = [str(options.python.resolve(strict=True)), "-I", str(options.entry.resolve(strict=True))]
    inventory = json.loads(subprocess.check_output([*client, "--check"], timeout=40))
    if "cpu_scene_v1" not in inventory["profiles"]:
        raise RuntimeError("Installed software encoder did not pass its probe.")

    # Run only the OS-independent acceptance case against the installed client.
    class NativeCase(unittest.TestCase):
        test_cpu_only = InstalledClient.test_cpu_only_worker_and_model_download_guard
    NativeCase.client = client
    NativeCase.ffprobe = options.ffprobe
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NativeCase))
    return not result.wasSuccessful()


if __name__ == "__main__":
    sys.exit(main())
