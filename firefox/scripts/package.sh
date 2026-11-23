#!/usr/bin/env bash
# package.sh [mozconfig-name]: produce the distributable archive in the object directory's dist/.
. "$(dirname "$0")/env.sh"
name="${1:-linux}"
export MOZCONFIG="$LAYER/mozconfigs/$name"
cd "$SRC"
./mach package
ls -la "$ARCLA_WORK/obj-$name/dist/" | grep -Ei '\.(tar\.(xz|bz2|gz)|zip|dmg|exe)$' || true
