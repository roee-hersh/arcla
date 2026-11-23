#!/usr/bin/env bash
# Lay Arcla over the unpacked Firefox source: new files, branding, then patches.
# Safe to run again after editing the layer, including after changing or removing a patch:
# patches are always applied to pristine copies of the files they touch, kept in $ORIG.
. "$(dirname "$0")/env.sh"
[ -f "$SRC/.arcla-unpacked" ] || { echo "No complete source at $SRC; run fetch.sh first" >&2; exit 1; }

cp -a "$LAYER/src/." "$SRC/"

# Branding: start from Firefox's trademark-free "unofficial" set (installer bitmaps and
# other images Arcla does not draw yet), then put Arcla's names, icons and prefs on top.
rm -rf "$SRC/browser/branding/arcla"
cp -a "$SRC/browser/branding/unofficial" "$SRC/browser/branding/arcla"
cp -a "$LAYER/branding/arcla/." "$SRC/browser/branding/arcla/"

ORIG="$ARCLA_WORK/orig-$FIREFOX_VERSION"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
shopt -s nullglob
patches=("$LAYER"/patches/*.patch)
touched="$(cat /dev/null "${patches[@]}" | sed -n 's|^+++ b/||p' | sort -u)"

# Keep the first, unpatched version of every file a patch touches.
for f in $touched; do
  if [ ! -f "$ORIG/$f" ]; then
    mkdir -p "$(dirname "$ORIG/$f")"
    cp -p "$SRC/$f" "$ORIG/$f"
  fi
  mkdir -p "$(dirname "$STAGE/$f")"
  cp "$ORIG/$f" "$STAGE/$f"
done

for p in "${patches[@]}"; do
  if ! patch -d "$STAGE" -p1 -s -N < "$p"; then
    echo "patch does not apply to Firefox $FIREFOX_VERSION: $(basename "$p")" >&2
    echo "nothing in $SRC was changed by the patches" >&2
    exit 1
  fi
  echo "applied: $(basename "$p")"
done

# Copy results in, leaving unchanged files alone so the build does not redo their work.
for f in $touched; do
  cmp -s "$STAGE/$f" "$SRC/$f" || cp "$STAGE/$f" "$SRC/$f"
done
# A file no patch touches any more goes back to Firefox's version.
if [ -d "$ORIG" ]; then
  (cd "$ORIG" && find . -type f | sed 's|^\./||') | while read -r f; do
    if ! grep -qxF "$f" <<< "$touched"; then
      cmp -s "$ORIG/$f" "$SRC/$f" || cp "$ORIG/$f" "$SRC/$f"
      rm -f "$ORIG/$f"
    fi
  done
fi
