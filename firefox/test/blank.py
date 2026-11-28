#!/usr/bin/env python3
"""A tab with no page in it is never a row in the list, not for one frame; one with a page always is.

  blank.py BINARY [--inject] [--out DIR]

In Arcla a new tab that has no page yet is not a row: the search box over the page stands for it.
This opens New Tab both ways (a click on the New Tab row, and the New Tab command that Ctrl+T runs)
and logs, in every frame of the first second and after every change to the list, the new tab's row
height: it must be 0 in every one. A tab opened on an address and one opened by a page must instead
be a row in every frame. Then a page is loaded into a new tab (its row appears), a new tab is left
(it closes), and the browser is restarted with blank tabs left in the session (one opened blank in
the background by something other than the New Tab row): after the restart none of them is a row,
before or after it is selected. Screenshots go to DIR (default test/out), named blank-NN-*.png.
"""
import argparse
import http.server
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close, Marionette  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402
from e2e import CENTER  # noqa: E402
from smoke import Pages  # noqa: E402

# Logs every tab that was not there when it was installed, after each change to the list and in
# each frame, until stopped: [ms, where, row height, url, label].
WATCH = """
  const log = window.__arclaBlankLog = [];
  const known = new Set(gBrowser.tabs);
  const start = performance.now();
  const rec = where => {
    for (const t of gBrowser.tabs) {
      if (known.has(t) || t.closing) continue;
      let url = "";
      try { url = t.linkedBrowser.currentURI.spec; } catch (e) {}
      log.push([Math.round(performance.now() - start), where, t.getBoundingClientRect().height, url, t.label]);
    }
  };
  const mo = new MutationObserver(() => rec("change"));
  mo.observe(document.getElementById("tabbrowser-arrowscrollbox"), { childList: true, subtree: true, attributes: true });
  window.__arclaBlankStop = () => { mo.disconnect(); window.__arclaBlankStop = null; };
  const frame = () => { if (!window.__arclaBlankStop) return; rec("frame"); requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
"""
STOP = "window.__arclaBlankStop?.(); return window.__arclaBlankLog;"
CLICK = """
  const [x, y] = arguments;
  for (const type of ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, x, y, { button: 0, clickCount: 1, buttons: type == "mousedown" ? 1 : 0 }, {});
  }
"""
BLANK = ("about:blank", "about:newtab", "about:home", "chrome://browser/content/blanktab.html")
# The rows drawn in the list: [label, url, height].
ROWS = """
  return gBrowser.tabs.filter(t => !t.pinned && !t.closing).map(t => [t.label, t.linkedBrowser.currentURI.spec,
    t.getBoundingClientRect().height, t.hasAttribute("pending")]).filter(r => r[2] > 0);
"""
PAGE = "data:text/html,<title>%s</title><body style='font:16px system-ui;margin:60px'><h1>%s</h1>"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    problems = []
    n = [0]
    # A page may not open a data: address, so the link in step 4 goes to a page served here.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(text)
        return ok

    def shot(m, tag):
        n[0] += 1
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, f"blank-{n[0]:02d}-{tag}.png"))

    def start(profile=None):
        proc, m, profile = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None,
                                  profile=profile, width=1457, height=900)
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        # The user's kind of window: about 1457 wide with the sidebar dragged to 348.
        m.js("document.getElementById('sidebar-container').style.width = '348px'")
        return proc, m, profile

    def watch(m, action, seconds=1.0):
        m.js(WATCH)
        action()
        time.sleep(seconds)
        return m.js(STOP)

    def blank_rows(log):
        """Entries where a tab with no page in it had a row."""
        return [e for e in log if e[2] > 0 and e[3] in BLANK]

    def blank_of(rows):
        """Rows of tabs with no page. A tab not restored yet shows about:blank whatever its page."""
        return [r for r in rows if (r[1] in BLANK and not r[3]) or r[0] == "New Tab"]

    def leave(m):
        m.js("gURLBar.handleRevert(); gURLBar.view.close(); gBrowser.selectedBrowser.focus();")
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Home')")
        time.sleep(0.8)

    proc, m, profile = start()
    try:
        print("1. A page to start from", flush=True)
        # In the tab the window opened with, which Marionette's page context stays on.
        m.content()
        m.navigate(PAGE % ("Home", "Home"))
        m.chrome()
        m.wait("return gBrowser.selectedTab.label == 'Home' && !gBrowser.selectedTab.hasAttribute('busy')", what="Home")
        time.sleep(1)

        for way in ("click on the New Tab row", "the New Tab command (Ctrl+T)"):
            print(f"2. New Tab by {way}: never a row", flush=True)
            tabs = m.js("return gBrowser.tabs.length")
            if way.startswith("click"):
                xy = m.js(CENTER, "sel", "#tabs-newtab-button")
                log = watch(m, lambda: m.js(CLICK, *xy))
            else:
                log = watch(m, lambda: m.js("document.getElementById('cmd_newNavigatorTab').doCommand()"))
            check(m.js("return gBrowser.tabs.length") == tabs + 1, f"New Tab by {way} opened no tab")
            check(any(e[1] == "frame" for e in log), f"no frames were logged after New Tab by {way}: {log[:5]}")
            bad = blank_rows(log)
            check(not bad, f"New Tab by {way}: the blank tab had a row in {len(bad)} of {len(log)} logged moments, "
                  f"from {bad[0][0] if bad else 0} to {bad[-1][0] if bad else 0} ms: {bad[:3]}")
            check(m.js("return gURLBar.focused"), f"New Tab by {way} did not open the search box")
            shot(m, "newtab-" + way.split()[0])
            check(not [r for r in m.js(ROWS) if r[1] in BLANK], f"a blank row after New Tab by {way}: {m.js(ROWS)}")
            leave(m)
            check(m.js("return gBrowser.tabs.length") == tabs, f"the New Tab left behind by {way} did not close")

        print("3. A page loaded into a new tab is a row", flush=True)
        m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
        time.sleep(0.5)
        m.js("gURLBar.focus(); gURLBar.value = arguments[0]; gURLBar.handleCommand();", PAGE % ("Loaded", "Loaded"))
        m.wait("return gBrowser.selectedTab.label == 'Loaded' && !gBrowser.selectedTab.hasAttribute('busy')", what="Loaded")
        time.sleep(0.5)
        check([r for r in m.js(ROWS) if r[0] == "Loaded"], f"the page loaded into the new tab has no row: {m.js(ROWS)}")
        shot(m, "loaded")

        print("4. A tab opened on an address, or by a page, is a row in every frame", flush=True)
        for what, code in (
            ("an address", "gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])"),
            ("a page", None),
        ):
            title = "Opened on " + what.split()[-1]
            if what == "a page":
                m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Home')")
                time.sleep(0.5)
                m.content()
                # A link the page opens in a new tab, the way a site does.
                link = f"http://127.0.0.1:{server.server_address[1]}/{title.replace(' ', '%20')}"
                m.js("const a = document.createElement('a'); a.href = arguments[0]; a.target = '_blank'; a.id = 'go';"
                     "a.textContent = 'go'; document.body.append(a);", link)
                m.chrome()
                m.js(WATCH)
                m.content()
                m.js("document.getElementById('go').click()")
                m.chrome()
                time.sleep(1)
                log = m.js(STOP)
            else:
                log = watch(m, lambda: m.js(code, PAGE % (title, title)))
            # Frames only: within the task that opens it, the tab is hidden until Firefox has its
            # address (see TabOpen in arcla.js), which no frame ever shows.
            frames = [e for e in log if e[1] == "frame"]
            gone = [e for e in frames if e[2] == 0]
            check(frames and not gone, f"the tab opened on {what} was not a row in {len(gone)} of {len(log)} moments: {gone[:3]}")
            m.wait("return gBrowser.tabs.some(t => t.label == arguments[0])", title, what=title)

        # Tabs Firefox makes blank and then fills from the session: reopening a closed tab, duplicating one.
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Opened on address')")
        time.sleep(0.5)
        for what, code in (
            ("a reopened tab (Ctrl+Shift+T)", "SessionStore.undoCloseTab(window, 0);"),
            ("a duplicated tab", "gBrowser.selectedTab = gBrowser.duplicateTab(gBrowser.selectedTab);"),
        ):
            if what.startswith("a reopened"):
                # The session lists a closed tab once its state has been collected.
                m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")
                m.wait("return SessionStore.getClosedTabCountForWindow(window) > 0", what="the closed tab in the session")
            log = watch(m, lambda: m.js(code))
            frames = [e for e in log if e[1] == "frame"]
            gone = [e for e in frames if e[2] == 0]
            check(frames and not gone, f"{what} was not a row in {len(gone)} of {len(frames)} frames: {gone[:3]}")
        m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")

        print("5. Blank tabs left in the session", flush=True)
        # One opened blank in the background by something other than the New Tab row, and the New
        # Tab that is open (in front) when the browser quits.
        m.js("gBrowser.addTab('about:blank', { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() })")
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Home')")
        time.sleep(0.5)
        m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
        time.sleep(1)
        check(not [r for r in m.js(ROWS) if r[1] in BLANK], f"blank rows before the restart: {m.js(ROWS)}")
        # A normal quit, which saves the session (the tests' own quit is a forced one).
        try:
            m.send("Marionette:Quit", {"flags": ["eAttemptQuit"]})
        except Exception:
            pass
        proc.wait(timeout=30)
    except BaseException:
        close(proc, m, profile)
        raise

    print("6. After the restart: no blank rows, before or after selecting them", flush=True)
    proc, m, _ = start(profile)
    try:
        time.sleep(2)
        tabs = m.js("return gBrowser.tabs.map(t => [t.label, t.linkedBrowser.currentURI.spec, t.hasAttribute('pending'), "
                    "t.hasAttribute('arcla-blank')])")
        print("   restored:", tabs, flush=True)
        check(len(tabs) >= 5, f"the session was not restored: {tabs}")
        check(not blank_of(m.js(ROWS)), f"blank rows after the restart: {m.js(ROWS)}")
        shot(m, "restarted")
        # Select each blank tab in the background, the way Ctrl+Tab would; it loads its blank page.
        for i in m.js("return gBrowser.tabs.map((t, i) => [t, i]).filter(([t]) => t.label == 'New Tab' && !t.selected).map(([, i]) => i)"):
            log = watch(m, lambda: m.js("gBrowser.selectedTab = gBrowser.tabs[arguments[0]]", i))
            bad = blank_rows(log)
            check(not bad, f"a restored blank tab had a row once selected: {bad[:3]}")
            shot(m, "restored-blank-selected")
            leave(m)
        check(not blank_of(m.js(ROWS)), f"blank rows at the end: {m.js(ROWS)}")
        left = m.js("return gBrowser.tabs.filter(t => t.label == 'New Tab').length")
        check(left == 0, f"{left} restored blank tab(s) did not close when left")
    finally:
        close(proc, m, profile)

    if problems:
        print(f"\n{len(problems)} PROBLEM(S)")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nblank: all checks passed")


if __name__ == "__main__":
    main()
