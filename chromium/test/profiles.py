"""Profiles for spaces in the Chromium build, as in Arc: a Profile is a named set of logins (cookies, site
storage) with its favorites and its history; any number of spaces use one; Default is the browser's own.

    python3 profiles.py ~/cr/chromium/src/out/Arcla/Arcla.app/Contents/MacOS/Arcla --out DIR

The profile folder is made here first with spaces as an Arcla from before Profiles kept them: Work with a set
of logins of its own, Side sharing it and keeping another for going back to Own. What is checked: those sets
become Profiles named after their spaces, nothing deleted; New Profile... in the space's menu refuses a name
in use and puts the space in the new Profile without asking; moving a space to another Profile asks first, in
Arc's words, then its tab has that Profile's cookies; two spaces of one Profile share cookies, favorites and
the command bar's suggestions from history, a space of another Profile does not; Change Profile and New
Profile in the command bar and in the File menu; the Profiles list (the command bar's Profiles, the sidebar's
menu): names, how many spaces use each, renaming (a name in use refused, Default kept); Delete this Profile
asks, its spaces go to Default, its history goes and its storage is deleted; Delete unused Profiles asks and
deletes the rest; a restart keeps it all.

It serves its own pages on 127.0.0.1: /set?v=X sets a cookie, /show has the cookie as its title ("who=X" or
"who=none"), any other page is titled with its path. No real sites. The real mouse and keyboard are not used.

Screenshots: the space's menu with its Profile, the question before moving a space, the Profiles list, the
question before deleting a Profile.
"""

import argparse
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

import cdp
from command import ROWS, type_in, SHOWN, HIDDEN, key as bar_key

WORK_SET = "lA1A1A1A1A1A1A1A1"
SIDE_SET = "lB2B2B2B2B2B2B2B2"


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
            title = urllib.parse.unquote(url.path.strip("/")).replace("-", " ") or "Home"
        body = f"<!doctype html><meta charset=utf-8><title>{title}</title><h1>{title}</h1>".encode()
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


STATE = """
(() => ({
  space: document.querySelector('#arcla-space-name').textContent,
  favs: [...document.querySelectorAll('#favs .fav:not(.free)')].map(e => e.title),
  rows: [...document.querySelectorAll('#rows .row.tab .title')].map(e => e.textContent),
  selected: document.querySelector('.row.tab[selected] .title')?.textContent ?? null,
}))()
"""

# A popover's Profile chooser (the space's menu, or Change Profile).
CHOOSER = """
((sel) => {
  const e = document.querySelector(sel);
  const c = e.querySelector('.profile-chooser');
  return {
    open: e.matches(':popover-open'),
    title: e.querySelector('label')?.textContent ?? '',
    profiles: c ? [...c.querySelectorAll('[data-profile]')].map(b => b.title) : [],
    sel: c ? [...c.querySelectorAll('[data-profile].sel')].map(b => b.title) : [],
    form: !!c && !c.querySelector('.new-profile-form').hidden,
    error: c?.querySelector('.new-profile-form .error').textContent ?? '',
    focused: document.activeElement?.classList.contains('profile-name') ?? false,
  };
})
"""

LIST = """
(() => {
  const e = document.querySelector('#arcla-profiles');
  return {
    open: e.matches(':popover-open'),
    about: e.querySelector('.about')?.textContent ?? '',
    rows: [...e.querySelectorAll('.profile-row')].map(r => [
        r.querySelector('.profile-rename').value, r.querySelector('.count').textContent,
        !!r.querySelector('[data-delete-profile]'), r.querySelector('.profile-rename').disabled,
        r.querySelector('.error').textContent]),
    unused: !e.querySelector('[data-delete-unused]')?.disabled,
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


def seed(folder):
    """A profile folder as an Arcla from before Profiles left it: Personal with the browser's logins, Work with a
    set of its own, Side sharing Work's and keeping its own from before."""
    os.makedirs(os.path.join(folder, "Default"), exist_ok=True)
    spaces = [
        {"id": "sp1", "name": "Personal", "icon": "", "color": "lavender", "mode": "auto", "archiveAfter": 12,
         "ai": "", "logins": "", "ownLogins": "", "history": ""},
        {"id": "sp2", "name": "Work", "icon": "", "color": "ocean", "mode": "auto", "archiveAfter": 12,
         "ai": "", "logins": WORK_SET, "ownLogins": "", "history": ""},
        {"id": "sp3", "name": "Side", "icon": "", "color": "mint", "mode": "auto", "archiveAfter": 12,
         "ai": "", "logins": WORK_SET, "ownLogins": SIDE_SET, "history": ""},
    ]
    with open(os.path.join(folder, "Default", "Preferences"), "w", encoding="utf-8") as f:
        json.dump({"arcla": {"spaces": spaces, "active_space": "sp1"}}, f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    s = {"profile": tempfile.mkdtemp(prefix="arcla-cr-")}
    seed(s["profile"])
    count = {"step": 0}

    def step(text):
        count["step"] += 1
        print(f"step {count['step']}. {text}", flush=True)

    def start(more=()):
        proc, browser, profile = cdp.launch(args.binary, args=list(more), profile=s["profile"])
        s.update(proc=proc, browser=browser, sheet=None)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        s["sidebar"] = sidebar
        bar = browser.page("chrome://arcla/command.html")
        bar.wait("document.readyState == 'complete'", what="the command bar's page")
        s["bar"] = bar

    def js(code):
        return s["sidebar"].js(code)

    def wait(read, ok, what, timeout=20):
        end = time.time() + timeout
        while True:
            value = read()
            if ok(value):
                return value
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what} (got {value!r})")
            time.sleep(0.1)

    def state():
        return js(STATE)

    def spaces():
        return js("arcla.spaces.spaces.map(s => ({id: s.id, name: s.name, logins: s.logins}))")

    def space(name):
        return next(sp for sp in spaces() if sp["name"] == name)

    def profiles():
        return js("arcla.spaces.profiles.map(p => [p.id, p.name, p.spaces])")

    def profile_id(name):
        return next(p[0] for p in profiles() if p[1] == name)

    def go(name):
        js(f"arcla.top.handler.switchSpace({json.dumps(space(name)['id'])})")
        wait(state, lambda v: v["space"] == name, f"the space {name}")
        time.sleep(0.3)

    def open_tab(path, title):
        page = cdp.Page(s["browser"].new_tab(base + path))
        page.wait(f"document.title == {json.dumps(title)}", what=f"{path} saying {title!r}")
        wait(state, lambda v: v["selected"] == title, f"the row {title!r} on screen")
        return page

    def show(want, what):
        """A new tab of /show in the space on screen sees the cookie `want`; the tab is closed again."""
        try:
            page = open_tab("/show", f"who={want}")
        except AssertionError as e:
            raise AssertionError(f"{what}: {e}") from None
        page.send("Page.close")
        time.sleep(0.5)

    def visit(path):
        """A page opened in the space on screen, loaded, then closed: it is only in history."""
        title = path.strip("/").replace("-", " ")
        page = open_tab(path, title)
        time.sleep(0.5)  # (history has its title)
        page.send("Page.close")
        wait(state, lambda v: title not in v["rows"], f"{title} closed")
        time.sleep(0.3)

    def suggested(text, present, absent, what):
        """The command bar, from New Tab, with `text` typed, lists the pages `present` from history and not
        `absent`."""
        bar = s["bar"]
        js("document.querySelector('.row.newtab').click()")
        bar.wait(SHOWN, what="the bar shown")
        found = None
        end = time.time() + 15
        while time.time() < end:
            # Typed again now and then: history may still be taking in a visit.
            type_in(bar, text)
            time.sleep(1.0)
            found = sorted({r[1] for r in bar.js(ROWS) if r[0] == "page"})
            if all(p in found for p in present) and not any(p in found for p in absent):
                break
        bar_key(bar, "Escape", "Escape", 27)
        bar.wait(HIDDEN, what="the bar closed")
        for p in present:
            assert p in found, f"{what}: {p} should be suggested; got {found}"
        for p in absent:
            assert p not in found, f"{what}: {p} should not be suggested; got {found}"

    def action(typed, title):
        """One of the command bar's actions, typed and done with Enter."""
        bar = s["bar"]
        js("document.querySelector('.row.newtab').click()")
        bar.wait(SHOWN, what="the bar shown")
        rows = []
        end = time.time() + 15
        while time.time() < end:
            # (Typed again: the bar can clear its field as it opens.)
            type_in(bar, typed)
            time.sleep(0.5)
            rows = bar.js(ROWS)
            if rows and rows[0][:2] == ["action", title]:
                break
        assert rows and rows[0][:2] == ["action", title], (typed, rows)
        bar_key(bar, "Enter", "Enter", 13)
        bar.wait(HIDDEN, what=f"the bar closed after {title}")

    def press(find_js):
        """A real click (inside the page) on an element of the sidebar."""
        js(f"(() => {{ document.querySelectorAll('[data-press]').forEach(e => e.removeAttribute('data-press')); "
           f"({find_js}).setAttribute('data-press', ''); }})()")
        s["sidebar"].click("[data-press]")
        js("document.querySelectorAll('[data-press]').forEach(e => e.removeAttribute('data-press'))")

    def chooser(sel="#arcla-editor"):
        return js(f"({CHOOSER})({json.dumps(sel)})")

    def open_editor():
        js("document.querySelector('#arcla-editor').hidePopover(); arcla.spaces.openEditor()")
        return wait(chooser, lambda v: v["open"], "the space's menu")

    def hide(sel):
        js(f"document.querySelector({json.dumps(sel)}).hidePopover()")

    def name_profile(sel, text):
        """New Profile's name typed in a popover (the field, then Enter)."""
        js(f"(() => {{ const i = document.querySelector({json.dumps(sel + ' .profile-name')}); i.focus(); "
           f"i.value = {json.dumps(text)}; i.dispatchEvent(new Event('input')); "
           "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()")

    def the_list():
        return js(LIST)

    def sheet():
        if not s["sheet"]:
            s["sheet"] = s["browser"].page("chrome://arcla/sheet.html")
            s["sheet"].wait("!!document.querySelector('#arcla-arc')", what="the sheet's page")
        return s["sheet"].js(SHEET)

    def press_sheet(label):
        time.sleep(0.5)  # (a click before it is drawn is lost)
        s["sheet"].js(
            "(() => { const b = [...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == "
            + json.dumps(label) + "); b.setAttribute('data-press', ''); })()")
        s["sheet"].click("#arcla-arc button[data-press]")
        wait(sheet, lambda v: not v["shown"], "the sheet closed")

    def shot(tag):
        s["browser"].screenshot(os.path.join(args.out, f"profiles-{count['step']:02d}-{tag}.png"))

    def sets_on_disk():
        root = os.path.join(s["profile"], "Default", "Storage", "ext")
        return sorted(d for d in os.listdir(root) if d.startswith("arcla-logins-")) if os.path.isdir(root) else []

    start([base + "/Start"])
    kept = False
    try:
        step("the sets of logins from before Profiles are Profiles, named after their spaces; nothing deleted")
        wait(profiles, lambda v: len(v) == 3, "three Profiles")
        assert profiles() == [["", "Default", 1], [WORK_SET, "Work", 2], [SIDE_SET, "Side", 0]], profiles()
        assert [(sp["name"], sp["logins"]) for sp in spaces()] == [
            ("Personal", ""), ("Work", WORK_SET), ("Side", WORK_SET)], spaces()
        def saved():
            with open(os.path.join(s["profile"], "Default", "Preferences"), encoding="utf-8") as f:
                return json.load(f)["arcla"]
        # (The browser writes its preferences a few seconds after a change.)
        prefs = wait(saved, lambda v: "profiles" in v, "the Profiles in the preferences file", timeout=30)
        assert [p["name"] for p in prefs["profiles"]] == ["Work", "Side"], prefs
        assert all(not sp["ownLogins"] for sp in prefs["spaces"]), prefs["spaces"]

        step("New Profile... in Side's menu: a name in use is refused; a new one takes Side there, nothing asked")
        go("Side")
        open_tab("/show", "who=none")
        e = open_editor()
        assert e["profiles"] == ["Default", "Work", "Side"] and e["sel"] == ["Work"], e
        press("document.querySelector('#arcla-editor [data-new-profile]')")
        e = wait(chooser, lambda v: v["form"] and v["focused"], "New Profile asking for a name")
        name_profile("#arcla-editor", "  side ")
        e = wait(chooser, lambda v: v["error"], "a name in use refused")
        assert e["error"] == "A Profile with that name already exists.", e
        name_profile("#arcla-editor", "default")
        wait(chooser, lambda v: v["error"] == "A Profile with that name already exists.", "Default's name refused")
        name_profile("#arcla-editor", "   ")
        wait(chooser, lambda v: v["error"] == "Give the Profile a name.", "no name refused")
        assert space("Side")["logins"] == WORK_SET, "a refused name moved the space"
        name_profile("#arcla-editor", "Errands")
        errands = wait(lambda: space("Side")["logins"], lambda v: v not in (WORK_SET, ""), "Side in Errands")
        assert [errands, "Errands", 1] in profiles(), profiles()
        assert not sheet()["shown"], "a new Profile asked first"
        e = wait(chooser, lambda v: v["sel"] == ["Errands"] and not v["form"], "Errands ticked")
        time.sleep(0.4)
        shot("space-menu")
        hide("#arcla-editor")
        # Its tab opened again in the new Profile: signed out.
        wait(state, lambda v: v["selected"] == "who=none", "Side's tab in Errands")

        step("moving a space to another Profile asks first, in Arc's words; then its tab has that Profile's "
             "cookies")
        go("Work")
        # (Its tab is closed again: loaded again somewhere else it would set the cookie there.)
        set_work = open_tab("/set?v=work", "set work")
        set_work.send("Page.close")
        wait(state, lambda v: "set work" not in v["rows"], "set work closed")
        go("Side")
        open_editor()
        press(f"document.querySelector('#arcla-editor [data-profile={json.dumps(WORK_SET)}]')")
        v = wait(sheet, lambda v: v["shown"], "the question")
        assert v["title"] == "Move \u201cSide\u201d to \u201cWork\u201d?", v
        assert ("Each Profile has different browser data, so your Side Space might look a little different!"
                in v["text"]), v["text"]
        assert "you might get logged out of some websites, see different Favorites up top" in v["text"], v["text"]
        assert v["buttons"] == ["Cancel", "Move Space"], v
        shot("move-question")
        press_sheet("Cancel")
        assert space("Side")["logins"] == errands, "Cancel moved the space"
        open_editor()
        press(f"document.querySelector('#arcla-editor [data-profile={json.dumps(WORK_SET)}]')")
        wait(sheet, lambda v: v["shown"], "the question again")
        press_sheet("Move Space")
        wait(lambda: space("Side")["logins"], lambda v: v == WORK_SET, "Side in Work's Profile")
        hide("#arcla-editor")
        wait(state, lambda v: v["selected"] == "who=work", "Side's tab opened again with Work's cookie")

        step("two spaces of one Profile share cookies, favorites and history; a space of another does not")
        show("work", "Side")
        go("Personal")
        show("none", "Personal, in Default")
        go("Work")
        open_tab("/FavW", "FavW")
        tab = js("[...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent "
                 "== 'FavW').dataset.id")
        js(f"arcla.sidebar.setFavorite({json.dumps(tab)}, true)")
        wait(state, lambda v: v["favs"] == ["FavW"], "Work's favorite")
        visit("/Work-plans")
        go("Side")
        wait(state, lambda v: v["favs"] == ["FavW"], "Work's favorite in Side, of the same Profile")
        suggested("plans", ["Work plans"], [], "Side, of Work's Profile")
        go("Personal")
        assert state()["favs"] == [], f"Work's favorite in Personal: {state()['favs']}"
        visit("/Home-notes")
        suggested("notes", ["Home notes"], [], "Personal")
        suggested("plans", [], ["Work plans"], "Personal, in Default")
        go("Side")
        suggested("notes", [], ["Home notes"], "Side, in Work's Profile")

        step("Change Profile and New Profile in the command bar")
        action("change prof", "Change Profile")
        e = wait(lambda: chooser("#arcla-profile-picker"), lambda v: v["open"], "Change Profile")
        assert e["title"] == "Change Profile for \u201cSide\u201d" and e["sel"] == ["Work"], e
        assert e["profiles"] == ["Default", "Work", "Side", "Errands"], e
        press(f"document.querySelector('#arcla-profile-picker [data-profile={json.dumps(errands)}]')")
        wait(sheet, lambda v: v["shown"] and "\u201cErrands\u201d" in v["title"], "the question")
        press_sheet("Move Space")
        wait(lambda: space("Side")["logins"], lambda v: v == errands, "Side in Errands again")
        assert not chooser("#arcla-profile-picker")["open"], "Change Profile stayed open"
        action("new prof", "New Profile")
        wait(lambda: chooser("#arcla-profile-picker"), lambda v: v["open"] and v["form"] and v["focused"],
             "New Profile asking for a name")
        name_profile("#arcla-profile-picker", "Travel")
        travel = wait(lambda: space("Side")["logins"], lambda v: v not in (errands, WORK_SET, ""), "Side in Travel")
        assert [travel, "Travel", 1] in profiles(), profiles()
        wait(lambda: chooser("#arcla-profile-picker"), lambda v: not v["open"], "New Profile closed")
        show("none", "Side in its new Profile")
        open_tab("/set?v=travel", "set travel").send("Page.close")
        wait(state, lambda v: "set travel" not in v["rows"], "set travel closed")

        if cdp.MAC:
            step("Change Profile and New Profile in the File menu")
            items = s["browser"].mac_main_menu()
            file = [item for menu, item, on in items if menu == "File" and on]
            assert "New Profile" in file and "Change Profile" in file, items
            assert s["browser"].mac_main_menu(choose=("File", "Change Profile")) == "ok"
            e = wait(lambda: chooser("#arcla-profile-picker"), lambda v: v["open"], "Change Profile from the menu")
            assert e["sel"] == ["Travel"], e
            hide("#arcla-profile-picker")
            assert s["browser"].mac_main_menu(choose=("File", "New Profile")) == "ok"
            wait(lambda: chooser("#arcla-profile-picker"), lambda v: v["open"] and v["form"],
                 "New Profile from the menu")
            hide("#arcla-profile-picker")

        step("the Profiles list: each with how many spaces use it; the sidebar's menu has it too")
        if cdp.MAC:
            before = cdp.popups(s["browser"].pid)
            js("arcla.top.handler.showSidebarMenu(120, 600)")
            items = wait(lambda: s["browser"].mac_menu(), lambda v: v, "the sidebar's menu")
            assert "Profiles\u2026" in [i["title"] for i in items], [i["title"] for i in items]
            s["browser"]._mac_ask("menu?vk=27")
            wait(lambda: s["browser"].mac_menu(), lambda v: v is None, "the sidebar's menu closed")
            del before
        action("profiles", "Profiles")
        v = wait(the_list, lambda v: v["open"] and len(v["rows"]) == 5, "the Profiles list")
        assert v["rows"] == [["Default", "1 Space", False, True, ""], ["Work", "1 Space", True, False, ""],
                             ["Side", "No Spaces", True, False, ""], ["Errands", "No Spaces", True, False, ""],
                             ["Travel", "1 Space", True, False, ""]], v["rows"]
        assert "Saved passwords and extensions are shared by every Profile." in v["about"], v["about"]
        assert v["unused"], "Delete unused Profiles is off"
        time.sleep(0.4)
        shot("list")

        step("rename: a name in use is refused; Work becomes Office; Default keeps its name")
        rename = ("(() => { const i = document.querySelector('#arcla-profiles [data-profile-row=\"%s\"] "
                  ".profile-rename'); i.focus(); i.value = %s; i.dispatchEvent(new Event('input')); "
                  "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()")
        js(rename % (WORK_SET, json.dumps("travel")))
        v = wait(the_list, lambda v: v["rows"][1][4], "the name refused")
        assert v["rows"][1][4] == "A Profile with that name already exists.", v
        js(rename % (WORK_SET, json.dumps("Office")))
        wait(profiles, lambda v: [WORK_SET, "Office", 1] in v, "Work's Profile named Office")
        js("document.activeElement.blur()")
        v = wait(the_list, lambda v: v["rows"][1][0] == "Office" and not v["rows"][1][4], "the list after")
        assert js("arcla.top.handler.renameProfile('', 'Mine').then(r => r.error)") == ""
        assert profiles()[0] == ["", "Default", 1], profiles()

        step("Delete this Profile asks; then its space goes to Default, its history and storage go")
        press(f"document.querySelector('#arcla-profiles [data-delete-profile={json.dumps(WORK_SET)}]')")
        v = wait(sheet, lambda v: v["shown"], "the question")
        assert v["title"] == "Delete \u201cOffice\u201d?", v
        assert ("Deleting \u201cOffice\u201d will permanently remove any cookies, history, and logins that belong "
                "to this Profile." in v["text"]), v["text"]
        assert "The Space Work moves to Default." in v["text"] and "cannot be undone" in v["text"], v["text"]
        assert v["buttons"] == ["Cancel", "Delete Profile"], v
        shot("delete-question")
        press_sheet("Cancel")
        assert WORK_SET in [p[0] for p in profiles()], "Cancel deleted the Profile"
        assert "arcla-logins-" + WORK_SET in sets_on_disk(), sets_on_disk()
        press(f"document.querySelector('#arcla-profiles [data-delete-profile={json.dumps(WORK_SET)}]')")
        wait(sheet, lambda v: v["shown"], "the question again")
        press_sheet("Delete Profile")
        wait(profiles, lambda v: WORK_SET not in [p[0] for p in v], "Office deleted")
        assert space("Work")["logins"] == "", spaces()
        v = wait(the_list, lambda v: len(v["rows"]) == 4, "the list without Office")
        assert v["rows"][0][:2] == ["Default", "2 Spaces"], v
        hide("#arcla-profiles")
        go("Work")
        # Its tab is in Default now (signed out there); its favorite is Default's.
        wait(state, lambda v: "FavW" in v["favs"], "Office's favorite in Default")
        show("none", "Work, in Default")
        go("Personal")
        wait(state, lambda v: "FavW" in v["favs"], "Office's favorite in Personal")
        # Visited only in Office: gone from history.
        suggested("plans", [], ["Work plans"], "Personal, Office deleted")
        suggested("notes", ["Home notes"], [], "Personal, its own history kept")

        step("Delete unused Profiles asks, listing them; then only the Profiles in use are left")
        action("profiles", "Profiles")
        wait(the_list, lambda v: v["open"], "the Profiles list")
        press("document.querySelector('#arcla-profiles [data-delete-unused]')")
        v = wait(sheet, lambda v: v["shown"], "the question")
        assert v["title"] == "Delete unused Profiles?", v
        assert "The unused Profiles to be deleted are: Side, Errands." in v["text"], v["text"]
        assert v["buttons"] == ["Cancel", "Delete Profiles"], v
        press_sheet("Delete Profiles")
        wait(profiles, lambda v: v == [["", "Default", 2], [travel, "Travel", 1]], "only Default and Travel")
        v = wait(the_list, lambda v: len(v["rows"]) == 2, "the list")
        assert not v["unused"], "Delete unused Profiles is on with none unused"
        hide("#arcla-profiles")

        step("a restart keeps the Profiles, which spaces use them, and their cookies; deleted storage is gone")
        time.sleep(4)  # the session is written every few seconds
        cdp.quit(s["proc"], s["browser"], s["profile"], keep_profile=True)
        start(["--restore-last-session"])
        assert profiles() == [["", "Default", 2], [travel, "Travel", 1]], profiles()
        assert [(sp["name"], sp["logins"]) for sp in spaces()] == [
            ("Personal", ""), ("Work", ""), ("Side", travel)], spaces()
        go("Side")
        show("travel", "Side after the restart")
        go("Personal")
        show("none", "Personal after the restart")
        # (The browser's sweep of storage nothing names, at the start.)
        wait(sets_on_disk, lambda v: v == ["arcla-logins-" + travel], "only Travel's storage on disk", timeout=60)
        kept = True
    finally:
        if not kept:
            try:
                s["browser"].screenshot(os.path.join(args.out, "profiles-failed.png"))
                print("state:", state(), "profiles:", profiles(), flush=True)
                print("pages:", [(t.get("title"), t.get("url")) for t in s["browser"].targets()
                                 if t.get("url", "").startswith("http")], flush=True)
            except Exception:
                pass
        cdp.quit(s["proc"], s["browser"], s["profile"])
        server.shutdown()
    print(f"profiles test passed: all {count['step']} steps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
