#!/bin/sh
# Puts Arcla into a fresh Chromium tree at the pinned release: copies chromium/src/ in, applies
# chromium/patches/arcla.patch and puts in Arcla's name and icons (brand.py).  sh chromium/scripts/apply.sh [C:/cr/chromium/src]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
tree=${1:-/c/cr/chromium/src}
cp -r "$here/src/." "$tree/"
cd "$tree"
git apply --whitespace=nowarn "$here/patches/arcla.patch"
py -3 "$here/scripts/brand.py" "$tree"
echo applied
