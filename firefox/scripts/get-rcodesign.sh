#!/usr/bin/env bash
# get-rcodesign.sh: print the path of rcodesign, downloading the pinned release on first use.
#
# rcodesign (https://github.com/indygreg/apple-platform-rs, "apple-codesign") makes Apple code
# signatures without a Mac; macsign.py uses it to sign the macOS app on Linux (docs/updates.md).
# The archive must match the checksum below, which is the one its release publishes. To move to
# another release, change the version and both checksums from that release's SHA256SUMS.
. "$(dirname "$0")/env.sh"
RCODESIGN_VERSION=0.29.0
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) arch=x86_64-unknown-linux-musl; sha=dbe85cedd8ee4217b64e9a0e4c2aef92ab8bcaaa41f20bde99781ff02e600002 ;;
  Linux-aarch64) arch=aarch64-unknown-linux-musl; sha=4af92c87ddf52f5f2d1258a3b4e56c7dcb8f1b2468df744976c5f139e031961f ;;
  *) echo "get-rcodesign.sh: no pinned rcodesign for $(uname -s) $(uname -m); it is for Linux" >&2; exit 1 ;;
esac
name="apple-codesign-$RCODESIGN_VERSION-$arch"
dir="$ARCLA_WORK/tools"
bin="$dir/$name/rcodesign"
if [ ! -x "$bin" ]; then
  mkdir -p "$dir"
  tmp="$(mktemp -d "$dir/rcodesign.XXXXXX")"
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$tmp/$name.tar.gz" \
    "https://github.com/indygreg/apple-platform-rs/releases/download/apple-codesign%2F$RCODESIGN_VERSION/$name.tar.gz"
  echo "$sha  $tmp/$name.tar.gz" | sha256sum -c --status ||
    { echo "get-rcodesign.sh: $name.tar.gz does not match the pinned checksum" >&2; exit 1; }
  tar -xzf "$tmp/$name.tar.gz" -C "$tmp" "$name/rcodesign"
  rm -rf "${dir:?}/$name"
  mv "$tmp/$name" "$dir/$name"
fi
echo "$bin"
