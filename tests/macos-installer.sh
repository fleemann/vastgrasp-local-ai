#!/bin/sh
set -eu
command -v ffprobe >/dev/null || brew install ffmpeg
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
packaging/macos/build-qa.sh "$work"
packaging/macos/test-qa.sh "$work" --install
res="/Applications/VastGrasp QA/VastGrasp.app/Contents/Resources"
python3 tests/native_acceptance.py --python "$res/python/bin/python3" --entry "$res/Client/device.py"
"$res/python/bin/python3" -I tests/native_pairing.py "$res/Client"
"$res/python/bin/python3" -I tests/native_history.py "$res/Client/device.py"
