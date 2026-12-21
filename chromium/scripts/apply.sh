#!/bin/sh
# Puts Arcla into a fresh Chromium tree at the pinned release: copies chromium/src/ in, applies
# chromium/patches/arcla.patch and puts in Arcla's name and icons (brand.py).  sh chromium/scripts/apply.sh [tree]
# The tree is C:/cr/chromium/src on Windows, ~/cr/chromium/src on a Mac, unless named.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
case "$(uname -s)" in
  Darwin) default=$HOME/cr/chromium/src; py=python3 ;;
  *) default=/c/cr/chromium/src; py="py -3" ;;
esac
tree=${1:-$default}
cp -r "$here/src/." "$tree/"
cd "$tree"
git apply --whitespace=nowarn "$here/patches/arcla.patch"
$py "$here/scripts/brand.py" "$tree"
echo applied
