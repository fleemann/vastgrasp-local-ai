#!/bin/sh
# Requires Apple's Developer ID Installer and a notarytool Keychain profile.
set -eu
export LC_ALL=C
: "${TEAM_ID:?Apple developer team ID required}"
: "${INSTALLER_IDENTITY:?Developer ID Installer identity required}"
: "${NOTARY_PROFILE:?notarytool Keychain profile required}"
case "$TEAM_ID" in *[!A-Z0-9]*|'') exit 2;; esac
test "${#TEAM_ID}" -eq 10
case "$INSTALLER_IDENTITY" in "Developer ID Installer: "*" ($TEAM_ID)") ;; *) echo "Unexpected installer identity" >&2; exit 2;; esac
out=${1:?output directory required}
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/payload/Client"
install -m644 "$root/packaging/device.py" "$root/setup.py" "$root/draft_device.py" "$tmp/payload/Client/"
install -m755 "$root/packaging/macos/VastGrasp.command" "$tmp/payload/VastGrasp Lokale KI.command"
pkg="$tmp/VastGrasp.pkg"
/usr/bin/pkgbuild --root "$tmp/payload" --install-location "/Applications/VastGrasp" --ownership recommended --identifier com.vastgrasp.localai --version 1.0.0 --sign "$INSTALLER_IDENTITY" --timestamp "$pkg"
/usr/sbin/pkgutil --check-signature "$pkg" > "$tmp/signature"
grep -F "1. $INSTALLER_IDENTITY" "$tmp/signature" >/dev/null
/usr/bin/xcrun notarytool submit "$pkg" --keychain-profile "$NOTARY_PROFILE" --wait --output-format json > "$tmp/notary.json"
test "$(/usr/bin/plutil -extract status raw -o - "$tmp/notary.json")" = Accepted
/usr/bin/xcrun stapler staple "$pkg"
/usr/bin/xcrun stapler validate "$pkg"
/usr/sbin/spctl --assess --type install --verbose=2 "$pkg"
/usr/sbin/pkgutil --check-signature "$pkg"
mkdir -p "$out"
cp "$pkg" "$out/VastGrasp.pkg"
