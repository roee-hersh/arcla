#!/usr/bin/env bash
# check-update-on-mac.sh TEST-DIR DMG OUT-DIR: install an older Arcla on a real Mac (Apple Silicon),
# let Firefox's updater update it from a feed served on this Mac, and check the result. The release
# workflow's job "test on a Mac" runs it after check-on-mac.sh (docs/updates.md, "Updates on a Mac").
#
# TEST-DIR is what make-mac-update-test.sh made (old-app.tgz, feed/, ids.txt); DMG is the same
# build's .dmg, the app a fresh install gets.
# 1. Unpacks the old app, checks its signature, and points it at the feed with the macOS policy
#    AppUpdateURL (written to /Library/Preferences with sudo, removed again at the end).
# 2. Runs test/update_mac.py with a window: check, download, Restart, Arcla back with its tab.
# 3. The updated app: codesign --verify --deep --strict and macsign.py verify must pass, and it must
#    be the .dmg's app file for file (so the update left nothing of the old build and added nothing).
# 4. smoke.py on the updated app, headless.
# 5. Gatekeeper: what is left of the mark macOS puts on downloads (update_mac.py marks the old app
#    while it runs), and what spctl, syspolicy_check and a
#    first open say about a copy of the updated app marked as downloaded, next to the same for the
#    .dmg's app. Anything worse than for the fresh app fails.
# Not covered, and not possible here: whether macOS asks again before opening an updated app on a
# person's Mac where Arcla was allowed once (see docs/updates.md).
# OUT-DIR gets everything it records; summary.md says what happened.
set -uo pipefail
[ $# -eq 3 ] && [ -f "$1/ids.txt" ] && [ -f "$2" ] || { sed -n '2,20s/^# \{0,1\}//p' "$0" >&2; exit 2; }
test_dir="$(cd "$1" && pwd)"
dmg="$2"
mkdir -p "$3"
out="$(cd "$3" && pwd)"
layer="$(cd "$(dirname "$0")/.." && pwd)"
summary="$out/summary.md"
failed=0
say() { echo "$*" | tee -a "$summary"; }
fail() { say "- **FAILED:** $*"; failed=1; }
quote() { echo '```' >> "$summary"; cat "$1" >> "$summary"; echo '```' >> "$summary"; }
. "$(dirname "$0")/mac-limit.sh"
ids() { sed -n "s/^$1=//p" "$test_dir/ids.txt"; }

: > "$summary"
say "## An update on a Mac"
[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || { fail "this is $(uname -s) $(uname -m), not a Mac with Apple Silicon"; exit 1; }
say "- macOS $(sw_vers -productVersion) ($(sw_vers -buildVersion)); Arcla $(ids version): build $(ids old) updated to build $(ids build) (the feed says $(ids feed))"
limit 1 sh -c 'sleep 30 & wait' 2> /dev/null
[ $? = 124 ] || { fail "the time limit on steps does not work on this Mac"; exit 1; }

# The real path: /var (mktemp's) is a link to /private/var, and Firefox keeps an app's updates in a
# folder named after the path it was started from. Started again after an update, by LaunchServices,
# the app gets its real path, so started through the link it would not find its own update.
work="$(cd "$(mktemp -d)" && pwd -P)"
mount="$work/mount"
bundle="$(ids bundle)"
[[ "$bundle" =~ ^[A-Za-z0-9.-]+$ ]] || { fail "unexpected bundle id '$bundle' in ids.txt"; exit 1; }
policy="/Library/Preferences/$bundle"
cleanup() {
  limit 60 hdiutil detach "$mount" -force > /dev/null 2>&1
  sudo defaults delete "$policy" > /dev/null 2>&1
  pkill -f "$work/.*/Arcla\.app/Contents/MacOS/arcla" > /dev/null 2>&1
  rm -rf "$work"
}
trap cleanup EXIT

# The fresh app, from the .dmg, to compare with.
mkdir -p "$mount" "$work/fresh" "$work/install" "$work/download-fresh" "$work/download-updated" "$work/open-updated"
limit 120 hdiutil attach "$dmg" -nobrowse -readonly -mountpoint "$mount" > "$out/hdiutil.txt" 2>&1 || { fail "macOS cannot mount the .dmg"; exit 1; }
limit 120 ditto "$mount/Arcla.app" "$work/fresh/Arcla.app" || { fail "could not copy Arcla.app out of the .dmg"; exit 1; }
limit 60 hdiutil detach "$mount" > /dev/null 2>&1
fresh="$work/fresh/Arcla.app"

# 1. The old app, installed where its user can write (as an app dragged to Applications is).
app="$work/install/Arcla.app"
limit 120 tar -xzpf "$test_dir/old-app.tgz" -C "$work/install" || { fail "could not unpack the old app"; exit 1; }
if limit 300 codesign --verify --deep --strict --verbose=2 "$app" > "$out/codesign-old.txt" 2>&1; then
  say "- The old app: \`codesign --verify --deep --strict\` valid"
else
  fail "the old app's signature is not valid (codesign-old.txt)"; quote "$out/codesign-old.txt"
fi
port="$(ids port)"
sudo defaults write "$policy" EnterprisePoliciesEnabled -bool true &&
  sudo defaults write "$policy" AppUpdateURL -string "http://127.0.0.1:$port/update-mac.xml" ||
  { fail "could not write the policy $policy"; exit 1; }
say "- The old app is pointed at the feed on this Mac by the policy AppUpdateURL in $policy.plist"

# 2. The update itself.
if limit 1200 python3 "$layer/test/update_mac.py" "$app" "$test_dir/feed" "$test_dir/ids.txt" --port "$port" --out "$out" > "$out/update_mac.txt" 2>&1; then
  say "- \`update_mac.py\` (with a window): passed. The card said Update ready; Restart closed Arcla, the updater installed the update and Arcla came back by itself with its tab; the updater's history says succeeded; the old build's pref file is gone and BuildID on disk is $(ids build)."
else
  fail "\`update_mac.py\` failed; its last lines:"; tail -30 "$out/update_mac.txt" > "$out/update_mac-tail.txt"; quote "$out/update_mac-tail.txt"
fi
sudo defaults delete "$policy" > /dev/null 2>&1
pkill -f "$app/Contents/MacOS/arcla" > /dev/null 2>&1

# 3. The updated app's signature, and its files against the .dmg's.
if limit 300 codesign --verify --deep --strict --verbose=2 "$app" > "$out/codesign-updated.txt" 2>&1; then
  say "- The updated app: \`codesign --verify --deep --strict\` valid ($(grep -c 'validated' "$out/codesign-updated.txt") nested parts validated)"
else
  fail "\`codesign --verify --deep --strict\` refuses the updated app"; quote "$out/codesign-updated.txt"
fi
limit 60 codesign --display --verbose=4 "$app" > "$out/codesign-display-updated.txt" 2>&1
limit 60 codesign --display --verbose=4 "$fresh" > "$out/codesign-display-fresh.txt" 2>&1
cdhash() { sed -n 's/^CDHash=//p' "$1"; }
if [ -n "$(cdhash "$out/codesign-display-updated.txt")" ] && [ "$(cdhash "$out/codesign-display-updated.txt")" = "$(cdhash "$out/codesign-display-fresh.txt")" ]; then
  say "- Its signature is the fresh app's: CDHash $(cdhash "$out/codesign-display-updated.txt"), $(grep '^Signature=' "$out/codesign-display-updated.txt")"
else
  fail "the updated app's CDHash is not the fresh app's (codesign-display-updated.txt, codesign-display-fresh.txt)"
fi
if limit 120 python3 "$layer/scripts/macsign.py" verify "$app" --adhoc-hardened > "$out/macsign-updated.txt" 2>&1; then
  say "- \`macsign.py verify\` agrees: $(tail -1 "$out/macsign-updated.txt" | sed 's/^[^:]*: //')"
else
  fail "\`macsign.py verify\` refuses the updated app"; quote "$out/macsign-updated.txt"
fi
if limit 120 diff -r "$fresh" "$app" > "$out/diff-fresh-updated.txt" 2>&1; then
  say "- The updated app is the .dmg's app file for file (\`diff -r\`: no difference)"
else
  fail "the updated app differs from the .dmg's app (diff-fresh-updated.txt)"; head -20 "$out/diff-fresh-updated.txt" > "$out/diff-head.txt"; quote "$out/diff-head.txt"
fi

# 4. It still works.
if MOZ_HEADLESS=1 limit 420 python3 "$layer/test/smoke.py" "$app/Contents/MacOS/arcla" --out "$out/smoke-updated" > "$out/smoke-updated.txt" 2>&1; then
  say "- \`smoke.py\` on the updated app (headless): passed"
else
  fail "\`smoke.py\` on the updated app failed; its last lines:"; tail -25 "$out/smoke-updated.txt" > "$out/smoke-tail.txt"; quote "$out/smoke-tail.txt"
fi

# 5. Gatekeeper. First: does the updated app carry the mark macOS puts on downloads? The updater
# replaces Contents and keeps the Arcla.app folder, so the folder's own attributes are listed too.
{ echo "Arcla.app (the folder):"; xattr -l "$app" 2>&1 || true; } > "$out/xattr-app-folder.txt"
xattr -lr "$app" 2> /dev/null | grep 'com.apple.quarantine' > "$out/quarantine-after-update.txt"
marked="$(grep -c . "$out/quarantine-after-update.txt")"
before="$(sed -n 's/^ *marked as downloaded: \([0-9]*\) .*/\1/p' "$out/update_mac.txt")"
if [ "$marked" = 0 ]; then
  say "- The old app was marked as downloaded (com.apple.quarantine on ${before:-?} files and folders) while it ran; after the update and the restart nothing of the app carries the mark: Firefox's updater removes it when it starts Arcla again. macOS asks before opening only an app that carries it."
else
  say "- After the update $marked file(s) or folder(s) still carry com.apple.quarantine (quarantine-after-update.txt): macOS will treat the app as a download, as it does a fresh install."
fi
# Then a copy of each, marked as a browser marks a download: what Gatekeeper says, side by side.
mark="0081;$(printf '%x' "$(date +%s)");Safari;$(uuidgen)"
broken='damaged|invalid signature|has been modified|have been modified|sealed resource|not signed at all|bundle format|invalid Info.plist|code object is not signed'
for which in fresh updated; do
  src="$fresh"; [ "$which" = updated ] && src="$app"
  copy="$work/download-$which/Arcla.app"
  limit 120 ditto "$src" "$copy"
  xattr -rw com.apple.quarantine "$mark" "$copy"
  {
    echo "\$ spctl --assess --type execute -vv Arcla.app"
    limit 120 spctl --assess --type execute -vv "$copy" 2>&1; echo "exit code $?"
    if command -v syspolicy_check > /dev/null; then
      echo "\$ syspolicy_check distribution Arcla.app"
      limit 300 syspolicy_check distribution "$copy" 2>&1; echo "exit code $?"
    fi
  } | sed "s|$work/download-$which/||g" > "$out/gatekeeper-$which.txt"
done
say "- Gatekeeper on a copy of the updated app marked as downloaded:"
quote "$out/gatekeeper-updated.txt"
if grep -Eiq "$broken" "$out/gatekeeper-updated.txt"; then
  fail "Gatekeeper calls the updated app broken: $(grep -Ei "$broken" "$out/gatekeeper-updated.txt" | head -3 | tr '\n' ' ')"
elif diff -q "$out/gatekeeper-fresh.txt" "$out/gatekeeper-updated.txt" > /dev/null; then
  say "- That is word for word what it says about the .dmg's app marked the same way (gatekeeper-fresh.txt)."
else
  # The same verdict in other words is not worse; a different verdict is.
  verdict() { grep -E '^exit code|rejected|accepted' "$1" | sort; }
  if [ "$(verdict "$out/gatekeeper-fresh.txt")" = "$(verdict "$out/gatekeeper-updated.txt")" ]; then
    say "- Same verdicts and exit codes as for the .dmg's app (gatekeeper-fresh.txt), in other words:"
    diff "$out/gatekeeper-fresh.txt" "$out/gatekeeper-updated.txt" > "$out/gatekeeper-diff.txt"; quote "$out/gatekeeper-diff.txt"
  else
    fail "Gatekeeper answers differently for the updated app than for the .dmg's app (gatekeeper-fresh.txt, gatekeeper-updated.txt)"
  fi
fi
# A first open of the updated copy marked as downloaded, as check-on-mac.sh does for the .dmg's app.
unopened="$work/open-updated/Arcla.app"
limit 120 ditto "$app" "$unopened"
xattr -rw com.apple.quarantine "$mark" "$unopened"
started="$(date '+%Y-%m-%d %H:%M:%S')"
open "$unopened" > "$out/first-open-updated.txt" 2>&1 &
opener=$!
sleep 30
limit 30 screencapture -x "$out/first-open-updated.png" 2> /dev/null || echo "no picture: screencapture failed" >> "$out/first-open-updated.txt"
kill "$opener" > /dev/null 2>&1
limit 90 log show --start "$started" --style compact \
  --predicate '(process == "syspolicyd" OR process == "CoreServicesUIAgent" OR process == "amfid" OR process == "launchservicesd") AND eventMessage CONTAINS[c] "arcla"' \
  2> /dev/null | sed "s|$work/open-updated/||g" | tail -60 >> "$out/first-open-updated.txt"
pkill -f 'open-updated/Arcla\.app/Contents/MacOS/arcla' > /dev/null 2>&1
killall CoreServicesUIAgent > /dev/null 2>&1
if grep -Eiq 'is damaged|damaged and can' "$out/first-open-updated.txt"; then
  fail "the system log says macOS called the updated app, marked as downloaded, damaged (first-open-updated.txt)"
elif grep -q 'adhoc signed or signed by an unknown certificate chain' "$out/first-open-updated.txt"; then
  say "- Opening that copy: macOS held it back for the same reason as a fresh download (\"adhoc signed or signed by an unknown certificate chain\"), not as damaged. first-open-updated.png is the screen 30 seconds later."
else
  say "- Opening that copy: the system log has no line holding it back and none calling it damaged. Look at first-open-updated.png and first-open-updated.txt."
fi

[ "$failed" = 0 ] && say "- **Result: passed.** Not covered: whether macOS asks again before opening the updated app on a Mac where a person allowed Arcla once (docs/updates.md)."
exit "$failed"
