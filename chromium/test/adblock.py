#!/usr/bin/env python3
"""The ad blocker in the Chromium build (docs/firefox-design.md, "Ad blocker"): uBlock Origin Lite,
shipped with Arcla.

  adblock.py BINARY [--out DIR]

BINARY is a built Arcla with the package beside it (out/Arcla/arcla/ublock.crx and ublock.json, put
there by chromium/scripts/build.ps1).

On a new profile: uBlock Origin Lite is installed and on without anything being done, as an ordinary
extension from the store (it can be turned off, removed and updated), no tab opened for it. As in Arc
it has no button of its own by the address (nor in the window's corner when the sidebar is hidden): it
is in the extensions menu (the bottom row's extensions button) like any extension. A test page whose
script comes from an ad server (ad-balancer.net, in the lists inside the extension) gets no script, and
the request never reaches the server. Its row in the extensions menu opens the extension's own panel at
the button; the panel's switch for the site lets the same request through on that site and nowhere
else. "Block Ads and Trackers" in the sidebar's right-click menu turns it off everywhere and on again.
After a restart it is still there, with the site's exception. Removed from its row's three-dots menu, it stays
removed after a restart, and the menu says so. A profile that existed before gets it on its first
start with an Arcla that has it. Like every extension, it does not run in a private window unless
allowed there on the Extensions page.

The lists are the ones inside the extension: nothing is downloaded. Every name, ad-balancer.net included,
is this computer (--host-resolver-rules), served by a server of its own on 127.0.0.1. The real mouse and
keyboard are not used. Screenshots go to DIR (default: test/out): adblock-*.png.
"""
import argparse
import ctypes
import ctypes.wintypes
import http.server
import json
import os
import re
import shutil
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cdp  # noqa: E402
from menus import popups, new_popup, button_on_screen, near_button  # noqa: E402

with open(os.path.join(os.path.dirname(HERE), "ublock.conf"), encoding="utf-8") as _f:
    UBLOCK = dict(re.findall(r"^(UBLOCK_\w+)=(\S+)", _f.read(), re.M))
ID = UBLOCK["UBLOCK_ID"]
AD_HOST = "ad-balancer.net"  # in Peter Lowe's list and EasyList, two of the lists it starts with
SITE = "news.arcla-test.example"  # the site whose ads are let through
OTHER = "blog.arcla-test.example"  # another site, where they stay blocked
PORT = [0]
HITS = []  # (host, path) of every request the server got
HITS_LOCK = threading.Lock()
VK_UP, VK_DOWN, VK_RETURN, VK_ESCAPE = 0x26, 0x28, 0x0D, 0x1B
user32 = ctypes.windll.user32

PAGE = """<!doctype html><meta charset=utf-8><title>Ad test</title>
<body style="font:16px system-ui;margin:48px;max-width:640px;color:#222">
<h1 style="font-size:26px">Autumn on the coast</h1>
<p>A made-up article on a made-up site. The box below is an ad slot: the ad's script comes from
ad-balancer.net, an ad server in uBlock Origin Lite's lists.</p>
<div id=slot style="margin:24px 0;padding:28px;border-radius:12px;font:600 20px system-ui;text-align:center;
 background:#e7f6ea;color:#17622d;border:2px solid #9bd3a8">No ad: the request to ad-balancer.net was blocked</div>
<p>The article goes on here.</p>
<script src="http://%(ad)s:%(port)d/ads/banner.js" onerror="document.body.dataset.ad = 'blocked'"></script>
</body>"""

AD_SCRIPT = """document.body.dataset.ad = "loaded";
const slot = document.getElementById("slot");
slot.textContent = "AD: this banner came from ad-balancer.net";
slot.style.cssText += ";background:#fde7e4;color:#9a1c10;border-color:#f2a59b";
"""


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with HITS_LOCK:
            HITS.append(((self.headers.get("Host") or "").split(":")[0], self.path))
        if self.path.startswith("/ads/"):
            body, kind = AD_SCRIPT.encode(), "text/javascript"
        elif self.path.split("?")[0] in ("/", "/article"):
            body, kind = (PAGE % {"ad": AD_HOST, "port": PORT[0]}).encode(), "text/html; charset=utf-8"
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# The sidebar's top row: no button of the ad blocker's (by id, or any other button the row did not have
# before it came), and where the AI and sidebar buttons are.
TOP_ROW = """(() => {
  const box = id => { const e = document.getElementById(id);
    if (!e || e.hidden) return null; const r = e.getBoundingClientRect();
    return r.width ? [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)] : null; };
  const shown = [...document.querySelectorAll('#toprow > button')]
      .filter(b => !b.hidden && b.getBoundingClientRect().width).map(b => b.id);
  return {adblock: !!document.getElementById('adblock-button'), shown, ai: box('ai-button'),
          sidebar: box('sidebar-button'), width: innerWidth};
})()"""

# What the Extensions page knows about it (its own API, asked from that page).
INFO = """new Promise(done => chrome.developerPrivate.getExtensionsInfo(
  {includeDisabled: true, includeTerminated: true}, list => {
    const i = (list || []).find(e => e.id == %s);
    done(!i ? null : {name: i.name, version: i.version, state: i.state,
      location: i.location, mayModify: i.userMayModify, updateUrl: i.updateUrl, type: i.type,
      incognito: i.incognitoAccess, controlled: i.controlledInfo || null,
      mustRemainInstalled: i.mustRemainInstalled}); }))"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    PORT[0] = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site, other = f"http://{SITE}:{PORT[0]}/article", f"http://{OTHER}:{PORT[0]}/article"
    rules = (f"--host-resolver-rules=MAP {AD_HOST} 127.0.0.1, MAP {SITE} 127.0.0.1, MAP {OTHER} 127.0.0.1, "
             "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost")
    problems = []
    s = {"n": 0, "name": "", "proc": None, "browser": None, "profile": None, "sidebar": None, "tab": None}
    profiles = []

    def step(name):
        s["n"] += 1
        s["name"] = name
        print(f"step {s['n']}. {name}", flush=True)

    def check(ok, message):
        if not ok:
            problems.append(f"step {s['n']} ({s['name']}): {message}")
            print(f"  PROBLEM: {message}", flush=True)

    def wait_for(get, test, what, timeout=15):
        end = time.time() + timeout
        while True:
            value = get()
            if test(value):
                return value
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what}; last: {value}")
            time.sleep(0.1)

    def start(profile=None, extra=(), first=None, tab=True):
        first = first or site
        proc, browser, profile = cdp.launch(args.binary, args=[first, rules, *extra], profile=profile)
        if profile not in profiles:
            profiles.append(profile)
        s.update(proc=proc, browser=browser, profile=profile)
        s["sidebar"] = browser.page("chrome://arcla/")
        s["sidebar"].wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        s["tab"] = browser.page(first) if tab else None
        if tab:
            s["tab"].wait("document.readyState == 'complete'", what="the first page")

    def stop(keep=True):
        cdp.quit(s["proc"], s["browser"], s["profile"], keep_profile=keep)

    def top_row():
        return s["sidebar"].js(TOP_ROW)

    def wait_state(want, what, timeout=30):
        """Waits until the Extensions page says the extension is `want` (ENABLED, DISABLED, or None for
        not installed), asking it once a second."""
        end = time.time() + timeout
        while True:
            i = info()
            if (i["state"] if i else None) == want:
                return i
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what}; last: {i}")
            time.sleep(1)

    def new_window(pid, before, what, width, height, timeout=10):
        """A new window of the browser's at least `width` x `height`: a menu or a panel, not the small
        tooltip window that a pointer resting on a button brings."""
        end = time.time() + timeout
        while True:
            big = {h: r for h, r in popups(pid).items()
                   if h not in before and r[2] - r[0] >= width and r[3] - r[1] >= height}
            if big:
                return next(iter(big.items()))
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what}")
            time.sleep(0.1)

    def menu_click(hwnd, x, y):
        """A left click at (x, y) of one of the browser's popup windows, sent to it as messages."""
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM,
                                        ctypes.wintypes.LPARAM]
        at = (y << 16) | (x & 0xFFFF)
        for message, held in ((0x0200, 0), (0x0201, 0x0001), (0x0202, 0)):
            user32.SendMessageW(hwnd, message, held, at)

    def extensions_menu():
        """Opens the extensions menu from the bottom row's button: (its window, the extension's card in it
        as (left, top, right, bottom) of the window, the button on the screen). The card is the only
        light blue box in the menu (Chromium draws the extensions there as cards; this one is the only
        extension)."""
        pid = s["browser"].pid
        button = button_on_screen(s["browser"], s["sidebar"], "#arcla-extensions-btn")
        # A bubble closes when the window's activation changes (as just after a private window
        # closed): one that closed by itself is opened again.
        for attempt in range(3):
            before = popups(pid)
            s["sidebar"].click("#arcla-extensions-btn")
            root, box = new_window(pid, before, "the extensions menu", 300, 150)
            near_button(button, box, "the extensions menu")
            time.sleep(0.8)  # it fades in, and takes no clicks until it has
            if root in popups(pid):
                break
            print("  (the extensions menu closed by itself; opened again)", flush=True)
            time.sleep(0.5)
        end = time.time() + 5
        while True:
            time.sleep(0.3)
            width, height, data = cdp._grab_window(root)
            px = lambda x, y: tuple(data[(y * width + x) * 4:(y * width + x) * 4 + 3][::-1])
            card = lambda c: sum(c) > 600 and c[2] > c[0] + 4 and c != (255, 255, 255)

            def longest(points):
                """The longest run of consecutive numbers in `points` (text's bluish edges make short ones)."""
                best, run = [], []
                for p in points:
                    run = run + [p] if run and p == run[-1] + 1 else [p]
                    best = run if len(run) > len(best) else best
                return best

            ys = longest([y for y in range(height) if card(px(width // 2, y))])
            if len(ys) > 40:
                # (Along its top edge, clear of the icon, the name and the switch.)
                xs = longest([x for x in range(width) if card(px(x, ys[0] + 4))])
                if len(xs) > width // 2:
                    return root, (xs[0], ys[0], xs[-1], ys[-1]), button
            if time.time() > end:
                grab(root, "extensions-menu-no-card")
                raise AssertionError("no extension's card in the extensions menu")

    def go(url):
        s["tab"].js("window.__old = true")
        s["tab"].send("Page.navigate", url=url)
        s["tab"].wait("!window.__old && document.readyState == 'complete' && !!document.body.dataset.ad",
                      what=f"{url} loaded, its ad loaded or blocked")
        time.sleep(0.2)
        return s["tab"].js("document.body.dataset.ad")

    def hits():
        with HITS_LOCK:
            found = [h for h in HITS if h[0] == AD_HOST]
            HITS.clear()
            return found

    def info():
        """Opens the Extensions page in a tab, asks it, and closes the tab."""
        made = s["browser"].new_tab("chrome://extensions/")
        page = cdp.Page(made)
        try:
            page.wait("document.readyState == 'complete' && !!chrome.developerPrivate", what="the Extensions page")
            return page.js(INFO % json.dumps(ID))
        finally:
            page.send("Page.close")
            page.close()
            time.sleep(0.5)

    def shot(tag):
        time.sleep(0.5)
        s["browser"].screenshot(os.path.join(args.out, f"adblock-{s['n']:02d}-{tag}.png"))

    def grab(hwnd, tag):
        width, height, data = cdp._grab_window(hwnd)
        cdp._write_png(os.path.join(args.out, f"adblock-{s['n']:02d}-{tag}.png"), width, height, data)

    def keys(root, *vks):
        for vk in vks:
            user32.PostMessageW(root, 0x0100, vk, 0)
            time.sleep(0.25)

    def sidebar_menu(*vks, picture=None):
        """The sidebar's right-click menu, the keys given, and closed."""
        pid = s["browser"].pid
        for attempt in range(3):
            before = popups(pid)
            s["sidebar"].js("arcla.top.handler.showSidebarMenu(120, 400)")
            try:
                root, _ = new_popup(pid, before, "the sidebar's menu", timeout=5 if attempt < 2 else 10)
                break
            except AssertionError:
                if attempt == 2:
                    raise
                print("  (the sidebar's menu did not open; asked again)", flush=True)
        time.sleep(0.4)
        # Up from nothing is the last line, Keyboard Shortcuts...; the one above it is the ad blocker's.
        keys(root, *vks[:-1]) if vks else None
        if picture:
            time.sleep(0.3)
            grab(root, picture)
        if vks:
            keys(root, vks[-1])
        for _ in range(3):
            if root in popups(pid):
                keys(root, VK_ESCAPE)
        check(root not in popups(pid), "the sidebar's menu did not close")
        time.sleep(0.4)

    def tabs():
        return s["sidebar"].js("[...document.querySelectorAll('.row.tab .title')].map(e => e.textContent)")

    def extension_pages():
        return [t.get("url") for t in s["browser"].targets()
                if t.get("type") == "page" and t.get("url", "").startswith("chrome-extension://")]

    try:
        start()

        step("A new profile: uBlock Origin Lite is there and on, without anything installed by hand")
        i = wait_state("ENABLED", "the extension installed and on")
        check(i is not None, "the Extensions page does not know the extension")
        if i:
            check(i["name"] == "uBlock Origin Lite" and i["version"] == UBLOCK["UBLOCK_VERSION"], f"which one: {i}")
            check(i["state"] == "ENABLED", f"not on: {i}")
            # An ordinary extension from the store: not put there by a policy, can be changed and removed.
            check(i["location"] == "FROM_STORE", f"not counted as from the store: {i}")
            check(i["mayModify"] and not i["mustRemainInstalled"] and not i["controlled"],
                  f"it cannot be turned off or removed: {i}")
            check(i["updateUrl"] == "" or "clients2.google.com" in i["updateUrl"], f"updates from elsewhere: {i}")
            check(i["incognito"] and not i["incognito"]["isActive"], f"it runs in private windows: {i}")
        check(tabs() == ["Ad test"], f"a tab was opened for it: {tabs()}")
        check(not extension_pages(), f"a page of the extension is open: {extension_pages()}")

        step("As in Arc, no button of its own by the address, nor in the corner with the sidebar hidden")
        b = top_row()
        check(not b["adblock"], f"the sidebar has an ad blocker's button: {b}")
        check(b["shown"] == ["back", "forward", "reload", "ai-button", "sidebar-button"], f"the top row's buttons: {b}")
        if b["ai"] and b["sidebar"]:
            check(b["ai"][0] + 28 + 2 == b["sidebar"][0], f"the AI button not 2 before the sidebar button: {b}")
        shot("top-row")
        # The sidebar hidden: the corner keeps only the sidebar and AI buttons (70 wide, as with no ad blocker).
        s["sidebar"].click("#sidebar-button")
        wait_for(top_row, lambda v: v["width"] <= 100, "the sidebar hidden")
        time.sleep(0.5)
        h = top_row()
        check(h["shown"] == ["ai-button", "sidebar-button"] and h["width"] == 70, f"hidden: the corner: {h}")
        shot("sidebar-hidden")
        s["sidebar"].click("#sidebar-button")
        wait_for(top_row, lambda v: v["width"] > 100, "the sidebar back")
        time.sleep(0.5)

        step("A page with an ad: the ad server's script is blocked and never requested")
        hits()
        check(go(site) == "blocked", "the ad's script ran")
        check(not hits(), "the request reached the ad server")
        shot("blocked")

        step("The extensions menu lists it; its row opens uBlock Origin Lite's panel at the button")
        pid = s["browser"].pid
        menu, card, ext_button = extensions_menu()
        grab(menu, "extensions-menu")
        before = popups(pid)
        # Its name, at the card's left (the icon and the name are the button that runs the extension).
        menu_click(menu, card[0] + 80, card[1] + 28)
        root, box = new_window(pid, before, "the extension's panel", 200, 150)
        wait_for(lambda: menu in popups(pid), lambda v: not v, "the extensions menu to close")
        panel = s["browser"].page(f"chrome-extension://{ID}/popup.html")
        panel.wait("document.readyState == 'complete' && !document.body.classList.contains('loading')",
                   what="the panel drawn")
        time.sleep(0.8)
        check(panel.js("document.querySelector('#hostname').textContent.replace(/\\u00ad/g, '')") == SITE,
              "the panel is not for the page on screen: " + repr(panel.js("document.querySelector('#hostname').textContent")))
        # At the extensions button, starting at its left (the bubble's own shadow is a few pixels of the window).
        near_button(ext_button, box, "the extension's panel")
        check(abs(box[0] - ext_button[0]) <= 48, f"the panel's left {box[0]} is not at the button's {ext_button[0]}")
        grab(root, "panel")
        level = panel.js("document.querySelector('.filteringModeSlider').dataset.level")
        check(level in ("1", "2", "3"), f"the panel says it is not filtering here: level {level}")

        step("The panel's switch for this site: the same request goes through here, and only here")
        hits()
        s["tab"].js("window.__old = true")
        panel.click('.filteringModeSlider span[data-level="0"]')
        # The extension loads the page again by itself.
        s["tab"].wait("!window.__old && document.readyState == 'complete' && !!document.body.dataset.ad",
                      what="the page loaded again after the switch")
        time.sleep(0.3)
        check(s["tab"].js("document.body.dataset.ad") == "loaded", "the ad is still blocked on the site let through")
        check((AD_HOST, "/ads/banner.js") in hits(), "the request did not reach the ad server")
        if root in popups(pid):
            keys(root, VK_ESCAPE)
        if root in popups(pid):
            # (or it goes when the page takes the keyboard)
            s["browser"].window_click(800, 600)
        wait_for(lambda: root in popups(pid), lambda v: not v, "the panel to close")
        shot("allowed")
        check(go(other) == "blocked", "the other site's ad is not blocked")
        check(not hits(), "the other site's request reached the ad server")
        check(go(site) == "loaded", "the site's exception did not last")
        hits()

        step('The sidebar\'s right-click menu: "Block Ads and Trackers" is ticked; unticked, nothing is blocked')
        sidebar_menu(VK_UP, VK_UP, picture="menu-ticked")
        sidebar_menu(VK_UP, VK_UP, VK_RETURN)
        i = wait_state("DISABLED", "the extension turned off, as its switch on the Extensions page does")
        check(i and i["state"] == "DISABLED", f"not turned off as its switch on the Extensions page does: {i}")
        check(go(other) == "loaded", "still blocking while turned off")
        check((AD_HOST, "/ads/banner.js") in hits(), "the request did not reach the ad server")
        sidebar_menu(VK_UP, VK_UP, picture="menu-unticked")
        shot("off")

        step("Ticked again: it blocks again")
        sidebar_menu(VK_UP, VK_UP, VK_RETURN)
        i = wait_state("ENABLED", "the extension on again")
        check(i and i["state"] == "ENABLED", f"not on again: {i}")
        time.sleep(1)
        hits()
        check(go(other) == "blocked", "not blocking after being turned on again")
        check(not hits(), "the request reached the ad server")
        check(go(site) == "loaded", "the site's exception was lost by turning it off and on")

        step("In a space with its own logins (its own cookies and site storage): blocked there too")
        sb = s["sidebar"]
        sb.js("arcla.top.handler.addSpace()")
        sb.wait("arcla.spaces.spaces.length == 2 && arcla.spaces.spaces[1].logins != ''"
                " && document.querySelector('#arcla-space-name').textContent == 'Space 2'", what="a second space")
        hits()
        there = cdp.Page(s["browser"].new_tab(other))
        there.wait("document.readyState == 'complete' && !!document.body.dataset.ad", what="the page in the new space")
        check(there.js("document.body.dataset.ad") == "blocked", "the ad's script ran in a space with its own logins")
        check(not hits(), "the request reached the ad server from a space with its own logins")
        there.send("Page.close")
        time.sleep(0.5)
        # The space goes again (its logins with it, which is asked about first).
        sb.js("arcla.top.handler.deleteSpace(arcla.spaces.spaces[1].id)")
        asked = s["browser"].page("chrome://arcla/sheet.html")
        asked.wait("[...document.querySelectorAll('#arcla-arc button')].some(b => b.textContent == 'Delete Space')",
                   what="the question before deleting the space's logins")
        asked.js("[...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == 'Delete Space')"
                 ".setAttribute('data-press', '')")
        asked.click("#arcla-arc button[data-press]")
        sb.wait("arcla.spaces.spaces.length == 1", what="the second space deleted")
        time.sleep(1)
        s["tab"].send("Page.bringToFront")
        time.sleep(0.5)

        step("After a restart: still there and on, still no button by the address, the site's exception kept")
        stop()
        with open(os.path.join(s["profile"], "Default", "Preferences"), encoding="utf-8") as f:
            saved = json.load(f).get("arcla", {}).get("adblock", {})
        check(saved.get("installed") is True, f"Arcla did not record that it installed it: {saved}")
        start(s["profile"], first=other)
        wait_state("ENABLED", "the extension on after a restart")
        check(not top_row()["adblock"], f"a button after a restart: {top_row()}")
        hits()
        check(go(other) == "blocked", "not blocking after a restart")
        check(not hits(), "the request reached the ad server")
        check(go(site) == "loaded", "the site's exception was lost by the restart")
        check(not extension_pages(), f"a page of the extension is open: {extension_pages()}")

        step("A private window: like every extension, it is not let in, so nothing is blocked there")
        stop()
        start(s["profile"], extra=["--incognito"], first=other)
        time.sleep(3)
        hits()
        check(go(other) == "loaded", "the ad's script was blocked in a private window")
        check(not top_row()["adblock"], f"a button in a private window: {top_row()}")
        stop()
        start(s["profile"], first=other)
        wait_state("ENABLED", "the extension, back in an ordinary window")
        hits()

        step("Its row's 'more' (three dots) button in the extensions menu is the extension's own menu; removed there, it is gone")
        pid = s["browser"].pid
        menu, card, _ = extensions_menu()
        before = popups(pid)
        # The 'more' (three dots) button, 31 in from the card's right, half way down.
        menu_click(menu, card[2] - 31, (card[1] + card[3]) // 2)
        root, _ = new_window(pid, before, "the row's menu", 150, 150)
        time.sleep(0.5)
        grab(root, "row-menu")
        # Its lines are Chromium's: the extension's name, Site permissions, Manage site permissions, Pin
        # to toolbar, Options, Remove from Arcla, Manage extension, View web permissions. Remove asks
        # before it removes; Enter is its "Remove".
        before_dialog = popups(pid)
        keys(root, *[VK_DOWN] * 6, VK_RETURN)
        dialog, _ = new_window(pid, before_dialog, "the question before removing", 200, 100)
        time.sleep(0.8)
        grab(dialog, "remove-question")
        keys(dialog, VK_RETURN)
        wait_for(lambda: dialog in popups(pid), lambda v: not v, "the question to close")
        check(wait_state(None, "the extension removed") is None, "still installed after Remove")
        for leftover in (menu, root):
            for _ in range(3):
                if leftover in popups(pid):
                    keys(leftover, VK_ESCAPE)
                    time.sleep(0.3)
        time.sleep(0.5)
        hits()
        check(go(other) == "loaded", "still blocking after being removed")
        sidebar_menu(VK_UP, VK_UP, picture="menu-removed")

        step("Removed, it stays removed after a restart, and the menu says so")
        stop()
        start(s["profile"], first=other)
        time.sleep(6)  # (a new profile has it after about four seconds)
        check(info() is None, "installed again after a restart")
        check(go(other) == "loaded", "blocking again after a restart")
        # The line is greyed: Up from nothing is Keyboard Shortcuts..., one more Up passes over it to
        # Import Spaces..., whose file dialog the test does not want; so only its picture is taken.
        sidebar_menu(VK_UP, picture="menu-removed-after-restart")
        stop(keep=False)

        step("A profile from before gets it on its first start with an Arcla that has it")
        start(None, extra=["--arcla-no-adblock"], first=other)
        time.sleep(6)
        check(info() is None, "installed without the package")
        check(go(other) == "loaded", "blocking without the package")
        stop()
        start(s["profile"], first=other)
        i = wait_state("ENABLED", "the extension in the older profile")
        check(i and i["state"] == "ENABLED" and i["version"] == UBLOCK["UBLOCK_VERSION"], f"what it got: {i}")
        hits()
        check(go(other) == "blocked", "not blocking in the older profile")
        check(not hits(), "the request reached the ad server")
        check(tabs() == ["Ad test"], f"a tab was opened for it: {tabs()}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"step {s['n']} ({s['name']}): {type(e).__name__}: {e}")
        try:
            shot("failed")
        except Exception:  # noqa: BLE001
            pass
    finally:
        try:
            stop(keep=False)
        except Exception:  # noqa: BLE001
            pass
        for profile in profiles:
            shutil.rmtree(profile, ignore_errors=True)
        server.shutdown()

    if problems:
        print(f"\nadblock test FAILED: {len(problems)} problem(s)")
        for p in problems:
            print("  " + p)
        sys.exit(1)
    print(f"\nadblock test passed: all {s['n']} steps")


if __name__ == "__main__":
    main()
