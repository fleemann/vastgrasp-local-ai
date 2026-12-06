#!/bin/sh
# Local install/test package. No release key or external repository required.
set -eu
umask 022
out=$(realpath -m "${1:?output .deb required}")
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
pkg=$(mktemp -d)
trap 'rm -rf -- "$pkg"' EXIT
app=com.vastgrasp.LocalAI
python3 "$root/packaging/payload.py" "$pkg/usr/lib/vastgrasp"
mkdir -p "$pkg/DEBIAN" "$pkg/usr/bin"
cat > "$pkg/DEBIAN/control" <<'EOF'
Package: vastgrasp-local-ai
Version: 1.12.0
Architecture: all
Maintainer: VastGrasp
Depends: ffmpeg, python3 (>= 3.8), ca-certificates, python3-gi, gir1.2-gtk-4.0, gir1.2-webkit-6.0, xdg-utils
Description: VastGrasp paired local compute device and desktop launcher
EOF
cat > "$pkg/usr/bin/vastgrasp" <<'EOF'
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/vastgrasp/device.py "$@"
EOF
chmod 755 "$pkg/usr/bin/vastgrasp" "$pkg"
install -Dm644 "$root/packaging/linux/$app.desktop" "$pkg/usr/share/applications/$app.desktop"
install -Dm644 "$root/packaging/linux/$app.png" "$pkg/usr/share/icons/hicolor/256x256/apps/$app.png"
install -Dm644 "$root/packaging/linux/$app.metainfo.xml" "$pkg/usr/share/metainfo/$app.metainfo.xml"
dpkg-deb --root-owner-group --build "$pkg" "$out"
