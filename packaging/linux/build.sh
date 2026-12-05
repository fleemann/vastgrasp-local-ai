#!/bin/sh
# Build using an unlocked release signing key. The output repository can be
# retained between releases so existing clients can update.
set -eu
: "${SIGNING_FINGERPRINT:?release fingerprint required}"
: "${GNUPGHOME:?release keyring required}"
output=$(realpath -m "${1:?output directory required}")
sources=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
branch=${2:-stable}
case "$branch" in
    stable) remote=vastgrasp; url=https://raw.githubusercontent.com/fleemann/vastgrasp-local-ai/flatpak-stable/repo/ ;;
    candidate)
        remote=vastgrasp-candidate
        # A candidate ref must resolve to this local repository only.
        url=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).as_uri())' "$output/repo")
        test ! -e "$output/repo" || { echo 'Candidate repository must be new.' >&2; exit 1; } ;;
    *) exit 2 ;;
esac
trusted=$(gpg --batch --with-colons --show-keys "$sources/release-key.asc" | awk -F: '$1=="fpr" {print $10; exit}')
if [ -z "$trusted" ] || [ "$SIGNING_FINGERPRINT" != "$trusted" ]; then
    echo 'Der Signierschlüssel stimmt nicht mit dem veröffentlichten Linux-Schlüssel überein.' >&2
    exit 1
fi
app=com.vastgrasp.LocalAI
mkdir -p "$output"
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
"$sources/stage-flatpak.sh" "$build"
flatpak build-export --no-update-summary --gpg-sign="$SIGNING_FINGERPRINT" --gpg-homedir="$GNUPGHOME" "$output/repo" "$build" "$branch"
flatpak build-update-repo --title="VastGrasp Lokale KI" --default-branch="$branch" --gpg-sign="$SIGNING_FINGERPRINT" --gpg-homedir="$GNUPGHOME" "$output/repo"
pub=$(gpg --batch --homedir "$GNUPGHOME" --export "$SIGNING_FINGERPRINT" | base64 -w0)
test -n "$pub"
cat > "$output/VastGrasp.flatpakref" <<EOF
[Flatpak Ref]
Name=$app
Branch=$branch
Title=VastGrasp Lokale KI
Url=$url
SuggestRemoteName=$remote
IsRuntime=false
GPGKey=$pub
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
EOF
