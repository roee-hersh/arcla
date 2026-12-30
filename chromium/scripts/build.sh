#!/bin/sh
# The Mac's build.ps1: runs Chromium's hooks, writes out/Arcla/args.gn from chromium/args.mac.gn, builds
# `chrome` at low priority and puts the ad blocker into Arcla.app.
#   sh chromium/scripts/build.sh [target] [root]
# ARCLA_RELEASE=1: the build for a release, in out/ArclaRelease: args.release.gn too (docs/updates.md, "The
# release build"). Slower to build, so everyday work uses the plain one; the two do not disturb each other.
# ARCLA_JOBS: how many compilers at once (default 12: each may take over 1 GB of memory).
#
# Needs either Xcode (one that runs on this macOS, with a macOS SDK of at least 15, its licence accepted
# and its Metal toolchain downloaded) or only the Command Line Tools (xcode-select --install), which need
# no Apple account.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
target=${1:-chrome}
root=${2:-$HOME/cr}
src="$root/chromium/src"
name=Arcla
[ "${ARCLA_RELEASE:-}" != 1 ] || name=ArclaRelease
out="$src/out/$name"
export PATH="$root/depot_tools:$PATH"
cd "$src"
extra=""
if ! xcodebuild -version >/dev/null 2>&1; then
  # No Xcode, which needs an Apple account to download: the Command Line Tools have the same macOS SDK
  # and every tool but the Metal compiler. They are laid out where Chromium looks for its own copy of
  # Xcode, and ANGLE compiles its shaders when the browser starts (patches/angle-metal.patch).
  clt=/Library/Developer/CommandLineTools
  sdk=$(sed -n 's/^ *mac_sdk_official_universal_version = "\(.*\)"/\1/p' build/config/mac/mac_sdk.gni)
  [ -d "$clt/SDKs/MacOSX$sdk.sdk" ] || {
    echo "build.sh needs Xcode, or Command Line Tools with the macOS $sdk SDK (xcode-select --install)" >&2; exit 1; }
  x=build/mac_files/xcode_binaries/Contents
  mkdir -p "$x/Developer/Platforms/MacOSX.platform/Developer/SDKs" "$x/Developer/Toolchains/XcodeDefault.xctoolchain"
  ln -sfn "$clt/SDKs/MacOSX$sdk.sdk" "$x/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX$sdk.sdk"
  ln -sfn "$clt/usr" "$x/Developer/Toolchains/XcodeDefault.xctoolchain/usr"
  ln -sfn "$clt/usr" "$x/Developer/usr"
  # (Chromium takes any version under 27 to have that SDK.)
  printf '%s\n' '<?xml version="1.0" encoding="UTF-8"?>' '<plist version="1.0"><dict>' \
    '<key>CFBundleShortVersionString</key><string>26.6</string>' \
    '<key>ProductBuildVersion</key><string>CLT</string>' '</dict></plist>' > "$x/version.plist"
  git -C third_party/angle apply --check "$here/patches/angle-metal.patch" 2>/dev/null &&
    git -C third_party/angle apply "$here/patches/angle-metal.patch"
  grep -q angle_metal_prebuilt_shaders third_party/angle/src/libANGLE/renderer/metal/metal_backend.gni || {
    echo "patches/angle-metal.patch does not apply" >&2; exit 1; }
  extra='use_system_xcode = false
angle_metal_prebuilt_shaders = false'
elif ! xcrun --sdk macosx metal --version >/dev/null 2>&1; then
  echo "the Metal toolchain is missing: xcodebuild -downloadComponent MetalToolchain" >&2; exit 1
fi
nice -n 15 gclient runhooks
if [ "$name" = ArclaRelease ]; then
  # The profiles PGO needs, by Chromium's own hooks (DEPS), which skip them unless .gclient asks. Without
  # V8's the build would go on and only be slower.
  python3 tools/update_pgo_profiles.py --target=mac-arm update \
    --gs-url-base=chromium-optimization-profiles/pgo_profiles
  # (--force: after a download that broke off, that script can take what is there as complete.)
  force=--force
  [ ! -f v8/tools/builtins-pgo/profiles/x64.profile ] || force=
  python3 v8/tools/builtins-pgo/download_profiles.py download --depot-tools third_party/depot_tools \
    --check-v8-revision --quiet $force
fi
mkdir -p "$out"
{ cat "$here/args.mac.gn"; [ "$name" = Arcla ] || cat "$here/args.release.gn"; [ -z "$extra" ] || echo "$extra"; } > "$out/args.gn"
gn gen "out/$name"
# Blink's bindings first, one at a time. Each of these few steps starts a Python for every core, about 4 GB
# with 18 cores; the build would run them all at once, and a Mac with 24 GB went down (2026-12-30).
bindings=$(gn ls "out/$name" "//third_party/blink/renderer/bindings:*" | sed -n 's|^//\(.*:generate_bindings_.*\)$|\1|p')
[ -n "$bindings" ] || { echo "no generate_bindings_* in third_party/blink/renderer/bindings: has Chromium renamed them?" >&2; exit 1; }
nice -n 15 autoninja -C "out/$name" -j 1 $bindings
# ARCLA_KEEP_GOING=1: do not stop at the first file that fails, so that one run shows every error.
nice -n 15 autoninja -C "out/$name" -j "${ARCLA_JOBS:-12}" ${ARCLA_KEEP_GOING:+-k 0} "$target"
app="$out/Arcla.app"
if [ "$target" = chrome ]; then
  # Where arcla_adblock_loader.cc looks: the framework's Resources.
  sh "$here/scripts/ublock.sh" "$root" "$app/Contents/Frameworks/Arcla Framework.framework/Resources"
  echo "built $app"
fi
