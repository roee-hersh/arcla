#!/usr/bin/env python3
"""Each space's logins (docs/firefox/21-space-logins.png): cookies kept apart per space with Firefox
containers, a space sharing another's, what happens to open tabs, favorites, Move to Space, deleting a
space, a new window and a restart.

  logins.py BINARY [--inject] [--out DIR]

It serves its own pages on 127.0.0.1: /set?v=X sets a cookie, /show has the cookie as its title
("who=X", or "who=none"). The real mouse is not used.
"""
import argparse
import http.server
import os
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        cookie = ""
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "who":
                cookie = v
        extra = []
        if url.path == "/set":
            cookie = q.get("v", ["x"])[0]
            extra.append(("Set-Cookie", f"who={cookie}; Path=/; Max-Age=86400"))
            title = f"set {cookie}"
        elif url.path == "/show":
            title = f"who={cookie or 'none'}"
        else:
            title = urllib.parse.unquote(url.path.strip("/")) or "Home"
        body = (f"<!doctype html><meta charset=utf-8><title>{title}</title><body style='font:16px system-ui;margin:60px'>"
                f"<h1>{title}</h1><a id=link target=_blank href=/show>open /show in a new tab</a>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


STATE = """
  return gBrowser.tabs.filter(t => !t.closing).map(t => ({
    label: t.label, space: Arcla.spaceOf(t), uc: t.userContextId || 0, fav: t.pinned, hidden: t.hidden,
    elsewhere: t.hasAttribute('arcla-fav-elsewhere'), pinned: t.hasAttribute('arcla-pinned'), folder: t.group?.label || '',
    split: !!t.splitview, selected: t.selected,
    url: (s => s.entries?.[(s.index || s.entries.length) - 1]?.url || t.linkedBrowser.currentURI.spec)(JSON.parse(SessionStore.getTabState(t))),
  }));
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    profile = tempfile.mkdtemp(prefix="arcla-logins-")
    problems = []
    n = {"step": 0, "name": ""}

    def start():
        proc, m, _ = launch(args.binary, prefs={**(ARCLA_PREFS if args.inject else {}), "arcla.github.base": "http://localhost:9"}, profile=profile)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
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
        m.screenshot(os.path.join(args.out, f"logins-{n['step']:02d}-{tag}.png"))

    def space(m, name):
        return m.js("return Arcla.spaces.find(s => s.name == arguments[0])", name)

    def active(m):
        return m.js("return Arcla.activeSpace.name")

    def go(m, name):
        m.js("Arcla.switchSpace(Arcla.spaces.find(s => s.name == arguments[0]).id)", name)
        time.sleep(0.4)

    def open_tab(m, path):
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", base + path)

    def title(m, want, what=""):
        try:
            m.wait("return gBrowser.selectedTab.label == arguments[0]", want, timeout=30)
            return True
        except Exception:
            got = m.js("return gBrowser.selectedTab.label")
            return check(False, f"{what}: the page says {got!r}, expected {want!r}")

    def show_in(m, name, want):
        """A new tab of /show in space `name` sees `want`."""
        go(m, name)
        open_tab(m, "/show")
        title(m, f"who={want}", f"/show in {name}")

    def tabs(m):
        return m.js(STATE)

    def editor_open(m):
        m.js("Arcla.openEditor(document.getElementById('arcla-space-more'))")
        time.sleep(0.3)

    def editor_close(m):
        m.js("Arcla.editor.hidePopover()")

    def editor(m):
        return m.js("""
          const e = Arcla.editor;
          return { logins: e.getAttribute('logins'), shown: !!e.querySelector('.logins'),
                   sel: [...e.querySelectorAll('[data-logins].sel, [data-share].sel')].map(b => b.textContent),
                   note: e.querySelector('.logins .note')?.textContent || '' };
        """)

    proc, m = start()
    try:
        step("one space: Firefox's own logins, no Logins section, a cookie set")
        sp = space(m, active(m))
        check(sp["container"] == 0, f"the first space has container {sp['container']}, expected Firefox's own (0)")
        editor_open(m)
        check(not editor(m)["shown"], "a sole space shows a Logins section")
        editor_close(m)
        open_tab(m, "/set?v=personal")
        title(m, "set personal", "setting a cookie")
        open_tab(m, "/show")
        title(m, "who=personal", "the cookie in the first space")
        first = active(m)

        step("a new space has its own logins: signed out, its menu on Own")
        m.js("Arcla.addSpace()")
        time.sleep(0.6)
        work = active(m)
        e = editor(m)
        check(e["shown"] and e["logins"] == "own" and e["sel"] == ["Own"], f"new space's menu: {e}")
        check("own cookies" in e["note"], f"note: {e['note']!r}")
        shot(m, "new-space-menu")
        m.js("const n = document.getElementById('arcla-sp-name'); n.value = 'Work'; n.dispatchEvent(new Event('input'))")
        editor_close(m)
        work = "Work"
        wc = space(m, work)["container"]
        check(wc > 0, f"the new space's container is {wc}")
        check(m.js("return ContextualIdentityService.getPublicIdentityFromId(arguments[0])?.name", wc) == "Work",
              "its container is not named after the space")
        blank = [t for t in tabs(m) if t["space"] == space(m, work)["id"]]
        check(all(t["uc"] == wc for t in blank), f"the new space's blank tab is not in its container: {blank}")
        open_tab(m, "/show")
        title(m, "who=none", "/show in a new space")
        open_tab(m, "/set?v=work")
        title(m, "set work", "setting a cookie in Work")
        show_in(m, first, "personal")
        show_in(m, work, "work")

        step("New Tab (Ctrl+T) and a link opened from a page keep the space's logins")
        m.js("BrowserCommands.openTab()")
        time.sleep(0.5)
        check(m.js("return gBrowser.selectedTab.userContextId") == wc, "Ctrl+T in Work opened a tab with other logins")
        m.js("gBrowser.removeTab(gBrowser.selectedTab)")
        open_tab(m, "/Linker")
        title(m, "Linker")
        # A real click on the link (WebDriver's), so it is a link opened by the user, not a pop-up.
        m.content()
        for hid in m.send("WebDriver:GetWindowHandles"):
            m.send("WebDriver:SwitchToWindow", {"handle": hid, "focus": False})
            if m.js("return document.title") == "Linker":
                break
        link = m.send("WebDriver:FindElement", {"using": "css selector", "value": "#link"})
        m.send("WebDriver:ElementClick", {"id": list(link.values())[0] if isinstance(link, dict) else link})
        m.chrome()
        m.wait("return gBrowser.tabs.some(t => t.label == 'who=work' && t.openerTab?.label == 'Linker')", timeout=10, what="link in a new tab")
        check(m.js("return gBrowser.tabs.find(t => t.openerTab?.label == 'Linker').userContextId") == wc, "a link from Work opened with other logins")
        check(m.js("return Arcla.spaceOf(gBrowser.tabs.find(t => t.openerTab?.label == 'Linker'))") == space(m, work)["id"], "the link left Work")

        step("favorites follow the logins")
        m.js("Arcla.setFavorite([gBrowser.tabs.find(t => t.label == 'set work' && !t.closing)], true)")
        time.sleep(0.4)
        check(m.js("return Arcla.favsHere().map(t => t.label)") == ["set work"], "Work's favorite is not shown in Work")
        go(m, first)
        check(m.js("return Arcla.favsHere().length") == 0, "Work's favorite is shown in the first space")
        check(m.js("return getComputedStyle(gBrowser.tabs.find(t => t.pinned)).display") == "none", "Work's favorite is drawn in the first space")
        shot(m, "first-space-no-fav")
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.pinned)")
        time.sleep(0.5)
        check(active(m) == work, "bringing up Work's favorite from the first space did not go to Work")

        step("a third space with tabs (a pinned row, a folder, a split) shares Work's logins")
        m.js("Arcla.addSpace()")
        time.sleep(0.6)
        m.js("const n = document.getElementById('arcla-sp-name'); n.value = 'Work 2'; n.dispatchEvent(new Event('input'))")
        editor_close(m)
        w2c = space(m, "Work 2")["container"]
        check(w2c not in (0, wc), f"Work 2's container is {w2c}")
        for p in ("/show?a", "/Pinned", "/Folder", "/Left", "/Right"):
            open_tab(m, p)
            time.sleep(0.3)
        m.js("Arcla.setPinned(gBrowser.tabs.find(t => t.label == 'Pinned'), true)")
        m.js("Arcla.newFolder([gBrowser.tabs.find(t => t.label == 'Folder')])")
        m.js("gBrowser.addTabSplitView([gBrowser.tabs.find(t => t.label == 'Left'), gBrowser.tabs.find(t => t.label == 'Right')])")
        time.sleep(0.5)
        # The split goes into the folder too.
        m.js("Arcla.dropIntoFolder([gBrowser.tabs.find(t => t.label == 'Left')], { group: gBrowser.tabs.find(t => t.label == 'Folder').group })")
        # A favorite with Work 2's own logins.
        open_tab(m, "/Fav2")
        title(m, "Fav2")
        m.js("Arcla.setFavorite([gBrowser.selectedTab], true)")
        time.sleep(0.3)
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.linkedBrowser.currentURI.spec.endsWith('/show?a'))")
        time.sleep(0.8)
        before = {t["url"].replace(base, ""): t for t in tabs(m) if t["space"] == space(m, "Work 2")["id"]}
        editor_open(m)
        m.js("Arcla.editor.querySelector('[data-logins=shared]').click()")
        e = editor(m)
        check(e["logins"] == "shared" and e["sel"] == ["Shared"], f"Shared alone: {e}")
        check(space(m, "Work 2")["container"] == w2c, "choosing Shared alone changed the logins")
        shot(m, "shared-list")
        m.js("Arcla.editor.querySelector(`[data-share='${Arcla.spaces.find(s => s.name == 'Work').id}']`).click()")
        time.sleep(1.0)
        e = editor(m)
        check(space(m, "Work 2")["container"] == wc, "Work 2 does not have Work's logins")
        check(e["sel"] == ["Shared", "Work"], f"menu after sharing: {e}")
        check("Signed in wherever Work is." in e["note"] and "reloaded" in e["note"], f"note: {e['note']!r}")
        shot(m, "shared-with-work")
        editor_close(m)
        after = {t["url"].replace(base, ""): t for t in tabs(m) if t["space"] == space(m, "Work 2")["id"]}
        for label in ("/Pinned", "/Folder", "/Left", "/Right"):
            a, b = after.get(label), before.get(label)
            if check(a is not None, f"{label!r} is gone after the change ({sorted(after)})"):
                check(a["uc"] == wc, f"{label!r} kept the old logins")
                for k in ("label", "pinned", "folder", "split", "url"):
                    check(a[k] == b[k], f"{label!r}: {k} was {b[k]!r}, is {a[k]!r}")
        check(m.js("return gBrowser.selectedTab.userContextId") == wc, "the tab on screen is not the reopened one")
        m.js("gBrowser.reload()")
        title(m, "who=work", "the reopened tab on screen")
        check(m.js("return Arcla.favsHere().map(t => t.label)") == ["set work"], "Work's favorite is not shown in Work 2")
        check(any(t["label"] == "Fav2" and t["fav"] and t["uc"] == w2c and t["elsewhere"] for t in tabs(m)),
              "Work 2's own favorite did not stay, hidden, with its own logins")
        check(m.js("return !!ContextualIdentityService.getPublicIdentityFromId(arguments[0])", w2c),
              "Work 2's own container was removed when it started sharing (it should be kept for Own)")

        step("Move to Space: a tab from the first space to Work opens with Work's logins; Arcla stays")
        go(m, first)
        open_tab(m, "/show?moved")
        title(m, "who=personal")
        m.js("Arcla.moveToSpace([gBrowser.selectedTab], Arcla.spaces.find(s => s.name == 'Work').id)")
        time.sleep(0.8)
        check(active(m) == first, "moving a tab switched spaces")
        moved = [t for t in tabs(m) if t["url"].endswith("/show?moved")]
        check(len(moved) == 1 and moved[0]["space"] == space(m, work)["id"] and moved[0]["uc"] == wc and moved[0]["hidden"],
              f"moved tab: {moved}")
        go(m, work)
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.linkedBrowser.currentURI.spec.endsWith('/show?moved'))")
        m.js("gBrowser.reload()")
        title(m, "who=work", "the moved tab")

        step("back to Own: Work 2 gets its own logins again (the ones it had)")
        go(m, "Work 2")
        editor_open(m)
        m.js("Arcla.editor.querySelector('[data-logins=own]').click()")
        time.sleep(0.8)
        check(space(m, "Work 2")["container"] == w2c, f"Own did not bring back Work 2's container {w2c}")
        time.sleep(0.4)
        check(m.js("return Arcla.favsHere().map(t => t.label)") == ["Fav2"], "Work 2's own favorite is not back with Own")
        editor_close(m)
        open_tab(m, "/show")
        title(m, "who=none", "/show in Work 2 back on Own")

        step("deleting a space that is the last with its logins asks first; Cancel keeps it")
        m.js("Arcla.deleteSpace(Arcla.activeId)")
        time.sleep(0.4)
        check(m.js("return !!Arcla.confirmBox?.matches(':popover-open')"), "no question before deleting Work 2's logins")
        check("cookies and sign-ins are deleted" in m.js("return Arcla.confirmBox.textContent"), "the question does not say what is lost")
        shot(m, "delete-asks")
        m.js("[...Arcla.confirmBox.querySelectorAll('button')].find(b => b.textContent == 'Cancel').click()")
        time.sleep(0.3)
        check(space(m, "Work 2") is not None, "Cancel deleted the space")

        step("Delete Space: tabs move to Work with Work's logins, Work 2's container is removed")
        n2 = len([t for t in tabs(m) if t["space"] == space(m, "Work 2")["id"] and not t["url"].startswith("about:")])
        m.js("Arcla.deleteSpace(Arcla.activeId)")
        time.sleep(0.3)
        m.js("[...Arcla.confirmBox.querySelectorAll('button')].find(b => b.textContent == 'Delete Space').click()")
        time.sleep(1.0)
        check(space(m, "Work 2") is None, "Work 2 is still there")
        check(active(m) == work, f"after deleting, on {active(m)!r}")
        mine = [t for t in tabs(m) if t["space"] == space(m, work)["id"]]
        check(all(t["uc"] == wc for t in mine), f"tabs in Work with other logins: {[t for t in mine if t['uc'] != wc]}")
        check(len([t for t in mine if t["url"].startswith(base)]) >= n2, "tabs of Work 2 were lost")
        check(not m.js("return !!ContextualIdentityService.getPublicIdentityFromId(arguments[0])", w2c), "Work 2's container is still there")
        check(sorted(m.js("return Arcla.favsHere().map(t => t.label)")) == ["Fav2", "set work"], "Work 2's favorite did not join Work's logins")
        # A space sharing logins is deleted without a question.
        m.js("Arcla.addSpace()")
        time.sleep(0.5)
        m.js("Arcla.setLogins(Arcla.activeSpace, Arcla.spaces.find(s => s.name == 'Work'))")
        own = m.js("return Arcla.activeSpace.own")
        editor_close(m)
        m.js("Arcla.deleteSpace(Arcla.activeId)")
        time.sleep(0.5)
        check(not m.js("return !!Arcla.confirmBox?.matches(':popover-open')"), "deleting a space that shares logins asked")
        check(m.js("return Arcla.spaces.length") == 2, "the sharing space was not deleted")
        check(not m.js("return !!ContextualIdentityService.getPublicIdentityFromId(arguments[0])", own), "its unused own container was left")
        check(m.js("return !!ContextualIdentityService.getPublicIdentityFromId(arguments[0])", wc), "Work's container was removed")

        step("a new window on Work starts with Work's logins")
        go(m, work)
        m.js("window._w2 = OpenBrowserWindow()")
        m.wait("return window._w2?.Arcla?._ready && window._w2.gBrowser.tabs.length", what="second window")
        time.sleep(1.5)
        got = m.js("return window._w2.gBrowser.tabs.filter(t => !t.closing).map(t => [t.userContextId || 0, window._w2.Arcla.spaceOf(t)])")
        check(got and all(uc == wc for uc, _ in got), f"new window's tabs: {got}, expected container {wc}")
        m.js("window._w2.close()")
        time.sleep(0.5)

        step("restart: each tab keeps its space and logins; favorites stay with theirs")
        before = sorted((t["url"], t["space"], t["uc"], t["fav"]) for t in tabs(m) if t["url"].startswith(base))
        m.js("SessionStore.saveStateDelayed?.(window)")
        time.sleep(2.5)
        close(proc, m)
        proc, m = start()
        m.wait("return gBrowser.tabs.some(t => t.linkedBrowser.currentURI.spec.startsWith(arguments[0]))", base, what="restored tabs")
        time.sleep(1.5)
        after = sorted((t["url"], t["space"], t["uc"], t["fav"]) for t in tabs(m) if t["url"].startswith(base))
        check(after == before, f"after restart {after}, before {before}")
        go(m, work)
        check(sorted(m.js("return Arcla.favsHere().map(t => t.label)")) == ["Fav2", "set work"], "Work's favorites after the restart")
        go(m, first)
        check(m.js("return Arcla.favsHere().length") == 0, "Work's favorite in the first space after the restart")
        show_in(m, first, "personal")
        show_in(m, work, "work")
        shot(m, "after-restart")
    finally:
        close(proc, m, profile)
        server.shutdown()

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nlogins: all steps passed")


if __name__ == "__main__":
    main()
