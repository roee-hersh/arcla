#!/usr/bin/env python3
"""Peek (docs/firefox/20-peek.png): a link opened floating over the page instead of in a new window or tab.

  peek.py BINARY [--inject] [--out DIR]

Shift+click, a link from a favorite or a pinned row to another site, closing (Esc, a click beside it,
the close button, picking another tab, closing the tab), Esc that the page uses itself, keeping it as
a tab (nothing reloads) or as a split view, a Peek opened from inside a Peek, and a dark space.
The sidebar's rows stay where they are while a Peek is open (issue #63). Ctrl+click and a middle click
in a pinned row or a favorite open a tab, never a Peek, and the sidebar menu's setting sends their plain
links to a new tab too (issue #65).
The pages come from a server of its own on 127.0.0.1; "another site" is the same server as localhost.
The real mouse and keyboard are not used.
"""
import argparse
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

PORT = [0]
# Each link sits at a fixed place on the page, so it can be clicked from the window.
LINKS = [("other", "http://localhost:{port}/c"), ("same", "/b"), ("blank", "http://localhost:{port}/d")]
# One more, beside the first: a link to the same site that the page sends to a new tab.
SAME_BLANK = "<a id='sameblank' href='/f' target=_blank style='position:absolute;left:300px;top:20px;width:80px;height:30px;font:18px sans-serif'>new</a>"


def page(title, body=""):
    links = "".join(
        f"<a id='{name}' href='{href.format(port=PORT[0])}'{' target=_blank' if name == 'blank' else ''} "
        f"style='position:absolute;left:20px;top:{20 + 50 * i}px;width:260px;height:30px;font:18px sans-serif'>{name}</a>"
        for i, (name, href) in enumerate(LINKS))
    return (f"<!doctype html><title>{title}</title><body style='margin:0;background:#fff'>{links}{SAME_BLANK}"
            f"<h1 style='position:absolute;left:20px;top:180px;font:28px sans-serif'>{title}</h1>"
            "<p style='position:absolute;left:20px;top:240px;width:600px;font:16px/1.6 sans-serif'>"
            + "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 12 + f"</p>{body}</body>")


# Page C has a box of its own, opened by a click and closed with Esc: that Esc is the page's. The title
# says whether the box is open.
OWN_ESC = """<div id=box style='position:absolute;left:400px;top:20px;width:100px;height:30px;background:#ddd'>box</div><script>
  let boxOpen = false;
  box.onclick = () => { boxOpen = true; document.title = "Page C box"; };
  addEventListener("keydown", e => { if (e.key == "Escape" && boxOpen) { boxOpen = false; document.title = "Page C"; e.preventDefault(); } });
</script>"""
BOX = (450, 35)


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.strip("/") or "a"
        titles = {"a": "Page A", "b": "Page B", "c": "Page C", "d": "Page D", "e": "Page E", "f": "Page F", "g": "Page G"}
        if name not in titles:
            self.send_error(404)
            return
        body = page(titles[name], OWN_ESC if name == "c" else "").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


# The window's view of a Peek: what is selected, what is listed, what is drawn.
STATE = """
  const peek = Arcla.peekTab();
  const box = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
  const panels = document.getElementById("tabbrowser-tabpanels").getBoundingClientRect();
  const bar = document.getElementById("arcla-peek-bar").getBoundingClientRect();
  const from = gBrowser.tabs.find(t => t.hasAttribute("arcla-peek-from"));
  const r = x => Math.round(x);
  return {
    peek: peek ? peek.linkedBrowser.currentURI.spec : null,
    selected: gBrowser.selectedTab.label,
    root: document.documentElement.getAttribute("arcla-peek"),
    from: from?.label || null,
    peeks: gBrowser.tabs.filter(t => t.hasAttribute("arcla-peek")).length,
    tabs: gBrowser.tabs.filter(t => !t.hidden && !t.closing).map(t => t.label + (t.pinned ? "*" : "")),
    listed: gBrowser.tabs.filter(t => !t.hidden && !t.closing && !t.pinned && t.getBoundingClientRect().height > 0).map(t => t.label),
    windows: [...Services.wm.getEnumerator("navigator:browser")].length,
    card: [r(panels.left - box.left), r(panels.top - box.top), r(box.right - panels.right), r(box.bottom - panels.bottom)],
    bar: [r(bar.left - box.left), r(bar.top - box.top), r(bar.width), r(bar.height)],
    site: document.querySelector("#arcla-peek-bar .arcla-peek-site").textContent,
    picture: document.getElementById("arcla-peek-picture").width,
    split: !document.getElementById("arcla-peek-split").hidden,
  };
"""
TAB = "gBrowser.tabs.find(t => t.label == %r)"
# A click at a point of the page on screen, given in the page's own pixels: plain, with Shift held, with
# Ctrl held (Cmd on a Mac: "accel"), or with the middle button ("middle").
CLICK_PAGE = """
  const [x, y, how] = arguments;
  const r = gBrowser.selectedBrowser.getBoundingClientRect();
  const utils = Ci.nsIDOMWindowUtils;
  const modifiers = how === true || how == "shift" ? utils.MODIFIER_SHIFT
    : how == "accel" ? (AppConstants.platform == "macosx" ? utils.MODIFIER_META : utils.MODIFIER_CONTROL) : 0;
  const button = how == "middle" ? 1 : 0;
  for (const type of ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, r.x + x, r.y + y, { button, clickCount: 1, buttons: type == "mousedown" ? (button ? 4 : 1) : 0, modifiers }, {});
  }
"""
# The sidebar as drawn: every row with its place, the line with Clear, the New Tab row, the address box and
# the favorites. A Peek's own tab is no row; were it drawn as one, it would be listed here.
SIDEBAR = """
  const r = x => Math.round(x);
  const box = e => { const b = e.getBoundingClientRect(); return [r(b.left), r(b.top), r(b.width), r(b.height)]; };
  const id = x => box(document.getElementById(x));
  return {
    rows: gBrowser.tabs.filter(t => !t.closing && t.getBoundingClientRect().height > 0).map(t => [t.label + (t.pinned ? "*" : ""), ...box(t)]),
    clear: id("arcla-divider"),
    newTab: id("tabs-newtab-button"),
    address: id("urlbar-container"),
    favorites: id("pinned-tabs-container"),
    list: id("tabbrowser-arrowscrollbox"),
  };
"""
# The rows below the line, in order.
LOOSE = "return Arcla.tabsIn(Arcla.activeId).filter(t => !Arcla.isRowPinned(t) && !t.hasAttribute('arcla-peek')).map(t => t.label)"
# The pinned rows, in order. (Rows that are drawn: a folder's stand-in tab is none.)
PINNED = "return Arcla.tabsIn(Arcla.activeId).filter(t => Arcla.isRowPinned(t) && t.getBoundingClientRect().height > 0).map(t => t.label)"
PREF = "arcla.peek.pinnedLinks"
CLICK_AT = """
  const [x, y] = arguments;
  for (const type of ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, x, y, { button: 0, clickCount: 1, buttons: type == "mousedown" ? 1 : 0 }, {});
  }
"""
# A key pressed where the focus is, as the keyboard would.
KEY = """
  const [key, code, keyCode, accel] = arguments;
  const tip = Cc["@mozilla.org/text-input-processor;1"].createInstance(Ci.nsITextInputProcessor);
  tip.beginInputTransactionForTests(window);
  const mod = AppConstants.platform == "macosx" ? "Meta" : "Control";
  if (accel) tip.keydown(new KeyboardEvent("", { key: mod, code: mod + "Left" }));
  const e = new KeyboardEvent("", { key, code, keyCode });
  tip.keydown(e);
  tip.keyup(e);
  if (accel) tip.keyup(new KeyboardEvent("", { key: mod, code: mod + "Left" }));
"""
ESC = ("Escape", "Escape", 27, False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    PORT[0] = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT[0]}"
    other = f"http://localhost:{PORT[0]}"
    profile = tempfile.mkdtemp(prefix="arcla-peek-")
    problems = []
    n = {"step": 0, "name": ""}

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
        m.screenshot(os.path.join(args.out, f"peek-{n['step']:02d}-{tag}.png"))

    def state(m):
        return m.js(STATE)

    def link(name):
        if name == "sameblank":
            return 340, 35
        i = [x[0] for x in LINKS].index(name)
        return 60, 35 + 50 * i

    def click_link(m, name, shift=True):
        # (A page that has just appeared takes a moment before its links take clicks.)
        m.wait("return gBrowser.selectedBrowser.browsingContext?.currentWindowGlobal && !gBrowser.selectedTab.hasAttribute('busy')", what="page loaded")
        time.sleep(0.3)
        m.js(CLICK_PAGE, *link(name), shift)

    def peek_open(m, url):
        m.wait("return Arcla.peekTab()?.linkedBrowser.currentURI.spec == arguments[0] && !Arcla.peekTab().hasAttribute('busy')", url, what=f"a Peek of {url}")
        time.sleep(0.5)
        return state(m)

    def peek_closed(m, selected):
        m.wait("return !Arcla.peekTab() && !gBrowser.tabs.some(t => t.hasAttribute('arcla-peek'))", what="the Peek closed")
        time.sleep(0.3)
        s = state(m)
        check(s["selected"] == selected and s["root"] is None and s["from"] is None, f"after closing: {s}")
        return s

    def open_tab(m, url, title):
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", url)
        m.wait("return gBrowser.selectedTab.label == arguments[0] && !gBrowser.selectedTab.hasAttribute('busy')", title, what=title)

    def key(m, k):
        m.js(KEY, *k)

    def sidebar(m):
        time.sleep(1)  # rows and the line settle (slides, the Peek growing or shrinking)
        return m.js(SIDEBAR)

    def same_sidebar(got, want, when):
        diff = {k: (want[k], got[k]) for k in want if got[k] != want[k]}
        check(not diff, f"the sidebar changed {when} (was, is): {diff}")

    def loose(m):
        return m.js(LOOSE)

    def set_links(m, where):
        """The setting, by the sidebar's own menu: its item is chosen as a click on it would."""
        m.js("""
          const menu = document.getElementById("arcla-sidebar-menu");
          menu.dispatchEvent(new Event("popupshowing"));
          document.getElementById(arguments[0]).doCommand();
        """, "arcla-sidebar-peek-" + where)

    proc, m, _ = launch(args.binary, prefs={**(ARCLA_PREFS if args.inject else {}), "arcla.github.base": "http://localhost:9"}, profile=profile)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        open_tab(m, base + "/a", "Page A")
        rows = state(m)["listed"]

        step("Shift+click a link: it opens in Peek over the page, not in a new window")
        click_link(m, "other")
        s = peek_open(m, other + "/c")
        check(s["windows"] == 1, f"a window was opened: {s}")
        check(s["root"] in ("opening", "open") and s["from"] == "Page A", f"drawn as a Peek over Page A: {s}")
        check(s["listed"] == rows, f"the Peek is listed in the sidebar: {s['listed']}, expected {rows}")
        check(s["card"] == [56, 64, 56, 28], f"the page is not where the card is: {s['card']}")
        check(s["bar"][:2] == [56, 28] and s["bar"][3] == 36, f"the bar: {s['bar']}")
        check(s["site"] == "localhost", f"the bar's site: {s['site']}")
        check(s["picture"] > 0, "no picture of the page behind it")
        check(s["split"], "no split view button")
        check(m.js("return gURLBar.value").find("localhost") >= 0, "the address pill does not show the Peek's address")
        shot(m, "light")

        step("Esc in the page closes it")
        m.js("gBrowser.selectedBrowser.focus()")
        key(m, ESC)
        peek_closed(m, "Page A")

        step("An Esc the page uses itself stays the page's")
        click_link(m, "other")
        peek_open(m, other + "/c")
        m.js(CLICK_PAGE, *BOX, False)
        m.wait("return gBrowser.selectedTab.label == 'Page C box'", what="the page's box open")
        key(m, ESC)
        time.sleep(0.8)
        s = state(m)
        check(s["peek"] == other + "/c", f"the Peek closed on the page's own Esc: {s}")
        check(s["selected"] == "Page C", f"the page did not get its Esc: {s}")
        key(m, ESC)
        peek_closed(m, "Page A")

        step("A click on the dimmed page beside it closes it")
        click_link(m, "other")
        peek_open(m, other + "/c")
        x, y = m.js("const r = document.getElementById('tabbrowser-tabbox').getBoundingClientRect(); return [r.x + 20, r.y + r.height / 2]")
        m.js(CLICK_AT, x, y)
        peek_closed(m, "Page A")

        step("The close button closes it")
        click_link(m, "other")
        peek_open(m, other + "/c")
        m.js("document.getElementById('arcla-peek-close').click()")
        peek_closed(m, "Page A")

        step("Picking another tab closes it; closing it goes back to the page")
        open_tab(m, base + "/e", "Page E")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")
        click_link(m, "other")
        peek_open(m, other + "/c")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page E'}")
        peek_closed(m, "Page E")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")
        click_link(m, "other")
        peek_open(m, other + "/c")
        m.js("gBrowser.removeTab(gBrowser.selectedTab)")
        peek_closed(m, "Page A")
        m.js(f"gBrowser.removeTab({TAB % 'Page E'})")

        step("Inside a Peek, links stay in it; Shift+click opens another Peek in its place")
        click_link(m, "other")
        peek_open(m, other + "/c")
        click_link(m, "same", shift=False)
        s = peek_open(m, other + "/b")
        check(s["peeks"] == 1 and s["from"] == "Page A", f"after a link inside it: {s}")
        m.js("gBrowser.goBack()")
        s = peek_open(m, other + "/c")
        click_link(m, "other")  # localhost/c again, from localhost/c: a new Peek
        time.sleep(1)
        s = state(m)
        check(s["peeks"] == 1 and s["from"] == "Page A" and s["peek"] == other + "/c", f"a Peek from a Peek: {s}")
        key(m, ESC)
        peek_closed(m, "Page A")

        step("Open as tab: it becomes a row right under Page A, and nothing reloads")
        click_link(m, "other")
        peek_open(m, other + "/c")
        inner = m.js("return gBrowser.selectedBrowser.browsingContext.currentWindowGlobal.innerWindowId")
        m.js("document.getElementById('arcla-peek-expand').click()")
        time.sleep(0.8)
        s = state(m)
        check(s["root"] is None and s["peeks"] == 0 and s["selected"] == "Page C", f"after Open as tab: {s}")
        i = s["listed"].index("Page A") if "Page A" in s["listed"] else -9
        check(s["listed"][i + 1:i + 2] == ["Page C"], f"Page C is not right under Page A: {s['listed']}")
        check(m.js("return gBrowser.selectedBrowser.browsingContext.currentWindowGlobal.innerWindowId") == inner, "the page was loaded again")
        shot(m, "kept")
        m.js(f"gBrowser.removeTab({TAB % 'Page C'})")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("Ctrl+Enter keeps it too")
        click_link(m, "other")
        peek_open(m, other + "/c")
        m.js("gBrowser.selectedBrowser.focus()")
        key(m, ("Enter", "Enter", 13, True))
        time.sleep(0.8)
        s = state(m)
        check(s["peeks"] == 0 and s["selected"] == "Page C" and "Page C" in s["listed"], f"after Ctrl+Enter: {s}")
        m.js(f"gBrowser.removeTab({TAB % 'Page C'})")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("Open in split view: Page A on the left, the Peek on the right")
        click_link(m, "other")
        peek_open(m, other + "/c")
        m.js("document.getElementById('arcla-peek-split').click()")
        m.wait(f"return {TAB % 'Page A'}.splitview && {TAB % 'Page A'}.splitview == {TAB % 'Page C'}.splitview", what="a split")
        time.sleep(0.8)
        s = state(m)
        order = m.js(f"return {TAB % 'Page A'}.splitview.tabs.map(t => t.label)")
        check(order == ["Page A", "Page C"] and s["selected"] == "Page C" and s["peeks"] == 0, f"the split: {order}, {s}")
        shot(m, "split")
        m.js(f"{TAB % 'Page A'}.splitview.unsplitTabs('menu_separate')")
        m.wait(f"return !{TAB % 'Page A'}.splitview", what="the split separated")
        m.js(f"gBrowser.removeTab({TAB % 'Page C'})")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("A dark space: the bar in the space's colours")
        light_bar = m.js("return getComputedStyle(document.getElementById('arcla-peek-bar')).color")
        m.js("Arcla.activeSpace.mode = 'dark'; Arcla.applyTheme()")
        time.sleep(0.5)
        click_link(m, "other")
        peek_open(m, other + "/c")
        dark_bar = m.js("return getComputedStyle(document.getElementById('arcla-peek-bar')).color")
        check(dark_bar != light_bar, f"the bar's text is {dark_bar} in both")
        shot(m, "dark")
        key(m, ESC)
        peek_closed(m, "Page A")
        m.js("Arcla.activeSpace.mode = 'light'; Arcla.applyTheme()")

        step("A pinned row: a plain click to another site opens in Peek, one on the same site in place")
        m.js(f"Arcla.setPinned({TAB % 'Page A'}, true)")
        check(m.js(f"return {TAB % 'Page A'}.linkedBrowser.browsingContext.isAppTab") is True, "the pinned row is not marked")
        click_link(m, "other", shift=False)
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page A" and s["windows"] == 1, f"from the pinned row: {s}")
        shot(m, "pinned")
        key(m, ESC)
        peek_closed(m, "Page A")
        click_link(m, "blank", shift=False)  # target=_blank to another site: also Peek
        peek_open(m, other + "/d")
        key(m, ESC)
        peek_closed(m, "Page A")
        tabs = len(state(m)["tabs"])
        click_link(m, "same", shift=False)
        m.wait(f"return {TAB % 'Page B'}", what="Page B in place")
        time.sleep(0.5)
        s = state(m)
        check(s["peek"] is None and len(s["tabs"]) == tabs and s["selected"] == "Page B", f"a link on the same site: {s}")
        m.js("gBrowser.goBack()")
        m.wait(f"return gBrowser.selectedTab.label == 'Page A'", what="back to Page A")
        m.js(f"Arcla.setPinned({TAB % 'Page A'}, false)")
        check(m.js(f"return {TAB % 'Page A'}.linkedBrowser.browsingContext.isAppTab") is False, "the unpinned row is still marked")

        step("An unpinned row: a plain click opens in place, as before")
        click_link(m, "other", shift=False)
        m.wait("return gBrowser.selectedTab.label == 'Page C'", what="Page C in place")
        s = state(m)
        check(s["peek"] is None, f"an unpinned row opened a Peek: {s}")
        m.js("gBrowser.goBack()")
        m.wait("return gBrowser.selectedTab.label == 'Page A'", what="back to Page A")
        click_link(m, "blank", shift=False)  # a link the page sends to a new tab: still a tab, as before
        m.wait("return gBrowser.selectedTab.label == 'Page D'", what="Page D in a new tab")
        s = state(m)
        check(s["peek"] is None and "Page D" in s["listed"], f"a new-tab link of an unpinned row: {s}")
        m.js("gBrowser.removeTab(gBrowser.selectedTab)")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("A tab moved into a folder and out again is marked and unmarked at once")
        app = f"return {TAB % 'Page A'}.linkedBrowser.browsingContext.isAppTab"
        m.js(f"Arcla.newFolder([{TAB % 'Page A'}])")
        time.sleep(0.5)
        check(m.js(app) is True, "a tab put in a folder is not marked")
        m.js(f"gBrowser.ungroupTab ? gBrowser.ungroupTab({TAB % 'Page A'}) : {TAB % 'Page A'}.group.ungroupTabs()")
        time.sleep(0.5)
        check(m.js(f"return !{TAB % 'Page A'}.group") and m.js(app) is False, "a tab taken out of its folder is still marked")
        m.js(f"Arcla.newFolder([{TAB % 'Page A'}])")
        time.sleep(0.5)
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("A new-tab link to the same site, from a tab in a closed folder: a tab at the top of the list below the line")
        open_tab(m, base + "/d", "Page D")  # a row below the line, for the new one to go above
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}; {TAB % 'Page A'}.group.collapsed = true;")
        time.sleep(0.5)
        click_link(m, "sameblank", shift=False)
        m.wait("return gBrowser.selectedTab.label == 'Page F'", what="Page F in a new tab")
        time.sleep(0.5)
        s = state(m)
        got = m.js(f"""
          const t = {TAB % 'Page F'}, loose = Arcla.tabsIn(Arcla.activeId).filter(t => !Arcla.isRowPinned(t));
          return {{ folder: !!t.group, pinned: Arcla.isRowPinned(t), loose: loose.map(t => t.label),
                   closed: {TAB % 'Page A'}.group.collapsed, app: t.linkedBrowser.browsingContext.isAppTab }};
        """)
        check(s["peek"] is None and not got["folder"] and not got["pinned"] and got["app"] is False,
              f"the link's tab joined the folder: {got}, {s}")
        check(got["loose"][:2] == ["Page F", "Page D"], f"the link's tab is not the first below the line: {got}")
        check(got["closed"], "the closed folder was opened by the link")
        shot(m, "folder-link")
        m.js(f"gBrowser.removeTab({TAB % 'Page F'}); gBrowser.removeTab({TAB % 'Page D'});"
             f"{TAB % 'Page A'}.group.collapsed = false; gBrowser.selectedTab = {TAB % 'Page A'};")
        time.sleep(0.5)

        step("Over a tab in a folder: links to other sites stay in the Peek; kept, it is in the folder")
        click_link(m, "other", shift=False)
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page A", f"from the folder: {s}")
        check(m.js("return Arcla.peekTab().linkedBrowser.browsingContext.isAppTab") is False, "the Peek is marked as an app tab")
        synced = m.js("return [...Arcla.syncProject().values()].filter(r => r.kind == 'pin').map(r => r.url)")
        check(base + "/a" in synced and other + "/c" not in synced, f"Sync's rows with a Peek open over a folder's tab: {synced}")
        m.js("gBrowser.selectedBrowser.fixupAndLoadURIString(arguments[0], { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() })", base + "/b")
        s = peek_open(m, base + "/b")
        click_link(m, "other", shift=False)  # 127.0.0.1 to localhost, inside the Peek
        s = peek_open(m, other + "/c")
        check(s["peeks"] == 1 and s["from"] == "Page A", f"a link to another site inside the Peek: {s}")
        m.js("document.getElementById('arcla-peek-expand').click()")
        time.sleep(0.8)
        folder = m.js(f"return [{TAB % 'Page A'}.group?.id, {TAB % 'Page C'}.group?.id, {TAB % 'Page C'}.linkedBrowser.browsingContext.isAppTab]")
        check(folder[0] and folder[0] == folder[1] and folder[2] is True, f"kept from a folder: {folder}")
        m.js(f"gBrowser.removeTab({TAB % 'Page C'})")
        m.js(f"{TAB % 'Page A'}.group.ungroupTabs()")
        time.sleep(0.5)
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("Over a split view: kept, it comes right after the split")
        open_tab(m, base + "/b", "Page B")
        m.js(f"gBrowser.addTabSplitView([{TAB % 'Page A'}, {TAB % 'Page B'}], {{ insertBefore: {TAB % 'Page A'} }}); gBrowser.selectedTab = {TAB % 'Page A'}")
        m.wait(f"return {TAB % 'Page A'}.splitview", what="a split")
        time.sleep(0.5)
        click_link(m, "other")
        s = peek_open(m, other + "/c")
        check(not s["split"], f"a split button over a split: {s}")
        m.js("document.getElementById('arcla-peek-expand').click()")
        time.sleep(0.8)
        after = m.js(f"""const a = {TAB % 'Page A'}, c = {TAB % 'Page C'};
          return [!!a.splitview, !c.splitview, gBrowser.tabs.indexOf(c) == Math.max(...a.splitview.tabs.map(t => gBrowser.tabs.indexOf(t))) + 1]""")
        check(after == [True, True, True], f"kept from a split (split stays, Page C not in it, right after it): {after}")
        m.js(f"{TAB % 'Page A'}.splitview.unsplitTabs('menu_separate')")
        m.wait(f"return !{TAB % 'Page A'}.splitview", what="the split separated")
        m.js(f"gBrowser.removeTab({TAB % 'Page C'}); gBrowser.removeTab({TAB % 'Page B'})")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")

        step("A favorite: a link to another site opens in Peek, over the favorite; kept, it goes below the line")
        open_tab(m, base + "/e", "Page E")
        m.js(f"Arcla.setPinned({TAB % 'Page E'}, true)")
        open_tab(m, base + "/b", "Page B")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")
        m.js(f"gBrowser.pinTab({TAB % 'Page A'})")
        time.sleep(0.5)
        click_link(m, "other", shift=False)
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page A" and not s["split"], f"from the favorite: {s}")
        shot(m, "favorite")
        m.js("document.getElementById('arcla-peek-expand').click()")
        time.sleep(0.8)
        s = state(m)
        check(s["peeks"] == 0 and s["listed"] == ["Page E", "Page C", "Page B"], f"kept from a favorite: {s}")
        check(m.js(f"return !Arcla.isRowPinned({TAB % 'Page C'})"), "kept from a favorite, it was pinned")

        # From here: the favorite Page A; pinned rows Page E, Page D, Page F; below the line Page B, Page G.
        m.js(f"gBrowser.removeTab({TAB % 'Page C'})")
        for name, title in (("d", "Page D"), ("f", "Page F")):
            open_tab(m, base + "/" + name, title)
            m.js(f"Arcla.setPinned({TAB % title}, true)")
        open_tab(m, base + "/g", "Page G")
        m.js(f"gBrowser.moveTabAfter({TAB % 'Page D'}, {TAB % 'Page E'}); gBrowser.moveTabAfter({TAB % 'Page G'}, {TAB % 'Page B'})")
        time.sleep(0.5)
        pinned = m.js(PINNED)
        check(pinned == ["Page E", "Page D", "Page F"] and loose(m) == ["Page B", "Page G"], f"the rows to start from: {pinned}, {loose(m)}")

        step("A Peek from a pinned row leaves every row of the sidebar where it was (issue #63)")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page D'}")  # the middle one of three
        before = sidebar(m)
        check([r[0] for r in before["rows"]] == ["Page A*", "Page E", "Page D", "Page F", "Page B", "Page G"], f"the rows drawn: {before['rows']}")
        # (A row is [label, left, top, width, height]; the others [left, top, width, height].)
        check(before["clear"][1] >= before["rows"][3][2] + before["rows"][3][4] and before["newTab"][1] >= before["clear"][1]
              and before["rows"][4][2] >= before["newTab"][1] + before["newTab"][3],
              f"the line and New Tab are not between the last pinned row and the first one below: {before}")
        shot(m, "sidebar-before")
        click_link(m, "other", shift=False)
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page D", f"from the pinned row: {s}")
        same_sidebar(sidebar(m), before, "with a Peek open over a pinned row")
        shot(m, "sidebar-peek")
        key(m, ESC)
        peek_closed(m, "Page D")
        same_sidebar(sidebar(m), before, "after the Peek over a pinned row closed")
        # Again from the last pinned row, and closed by its button.
        m.js(f"gBrowser.selectedTab = {TAB % 'Page F'}")
        before = sidebar(m)
        click_link(m, "other", shift=False)
        peek_open(m, other + "/c")
        same_sidebar(sidebar(m), before, "with a Peek open over the last pinned row")
        m.js("document.getElementById('arcla-peek-close').click()")
        peek_closed(m, "Page F")
        same_sidebar(sidebar(m), before, "after the Peek over the last pinned row closed")

        step("A row dragged next to the tab under a Peek keeps its side of the line")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page D'}")
        click_link(m, "other", shift=False)
        peek_open(m, other + "/c")
        m.js(f"gBrowser.moveTabAfter({TAB % 'Page F'}, {TAB % 'Page D'})")  # where it already is, but for the Peek's own tab
        m.js(f"gBrowser.moveTabBefore({TAB % 'Page E'}, {TAB % 'Page F'})")
        time.sleep(0.5)
        pinned = m.js(PINNED)
        check(pinned == ["Page D", "Page E", "Page F"] and loose(m) == ["Page B", "Page G"], f"rows moved beside a Peek: {pinned}, {loose(m)}")
        # The Peek's own tab moved (an extension can): it is not made a pinned row by the rows around it.
        m.js(f"gBrowser.moveTabBefore(Arcla.peekTab(), {TAB % 'Page F'})")
        time.sleep(0.5)
        check(m.js("const p = Arcla.peekTab(); return !!p && !Arcla.isRowPinned(p)"), "the Peek's own tab was pinned by a move")
        check(m.js(PINNED) == ["Page D", "Page E", "Page F"], f"rows after the Peek's own tab moved: {m.js(PINNED)}")
        key(m, ESC)
        peek_closed(m, "Page D")
        m.js(f"gBrowser.moveTabBefore({TAB % 'Page E'}, {TAB % 'Page D'})")
        time.sleep(0.5)

        step("A Peek from a favorite leaves the sidebar as it was")
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")
        before = sidebar(m)
        click_link(m, "other", shift=False)
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page A", f"from the favorite: {s}")
        same_sidebar(sidebar(m), before, "with a Peek open over a favorite")
        key(m, ESC)
        peek_closed(m, "Page A")
        same_sidebar(sidebar(m), before, "after the Peek over a favorite closed")

        step("A Peek by Shift+click from a row below the line leaves the sidebar as it was")
        for title in ("Page B", "Page G"):  # the first row below the line, and the last
            m.js(f"gBrowser.selectedTab = {TAB % title}")
            before = sidebar(m)
            click_link(m, "other")
            s = peek_open(m, other + "/c")
            check(s["from"] == title, f"from {title}: {s}")
            same_sidebar(sidebar(m), before, f"with a Peek open over {title}")
            key(m, ESC)
            peek_closed(m, title)
            same_sidebar(sidebar(m), before, f"after the Peek over {title} closed")

        step("Ctrl+click and a middle click on a link in a pinned row open a tab at the top of the list, never a Peek")
        check(m.js(f"return Services.prefs.getBoolPref('{PREF}', true)") is True, "links of pinned rows do not open in Peek to start with")
        for how in ("accel", "middle"):
            m.js(f"gBrowser.selectedTab = {TAB % 'Page D'}")
            click_link(m, "other", shift=how)
            m.wait(f"return {TAB % 'Page C'} && !{TAB % 'Page C'}.hasAttribute('busy')", what=f"Page C in a tab ({how})")
            time.sleep(0.5)
            s = state(m)
            check(s["peeks"] == 0 and s["root"] is None and s["windows"] == 1, f"{how}: a Peek, or a window: {s}")
            check(loose(m) == ["Page C", "Page B", "Page G"], f"{how}: the new tab is not the first row below the line: {loose(m)}")
            check(m.js(f"return !{TAB % 'Page C'}.group && !Arcla.isRowPinned({TAB % 'Page C'})"), f"{how}: the new tab is pinned")
            m.js(f"gBrowser.removeTab({TAB % 'Page C'})")
            time.sleep(0.3)
        m.js(f"gBrowser.selectedTab = {TAB % 'Page A'}")  # the favorite
        click_link(m, "other", shift="accel")
        m.wait(f"return {TAB % 'Page C'} && !{TAB % 'Page C'}.hasAttribute('busy')", what="Page C in a tab, from the favorite")
        time.sleep(0.5)
        s = state(m)
        check(s["peeks"] == 0 and loose(m) == ["Page C", "Page B", "Page G"], f"Ctrl+click in a favorite: {s}, {loose(m)}")
        m.js(f"gBrowser.removeTab({TAB % 'Page C'})")

        step("The setting: links in pinned tabs and favorites open in a new tab; Shift+click still opens a Peek")
        radio = "return ['peek', 'tab'].map(x => document.getElementById('arcla-sidebar-peek-' + x).getAttribute('checked') == 'true')"
        m.js("document.getElementById('arcla-sidebar-menu').dispatchEvent(new Event('popupshowing'))")
        check(m.js(radio) == [True, False], f"the menu does not show Peek as the choice: {m.js(radio)}")
        set_links(m, "tab")
        check(m.js(f"return Services.prefs.getBoolPref('{PREF}', true)") is False, "choosing A New Tab did not change the setting")
        m.js("document.getElementById('arcla-sidebar-menu').dispatchEvent(new Event('popupshowing'))")
        check(m.js(radio) == [False, True], f"the menu does not show A New Tab as the choice: {m.js(radio)}")
        for title in ("Page D", "Page A"):  # a pinned row, the favorite
            m.js(f"gBrowser.selectedTab = {TAB % title}")
            time.sleep(0.3)
            click_link(m, "other", shift=False)
            m.wait("return gBrowser.selectedTab.label == 'Page C' && !gBrowser.selectedTab.hasAttribute('busy')", what=f"Page C in a new tab, from {title}")
            time.sleep(0.5)
            s = state(m)
            check(s["peeks"] == 0 and s["root"] is None and s["from"] is None and s["windows"] == 1, f"from {title} with Peek off: {s}")
            check(loose(m) == ["Page C", "Page B", "Page G"], f"from {title}: the new tab is not the first row below the line: {loose(m)}")
            check(m.js(f"return !{TAB % 'Page C'}.group && !Arcla.isRowPinned({TAB % 'Page C'})"), f"from {title}: the new tab is pinned")
            check(m.js(f"return {TAB % title}.linkedBrowser.currentURI.spec") == base + ("/d" if title == "Page D" else "/a"),
                  f"{title} itself went to the link")
            if title == "Page D":
                shot(m, "setting-tab")
            m.js("gBrowser.removeTab(gBrowser.selectedTab)")
            time.sleep(0.3)
        m.js(f"gBrowser.selectedTab = {TAB % 'Page D'}")
        tabs = len(state(m)["tabs"])
        click_link(m, "same", shift=False)  # a link on the same site: in place, as with Peek on
        m.wait(f"return {TAB % 'Page B'} && gBrowser.selectedTab.label == 'Page B'", what="Page B in place")
        time.sleep(0.5)
        s = state(m)
        check(s["peek"] is None and len(s["tabs"]) == tabs, f"a link on the same site with Peek off: {s}")
        m.js("gBrowser.goBack()")
        m.wait("return gBrowser.selectedTab.label == 'Page D'", what="back to Page D")
        before = sidebar(m)
        click_link(m, "other")  # Shift+click
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page D" and s["windows"] == 1, f"Shift+click in a pinned row with Peek off: {s}")
        same_sidebar(sidebar(m), before, "with a Shift+click Peek open over a pinned row")
        key(m, ESC)
        peek_closed(m, "Page D")

        step("The setting back to Peek: a plain click in a pinned row opens a Peek again")
        set_links(m, "peek")
        check(m.js(f"return Services.prefs.getBoolPref('{PREF}', true)") is True, "choosing Peek did not change the setting")
        click_link(m, "other", shift=False)
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page D", f"with the setting back to Peek: {s}")
        key(m, ESC)
        peek_closed(m, "Page D")

        step("Clear with a Peek open over a pinned row: the rows below the line go to the Archive, the Peek's page does not")
        click_link(m, "other", shift=False)
        peek_open(m, other + "/c")
        m.js("Arcla.clearTabs()")
        m.wait(f"return !{TAB % 'Page B'} && !{TAB % 'Page G'}", what="the rows below the line cleared")
        time.sleep(0.8)
        archived = m.js("return Arcla.archive.map(e => e.url)")
        check(sorted(archived) == sorted([base + "/b", base + "/g"]), f"the Archive after Clear: {archived}")
        s = state(m)
        check(s["peek"] == other + "/c" and s["from"] == "Page D", f"the Peek over a pinned row after Clear: {s}")
        key(m, ESC)
        peek_closed(m, "Page D")

        step("Clear with a Shift+click Peek open over a row below the line: the Peek closes with its row")
        open_tab(m, base + "/b", "Page B")
        click_link(m, "other")
        s = peek_open(m, other + "/c")
        check(s["from"] == "Page B", f"from Page B: {s}")
        m.js("Arcla.clearTabs()")
        m.wait(f"return !{TAB % 'Page B'}", what="Page B cleared")
        s = peek_closed(m, "Page E")  # the first pinned row is what stays on screen
        check(s["tabs"] == ["Page A*", "Page E", "Page D", "Page F"], f"tabs left after Clear: {s}")
        archived = m.js("return Arcla.archive.map(e => e.url)")
        check(other + "/c" not in archived and archived.count(base + "/b") == 2, f"the Archive after the second Clear: {archived}")
    finally:
        close(proc, m)
        server.shutdown()
        shutil.rmtree(profile, ignore_errors=True)

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nall Peek steps pass")


if __name__ == "__main__":
    main()
