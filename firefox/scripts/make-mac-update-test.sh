#!/usr/bin/env bash
# make-mac-update-test.sh OUT-DIR: what "test on a Mac" needs to try a real update of the macOS app
# (docs/updates.md, "Updates on a Mac"). Runs where the build is, after package.sh macos-cross.
#
# The update under test is this build's own app, as package.sh signed it and as the .dmg holds it,
# made into an update file by make-update.sh mac: the files of the release's
# arcla-X.Y.Z-mac.complete.mar (the workflow checks that with "mar.py same"). Only its signature
# differs: it is signed with a throwaway key made here, because this build's updater only takes
# files signed with Arcla's real key, which never leaves the release environment.
#
# So the Arcla it updates ("old") is this build with two changes, signed again like a release:
#   - its updater (updater.app, and its copy in Library/LaunchServices) is built again with the
#     throwaway key's certificates, so it takes the test file;
#   - it is one build older: BuildID one lower in application.ini and platform.ini, and a pref file
#     (defaults/pref/arcla-update-test.js, arcla.updateTest = "old") that its list of files to
#     remove before an update (precomplete) names, as a file of an older version would be named.
# After the update every file is the new build's: the pref is gone, BuildID is the build's, and the
# app is the .dmg's app byte for byte.
#
# OUT-DIR gets old-app.tgz (Arcla.app), feed/update-mac.xml and the .mar it names, and ids.txt.
# The feed is for http://127.0.0.1:8766/ (ARCLA_TEST_PORT). Its buildID is one higher than the
# build's: Firefox offers an update only when that differs from the BuildID compiled into the
# running program, which is the build's own here (the old app's program is the new one's).
# The throwaway private key is deleted at the end; the updater's certificates in the source are put
# back, and the updater built again with them.
. "$(dirname "$0")/env.sh"
[ $# -eq 1 ] || { sed -n '2,25s/^# \{0,1\}//p' "$0" >&2; exit 2; }
mkdir -p "$1"
out="$(cd "$1" && pwd)"
port="${ARCLA_TEST_PORT:-8766}"
export MOZCONFIG="$LAYER/mozconfigs/macos-cross"
obj="$ARCLA_WORK/obj-macos-cross"
app="$obj/dist/arcla/Arcla.app"
[ -f "$app/Contents/_CodeSignature/CodeResources" ] || { echo "no signed $app: run package.sh macos-cross first" >&2; exit 1; }
version="$(tr -d '[:space:]' < "$LAYER/VERSION")"
work="$(mktemp -d)"
certs_src="$SRC/toolkit/mozapps/update/updater"
cp "$certs_src/release_primary.der" "$certs_src/release_secondary.der" "$work/"
restore() {
  # The real certificates back in the source, and the updater in the build made with them again.
  for which in primary secondary; do
    cmp -s "$work/release_$which.der" "$certs_src/release_$which.der" || cp "$work/release_$which.der" "$certs_src/release_$which.der"
  done
  if [ -f "$work/rebuilt" ]; then
    (cd "$SRC" && ./mach build > "$work/rebuild-back.log" 2>&1) ||
      { tail -30 "$work/rebuild-back.log" >&2; echo "could not build the updater again with the real certificates" >&2; }
  fi
  rm -rf "$work"
}
trap restore EXIT

# holds FILE CERT: whether the program FILE has the certificate CERT built in (the updater keeps
# each certificate as a byte array of the DER file).
holds() { python3 -c 'import sys; sys.exit(0 if open(sys.argv[2], "rb").read() in open(sys.argv[1], "rb").read() else 1)' "$1" "$2"; }
updaters=("Contents/MacOS/updater.app/Contents/MacOS/org.mozilla.updater" "Contents/Library/LaunchServices/org.mozilla.updater")
for u in "${updaters[@]}"; do
  [ -f "$app/$u" ] || { echo "no $u in $app" >&2; exit 1; }
  holds "$app/$u" "$work/release_primary.der" || { echo "$u in the build does not hold the source's primary certificate" >&2; exit 1; }
done

# 1. The throwaway key, and the updater built with its certificates.
bash "$LAYER/scripts/make-mar-key.sh" "$work/keys" "$work/certs" > /dev/null
cp "$work/certs/primary.der" "$certs_src/release_primary.der"
cp "$work/certs/secondary.der" "$certs_src/release_secondary.der"
touch "$work/rebuilt"
# An incremental build: only the updater depends on the certificates (about 15 seconds). mach ignores
# a build of just its folder.
(cd "$SRC" && ./mach build > "$work/rebuild.log" 2>&1) ||
  { tail -40 "$work/rebuild.log" >&2; echo "building the updater with the test certificates failed" >&2; exit 1; }
built="$obj/dist/bin/updater.app/Contents/MacOS/org.mozilla.updater"
[ -f "$built" ] && holds "$built" "$work/certs/primary.der" ||
  { tail -40 "$work/rebuild.log" >&2; echo "$built was not built with the test certificate" >&2; exit 1; }

# 2. The old app.
old="$work/old/Arcla.app"
mkdir -p "$work/old"
cp -a "$app" "$old"
for u in "${updaters[@]}"; do cp "$built" "$old/$u"; done
ini="$old/Contents/Resources/application.ini"
build_id="$(sed -n '/^\[App\]/,/^\[/s/^BuildID=//p' "$ini" | tr -d '\r' | head -1)"
[[ "$build_id" =~ ^[0-9]{14}$ ]] || { echo "no BuildID in $ini" >&2; exit 1; }
old_id=$((build_id - 1))
feed_id=$((build_id + 1))
sed -i "s/^BuildID=$build_id/BuildID=$old_id/" "$ini"
# platform.ini has the platform's own BuildID, which can differ by a few seconds: one lower too.
platform_ini="$old/Contents/Resources/platform.ini"
platform_id="$(sed -n 's/^BuildID=//p' "$platform_ini" | tr -d '\r' | head -1)"
[[ "$platform_id" =~ ^[0-9]{14}$ ]] || { echo "no BuildID in $platform_ini" >&2; exit 1; }
sed -i "s/^BuildID=$platform_id/BuildID=$((platform_id - 1))/" "$platform_ini"
marker="Contents/Resources/defaults/pref/arcla-update-test.js"
# Firefox reads default prefs from $gre/defaults/pref/*.js when that folder exists; Arcla has none, so
# the folder is made too, and precomplete removes the file and both folders, as for an older version.
mkdir -p "$(dirname "$old/$marker")"
printf '// Made by make-mac-update-test.sh: only in the "old" app of the update test.\npref("arcla.updateTest", "old");\n' > "$old/$marker"
printf 'remove "%s"\nrmdir "%s/"\nrmdir "%s/"\n' "$marker" "$(dirname "$marker")" "$(dirname "$(dirname "$marker")")" >> "$old/Contents/Resources/precomplete"
rcodesign="$(bash "$LAYER/scripts/get-rcodesign.sh")"
python3 "$LAYER/scripts/macsign.py" sign "$old" --firefox "$SRC" --rcodesign "$rcodesign" > "$work/sign.log" 2>&1 ||
  { cat "$work/sign.log" >&2; exit 1; }
python3 "$LAYER/scripts/macsign.py" verify "$old" --adhoc-hardened --firefox "$SRC"
for u in "${updaters[@]}"; do
  holds "$old/$u" "$work/certs/primary.der" && ! holds "$old/$u" "$work/release_primary.der" ||
    { echo "$u in the old app does not hold the test certificate alone" >&2; exit 1; }
  ! holds "$app/$u" "$work/certs/primary.der" || { echo "$u in the build holds the test certificate" >&2; exit 1; }
done
tar -czf "$out/old-app.tgz" -C "$work/old" Arcla.app

# 3. The update: the build's app, signed with the throwaway key, served from 127.0.0.1.
rm -rf "$out/feed"
ARCLA_MAR_KEY="$work/keys/mar-primary.pem" ARCLA_UPDATE_BASE="http://127.0.0.1:$port" \
  bash "$LAYER/scripts/make-update.sh" mac "$app" "arcla-$version" "$out/feed" > /dev/null
sed -i "s/buildID=\"$build_id\"/buildID=\"$feed_id\"/" "$out/feed/update-mac.xml"
grep -q "buildID=\"$feed_id\"" "$out/feed/update-mac.xml" || { echo "could not set the feed's buildID" >&2; exit 1; }
python3 "$LAYER/scripts/mar.py" verify --cert "$work/certs/primary.der" "$out/feed/arcla-$version-mac.complete.mar"

bundle_id="$(python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["CFBundleIdentifier"])' "$app/Contents/Info.plist")"
printf 'version=%s\nbuild=%s\nold=%s\nfeed=%s\nport=%s\nbundle=%s\nmarker=%s\n' \
  "$version" "$build_id" "$old_id" "$feed_id" "$port" "$bundle_id" "$marker" > "$out/ids.txt"
cat "$out/ids.txt"
ls -l "$out" "$out/feed"
