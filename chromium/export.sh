#!/bin/bash
# Write the changes made to the listed Chromium files into one patch file.
# Usage: chromium/export.sh 0003-name.patch [path/in/src ...]
# A file belongs to one patch: a path another patch already changes is refused.
set -euo pipefail
source "$(dirname "$0")/env.sh"
[ $# -ge 1 ] || { echo "usage: $0 <name.patch> [<path>...]" >&2; exit 2; }
name="$(basename "$1")"; shift
case "$name" in *.patch) ;; *) echo "patch name must end in .patch" >&2; exit 2 ;; esac
target="$ARCLA_REPO/chromium/patches/$name"
src="$ARCLA_CHROMIUM_DIR/src"

# The files an existing patch already covers are always exported again, so
# paths only need to be given for files that are new to the patch.
if [ -s "$target" ]; then
  covered_files="$(patch_files "$target")"
  while IFS= read -r covered; do
    [ -n "$covered" ] && set -- "$@" "$covered"
  done <<< "$covered_files"
fi
[ $# -ge 1 ] || { echo "$name does not exist yet; give the paths it covers" >&2; exit 2; }

for other in "$ARCLA_REPO"/chromium/patches/*.patch; do
  [ -e "$other" ] && [ "$other" != "$target" ] || continue
  for path in "$@"; do
    if patch_files "$other" | grep -qxF -- "$path"; then
      echo "$path is already changed by $(basename "$other")" >&2
      exit 1
    fi
  done
done

# Mark new files so that the diff includes them. A covered file that has been
# deleted from the checkout is skipped: the diff then leaves it out.
for path in "$@"; do
  if [ -e "$src/$path" ]; then
    git -C "$src" add --intent-to-add -- "$path"
  elif ! git -C "$src" cat-file -e "HEAD:$path" 2>/dev/null; then
    git -C "$src" rm --quiet --cached --force --ignore-unmatch -- "$path"
  fi
done

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
git -C "$src" diff --binary -- "$@" > "$tmp"
if [ ! -s "$tmp" ]; then
  echo "no changes in the given paths; $name left as it was" >&2
  exit 1
fi
mv "$tmp" "$target"
chmod 644 "$target"
echo "wrote chromium/patches/$name"
