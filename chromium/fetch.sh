#!/bin/bash
# Download depot_tools and the pinned Chromium source (about 30 GB).
set -euo pipefail
source "$(dirname "$0")/env.sh"
version="$(cat "$ARCLA_REPO/chromium/VERSION")"
depot_rev="$(cat "$ARCLA_REPO/chromium/DEPOT_TOOLS_REVISION")"

mkdir -p "$ARCLA_CHROMIUM_DIR"
cd "$ARCLA_CHROMIUM_DIR"

if [ ! -d depot_tools ]; then
  git clone https://chromium.googlesource.com/chromium/tools/depot_tools.git
fi
git -C depot_tools fetch --quiet origin
git -C depot_tools checkout --quiet "$depot_rev"
(cd depot_tools && ./ensure_bootstrap)

# Keep the Windows dependencies if win-toolchain.sh has added them.
targets='"linux"'
if grep -qs '^target_os = .*"win"' .gclient; then
  targets='"linux", "win"'
  export DEPOT_TOOLS_WIN_TOOLCHAIN=0
fi

cat > .gclient <<EOF
solutions = [
  {
    "name": "src",
    "url": "https://chromium.googlesource.com/chromium/src.git@refs/tags/$version",
    "managed": False,
    "custom_deps": {},
    "custom_vars": {"checkout_nacl": False, "checkout_pgo_profiles": False},
  },
]
target_os = [$targets]
EOF

# gclient leaves an existing unmanaged checkout where it is, so move it to
# the pinned tag here when VERSION has changed.
src_version() {
  sed 's/.*=//' src/chrome/VERSION | paste -sd.
}
if [ -d src/.git ] && [ "$(src_version)" != "$version" ]; then
  if [ -n "$(git -C src status --porcelain --untracked-files=no)" ]; then
    echo "src has local changes; revert them before moving to $version" >&2
    exit 1
  fi
  git -C src fetch --depth 1 origin "refs/tags/$version"
  git -C src checkout --quiet FETCH_HEAD
fi

gclient sync --no-history --nohooks --shallow -j 8
if [ "$(src_version)" != "$version" ]; then
  echo "src is at $(src_version), expected $version" >&2
  exit 1
fi
gclient runhooks
echo "Chromium $version is in $ARCLA_CHROMIUM_DIR/src"
