#!/bin/sh
# Build using an unlocked release signing key. The output repository can be
# retained between releases so existing clients can update.
set -eu
: "${SIGNING_FINGERPRINT:?release fingerprint required}"
: "${GNUPGHOME:?release keyring required}"
output=$(realpath -m "${1:?output directory required}")
sources=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$(cd "$sources/../.." && pwd)
trusted=$(gpg --batch --with-colons --show-keys "$sources/release-key.asc" | awk -F: '$1=="fpr" {print $10; exit}')
if [ -z "$trusted" ] || [ "$SIGNING_FINGERPRINT" != "$trusted" ]; then
    echo 'Der Signierschlüssel stimmt nicht mit dem veröffentlichten Linux-Schlüssel überein.' >&2
    exit 1
fi
app=com.vastgrasp.LocalAI
runtime=org.gnome.Platform/x86_64/50
mkdir -p "$output"
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
mkdir -p "$build/files/lib/vastgrasp" "$build/files/bin"
cat > "$build/metadata" <<EOF
[Application]
name=$app
runtime=$runtime
sdk=org.gnome.Sdk/x86_64/50
EOF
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
flatpak build-export --no-update-summary --gpg-sign="$SIGNING_FINGERPRINT" --gpg-homedir="$GNUPGHOME" "$output/repo" "$build" stable
flatpak build-update-repo --title="VastGrasp Lokale KI" --default-branch=stable --gpg-sign="$SIGNING_FINGERPRINT" --gpg-homedir="$GNUPGHOME" "$output/repo"
pub=$(gpg --batch --homedir "$GNUPGHOME" --export "$SIGNING_FINGERPRINT" | base64 -w0)
test -n "$pub"
cat > "$output/VastGrasp.flatpakref" <<EOF
[Flatpak Ref]
Name=$app
Branch=stable
Title=VastGrasp Lokale KI
Url=https://raw.githubusercontent.com/fleemann/vastgrasp-local-ai/flatpak-stable/repo/
SuggestRemoteName=vastgrasp
IsRuntime=false
GPGKey=$pub
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
EOF
