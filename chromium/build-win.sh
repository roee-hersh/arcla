#!/bin/bash
# Build the Windows installer on Linux. Run win-toolchain.sh once first.
# The result is one file, mini_installer.exe, that installs Arcla for the
# person who runs it. It is not signed.
set -euo pipefail
source "$(dirname "$0")/env.sh"
arcla_win_mount
cd "$ARCLA_CHROMIUM_DIR/src"

[ -f build/win_toolchain.json ] || { echo "run chromium/win-toolchain.sh first" >&2; exit 1; }
mkdir -p "$ARCLA_OUT_WIN"
if ! cmp -s "$ARCLA_REPO/chromium/args.win.gn" "$ARCLA_OUT_WIN/args.gn" || [ ! -f "$ARCLA_OUT_WIN/build.ninja" ]; then
  cp "$ARCLA_REPO/chromium/args.win.gn" "$ARCLA_OUT_WIN/args.gn"
  gn gen "$ARCLA_OUT_WIN"
fi
autoninja -C "$ARCLA_OUT_WIN" mini_installer
echo "Built $ARCLA_CHROMIUM_DIR/src/$ARCLA_OUT_WIN/mini_installer.exe"
