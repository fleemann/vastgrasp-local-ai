#!/bin/sh
set -eu
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
    exec python3 setup.py "$@"
fi
if [ "$#" -gt 0 ]; then
    echo 'Für die gewählten Optionen wird Python 3 benötigt.' >&2
    exit 2
fi
exec docker compose up --detach --build --wait
