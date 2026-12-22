#!/bin/sh
# The Mac's fetch.ps1: fetches depot_tools and the pinned Chromium source (no history) into <root>
# (default ~/cr). Needs no Xcode: the hooks, which do, are run by build.sh.
#   sh chromium/scripts/fetch.sh [root]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
root=${1:-$HOME/cr}
version=$(sed -n 's/^CHROMIUM_VERSION=//p' "$here/upstream.conf" | tr -d '\r')
commit=$(sed -n 's/^CHROMIUM_COMMIT=//p' "$here/upstream.conf" | tr -d '\r')
mkdir -p "$root/chromium"
if [ ! -d "$root/depot_tools" ]; then
  git clone -q https://chromium.googlesource.com/chromium/tools/depot_tools.git "$root/depot_tools"
fi
cat > "$root/chromium/.gclient" <<CONF
solutions = [
  {
    "name": "src",
    "url": "https://chromium.googlesource.com/chromium/src.git@$version",
    "managed": False,
    "custom_deps": {},
    "custom_vars": {},
  },
]
CONF
export PATH="$root/depot_tools:$PATH"
cd "$root/chromium"
gclient sync --nohooks --no-history -j 8
got=$(git -C src rev-parse HEAD)
[ "$got" = "$commit" ] || { echo "Chromium is at $got, not the pinned $commit" >&2; exit 1; }
sh "$here/scripts/ublock.sh" "$root"
echo fetched
