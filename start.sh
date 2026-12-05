#!/bin/sh
set -eu
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
    exec python3 setup.py "$@"
fi
echo 'Der Gerätecheck braucht Python 3. Alternativ den nativen VastGrasp-Installer verwenden.' >&2
exit 2
