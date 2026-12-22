#!/usr/bin/env bash
# The names of a release's files, in one place (docs/updates.md, "A release's files").
#
#   release-files.sh names
#       The eight files of the release of firefox/VERSION, one per line.
#   release-files.sh collect windows|mac DIST OUT
#       Copy what package.sh left in DIST (Firefox's packaging names its files after the Firefox
#       version: arcla-161.0.en-US.win64.zip) to OUT under the release names, which carry Arcla's
#       version: Arcla-0.1.2-windows.zip.
#   release-files.sh check DIR
#       Fails unless DIR holds exactly the files of this release, none of them empty, and
#       SHA256SUMS.txt in it lists every other one with its real checksum.
#
# The downloads are named for people: Arcla-<version>-windows-setup.exe, Arcla-<version>-windows.zip,
# Arcla-<version>-mac.dmg. The update files keep the names every installed Arcla asks for:
# arcla-<version>-win64.complete.mar and arcla-<version>-mac.complete.mar (named in update-win64.xml
# and update-mac.xml), update-win64.xml and update-mac.xml.
set -euo pipefail
LAYER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
version="$(tr -d '[:space:]' < "${ARCLA_VERSION_FILE:-$LAYER/VERSION}")"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "firefox/VERSION is not x.y.z: $version" >&2; exit 1; }

setup="Arcla-$version-windows-setup.exe"
zip="Arcla-$version-windows.zip"
dmg="Arcla-$version-mac.dmg"
names=("$setup" "$zip" "$dmg" "arcla-$version-win64.complete.mar" "arcla-$version-mac.complete.mar" update-win64.xml
  update-mac.xml SHA256SUMS.txt)

# one DIR PATTERN: the single file in DIR matching, or fail saying how many there were.
one() {
  local found=()
  shopt -s nullglob
  found=("$1"/$2)
  shopt -u nullglob
  [ "${#found[@]}" -eq 1 ] || { echo "expected one file matching $1/$2, found ${#found[@]}" >&2; return 1; }
  echo "${found[0]}"
}

case "${1:-}" in
  names)
    printf '%s\n' "${names[@]}"
    ;;
  collect)
    [ $# -eq 4 ] || { echo "usage: release-files.sh collect windows|mac DIST OUT" >&2; exit 2; }
    dist="$3"; out="$4"
    mkdir -p "$out"
    case "$2" in
      windows)
        from_zip="$(one "$dist" "arcla-*.win64.zip")"
        from_setup="$(one "$dist" "arcla-*.win64.installer.exe")"
        cp "$from_zip" "$out/$zip"
        cp "$from_setup" "$out/$setup"
        ;;
      mac)
        from_dmg="$(one "$dist" "arcla-*.mac.dmg")"
        cp "$from_dmg" "$out/$dmg"
        ;;
      *) echo "collect takes windows or mac, not $2" >&2; exit 2 ;;
    esac
    ;;
  check)
    [ $# -eq 2 ] && [ -d "$2" ] || { echo "usage: release-files.sh check DIR" >&2; exit 2; }
    cd "$2"
    problems=0
    problem() { echo "release files: $*" >&2; problems=$((problems + 1)); }
    for name in "${names[@]}"; do
      [ -f "$name" ] || { problem "missing: $name"; continue; }
      [ -s "$name" ] || problem "empty: $name"
    done
    while IFS= read -r have; do
      known=0
      for name in "${names[@]}"; do [ "$name" != "$have" ] || known=1; done
      [ "$known" = 1 ] || problem "not a file of release $version: $have"
    done < <(ls -A)
    if [ -f SHA256SUMS.txt ]; then
      for name in "${names[@]}"; do
        if [ "$name" = SHA256SUMS.txt ] || [ ! -f "$name" ]; then continue; fi
        listed="$(awk -v n="$name" '$2 == n || $2 == "*" n { print $1 }' SHA256SUMS.txt)"
        real="$(sha256sum -- "$name" | cut -d' ' -f1)"
        [ "$listed" = "$real" ] || problem "SHA256SUMS.txt does not have the checksum of $name"
      done
      lines="$(grep -c . SHA256SUMS.txt || true)"
      [ "$lines" -eq $(( ${#names[@]} - 1 )) ] || problem "SHA256SUMS.txt has $lines lines, not $(( ${#names[@]} - 1 ))"
    fi
    [ "$problems" -eq 0 ] || exit 1
    echo "release files: the ${#names[@]} files of Arcla $version, checksums match"
    ;;
  *)
    sed -n '2,17s/^# \{0,1\}//p' "$0" >&2
    exit 2
    ;;
esac
