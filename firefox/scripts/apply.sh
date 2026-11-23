#!/usr/bin/env bash
# Lay Arcla over the unpacked Firefox source: new files, branding, then patches.
# Safe to run again after editing the layer.
. "$(dirname "$0")/env.sh"
[ -d "$SRC" ] || { echo "No source at $SRC; run fetch.sh first" >&2; exit 1; }

cp -a "$LAYER/src/." "$SRC/"
rm -rf "$SRC/browser/branding/arcla"
cp -a "$LAYER/branding/arcla" "$SRC/browser/branding/arcla"

shopt -s nullglob
for p in "$LAYER"/patches/*.patch; do
  if patch -d "$SRC" -p1 -R -s -f --dry-run < "$p" >/dev/null 2>&1; then
    echo "already applied: $(basename "$p")"
  else
    patch -d "$SRC" -p1 -N < "$p"
    echo "applied: $(basename "$p")"
  fi
done
