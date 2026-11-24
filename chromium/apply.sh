#!/bin/bash
# Apply the Arcla patches to the Chromium checkout. Safe to run again:
# a patch that is already applied is skipped.
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$ARCLA_CHROMIUM_DIR/src"

for patch in "$ARCLA_REPO"/chromium/patches/*.patch; do
  name="$(basename "$patch")"
  if git apply --reverse --check "$patch" 2>/dev/null; then
    echo "already applied: $name"
  else
    git apply --whitespace=nowarn "$patch"
    echo "applied: $name"
  fi
done
