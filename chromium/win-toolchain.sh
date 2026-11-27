#!/bin/bash
# Set up what a Windows build on Linux needs: Microsoft's C++ libraries and
# Windows SDK, downloaded from Microsoft (about 5 GB while downloading, 3 GB
# kept), and the Windows-only parts of the Chromium checkout.
#
# Running this accepts the Visual Studio licence terms
# (https://go.microsoft.com/fwlink/?LinkId=2086102). The downloaded files are
# Microsoft's and must not be redistributed; they stay in the build directory.
#
# Needs: python3, curl, msitools, cabextract, ciopfs and fuse
# (apt-get install msitools cabextract ciopfs fuse).
set -euo pipefail
source "$(dirname "$0")/env.sh"

# Pinned downloads. vsdownload.py is msvc-wine's downloader for the Visual
# Studio packages; the two NuGet packages are Microsoft's debugger DLLs.
vsdownload_url=https://raw.githubusercontent.com/mstorsjo/msvc-wine/master/vsdownload.py
vsdownload_sha=7b64ac2557a51df6ef8c7670d9cc92abe97509c8d689f3e0e8bb535fcc10e300
dbg_version=20260319.1511.0
dbgeng_sha=875678516f9ceed4a1c8b9b106d165106fcaa38723ad7c584c47b95b231600de
symsrv_sha=8d24440267581038de0101b36c0d75daf7f063d86f3d6adca61038c236df7ce7
sdk_version=10.0.28000

for tool in python3 curl msiextract cabextract ciopfs; do
  command -v "$tool" >/dev/null || { echo "missing $tool" >&2; exit 1; }
done

work="$ARCLA_CHROMIUM_DIR/wintc"
mkdir -p "$work/tools" "$work/dbg"

fetch() {  # fetch <url> <file> <sha256>
  [ -f "$2" ] && echo "$3  $2" | sha256sum --check --status && return
  curl -fsSL --max-time 600 -o "$2" "$1"
  echo "$3  $2" | sha256sum --check --status || {
    echo "$1 does not match its pinned checksum" >&2
    rm -f "$2"
    exit 1
  }
}

arcla_win_mount
toolchain="$ARCLA_WIN_FILES/arcla_vs2026"

if [ ! -f "$toolchain/VS_VERSION" ]; then
  fetch "$vsdownload_url" "$work/tools/vsdownload.py" "$vsdownload_sha"
  for package in dbgeng symsrv; do
    sha_var="${package}_sha"
    name="microsoft.debugging.platform.$package"
    fetch "https://api.nuget.org/v3-flatcontainer/$name/$dbg_version/$name.$dbg_version.nupkg" \
      "$work/dbg/$package.nupkg" "${!sha_var}"
    rm -rf "$work/dbg/$package"
    python3 -I -m zipfile -e "$work/dbg/$package.nupkg" "$work/dbg/$package"
  done

  python3 -I "$work/tools/vsdownload.py" --accept-license \
    --dest "$work/msvc" --cache "$work/cache" \
    --architecture x64 x86 --host-arch x64 --with-mfc \
    --sdk-version "$sdk_version"
  rm -rf "$work/cache"

  python3 -I "$ARCLA_REPO/chromium/win/assemble.py" \
    "$work/msvc" "$work/dbg" "$toolchain" "$ARCLA_CHROMIUM_DIR/src"
  rm -rf "$work/msvc"
fi

# Add the Windows-only dependencies to the checkout. With the variable set to
# 0, gclient leaves the toolchain alone instead of asking Google for one.
cd "$ARCLA_CHROMIUM_DIR"
sed -i 's/^target_os = \["linux"\]$/target_os = ["linux", "win"]/' .gclient
grep -q '"win"' .gclient || { echo ".gclient has no target_os line to extend" >&2; exit 1; }
DEPOT_TOOLS_WIN_TOOLCHAIN=0 gclient sync --no-history --nohooks --shallow -j 8
DEPOT_TOOLS_WIN_TOOLCHAIN=0 gclient runhooks
echo "Ready. Build with chromium/build-win.sh"
