#!/bin/bash
# Apply the Arcla patches to the Chromium checkout. Safe to run again, also
# after a patch has changed: every file a patch touches is first put back to
# its original state, then all patches are applied in name order.
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$ARCLA_CHROMIUM_DIR/src"

patches=("$ARCLA_REPO"/chromium/patches/*.patch)

for patch in "${patches[@]}"; do
  while IFS= read -r file; do
    if git cat-file -e "HEAD:$file" 2>/dev/null; then
      git checkout --quiet HEAD -- "$file"
    else
      git rm --quiet --cached --force --ignore-unmatch -- "$file"
      rm -f -- "$file"
    fi
  done < <(patch_files "$patch")
done

for patch in "${patches[@]}"; do
  git apply --whitespace=nowarn "$patch"
  echo "applied: $(basename "$patch")"
done
