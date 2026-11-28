#!/bin/bash
# preview-mac.sh [Firefox.app or .dmg]: make the Arcla preview on a Mac and start it.
#
# With no argument it uses ~/Downloads/Firefox <pinned version>.dmg, the file Mozilla's archive gives.
# The copy is ~/arcla-preview/Arcla Preview.app and its profile ~/arcla-preview/profile, so neither
# your Firefox nor your Firefox profile is touched. Run it again after updating the repository:
# the interface files are read from the repository each time the preview starts, but the copy's
# preferences are refreshed only by this script. Never run on the Mac by anyone yet.
set -euo pipefail

if [ "$(uname)" != "Darwin" ]; then
  echo "This script is for macOS. On Windows and Linux run firefox/test/preview.py." >&2
  exit 1
fi

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
pinned="$(sed -n 's/^FIREFOX_VERSION=//p' "$repo/firefox/upstream.conf")"
stock="${1:-$HOME/Downloads/Firefox $pinned.dmg}"
home="${ARCLA_PREVIEW_HOME:-$HOME/arcla-preview}"
app="$home/Arcla Preview.app"
profile="$home/profile"

if [ ! -e "$stock" ]; then
  echo "Not found: $stock" >&2
  echo "Download Firefox $pinned for Mac from" >&2
  echo "  https://archive.mozilla.org/pub/firefox/releases/$pinned/mac/en-US/Firefox%20$pinned.dmg" >&2
  echo "and leave it in Downloads, or give its path: $0 /path/to/Firefox.app" >&2
  exit 1
fi

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
  echo "Python 3.8 or newer is needed. If macOS offered to install the command line developer tools," >&2
  echo "click Install, wait for it to finish, then run this command again." >&2
  exit 1
fi

if pgrep -f "$app/Contents/MacOS/firefox" >/dev/null 2>&1; then
  echo "Arcla Preview is running. Quit it (Cmd+Q) first, then run this command again." >&2
  exit 1
fi

mount=""
cleanup() {
  if [ -n "$mount" ]; then
    hdiutil detach -quiet "$mount" || true
    rmdir "$mount" 2>/dev/null || true
  fi
}
trap cleanup EXIT

if [ "${stock##*.}" = "dmg" ]; then
  mount="$(mktemp -d /tmp/arcla-firefox.XXXXXX)"
  echo "Opening $stock"
  hdiutil attach -quiet -nobrowse -readonly -noautoopen -mountpoint "$mount" "$stock"
  stock=""
  for candidate in "$mount"/*.app; do
    if [ -d "$candidate" ]; then
      stock="$candidate"
      break
    fi
  done
  if [ -z "$stock" ]; then
    echo "No app inside the disk image." >&2
    exit 1
  fi
fi

ini="$stock/Contents/Resources/application.ini"
found="$(sed -n 's/^Version=//p' "$ini" 2>/dev/null | head -n 1)"
if [ "$found" != "$pinned" ]; then
  echo "Warning: this Firefox is ${found:-of unknown version}; Arcla is pinned to $pinned." >&2
  echo "The interface may not work on it. Firefox $pinned is at" >&2
  echo "  https://archive.mozilla.org/pub/firefox/releases/$pinned/mac/en-US/Firefox%20$pinned.dmg" >&2
  if [ -t 0 ]; then
    read -r -p "Press Return to go on anyway, or Ctrl+C to stop. " _
  fi
fi

if [ -e "$app" ]; then
  copied="$(sed -n 's/^Version=//p' "$app/Contents/Resources/application.ini" 2>/dev/null | head -n 1)"
  if [ "$copied" != "$found" ]; then
    echo "The copy in $app is Firefox ${copied:-?}, not $found: making it again (the profile is kept)."
    rm -rf "$app"
  fi
fi

mkdir -p "$home" "$profile"
python3 "$repo/firefox/test/preview.py" "$stock" "$app"

# Opened by itself the app would make a new profile next to your Firefox's, so it is started from
# this file instead, which can be double-clicked in Finder or kept in the Dock.
starter="$home/Start Arcla Preview.command"
{
  echo '#!/bin/bash'
  printf 'open -n -a %q --args --no-remote --profile %q\n' "$app" "$profile"
} > "$starter"
chmod +x "$starter"

echo "Starting Arcla Preview on its own profile: $profile"
echo "Next time, double-click \"$starter\" (or run this command again after updating the repository)."
open -n -a "$app" --args --no-remote --profile "$profile"
