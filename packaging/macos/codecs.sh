#!/bin/sh
# Build from the two pinned source archives beside this script; nothing installs on the build host.
set -eu
src=$(cd "$(dirname "$0")" && pwd)
out=$1
mkdir -p "$out"
out=$(cd "$out" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/x264" "$tmp/ffmpeg"
tar -xf "$src/x264-31e19f92.tar.gz" -C "$tmp/x264" --strip-components=1
tar -xf "$src/ffmpeg-8.1.4.tar.xz" -C "$tmp/ffmpeg" --strip-components=1
cd "$tmp/x264"
./configure --prefix="$tmp/prefix" --disable-cli --enable-static --enable-pic --bit-depth=8 --chroma-format=420
make -j4
make install
cd "$tmp/ffmpeg"
export PKG_CONFIG_LIBDIR="$tmp/prefix/lib/pkgconfig" PKG_CONFIG_PATH=
./configure --disable-everything --disable-autodetect --disable-network --disable-doc --disable-debug \
    --disable-programs --enable-ffmpeg --enable-gpl --enable-libx264 --enable-zlib --pkg-config-flags=--static \
    --enable-protocol=file,pipe --enable-demuxer=image2pipe,mov --enable-parser=png,h264 \
    --enable-decoder=png,h264 --enable-encoder=libx264,rawvideo --enable-muxer=mp4,rawvideo,null \
    --enable-filter=scale,crop,zoompan,setsar,tpad,format
make -j4 ffmpeg
install -m755 ffmpeg "$out/ffmpeg"
