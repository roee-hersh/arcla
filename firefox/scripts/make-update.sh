#!/usr/bin/env bash
# make-update.sh PLATFORM APP TAG OUT-DIR: make the update files for one built Arcla.
#
#   PLATFORM  win64 or mac
#   APP       the Windows .zip from package.sh or the folder it unpacks to (holding arcla.exe),
#             or for mac the signed Arcla.app folder (package.sh signs it)
#   TAG       the release the files will be attached to, such as arcla-0.1.1
#   OUT-DIR   where to write them
#
# A signed complete update (arcla-VERSION-PLATFORM.complete.mar) and update-PLATFORM.xml, which the
# updater of every build of that platform reads from the latest release (patches/0004). Signing
# needs ARCLA_MAR_KEY, the path of the private key (make-mar-key.sh). For mac the update is the
# signed app file for file, its signature included, so an updated app still matches its signature
# (docs/updates.md, "Updates on a Mac").
# ARCLA_UPDATE_BASE replaces https://github.com/roee-hersh/arcla/releases/download/TAG in the
# file's address, for a test that serves the files itself.
. "$(dirname "$0")/env.sh"
[ $# -eq 4 ] || { sed -n '2,16s/^# \{0,1\}//p' "$0" >&2; exit 2; }
platform="$1"; app="$2"; tag="$3"; out="$4"
version="$(tr -d '[:space:]' < "$LAYER/VERSION")"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "firefox/VERSION is not x.y.z: $version" >&2; exit 1; }
[ "$tag" = "arcla-$version" ] || { echo "TAG must be arcla-$version (firefox/VERSION)" >&2; exit 1; }
base="${ARCLA_UPDATE_BASE:-https://github.com/roee-hersh/arcla/releases/download/$tag}"
[ -f "${ARCLA_MAR_KEY:-}" ] || { echo "set ARCLA_MAR_KEY to the update signing key" >&2; exit 1; }
mkdir -p "$out"
out="$(cd "$out" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

if [ -f "$app" ]; then
  unzip -q "$app" -d "$work/unzipped"
  app="$work/unzipped/arcla"
fi
case "$platform" in
  win64) ini="$app/application.ini"; [ -f "$app/arcla.exe" ] || { echo "no arcla.exe in $app" >&2; exit 1; } ;;
  mac)
    ini="$app/Contents/Resources/application.ini"
    [ -f "$app/Contents/_CodeSignature/CodeResources" ] || { echo "$app is not signed (package.sh signs it)" >&2; exit 1; }
    [ -d "$app/Contents/MacOS/updater.app" ] || { echo "$app has no updater.app: was it built with --disable-updater?" >&2; exit 1; }
    ;;
  *) echo "PLATFORM must be win64 or mac" >&2; exit 2 ;;
esac
[ -f "$ini" ] || { echo "no $ini" >&2; exit 1; }
ini_value() { sed -n "/^\[App\]/,/^\[/s/^$1=//p" "$ini" | tr -d '\r' | head -1; }
app_version="$(ini_value Version)"
build_id="$(ini_value BuildID)"
[[ "$app_version" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ && "$build_id" =~ ^[0-9]{14}$ ]] ||
  { echo "unexpected Version '$app_version' or BuildID '$build_id' in $ini" >&2; exit 1; }

mar_name="arcla-$version-$platform.complete.mar"
# Firefox's own packaging script lists and compresses the files and writes the instructions the
# updater follows; mar.py makes and signs the file.
copy="$work/app"
cp -a "$app" "$copy"
MAR="python3 $LAYER/scripts/mar.py" MOZ_PRODUCT_VERSION="$app_version" MAR_CHANNEL_ID=arcla-release \
  bash "$SRC/tools/update-packaging/make_full_update.sh" -q "$out/$mar_name" "$copy" arcla
size="$(stat -c %s "$out/$mar_name")"
hash="$(sha512sum "$out/$mar_name" | cut -d' ' -f1)"

{
  echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<updates>'
  echo "  <update type=\"minor\" displayVersion=\"$version\" appVersion=\"$app_version\" buildID=\"$build_id\" detailsURL=\"https://github.com/roee-hersh/arcla/releases/tag/$tag\">"
  echo "    <patch type=\"complete\" URL=\"$base/$mar_name\" hashFunction=\"sha512\" hashValue=\"$hash\" size=\"$size\"/>"
  echo '  </update>'
  echo '</updates>'
} > "$out/update-$platform.xml"
echo "Arcla $version (Firefox $app_version, build $build_id):"
ls -l "$out"
