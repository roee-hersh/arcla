#!/bin/sh
# The Mac's ublock.ps1: downloads the pinned uBlock Origin Lite package (chromium/ublock.conf) into
# <root>/ublock if it is not there and checks its SHA-256; with a second argument puts it in
# <out>/arcla/ as ublock.crx and ublock.json.
#   sh chromium/scripts/ublock.sh [root] [out]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
root=${1:-$HOME/cr}
out=${2:-}
conf() { sed -n "s/^$1=//p" "$here/ublock.conf" | tr -d '\r'; }
id=$(conf UBLOCK_ID); version=$(conf UBLOCK_VERSION); want=$(conf UBLOCK_SHA256); url=$(conf UBLOCK_URL)
crx="$root/ublock/ublock-$version.crx"
check() {
  got=$(shasum -a 256 "$1" | cut -d' ' -f1)
  [ "$got" = "$want" ] || { echo "uBlock Origin Lite: $1 has SHA-256 $got, not the pinned $want" >&2; exit 1; }
}
mkdir -p "$root/ublock"
if [ ! -f "$crx" ]; then
  curl -fsSL "$url" -o "$crx.part"
  mv "$crx.part" "$crx"
fi
check "$crx"
if [ -n "$out" ]; then
  mkdir -p "$out/arcla"
  cp "$crx" "$out/arcla/ublock.crx"
  printf '{"id": "%s", "version": "%s", "crx": "ublock.crx"}\n' "$id" "$version" > "$out/arcla/ublock.json"
  check "$out/arcla/ublock.crx"
fi
