#!/usr/bin/env python3
"""Auto-archive and the Archive (docs/firefox/20-auto-archive.png).

  archive.py BINARY [--inject] [--out DIR]

The clock is moved on (Arcla.now) instead of waiting. Pages come from a server on 127.0.0.1 started
here: only http(s) pages are archived, and the tests make no requests to real sites. The real mouse
is not used.
"""
import argparse
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

HOUR = 3600 * 1000
TAB = "gBrowser.tabs.find(t => t.label == %r)"
# The rows of the space on screen, top to bottom: [label, pinned or in a folder, in a split].
ROWS = """
  return Arcla.tabsIn(Arcla.activeId).filter(t => !Arcla.isHolder(t) && !t.hasAttribute("arcla-placeholder"))
    .map(t => [t.label, Arcla.isRowPinned(t), !!t.splitview]);
"""
SHOWN = """
  return [...Arcla.archiveList.children].map(e => e.classList.contains("day") ? "# " + e.textContent
    : e.classList.contains("row") ? e.querySelector(".label").textContent + " | " + e.querySelector(".when, .space").textContent
    : "(" + e.textContent + ")");
"""


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = urllib.parse.unquote(self.path.strip("/").split("?")[0]) or "Home"
        script = "<script>onbeforeunload = e => e.preventDefault()</script>" if name == "Draft" else ""
        body = f"<!doctype html><title>{name}</title>{script}<body style='font:16px system-ui;margin:60px'><h1>{name}</h1>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    profile = tempfile.mkdtemp(prefix="arcla-archive-")
    problems = []
    n = {"step": 0, "name": ""}

    def start():
        prefs = {**(ARCLA_PREFS if args.inject else {}), "arcla.github.base": "http://localhost:9", "browser.startup.page": 3}
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready && Arcla._archiveLoaded", what="Arcla interface and its Archive")
            m.js("document.documentElement.removeAttribute('remotecontrol')")
            time.sleep(0.5)
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def step(name):
        n["step"] += 1
        n["name"] = name
        print(f"step {n['step']}. {name}", flush=True)

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(f"step {n['step']} ({n['name']}): {text}")
        return ok

    def shot(m, tag):
        m.screenshot(os.path.join(args.out, f"archive-{n['step']:02d}-{tag}.png"))

    def open_page(m, name, select=True):
        m.js("const t = gBrowser.addTrustedTab(arguments[0]); if (arguments[1]) gBrowser.selectedTab = t;", base + name, select)
        m.wait(f"return !!{TAB % name}", what=f"page {name}")

    def rows(m):
        return m.js(ROWS)

    def labels(m):
        return [r[0] for r in rows(m)]

    def archived(m):
        return m.js("return Arcla.archive.map(e => e.title)")

    def click(m, selector):
        m.js("""
          const e = typeof arguments[0] == "string" ? document.querySelector(arguments[0]) : arguments[0];
          const r = e.getBoundingClientRect();
          for (const type of ["mousedown", "mouseup", "click"])
            e.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, button: 0, view: window, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2 }));
        """, selector)
        time.sleep(0.3)

    def click_row(m, title):
        m.js("""
          const row = [...Arcla.archiveList.querySelectorAll(".row")].find(r => r.querySelector(".label").textContent == arguments[0]);
          row.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, button: 0, view: window }));
        """, title)
        time.sleep(0.5)

    def type_search(m, text):
        m.js("const s = Arcla.archiveSearch; s.value = arguments[0]; s.dispatchEvent(new Event('input', { bubbles: true }));", text)
        time.sleep(0.2)

    proc, m = start()
    try:
        step("Set up: pinned, a folder, a split, sound, an unsaved page, plain tabs, another space")
        check(m.js("return !!Arcla._archiveTimer"), "no regular check is running")
        for name in ("Docs", "Roadmap", "Hacker News", "Reddit", "Radio", "Draft", "Animals", "YouTube", "Weather", "Mail"):
            open_page(m, name)
        # Octopus is a second page in the tab that showed Animals: its history has two pages.
        m.js(f"gBrowser.selectedTab = {TAB % 'Animals'}")
        m.js("gBrowser.selectedBrowser.fixupAndLoadURIString(arguments[0], { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() })", base + "Octopus")
        m.wait(f"return !!{TAB % 'Octopus'} && !{TAB % 'Octopus'}.hasAttribute('busy')", what="Octopus loaded")
        m.js(f"Arcla.setPinned({TAB % 'Docs'}, true)")
        m.js(f"Arcla.newFolder([{TAB % 'Roadmap'}])")
        m.js(f"gBrowser.addTabSplitView([{TAB % 'Hacker News'}, {TAB % 'Reddit'}])")
        m.wait(f"return !!{TAB % 'Hacker News'}.splitview", what="the split")
        m.js(f"{TAB % 'Radio'}.toggleAttribute('soundplaying', true)")  # (stands for a tab playing sound)
        m.wait(f"return {TAB % 'Draft'}.linkedBrowser.hasBeforeUnload", what="the unsaved page's handler")
        # Not a web page: nothing to go back to, so it is never auto-archived.
        m.js("gBrowser.addTrustedTab('about:license')")
        m.wait("return gBrowser.tabs.some(t => t.linkedBrowser.currentURI.spec == 'about:license' && !t.hasAttribute('busy'))", what="about:license")
        # A second space whose tabs are kept 24 hours; its tab is not on screen.
        m.js("""
          const sp = Arcla.newSpace("Work", "sky"); sp.archiveAfter = 24; Arcla.spaces.push(sp); Arcla.saveState();
          const t = gBrowser.addTrustedTab(arguments[0]); Arcla.setSpace(t, sp.id); Arcla.applySpace();
        """, base + "Specs")
        m.wait(f"return !!{TAB % 'Specs'}", what="page Specs")
        m.js(f"gBrowser.selectedTab = {TAB % 'Mail'}")
        time.sleep(0.5)
        LICENSE = m.js("return gBrowser.tabs.find(t => t.linkedBrowser.currentURI.spec == 'about:license').label")
        before = labels(m)
        check({"Docs", "Roadmap", "Hacker News", "Reddit", "Radio", "Draft", "Octopus", "YouTube", "Weather", "Mail"} <= set(before), f"rows: {before}")
        shot(m, "before")

        step("13 hours on: unused tabs below the line are archived; the rest stay")
        # Weather was looked at 2 hours later than the others: 11 hours ago when the clock is moved on.
        m.js(f"{TAB % 'Weather'}.updateLastAccessed(Date.now() + 2 * arguments[0])", HOUR)
        m.js("Arcla.now = () => Date.now() + 13 * arguments[0]; Arcla.archiveDue();", HOUR)
        m.wait(f"return !{TAB % 'Octopus'} && !{TAB % 'YouTube'}", what="unused tabs closed")
        time.sleep(0.5)
        after = labels(m)
        check(sorted(after) == sorted(["Docs", "Roadmap", "Hacker News", "Reddit", "Radio", "Draft", "Weather", "Mail", LICENSE]), f"left: {after}")
        check(m.js(f"return !!{TAB % 'Specs'}"), "the other space's tab (24 hours) went after 13")
        check(sorted(archived(m)) == ["Octopus", "YouTube"], f"archived: {archived(m)}")
        check(m.js("return Arcla.archive.every(e => e.why == 'auto' && e.space == Arcla.activeId)"), "entries: why or space wrong")
        m.wait("return Arcla._archiveWrite.then(() => IOUtils.exists(PathUtils.join(PathUtils.profileDir, 'arcla-archive.jsonlz4')))", what="the Archive saved")
        shot(m, "after-13h")

        step("26 hours on: the 24-hour space's tab goes too, and Weather (now 24 hours unused)")
        m.js("Arcla.now = () => Date.now() + 26 * arguments[0]; Arcla.archiveDue();", HOUR)
        m.wait(f"return !{TAB % 'Specs'}", what="Specs archived")
        check(sorted(labels(m)) == sorted(["Docs", "Roadmap", "Hacker News", "Reddit", "Radio", "Draft", "Mail", LICENSE]), f"left: {labels(m)}")
        # The clock stays 26 hours on from here: the entries were archived "now".
        # Octopus and YouTube went 13 hours before that, which is the day before when the test runs at
        # some hours: the heading over them follows the two moved-on times, whatever the hour is.
        early = m.js("""const day = h => new Date(Date.now() + h * arguments[0]).toDateString();
                        return day(13) == day(26) ? "# Today" : "# Yesterday";""", HOUR)
        between = [] if early == "# Today" else [early]

        step("The Archive opens from its button, newest first, under the day")
        b = m.js("const r = document.getElementById('arcla-archive-btn').getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round);")
        check(b == [64, 862, 28, 28], f"the Archive button is at {b}, expected [64, 862, 28, 28]")
        dots = m.js("const r = document.getElementById('arcla-space-dots').getBoundingClientRect(); return Math.round(r.x + r.width / 2);")
        check(abs(dots - 128) <= 1, f"the space dots are centred at {dots}, expected 128")
        click(m, "#arcla-archive-btn")
        check(m.js("return Arcla.archiveOpen && document.getElementById('tabbrowser-arrowscrollbox').getBoundingClientRect().height == 0"),
              "the Archive is not open in place of the rows")
        shown = m.js(SHOWN)
        check([s.split(" | ")[0] for s in shown] in (["# Today", "Weather", *between, "Octopus", "YouTube"],
                                                     ["# Today", "Weather", *between, "YouTube", "Octopus"]),
              f"shown: {shown}")
        r = m.js("""const b = Arcla.archiveView.getBoundingClientRect(), s = document.getElementById("sidebar-container").getBoundingClientRect();
                    return [b.x - s.x, b.width, b.height];""")
        check(abs(r[0] - 8) <= 1 and abs(r[1] - 240) <= 1 and r[2] > 200, f"the Archive's box: {r}")
        shot(m, "open")

        step("Another tab coming on screen closes the Archive")
        m.js(f"gBrowser.selectedTab = {TAB % 'Radio'}")
        check(not m.js("return Arcla.archiveOpen"), "the Archive stayed open over the tab that came on screen")
        m.js(f"gBrowser.selectedTab = {TAB % 'Mail'}")
        click(m, "#arcla-archive-btn")
        check(m.js("return Arcla.archiveOpen"), "the Archive did not open again")

        step("All spaces shows the other space's tab, with its space")
        click(m, "#arcla-archive .seg button[data-scope='all']")
        shown = m.js(SHOWN)
        check("Specs | Work" in shown, f"shown: {shown}")
        shot(m, "all-spaces")

        step("Search by title or address")
        type_search(m, "octo")
        shown = m.js(SHOWN)
        check(shown == [early, "Octopus | Personal"], f"search 'octo': {shown}")
        type_search(m, "127.0.0.1 tube")
        check([s.split(" | ")[0] for s in m.js(SHOWN)] == [early, "YouTube"], f"search by address: {m.js(SHOWN)}")
        type_search(m, "nothing like it")
        check(m.js(SHOWN) == ["(Nothing archived matches)"], f"no match: {m.js(SHOWN)}")
        type_search(m, "")
        shot(m, "search")

        step("The remove button on a row takes it out for good")
        m.js("""
          const row = [...Arcla.archiveList.querySelectorAll(".row")].find(r => r.querySelector(".label").textContent == "Specs");
          row.querySelector(".remove").dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, button: 0, view: window }));
        """)
        time.sleep(0.3)
        check(sorted(archived(m)) == ["Octopus", "Weather", "YouTube"], f"archived after the remove button: {archived(m)}")

        step("Clicking a row opens it again, at the top of today's tabs, with its history")
        click(m, "#arcla-archive .seg button[data-scope='space']")
        click_row(m, "Octopus")
        m.wait("return gBrowser.selectedTab.label == 'Octopus' && !gBrowser.selectedTab.hasAttribute('busy')", what="Octopus open again")
        check(not m.js("return Arcla.archiveOpen"), "the Archive stayed open")
        r = rows(m)
        unpinned = [x[0] for x in r if not x[1]]
        check(unpinned and unpinned[0] == "Octopus", f"rows: {r}")
        check(m.js("return gBrowser.selectedBrowser.currentURI.spec") == base + "Octopus", "wrong page reopened")
        m.wait("return gBrowser.selectedBrowser.canGoBack", what="Octopus's history (back to Animals)")
        check(sorted(archived(m)) == ["Weather", "YouTube"], f"archived after reopening: {archived(m)}")
        check(m.js("return Arcla.spaceOf(gBrowser.selectedTab) == Arcla.activeId && !gBrowser.selectedTab.hasAttribute('arcla-pinned')"),
              "the reopened tab is not an unpinned tab of this space")
        shot(m, "reopened")
        m.js("gBrowser.goBack()")
        m.wait("return gBrowser.selectedTab.label == 'Animals'", what="back to Animals")

        step("Clear sends every tab below the line to the Archive, the split too")
        m.js("Arcla.clearTabs()")
        m.wait(f"return !{TAB % 'Mail'} && !{TAB % 'Hacker News'}", what="tabs cleared")
        time.sleep(0.5)
        check(sorted(labels(m)) == ["Docs", "Roadmap"], f"left after Clear: {labels(m)}")
        got = m.js("return Arcla.archive.filter(e => e.why == 'clear').map(e => e.title).sort()")
        check(["Animals", "Draft", "Hacker News", "Mail", "Radio", "Reddit"] == got, f"cleared into the Archive: {got}")
        check(m.js("return document.getElementById('arcla-clear').title") == "Archive all unpinned tabs", "Clear's tooltip")

        step("The space menu sets the time, per space")
        m.js("Arcla.openEditor(document.getElementById('arcla-space-more'))")
        time.sleep(0.3)
        check(m.js("return [...Arcla.editor.querySelectorAll('[data-archive]')].map(b => b.textContent + (b.classList.contains('sel') ? '*' : ''))")
              == ["12 hours*", "24 hours", "7 days", "30 days"], "the menu's Archive row")
        shot(m, "space-menu")
        click(m, "#arcla-editor [data-archive='168']")
        saved = m.js("return JSON.parse(Services.prefs.getStringPref('arcla.spaces')).map(s => [s.name, s.archiveAfter])")
        check(saved == [["Personal", 168], ["Work", 24]], f"saved: {saved}")
        m.js("Arcla.editor.hidePopover()")

        step("A change right before quitting is still saved")
        m.wait("return Arcla._archiveWrite.then(() => true)", what="the Archive saved")
        m.js("Arcla.changeArchive({ remove: [Arcla.archive.find(e => e.title == 'Mail').id] })")
        count = m.js("return Arcla.archive.length")
        # (quit at once, without waiting for the write)
    finally:
        close(proc, m)

    proc, m = start()
    try:
        step("Restart: the Archive and the setting are still there")
        check(m.js("return Arcla.archive.length") == count and not m.js("return Arcla.archive.some(e => e.title == 'Mail')"),
              f"archive after restart: {m.js('return Arcla.archive.map(e => e.title)')}, expected {count} entries without Mail")
        check(m.js("return Arcla.archiveHours(Arcla.spaces[0].id)") == 168, "the space's time after restart")
        click(m, "#arcla-archive-btn")
        check(len(m.js(SHOWN)) > 3, f"shown after restart: {m.js(SHOWN)}")
        shot(m, "after-restart")
        m.js("Arcla.toggleArchive(false)")

        step("A private window neither archives nor shows the Archive")
        m.js("OpenBrowserWindow({ private: true })")
        m.wait("""const w = [...Services.wm.getEnumerator('navigator:browser')].find(w => PrivateBrowsingUtils.isWindowPrivate(w));
                  return w?.Arcla?._ready""", what="private window")
        priv = m.js("""const w = [...Services.wm.getEnumerator('navigator:browser')].find(w => PrivateBrowsingUtils.isWindowPrivate(w));
                       const b = w.document.getElementById('arcla-archive-btn');
                       w.Arcla.toggleArchive(true);
                       const r = [w.Arcla.archivePrivate, w.getComputedStyle(b).visibility, w.Arcla.archiveOpen, w.Arcla.archive.length];
                       w.close(); return r;""")
        check(priv == [True, "hidden", False, 0], f"private window: {priv}")
    finally:
        close(proc, m, profile)
        shutil.rmtree(profile, ignore_errors=True)
        server.shutdown()

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nall archive checks passed")


if __name__ == "__main__":
    main()
