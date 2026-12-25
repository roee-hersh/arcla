"""Import from Arc in the Chromium build (docs/firefox-design.md, "Import from Arc"), on a made-up
Arc folder.

    py -3 arc.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

The Arc folder is written here: StorableSidebar.json as Arc writes it (flat key/value lists, a
Little Arc window first, two profiles) and Chromium's Local State. The browser is pointed at it with
--arcla-arc-folder. Pages come from a server on 127.0.0.1 started here.

It checks: a new Arcla offers the import once; the chooser lists Arc's spaces with their counts,
Favourites and Today's unpinned tabs (off); the import makes the spaces with their names, icons,
nearest colours and Appearance, each space in its Arc profile's Profile (Arc's first profile is Default, the
other a Profile of its name), pinned rows in Arc's order, folders closed (one inside another kept
inside it, as in Arc; an empty one kept), a split of three as a split of three (up to four, as in Arc), today's tabs below the line and
the favourites once in each Profile, in its spaces; the new Arcla's empty space goes; nothing is loaded before it is clicked;
what cannot come over is counted; Show my spaces goes to the first; the menu's line; the same after
a restart; a second import brings only what is new and leaves what was closed here closed; a
sidebar file that cannot be read; no Arc: the menu's line is greyed; Arc's folder is unchanged.

Arc's browser data is made up here too, as Chromium keeps it: History, Favicons, Login Data, Web
Data (words typed into forms) and Network/Cookies (in write-ahead-log mode with a row still in the log), passwords and cookies
encrypted with a key that Windows protects for this account. It checks: history pages of both Arc
profiles, the form entries, the password (read back from Arcla's own store), the cookies (not the expired one, not the
partitioned one), Arc's icons on rows that have not loaded (a page's own, or its site's; none where Arc has none); with Arc holding its cookie file the
step says so and the rest is done; importing again lists everything and brings what a space does not have
(tabs closed here too), nothing twice; with a sidebar that cannot
be read the rest can still be imported.
Screenshots: the offer, the chooser, the result, the spaces.
"""
import argparse
import ctypes
import hashlib
import http.server
import json
import os
import shutil
import sqlite3
import struct
import sys
import tempfile
import threading
import time
import urllib.parse
import zlib
import base64
try:
    import msvcrt
except ImportError:  # not Windows
    msvcrt = None
from ctypes import wintypes

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
from menus import popups, new_popup  # noqa: E402

user32 = cdp.user32()
REQUESTS = []
THIRD = []  # a third site, which Arc has no icon for


# What a Mac's Arcla leaves out (docs/chromium-mac.md): Arc's passwords and cookies. The rows and the
# result lines for them are on Windows only.
LEFT_OUT = ("Saved passwords", "Stay signed in to sites (cookies)")


FORM_FILL = "Form fill: what you typed into forms, saved addresses"


def here(rows):
    """Rows of the chooser, or lines of the result, as this computer's Arcla has them."""
    if not cdp.MAC:
        return rows
    return [r for r in rows if r[0] not in LEFT_OUT and "password" not in r[1] and "ookie" not in r[1]]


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
    mode: document.documentElement.getAttribute('arcla-mode'),
    icons: [...document.querySelectorAll('#rows .row.tab, #favs:not([hidden]) .fav')].filter(e => {
      const i = e.querySelector('img.icon');
      return i && !i.hidden && (i.getAttribute('src') || '').startsWith('data:image/');
    }).map(e => e.title || title(e)),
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
    stepNotes: [...c.querySelectorAll('.st .nt, .st + .nt, .stn')].map(e => e.textContent),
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
    Favourites: two in Default, one in Profile 1 and Default's Mail again in Profile 1 (a tile in each)."""
    tab = lambda i, title, parent, custom=None: arc_tab(i, title, f"{site}/p/{title}", parent, custom)  # noqa: E731
    items = [
        container("p-pinned", ["t-news", "f-reading", "v-three", "f-empty", "f-prs", "t-arc", "e-easel",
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
        # Arc's live GitHub folder (its pull requests), with a row of one.
        {"id": "f-prs", "parentID": "p-pinned", "childrenIds": ["t-pr"], "title": "Pull Requests",
         "data": {"list": {"customInfo": {"iconType": {"icon": "github"}},
                           "automaticLiveFolderData": {"hiddenItems": [], "dataSource": {"github": {}}}}}},
        arc_tab("t-pr", "Fix the build", f"{other}/acme/api/pull/7", "f-prs"),
        container("w-unpinned", []),
        container("fav-default", ["t-mail", "t-cal"], {"topApps": {"_0": {"default": True}}}),
        tab("t-mail", "Mail", "fav-default"),
        arc_tab("t-cal", "Calendar", f"{THIRD[0]}/p/Calendar", "fav-default"),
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
    """Arc's sidebar file."""
    with open(os.path.join(root, "StorableSidebar.json"), "w", encoding="utf-8") as f:
        json.dump(sidebar_file(site, other, extra_personal), f, ensure_ascii=False)


class BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi(data, protect):
    """Data protected for this Windows account, or read back."""
    if not hasattr(ctypes, "windll"):
        # Not Windows: Arcla does not bring passwords or cookies over there (docs/chromium-mac.md), and
        # nothing reads this key.
        return data
    buf = ctypes.create_string_buffer(data, len(data))
    out = BLOB()
    call = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not call(ctypes.byref(BLOB(len(data), buf)), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def seal(key, plain):
    """As Chromium encrypts a value: "v10", a 12-byte nonce, AES-256-GCM."""
    nonce = os.urandom(12)
    return b"v10" + nonce + AESGCM(key).encrypt(nonce, plain, None)


def unseal(key, blob):
    assert blob[:3] == b"v10", blob[:3]
    return AESGCM(key).decrypt(blob[3:15], blob[15:], None)


def local_state_key(user_data):
    with open(os.path.join(user_data, "Local State"), encoding="utf-8") as f:
        wrapped = base64.b64decode(json.load(f)["os_crypt"]["encrypted_key"])
    assert wrapped[:5] == b"DPAPI", wrapped[:5]
    return dpapi(wrapped[5:], protect=False)


def png(r, g, b):
    """A 16 x 16 PNG of one colour."""
    chunk = lambda kind, data: (struct.pack(">I", len(data)) + kind + data  # noqa: E731
                                + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
    rows = b"".join(b"\x00" + bytes([r, g, b]) * 16 for _ in range(16))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def favicons(path, pages):
    """Arc's Favicons database: {page address: png}."""
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE favicons(id INTEGER PRIMARY KEY, url TEXT, icon_type INTEGER);
        CREATE TABLE favicon_bitmaps(id INTEGER PRIMARY KEY, icon_id INTEGER, last_updated INTEGER,
                                     image_data BLOB, width INTEGER, height INTEGER);
        CREATE TABLE icon_mapping(id INTEGER PRIMARY KEY, page_url TEXT, icon_id INTEGER);""")
    for i, (page, data) in enumerate(pages.items(), 1):
        db.execute("INSERT INTO favicons VALUES (?, ?, 1)", (i, page + "-icon.png"))
        db.execute("INSERT INTO favicon_bitmaps VALUES (?, ?, 0, ?, 16, 16)", (i, i, data))
        db.execute("INSERT INTO icon_mapping VALUES (?, ?, ?)", (i, page, i))
    db.commit()
    db.close()


NOW_CHROME = int((time.time() + 11644473600) * 1000000)  # microseconds since 1601
KEEP = []  # databases held open, as a running Arc holds them


def write_data(root, site, other):
    """Arc's browser data: two Chromium profiles and the key their secrets are encrypted with."""
    data = os.path.join(root, "User Data")
    os.makedirs(os.path.join(data, "Default", "Network"), exist_ok=True)
    os.makedirs(os.path.join(data, "Profile 1"), exist_ok=True)
    key = os.urandom(32)
    state = {"profile": {"info_cache": {"Default": {"name": "Me"}, "Profile 1": {"name": "Work"},
                                        "__ARC_SYSTEM_PROFILE": {}}},
             "os_crypt": {"encrypted_key": base64.b64encode(b"DPAPI" + dpapi(key, protect=True)).decode()}}
    with open(os.path.join(data, "Local State"), "w") as f:
        json.dump(state, f)

    for profile, pages in (("Default", [("visited-1", "Visited one"), ("visited-2", "Visited two")]),
                           ("Profile 1", [("work-visit", "Work visit")])):
        db = sqlite3.connect(os.path.join(data, profile, "History"))
        db.executescript("""CREATE TABLE urls(id INTEGER PRIMARY KEY, url TEXT, title TEXT, visit_count INTEGER,
                typed_count INTEGER, last_visit_time INTEGER, hidden INTEGER DEFAULT 0);
            CREATE TABLE visits(id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER, from_visit INTEGER,
                transition INTEGER);""")
        for i, (path, title) in enumerate(pages, 1):
            db.execute("INSERT INTO urls VALUES (?, ?, ?, ?, 0, ?, 0)",
                       (i, f"{site}/h/{path}", title, i + 1, NOW_CHROME - i * 1000000))
            db.execute("INSERT INTO visits VALUES (?, ?, ?, 0, 1)", (i, i, NOW_CHROME - i * 1000000))
        # One of Arc's own pages: left.
        db.execute("INSERT INTO urls VALUES (9, 'arc://settings', 'Settings', 1, 0, ?, 0)", (NOW_CHROME,))
        db.commit()
        db.close()

    # Icons: Mail's own page; for Work, another page of Board's site.
    favicons(os.path.join(data, "Default", "Favicons"), {f"{site}/p/Mail": png(200, 40, 40)})
    favicons(os.path.join(data, "Profile 1", "Favicons"), {f"{other}/elsewhere": png(40, 40, 200)})

    db = sqlite3.connect(os.path.join(data, "Default", "Login Data"))
    db.execute("""CREATE TABLE logins(origin_url TEXT, action_url TEXT, username_element TEXT, username_value TEXT,
                  password_element TEXT, password_value BLOB, signon_realm TEXT, scheme INTEGER, date_created INTEGER,
                  times_used INTEGER, blacklisted_by_user INTEGER)""")
    db.execute("INSERT INTO logins VALUES (?, ?, 'user', 'me@example.com', 'pass', ?, ?, 0, ?, 3, 0)",
               ("https://login.example.com/", "https://login.example.com/go", seal(key, b"arc-secret-1"),
                "https://login.example.com/", NOW_CHROME))
    db.commit()
    db.close()

    # Words typed into forms (Web Data): what fills an email field again.
    db = sqlite3.connect(os.path.join(data, "Default", "Web Data"))
    db.executescript("""
        CREATE TABLE autofill (name VARCHAR, value VARCHAR, value_lower VARCHAR, date_created INTEGER DEFAULT 0,
            date_last_used INTEGER DEFAULT 0, count INTEGER DEFAULT 1, PRIMARY KEY (name, value));
        CREATE TABLE addresses (guid VARCHAR PRIMARY KEY, record_type INTEGER, use_count INTEGER NOT NULL DEFAULT 0,
            use_date INTEGER NOT NULL DEFAULT 0, date_modified INTEGER NOT NULL DEFAULT 0, language_code VARCHAR,
            label VARCHAR, initial_creator_id INTEGER DEFAULT 0, last_modifier_id INTEGER DEFAULT 0);
        CREATE TABLE address_type_tokens (guid VARCHAR, type INTEGER, value VARCHAR, verification_status INTEGER
            DEFAULT 0, observations BLOB, PRIMARY KEY (guid, type));""")
    now = int(time.time())
    for name, value in (("email", "me@example.com"), ("username", "arc-user")):
        db.execute("INSERT INTO autofill VALUES (?, ?, ?, ?, ?, 3)", (name, value, value.lower(), now - 9000, now - 60))
    db.commit()
    db.close()

    # As a running Arc leaves it: in write-ahead-log mode, the last row still in the log (the
    # connection stays open and never folds it into the file).
    db = sqlite3.connect(os.path.join(data, "Default", "Network", "Cookies"))
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA wal_autocheckpoint=0")
    db.executescript("""CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT); INSERT INTO meta VALUES ('version', '24');
        CREATE TABLE cookies(creation_utc INTEGER, host_key TEXT, top_frame_site_key TEXT, name TEXT, value TEXT,
        encrypted_value BLOB, path TEXT, expires_utc INTEGER, is_secure INTEGER, is_httponly INTEGER,
        last_access_utc INTEGER, has_expires INTEGER, is_persistent INTEGER, priority INTEGER, samesite INTEGER,
        source_scheme INTEGER, source_port INTEGER, last_update_utc INTEGER);""")
    year = NOW_CHROME + 365 * 24 * 3600 * 1000000
    cookies = [  # host, name, value, expires, persistent, top frame
        (".example.com", "session_id", "abc123", year, 1, ""),
        ("shop.example.com", "cart", "3-items", 0, 0, ""),
        (".example.com", "old", "gone", NOW_CHROME - 1000000, 1, ""),  # expired: left
        (".embed.example", "third", "party", year, 1, "https://top.example"),  # partitioned: left
        (".example.com", "late", "in-the-log", year, 1, ""),
    ]
    for host, name, value, expires, persistent, top in cookies:
        blob = seal(key, hashlib.sha256(host.encode()).digest() + value.encode())
        db.execute("INSERT INTO cookies VALUES (?, ?, ?, ?, '', ?, '/', ?, 1, 1, ?, 1, ?, 1, 1, 2, 443, ?)",
                   (NOW_CHROME, host, top, name, blob, expires, NOW_CHROME, persistent, NOW_CHROME))
        db.commit()
    KEEP.append(db)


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
    server3 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server3.serve_forever, daemon=True).start()
    THIRD.append(f"http://127.0.0.1:{server3.server_address[1]}")
    arc = tempfile.mkdtemp(prefix="arcla-arc-data-")
    write_arc(arc, site, other)
    write_data(arc, site, other)
    before = files(arc)

    s = {}

    def start(profile=None, extra=(), folder=arc):
        proc, browser, profile = cdp.launch(
            args.binary, args=[f"--arcla-arc-folder={folder}", f"--arcla-github-base={other}", *extra],
            profile=profile)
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
        # (The sheet may still be drawing its buttons.)
        s["sheet"].wait("[...document.querySelectorAll('#arcla-arc button')].some(b => b.textContent == "
                       + json.dumps(label) + ")", what=f"the button {label}")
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

    def settled():
        """The sidebar once it stands still: a space's rows are drawn a moment after its name."""
        v = state()
        for _ in range(40):
            time.sleep(0.15)
            again = state()
            if again == v:
                break
            v = again
        return v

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
        want = here([["\U0001F3E0 Personal", "7 pinned \u00B7 4 folders \u00B7 1 split", True, False],
                ["\U0001F4BC Work", "3 pinned \u00B7 1 split", True, False],
                ["Favourites", "4", True, False],
                ["Today's unpinned tabs", "2", False, False],
                ["History", "", True, False],
                [FORM_FILL, "", True, False],
                ["Saved passwords", "", True, False],
                ["Stay signed in to sites (cookies)", "", True, False]])
        assert v["picks"] == want, v["picks"]
        assert v["sections"] == ["Spaces", "From Arc's browser data"], v["sections"]
        assert v["buttons"] == ["Cancel", "Import*"], v
        assert v["swatches"][:2] == ["rgb(242, 115, 179)", "rgb(26, 89, 255)"], v["swatches"]
        # Nothing ticked: nothing to import.
        data = ("History", FORM_FILL) if cdp.MAC else ("History", FORM_FILL, "Saved passwords",
                                                    "Stay signed in to sites (cookies)")
        for name in ("\U0001F3E0 Personal", "\U0001F4BC Work", "Favourites", *data):
            pick(name)
        v = wait(sheet, lambda v: v["buttons"] == ["Cancel", "Import* (off)"], "Import off with nothing ticked")
        for name in ("\U0001F3E0 Personal", "\U0001F4BC Work", "Favourites", "Today's unpinned tabs", *data):
            pick(name)
        v = wait(sheet, lambda v: [p[2] for p in v["picks"]] == [True] * len(want), "everything ticked")
        assert v["buttons"] == ["Cancel", "Import*"], v
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "arc-choose.png"))

        step("3. Import: what came over, and what stayed in Arc")
        del REQUESTS[:]
        press("Import")
        v = sheet_with("Arc is in Arcla", timeout=60)
        assert v["steps"] == here([["ok", "2 spaces, 12 tabs, 4 folders, 2 split views, 4 favourites"],
                                   ["ok", "3 history pages"], ["ok", "2 form entries, 0 addresses"],
                                   ["ok", "1 password"], ["ok", "3 cookies"]]), v["steps"]
        assert v["buttons"] == ["Show my spaces*"], v
        got = s["sidebar"].send("Network.getAllCookies")["cookies"]
        got = sorted((c["domain"], c["name"], c["value"], c["session"], c["secure"], c["httpOnly"]) for c in got)
        assert got == ([] if cdp.MAC else [(".example.com", "late", "in-the-log", False, True, True),
                                           (".example.com", "session_id", "abc123", False, True, True),
                                           ("shop.example.com", "cart", "3-items", True, True, True)]), got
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
        # Each in its Arc profile's Profile: Personal in Default, Work in a Profile named as Arc names Profile 1.
        logins = dict(s["sidebar"].js("arcla.spaces.spaces.map(s => [s.name, s.logins])"))
        profiles = s["sidebar"].js("arcla.spaces.profiles.map(p => [p.id, p.name, p.spaces])")
        assert logins["Personal"] == "" and logins["Work"] != "", logins
        assert profiles == [["", "Default", 1], [logins["Work"], "Work", 1]], profiles
        assert saved["date"] > 0 and "t-news" in saved["ids"] and set(saved["folders"]) == {
            "f-reading", "f-later", "f-empty", "f-prs"}, saved

        step("5. Pinned rows in Arc's order, folders closed, a split of three kept whole, today's tabs")
        # Arc's live GitHub folder is Arcla's GitHub folder. Its tab's pull request is not in the list
        # (this site answers with none): the tab stays, under the folder.
        v = wait(state, lambda v: v["above"] == ["News", "folder:Reading", "split:Left+Right+Third", "folder:Empty",
                                                 "folder:Pull Requests", "Fix the build"], "the GitHub folder")
        gh = s["sidebar"].js("Object.values(arcla.github.marks_.folders).map(k => arcla.github.state[k]?.kind)")
        assert gh == ["pulls"], gh
        assert v["below"] == ["Today one", "Today two"], v["below"]
        # Personal has Default's favourites; Profile 1's are in Work.
        assert v["favorites"] == ["Mail", "Calendar"], v["favorites"]
        # Arc's icons on tabs that have not loaded: Mail's own, the same for the other pages of its site;
        # none for Calendar, whose site Arc has no icon for.
        want = {"Mail", "Left", "Right", "Third", "Today one", "Today two"}
        v = wait(state, lambda v: want <= set(v["icons"]), "Arc's icons")
        assert "Calendar" not in v["icons"], v["icons"]
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "arc-personal.png"))
        v = open_folders()
        # Later is inside Reading, as in Arc.
        assert v["above"] == ["News", "folder:Reading+", "  My Paper", "  folder:Later+", "    Novel",
                              "split:Left+Right+Third", "folder:Empty+", "folder:Pull Requests+",
                              "Fix the build"], v["above"]
        space("Work")
        v = wait(state, lambda v: v["mode"] == "dark", "Work is dark")
        assert v["above"] == ["Board", "split:Docs+Chat"] and v["below"] == [], v
        assert v["favorites"] == ["Music", "Mail"], v["favorites"]
        # Board has the icon Arc's other profile had for another page of its site.
        v = wait(state, lambda v: {"Board", "Docs", "Chat"} <= set(v["icons"]), "Board's icon from Arc")
        assert "Calendar" not in v["icons"], v["icons"]
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "arc-work.png"))

        step("6. Nothing was loaded before it was clicked")
        loaded = sorted(set(urllib.parse.unquote(r[3:]) for r in REQUESTS if r.startswith("/p/")))
        assert set(loaded) <= {"News", "Board"}, loaded
        space("Personal")

        step("7. The sidebar's menu has Import from Arc...")
        root = menu_line()
        # Up from nothing is the last line, Keyboard Shortcuts...; then Block Ads and Trackers, Profiles...,
        # Import Spaces..., Export Spaces..., Import from Chrome..., Import from Arc...
        for vk in (0x26, 0x26, 0x26, 0x26, 0x26, 0x26, 0x26, 0x0D):
            user32.PostMessageW(root, 0x0100, vk, 0)
            time.sleep(0.25)
        # Straight to the chooser, with everything in Arc: the spaces already here are imported into.
        v = sheet_with("Import from Arc")
        picks = {p[0]: p[1:] for p in v["picks"]}
        assert picks["\U0001F3E0 Personal"] == ["7 pinned \u00B7 4 folders \u00B7 1 split \u00B7 into the one here",
                                                 True, False], picks
        assert picks["Favourites"] == ["4", True, False], picks
        assert picks["History"] == ["", True, False], picks
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "arc-again.png"))
        press("Cancel")
        sheet_gone()

        step("8. After a restart: the same spaces, rows, folders, splits and favourites")
        was = {"Personal": settled()}
        space("Work")
        was["Work"] = settled()
        cdp.quit(s["proc"], browser, s["profile"], keep_profile=True)
        # Arcla's own files, now that it is closed: Arc's history and password are in them.
        db = sqlite3.connect(os.path.join(s["profile"], "Default", "History"))
        pages = sorted(db.execute("SELECT url, title, visit_count FROM urls WHERE url LIKE '%/h/%'").fetchall())
        strange = db.execute("SELECT count(*) FROM urls WHERE url LIKE 'arc:%'").fetchone()[0]
        db.close()
        assert pages == [(f"{site}/h/visited-1", "Visited one", 2), (f"{site}/h/visited-2", "Visited two", 3),
                         (f"{site}/h/work-visit", "Work visit", 2)], pages
        assert strange == 0, "one of Arc's own pages is in history"
        db = sqlite3.connect(os.path.join(s["profile"], "Default", "Web Data"))
        typed = sorted(db.execute("SELECT name, value FROM autofill").fetchall())
        db.close()
        assert typed == [("email", "me@example.com"), ("username", "arc-user")], typed
        db = sqlite3.connect(os.path.join(s["profile"], "Default", "Login Data"))
        logins = db.execute("SELECT origin_url, username_value, password_value FROM logins").fetchall()
        db.close()
        if cdp.MAC:
            assert logins == [], "a password came over on a Mac"
        else:
            mine = local_state_key(s["profile"])
            logins = [(o, u, unseal(mine, p).decode()) for o, u, p in logins]
            assert logins == [("https://login.example.com/", "me@example.com", "arc-secret-1")], [
                (o, u, len(p)) for o, u, p in logins]
        asked = len(REQUESTS)
        start(profile=s["profile"], extra=["--restore-last-session"])
        browser = s["browser"]
        for name in ("Work", "Personal"):
            space(name)
            now = settled()
            for key in ("above", "below", "favorites", "dots"):
                assert now[key] == was[name][key], (name, key, now[key], was[name][key])
        time.sleep(1)
        assert no_sheet(), "no offer a second time"
        # Tabs brought back by a restart wait unloaded too: only the ones that were on screen loaded.
        time.sleep(5)
        loaded = sorted(set(urllib.parse.unquote(r[3:]) for r in REQUESTS[asked:] if r.startswith("/p/")))
        assert set(loaded) <= {"News", "Board"}, loaded

        step("9. Importing again brings what the space does not have, closed tabs too; nothing twice")
        s["sidebar"].js("[...document.querySelectorAll('#rows .row.tab')].find("
                        "e => e.querySelector('.title').textContent == 'News').querySelector('.close').click()")
        wait(state, lambda v: "News" not in v["above"], "News closed")
        write_arc(arc, site, other, [arc_tab("t-new", "New one", f"{site}/p/New one", "p-pinned")])
        s["sidebar"].js("arcla.top.handler.importFromArc()")
        v = sheet_with("Import from Arc")
        picks = {p[0]: p[1:] for p in v["picks"]}
        assert picks["\U0001F3E0 Personal"] == ["8 pinned \u00B7 4 folders \u00B7 1 split \u00B7 into the one here",
                                                 True, False], picks
        assert picks["\U0001F4BC Work"] == ["3 pinned \u00B7 1 split \u00B7 into the one here", True, False], picks
        assert picks["Favourites"] == ["4", True, False], picks
        assert picks["History"] == ["", True, False], picks
        pick("History")  # (Its visits are counted already.)
        if cdp.MAC:
            press("Import")
            v = sheet_with("Arc is in Arcla", timeout=60)
            assert v["steps"] == [["ok", "0 spaces, 2 tabs"], ["ok", "2 form entries, 0 addresses"]], v["steps"]
        else:
            assert picks["Saved passwords"] == ["", True, False], picks
            # Arc is running and holds its cookies.
            held = os.open(os.path.join(arc, "User Data", "Default", "Network", "Cookies"), os.O_RDWR | os.O_BINARY)
            msvcrt.locking(held, msvcrt.LK_NBLCK, 4096)
            try:
                press("Import")
                v = sheet_with("Arc is in Arcla", timeout=60)
            finally:
                os.lseek(held, 0, os.SEEK_SET)
                msvcrt.locking(held, msvcrt.LK_UNLCK, 4096)
                os.close(held)
            assert v["steps"] == [["ok", "0 spaces, 2 tabs"], ["ok", "2 form entries, 0 addresses"], ["ok", "0 passwords"],
                                  ["warn", "Cookies: Arc is still open"]], v["steps"]
            assert any("Quit Arc and choose Import from Arc" in n for n in v["notes"]), v
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "arc-busy.png"))
        press("Show my spaces")
        sheet_gone()
        v = wait(state, lambda v: v["name"] == "Personal", "Personal on screen")
        assert v["above"] == ["folder:Reading+", "  My Paper", "  folder:Later+", "    Novel",
                              "split:Left+Right+Third", "folder:Empty+", "folder:Pull Requests+",
                              "Fix the build", "News", "New one"], v["above"]
        assert v["below"] == ["Today one", "Today two"] and v["dots"] == ["Personal*", "Work"], v
        assert v["favorites"] == ["Mail", "Calendar"], v["favorites"]
        # (Work's Profile is the one made the first time, found by its name.)
        assert len(s["sidebar"].js("arcla.spaces.profiles")) == 2, s["sidebar"].js("arcla.spaces.profiles")

        step("10. A sidebar file Arcla cannot read")
        with open(os.path.join(arc, "StorableSidebar.json"), "w") as f:
            json.dump({"sidebar": {"containers": "?"}}, f)
        s["sidebar"].js("arcla.top.handler.importFromArc()")
        v = sheet_with("Arc's sidebar could not be read")
        assert v["buttons"] == ["Cancel", "Import the rest*"], v
        press("Import the rest")
        v = sheet_with("Import from Arc")
        assert v["picks"] == here([["History", "", True, False], [FORM_FILL, "", True, False],
                                   ["Saved passwords", "", True, False],
                                   ["Stay signed in to sites (cookies)", "", True, False]]), v["picks"]
        pick("History")
        press("Import")
        v = sheet_with("Arc is in Arcla", timeout=60)
        assert v["steps"] == here([["ok", "2 form entries, 0 addresses"], ["ok", "0 passwords"],
                                   ["ok", "0 cookies"]]), v["steps"]
        assert v["buttons"] == ["Close*"] and v["notes"] == [], v
        press("Close")
        sheet_gone()
        if not cdp.MAC:
            assert len(s["sidebar"].send("Network.getAllCookies")["cookies"]) == 3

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
        # The greyed line is passed over: the seventh line up (after Import from Chrome...) is "Links from
        # other apps", a submenu, and Enter opens it rather than a sheet.
        for vk in (0x26, 0x26, 0x26, 0x26, 0x26, 0x26, 0x26, 0x0D):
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
        server3.shutdown()
        while KEEP:
            KEEP.pop().close()
        shutil.rmtree(arc, ignore_errors=True)


if __name__ == "__main__":
    main()
