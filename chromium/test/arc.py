"""Import from Arc in the Chromium build (docs/firefox-design.md, "Import from Arc"), on a made-up
Arc folder.

    py -3 arc.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

The Arc folder is written here: StorableSidebar.json as Arc writes it (flat key/value lists, a
Little Arc window first, two profiles) and Chromium's Local State. The browser is pointed at it with
--arcla-arc-folder. Pages come from a server on 127.0.0.1 started here.

It checks: a new Arcla offers the import once; the chooser lists Arc's spaces with their counts,
Favourites and Today's unpinned tabs (off); the import makes the spaces with their names, icons,
nearest colours and Appearance, pinned rows in Arc's order, folders closed (one inside another made
its own, an empty one kept), a split of three as a split and a row, today's tabs below the line and
the favourites once each; the new Arcla's empty space goes; nothing is loaded before it is clicked;
what cannot come over is counted; Show my spaces goes to the first; the menu's line; the same after
a restart; a second import brings only what is new and leaves what was closed here closed; a
sidebar file that cannot be read; no Arc: the menu's line is greyed; Arc's folder is unchanged.
Screenshots: the offer, the chooser, the result, the spaces.
"""
import argparse
import ctypes
import hashlib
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

user32 = ctypes.windll.user32
REQUESTS = []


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


# The sidebar as drawn (see spacesfile.py).
STATE = """
(() => {
  const title = e => e.querySelector('.title').textContent;
  const rows = [...document.querySelectorAll('#rows > *')].map(e => {
    const inside = e.hasAttribute('infolder') ? '  ' : '';
    return e.id == 'arcla-divider' ? '|' :
      e.matches('.row.folder') ? 'folder:' + title(e) + (e.hasAttribute('open') ? '+' : '') :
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
    mode: document.documentElement.getAttribute('arcla-mode'),
  };
})()
"""

# The sheet as drawn.
SHEET = """
(() => {
  const c = document.querySelector('#arcla-arc');
  const text = s => [...c.querySelectorAll(s)].map(e => e.textContent);
  return {
    shown: document.visibilityState == 'visible' && c.childElementCount > 0,
    title: c.querySelector('h2')?.textContent ?? '',
    logo: !!c.querySelector('.logo'),
    sections: text('.sec'),
    picks: [...c.querySelectorAll('.pick')].map(p => [
      p.querySelector('.name').textContent, p.querySelector('.cnt').textContent,
      p.querySelector('input').checked, p.querySelector('input').disabled]),
    swatches: [...c.querySelectorAll('.pick')].map(p => p.querySelector('.sw')?.style.background ?? null),
    steps: [...c.querySelectorAll('.st')].map(r => [r.className.replace('st ', ''), r.querySelector('.txt').textContent]),
    paragraphs: text('p:not(.file):not(.note)'),
    bullets: [...c.querySelectorAll('li')].map(e => (e.classList.contains('minus') ? '-' : '+') + e.textContent),
    notes: text('p.note'),
    bar: c.querySelector('.prog i')?.style.width ?? null,
    buttons: [...c.querySelectorAll('.btns button')].map(
        e => e.textContent + (e.classList.contains('pri') ? '*' : '') + (e.disabled ? ' (off)' : '')),
  };
})()
"""


def arc_tab(i, title, url, parent, custom=None):
    return {"id": i, "parentID": parent, "childrenIds": [], "title": custom,
            "data": {"tab": {"savedURL": url, "savedTitle": title}}}


def container(i, children, kind=None):
    return {"id": i, "childrenIds": children,
            "data": {"itemContainer": {"containerType": kind or {"spaceItems": {"_0": "x"}}}}}


def sidebar_file(site, other, extra_personal=()):
    """Two spaces. Personal (Default profile, an emoji, a pink colour): a pinned tab, a folder Reading
    (its tab with a name of its own) with a folder Later inside it, a split of three tabs, an empty
    folder, an arc:// page and an easel (both left), and two unpinned tabs. Work (Profile 1, Arc's
    briefcase icon, a blue dark theme, the older newContainerIDs form): a tab and a split of two.
    Favourites: two in Default, one in Profile 1 and the same address again in Profile 1 (one tile)."""
    tab = lambda i, title, parent, custom=None: arc_tab(i, title, f"{site}/p/{title}", parent, custom)  # noqa: E731
    items = [
        container("p-pinned", ["t-news", "f-reading", "v-three", "f-empty", "t-arc", "e-easel",
                               *[e["id"] for e in extra_personal]]),
        tab("t-news", "News", "p-pinned"),
        {"id": "f-reading", "parentID": "p-pinned", "childrenIds": ["t-paper", "f-later"], "title": "Reading",
         "data": {"list": {}}},
        arc_tab("t-paper", "Paper page", f"{site}/p/Paper", "f-reading", custom="My Paper"),
        {"id": "f-later", "parentID": "f-reading", "childrenIds": ["t-novel"], "title": "Later", "data": {"list": {}}},
        tab("t-novel", "Novel", "f-later"),
        {"id": "v-three", "parentID": "p-pinned", "childrenIds": ["t-left", "t-right", "t-third"],
         "data": {"splitView": {"layoutOrientation": "horizontal", "itemWidthFactors": [1, 1, 1]}}},
        tab("t-left", "Left", "v-three"),
        tab("t-right", "Right", "v-three"),
        tab("t-third", "Third", "v-three"),
        {"id": "f-empty", "parentID": "p-pinned", "childrenIds": [], "title": "Empty", "data": {"list": {}}},
        {"id": "t-arc", "parentID": "p-pinned", "childrenIds": [],
         "data": {"tab": {"savedURL": "arc://settings", "savedTitle": "Settings"}}},
        {"id": "e-easel", "parentID": "p-pinned", "childrenIds": [], "title": "Board", "data": {"easel": {}}},
        *extra_personal,
        container("p-unpinned", ["t-today1", "t-today2"]),
        tab("t-today1", "Today one", "p-unpinned"),
        tab("t-today2", "Today two", "p-unpinned"),
        container("w-pinned", ["t-board", "v-two"]),
        arc_tab("t-board", "Board", f"{other}/p/Board", "w-pinned"),
        {"id": "v-two", "parentID": "w-pinned", "childrenIds": ["t-docs", "t-chat"], "data": {"splitView": {}}},
        tab("t-docs", "Docs", "v-two"),
        tab("t-chat", "Chat", "v-two"),
        container("w-unpinned", []),
        container("fav-default", ["t-mail", "t-cal"], {"topApps": {"_0": {"default": True}}}),
        tab("t-mail", "Mail", "fav-default"),
        tab("t-cal", "Calendar", "fav-default"),
        container("fav-p1", ["t-music", "t-mail2"],
                  {"topApps": {"_0": {"custom": {"_0": {"directoryBasename": "Profile 1"}}}}}),
        tab("t-music", "Music", "fav-p1"),
        tab("t-mail2", "Mail", "fav-p1"),
    ]
    colour = lambda r, g, b: {"red": r, "green": g, "blue": b, "alpha": 1, "colorSpace": "extendedSRGB"}  # noqa: E731
    spaces = [
        {"id": "s-personal", "title": "Personal", "profile": {"default": True},
         "containerIDs": ["pinned", "p-pinned", "unpinned", "p-unpinned"],
         "customInfo": {"iconType": {"emoji_v2": "\U0001F3E0"}, "windowTheme": {"background": {"single": {"_0": {
             "contentOverBackgroundAppearance": "light",
             "style": {"color": {"_0": {"blendedSingleColor": {"_0": {"color": colour(0.95, 0.45, 0.7)}}}}}}}}}}},
        {"id": "s-work", "title": "Work",
         "profile": {"custom": {"_0": {"directoryBasename": "Profile 1", "machineID": "m"}}},
         "newContainerIDs": [{"pinned": {}}, "w-pinned", {"unpinned": {"_0": {"shared": {}}}}, "w-unpinned"],
         "customInfo": {"iconType": {"icon": "briefcase"}, "windowTheme": {"background": {"single": {"_0": {
             "contentOverBackgroundAppearance": "dark",
             "style": {"color": {"_0": {"blendedSingleColor": {"_0": {"color": colour(0.1, 0.35, 1.05)}}}}}}}}}}},
    ]
    flat = lambda pairs: [x for kv in pairs for x in kv]  # noqa: E731
    little = {"spaces": [], "items": [], "topAppsContainerIDs": []}
    main_ = {"spaces": flat((s["id"], s) for s in spaces), "items": flat((i["id"], i) for i in items),
             "topAppsContainerIDs": [{"default": True}, "fav-default",
                                     {"custom": {"_0": {"directoryBasename": "Profile 1"}}}, "fav-p1"]}
    return {"sidebar": {"containers": [{"littleBrowser": {"_0": "lw"}}, little, {"global": {}}, main_]},
            "sidebarSyncState": {}, "firebaseSyncState": {}, "version": 1}


def write_arc(root, site, other, extra_personal=()):
    os.makedirs(os.path.join(root, "User Data", "Default"), exist_ok=True)
    os.makedirs(os.path.join(root, "User Data", "Profile 1"), exist_ok=True)
    with open(os.path.join(root, "StorableSidebar.json"), "w", encoding="utf-8") as f:
        json.dump(sidebar_file(site, other, extra_personal), f, ensure_ascii=False)
    state = {"profile": {"info_cache": {"Default": {"name": "Me"}, "Profile 1": {"name": "Work"},
                                        "__ARC_SYSTEM_PROFILE": {}}}}
    with open(os.path.join(root, "User Data", "Local State"), "w") as f:
        json.dump(state, f)


def files(root):
    """Every file under root: its size and a hash of what is in it."""
    out = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                data = f.read()
            out[os.path.relpath(path, root)] = (len(data), hashlib.sha256(data).hexdigest())
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    site, other = f"http://127.0.0.1:{port}", f"http://localhost:{port}"
    arc = tempfile.mkdtemp(prefix="arcla-arc-data-")
    write_arc(arc, site, other)
    before = files(arc)

    s = {}

    def start(profile=None, extra=(), folder=arc):
        proc, browser, profile = cdp.launch(
            args.binary, args=[f"--arcla-arc-folder={folder}", *extra], profile=profile)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        s.update(proc=proc, browser=browser, profile=profile, sidebar=sidebar, sheet=None)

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

    def no_sheet():
        """No sheet on screen (its page is made the first time one is shown)."""
        if not s["sheet"] and not any(t.get("url") == "chrome://arcla/sheet.html" for t in s["browser"].targets()):
            return True
        return not sheet()["shown"]

    def sheet_with(title, timeout=15):
        return wait(sheet, lambda v: v["shown"] and v["title"] == title, f"the sheet '{title}'", timeout)

    def sheet_gone():
        wait(sheet, lambda v: not v["shown"], "the sheet closed")

    def press(label):
        s["sheet"].js(
            "(() => { for (const b of document.querySelectorAll('#arcla-arc [data-press]')) b.removeAttribute('data-press');"
            " const b = [...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == "
            + json.dumps(label) + "); b.setAttribute('data-press', ''); })()")
        s["sheet"].click("#arcla-arc button[data-press]")

    def pick(name):
        s["sheet"].js(
            "(() => { for (const b of document.querySelectorAll('#arcla-arc [data-press]')) b.removeAttribute('data-press');"
            " const p = [...document.querySelectorAll('#arcla-arc .pick')].find(p => p.querySelector('.name').textContent == "
            + json.dumps(name) + "); p.querySelector('input').setAttribute('data-press', ''); })()")
        s["sheet"].click("#arcla-arc input[data-press]")

    def space(name):
        s["sidebar"].js(f"document.querySelector('.arcla-space-dot[title={json.dumps(name)}]').click()")
        return wait(state, lambda v: v["name"] == name, f"the space {name}")

    def open_folders():
        """Opens every closed folder of the space on screen, and says how its rows are then."""
        for _ in range(8):
            closed = s["sidebar"].js(
                "(() => { const f = [...document.querySelectorAll('#rows .row.folder:not([open])')][0];"
                " if (f) f.click(); return !!f; })()")
            if not closed:
                break
            time.sleep(0.3)
        return state()

    def imported():
        try:
            with open(os.path.join(s["profile"], "Default", "arcla-arc-import.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def menu_line():
        """Opens the sidebar's menu and says what its line for Arc is: (label, enabled). Closes it."""
        before_ = popups(s["browser"].pid)
        s["sidebar"].js("arcla.top.handler.showSidebarMenu(120, 600)")
        root, _ = new_popup(s["browser"].pid, before_, "the sidebar's menu")
        time.sleep(0.4)
        return root

    start()
    try:
        browser = s["browser"]

        step("1. A new Arcla offers to import from Arc, once")
        v = sheet_with("Moving from Arc?")
        assert v["logo"] and v["buttons"] == ["Not now", "Import from Arc\u2026*"], v
        assert len(v["paragraphs"]) == 2 and v["paragraphs"][1] == "Arc stays as it is. Nothing is changed or deleted there.", v
        assert state()["dots"] == ["Personal*"], state()
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "arc-offer.png"))

        step("2. Choose what comes over")
        press("Import from Arc\u2026")
        v = sheet_with("Import from Arc")
        want = [["\U0001F3E0 Personal", "6 pinned \u00B7 3 folders \u00B7 1 split", True, False],
                ["\U0001F4BC Work", "3 pinned \u00B7 1 split", True, False],
                ["Favourites", "3", True, False],
                ["Today's unpinned tabs", "2", False, False]]
        assert v["picks"] == want, v["picks"]
        assert v["sections"] == ["Spaces"] and v["buttons"] == ["Cancel", "Import*"], v
        assert v["swatches"][:2] == ["rgb(242, 115, 179)", "rgb(26, 89, 255)"], v["swatches"]
        # Nothing ticked: nothing to import.
        for name in ("\U0001F3E0 Personal", "\U0001F4BC Work", "Favourites"):
            pick(name)
        v = wait(sheet, lambda v: v["buttons"] == ["Cancel", "Import* (off)"], "Import off with nothing ticked")
        for name in ("\U0001F3E0 Personal", "\U0001F4BC Work", "Favourites", "Today's unpinned tabs"):
            pick(name)
        v = wait(sheet, lambda v: [p[2] for p in v["picks"]] == [True] * 4, "everything ticked")
        assert v["buttons"] == ["Cancel", "Import*"], v
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "arc-choose.png"))

        step("3. Import: what came over, and what stayed in Arc")
        del REQUESTS[:]
        press("Import")
        v = sheet_with("Arc is in Arcla", timeout=60)
        assert v["steps"] == [["ok", "2 spaces, 11 tabs, 3 folders, 2 split views, 3 favourites"]], v["steps"]
        assert v["buttons"] == ["Show my spaces*"], v
        assert v["notes"] == ["2 things only Arc can open (easels, notes, arc:// pages) stayed in Arc."], v["notes"]
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "arc-done.png"))

        step("4. Show my spaces: the first one, with Arc's name, icon, nearest colour and Appearance")
        press("Show my spaces")
        sheet_gone()
        v = wait(state, lambda v: v["name"] == "Personal" and v["dots"] == ["Personal*", "Work"], "Arc's two spaces")
        spaces = s["sidebar"].js("arcla.spaces.spaces.map(s => [s.name, s.icon, s.color, s.mode])")
        assert spaces == [["Personal", "\U0001F3E0", "rose", "auto"], ["Work", "\U0001F4BC", "ocean", "dark"]], spaces
        saved = imported()
        ids = dict(s["sidebar"].js("arcla.spaces.spaces.map(s => [s.name, s.id])"))
        assert saved.get("spaces") == {"s-personal": ids["Personal"], "s-work": ids["Work"]}, saved
        assert saved["date"] > 0 and "t-news" in saved["ids"] and set(saved["folders"]) == {
            "f-reading", "f-later", "f-empty"}, saved

        step("5. Pinned rows in Arc's order, folders closed, a split of three as two and a row, today's tabs")
        assert v["above"] == ["News", "folder:Reading", "folder:Reading \u203A Later", "split:Left+Right", "Third",
                              "folder:Empty"], v["above"]
        assert v["below"] == ["Today one", "Today two"], v["below"]
        assert v["favorites"] == ["Mail", "Calendar", "Music"], v["favorites"]
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "arc-personal.png"))
        v = open_folders()
        assert v["above"] == ["News", "folder:Reading+", "  My Paper", "folder:Reading \u203A Later+", "  Novel",
                              "split:Left+Right", "Third", "folder:Empty+"], v["above"]
        space("Work")
        v = wait(state, lambda v: v["mode"] == "dark", "Work is dark")
        assert v["above"] == ["Board", "split:Docs+Chat"] and v["below"] == [], v
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "arc-work.png"))

        step("6. Nothing was loaded before it was clicked")
        loaded = sorted(set(urllib.parse.unquote(r[3:]) for r in REQUESTS if r.startswith("/p/")))
        assert set(loaded) <= {"News", "Board"}, loaded
        space("Personal")

        step("7. The sidebar's menu has Import from Arc...")
        root = menu_line()
        # Up from nothing is the last line, Keyboard Shortcuts...; then Import Spaces..., Export Spaces...,
        # Import from Arc...
        for vk in (0x26, 0x26, 0x26, 0x26, 0x0D):
            user32.PostMessageW(root, 0x0100, vk, 0)
            time.sleep(0.25)
        v = wait(sheet, lambda v: v["shown"] and v["title"].startswith("Arc was imported"), "the second import's sheet")
        assert v["title"].startswith("Arc was imported on "), v
        assert v["bullets"] == ["+new spaces, and new pinned tabs, folders, splits and favourites in the spaces you have",
                                "-tabs you closed or moved in Arcla stay closed or moved"], v["bullets"]
        assert v["buttons"] == ["Cancel", "Choose what to import\u2026*"], v
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "arc-again.png"))
        press("Cancel")
        sheet_gone()

        step("8. After a restart: the same spaces, rows, folders, splits and favourites")
        was = {"Personal": state()}
        was["Work"] = space("Work")
        cdp.quit(s["proc"], browser, s["profile"], keep_profile=True)
        start(profile=s["profile"], extra=["--restore-last-session"])
        browser = s["browser"]
        for name in ("Work", "Personal"):
            now = space(name)
            for key in ("above", "below", "favorites", "dots"):
                assert now[key] == was[name][key], (name, key, now[key], was[name][key])
        time.sleep(1)
        assert no_sheet(), "no offer a second time"

        step("9. A second import brings only what is new; what was closed here stays closed")
        s["sidebar"].js("[...document.querySelectorAll('#rows .row.tab')].find("
                        "e => e.querySelector('.title').textContent == 'News').querySelector('.close').click()")
        wait(state, lambda v: "News" not in v["above"], "News closed")
        write_arc(arc, site, other, [arc_tab("t-new", "New one", f"{site}/p/New one", "p-pinned")])
        s["sidebar"].js("arcla.top.handler.importFromArc()")
        wait(sheet, lambda v: v["shown"] and v["title"].startswith("Arc was imported"), "the second import's sheet")
        press("Choose what to import\u2026")
        v = sheet_with("Import from Arc")
        picks = {p[0]: p[1:] for p in v["picks"]}
        assert picks["\U0001F3E0 Personal"] == ["1 pinned new", True, False], picks
        assert picks["\U0001F4BC Work"] == ["0 pinned new", True, False], picks
        assert picks["Favourites"] == ["0", False, True], picks
        press("Import")
        v = sheet_with("Arc is in Arcla", timeout=60)
        assert v["steps"] == [["ok", "0 spaces, 1 tab"]], v["steps"]
        press("Show my spaces")
        sheet_gone()
        v = wait(state, lambda v: v["name"] == "Personal", "Personal on screen")
        assert v["above"] == ["folder:Reading+", "  My Paper", "folder:Reading \u203A Later+", "  Novel",
                              "split:Left+Right", "Third", "folder:Empty+", "New one"], v["above"]
        assert v["below"] == ["Today one", "Today two"] and v["dots"] == ["Personal*", "Work"], v
        assert v["favorites"] == ["Mail", "Calendar", "Music"], v["favorites"]

        step("10. A sidebar file Arcla cannot read")
        with open(os.path.join(arc, "StorableSidebar.json"), "w") as f:
            json.dump({"sidebar": {"containers": "?"}}, f)
        s["sidebar"].js("arcla.top.handler.importFromArc()")
        v = sheet_with("Nothing to import")
        assert v["buttons"] == ["Close*"], v
        press("Close")
        sheet_gone()

        step("11. Arc's folder is unchanged")
        with open(os.path.join(arc, "StorableSidebar.json")) as f:
            assert json.load(f) == {"sidebar": {"containers": "?"}}, "the sidebar file changed"
        after = files(os.path.join(arc, "User Data"))
        assert after == {k[len("User Data") + 1:]: v for k, v in before.items() if k.startswith("User Data")}, after
        cdp.quit(s["proc"], browser, s["profile"])

        step("12. No Arc: no offer, the menu's line is greyed, and asking says so")
        start(folder=os.path.join(arc, "missing"))
        browser = s["browser"]
        time.sleep(1.5)
        assert no_sheet(), "an offer without Arc"
        root = menu_line()
        # The greyed line is passed over: the fourth line up is "Links from other apps", a submenu, and
        # Enter opens it rather than a sheet.
        for vk in (0x26, 0x26, 0x26, 0x26, 0x0D):
            user32.PostMessageW(root, 0x0100, vk, 0)
            time.sleep(0.25)
        time.sleep(0.5)
        assert no_sheet(), "the greyed line did something"
        for _ in range(3):
            user32.PostMessageW(root, 0x0100, 0x1B, 0)
            time.sleep(0.2)
        s["sidebar"].js("arcla.top.handler.importFromArc()")
        v = sheet_with("Arc was not found")
        assert v["buttons"] == ["Close*"], v
        press("Close")
        sheet_gone()
        print("ok", flush=True)
    finally:
        try:
            cdp.quit(s["proc"], s["browser"], s["profile"])
        except Exception:
            pass
        server.shutdown()
        shutil.rmtree(arc, ignore_errors=True)


if __name__ == "__main__":
    main()
