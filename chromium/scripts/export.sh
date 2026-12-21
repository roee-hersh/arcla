#!/bin/sh
# Saves the work in the Chromium tree into this repository: files Arcla added go to chromium/src/
# under their path in the tree, and changes to Chromium's own files become chromium/patches/arcla.patch.
# Run it from anywhere:  sh chromium/scripts/export.sh [tree]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
case "$(uname -s)" in
  Darwin) default=$HOME/cr/chromium/src; py=python3 ;;
  *) default=/c/cr/chromium/src; py="py -3" ;;
esac
tree=${1:-$default}
cd "$tree"
rm -rf "$here/src" && mkdir -p "$here/src" "$here/patches"
# New files: untracked, not ignored.
git ls-files --others --exclude-standard | while read -r f; do
  mkdir -p "$here/src/$(dirname "$f")"
  cp "$f" "$here/src/$f"
done
# Changes to Chromium's files, against the pinned release. Not the files brand.py writes: those
# are made by rule (the name) or copied from firefox/branding/arcla (the icons).
set -- .
for f in $($py "$here/scripts/brand.py" --list | tr -d '\r'); do
  set -- "$@" ":(exclude)$f"
done
git diff --no-color --no-ext-diff HEAD -- "$@" > "$here/patches/arcla.patch"
echo "new files: $(git ls-files --others --exclude-standard | wc -l), patched files: $(git diff --name-only HEAD -- "$@" | wc -l)"
