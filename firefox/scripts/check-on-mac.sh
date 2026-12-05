#!/usr/bin/env bash
# check-on-mac.sh DMG OUT-DIR: try a built Arcla .dmg on a real Mac (Apple Silicon). The release
# workflow runs it on a GitHub-hosted Mac (docs/updates.md, "Tested on a Mac by the release workflow").
#
# 1. Mounts the .dmg, copies Arcla.app out, and has Apple's codesign verify it (deep, strict), and
#    macsign.py too. Either one failing fails the run.
# 2. Marks a copy as downloaded, the way a browser does, and records what Gatekeeper says about it
#    (spctl, and syspolicy_check where macOS has it). The app is ad-hoc signed and not notarized,
#    so Gatekeeper rejects it: that is expected until there is a Developer ID. An answer that says
#    the signature is broken or the app damaged fails the run.
# 3. Clears the mark with "xattr -cr", as the release notes tell people to, starts the app and runs
#    smoke.py, update.py and adblock.py (uBlock Origin installed into a new profile, blocking, its
#    switches) on it, headless, each on a new profile. A failing test fails the run.
# 4. Starts it once more with a window and takes a picture of the screen.
# 5. Opens another copy marked as downloaded, as a person would, and takes pictures of the screen
#    and the system log's lines about it. A log that calls the app damaged fails the run.
# Everything it records goes to OUT-DIR; summary.md there says what happened.
# Not covered: a person clicking through the first-open prompts.
set -uo pipefail
[ $# -eq 2 ] && [ -f "$1" ] || { sed -n '2,18s/^# \{0,1\}//p' "$0" >&2; exit 2; }
dmg="$1"
mkdir -p "$2"
out="$(cd "$2" && pwd)"
layer="$(cd "$(dirname "$0")/.." && pwd)"
summary="$out/summary.md"
failed=0
say() { echo "$*" | tee -a "$summary"; }
fail() { say "- **FAILED:** $*"; failed=1; }
quote() { echo '```' >> "$summary"; cat "$1" >> "$summary"; echo '```' >> "$summary"; }
# limit SECONDS COMMAND...: stop the command, and whatever it started, if it takes longer, and say
# so (macOS has no "timeout"). Nothing here may wait for a click nobody will make: a step that
# hangs must fail by name within minutes, not run into the job's time limit.
limit() {
  perl -e '
    my $seconds = shift;
    my $pid = fork;
    if (!$pid) { setpgrp(0, 0); exec @ARGV or exit 127; }
    $SIG{ALRM} = sub {
      kill "KILL", -$pid;
      print STDERR "STOPPED after $seconds seconds without finishing: @ARGV
";
      exit 124;
    };
    alarm $seconds;
    waitpid $pid, 0;
    exit($? & 127 ? 128 + ($? & 127) : $? >> 8);
  ' "$@"
}

: > "$summary"
say "## Arcla on a Mac"
[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || { fail "this is $(uname -s) $(uname -m), not a Mac with Apple Silicon"; exit 1; }
say "- macOS $(sw_vers -productVersion) ($(sw_vers -buildVersion)), $(uname -m), $(basename "$dmg")"

# The limits are what keeps a hang from looking like a slow run: try one before relying on them.
limit 1 sh -c 'sleep 30 & wait' 2> /dev/null
[ $? = 124 ] || { fail "the time limit on steps does not work on this Mac"; exit 1; }

work="$(mktemp -d)"
mount="$work/mount"
cleanup() {
  limit 60 hdiutil detach "$mount" -force > /dev/null 2>&1
  rm -rf "$work"
}
trap cleanup EXIT

# 1. The app as it is in the .dmg.
mkdir "$mount" "$work/clean" "$work/download" "$work/first-open"
if ! limit 120 hdiutil attach "$dmg" -nobrowse -readonly -mountpoint "$mount" > "$out/hdiutil.txt" 2>&1; then
  fail "macOS cannot mount the .dmg"; quote "$out/hdiutil.txt"; exit 1
fi
[ -d "$mount/Arcla.app" ] || { fail "no Arcla.app in the .dmg"; exit 1; }
for copy in clean download first-open; do
  limit 120 ditto "$mount/Arcla.app" "$work/$copy/Arcla.app" || { fail "could not copy Arcla.app out of the .dmg"; exit 1; }
done
limit 60 hdiutil detach "$mount" > /dev/null 2>&1
app="$work/clean/Arcla.app"

if limit 300 codesign --verify --deep --strict --verbose=2 "$app" > "$out/codesign-verify.txt" 2>&1; then
  say "- \`codesign --verify --deep --strict\`: valid ($(grep -c 'validated' "$out/codesign-verify.txt") nested parts validated)"
else
  fail "\`codesign --verify --deep --strict\` refuses the app"; quote "$out/codesign-verify.txt"
fi
limit 60 codesign --display --verbose=4 --entitlements - "$app" > "$out/codesign-display.txt" 2>&1
grep -q '^Signature=adhoc' "$out/codesign-display.txt" && grep -q 'flags=.*runtime' "$out/codesign-display.txt" ||
  fail "codesign does not show an ad-hoc signature with the hardened runtime (codesign-display.txt)"
if limit 120 python3 "$layer/scripts/macsign.py" verify "$app" --adhoc-hardened > "$out/macsign-verify.txt" 2>&1; then
  say "- \`macsign.py verify\` agrees: $(tail -1 "$out/macsign-verify.txt" | sed 's/^[^:]*: //')"
else
  fail "\`macsign.py verify\` refuses the app that codesign was asked about"; quote "$out/macsign-verify.txt"
fi

# 2. The same app as a download. What a browser writes: flags; time in hex; its name; an id.
downloaded="$work/download/Arcla.app"
mark="0081;$(printf '%x' "$(date +%s)");Safari;$(uuidgen)"
xattr -rw com.apple.quarantine "$mark" "$downloaded"
xattr -rw com.apple.quarantine "$mark" "$work/first-open/Arcla.app"
xattr -p com.apple.quarantine "$downloaded" > /dev/null 2>&1 || fail "could not mark the copy as downloaded"
# Words macOS uses for a signature it cannot use at all, as against one it only does not trust.
broken='damaged|invalid signature|has been modified|have been modified|sealed resource|not signed at all|bundle format|invalid Info.plist|code object is not signed'
spctl --status > "$out/gatekeeper.txt" 2>&1
echo "\$ spctl --assess --type execute -vv Arcla.app" >> "$out/gatekeeper.txt"
limit 120 spctl --assess --type execute -vv "$downloaded" >> "$out/gatekeeper.txt" 2>&1
echo "exit code $?" >> "$out/gatekeeper.txt"
if command -v syspolicy_check > /dev/null; then
  echo "\$ syspolicy_check distribution Arcla.app" >> "$out/gatekeeper.txt"
  limit 300 syspolicy_check distribution "$downloaded" >> "$out/gatekeeper.txt" 2>&1
  echo "exit code $?" >> "$out/gatekeeper.txt"
else
  echo "(no syspolicy_check on this macOS)" >> "$out/gatekeeper.txt"
fi
sed -i '' "s|$work/download/||g" "$out/gatekeeper.txt"
say "- Gatekeeper on the copy marked as downloaded:"
quote "$out/gatekeeper.txt"
if grep -Eiq "$broken" "$out/gatekeeper.txt"; then
  fail "Gatekeeper calls the app broken, not just unknown: $(grep -Ei "$broken" "$out/gatekeeper.txt" | head -3 | tr '\n' ' ')"
elif grep -q 'accepted' "$out/gatekeeper.txt"; then
  say "- Gatekeeper accepts it."
else
  say "- Rejected because nobody Apple knows signed and notarized it, which is expected until there is a Developer ID (issue #35). Nothing in the answer says the app is damaged or its signature invalid."
fi
# 3. After "xattr -cr", as the release notes say: run it.
xattr -cr "$downloaded"
binary="$downloaded/Contents/MacOS/arcla"
if limit 60 "$binary" --version > "$out/version.txt" 2>&1; then
  say "- It runs: \`$(head -1 "$out/version.txt")\`"
else
  fail "the program does not start (version.txt)"; quote "$out/version.txt"
fi
for script in smoke update adblock; do
  if MOZ_HEADLESS=1 limit 420 python3 "$layer/test/$script.py" "$binary" --out "$out/$script" > "$out/$script.txt" 2>&1; then
    say "- \`$script.py\` (headless): passed"
  else
    fail "\`$script.py\` (headless) failed; its last lines:"; tail -25 "$out/$script.txt" > "$out/$script-tail.txt"; quote "$out/$script-tail.txt"
  fi
done

# 4. With a window, for a picture of the real thing.
if limit 120 python3 - "$layer/test" "$binary" "$out/window.png" > "$out/window.txt" 2>&1 <<'PY'
import sys, time
sys.path.insert(0, sys.argv[1])
from marionette import launch, close, capture_screen
proc, client, profile = launch(sys.argv[2])
try:
    time.sleep(8)
    if proc.poll() is not None:
        sys.exit("Arcla exited by itself with code %s" % proc.returncode)
    if not capture_screen(sys.argv[3]):
        sys.exit("screencapture failed")
finally:
    close(proc, client, profile)
PY
then
  say "- Started with a window and stayed up; picture of the screen: window.png"
else
  fail "starting it with a window (window.txt)"; quote "$out/window.txt"
fi

# 5. Last, so that its prompt is in nobody's way: what a person sees on first open. A picture and
# the system log; nobody is there to click.
unopened="$work/first-open/Arcla.app"
started="$(date '+%Y-%m-%d %H:%M:%S')"
# "open" does not return while macOS shows its prompt, so it runs beside this script.
open "$unopened" > "$out/first-open.txt" 2>&1 &
opener=$!
# macOS first shows "Verifying ...", then its answer: one picture early, one after a minute.
sleep 15
limit 30 screencapture -x "$out/first-open-15s.png" 2> /dev/null || echo "no picture after 15 seconds: screencapture failed" >> "$out/first-open.txt"
sleep 45
limit 30 screencapture -x "$out/first-open.png" 2> /dev/null || echo "no picture after a minute: screencapture failed" >> "$out/first-open.txt"
kill "$opener" > /dev/null 2>&1
limit 90 log show --start "$started" --style compact \
  --predicate '(process == "syspolicyd" OR process == "CoreServicesUIAgent" OR process == "amfid" OR process == "launchservicesd") AND eventMessage CONTAINS[c] "arcla"' \
  2> /dev/null | sed "s|$work/first-open/||g" | tail -60 >> "$out/first-open.txt"
# What macOS decided is in its log, not in the process list: it runs a downloaded app from another
# folder (App Translocation) and keeps the process waiting while its prompt is up.
held='adhoc signed or signed by an unknown certificate chain'
{ echo "Processes of Arcla a minute after opening it:"; pgrep -fl 'Arcla\.app/Contents/MacOS/arcla' || echo "(none)"; } >> "$out/first-open.txt"
if grep -q "$held" "$out/first-open.txt"; then
  say "- Opening the downloaded copy: macOS held it back, as expected for an app that is not notarized (system log: \"The file is $held\"). It has to be allowed once in System Settings. first-open.png is the screen a minute after opening it; first-open.txt has the log."
else
  say "- Opening the downloaded copy: the system log has no line holding it back. Look at first-open.png (the screen a minute after opening it) and first-open.txt for what macOS did."
fi
pkill -f 'Arcla\.app/Contents/MacOS/arcla' > /dev/null 2>&1
grep -Eiq 'is damaged|damaged and can' "$out/first-open.txt" && fail "the system log says macOS called the downloaded app damaged (first-open.txt)"
killall CoreServicesUIAgent > /dev/null 2>&1

[ "$failed" = 0 ] && say "- **Result: passed.** Not covered: a person clicking through the first-open prompts."
exit "$failed"
