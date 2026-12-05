# Sourced by the other scripts. Everything large lives in $ARCLA_WORK, outside the repo.
set -euo pipefail
LAYER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../upstream.conf
. "$LAYER/upstream.conf"
# shellcheck source=../ublock.conf
. "$LAYER/ublock.conf"
ARCLA_WORK="${ARCLA_WORK:-$(cd "$LAYER/../.." && pwd)/arcla-firefox}"
SRC="$ARCLA_WORK/firefox-$FIREFOX_VERSION"
UBLOCK_XPI="$ARCLA_WORK/dl/ublock_origin-$UBLOCK_VERSION.xpi"
export MOZBUILD_STATE_PATH="${MOZBUILD_STATE_PATH:-$ARCLA_WORK/mozbuild}"
export ARCLA_WORK
