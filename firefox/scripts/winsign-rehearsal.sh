#!/usr/bin/env bash
# winsign-rehearsal.sh TO-SIGN INSTALLER OUT: the signing steps of a release, with a throwaway
# certificate in SignPath's place.
#
#   TO-SIGN    the folder `winsign.py to-sign` made: the app's .zip and the installer's setup.exe
#   INSTALLER  the installer as it was built
#   OUT        where the signed .zip and the signed installer go, under the names they came with
#
# Nothing made here is for release: the certificate is made on the spot, nobody trusts it, and it
# is thrown away. The point is that every step around the signing really runs before SignPath is
# involved (docs/updates.md, "Windows code signing"): the same files are signed that
# firefox/signpath/app.xml names, the same checks run (winsign.py check), and the installer is
# built again from the signed files (winsign.py repack) and signed.
# When app.xml no longer names exactly the build's Arcla files, this fails; with
# ARCLA_SIGNPATH_DRIFT=warn it says so and signs the build's own list (the release workflow sets
# that while signing is off, so that a new Firefox is not held up by a switched-off feature).
# Needs osslsigncode, openssl, 7z, unzip and python3. Prints the signer's name on its last line.
set -euo pipefail
[ $# -eq 3 ] || { sed -n '2,18s/^# \{0,1\}//p' "$0" >&2; exit 2; }
LAYER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
winsign() { python3 "$LAYER/scripts/winsign.py" "$@"; }
to_sign="$1"; installer="$2"; out="$3"
for tool in osslsigncode openssl unzip python3; do
  command -v "$tool" >/dev/null || { echo "winsign-rehearsal: needs $tool" >&2; exit 1; }
done
shopt -s nullglob
zips=("$to_sign"/*.zip)
shopt -u nullglob
[ "${#zips[@]}" -eq 1 ] && [ -f "$to_sign/setup.exe" ] && [ -f "$installer" ] ||
  { echo "winsign-rehearsal: $to_sign must hold one .zip and setup.exe, and $installer must exist" >&2; exit 1; }
zip="${zips[0]}"
# The product version every Arcla file carries: the Firefox version it is built from.
version="${ARCLA_PRODUCT_VERSION:-$(sed -n 's/^FIREFOX_VERSION=//p' "$LAYER/upstream.conf")}"
config="${ARCLA_SIGNPATH_CONFIG:-$LAYER/signpath/app.xml}"
signer="Arcla rehearsal (not for release)"

mkdir -p "$out"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$work/key.pem" -out "$work/cert.pem" -days 2 \
  -subj "/CN=$signer" -addext "extendedKeyUsage=codeSigning" 2>/dev/null
sign() { osslsigncode sign -certs "$work/cert.pem" -key "$work/key.pem" -h sha256 -in "$1" -out "$2" >/dev/null; }

# 1. What SignPath's "app" configuration does: a signature on each file it names, in the .zip, and
#    on setup.exe. Everything else in the .zip stays as it is.
if ! winsign config-check "$config" "$zip"; then
  [ "${ARCLA_SIGNPATH_DRIFT:-fail}" = warn ] || exit 1
  echo "::warning title=Windows code signing::$config does not name exactly the Arcla files of this build (see the log). Make it again before signing is switched on."
  winsign config "$zip" > "$work/app.xml"
  config="$work/app.xml"
fi
unzip -q "$zip" -d "$work/app"
while IFS= read -r name; do
  sign "$work/app/arcla/$name" "$work/signed.tmp"
  mv "$work/signed.tmp" "$work/app/arcla/$name"
done < <(winsign files "$config")
mkdir "$work/signed"
python3 - "$zip" "$work/app" "$work/signed/$(basename "$zip")" <<'EOF'
import os, sys, zipfile
before, folder, after = sys.argv[1:]
with zipfile.ZipFile(before) as old, zipfile.ZipFile(after, "w", zipfile.ZIP_DEFLATED) as new:
    for item in old.infolist():
        if item.is_dir():
            new.writestr(item, b"")
        else:
            with open(os.path.join(folder, *item.filename.split("/")), "rb") as f:
                new.writestr(item, f.read())
EOF
sign "$to_sign/setup.exe" "$work/signed/setup.exe"
winsign check --signer "$signer" --version "$version" --unsigned "$zip" "$work/signed/$(basename "$zip")"
winsign check --signer "$signer" --version "$version" --unsigned "$to_sign/setup.exe" "$work/signed/setup.exe"

# 2. The installer again, from the signed files.
winsign repack "$installer" "$work/signed/$(basename "$zip")" "$work/signed/setup.exe" "$work/installer.exe" --version "$version"

# 3. What SignPath's "installer" configuration does: a signature on the installer.
sign "$work/installer.exe" "$out/$(basename "$installer")"
winsign check --signer "$signer" --version "$version" --unsigned "$work/installer.exe" "$out/$(basename "$installer")"
cp "$work/signed/$(basename "$zip")" "$out/"
ls -l "$out"
echo "$signer"
