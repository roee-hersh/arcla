#!/usr/bin/env python3
"""A real update of the macOS app, installed by Firefox's updater (docs/updates.md, "Updates on a Mac").

  update_mac.py APP FEED-DIR IDS [--out DIR] [--port PORT]

APP is the "old" Arcla.app that make-mac-update-test.sh made, unpacked and already pointed at
http://127.0.0.1:PORT/update-mac.xml by policy (check-update-on-mac.sh writes the macOS policy);
FEED-DIR is served there; IDS is that script's ids.txt. With a window, on a new profile:
1. Before: the old app runs (arcla.updateTest is "old"). While it runs, every file of it is marked as
   downloaded (com.apple.quarantine), as an app from a .dmg is; check-update-on-mac.sh looks afterwards
   at what is left of the mark.
2. Arcla's check at start asks the updater (it is started here only if that did not ask); the updater
   checks, downloads, checks the update file's signature and puts the update together beside the
   app; the card says "Update ready", Arcla X.Y.Z.
3. Restart: Arcla closes, the updater replaces the app, and Arcla comes back on its own with the tab
   it had open; the card is gone; the updater's history says the update succeeded; the old build's
   pref file is gone (so the files now running are the new build's) and BuildID on disk is the
   build's.
What the app looks like on disk afterwards (signature, files, Gatekeeper) is check-update-on-mac.sh's.
macOS only. Nothing is asked of a real website. Screenshots go to DIR (default test/out).
"""
import argparse
import functools
import http.server
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, capture_screen, Marionette  # noqa: E402
from update_e2e import CARD, UPDATES, Quiet  # noqa: E402

PREF = "return Services.prefs.getStringPref('arcla.updateTest', '(none)')"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("app")
    ap.add_argument("feed")
    ap.add_argument("ids")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args()
    if sys.platform != "darwin":
        sys.exit("update_mac.py is for macOS")
    # Its real path: Firefox keeps an app's updates in a folder named after the path it was started
    # from, and after an update LaunchServices starts it again by its real path (/private/var, not /var).
    args.app = os.path.realpath(args.app)
    ids = dict(line.strip().split("=", 1) for line in open(args.ids) if "=" in line)
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), functools.partial(Quiet, directory=args.feed))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    problems = []

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(text)
        return ok

    def shot(m, name):
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, name))

    def on_disk():
        with open(os.path.join(args.app, "Contents", "Resources", "application.ini")) as f:
            build = re.search(r"^BuildID=(\d+)", f.read(), re.M).group(1)
        return build, os.path.exists(os.path.join(args.app, ids["marker"]))

    binary = os.path.join(args.app, "Contents", "MacOS", "arcla")
    # Marionette turns updates off unless told otherwise.
    proc, m, profile = launch(binary, prefs={"app.update.disabledForTesting": False})
    updroot = None
    try:
        m.chrome()
        m.wait("return window.Arcla?._ready", what="Arcla", timeout=90)
        print("1. Before the update", flush=True)
        before = (m.js(PREF), on_disk(), m.js("return Services.policies.getActivePolicies()?.AppUpdateURL || null"))
        print("   arcla.updateTest:", before[0], "| on disk:", before[1], "| AppUpdateURL:", before[2], flush=True)
        check(before[0] == "old", f"the old app's pref file is not in use: {before[0]}")
        check(before[1] == (ids["old"], True), f"the old app on disk is not the old build: {before[1]}")
        check(str(before[2]).startswith(f"http://127.0.0.1:{args.port}/"), f"the policy does not point at the test feed: {before[2]}")
        count = m.js_async(UPDATES)["count"]
        updroot = m.js("return Services.dirsvc.get('UpdRootD', Ci.nsIFile).path")
        print("   the updater's folder:", updroot, flush=True)

        print("2. Check, download and get the update ready", flush=True)
        # Arcla asks Firefox's updater about 10 s after a start (docs/updates.md, "When it checks"); a new
        # profile has never checked, so it asks. Only if it did not is the check started here.
        start_check = m.wait("return Arcla._updateStartCheck", what="Arcla's check at start", timeout=60)
        print("   Arcla's check at start:", start_check, flush=True)
        check_here = """const { AppUpdater } = ChromeUtils.importESModule("resource://gre/modules/AppUpdater.sys.mjs");
                        new AppUpdater().check();"""
        card_up = CARD.replace("return {", "return c.hidden ? null : {")
        if start_check != "asked":
            m.js(check_here)
            m.wait(card_up, what="the update card", timeout=300)
        else:
            try:
                m.wait(card_up, what="the update card", timeout=150)
            except Exception as e:
                # Asked, but nothing came of it (a failed first request, say): one check from here.
                print("   no card after Arcla's check at start, checking once more:", e, flush=True)
                m.js(check_here)
                m.wait(card_up, what="the update card", timeout=300)
        card = m.js(CARD)
        updates = m.js_async(UPDATES)
        print("   card:", card, "| updates:", updates, flush=True)
        shot(m, "update-1-ready.png")
        capture_screen(os.path.join(args.out, "update-1-ready-screen.png"))
        if not check(card["title"] == "Update ready" and card["go"] == "Restart", f"wrong card: {card}"):
            last = updates.get("last") or {}
            check(False, f"the update did not get ready: {updates} (updater error {last.get('error')})")
            return finish(server, problems)
        check((updates.get("ready") or {}).get("buildID") == ids["feed"], f"no update ready: {updates}")
        detail = m.js("return document.querySelector('#arcla-update .detail').textContent")
        check(detail.startswith(f"Arcla {ids['version']}"), f"the card does not name Arcla {ids['version']}: {detail}")

        print("3. Restart, and Arcla comes back updated", flush=True)
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab('data:text/html,<title>Kept across the update</title>kept')")
        m.wait("return gBrowser.selectedTab.label == 'Kept across the update'", what="the test tab")
        port = m.js("return Services.prefs.getIntPref('marionette.port')")
        # As on a person's Mac, where the app came from a download: every file carries the mark macOS
        # puts on downloads. Set while it runs, so starting it here never waits for Gatekeeper.
        mark = "0081;%x;Safari;%s" % (int(time.time()), subprocess.run(["uuidgen"], capture_output=True, text=True).stdout.strip())
        subprocess.run(["xattr", "-rw", "com.apple.quarantine", mark, args.app], check=True)
        check(marked(args.app) > 0, "could not mark the old app as downloaded")
        print(f"   marked as downloaded: {marked(args.app)} files and folders", flush=True)
        # From now on the feed offers nothing, as the real feed would once this version is installed: the
        # test feed's buildID is not the build's (make-mac-update-test.sh), so it would be offered again.
        empty = os.path.join(args.out, "empty-feed")
        os.makedirs(empty, exist_ok=True)
        with open(os.path.join(empty, "update-mac.xml"), "w") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<updates></updates>\n')
        server.RequestHandlerClass = functools.partial(Quiet, directory=empty)
        try:
            m.js("document.querySelector('#arcla-update .go').click()")
        except Exception:
            pass  # the browser may close before it answers
        try:
            proc.wait(timeout=90)
        except subprocess.TimeoutExpired:
            check(False, "Arcla did not close for the update")
        # The updater starts Arcla again with the same arguments and profile, so on the same port.
        m = None
        try:
            m = Marionette(port=port, timeout=180)
        except Exception as e:
            check(False, f"Arcla did not start again after the update: {e}")
            capture_screen(os.path.join(args.out, "update-2-no-restart-screen.png"))
            return finish(server, problems)
        m.chrome()
        m.wait("return window.Arcla?._ready", what="Arcla after the update", timeout=90)
        m.wait("return gBrowser.tabs.some(t => t.label == 'Kept across the update')", what="the tab after the update",
               timeout=30)
        updroot_after = m.js("return Services.dirsvc.get('UpdRootD', Ci.nsIFile).path")
        check(updroot_after == updroot,
              f"Arcla came back with another updater's folder, so it could not find its update: {updroot_after}")
        # Arcla's check at start runs again in the updated app; let it finish before looking at the card.
        print("   Arcla's check at start:", m.wait("return Arcla._updateStartCheck", what="Arcla's check at start",
                                                    timeout=60), flush=True)
        time.sleep(5)
        after = m.js_async(UPDATES)
        print("   updates:", after, "| arcla.updateTest:", m.js(PREF), "| on disk:", on_disk(), flush=True)
        check(not m.js(CARD)["shown"], "the card is still there after the update")
        last = after.get("last") or {}
        check(after["count"] == count + 1 and last.get("state") == "succeeded" and last.get("buildID") == ids["feed"],
              f"the updater's history does not say the update succeeded: {after}")
        check(m.js(PREF) == "(none)", "the old build's pref file is still in use after the update")
        check(on_disk() == (ids["build"], False), f"the files on disk are not the new build's: {on_disk()}")
        print(f"   still marked as downloaded after the update: {marked(args.app)} files and folders", flush=True)
        time.sleep(3)
        shot(m, "update-2-after.png")
        capture_screen(os.path.join(args.out, "update-2-after-screen.png"))
        m.quit()
        time.sleep(3)
    except Exception as e:
        check(False, f"{type(e).__name__}: {e}")
        try:
            capture_screen(os.path.join(args.out, "update-error-screen.png"))
            if m:
                m.quit()
        except Exception:
            pass
    finally:
        if proc.poll() is None:
            proc.kill()
        subprocess.run(["pkill", "-f", binary], check=False)
        shutil.rmtree(profile, ignore_errors=True)
        log = os.path.join(updroot or "", "updates", "last-update.log")
        if updroot and os.path.exists(log):
            shutil.copy(log, os.path.join(args.out, "last-update.log"))
            print("   the updater's log: last-update.log", flush=True)
    return finish(server, problems)


def marked(app):
    """How many files and folders of the app carry com.apple.quarantine."""
    out = subprocess.run(["xattr", "-rl", app], capture_output=True, text=True).stdout
    return sum(1 for line in out.splitlines() if "com.apple.quarantine" in line)


def finish(server, problems):
    server.shutdown()
    if problems:
        print(f"\n{len(problems)} PROBLEM(S)")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nupdate_mac: all checks passed")


if __name__ == "__main__":
    main()
