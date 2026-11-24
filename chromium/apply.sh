#!/bin/bash
# Apply the Arcla patches to the Chromium checkout. Safe to run again, also
# after a patch has changed: every file a patch touches, or touched on the
# previous run, is first put back to its original state, then all patches are
# applied in name order.
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$ARCLA_CHROMIUM_DIR/src"

patches=("$ARCLA_REPO"/chromium/patches/*.patch)

# Files the previous run patched are reset too, so a file that a patch has
# stopped touching does not keep its old changes.
applied_list="$ARCLA_CHROMIUM_DIR/arcla-applied-files"
touch "$applied_list"

{
  cat "$applied_list"
  for patch in "${patches[@]}"; do patch_files "$patch"; done
} | sort -u > "$applied_list.new"

while IFS= read -r file; do
  if git cat-file -e "HEAD:$file" 2>/dev/null; then
    git checkout --quiet HEAD -- "$file"
  else
    git rm --quiet --cached --force --ignore-unmatch -- "$file"
    rm -f -- "$file"
  fi
done < "$applied_list.new"

for patch in "${patches[@]}"; do patch_files "$patch"; done | sort -u > "$applied_list"
rm -f "$applied_list.new"

for patch in "${patches[@]}"; do
  git apply --whitespace=nowarn "$patch"
  echo "applied: $(basename "$patch")"
done
