#!/usr/bin/env bash
# Lay Arcla over the unpacked Firefox source: new files, branding, then patches.
# Safe to run again after editing the layer, including after changing or removing a patch:
# patches are always applied to pristine copies of the files they touch, kept in $ORIG.
. "$(dirname "$0")/env.sh"
[ -f "$SRC/.arcla-unpacked" ] || { echo "No complete source at $SRC; run fetch.sh first" >&2; exit 1; }

cp -a "$LAYER/src/." "$SRC/"

# uBlock Origin (fetch.sh downloads it): browser/components/arcla/distribution/moz.build puts it in the
# app's distribution/extensions/, from where Firefox installs it into each new profile, and patch 0006
# packages it (docs/firefox-design.md, "Ad blocker").
# Copied first, then the copy is checked, so what the build uses is what was checked.
ublock_in_tree="$SRC/browser/components/arcla/distribution/$UBLOCK_ID.xpi"
cmp -s "$UBLOCK_XPI" "$ublock_in_tree" 2>/dev/null || cp "$UBLOCK_XPI" "$ublock_in_tree"
echo "$UBLOCK_SHA256  $ublock_in_tree" | sha256sum -c --status ||
  { echo "No uBlock Origin $UBLOCK_VERSION with the pinned SHA-256 at $UBLOCK_XPI; run fetch.sh" >&2; rm -f "$ublock_in_tree"; exit 1; }

# Branding: start from Firefox's trademark-free "unofficial" set (installer bitmaps and
# other images Arcla does not draw yet), then put Arcla's names, icons and prefs on top.
rm -rf "$SRC/browser/branding/arcla"
cp -a "$SRC/browser/branding/unofficial" "$SRC/browser/branding/arcla"
cp -a "$LAYER/branding/arcla/." "$SRC/browser/branding/arcla/"

# Arcla's own version (firefox/VERSION) is what people are shown: the About window and the update
# card read the pref, the entry in Windows' list of installed apps uses ArclaVersion (patch 0005), and
# the Windows installer's title is written below. The app's version stays Firefox's: websites,
# add-ons and the updater depend on it.
ARCLA_VERSION="$(tr -d '[:space:]' < "$LAYER/VERSION")"
[[ "$ARCLA_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "firefox/VERSION is not x.y.z: $ARCLA_VERSION" >&2; exit 1; }
printf '\npref("arcla.version", "%s", locked);\n' "$ARCLA_VERSION" >> "$SRC/browser/branding/arcla/pref/firefox-branding.js"
printf '\n!define ArclaVersion "%s"\n' "$ARCLA_VERSION" >> "$SRC/browser/branding/arcla/branding.nsi"
# The name the installer's unpacker uses in its own messages (Firefox's file says "Mozilla Firefox").
printf ';!@Install@!UTF-8!\nTitle="Arcla %s"\nRunProgram="setup.exe"\n;!@InstallEnd@!' "$ARCLA_VERSION" > "$SRC/browser/installer/windows/app.tag"
# The installer's window title, "Arcla <version> Setup". It is this string and not a Caption line in
# installer.nsi: the build turns it into LangString ^SetupCaption, which wins over Caption.
captions="$SRC/browser/locales/en-US/installer/override.properties"
grep -q '^SetupCaption=' "$captions" || { echo "no SetupCaption in $captions; the installer's title would not name Arcla's version" >&2; exit 1; }
sed -i "s|^SetupCaption=.*|SetupCaption=\$BrandFullName $ARCLA_VERSION Setup|" "$captions"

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

# Update signing: the updater takes an update file only when it is signed by the key behind one of
# these two certificates. ARCLA_UPDATE_CERTS points a test build at a throwaway pair. Without
# certificates Mozilla's stay in place, and no Arcla update file will ever pass the check.
certs="${ARCLA_UPDATE_CERTS:-$LAYER/update/certs}"
updater="$SRC/toolkit/mozapps/update/updater"
CERT_ORIG="$ARCLA_WORK/orig-certs-$FIREFOX_VERSION"
if [ ! -f "$CERT_ORIG/release_secondary.der" ]; then
  # Mozilla's own, from the source release: the tree may hold a certificate of an earlier run.
  rm -rf "$CERT_ORIG" "$CERT_ORIG.tmp"
  mkdir -p "$CERT_ORIG.tmp"
  tar -xJf "$ARCLA_WORK/dl/firefox-$FIREFOX_VERSION.source.tar.xz" -C "$CERT_ORIG.tmp" --strip-components=5 \
    "firefox-$FIREFOX_VERSION/toolkit/mozapps/update/updater/release_primary.der" \
    "firefox-$FIREFOX_VERSION/toolkit/mozapps/update/updater/release_secondary.der"
  mv "$CERT_ORIG.tmp" "$CERT_ORIG"
fi
for which in primary secondary; do
  cert="$certs/$which.der"
  if [ ! -f "$cert" ]; then
    echo "warning: no $cert; this build will refuse every update (docs/updates.md)" >&2
    cert="$CERT_ORIG/release_$which.der"
  fi
  cmp -s "$cert" "$updater/release_$which.der" || cp "$cert" "$updater/release_$which.der"
done
