# Sourced by the other scripts. Everything large lives in $ARCLA_WORK, outside the repo.
set -euo pipefail
LAYER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../upstream.conf
. "$LAYER/upstream.conf"
ARCLA_WORK="${ARCLA_WORK:-$(cd "$LAYER/../.." && pwd)/arcla-firefox}"
SRC="$ARCLA_WORK/firefox-$FIREFOX_VERSION"
export MOZBUILD_STATE_PATH="${MOZBUILD_STATE_PATH:-$ARCLA_WORK/mozbuild}"
export ARCLA_WORK
