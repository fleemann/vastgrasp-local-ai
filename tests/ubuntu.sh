#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
context=$(mktemp -d)
trap 'rm -rf -- "$context"' EXIT
"$root/packaging/linux/build-deb.sh" "$context/client.deb"
cp "$root/tests/ubuntu.Dockerfile" "$context/Dockerfile"
cp "$root/tests/test_installed.py" "$root/tests/test_compute.py" "$root/tests/test_desktop.py" "$context/"
docker build -t vastgrasp-device:ubuntu-test "$context"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:size=64m vastgrasp-device:ubuntu-test
