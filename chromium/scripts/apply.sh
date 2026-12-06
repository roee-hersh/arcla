#!/bin/sh
# Puts Arcla into a fresh Chromium tree at the pinned release: copies chromium/src/ in and applies
# chromium/patches/arcla.patch.  sh chromium/scripts/apply.sh [C:/cr/chromium/src]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
tree=${1:-/c/cr/chromium/src}
cp -r "$here/src/." "$tree/"
cd "$tree"
git apply --whitespace=nowarn "$here/patches/arcla.patch"
echo applied
