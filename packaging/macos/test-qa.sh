#!/bin/sh
# Inspect and run the contents of the unsigned test installer. Optional real install on disposable CI.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
pkg=$(cd "${1:?private QA output directory required}" && pwd)/VastGrasp-QA-$(uname -m).pkg
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
/usr/sbin/pkgutil --expand-full "$pkg" "$tmp/pkg"
python3 - "$tmp/pkg/PackageInfo" <<'PY'
import sys
from xml.etree.ElementTree import parse
info = parse(sys.argv[1]).getroot()
if info.get("identifier") != "com.vastgrasp.localai.qa" or info.get("install-location") != "/Applications/VastGrasp QA":
    sys.exit("Unexpected QA package identity or destination")
PY
dir="$tmp/pkg/Payload"
case "${2:-}" in
  --install)
    dir="/Applications/VastGrasp QA"
    test ! -e "$dir"
    sudo -n /usr/sbin/installer -pkg "$pkg" -target /
    ;;
  '') ;;
  *) exit 2 ;;
esac
app="$dir/VastGrasp.app"
res="$app/Contents/Resources"
/usr/bin/codesign --verify --deep --strict "$app"
"$app/Contents/MacOS/VastGrasp" --help
"$dir/VastGrasp Lokale KI.command" --help
SSL_CERT_FILE="$res/cacert.pem" "$res/python/bin/python3" -I -B "$root/tests/test_macos_cpu.py" --installed "$res/Client"
