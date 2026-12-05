#!/bin/sh
set -eu
exec python3 -B "$(dirname "$0")/package.py" qa "${1:?private QA output directory required}"
