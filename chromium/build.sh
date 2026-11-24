#!/bin/bash
# Build Arcla. The first build compiles all of Chromium (about 8 hours on
# 4 cores); later builds only recompile what changed.
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$ARCLA_CHROMIUM_DIR/src"

mkdir -p "$ARCLA_OUT"
if ! cmp -s "$ARCLA_REPO/chromium/args.gn" "$ARCLA_OUT/args.gn" || [ ! -f "$ARCLA_OUT/build.ninja" ]; then
  cp "$ARCLA_REPO/chromium/args.gn" "$ARCLA_OUT/args.gn"
  gn gen "$ARCLA_OUT"
fi
autoninja -C "$ARCLA_OUT" chrome
echo "Built $ARCLA_CHROMIUM_DIR/src/$ARCLA_OUT/chrome"
