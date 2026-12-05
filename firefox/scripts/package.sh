#!/usr/bin/env bash
# package.sh [mozconfig-name]: produce the distributable archive in the object directory's dist/.
#
# A macOS app is also signed: ad-hoc, with no certificate (macsign.py; docs/updates.md). Firefox's
# packaging leaves dist/arcla/Arcla.app with only the signatures the linker adds, which macOS
# reports as a damaged app once the .dmg has been downloaded. So the app is signed where it lies,
# and the .dmg is made again from it.
. "$(dirname "$0")/env.sh"
name="${1:-linux}"
export MOZCONFIG="$LAYER/mozconfigs/$name"
cd "$SRC"
./mach package
obj="$ARCLA_WORK/obj-$name"
app="$obj/dist/arcla/Arcla.app"
# uBlock Origin must be in the package as it was downloaded, signature and all (docs/firefox-design.md,
# "Ad blocker"): Firefox installs it into each new profile only from there.
packaged="$obj/dist/arcla/distribution/extensions/$UBLOCK_ID.xpi"
[ -d "$app" ] && packaged="$app/Contents/Resources/distribution/extensions/$UBLOCK_ID.xpi"
echo "$UBLOCK_SHA256  $packaged" | sha256sum -c ||
  { echo "the package has no uBlock Origin $UBLOCK_VERSION at $packaged" >&2; exit 1; }
if [ -d "$app" ]; then
  rcodesign="$(bash "$LAYER/scripts/get-rcodesign.sh")"
  python3 "$LAYER/scripts/macsign.py" sign "$app" --firefox "$SRC" --rcodesign "$rcodesign"
  # Firefox's own step that makes the .dmg from dist/arcla. "-o prepare-package" keeps make from
  # laying the app out again first, which would put the unsigned files back.
  rm -f "$obj"/dist/arcla-*.mac.dmg
  make -C "$obj/browser/installer" -o prepare-package make-package-internal
  for dmg in "$obj"/dist/arcla-*.mac.dmg; do
    bash "$LAYER/scripts/check-mac-dmg.sh" "$dmg"
  done
fi
ls -la "$obj/dist/" | grep -Ei '\.(tar\.(xz|bz2|gz)|zip|dmg|exe)$' || true
