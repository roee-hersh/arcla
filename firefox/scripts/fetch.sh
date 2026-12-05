#!/usr/bin/env bash
# Download and unpack the pinned Firefox source release into $ARCLA_WORK, and download the pinned
# uBlock Origin (ublock.conf) next to it.
. "$(dirname "$0")/env.sh"
mkdir -p "$ARCLA_WORK/dl"
tarball="$ARCLA_WORK/dl/firefox-$FIREFOX_VERSION.source.tar.xz"
if ! echo "$FIREFOX_SHA256  $tarball" | sha256sum -c --status 2>/dev/null; then
  curl -fL --retry 5 -C - -o "$tarball" "$FIREFOX_URL"
  echo "$FIREFOX_SHA256  $tarball" | sha256sum -c
fi
# The marker is written only after a complete unpack, so an interrupted one is redone.
if [ ! -f "$SRC/.arcla-unpacked" ]; then
  rm -rf "$SRC" "$ARCLA_WORK/unpack.tmp"
  mkdir -p "$ARCLA_WORK/unpack.tmp"
  tar -xf "$tarball" -C "$ARCLA_WORK/unpack.tmp"
  mv "$ARCLA_WORK/unpack.tmp/firefox-$FIREFOX_VERSION" "$SRC"
  rmdir "$ARCLA_WORK/unpack.tmp"
  touch "$SRC/.arcla-unpacked"
fi
# uBlock Origin, which apply.sh puts into the build (docs/firefox-design.md, "Ad blocker").
if ! echo "$UBLOCK_SHA256  $UBLOCK_XPI" | sha256sum -c --status 2>/dev/null; then
  rm -f "$UBLOCK_XPI"
  curl -fsSL --proto '=https' --tlsv1.2 --retry 5 -o "$UBLOCK_XPI.tmp" "$UBLOCK_URL"
  echo "$UBLOCK_SHA256  $UBLOCK_XPI.tmp" | sha256sum -c
  mv "$UBLOCK_XPI.tmp" "$UBLOCK_XPI"
fi
echo "Firefox $FIREFOX_VERSION source: $SRC"
echo "uBlock Origin $UBLOCK_VERSION: $UBLOCK_XPI"
