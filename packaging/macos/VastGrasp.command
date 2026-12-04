#!/bin/sh
set -eu
cd "$(dirname "$0")"
for python in /usr/local/bin/python3 /opt/homebrew/bin/python3; do
    if [ -x "$python" ]; then exec "$python" -I Client/device.py "$@"; fi
done
if /usr/bin/xcode-select -p >/dev/null 2>&1 && [ -x /usr/bin/python3 ]; then
    exec /usr/bin/python3 -I Client/device.py "$@"
fi
echo 'Installiere Python 3 von https://www.python.org/downloads/macos/ und öffne VastGrasp erneut.'
read -r answer || true
