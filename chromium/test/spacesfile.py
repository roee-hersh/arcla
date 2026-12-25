"""Export Spaces and Import Spaces in the Chromium build (docs/firefox-design.md, "Spaces file").

    py -3 spacesfile.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

The file dialog is the system's and cannot be driven from here: with --arcla-test-files the test names
the file itself (the sidebar's handler takes a path). Pages come from a server on 127.0.0.1 started
here; nothing goes to the internet.

It checks: the two lines at the end of the sidebar's menu; files that are not JSON, not an Arcla
Spaces file or from a newer Arcla are refused with a sheet that says why, and change nothing; a file
with two spaces, folders (one inside another), split views, favourites and a bad address shows what
it holds before anything is done, and Esc cancels; Import builds the spaces after the ones there, a
new profile's empty starting space goes, the rows are in the file's order with their folders (one
inside another) and splits, a closed folder stays closed, and no imported tab is loaded before it is clicked; Export
writes the spaces with what each has above the line (web pages only) and the favourites, and says
what it wrote, each space with its Profile by name; the written file imported again adds numbered copies in the
same Profiles and no second favourite; everything is there after a restart; in a profile that has tabs the
starting space stays; a Profile the file names that is not here is made once, and its spaces share it (a file
without Profiles gives a space with logins of its own a Profile of its own, named after it).
Screenshots: the menu, the sheet before importing, after, and after exporting.
"""
import argparse
import ctypes
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
from menus import popups, new_popup  # noqa: E402

user32 = cdp.user32()

REQUESTS = []  # every path asked for: an imported tab is not loaded before it is clicked


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        REQUESTS.append(self.path)
        if self.path.startswith("/p/"):
            title = urllib.parse.unquote(self.path[3:])
            body, code = f"<!doctype html><meta charset=utf-8><title>{title}</title><h1>{title}</h1>".encode(), 200
        else:
            body, code = b"", 404
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# The sidebar as drawn: the space's name, the dots ("*" on the lit one), the favourites, and the rows:
# "folder:<name>" ("+" when open), "split:<a>+<b>", a tab's title, "|" for the divider; "  " before a
# row in a folder.
STATE = """
(() => {
  const title = e => e.querySelector('.title').textContent;
  const rows = [...document.querySelectorAll('#rows > *')].map(e => {
    const inside = '  '.repeat(Number(e.dataset.depth || (e.hasAttribute('infolder') ? 1 : 0)));
    return e.id == 'arcla-divider' ? '|' :
      e.matches('.row.folder') ? inside + 'folder:' + title(e) + (e.hasAttribute('open') ? '+' : '') :
      e.matches('.row.split') ? inside + 'split:' + [...e.querySelectorAll('.row.tab .title')].map(t => t.textContent).join('+') :
      e.matches('.row.tab') ? inside + title(e) : null;
  }).filter(x => x !== null);
  return {
    name: document.querySelector('#arcla-space-name').textContent,
    dots: [...document.querySelectorAll('#arcla-space-dots .arcla-space-dot')].map(
        d => d.title + (d.classList.contains('active') ? '*' : '')),
    favorites: [...document.querySelectorAll('#favs:not([hidden]) .fav')].map(e => e.title),
    above: rows.slice(0, rows.indexOf('|')),
    below: rows.slice(rows.indexOf('|') + 1),
  };
})()
"""

# The sheet as drawn.
SHEET = """
(() => {
  const c = document.querySelector('#arcla-arc');
  const b = c.getBoundingClientRect();
  const text = s => [...c.querySelectorAll(s)].map(e => e.textContent);
  const st = c.querySelector('.st');
  return {
    shown: document.visibilityState == 'visible' && c.childElementCount > 0,
    title: c.querySelector('h2')?.textContent ?? '',
    status: st ? [st.classList.contains('ok') ? 'ok' : st.classList.contains('warn') ? 'warn' : '', st.textContent] : null,
    file: c.querySelector('p.file')?.textContent ?? '',
    section: c.querySelector('.sec')?.textContent ?? '',
    items: [...c.querySelectorAll('.item')].map(i => [
      !!i.querySelector('.sw'), i.querySelector('.name').textContent, i.querySelector('.cnt').textContent]),
    paragraphs: text('p:not(.file):not(.note)'),
    notes: text('p.note'),
    busy: !!c.querySelector('.prog'),
    buttons: [...c.querySelectorAll('.btns button')].map(e => e.textContent + (e.classList.contains('pri') ? '*' : '')),
    box: [b.x, b.y, b.width, b.height].map(Math.round),
    width: innerWidth, height: innerHeight,
    dim: getComputedStyle(document.body).backgroundColor,
  };
})()
"""


def tab(url, title):
    return {"type": "tab", "url": url, "title": title}


def the_file(site):
    """Two spaces: folders (one inside another), split views, a closed folder, a bad address."""
    p = lambda t: tab(f"{site}/p/{t}", t)  # noqa: E731
    return {
        "format": "arcla-spaces", "version": 1, "exported": "2026-12-05T10:00:00.000Z", "app": "Arcla 1.9.0 (test)",
        "spaces": [
            {"name": "Work", "icon": "\U0001F4BC", "color": "mint", "appearance": "dark", "theme": None,
             "logins": "own", "archiveAfterHours": 24, "aiPanel": "claude",
             "pinned": [
                 p("Mail"),
                 {"type": "folder", "name": "Docs", "color": "blue", "collapsed": False, "items": [
                     p("Spec"),
                     {"type": "split", "tabs": [p("Left"), p("Right")]},
                     {"type": "folder", "name": "Inner", "color": "red", "collapsed": True, "items": [p("Deep")]},
                 ]},
                 {"type": "split", "tabs": [p("One"), p("Two")]},
                 tab("javascript:alert(1)", "Bad"),
             ]},
            {"name": "Play", "icon": "", "color": "peach", "appearance": "auto", "theme": None,
             "logins": "firefox", "archiveAfterHours": 12, "aiPanel": "",
             "pinned": [
                 p("Games"),
                 {"type": "folder", "name": "Closed", "color": "green", "collapsed": True, "items": [p("Hidden")]},
             ]},
        ],
        "favorites": [
            # Fav1 with Work's logins (its own), Fav2 with the browser's (as Play has).
            {"url": f"{site}/p/Fav1", "title": "Fav1", "space": 0},
            {"url": f"{site}/p/Fav2", "title": "Fav2", "space": None},
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    files = tempfile.mkdtemp(prefix="arcla-files-")

    def write(name, text):
        path = os.path.join(files, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))
        return path.replace("\\", "/")

    s = {}

    def start(profile=None, pages=()):
        proc, browser, profile = cdp.launch(args.binary, args=["--arcla-test-files", *pages], profile=profile)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        s.update(proc=proc, browser=browser, profile=profile, sidebar=sidebar, sheet=None)

    def stop(keep=False):
        cdp.quit(s["proc"], s["browser"], s["profile"], keep_profile=keep)

    def wait(read, test, what, timeout=15):
        end = time.time() + timeout
        while True:
            try:
                value = read()
            except RuntimeError as e:
                value = {"error": str(e)}
            if "error" not in value and test(value):
                return value
            assert time.time() < end, f"timed out waiting for {what}: {value}"
            time.sleep(0.15)

    def state():
        return s["sidebar"].js(STATE)

    def sheet():
        if not s["sheet"]:
            s["sheet"] = s["browser"].page("chrome://arcla/sheet.html")
            s["sheet"].wait("!!document.querySelector('#arcla-arc')", what="the sheet's page")
        return s["sheet"].js(SHEET)

    def sheet_with(title):
        return wait(sheet, lambda v: v["shown"] and v["title"] == title, f"the sheet '{title}'")

    def sheet_gone():
        wait(sheet, lambda v: not v["shown"], "the sheet closed")

    def press(label):
        # (The sheet may still be drawing its buttons.)
        s["sheet"].wait("[...document.querySelectorAll('#arcla-arc button')].some(b => b.textContent == "
                       + json.dumps(label) + ")", what=f"the button {label}")
        s["sheet"].js(
            "(() => { const b = [...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == "
            + json.dumps(label) + "); b.setAttribute('data-press', ''); })()")
        s["sheet"].click("#arcla-arc button[data-press]")

    def escape():
        for kind in ("rawKeyDown", "keyUp"):
            s["sheet"].key_event(type=kind, key="Escape", code="Escape",
                            windowsVirtualKeyCode=27, nativeVirtualKeyCode=27)

    def import_file(path):
        s["sidebar"].js(f"arcla.top.handler.importSpaces({json.dumps(path)})")

    def export_file(path):
        s["sidebar"].js(f"arcla.top.handler.exportSpaces({json.dumps(path)})")

    def dot(name):
        s["sidebar"].js(f"document.querySelector('.arcla-space-dot[title={json.dumps(name)}]').click()")
        wait(state, lambda v: name + "*" in v["dots"], f"the space {name}")

    start()
    try:
        browser = s["browser"]
        first = state()
        assert first["dots"] == ["Personal*"] and first["favorites"] == [], first

        step("1. The sidebar's menu ends with Export Spaces... and Import Spaces...")
        before = popups(browser.pid)
        s["sidebar"].js("arcla.top.handler.showSidebarMenu(120, 600)")
        root, _ = new_popup(browser.pid, before, "the sidebar's menu")
        time.sleep(0.4)
        width, height, data = cdp._grab_window(root)
        cdp._write_png(os.path.join(args.out, "spacesfile-menu.png"), width, height, data)
        user32.PostMessageW(root, 0x0100, 0x1B, 0)
        end = time.time() + 5
        while root in popups(browser.pid) and time.time() < end:
            time.sleep(0.1)
        assert root not in popups(browser.pid), "the menu closed"

        step("2. Files that are not an Arcla Spaces file are refused, and nothing changes")
        bad = [
            (write("notjson.json", "{ this is not json"), "This is not an Arcla Spaces file: it is not readable JSON."),
            (write("other.json", {"format": "bookmarks", "version": 1, "spaces": []}), "This is not an Arcla Spaces file."),
            (write("newer.json", {"format": "arcla-spaces", "version": 99, "spaces": []}),
             "This file was made by a newer Arcla (format version 99; this Arcla reads version 1). "
             "Update Arcla, then import it again."),
            (write("nolist.json", {"format": "arcla-spaces", "version": 1}), "This Arcla Spaces file has no list of spaces."),
            ((files + "/missing.json").replace("\\", "/"), "It could not be read."),
        ]
        for at, (path, why) in enumerate(bad):
            import_file(path)
            # (The sheet is shown before its words are changed: the last file's may still be in it.)
            v = wait(sheet, lambda v: v["shown"] and v["title"] == "This file cannot be imported"
                     and v["paragraphs"][:1] == [why], f"the sheet for {os.path.basename(path)}")
            assert v["paragraphs"] == [why, "Nothing was changed."], (at, v)
            assert v["buttons"] == ["Close*"] and not v["busy"] and v["status"] is None, v
            if at % 2:
                escape()
            else:
                press("Close")
            sheet_gone()
        assert state() == first, state()

        step("3. A file says what it holds before anything is done; Esc cancels")
        path = write("Arcla Spaces test.json", the_file(site))
        import_file(path)
        v = sheet_with("Import Spaces")
        assert v["file"] == "Arcla Spaces test.json", v
        assert v["section"] == "Spaces", v
        assert v["items"] == [
            [True, "\U0001F4BC Work", "7 pinned · 2 folders · 2 splits"],
            [True, "Play", "2 pinned · 1 folder"],
            [False, "Favourites", "2"],
        ], v["items"]
        assert v["paragraphs"] == ["They are added beside your spaces; nothing here is replaced or deleted."], v
        assert len(v["notes"]) == 2 and "own logins" in v["notes"][0], v
        assert v["notes"][1] == "1 thing in this file could not be read and will be left out.", v
        assert v["buttons"] == ["Cancel", "Import*"], v
        # The card: 400 wide, in the middle of the window, which is dimmed.
        x, y, w, h = v["box"]
        assert w == 400 and abs(x - (v["width"] - 400) / 2) <= 1 and abs(y - (v["height"] - h) / 2) <= 1, v
        assert v["width"] >= 1400 and v["dim"] == "rgba(30, 20, 60, 0.22)", v
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "spacesfile-import.png"))
        escape()
        sheet_gone()
        assert state() == first and REQUESTS == [], (state(), REQUESTS)

        step("4. Import builds the spaces; a new profile's empty starting space goes")
        import_file(path)
        sheet_with("Import Spaces")
        press("Import")
        v = sheet_with("Spaces imported")
        assert v["status"] == ["ok", "2 spaces, 9 pinned tabs, 3 folders, 2 split views, 2 favourites"], v
        assert v["notes"] == ["1 thing in the file could not be read and was left out."], v
        assert v["buttons"] == ["Show my spaces*"], v
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "spacesfile-imported.png"))
        press("Show my spaces")
        sheet_gone()
        # Inner is inside Docs, and closed, as in the file.
        work = ["Mail", "folder:Docs+", "  Spec", "  split:Left+Right", "  folder:Inner", "split:One+Two"]
        v = wait(state, lambda v: v["dots"] == ["Work*", "Play"] and v["above"] == work, "Work as in the file")
        assert v["name"] == "Work" and v["favorites"] == ["Fav1"] and v["below"] == [], v
        logins = s["sidebar"].js("arcla.spaces.spaces.map(s => s.logins)")
        assert logins[0] != "" and logins[1] == "", f"Work has logins of its own, Play the browser's: {logins}"
        # A file without Profiles: a space with logins of its own gets a Profile of its own, named after it.
        profiles = s["sidebar"].js("arcla.spaces.profiles.map(p => [p.id, p.name])")
        assert profiles == [["", "Default"], [logins[0], "Work"]], profiles

        step("5. No imported tab is loaded before it is clicked")
        time.sleep(1)
        loaded = sorted({r for r in REQUESTS if r.startswith("/p/")})
        assert loaded == ["/p/Mail"], loaded  # the one on screen
        s["sidebar"].js("[...document.querySelectorAll('.row.tab')].find(e => "
                        "e.querySelector('.title').textContent == 'Spec').click()")
        wait(lambda: {"r": list(REQUESTS)}, lambda v: "/p/Spec" in v["r"], "Spec loaded when clicked")
        assert not any(r in REQUESTS for r in ("/p/Left", "/p/Deep", "/p/One", "/p/Games", "/p/Fav1")), REQUESTS

        step("6. The second space: its rows, and a closed folder stays closed")
        dot("Play")
        v = wait(state, lambda v: v["above"][:2] == ["Games", "folder:Closed"], "Play as in the file")
        assert "Mail" not in v["above"] and v["favorites"] == ["Fav2"], v  # favorites follow the logins
        dot("Work")
        wait(state, lambda v: v["above"] == work, "Work again")

        step("7. Export writes the spaces, what each has above the line (web pages only), and the favourites")
        # A page that is not a web page, pinned; and a web page below the line: neither is in the file.
        browser.new_tab("data:text/html,<title>Note</title>note")
        wait(state, lambda v: v["below"][:1] == ["Note"], "the note's tab")
        note = s["sidebar"].js("[...document.querySelectorAll('.row.tab')].find(e => "
                               "e.querySelector('.title').textContent == 'Note').dataset.id")
        s["sidebar"].js(f"arcla.sidebar.setPinnedRow({json.dumps(note)}, true)")
        wait(state, lambda v: "Note" in v["above"], "the note pinned")
        browser.new_tab(f"{site}/p/Loose")
        wait(state, lambda v: v["below"][:1] == ["Loose"], "a tab below the line")
        out = (files + "/out.json").replace("\\", "/")
        export_file(out)
        v = sheet_with("Spaces exported")
        assert v["status"] == ["ok", "2 spaces, 9 pinned tabs, 3 folders, 2 split views, 2 favourites"], v
        assert v["file"] == "out.json" and v["buttons"] == ["Close*"], v
        assert len(v["paragraphs"]) == 1 and v["paragraphs"][0].startswith(
            "Addresses and names only: no cookies, passwords or history."), v
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "spacesfile-exported.png"))
        press("Close")
        sheet_gone()
        with open(out, encoding="utf-8") as f:
            text = f.read()
        made = json.loads(text)
        assert made["format"] == "arcla-spaces" and made["version"] == 1, made
        assert made["app"].startswith("Arcla (Chromium ") and made["exported"].startswith("20"), made
        p = lambda t: tab(f"{site}/p/{t}", t)  # noqa: E731
        want = [
            {"name": "Work", "icon": "\U0001F4BC", "color": "mint", "appearance": "dark", "theme": None,
             "logins": "own", "profile": "Work", "archiveAfterHours": 24, "aiPanel": "claude",
             "pinned": [
                 p("Mail"),
                 {"type": "folder", "name": "Docs", "color": "blue", "collapsed": False, "items": [
                     p("Spec"), {"type": "split", "tabs": [p("Left"), p("Right")]},
                     {"type": "folder", "name": "Inner", "color": "red", "collapsed": True, "items": [p("Deep")]}]},
                 {"type": "split", "tabs": [p("One"), p("Two")]},
             ]},
            {"name": "Play", "icon": "", "color": "peach", "appearance": "auto", "theme": None,
             "logins": "firefox", "profile": "Default", "archiveAfterHours": 12, "aiPanel": "",
             "pinned": [
                 p("Games"),
                 {"type": "folder", "name": "Closed", "color": "green", "collapsed": True, "items": [p("Hidden")]},
             ]},
        ]
        assert made["spaces"] == want, json.dumps(made["spaces"], indent=1)
        # (Each with the first space of the file that has its logins.)
        assert made["favorites"] == [{"url": f"{site}/p/Fav1", "title": "Fav1", "space": 0},
                                     {"url": f"{site}/p/Fav2", "title": "Fav2", "space": 1}], made["favorites"]
        assert "Note" not in text and "Loose" not in text, "only web pages above the line"
        # Writing the file loaded nothing. (Games was loaded when its space was shown.)
        assert not any(r in REQUESTS for r in ("/p/Left", "/p/Deep", "/p/One", "/p/Hidden")), REQUESTS

        step("8. The written file imported again: numbered copies beside them, in the same Profiles; no second "
             "favourite")
        import_file(out)
        v = sheet_with("Import Spaces")
        assert [i[1] for i in v["items"]] == ["\U0001F4BC Work (2)", "Play (2)", "Favourites"], v["items"]
        assert v["notes"] == [], v  # (the file's Profiles are here: nobody starts signed out)
        press("Import")
        v = sheet_with("Spaces imported")
        assert v["status"] == ["ok", "2 spaces, 9 pinned tabs, 3 folders, 2 split views, 0 favourites"], v
        assert v["notes"] == [], v
        press("Show my spaces")
        sheet_gone()
        v = wait(state, lambda v: v["dots"] == ["Work", "Play", "Work (2)*", "Play (2)"] and v["above"] == work,
                 "the copy of Work")
        # (The copy is in Work's Profile, by its name: Work's favourite is in it too.)
        assert v["favorites"] == ["Fav1"] and v["below"] == [], v
        logins = s["sidebar"].js("arcla.spaces.spaces.map(s => s.logins)")
        assert logins[2] == logins[0] != "" and logins[1] == logins[3] == "", logins
        assert len(s["sidebar"].js("arcla.spaces.profiles")) == 2, s["sidebar"].js("arcla.spaces.profiles")
        dot("Work")
        v = wait(state, lambda v: v["above"] == work + ["Note"], "Work as it was")
        assert v["below"][:1] == ["Loose"], v

        step("9. Everything is there after a restart")
        stop(keep=True)
        start(profile=s["profile"], pages=["--restore-last-session"])
        v = wait(state, lambda v: sorted(v["dots"]) == sorted(["Work*", "Play", "Work (2)", "Play (2)"])
                 or len(v["dots"]) == 4, "the four spaces")
        assert [d.rstrip("*") for d in v["dots"]] == ["Work", "Play", "Work (2)", "Play (2)"], v
        dot("Work (2)")
        v = wait(state, lambda v: v["above"] == work, "the copy's rows after a restart")
        assert v["favorites"] == ["Fav1"], v
        dot("Work")
        v = wait(state, lambda v: v["name"] == "Work" and v["favorites"] == ["Fav1"], "Work's favourite after a restart")
        dot("Play (2)")
        wait(state, lambda v: v["above"][:2] == ["Games", "folder:Closed"], "the second copy's rows")
        stop()

        step("10. In a profile that has tabs the starting space stays")
        REQUESTS.clear()
        start(pages=[f"{site}/p/Mine"])
        mine = wait(state, lambda v: v["below"] == ["Mine"], "the profile's own tab")
        assert mine["dots"] == ["Personal*"], mine
        import_file(path)
        sheet_with("Import Spaces")
        press("Import")
        sheet_with("Spaces imported")
        press("Show my spaces")
        sheet_gone()
        v = wait(state, lambda v: v["dots"] == ["Personal", "Work*", "Play"] and v["above"] == work, "Work beside Personal")
        dot("Personal")
        v = wait(state, lambda v: v["below"] == ["Mine"], "Personal as it was")
        assert v["above"] == [] and v["favorites"] == ["Fav2"], v

        step("11. Profiles by name: a Profile the file names that is not here is made, once")
        trips = write("trips.json", {"format": "arcla-spaces", "version": 1, "spaces": [
            {"name": "Trip", "color": "sky", "appearance": "auto", "logins": "own", "profile": "Travel",
             "pinned": [tab(f"{site}/p/Map", "Map")]},
            {"name": "Trip 2", "color": "sand", "appearance": "auto", "logins": {"shareWith": 0},
             "profile": "travel", "pinned": []}], "favorites": []})
        import_file(trips)
        v = sheet_with("Import Spaces")
        assert len(v["notes"]) == 1 and "own logins" in v["notes"][0], v  # (Travel is new here)
        press("Import")
        sheet_with("Spaces imported")
        press("Show my spaces")
        sheet_gone()
        wait(state, lambda v: v["dots"][-2:] == ["Trip*", "Trip 2"], "the two trips")
        by_name = dict(s["sidebar"].js("arcla.spaces.spaces.map(s => [s.name, s.logins])"))
        profiles = s["sidebar"].js("arcla.spaces.profiles.map(p => [p.id, p.name, p.spaces])")
        assert by_name["Trip"] == by_name["Trip 2"] != "", by_name
        assert [by_name["Trip"], "Travel", 2] in profiles and len(profiles) == 3, profiles
        print("ok", flush=True)
    finally:
        try:
            stop()
        except Exception:
            pass
        server.shutdown()
        shutil.rmtree(files, ignore_errors=True)


if __name__ == "__main__":
    main()
