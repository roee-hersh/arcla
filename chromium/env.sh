# Shared settings for the Chromium build scripts. Source it, do not run it.
# ARCLA_CHROMIUM_DIR is the build directory, kept outside the repository
# because the Chromium checkout and its build output need about 60 GB.
ARCLA_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCLA_CHROMIUM_DIR="$(realpath -m "${ARCLA_CHROMIUM_DIR:-$(dirname "$ARCLA_REPO")/chromium-build}")"
ARCLA_OUT="out/Arcla"
export PATH="$ARCLA_CHROMIUM_DIR/depot_tools:$PATH"
export DEPOT_TOOLS_UPDATE=0 DEPOT_TOOLS_METRICS=0 GCLIENT_SUPPRESS_GIT_VERSION_WARNING=1

# Print the Chromium files a patch touches, one per line.
patch_files() {
  git -C "$ARCLA_CHROMIUM_DIR/src" apply --numstat "$1" | cut -f3-
}
