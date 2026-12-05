#!/bin/sh
set -eu
exec "$(dirname "$0")/VastGrasp.app/Contents/MacOS/VastGrasp" "$@"
