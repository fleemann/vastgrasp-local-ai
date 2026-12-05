#!/bin/sh
set -eu
export LC_ALL=C
exec python3 -B "$(dirname "$0")/package.py" release "${1:?signed release output directory required}"
