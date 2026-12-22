"""Logins per space in the Chromium build (docs/firefox-design.md, "Logins per space"; the Firefox build's
test/logins.py).

    py -3 logins.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Each space's cookies and site storage are kept apart (a storage partition of the profile for each set of
logins, in Storage/ext/arcla-logins-<id>; the first space has the browser's own). The space's menu has a Logins switch, Own | Shared: a space
can use another's. What is checked: a new space is signed out; new tabs and links opened from a page keep
the space's logins; favorites follow the logins; changing a space's logins opens its tabs again in place
(pinned row, folder, split, the one on screen); Move to Space; back to Own; deleting a space (asked first when
its logins go with it); a new window; a restart; Peek and GitHub folders.

It serves its own pages on 127.0.0.1: /set?v=X sets a cookie, /show has the cookie as its title ("who=X", or
"who=none"). No real sites. The real mouse and keyboard are not used.

Screenshots: the new space's menu, a Peek, the menu sharing another space's logins, the question before
deleting.
"""

import argparse
import http.server
import json
import os
import re
import sys
import threading
import time
import urllib.parse

import cdp
from folders import type_name
from peek import click as click_at, key

# What the server was asked for, with the cookie that came: (path, who).
SEEN = []


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        cookie = ""
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "who":
                cookie = v
        SEEN.append((url.path, cookie or "none"))
        extra = []
        if url.path == "/set":
            cookie = q.get("v", ["x"])[0]
            extra.append(("Set-Cookie", f"who={cookie}; Path=/; Max-Age=86400"))
            title = f"set {cookie}"
        elif url.path == "/show":
            title = f"who={cookie or 'none'}"
        else:
            title = urllib.parse.unquote(url.path.strip("/")) or "Home"
        body = (f"<!doctype html><meta charset=utf-8><title>{title}</title>"
                f"<body style='font:16px system-ui;margin:60px'><h1>{title}</h1>"
                "<p><a id=link target=_blank href=/show>open /show in a new tab</a>"
                "<p><a id=nolink target=_blank rel=noopener href=/show>the same, with noopener</a>"
                "<p><a id=peek href=/show?peek>/show, for Peek</a>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


# The sidebar as drawn: the space, the favorites, and the rows ("folder:Name", a tab's title, indented in a
# folder, "split:A+B", "|" for the divider).
STATE = """
(() => ({
  space: document.querySelector('#arcla-space-name').textContent,
  favs: [...document.querySelectorAll('#favs .fav:not(.free)')].map(e => e.title),
  rows: [...document.querySelectorAll('#rows > *')].map(e =>
    e.id == 'arcla-divider' ? '|' :
    e.matches('.row.folder') ? 'folder:' + e.querySelector('.title').textContent :
    e.matches('.row.split') ? 'split:' + [...e.querySelectorAll('.row.tab .title')].map(t => t.textContent).join('+') :
    e.matches('.row.tab') ? (e.hasAttribute('infolder') ? '  ' : '') + e.querySelector('.title').textContent :
    null).filter(x => x !== null),
  selected: document.querySelector('.row.tab[selected] .title')?.textContent ?? null,
}))()
"""

# The space's menu.
EDITOR = """
(() => {
  const e = document.querySelector('#arcla-editor');
  const l = e.querySelector('.logins');
  return {
    open: e.matches(':popover-open'),
    shown: !!l,
    logins: e.getAttribute('logins'),
    sel: [...e.querySelectorAll('[data-logins].sel, [data-share].sel')].map(
        b => b.dataset.logins ? b.textContent : b.title),
    list: !!l && getComputedStyle(e.querySelector('.logins-shared')).display != 'none',
    others: [...e.querySelectorAll('[data-share]')].map(b => b.title),
    note: l?.querySelector('.note').textContent ?? '',
  };
})()
"""

SHEET = """
(() => {
  const c = document.querySelector('#arcla-arc');
  return {
    shown: document.visibilityState == 'visible' && c.childElementCount > 0,
    title: c.querySelector('h2')?.textContent ?? '',
    text: c.textContent,
    buttons: [...c.querySelectorAll('button')].map(b => b.textContent),
  };
})()
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    s = {}
    count = {"step": 0}

    def step(text):
        count["step"] += 1
        print(f"step {count['step']}. {text}", flush=True)

    def start(more=()):
        # (GitHub folders ask this server, not github.com.)
        proc, browser, profile = cdp.launch(args.binary, args=[f"--arcla-github-base={base}", *more],
                                            profile=s.get("profile"))
        s.update(proc=proc, browser=browser, profile=profile, sheet=None)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        s["sidebar"] = sidebar

    def js(code):
        return s["sidebar"].js(code)

    def state():
        return js(STATE)

    def wait(read, ok, what, timeout=20):
        end = time.time() + timeout
        while True:
            value = read()
            if ok(value):
                return value
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what} (got {value!r})")
            time.sleep(0.1)

    def spaces():
        return js("arcla.spaces.spaces.map(s => ({id: s.id, name: s.name, logins: s.logins}))")

    def space(name):
        return next((sp for sp in spaces() if sp["name"] == name), None)

    def go(name):
        js(f"arcla.top.handler.switchSpace({json.dumps(space(name)['id'])})")
        wait(state, lambda v: v["space"] == name, f"the space {name}")
        time.sleep(0.3)

    def rename(old, new):
        js("(() => { const sp = arcla.spaces.spaces.find(s => s.name == " + json.dumps(old) + "); "
           "arcla.top.handler.updateSpace({...sp, name: " + json.dumps(new) + "}); })()")
        wait(spaces, lambda v: any(sp["name"] == new for sp in v), f"the space named {new}")

    def open_tab(path, title):
        """A new tab (no page opened it) in the space on screen."""
        page = cdp.Page(s["browser"].new_tab(base + path))
        try:
            page.wait(f"document.title == {json.dumps(title)}", what=f"{path} saying {title!r}")
        except AssertionError:
            print("   the page says:", page.js("document.title"), flush=True)
            raise
        wait(state, lambda v: v["selected"] == title, f"the row {title!r} on screen")
        return page

    def show(want, what):
        """A new tab of /show in the space on screen sees the cookie `want`; the tab is closed again."""
        try:
            page = open_tab("/show", f"who={want}")
        except AssertionError as e:
            raise AssertionError(f"{what}: {e}") from None
        page.send("Page.close")
        wait(state, lambda v: v["selected"] != f"who={want}" or True, "the tab closed")
        time.sleep(0.4)

    def tab_id(title):
        return js("[...document.querySelectorAll('.row.tab, #favs .fav')].find(e => "
                  f"(e.querySelector('.title')?.textContent ?? e.title) == {json.dumps(title)}).dataset.id")

    def press_in_sidebar(find_js):
        """A real click (inside the page) on an element of the sidebar."""
        js(f"(() => {{ document.querySelectorAll('[data-press]').forEach(e => e.removeAttribute('data-press')); "
           f"({find_js}).setAttribute('data-press', ''); }})()")
        s["sidebar"].click("[data-press]")
        js("document.querySelectorAll('[data-press]').forEach(e => e.removeAttribute('data-press'))")

    def editor():
        return js(EDITOR)

    def open_editor():
        js("arcla.spaces.openEditor()")
        return wait(editor, lambda v: v["open"], "the space's menu")

    def close_editor():
        js("document.querySelector('#arcla-editor').hidePopover()")

    def sheet():
        if not s["sheet"]:
            s["sheet"] = s["browser"].page("chrome://arcla/sheet.html")
            s["sheet"].wait("!!document.querySelector('#arcla-arc')", what="the sheet's page")
        return s["sheet"].js(SHEET)

    def press_sheet(label):
        s["sheet"].js(
            "(() => { const b = [...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == "
            + json.dumps(label) + "); b.setAttribute('data-press', ''); })()")
        s["sheet"].click("#arcla-arc button[data-press]")

    def shot(tag):
        s["browser"].screenshot(os.path.join(args.out, f"logins-{count['step']:02d}-{tag}.png"))

    def sets_on_disk():
        """The folders of the sets of logins the profile has on disk."""
        root = os.path.join(s["profile"], "Default", "Storage", "ext")
        return sorted(d for d in os.listdir(root) if d.startswith("arcla-logins-")) if os.path.isdir(root) else []

    start([base + "/set?v=home"])
    kept = False
    try:
        sidebar = s["sidebar"]
        wait(state, lambda v: v["rows"] == ["|", "set home"], "the first page")
        first = spaces()[0]["name"]

        step("one space: the browser's own logins, no Logins section, a cookie set")
        assert spaces()[0]["logins"] == "", f"the first space's logins: {spaces()[0]}"
        e = open_editor()
        assert not e["shown"], f"a sole space shows a Logins section: {e}"
        close_editor()
        show("home", "the first space")

        step("a new space has its own logins: signed out, its menu on Own")
        js("arcla.top.handler.addSpace()")
        wait(state, lambda v: v["space"] == "Space 2", "the new space")
        rename("Space 2", "Work")
        work = "Work"
        wc = space(work)["logins"]
        assert re.fullmatch(r"l[0-9A-F]{16}", wc), f"the new space's logins: {wc!r}"
        e = open_editor()
        assert e["shown"] and e["logins"] == "own" and e["sel"] == ["Own"] and not e["list"], f"new space's menu: {e}"
        assert "own cookies" in e["note"], f"note: {e['note']!r}"
        assert e["others"] == [first], f"the spaces to share with: {e['others']}"
        time.sleep(0.4)
        shot("new-space")
        close_editor()
        show("none", "the new space")
        set_work = open_tab("/set?v=work", "set work")
        show("work", "the new space after signing in")
        go(first)
        show("home", "the first space, after Work signed in")
        go(work)

        step("a link opened from a page (with and without noopener) keeps the space's logins")
        linker = open_tab("/Linker", "Linker")
        linker.click("#link")
        wait(state, lambda v: v["rows"].count("who=work") == 1, "the link's tab, with Work's logins")
        linker.send("Page.bringToFront")
        wait(state, lambda v: v["selected"] == "Linker", "Linker on screen again")
        linker.click("#nolink")
        wait(state, lambda v: v["rows"].count("who=work") == 2, "the noopener link's tab, with Work's logins")
        assert state()["space"] == work, "a link left Work"
        # Peek (Shift+click) shows the link signed in as the page it is on.
        linker.send("Page.bringToFront")
        wait(state, lambda v: v["selected"] == "Linker", "Linker on screen again")
        click_at(linker, "#peek", shift=True)
        peeked = s["browser"].page(base + "/show?peek")
        peeked.wait("document.title == 'who=work'", what="the Peek signed in as Work")
        time.sleep(0.4)
        shot("peek")
        key(peeked, "Escape", "Escape", 0x1B)
        wait(lambda: [x for x in s["browser"].targets() if x["url"] == base + "/show?peek"], lambda v: not v,
             "the Peek closed")

        step("favorites follow the logins")
        js(f"arcla.sidebar.setFavorite({json.dumps(tab_id('set work'))}, true)")
        wait(state, lambda v: v["favs"] == ["set work"], "Work's favorite in Work")
        go(first)
        assert state()["favs"] == [], f"Work's favorite is shown in the first space: {state()['favs']}"
        assert js("document.querySelector('#favs').hidden"), "the favorites row is drawn in the first space"
        set_work.send("Page.bringToFront")
        wait(state, lambda v: v["space"] == work, "Work, after its favorite was brought on screen from another space")

        step("a third space with tabs (a pinned row, a folder, a split) shares Work's logins")
        js("arcla.top.handler.addSpace()")
        wait(state, lambda v: v["space"] == "Space 3", "the third space")
        rename("Space 3", "Work 2")
        w2c = space("Work 2")["logins"]
        assert w2c not in ("", wc), f"Work 2's logins: {w2c!r}"
        open_tab("/set?v=w2", "set w2")
        open_tab("/Fav2", "Fav2")
        js(f"arcla.sidebar.setFavorite({json.dumps(tab_id('Fav2'))}, true)")
        wait(state, lambda v: v["favs"] == ["Fav2"], "Work 2's favorite")
        for name in ("Alpha", "Beta", "Gamma", "Delta"):
            open_tab("/" + name, name)
        js(f"arcla.sidebar.setPinnedRow({json.dumps(tab_id('Alpha'))}, true)")
        js(f"arcla.sidebar.moveToNewFolder({json.dumps(tab_id('Beta'))})")
        type_name(sidebar, "Things")
        ids = [tab_id(t).split(":")[0] for t in ("Gamma", "Delta")]
        js(f"arcla.top.handler.makeSplit({json.dumps(ids[0])}, {json.dumps(ids[1])})")
        open_tab("/show", "who=w2")
        want = ["folder:Things", "  Beta", "Alpha", "|", "who=w2", "split:Gamma+Delta", "set w2"]
        before = wait(state, lambda v: v["rows"] == want, "Work 2's rows")
        e = open_editor()
        assert e["logins"] == "own" and e["others"] == [first, work], f"Work 2's menu: {e}"
        press_in_sidebar("document.querySelector('#arcla-editor [data-logins=shared]')")
        e = wait(editor, lambda v: v["logins"] == "shared", "Shared chosen")
        assert e["sel"] == ["Shared"] and e["list"], f"Shared alone: {e}"
        assert "Choose the space" in e["note"], f"note: {e['note']!r}"
        assert space("Work 2")["logins"] == w2c, "choosing Shared alone changed the logins"
        press_in_sidebar("document.querySelector('#arcla-editor [data-share][title=Work]')")
        wait(lambda: space("Work 2")["logins"], lambda v: v == wc, "Work 2 with Work's logins")
        e = wait(editor, lambda v: "reloaded" in v["note"], "the note about reloaded tabs")
        assert e["sel"] == ["Shared", "Work"], f"menu after sharing: {e}"
        assert "Signed in wherever Work is." in e["note"], f"note: {e['note']!r}"
        assert "6 open tabs reloaded" in e["note"], f"note: {e['note']!r}"
        time.sleep(0.4)
        shot("shared")
        close_editor()
        # Same rows, in place; the one on screen is loaded again and is signed in as Work.
        want = ["folder:Things", "  Beta", "Alpha", "|", "who=work", "split:Gamma+Delta", "set w2"]
        after = wait(state, lambda v: v["rows"] == want and v["selected"] == "who=work",
                     "Work 2's rows opened again in place, the one on screen with Work's logins")
        assert after["space"] == "Work 2", f"the space on screen: {after['space']}"
        assert before["selected"] == "who=w2"
        assert after["favs"] == ["set work"], f"Work 2's favorites while it shares Work's logins: {after['favs']}"
        show("work", "Work 2, sharing Work's logins")

        step("Move to Space: a tab from the first space to Work opens with Work's logins; the window stays")
        go(first)
        open_tab("/show", "who=home")
        js(f"arcla.spaces.moveTab({json.dumps(tab_id('who=home'))}, {json.dumps(space(work)['id'])})")
        wait(state, lambda v: "who=home" not in v["rows"], "the tab gone from the first space")
        assert state()["space"] == first, "moving a tab switched spaces"
        go(work)
        # It waits unloaded with the title it had; shown, it is loaded with Work's logins.
        wait(state, lambda v: v["rows"][1] == "who=home", "the moved tab first under Work's divider")
        time.sleep(0.5)
        press_in_sidebar("[...document.querySelectorAll('.row.tab')].find(e => "
                         "e.querySelector('.title').textContent == 'who=home')")
        wait(state, lambda v: v["rows"].count("who=work") == 3 and "who=home" not in v["rows"],
             "the moved tab loaded with Work's logins")

        step("back to Own: Work 2 gets the logins it had")
        go("Work 2")
        e = open_editor()
        assert e["logins"] == "shared" and e["sel"] == ["Shared", "Work"], f"Work 2's menu: {e}"
        press_in_sidebar("document.querySelector('#arcla-editor [data-logins=own]')")
        wait(lambda: space("Work 2")["logins"], lambda v: v == w2c, f"Work 2's own logins {w2c} back")
        e = wait(editor, lambda v: v["sel"] == ["Own"], "the menu on Own")
        close_editor()
        wait(state, lambda v: v["favs"] == ["Fav2"], "Work 2's own favorite back with Own")
        show("w2", "Work 2, back to its own logins")

        step("deleting a space that is the last with its logins asks first; Cancel keeps it")
        open_editor()
        press_in_sidebar("document.querySelector('#arcla-editor .pop-danger')")
        v = wait(sheet, lambda v: v["shown"], "the question before deleting Work 2's logins")
        assert v["title"] == "Delete \u201cWork 2\u201d?", f"the question: {v}"
        assert "Its tabs move to Work and open with Work\u2019s logins." in v["text"], f"the question: {v['text']!r}"
        assert "Work 2\u2019s cookies and sign-ins are deleted." in v["text"], f"the question: {v['text']!r}"
        assert v["buttons"] == ["Cancel", "Delete Space"], f"buttons: {v['buttons']}"
        time.sleep(0.5)
        shot("delete-question")
        press_sheet("Cancel")
        wait(sheet, lambda v: not v["shown"], "the question closed")
        assert space("Work 2") is not None, "Cancel deleted the space"
        assert len(sets_on_disk()) == 2, f"sets of logins on disk: {sets_on_disk()}"

        step("Delete Space: its tabs move to Work with Work's logins, its own logins are deleted")
        rows2 = [r for r in state()["rows"] if r != "|"]
        open_editor()
        press_in_sidebar("document.querySelector('#arcla-editor .pop-danger')")
        wait(sheet, lambda v: v["shown"], "the question")
        time.sleep(0.5)  # (a click before it is drawn is lost)
        press_sheet("Delete Space")
        wait(spaces, lambda v: [sp["name"] for sp in v] == [first, work], "Work 2 deleted")
        v = wait(state, lambda v: v["space"] == work, "Work on screen")
        v = wait(state, lambda v: sorted(v["favs"]) == ["Fav2", "set work"],
                 "Work 2's favorite joined Work's logins")
        # Its tab on screen stays on screen, loaded again and signed in as Work; the others wait.
        v = wait(state, lambda v: "who=w2" not in v["rows"] and v["selected"] == "who=work",
                 "Work 2's tab on screen loaded with Work's logins")
        for row in rows2:
            row = "who=work" if row == "who=w2" else row
            assert row in v["rows"], f"{row!r} of Work 2 was lost: {v['rows']}"
        assert v["rows"].count("who=work") == 4, f"Work's rows: {v['rows']}"
        show("work", "Work, after Work 2 was deleted")

        step("a space that shares logins is deleted without a question; the logins it kept for Own go too")
        js("arcla.top.handler.addSpace()")
        wait(state, lambda v: v["space"] == "Space 3", "another space")
        own = space("Space 3")["logins"]
        open_tab("/show", "who=none")
        js(f"arcla.top.handler.setSpaceLogins({json.dumps(space('Space 3')['id'])}, {json.dumps(space(work)['id'])})")
        wait(lambda: space("Space 3")["logins"], lambda v: v == wc, "Space 3 sharing Work's logins")
        wait(state, lambda v: v["selected"] == "who=work", "Space 3's tab signed in as Work")
        js(f"arcla.top.handler.deleteSpace({json.dumps(space('Space 3')['id'])})")
        wait(spaces, lambda v: [sp["name"] for sp in v] == [first, work], "Space 3 deleted")
        assert not sheet()["shown"], "deleting a space that shares logins asked"
        assert space(work)["logins"] == wc and own != wc
        wait(state, lambda v: v["space"] == work, "Work on screen")
        show("work", "Work, after the sharing space was deleted")

        step("a new window on Work starts with Work's logins")
        made = sidebar.send("Target.createTarget", url=base + "/show", newWindow=True)
        info = wait(lambda: [t for t in s["browser"].targets() if t["id"] == made["targetId"]],
                    lambda v: v, "the new window's tab")[0]
        other = cdp.Page(info)
        other.wait("document.title == 'who=work'", what="the new window's tab signed in as Work")
        other.send("Page.close")
        time.sleep(1)

        step("restart: each tab keeps its space and logins; favorites stay with theirs")
        saved = {}
        for name in (first, work):
            go(name)
            saved[name] = state()
        time.sleep(4)  # the session is written every few seconds
        cdp.quit(s["proc"], s["browser"], s["profile"], keep_profile=True)
        start(["--restore-last-session"])
        sidebar = s["sidebar"]
        assert [(sp["name"], sp["logins"]) for sp in spaces()] == [(first, ""), (work, wc)], f"spaces: {spaces()}"
        wait(state, lambda v: v["space"] == work, "Work on screen after the restart")
        for name in (work, first):
            go(name)
            v = wait(state, lambda v: v["rows"] == saved[name]["rows"] and v["favs"] == saved[name]["favs"],
                     f"{name}'s rows and favorites after the restart")
        assert state()["favs"] == [], "Work's favorites in the first space after the restart"
        show("home", "the first space after the restart")
        go(work)
        show("work", "Work after the restart")
        # The deleted spaces' logins are gone from the disk too (the browser's sweep, at the start).
        wait(sets_on_disk, lambda v: v == ["arcla-logins-" + wc], "only Work's logins left on disk", timeout=60)

        step("a GitHub folder asks GitHub with its space's logins")
        del SEEN[:]
        js("arcla.top.handler.newGithubFolder('pulls')")
        wait(lambda: [who for path, who in SEEN if path == "/pulls"], lambda v: v, "Work's folder asking")
        asked = sorted({who for path, who in SEEN if path == "/pulls"})
        assert asked == ["work"], f"Work's GitHub folder asked as {asked}"
        go(first)
        del SEEN[:]
        js("arcla.top.handler.newGithubFolder('pulls')")
        wait(lambda: [who for path, who in SEEN if path == "/pulls"], lambda v: v, "the first space's folder asking")
        asked = sorted({who for path, who in SEEN if path == "/pulls"})
        assert asked == ["home"], f"the first space's GitHub folder asked as {asked}"
        kept = True
    finally:
        if not kept:
            try:
                s["browser"].screenshot(os.path.join(args.out, "logins-failed.png"))
                print("state:", state(), flush=True)
            except Exception:
                pass
        cdp.quit(s["proc"], s["browser"], s["profile"])
        server.shutdown()
    print(f"logins test passed: all {count['step']} steps")


if __name__ == "__main__":
    main()
