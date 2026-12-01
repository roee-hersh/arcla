#!/usr/bin/env bash
# run.sh [mozconfig-name] [browser args...]: start the built browser.
. "$(dirname "$0")/env.sh"
name="${1:-linux}"; shift || true
export MOZCONFIG="$LAYER/mozconfigs/$name"
cd "$SRC"
exec ./mach run "$@"
