#!/usr/bin/env python3
"""Import from Arc (docs/firefox/20-arc-import.png), on a made-up Arc folder: the offer on a new Arcla, choosing,
importing, what the sidebar looks like after, a second import and a sidebar file that cannot be read.

  arc.py BINARY [--inject] [--out DIR]

The Arc folder is written here: StorableSidebar.json as Arc writes it (flat key/value lists, a Little Arc window
first, two profiles), and Chromium's Local State, History, Login Data and Cookies. On Windows the passwords and
cookies are encrypted as Chromium does it (a DPAPI-protected key, AES-GCM); elsewhere cookies are left
unencrypted, which Chromium also reads, and passwords are not imported (Firefox imports them only on Windows and
macOS). Every address is on localhost port 9, where nothing answers: no request reaches a real site.
"""
import argparse
import base64
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

WINDOWS = sys.platform == "win32"
U = "http://localhost:9/"
NOW_CHROME = (int(time.time()) + 11644473600) * 1000000  # Chromium time: microseconds since 1601


def tab(i, title, path, parent, custom=None):
    return {"id": i, "parentID": parent, "childrenIds": [], "title": custom,
            "data": {"tab": {"savedURL": U + path, "savedTitle": title}}}


def container(i, children, kind=None):
    return {"id": i, "childrenIds": children, "data": {"itemContainer": {"containerType": kind or {"spaceItems": {"_0": "x"}}}}}


def sidebar(extra_personal=()):
    """Two spaces. Personal (Default profile, an emoji, a pink colour): a pinned tab, a folder Reading (its tab
    with a name of its own) with a folder Later inside it, a split of three tabs, an empty folder, an arc:// page and an easel
    (both left), and two unpinned tabs. Work (Profile 1, Arc's briefcase icon, a blue dark theme, the older
    newContainerIDs form): a tab and a split of two. Favourites: two in Default, one in Profile 1 and the same
    address again in Profile 1 (one tile)."""
    items = [
        container("p-pinned", ["t-news", "f-reading", "v-three", "f-empty", "t-arc", "e-easel", *[e["id"] for e in extra_personal]]),
        tab("t-news", "News", "news", "p-pinned"),
        {"id": "f-reading", "parentID": "p-pinned", "childrenIds": ["t-paper", "f-later"], "title": "Reading", "data": {"list": {}}},
        tab("t-paper", "Paper page", "paper", "f-reading", custom="My Paper"),
        {"id": "f-later", "parentID": "f-reading", "childrenIds": ["t-novel"], "title": "Later", "data": {"list": {}}},
        tab("t-novel", "Novel", "novel", "f-later"),
        {"id": "v-three", "parentID": "p-pinned", "childrenIds": ["t-left", "t-right", "t-third"],
         "data": {"splitView": {"layoutOrientation": "horizontal", "itemWidthFactors": [1, 1, 1]}}},
        tab("t-left", "Left", "left", "v-three"),
        tab("t-right", "Right", "right", "v-three"),
        tab("t-third", "Third", "third", "v-three"),
        {"id": "f-empty", "parentID": "p-pinned", "childrenIds": [], "title": "Empty", "data": {"list": {}}},
        {"id": "t-arc", "parentID": "p-pinned", "childrenIds": [], "data": {"tab": {"savedURL": "arc://settings", "savedTitle": "Settings"}}},
        {"id": "e-easel", "parentID": "p-pinned", "childrenIds": [], "title": "Board", "data": {"easel": {}}},
        *extra_personal,
        container("p-unpinned", ["t-today1", "t-today2"]),
        tab("t-today1", "Today one", "today1", "p-unpinned"),
        tab("t-today2", "Today two", "today2", "p-unpinned"),
        container("w-pinned", ["t-board", "v-two"]),
        {**tab("t-board", "Board", "", "w-pinned"), "data": {"tab": {"savedURL": "http://127.0.0.1:9/board", "savedTitle": "Board"}}},
        {"id": "v-two", "parentID": "w-pinned", "childrenIds": ["t-docs", "t-chat"], "data": {"splitView": {}}},
        tab("t-docs", "Docs", "docs", "v-two"),
        tab("t-chat", "Chat", "chat", "v-two"),
        container("w-unpinned", []),
        container("fav-default", ["t-mail", "t-cal"], {"topApps": {"_0": {"default": True}}}),
        tab("t-mail", "Mail", "mail", "fav-default"),
        tab("t-cal", "Calendar", "calendar", "fav-default"),
        container("fav-p1", ["t-music", "t-mail2"], {"topApps": {"_0": {"custom": {"_0": {"directoryBasename": "Profile 1"}}}}}),
        tab("t-music", "Music", "music", "fav-p1"),
        tab("t-mail2", "Mail", "mail", "fav-p1"),
    ]
    colour = lambda r, g, b: {"red": r, "green": g, "blue": b, "alpha": 1, "colorSpace": "extendedSRGB"}
    spaces = [
        {"id": "s-personal", "title": "Personal", "profile": {"default": True},
         "containerIDs": ["pinned", "p-pinned", "unpinned", "p-unpinned"],
         "customInfo": {"iconType": {"emoji_v2": "🏠"}, "windowTheme": {"background": {"single": {"_0": {
             "contentOverBackgroundAppearance": "light",
             "style": {"color": {"_0": {"blendedSingleColor": {"_0": {"color": colour(0.95, 0.45, 0.7)}}}}}}}}}}},
        {"id": "s-work", "title": "Work", "profile": {"custom": {"_0": {"directoryBasename": "Profile 1", "machineID": "m"}}},
         "newContainerIDs": [{"pinned": {}}, "w-pinned", {"unpinned": {"_0": {"shared": {}}}}, "w-unpinned"],
         "customInfo": {"iconType": {"icon": "briefcase"}, "windowTheme": {"background": {"single": {"_0": {
             "contentOverBackgroundAppearance": "dark",
             "style": {"color": {"_0": {"blendedSingleColor": {"_0": {"color": colour(0.1, 0.35, 1.05)}}}}}}}}}}},
    ]
    flat = lambda pairs: [x for kv in pairs for x in kv]
    little = {"spaces": [], "items": [], "topAppsContainerIDs": []}
    main = {"spaces": flat((s["id"], s) for s in spaces), "items": flat((i["id"], i) for i in items),
            "topAppsContainerIDs": [{"default": True}, "fav-default", {"custom": {"_0": {"directoryBasename": "Profile 1"}}}, "fav-p1"]}
    return {"sidebar": {"containers": [{"littleBrowser": {"_0": "lw"}}, little, {"global": {}}, main]},
            "sidebarSyncState": {}, "firebaseSyncState": {}, "version": 1}


def png(r, g, b):
    """A 2 x 2 PNG of one colour."""
    import struct
    import zlib
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    rows = b"".join(b"\x00" + bytes([r, g, b]) * 2 for _ in range(2))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def favicons(path, pages):
    """Arc's Favicons database: {page address: png}."""
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE favicons(id INTEGER PRIMARY KEY, url TEXT, icon_type INTEGER);
                        CREATE TABLE favicon_bitmaps(id INTEGER PRIMARY KEY, icon_id INTEGER, last_updated INTEGER, image_data BLOB, width INTEGER, height INTEGER);
                        CREATE TABLE icon_mapping(id INTEGER PRIMARY KEY, page_url TEXT, icon_id INTEGER);""")
    for i, (page, data) in enumerate(pages.items(), 1):
        db.execute("INSERT INTO favicons VALUES (?, ?, 1)", (i, page + "favicon.ico"))
        db.execute("INSERT INTO favicon_bitmaps VALUES (?, ?, 0, ?, 16, 16)", (i, i, data))
        db.execute("INSERT INTO icon_mapping VALUES (?, ?, ?)", (i, page, i))
    db.commit()
    db.close()


def dpapi_protect(data):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    out = BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(BLOB(len(data), buf)), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


# AES-256-GCM in the browser (Python has no AES of its own): "v10" + nonce + ciphertext and tag, as Chromium.
ENCRYPT = """
  const [keyHex, plain, resolve] = arguments;
  const bytes = h => new Uint8Array(h.match(/../g).map(x => parseInt(x, 16)));
  const hex = a => [...new Uint8Array(a)].map(x => x.toString(16).padStart(2, "0")).join("");
  (async () => {
    const key = await crypto.subtle.importKey("raw", bytes(keyHex), "AES-GCM", false, ["encrypt"]);
    const out = [];
    for (const p of plain) {
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, bytes(p));
      out.push("763130" + hex(iv) + hex(ct));
    }
    return out;
  })().then(resolve, e => resolve("error: " + e));
"""


def write_arc(root, m, extra_personal=()):
    """The Arc folder. `m` encrypts on Windows; without it (before the browser is running) the passwords and
    cookies are left out there, to be written again once it is."""
    while KEEP:
        KEEP.pop().close()
    shutil.rmtree(os.path.join(root, "User Data"), ignore_errors=True)
    os.makedirs(os.path.join(root, "User Data", "Default", "Network"), exist_ok=True)
    os.makedirs(os.path.join(root, "User Data", "Profile 1"), exist_ok=True)
    with open(os.path.join(root, "StorableSidebar.json"), "w", encoding="utf-8") as f:
        json.dump(sidebar(extra_personal), f, ensure_ascii=False)
    key = os.urandom(32)
    state = {"profile": {"info_cache": {"Default": {"name": "Me"}, "Profile 1": {"name": "Work"}, "__ARC_SYSTEM_PROFILE": {}}}}
    if WINDOWS:
        state["os_crypt"] = {"encrypted_key": base64.b64encode(b"DPAPI" + dpapi_protect(key)).decode()}
    with open(os.path.join(root, "User Data", "Local State"), "w") as f:
        json.dump(state, f)

    def encrypt(values):
        got = m.js_async(ENCRYPT, key.hex(), [v.hex() for v in values])
        if isinstance(got, str):
            raise AssertionError(got)
        return [bytes.fromhex(g) for g in got]

    for profile, pages in (("Default", [("visited-1", "Visited one"), ("visited-2", "Visited two")]), ("Profile 1", [("work-visit", "Work visit")])):
        db = sqlite3.connect(os.path.join(root, "User Data", profile, "History"))
        db.executescript("""CREATE TABLE urls(id INTEGER PRIMARY KEY, url TEXT, title TEXT, visit_count INTEGER, typed_count INTEGER,
                            last_visit_time INTEGER, hidden INTEGER DEFAULT 0);
                            CREATE TABLE visits(id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER, from_visit INTEGER, transition INTEGER);""")
        for i, (path, title) in enumerate(pages, 1):
            db.execute("INSERT INTO urls VALUES (?, ?, ?, 1, 0, ?, 0)", (i, U + path, title, NOW_CHROME - i * 1000000))
            db.execute("INSERT INTO visits VALUES (?, ?, ?, 0, 1)", (i, i, NOW_CHROME - i * 1000000))
        db.commit()
        db.close()

    # Icons: Mail's own page; for Work, another page of Board's site.
    favicons(os.path.join(root, "User Data", "Default", "Favicons"), {U + "mail": png(200, 40, 40)})
    favicons(os.path.join(root, "User Data", "Profile 1", "Favicons"), {"http://127.0.0.1:9/elsewhere": png(40, 40, 200)})

    if WINDOWS and not m:
        return
    if WINDOWS:
        db = sqlite3.connect(os.path.join(root, "User Data", "Default", "Login Data"))
        db.execute("""CREATE TABLE logins(origin_url TEXT, action_url TEXT, username_element TEXT, username_value TEXT,
                      password_element TEXT, password_value BLOB, signon_realm TEXT, scheme INTEGER, date_created INTEGER,
                      times_used INTEGER, blacklisted_by_user INTEGER)""")
        [secret] = encrypt([b"arc-secret-1"])
        db.execute("INSERT INTO logins VALUES (?, ?, 'user', 'me@example.com', 'pass', ?, ?, 0, ?, 3, 0)",
                   ("https://login.example.com/", "https://login.example.com/go", secret, "https://login.example.com/", NOW_CHROME))
        db.commit()
        db.close()

    import hashlib
    # As a running Arc leaves it: in write-ahead-log mode, with everything still in the log (the connection stays
    # open and never folds it into the file).
    db = sqlite3.connect(os.path.join(root, "User Data", "Default", "Network", "Cookies"))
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
        if WINDOWS:
            [blob] = encrypt([hashlib.sha256(host.encode()).digest() + value.encode()])
            plain = ""
        else:
            blob, plain = b"", value
        db.execute("INSERT INTO cookies VALUES (?, ?, ?, ?, ?, ?, '/', ?, 1, 1, ?, 1, ?, 1, 1, 2, 443, ?)",
                   (NOW_CHROME, host, top, name, plain, blob, expires, NOW_CHROME, persistent, NOW_CHROME))
    db.commit()
    KEEP.append(db)


KEEP = []  # databases held open, as Arc holds them


def files(folder):
    """{path: sha256} of every file in a folder."""
    import hashlib
    out = {}
    for base, _, names in os.walk(folder):
        for name in names:
            if name.endswith("-shm"):  # SQLite's shared memory: changes whenever the database is open
                continue
            with open(os.path.join(base, name), "rb") as f:
                out[os.path.relpath(os.path.join(base, name), folder)] = hashlib.sha256(f.read()).hexdigest()
    return out


# What one space holds, top to bottom: favourites are left out (they are in every space). A folder is
# "name/" followed by its rows, a split "A+B", and "|" is the divider.
LISTED = """
  const [id, byAddress] = arguments;
  // A tab restored unloaded says about:blank until it loads; its address is in the session.
  const address = t => { try { const s = JSON.parse(SessionStore.getTabState(t)); return s.entries[s.index - 1].url; } catch (e) { return t.linkedBrowser.currentURI.spec; } };
  const name = t => byAddress ? address(t).replace(/^http:..[^/]+./, "") : t.label;
  const list = document.getElementById("tabbrowser-arrowscrollbox");
  const out = [];
  let line = false;
  const mine = t => Arcla.spaceOf(t) == id && !Arcla.isHolder(t);
  for (const e of list.children) {
    if (e.localName == "tab-group") {
      if (!e.tabs.some(t => Arcla.spaceOf(t) == id)) continue;
      out.push(e.label + "/");
      for (const r of new Set(e.tabs.filter(mine).map(t => Arcla.rowOf(t)))) out.push(Arcla.tabsOf(r).map(name).join("+"));
      continue;
    }
    if (!Arcla.isRow(e)) continue;
    const tabs = Arcla.tabsOf(e).filter(mine);
    if (!tabs.length || tabs.some(t => t.pinned || t.hasAttribute("arcla-placeholder"))) continue;
    if (!line && !Arcla.isRowPinned(e)) { out.push("|"); line = true; }
    out.push(tabs.map(name).join("+"));
  }
  if (!line) out.push("|");
  return out;
"""
SHEET = """
  const s = document.getElementById("arcla-arc");
  if (!s?.matches(":popover-open")) return null;
  return { title: s.querySelector("h2")?.textContent,
           picks: [...s.querySelectorAll(".pick")].map(p => [p.querySelector(".name").textContent, p.querySelector(".cnt").textContent, p.querySelector("input").checked, p.querySelector("input").disabled]),
           steps: [...s.querySelectorAll(".st")].map(r => [r.className.replace("st ", ""), r.querySelector(".txt").textContent]),
           text: s.textContent,
           buttons: [...s.querySelectorAll("button")].map(b => b.textContent) };
"""
CLICK = """
  const [text] = arguments;
  const b = [...document.querySelectorAll("#arcla-arc button")].find(b => b.textContent == text);
  if (!b) return false;
  b.click();
  return true;
"""
PICK = """
  const [name, on] = arguments;
  const p = [...document.querySelectorAll("#arcla-arc .pick")].find(p => p.querySelector(".name").textContent == name);
  const box = p.querySelector("input");
  if (box.checked != on) { box.click(); }
  return box.checked;
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    problems = []
    n = {"step": 0, "name": ""}
    arc = tempfile.mkdtemp(prefix="arcla-arc-data-")
    prefs = {**(ARCLA_PREFS if args.inject else {}), "arcla.github.base": "http://localhost:9",
             "arcla.arc.folder": arc, "arcla.arc.offer": True}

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
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, f"arc-{n['step']:02d}-{tag}.png"))

    def sheet(m, title, timeout=30):
        return m.wait("const s = (() => {" + SHEET + "})(); return s && s.title == arguments[0] && s", title, timeout=timeout, what=f"sheet {title!r}")

    def click(m, text):
        check(m.js(CLICK, text), f"no button {text!r}")

    profile = tempfile.mkdtemp(prefix="arcla-arc-")

    def start():
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def ready(m):
        if args.inject:
            # The offer is made while Arcla starts; injected late, it is asked for here as it would be.
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        time.sleep(0.5)

    write_arc(arc, None)  # there before Arcla starts, which is when it looks for Arc
    proc, m = start()
    try:
        write_arc(arc, m)
        before = files(os.path.join(arc, "User Data"))
        ready(m)

        step("a new Arcla offers to import from Arc, once")
        s = sheet(m, "Moving from Arc?")
        check(s["buttons"] == ["Not now", "Import from Arc…"], f"buttons {s['buttons']}")
        check(m.js("return Services.prefs.getBoolPref('arcla.arc.offer')") is False, "the offer would be made again")
        shot(m, "offer")

        step("choose what comes over")
        click(m, "Import from Arc…")
        s = sheet(m, "Import from Arc")
        want = [["🏠 Personal", "6 pinned · 3 folders · 1 split", True, False],
                ["💼 Work", "3 pinned · 1 split", True, False],
                ["Favourites", "3", True, False],
                ["Today's unpinned tabs", "2", False, False],
                ["History", "", True, False]]
        if WINDOWS:
            want.append(["Saved passwords", "", True, False])
        want.append(["Stay signed in to sites (cookies)", "", True, False])
        check(s["picks"] == want, f"choices {s['picks']}, expected {want}")
        m.js(PICK, "Today's unpinned tabs", True)
        shot(m, "choose")

        step("import: each step ticked off, then what came over")
        click(m, "Import")
        s = sheet(m, "Arc is in Arcla", timeout=60)
        want_steps = [["ok", "2 spaces, 11 tabs, 3 folders, 2 split views, 3 favourites"], ["ok", "3 history pages"]]
        if WINDOWS:
            want_steps.append(["ok", "1 password"])
        want_steps.append(["ok", "3 cookies"])
        check(s["steps"] == want_steps, f"steps {s['steps']}, expected {want_steps}")
        check(s["buttons"] == ["Show my spaces"], f"buttons {s['buttons']}")
        check("2 things only Arc can open" in s["text"], f"what was left is not said: {s['text']}")
        shot(m, "done")

        step("spaces: name, icon, nearest colour, Appearance (the new Arcla's empty space gone); Arc's ids kept for next time")
        spaces = m.js("return Arcla.spaces.map(s => [s.name, s.icon, s.color, s.mode])")
        check(spaces == [["Personal", "🏠", "rose", "auto"], ["Work", "💼", "ocean", "dark"]], f"spaces {spaces}")
        sid = dict(m.js("return Arcla.spaces.map(s => [s.name, s.id])"))
        saved = m.js_async("""const [r] = arguments; IOUtils.readJSON(PathUtils.join(PathUtils.profileDir, "arcla-arc-import.json")).then(r, e => r(String(e)));""")
        check(isinstance(saved, dict) and saved["spaces"] == {"s-personal": sid["Personal"], "s-work": sid["Work"]}, f"saved {saved}")

        step("pinned tabs, folders (one inside another made its own), splits (of three: two and a row), today's tabs")
        # The first tab of the space on screen has loaded (an error page, as nothing answers): addresses here.
        personal = m.js(LISTED, sid["Personal"], True)
        want = ["news", "Reading/", "paper", "Reading › Later/", "novel", "left+right", "third", "Empty/", "|", "today1", "today2"]
        check(personal == want, f"Personal {personal}, expected {want}")
        labels = m.js("return gBrowser.tabs.filter(t => !t.selected && !t.pinned && !Arcla.isHolder(t)).map(t => t.label)")
        want = ["My Paper", "Novel", "Left", "Right", "Third", "Today one", "Today two", "Board", "Docs", "Chat"]
        check(sorted(labels) == sorted(want), f"names {labels}, expected {want}")
        work = m.js(LISTED, sid["Work"])
        check(work == ["Board", "Docs+Chat", "|"], f"Work {work}")
        favs = m.js("return gBrowser.tabs.filter(t => t.pinned).map(t => t.label)")
        check(favs == ["Mail", "Calendar", "Music"], f"favourites {favs}")
        lazy = m.js("return gBrowser.tabs.filter(t => Arcla.spaceOf(t) != Arcla.activeId || t.pinned).filter(t => t.linkedPanel && !Arcla.isHolder(t)).map(t => t.label)")
        check(lazy == [], f"loaded before being clicked: {lazy}")
        folded = m.js("return gBrowser.tabGroups.map(g => [g.label, g.collapsed])")
        check(all(c for _, c in folded), f"folders not closed: {folded}")
        icons = m.js("return Object.fromEntries(gBrowser.tabs.map(t => [t.label, (t.image || '').slice(0, 22)]))")
        check(icons.get("Mail") == "data:image/png;base64," and icons.get("Board") == "data:image/png;base64,", f"site icons {icons}")
        check(not icons.get("My Paper") and not icons.get("Calendar"), f"icons where Arc had none: {icons}")

        step("history, cookies and passwords")
        hist = m.js_async("""
          const [resolve] = arguments;
          Promise.all(["visited-1", "visited-2", "work-visit"].map(p => PlacesUtils.history.fetch("http://localhost:9/" + p)))
            .then(r => resolve(r.map(x => x?.title || null)), e => resolve(String(e)));
        """)
        check(hist == ["Visited one", "Visited two", "Work visit"], f"history {hist}")
        cookies = m.js("""return [...Services.cookies.getCookiesFromHost("example.com", {}), ...Services.cookies.getCookiesFromHost("embed.example", {})]
                          .map(c => [c.host, c.name, c.value, c.isSession, c.isHttpOnly]).sort()""")
        want = [[".example.com", "session_id", "abc123", False, True], ["shop.example.com", "cart", "3-items", True, True],
                [".example.com", "late", "in-the-log", False, True]]
        check(sorted(map(tuple, cookies)) == sorted(map(tuple, want)), f"cookies {cookies}, expected {want}")
        if WINDOWS:
            logins = m.js_async("""const [r] = arguments; Services.logins.getAllLogins().then(l => r(l.map(x => [x.origin, x.username, x.password])), e => r(String(e)));""")
            check(logins == [["https://login.example.com", "me@example.com", "arc-secret-1"]], f"passwords {logins}")

        step("Show my spaces: Personal on screen")
        click(m, "Show my spaces")
        m.wait("return !document.getElementById('arcla-arc').matches(':popover-open')", what="the sheet closed")
        active = m.js("return Arcla.activeSpace.name")
        check(active == "Personal", f"on screen: {active}")
        time.sleep(1)
        shot(m, "personal")
        m.js("Arcla.switchSpace(arguments[0])", sid["Work"])
        time.sleep(1)
        shot(m, "work")

        step("the sidebar's menu has Import from Arc…")
        m.js("Arcla.sidebarMenu.openPopupAtScreen(200, 200, false)")
        m.wait("return document.getElementById('arcla-sidebar-arc') && !document.getElementById('arcla-sidebar-arc').disabled", what="the menu entry enabled")
        m.js("Arcla.sidebarMenu.hidePopup()")

        step("after a restart: the same spaces, rows, folders, splits and favourites")
        was = {k: m.js(LISTED, sid[k], True) for k in sid}
        close(proc, m)
        proc, m = start()
        ready(m)
        m.wait("return gBrowser.tabs.length > 10", what="the session restored")
        time.sleep(1)
        check(dict(m.js("return Arcla.spaces.map(s => [s.name, s.id])")) == sid, "spaces changed")
        for k in sid:
            now = m.js(LISTED, sid[k], True)
            check(now == was[k], f"{k} after the restart {now}, before {was[k]}")
        favs = m.js("return gBrowser.tabs.filter(t => t.pinned).length")
        check(favs == 3, f"{favs} favourites after the restart")

        step("a second import brings only what is new; what was closed here stays closed; done from a space with its own logins")
        # (Tabs that have loaded are named after their page now: this step goes by their addresses.)
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => JSON.parse(SessionStore.getTabState(t)).entries[0]?.url == 'http://localhost:9/news'), { animate: false })")
        extra = [tab("t-new", "New one", "new", "p-pinned")]
        with open(os.path.join(arc, "StorableSidebar.json"), "w", encoding="utf-8") as f:
            json.dump(sidebar(extra), f, ensure_ascii=False)
        # Looking at a space of its own logins: what is imported still opens with its own space's (Firefox's own,
        # where Arc's cookies went).
        m.js("Arcla.addSpace(); Arcla.editor.hidePopover()")
        mine = m.js("return Arcla.activeId")
        check(m.js("return Arcla.activeSpace.container") > 0, "a new space without logins of its own")
        m.js("Arcla.startArcImport()")
        s = sheet(m, m.wait("const h = document.querySelector('#arcla-arc h2')?.textContent; return h?.startsWith('Arc was imported') && h", what="the second-import sheet"))
        shot(m, "again")
        click(m, "Choose what to import…")
        s = sheet(m, "Import from Arc")
        picks = {p[0]: p[1:] for p in s["picks"]}
        check(picks.get("🏠 Personal") == ["1 pinned new", True, False], f"Personal: {picks.get('🏠 Personal')}")
        check(picks.get("History", [None, None])[1] is False, f"history ticked again: {picks.get('History')}")
        click(m, "Import")
        s = sheet(m, "Arc is in Arcla", timeout=60)
        check(s["steps"][0] == ["ok", "0 spaces, 1 tab"], f"steps {s['steps']}")
        click(m, "Show my spaces")
        personal = m.js(LISTED, sid["Personal"], True)
        want = ["Reading/", "paper", "Reading › Later/", "novel", "left+right", "third", "Empty/", "new", "|", "today1", "today2"]
        check(personal == want, f"Personal {personal}, expected {want}")
        logins = m.js("return gBrowser.tabs.filter(t => [arguments[0], arguments[1]].includes(Arcla.spaceOf(t))).map(t => t.userContextId)", sid["Personal"], sid["Work"])
        check(set(logins) == {0}, f"imported tabs opened with other logins: {logins}")
        m.js("Arcla.deleteSpace(arguments[0], { confirmed: true })", mine)
        check(len(m.js("return Arcla.spaces")) == 2, "spaces doubled")
        check(m.js("return gBrowser.tabs.filter(t => t.pinned).length") == 3, "favourites doubled")

        step("a sidebar file Arcla cannot read: the rest can still be imported")
        with open(os.path.join(arc, "StorableSidebar.json"), "w") as f:
            json.dump({"sidebar": {"containers": "?"}}, f)
        m.js("Arcla.startArcImport()")
        s = sheet(m, "Arc's sidebar could not be read")
        check(s["buttons"] == ["Cancel", "Import the rest"], f"buttons {s['buttons']}")
        shot(m, "unreadable")
        click(m, "Import the rest")
        s = sheet(m, "Import from Arc")
        check([p[0] for p in s["picks"]][0] == "History", f"choices {s['picks']}")
        click(m, "Cancel")

        step("no Arc: the menu entry is greyed")
        m.js("Services.prefs.setStringPref('arcla.arc.folder', arguments[0])", os.path.join(arc, "missing"))
        m.js("Arcla.sidebarMenu.openPopupAtScreen(200, 200, false)")
        m.wait("return document.getElementById('arcla-sidebar-arc').disabled", what="the menu entry greyed")
        label = m.js("return document.getElementById('arcla-sidebar-arc').label")
        check(label == "Import from Arc… (Arc not found)", f"label {label!r}")
        m.js("Arcla.sidebarMenu.hidePopup()")

        step("Arc's folder is unchanged")
        with open(os.path.join(arc, "StorableSidebar.json")) as f:
            check(json.load(f) == {"sidebar": {"containers": "?"}}, "the sidebar file changed")
        after = files(os.path.join(arc, "User Data"))
        check(after == before, f"Arc's data changed: {sorted(set(after.items()) ^ set(before.items()))}")
    finally:
        close(proc, m)
        while KEEP:
            KEEP.pop().close()
        shutil.rmtree(arc, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"\nall {n['step']} steps passed")


if __name__ == "__main__":
    main()
