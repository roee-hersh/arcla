#!/bin/bash
# Write the changes made to the listed Chromium files into one patch file.
# Usage: chromium/export.sh 0003-name.patch path/in/src [more paths...]
set -euo pipefail
source "$(dirname "$0")/env.sh"
[ $# -ge 2 ] || { echo "usage: $0 <name.patch> <path>..." >&2; exit 2; }
name="$(basename "$1")"; shift
case "$name" in *.patch) ;; *) echo "patch name must end in .patch" >&2; exit 2 ;; esac
git -C "$ARCLA_CHROMIUM_DIR/src" diff --binary -- "$@" > "$ARCLA_REPO/chromium/patches/$name"
echo "wrote chromium/patches/$name"
