#!/usr/bin/env bash
# build.sh [mozconfig-name] [mach build args...]
# Builds $SRC with firefox/mozconfigs/<name> (default: linux).
# "build.sh linux faster" rebuilds only the interface layer after a full build.
. "$(dirname "$0")/env.sh"
name="${1:-linux}"; shift || true
export MOZCONFIG="$LAYER/mozconfigs/$name"
[ -f "$MOZCONFIG" ] || { echo "No mozconfig $MOZCONFIG" >&2; exit 1; }
cd "$SRC"
exec ./mach build "$@"
