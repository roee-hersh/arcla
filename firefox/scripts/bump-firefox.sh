#!/usr/bin/env bash
# bump-firefox.sh VERSION: move Arcla to another Firefox release (docs/updates.md).
#
# Reads Mozilla's SHA256SUMS for that release, checks its signature against Mozilla's release
# signing key (fingerprint below), and writes the version and checksums into firefox/upstream.conf.
# Also raises Arcla's own version (firefox/VERSION) by one patch step, since a new Firefox means a
# new Arcla release. Run fetch.sh and apply.sh next to see that the patches still apply.
set -euo pipefail
LAYER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Mozilla Software Releases <release@mozilla.com>; the key signs every release's SHA256SUMS.
MOZILLA_KEY=14F26682D0916CDD81E37B6D61B7B526D98F0353

new="${1:-}"
[[ "$new" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] || { echo "usage: bump-firefox.sh VERSION (such as 161.0.1)" >&2; exit 2; }
base="https://archive.mozilla.org/pub/firefox/releases/$new"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
for f in SHA256SUMS SHA256SUMS.asc KEY; do
  curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$tmp/$f" "$base/$f"
done

export GNUPGHOME="$tmp/gnupg"
mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --import "$tmp/KEY" 2>/dev/null
# VALIDSIG's last field is the primary key of the key that made the signature.
if ! gpg --batch --status-fd 1 --verify "$tmp/SHA256SUMS.asc" "$tmp/SHA256SUMS" 2>/dev/null |
  grep -Eq "^\[GNUPG:\] VALIDSIG .* $MOZILLA_KEY\$"; then
  echo "SHA256SUMS of Firefox $new is not signed by Mozilla's release key $MOZILLA_KEY" >&2
  exit 1
fi

sum() { awk -v f="$1" '$2 == f { print $1 }' "$tmp/SHA256SUMS"; }
src_sha="$(sum "source/firefox-$new.source.tar.xz")"
linux_sha="$(sum "linux-x86_64/en-US/firefox-$new.tar.xz")"
[[ "$src_sha" =~ ^[0-9a-f]{64}$ && "$linux_sha" =~ ^[0-9a-f]{64}$ ]] ||
  { echo "SHA256SUMS of Firefox $new lacks the source or the Linux build" >&2; exit 1; }

sed -i -e "s/^FIREFOX_VERSION=.*/FIREFOX_VERSION=$new/" -e "s/^FIREFOX_SHA256=.*/FIREFOX_SHA256=$src_sha/" \
  -e "s/^FIREFOX_LINUX_SHA256=.*/FIREFOX_LINUX_SHA256=$linux_sha/" "$LAYER/upstream.conf"
IFS=. read -r major minor patch <<< "$(tr -d '[:space:]' < "$LAYER/VERSION")"
echo "$major.$minor.$((patch + 1))" > "$LAYER/VERSION"
echo "Firefox $new (source $src_sha), Arcla $(cat "$LAYER/VERSION")"
