#!/bin/sh
# Rebuilds chapterize/speech/native/<platform>/libtinyasr from the pinned upstream commit.
# Needs cargo (https://rustup.rs). Only required on platforms without a bundled library.
set -eu
COMMIT=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OS=$(uname -s | tr '[:upper:]' '[:lower:]')
case "$OS" in darwin) EXT=dylib ;; *) EXT=so ;; esac
OUT="$ROOT/chapterize/speech/native/$OS-$(uname -m)"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

curl -sfL "https://github.com/dkaraush/tinyasr/archive/$COMMIT.tar.gz" -o "$TMP/src.tar.gz"
tar xzf "$TMP/src.tar.gz" -C "$TMP"
cd "$TMP/tinyasr-$COMMIT"
cargo rustc --release --features c-api --crate-type cdylib
strip -x "target/release/libtinyasr.$EXT"
mkdir -p "$OUT"
cp "target/release/libtinyasr.$EXT" "$OUT/"
echo "Built $OUT/libtinyasr.$EXT"
