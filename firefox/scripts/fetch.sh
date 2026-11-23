#!/usr/bin/env bash
# Download and unpack the pinned Firefox source release into $ARCLA_WORK.
. "$(dirname "$0")/env.sh"
mkdir -p "$ARCLA_WORK/dl"
tarball="$ARCLA_WORK/dl/firefox-$FIREFOX_VERSION.source.tar.xz"
if ! echo "$FIREFOX_SHA256  $tarball" | sha256sum -c --status 2>/dev/null; then
  curl -fL --retry 5 -C - -o "$tarball" "$FIREFOX_URL"
  echo "$FIREFOX_SHA256  $tarball" | sha256sum -c
fi
if [ ! -d "$SRC" ]; then
  tar -xf "$tarball" -C "$ARCLA_WORK"
fi
echo "Firefox $FIREFOX_VERSION source: $SRC"
