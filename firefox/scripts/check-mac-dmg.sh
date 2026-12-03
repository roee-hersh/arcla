#!/usr/bin/env bash
# check-mac-dmg.sh DMG [UPDATE-XML]: check the signature of the app inside a macOS .dmg, on Linux.
#
# Unpacks the .dmg with the tools Firefox's build made it with (in $MOZBUILD_STATE_PATH/dmg after
# package.sh macos-cross) and runs "macsign.py verify --adhoc-hardened" on Arcla.app: every Mach-O
# signed, each bundle sealed, ad-hoc with the hardened runtime and Firefox's entitlements. With
# UPDATE-XML (update-mac.xml from make-update.sh) it also checks that the file names this build.
# It fails when anything is off. What it cannot tell is whether macOS opens the app.
. "$(dirname "$0")/env.sh"
[ $# -ge 1 ] && [ -f "$1" ] || { sed -n '2,8s/^# \{0,1\}//p' "$0" >&2; exit 2; }
dmg="$1"; xml="${2:-}"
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
if [ -n "$xml" ]; then
  build_id="$(sed -n '/^\[App\]/,/^\[/s/^BuildID=//p' "$app/Contents/Resources/application.ini" | tr -d '\r' | head -1)"
  [[ "$build_id" =~ ^[0-9]{14}$ ]] && grep -q "buildID=\"$build_id\"" "$xml" ||
    { echo "$xml does not name the build in $dmg (BuildID '$build_id')" >&2; exit 1; }
  echo "$xml names this build ($build_id)"
fi
