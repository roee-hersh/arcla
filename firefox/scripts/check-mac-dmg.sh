#!/usr/bin/env bash
# check-mac-dmg.sh DMG [APP]: check the signature of the app inside a macOS .dmg, on Linux.
#
# Unpacks the .dmg with the tools Firefox's build made it with (in $MOZBUILD_STATE_PATH/dmg after
# package.sh macos-cross) and runs "macsign.py verify --adhoc-hardened" on Arcla.app: every Mach-O
# signed, each bundle sealed, ad-hoc with the hardened runtime and Firefox's entitlements. With
# APP (the app the update file is made from) it also checks that the .dmg holds that app file for
# file, so the update and the download install the same thing.
# It fails when anything is off. What it cannot tell is whether macOS opens the app.
. "$(dirname "$0")/env.sh"
[ $# -ge 1 ] && [ -f "$1" ] || { sed -n '2,9s/^# \{0,1\}//p' "$0" >&2; exit 2; }
dmg="$1"; same="${2:-}"
tools="$MOZBUILD_STATE_PATH/dmg"
[ -x "$tools/dmg" ] && [ -x "$tools/hfsplus" ] || { echo "no dmg and hfsplus in $tools: run package.sh macos-cross first" >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
"$tools/dmg" extract "$dmg" "$work/image.hfs" > /dev/null
mkdir "$work/files"
(cd "$work/files" && "$tools/hfsplus" "$work/image.hfs" extractall / . > /dev/null)
app="$work/files/Arcla.app"
[ -d "$app" ] || { echo "no Arcla.app in $dmg" >&2; exit 1; }
python3 "$LAYER/scripts/macsign.py" verify "$app" --adhoc-hardened --firefox "$SRC"
if [ -n "$same" ]; then
  [ -d "$same" ] || { echo "no $same" >&2; exit 1; }
  diff -r --no-dereference "$app" "$same" || { echo "the app in $dmg is not $same" >&2; exit 1; }
  echo "the app in $dmg is $same file for file"
fi
