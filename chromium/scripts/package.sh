#!/bin/sh
# Makes the Mac release files of Arcla in <out> (default ~/cr/release). Uploads nothing: publishing a
# release is the maintainer's step (docs/updates.md).
#
#   Arcla-<version>-mac-arm64.dmg   the app, signed ad hoc, beside a link to /Applications
#   update-chromium-mac.xml         the feed the update card reads (chromium/README.md, "Updates")
#   SHA256SUMS-mac.txt              the two files' SHA-256
#
# <version> is Arcla's (chrome/browser/arcla/version.h), the feed's appVersion Chromium's (upstream.conf).
# It packs out/ArclaRelease, and first runs the release build (ARCLA_RELEASE=1 build.sh), which only redoes
# what changed, so that no fix is left out.
#
#   sh chromium/scripts/package.sh [root] [out]
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
root=${1:-$HOME/cr}
out=${2:-$root/release}
app="$root/chromium/src/out/ArclaRelease/Arcla.app"

version=$(sed -n 's/^inline constexpr char kArclaVersion\[\] = "\([0-9]*\.[0-9]*\.[0-9]*\)";$/\1/p' \
  "$here/src/chrome/browser/arcla/version.h")
[ -n "$version" ] || { echo "no Arcla version in version.h" >&2; exit 1; }
engine=$(sed -n 's/^CHROMIUM_VERSION=//p' "$here/upstream.conf")
echo "$engine" | grep -Eq '^[0-9]+(\.[0-9]+){3}$' || { echo "no Chromium version in upstream.conf" >&2; exit 1; }
ARCLA_RELEASE=1 sh "$here/scripts/build.sh" chrome "$root"
[ -d "$app" ] || { echo "no $app: the build did not make it" >&2; exit 1; }
[ -f "$app/Contents/Frameworks/Arcla Framework.framework/Resources/arcla/ublock.json" ] ||
  { echo "the ad blocker's package is not in the app" >&2; exit 1; }
# The app must be this version's build, not of a tree without the version raised: its program version is
# Chromium's with the patch's PATCH as its last part (docs/updates.md, "Versions").
patch=$(sed -n 's/^+PATCH=\([0-9]*\)$/\1/p' "$here/patches/arcla.patch")
[ -n "$patch" ] || { echo "no PATCH in patches/arcla.patch" >&2; exit 1; }
want="${engine%.*}.$patch"
have=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$app/Contents/Info.plist")
[ "$have" = "$want" ] ||
  { echo "the app is $have, not $want: raise PATCH in the Chromium tree too (chrome/VERSION)" >&2; exit 1; }

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/Arcla"
ditto "$app" "$stage/Arcla/Arcla.app"
# No Developer ID (docs/chromium-mac.md, "Giving it to other people"): signed ad hoc, as a whole.
codesign --force --deep --sign - "$stage/Arcla/Arcla.app"
codesign --verify --deep --strict "$stage/Arcla/Arcla.app"
ln -s /Applications "$stage/Arcla/Applications"

mkdir -p "$out"
dmg="Arcla-$version-mac-arm64.dmg"
# Only this release's files are left in <out>, so that all of it can be uploaded.
rm -f "$out"/Arcla-*-mac-arm64.dmg "$out/update-chromium-mac.xml" "$out/SHA256SUMS-mac.txt"
hdiutil create -quiet -volname "Arcla $version" -srcfolder "$stage/Arcla" -fs HFS+ -format UDZO "$out/$dmg"

tag="arcla-$version"
cat > "$out/update-chromium-mac.xml" <<EOF
<?xml version="1.0"?>
<updates>
  <update type="minor" displayVersion="$version" appVersion="$engine" detailsURL="https://github.com/roee-hersh/arcla/releases/tag/$tag"/>
</updates>
EOF
(cd "$out" && shasum -a 256 "$dmg" update-chromium-mac.xml > SHA256SUMS-mac.txt)
ls -l "$out"
