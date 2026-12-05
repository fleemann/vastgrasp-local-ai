#!/bin/sh
set -eu
build=$(realpath "${1:?empty build directory required}")
sources=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$(cd "$sources/../.." && pwd)
app=com.vastgrasp.LocalAI
runtime=org.gnome.Platform/x86_64/50
mkdir -p "$build/files/lib/vastgrasp" "$build/files/bin"
cat > "$build/metadata" <<EOF
[Application]
name=$app
runtime=$runtime
sdk=org.gnome.Sdk/x86_64/50
EOF
# GNOME ships ffmpeg, but its base libavcodec omits the software H.264 encoder.
# Stage the same ABI from GNOME 50's published codecs extension; users may skip related refs.
codecs=$(flatpak info --show-location org.freedesktop.Platform.codecs-extra/x86_64/25.08-extra)/files
mkdir -p "$build/files/lib/vastgrasp-codecs"
for lib in libavcodec.so.61 libx264.so.165 libx265.so.216; do
    install -m644 "$codecs/lib/$lib" "$build/files/lib/vastgrasp-codecs/$lib"
done
mkdir -p "$build/files/share/licenses/vastgrasp-codecs"
for component in ffmpeg libx264 libx265; do
    cp -R "$codecs/share/licenses/freedesktop-sdk/$component" "$build/files/share/licenses/vastgrasp-codecs/"
done
python3 "$root/packaging/payload.py" "$build/files/lib/vastgrasp"
cat > "$build/files/bin/vastgrasp" <<'EOF'
#!/bin/sh
exec /usr/bin/python3 -I /app/lib/vastgrasp/device.py "$@"
EOF
chmod 755 "$build/files/bin/vastgrasp"
install -Dm644 "$sources/$app.desktop" "$build/files/share/applications/$app.desktop"
install -Dm644 "$sources/$app.png" "$build/files/share/icons/hicolor/256x256/apps/$app.png"
install -Dm644 "$sources/$app.metainfo.xml" "$build/files/share/metainfo/$app.metainfo.xml"
appstreamcli compose --no-net --prefix=/files --origin="$app" --components="$app" --data-dir="$build/files/share/app-info/xmls" --icons-dir="$build/files/share/app-info/icons/flatpak" "$build"
flatpak build-finish --command=vastgrasp --share=network --socket=wayland --socket=fallback-x11 --share=ipc --device=dri --filesystem=/sys/fs/cgroup:ro "$build"
# Exercise the actual encoder in the finished application before signing/export.
flatpak build --runtime --unshare=network "$build" python3 -I -c \
    'import sys; sys.path.insert(0, "/app/lib/vastgrasp"); import cpu_scene; sys.exit(0 if cpu_scene.available() else 1)'
