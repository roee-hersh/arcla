#!/usr/bin/env python3
"""A real update, installed by Firefox's updater in a real Windows build (docs/updates.md).

  update_e2e.py DIR [--port PORT] [CASE ...]

DIR is what update_e2e_prep.sh made (pristine.zip, ids.txt, feeds/). For each case (default: all) the build
is unpacked again to DIR/app, pointed at DIR/feeds/CASE by policy, started on a new profile and made to check:
- good, secondary: the card says "Update ready"; Restart installs the update (new BuildID and the extra file on
  disk), Arcla comes back with the tab it had open, and the card is gone.
- badkey, channel, downgrade: the updater refuses the file (error 19 certificate, 22 channel, 23 version), the
  card says "Update couldn't install", and nothing on disk changes.
The running Arcla keeps reporting the old BuildID after the update: Firefox compiles it into the program, and
only the files say it changed. Windows only: the update is a Windows build. The feeds are served here, on 127.0.0.1. Screenshots go to DIR/out.
"""
import argparse
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, Marionette  # noqa: E402

# Firefox's updater error codes (toolkit/mozapps/update/common/updatererrors.h).
REFUSED = {"badkey": 19, "channel": 22, "downgrade": 23}
CASES = ["good", "secondary", *REFUSED]
CARD = """const c = document.getElementById('arcla-update');
  return {shown: !c.hidden, title: c.querySelector('.title').textContent, go: c.querySelector('.go').textContent};"""
UPDATES = """const done = arguments[arguments.length - 1];
  const um = Cc["@mozilla.org/updates/update-manager;1"].getService(Ci.nsIUpdateManager);
  (async () => {
    const f = u => u && {state: u.state, error: u.errorCode, buildID: u.buildID};
    const h = await um.getHistory();
    done({ready: f(await um.getReadyUpdate()), last: f(h[0]), count: h.length});
  })().catch(e => done(String(e)));"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("cases", nargs="*", metavar="CASE")
    args = ap.parse_args()
    unknown = set(args.cases) - set(CASES)
    if unknown:
        ap.error(f"unknown case {', '.join(sorted(unknown))}; the cases are {', '.join(CASES)}")
    ids = dict(line.strip().split("=") for line in open(os.path.join(args.dir, "ids.txt")) if "=" in line)
    out = os.path.join(args.dir, "out")
    os.makedirs(out, exist_ok=True)
    handler = functools.partial(Quiet, directory=os.path.join(args.dir, "feeds"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    problems = []
    for case in args.cases or CASES:
        problems += [f"{case}: {p}" for p in run(case, args, ids, out)]
    server.shutdown()
    if problems:
        print(f"\n{len(problems)} PROBLEM(S)")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nupdate_e2e: all checks passed")


def run(case, args, ids, out):
    problems = []

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(text)

    print(f"{case}", flush=True)
    root = os.path.join(args.dir, "app")
    app = os.path.join(root, "arcla")
    shutil.rmtree(root, ignore_errors=True)
    with zipfile.ZipFile(os.path.join(args.dir, "pristine.zip")) as z:
        z.extractall(root)
    os.makedirs(os.path.join(app, "distribution"))
    with open(os.path.join(app, "distribution", "policies.json"), "w") as f:
        json.dump({"policies": {"AppUpdateURL": f"http://127.0.0.1:{args.port}/{case}/update-win64.xml"}}, f)

    def on_disk():
        text = open(os.path.join(app, "application.ini")).read()
        return re.search(r"^BuildID=(\d+)", text, re.M).group(1), os.path.exists(os.path.join(app, "arcla-update-test.txt"))

    # Marionette turns updates off unless told otherwise.
    proc, m, profile = launch(os.path.join(app, "arcla.exe"), prefs={"app.update.disabledForTesting": False})
    updroot = None
    try:
        m.chrome()
        m.wait("return window.Arcla?._ready", what="Arcla", timeout=60)
        # The updater's history is kept per installed folder, across runs: only a new entry counts.
        before = m.js_async(UPDATES)["count"]
        updroot = m.js("return Services.dirsvc.get('UpdRootD', Ci.nsIFile).path")
        m.js("""const { AppUpdater } = ChromeUtils.importESModule("resource://gre/modules/AppUpdater.sys.mjs");
                new AppUpdater().check();""")
        m.wait(CARD.replace("return {", "return c.hidden ? null : {"), what="the update card", timeout=180)
        card = m.js(CARD)
        updates = m.js_async(UPDATES)
        print("   card:", card, "| updates:", updates, flush=True)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(out, f"{case}-1-card.png"))
        if case in REFUSED:
            check(card["title"] == "Update couldn't install" and card["go"] == "Get it", f"wrong card {card}")
            last = updates.get("last") or {}
            check(updates["count"] == before + 1 and last.get("state") == "failed" and last.get("error") == REFUSED[case],
                  f"the updater did not refuse it with error {REFUSED[case]}: {updates}")
            m.quit()
            proc.wait(timeout=30)
            check(on_disk() == (ids["old"], False), f"the installed files changed: {on_disk()}")
            return problems
        check(card["title"] == "Update ready" and card["go"] == "Restart", f"wrong card {card}")
        check((updates.get("ready") or {}).get("buildID") == ids["new"], f"no update ready: {updates}")
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab('data:text/html,<title>Kept across the update</title>kept')")
        m.wait("return gBrowser.selectedTab.label == 'Kept across the update'", what="the test tab")
        port = m.js("return Services.prefs.getIntPref('marionette.port')")
        try:
            m.js("document.querySelector('#arcla-update .go').click()")
        except Exception:
            pass  # the browser may close before it answers
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            check(False, "Arcla did not close for the update")
        # The updater starts Arcla again with the same arguments and profile, so on the same Marionette port.
        m = None
        for _ in range(60):
            try:
                m = Marionette(port=port, timeout=5)
                break
            except Exception:
                time.sleep(2)
        if m is None:
            check(False, "Arcla did not start again after the update")
            return problems
        m.chrome()
        m.wait("return window.Arcla?._ready", what="Arcla after the update", timeout=60)
        m.wait("return gBrowser.tabs.some(t => t.label == 'Kept across the update')", what="the tab after the update",
               timeout=20)
        check(not m.js(CARD)["shown"], "the card is still there after the update")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(out, f"{case}-2-after.png"))
        check(on_disk() == (ids["new"], True), f"the update is not on disk: {on_disk()}")
        m.quit()
        time.sleep(3)
    except Exception as e:
        check(False, f"{type(e).__name__}: {e}")
        if m:
            m.quit()
    finally:
        shutil.rmtree(profile, ignore_errors=True)
        # The updater's own folder (its history and logs) goes too, so the next case starts clean.
        if updroot:
            shutil.rmtree(updroot, ignore_errors=True)
    return problems


if __name__ == "__main__":
    main()
