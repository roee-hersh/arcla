#!/usr/bin/env python3
"""The update card in the sidebar, both ways it is fed (docs/updates.md), and the About window.

  update.py BINARY [--inject] [--out DIR]

1. Arcla's own check (macOS builds): a feed served here offers a newer version. The card shows it,
   Download opens the release page, Later hides it. An offer that is not newer, or whose page is not
   one of Arcla's releases, shows nothing. When it reads the feed: once after each start, then about
   every hour (clock set by hand, not waited for).
2. Firefox's updater (Windows builds): it checks every hour (app.update.interval) and Arcla asks it
   once about 10 s after a start, unless it checked in the last 10 minutes or its last check failed
   (the updater is replaced by a counting stand-in, so no server is asked). With no feed set, a "restart to update" notification from
   Firefox becomes the card, Firefox's own prompt on the menu button stays shut, and Restart runs
   Firefox's restart action (replaced here, so nothing restarts).
3. Firefox's "update available" and "update couldn't install" notifications: their cards, and their
   buttons running Firefox's actions (also replaced).
On a build without Firefox's updater (macOS), 2 and 3 do not exist; it checks instead that Firefox's
notification does not become a card.
About: the About window shows Arcla's version (the pref arcla.version: a build's own, or 7.8.9 set here
for stock Firefox) where Firefox shows its own, and "Based on Firefox <version>" below it; without an
Arcla version (a preview copy) it is left as Firefox made it.
Nothing is downloaded or installed: the whole update on a real build is in docs/updates.md.
Screenshots go to DIR (default test/out), named update-NN-*.png.
"""
import argparse
import http.server
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<updates>
  <update type="minor" displayVersion="9.9.9" appVersion="999.0" buildID="20991231000000"
          detailsURL="https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9"/>
</updates>
"""
CARD = """
  const c = document.getElementById("arcla-update");
  if (!c) return null;
  const r = c.getBoundingClientRect();
  return { shown: !c.hidden && r.height > 0, kind: c.getAttribute("kind"),
           title: c.querySelector(".title").textContent, detail: c.querySelector(".detail").textContent,
           go: c.querySelector(".go").textContent };
"""
CLICK = "document.querySelector(`#arcla-update ${arguments[0]}`).click()"


class Feed(http.server.BaseHTTPRequestHandler):
    hits = 0

    def do_GET(self):
        Feed.hits += 1
        if self.path.startswith("/missing"):
            self.send_error(404)
            return
        body = FEED.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


# Opens the About window, waits for its version line to be filled in and settle, reads it, closes it.
ABOUT = """
  const done = arguments[arguments.length - 1];
  (async () => {
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    for (const w of Services.wm.getEnumerator("Browser:About")) {
      w.close();
    }
    window.openAboutDialog();
    let win = null, text = "", same = 0;
    for (let i = 0; i < 150 && same < 5; i++) {
      await sleep(100);
      win = [...Services.wm.getEnumerator("Browser:About")].find(w => w.document.readyState == "complete");
      const now = win?.document.getElementById("version")?.textContent || "";
      same = now && now == text ? same + 1 : 0;
      text = now;
    }
    if (!win) {
      return { error: "the About window did not open" };
    }
    const based = win.document.getElementById("arcla-based-on");
    const line = win.document.getElementById("version").getBoundingClientRect();
    const out = {
      version: text,
      based: based ? based.getAttribute("value") : "",
      basedShown: !!based && based.getBoundingClientRect().height > 0 && based.getBoundingClientRect().top >= line.bottom - 1,
      arcla: Services.prefs.getStringPref("arcla.version", ""),
      locked: Services.prefs.prefIsLocked("arcla.version"),
      firefox: Services.appinfo.version,
    };
    win.close();
    return out;
  })().then(done, e => done({ error: String(e) }));
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    problems = []
    n = [0]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Feed)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    feed = f"http://127.0.0.1:{server.server_address[1]}/update-mac.xml"

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(text)
        return ok

    def shot(m, tag):
        n[0] += 1
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, f"update-{n[0]:02d}-{tag}.png"))

    def start(prefs):
        p = dict(ARCLA_PREFS) if args.inject else {}
        p.update(prefs)
        proc, m, profile = launch(args.binary, prefs=p)
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        return proc, m, profile

    print("1. Arcla's own check: a newer version on the feed", flush=True)
    # A build has its own arcla.version, locked; stock Firefox takes this one.
    proc, m, profile = start({"arcla.update.feed": feed, "arcla.version": "7.8.9"})
    try:
        m.wait(CARD.replace("return {", "return c.hidden ? null : {"), what="the update card", timeout=30)
        card = m.js(CARD)
        print("   card:", card, flush=True)
        check(Feed.hits == 1, f"the feed was read {Feed.hits} times")
        check(card and card["shown"], "the card is not on screen")
        check(card and card["title"] == "New Arcla version" and card["go"] == "Download", f"wrong card: {card}")
        check(card and card["detail"] == "Arcla 9.9.9, based on Firefox 999.0", f"wrong detail: {card}")
        bottom = m.js("return [document.getElementById('arcla-update').getBoundingClientRect().bottom,"
                      " document.getElementById('arcla-bottom').getBoundingClientRect().top]")
        check(bottom[0] <= bottom[1] + 0.5, f"the card is not above the space switcher: {bottom}")
        shot(m, "offer")

        # Download opens the release page; the opening is caught here so nothing goes to github.com.
        m.js("window.__opened = []; window.openTrustedLinkIn = (url, where) => window.__opened.push([url, where]);")
        m.js(CLICK, ".go")
        opened = m.js("return window.__opened")
        check(opened == [["https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9", "tab"]],
              f"Download opened {opened}")

        m.js(CLICK, ".later")
        check(not m.js(CARD)["shown"], "Later did not hide the card")
        shot(m, "later")

        # When it checks (issue #90): once after each start, then about every hour.
        own_check = ("const done = arguments[arguments.length - 1];"
                     "Arcla.checkOwnUpdates(arguments[0]).then(() => done(), e => done(String(e)))")
        set_last = "Services.prefs.setIntPref('arcla.update.lastCheck', arguments[0])"
        now_s = "return Math.floor(Date.now() / 1000)"
        check(m.js("return Arcla.UPDATE_EVERY") == 3600, "the Mac card does not check every hour")
        m.js_async(own_check, feed)
        check(Feed.hits == 1, f"the feed was read again right after a check ({Feed.hits} reads)")
        # As if this run had started two hours ago, so the checks below are this run's.
        m.js("Arcla.__appStarted = Arcla.appStarted; Arcla.appStarted = () => Math.floor(Date.now() / 1000) - 7200")
        m.js(set_last, m.js(now_s) - 1800)  # half an hour ago
        m.js_async(own_check, feed)
        check(Feed.hits == 1, f"the feed was read again half an hour after a check ({Feed.hits} reads)")
        m.js(set_last, m.js(now_s) - 3600)  # an hour ago
        m.js_async(own_check, feed)
        check(Feed.hits == 2, f"the feed was not read an hour after a check ({Feed.hits} reads)")
        m.js("Arcla.appStarted = Arcla.__appStarted")  # back to this run's real start, a moment ago
        m.js(set_last, m.js("return Arcla.appStarted()") - 60)  # a minute before this start: the start's check
        m.js_async(own_check, feed)
        check(Feed.hits == 3, f"the feed was not read at a start, a minute after the last run's check ({Feed.hits} reads)")
        m.js_async(own_check, feed)
        check(Feed.hits == 3, f"the feed was read twice for one start ({Feed.hits} reads)")
        # Another window reading the feed right now: this one leaves it to that one.
        m.js(set_last, 0)
        m.js("Services.prefs.setIntPref('arcla.update.reading', Math.floor(Date.now() / 1000) - 5)")
        m.js_async(own_check, feed)
        check(Feed.hits == 3, f"two windows read the feed at once ({Feed.hits} reads)")
        m.js("Services.prefs.clearUserPref('arcla.update.reading')")
        Feed.hits = 1  # the checks below count from one read, as before

        # A failed read does not count as a check: the next hourly tick tries again.
        m.js("Services.prefs.setIntPref('arcla.update.lastCheck', 0)")
        m.js_async("const done = arguments[arguments.length - 1];"
                   "Arcla.checkOwnUpdates(arguments[0]).then(() => done(), e => done(String(e)))",
                   feed.replace("/update-mac.xml", "/missing.xml"))
        check(Feed.hits == 2 and m.js("return Services.prefs.getIntPref('arcla.update.lastCheck')") == 0,
              f"a failed read was counted as a check ({Feed.hits} reads)")

        print("2. Offers that must not show", flush=True)
        m.js("Arcla._updateLater = null")
        for what, offer in (
            ("this very build", "{version: '9.9.9', firefox: Services.appinfo.version, build: Services.appinfo.appBuildID,"
                                " url: 'https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9'}"),
            ("an older Firefox", "{version: '9.9.9', firefox: '100.0', build: '20991231000000',"
                                 " url: 'https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9'}"),
            ("a page elsewhere", "{version: '9.9.9', firefox: '999.0', build: '20991231000000',"
                                 " url: 'https://example.com/releases/tag/arcla-9.9.9'}"),
            ("a bad version", "{version: '9.9.9<b>', firefox: '999.0', build: '20991231000000',"
                              " url: 'https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9'}"),
        ):
            m.js(f"Services.prefs.setStringPref('arcla.update.offer', JSON.stringify({offer}))")
            check(not m.js(CARD)["shown"], f"the card showed for {what}")
        m.js("Services.prefs.setStringPref('arcla.update.offer', JSON.stringify({version: '9.9.9', firefox: '999.0',"
             " build: '20991231000000', url: 'https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9'}))")
        check(m.js(CARD)["shown"], "the card did not come back for a good offer")
        # The same version as an Arcla-only release: no Firefox in the line.
        m.js("Services.prefs.setStringPref('arcla.update.offer', JSON.stringify({version: '9.9.9',"
             " firefox: Services.appinfo.version, build: '20991231000000',"
             " url: 'https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9'}))")
        check(m.js(CARD)["detail"] == "Arcla 9.9.9", f"wrong detail for an Arcla-only release: {m.js(CARD)}")

        print("About: Arcla's version, and Firefox's as what it is based on", flush=True)
        about = m.js_async(ABOUT)
        print("   About:", about, flush=True)
        arcla, firefox = about.get("arcla", ""), about.get("firefox", "?")
        check(not about.get("error"), f"the About window: {about.get('error')}")
        check(arcla and about.get("version", "").startswith(arcla + " ("), f"the About window does not show Arcla {arcla}: {about}")
        check(firefox not in about.get("version", ""), f"the About window's version line has Firefox's version: {about}")
        check(about.get("based") == f"Based on Firefox {firefox}" and about.get("basedShown"),
              f"no 'Based on Firefox {firefox}' under the version in the About window: {about}")
        if not about.get("locked"):
            # Without an Arcla version (a preview copy of stock Firefox): Firefox's own window.
            m.js("Services.prefs.clearUserPref('arcla.version')")
            plain = m.js_async(ABOUT)
            print("   About, no Arcla version:", plain, flush=True)
            check(plain.get("version", "").startswith(firefox + " (") and not plain.get("basedShown"),
                  f"the About window was changed without an Arcla version: {plain}")
        has_updater = m.js("return AppConstants.MOZ_UPDATER")
        # Only the macOS build is made without it. Anywhere else that is a broken build, not a
        # reason to test less.
        if not has_updater:
            check(m.js("return AppConstants.platform") == "macosx", "this build has no Firefox updater, and it is not a macOS build")
    finally:
        close(proc, m, profile)

    if not has_updater:
        # A build without Firefox's updater (macOS: mozconfigs/macos-cross). Parts 3 and 4 are about
        # that updater's notifications, which such a build never gets; what it must do instead is
        # leave them alone. The feed here answers 404, so nothing is read from github.com.
        print("3. No Firefox updater in this build: its notifications must not become the card", flush=True)
        proc, m, profile = start({"arcla.update.feed": feed.replace("/update-mac.xml", "/missing.xml")})
        try:
            time.sleep(1)
            check(not m.js(CARD)["shown"], "the card showed with no update")
            m.js("""
              const { AppMenuNotifications } = ChromeUtils.importESModule("resource://gre/modules/AppMenuNotifications.sys.mjs");
              AppMenuNotifications.showNotification("update-restart",
                { callback() {}, dismiss: true }, { callback() {}, dismiss: true }, {});
            """)
            time.sleep(2)
            check(not m.js(CARD)["shown"], f"Firefox's notification became a card: {m.js(CARD)}")
        finally:
            close(proc, m, profile)
        finish(server, problems, "update: all checks passed (a build without Firefox's updater: parts 1 to 3 of this build)")
        return

    print("3. Firefox's updater: when it checks (issue #90), and an update ready to install", flush=True)
    # An Arcla version, as a build has: only Arcla's own builds ask at start.
    proc, m, profile = start({"arcla.version": "7.8.9"})
    try:
        ready_at = time.time()
        # Firefox's updater itself is off under Marionette (and by policy in a preview copy), so it is
        # replaced by one that counts: nothing is asked of a real server.
        m.js("""
          window.__asked = 0;
          Arcla._updateService = { checkForBackgroundUpdates: async () => { window.__asked++; return true; } };
        """)
        check(m.js("return Services.prefs.getIntPref('app.update.interval')") == 3600,
              "Firefox's updater does not check every hour (app.update.interval)")
        result = m.wait("return Arcla._updateStartCheck", what="Arcla's check at start", timeout=40)
        after = time.time() - ready_at
        print(f"   at start, {after:.0f} s after the window was ready: {result}", flush=True)
        now = m.js(now_s)
        last = m.js("return Services.prefs.getIntPref('app.update.lastUpdateTime.background-update-timer', 0)")
        check(result == "asked" and m.js("return window.__asked") == 1, f"Firefox's updater was not asked at start: {result}")
        check(5 <= after <= 25, f"the check at start came {after:.0f} s after the window was ready, not about 10")
        check(abs(last - now) <= 30, f"Firefox's timer was not told of the check, so it would check again soon: {last} vs {now}")
        ask = ("const done = arguments[arguments.length - 1];"
               "Arcla.askFirefoxForUpdates().then(done, e => done(String(e)))")
        check("already asked" in m.js_async(ask) and m.js("return window.__asked") == 1,
              "Firefox's updater was asked twice in one run")
        new_run = ("Services.prefs.clearUserPref('arcla.update.startCheckRun');"
                   "Services.prefs.setIntPref('app.update.lastUpdateTime.background-update-timer', arguments[0]);"
                   "Services.prefs.setIntPref('app.update.backgroundErrors', arguments[1]);")
        m.js(new_run, now - 120, 0)  # Firefox's timer checked two minutes ago
        r = m.js_async(ask)
        check("10 minutes" in r and m.js("return window.__asked") == 1, f"asked again two minutes after a check: {r}")
        m.js(new_run, now - 7200, 1)  # the last check failed: Firefox's back-off
        r = m.js_async(ask)
        check("failed" in r and m.js("return window.__asked") == 1, f"a start hurried Firefox after a failed check: {r}")
        m.js(new_run, now - 7200, 0)  # a start two hours after the last check
        r = m.js_async(ask)
        check(r == "asked" and m.js("return window.__asked") == 2, f"not asked at a start two hours after a check: {r}")
        # Firefox's own updater, off here: it refuses, and its timer is left as it was.
        m.js("delete Arcla._updateService")
        m.js(new_run, now - 7200, 0)
        r = m.js_async(ask)
        last = m.js("return Services.prefs.getIntPref('app.update.lastUpdateTime.background-update-timer', 0)")
        check(r.startswith("Firefox did not check") and last == now - 7200, f"Firefox's updater, off: {r}, timer {last}")
        m.js("Services.prefs.clearUserPref('app.update.backgroundErrors')")

        time.sleep(1)
        check(not m.js(CARD)["shown"], "the card showed with no update")
        m.js("""
          const { AppMenuNotifications } = ChromeUtils.importESModule("resource://gre/modules/AppMenuNotifications.sys.mjs");
          window.__restarts = 0;
          AppMenuNotifications.showNotification("update-restart",
            { callback: () => window.__restarts++, dismiss: true }, { callback() {}, dismiss: true }, {});
        """)
        m.wait(CARD.replace("return {", "return c.hidden ? null : {"), what="the update card", timeout=10)
        card = m.js(CARD)
        print("   card:", card, flush=True)
        check(card["kind"] == "restart" and card["title"] == "Update ready" and card["go"] == "Restart", f"wrong card: {card}")
        time.sleep(0.5)
        popup = m.js("return document.getElementById('appMenu-notification-popup')?.state || 'none'")
        check(popup in ("closed", "none"), f"Firefox's own update prompt is {popup}")
        badge = m.js("return document.getElementById('PanelUI-menu-button')?.getAttribute('badge-status')")
        print("   menu button badge:", badge, flush=True)
        shot(m, "restart")
        m.js(CLICK, ".go")
        check(m.js("return window.__restarts") == 1, "Restart did not run Firefox's restart action")
        m.js("""
          const { AppMenuNotifications } = ChromeUtils.importESModule("resource://gre/modules/AppMenuNotifications.sys.mjs");
          AppMenuNotifications.removeNotification("update-restart");
        """)
        time.sleep(0.5)
        check(not m.js(CARD)["shown"], "the card stayed after Firefox's notification went away")

        print("4. Firefox's other update notifications", flush=True)
        for nid, kind, title, go, dismiss in (
            ("update-available", "download", "Update available", "Download", False),
            ("update-manual", "download", "Update couldn't install", "Get it", False),
        ):
            m.js("""
              const [nid, dismiss] = arguments;
              const { AppMenuNotifications } = ChromeUtils.importESModule("resource://gre/modules/AppMenuNotifications.sys.mjs");
              window.__actions = [];
              AppMenuNotifications.showNotification(nid,
                { callback: () => window.__actions.push(nid), dismiss }, { callback() {}, dismiss: true }, {});
            """, nid, dismiss)
            m.wait(CARD.replace("return {", "return c.hidden ? null : {"), what=f"the card for {nid}", timeout=10)
            card = m.js(CARD)
            check(card["kind"] == kind and card["title"] == title and card["go"] == go, f"wrong card for {nid}: {card}")
            shot(m, nid)
            m.js(CLICK, ".go")
            check(m.js("return window.__actions") == [nid], f"{go} did not run Firefox's action for {nid}")
            time.sleep(0.5)
            # An action that does not dismiss removes Firefox's notification, and the card goes with it.
            check(not m.js(CARD)["shown"], f"the card stayed after {go} for {nid}")
    finally:
        close(proc, m, profile)

    finish(server, problems, "update: all checks passed")


def finish(server, problems, passed):
    server.shutdown()
    if problems:
        print(f"\n{len(problems)} PROBLEM(S)")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\n" + passed)


if __name__ == "__main__":
    main()
