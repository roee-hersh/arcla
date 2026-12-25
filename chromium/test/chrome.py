"""Import from Chrome in the Chromium build (README, "Import from Chrome"), from a made-up Chrome folder
named with --arcla-chrome-folder: the user's own Chrome is never read (cdp.launch names an empty folder
unless a test names one).

    py -3 chrome.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

The made-up Chrome has two profiles (Default "Person 1", "Profile 1" "Work"), a key protected for this
Windows account as Chrome's is, words typed into forms and a saved address (Web Data), two passwords (one
encrypted with the key, one locked to Chrome by app-bound encryption, "v20") and a history page. It checks:
the offer at the start and the menu's Import from Chrome... line; the chooser (profiles, the first ticked; what to bring); the
import's steps and what they say about the locked password; the result's "Import a password file..."
opening Chrome's password page in a tab; and, read back from Arcla's own files, the form entries, the
address with its parts, the password (decrypted with Arcla's key) and the history page; a second import
does not add the address again.
"""

import argparse
import base64
import ctypes
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
from arc import SHEET, dpapi, local_state_key, seal, unseal  # noqa: E402
from menus import new_popup, popups  # noqa: E402

user32 = cdp.user32()
NOW = int(time.time())
NOW_CHROME = (NOW + 11644473600) * 1000000


# What a Mac's Arcla leaves out (docs/chromium-mac.md): Chrome's passwords and cookies. The rows and the
# result lines for them are on Windows only.
LEFT_OUT = ("Saved passwords", "Stay signed in to sites (cookies)")


def here(rows):
    """Rows of the chooser, or lines of the result, as this computer's Arcla has them."""
    if not cdp.MAC:
        return rows
    return [r for r in rows if r[0] not in LEFT_OUT and "password" not in r[1] and "ookie" not in r[1]]


def step(text):
    print(f"step {text}", flush=True)


def write_chrome(root):
    """Chrome's "User Data": Local State with the profiles and the key, and Default's files."""
    os.makedirs(os.path.join(root, "Default"), exist_ok=True)
    os.makedirs(os.path.join(root, "Profile 1"), exist_ok=True)
    key = os.urandom(32)
    state = {"profile": {"info_cache": {"Default": {"name": "Person 1"}, "Profile 1": {"name": "Work"}}},
             "os_crypt": {"encrypted_key": base64.b64encode(b"DPAPI" + dpapi(key, protect=True)).decode()}}
    with open(os.path.join(root, "Local State"), "w") as f:
        json.dump(state, f)
    d = os.path.join(root, "Default")

    db = sqlite3.connect(os.path.join(d, "Web Data"))
    db.executescript("""
        CREATE TABLE autofill (name VARCHAR, value VARCHAR, value_lower VARCHAR, date_created INTEGER DEFAULT 0,
            date_last_used INTEGER DEFAULT 0, count INTEGER DEFAULT 1, PRIMARY KEY (name, value));
        CREATE TABLE addresses (guid VARCHAR PRIMARY KEY, record_type INTEGER, use_count INTEGER NOT NULL DEFAULT 0,
            use_date INTEGER NOT NULL DEFAULT 0, date_modified INTEGER NOT NULL DEFAULT 0, language_code VARCHAR,
            label VARCHAR, initial_creator_id INTEGER DEFAULT 0, last_modifier_id INTEGER DEFAULT 0);
        CREATE TABLE address_type_tokens (guid VARCHAR, type INTEGER, value VARCHAR, verification_status INTEGER
            DEFAULT 0, observations BLOB, PRIMARY KEY (guid, type));""")
    for name, value in (("email", "me@example.com"), ("city", "Haifa")):
        db.execute("INSERT INTO autofill VALUES (?, ?, ?, ?, ?, 2)", (name, value, value.lower(), NOW - 9000, NOW - 60))
    guid = "6e3a1c0e-1a2b-4c3d-8e9f-001122334455"
    db.execute("INSERT INTO addresses VALUES (?, 0, 4, ?, ?, 'en', '', 70073, 70073)", (guid, NOW - 60, NOW - 600))
    for t, v in ((7, "Dana Levi"), (9, "dana@example.com"), (14, "+972501234567"), (77, "1 Herzl St"),
                 (33, "Haifa"), (35, "3100001"), (36, "IL")):
        db.execute("INSERT INTO address_type_tokens VALUES (?, ?, ?, 0, NULL)", (guid, t, v))
    db.commit()
    db.close()

    db = sqlite3.connect(os.path.join(d, "Login Data"))
    db.execute("""CREATE TABLE logins(origin_url TEXT, action_url TEXT, username_element TEXT, username_value TEXT,
                  password_element TEXT, password_value BLOB, signon_realm TEXT, scheme INTEGER, date_created INTEGER,
                  times_used INTEGER, blacklisted_by_user INTEGER)""")
    db.execute("INSERT INTO logins VALUES (?, ?, 'user', 'me@example.com', 'pass', ?, ?, 0, ?, 3, 0)",
               ("https://login.example.com/", "https://login.example.com/go", seal(key, b"chrome-secret-1"),
                "https://login.example.com/", NOW_CHROME))
    # Locked to Chrome: "v20" and bytes only Chrome's service can open.
    db.execute("INSERT INTO logins VALUES (?, ?, 'user', 'locked@example.com', 'pass', ?, ?, 0, ?, 1, 0)",
               ("https://locked.example.com/", "", b"v20" + os.urandom(60), "https://locked.example.com/", NOW_CHROME))
    db.commit()
    db.close()

    db = sqlite3.connect(os.path.join(d, "History"))
    db.executescript("""CREATE TABLE urls(id INTEGER PRIMARY KEY, url TEXT, title TEXT, visit_count INTEGER,
            typed_count INTEGER, last_visit_time INTEGER, hidden INTEGER DEFAULT 0);
        CREATE TABLE visits(id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER, from_visit INTEGER,
            transition INTEGER);""")
    db.execute("INSERT INTO urls VALUES (1, 'https://history.example.com/page', 'From Chrome', 2, 0, ?, 0)",
               (NOW_CHROME - 1000000,))
    db.execute("INSERT INTO visits VALUES (1, 1, ?, 0, 1)", (NOW_CHROME - 1000000,))
    db.commit()
    db.close()
    return guid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    root = tempfile.mkdtemp(prefix="arcla-chrome-")
    guid = write_chrome(os.path.join(root, "User Data"))
    chrome_arg = f"--arcla-chrome-folder={os.path.join(root, 'User Data')}"
    proc, browser, profile = cdp.launch(args.binary, args=[chrome_arg, "about:blank"])
    s = {"sheet": None}
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")

        def wait(get, ok, what, timeout=20):
            end = time.time() + timeout
            while True:
                value = get()
                if ok(value):
                    return value
                assert time.time() < end, f"timed out waiting for {what}: {value}"
                time.sleep(0.15)

        def sheet():
            if not s["sheet"]:
                s["sheet"] = browser.page("chrome://arcla/sheet.html")
                s["sheet"].wait("!!document.querySelector('#arcla-arc')", what="the sheet's page")
            return s["sheet"].js(SHEET)

        def sheet_with(title):
            return wait(sheet, lambda v: v["shown"] and v["title"] == title, f"the sheet '{title}'")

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

        def from_menu():
            """The sidebar's menu, then its line Import from Chrome...: up from nothing, Keyboard Shortcuts...,
            Block Ads and Trackers, Profiles..., Import Spaces..., Export Spaces..., Import from Chrome..."""
            before = popups(browser.pid)
            sidebar.js("arcla.top.handler.showSidebarMenu(120, 600)")
            root_, _ = new_popup(browser.pid, before, "the sidebar's menu")
            time.sleep(0.4)
            for vk in (0x26, 0x26, 0x26, 0x26, 0x26, 0x26, 0x0D):
                user32.PostMessageW(root_, 0x0100, vk, 0)
                time.sleep(0.25)

        step("1. At the start, with Chrome on the computer: the offer, whose button opens the chooser")
        v = sheet_with("Moving from Chrome?")
        assert v["buttons"] == ["Not now", "Import from Chrome\u2026*"], v["buttons"]
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "chrome-offer.png"))
        press("Import from Chrome\u2026")
        v = sheet_with("Import from Chrome")
        want = here([["Person 1", "", True, False], ["Work", "", False, False],
                     ["Form fill: what you typed into forms, saved addresses", "", True, False],
                     ["Saved passwords", "", True, False], ["History", "", True, False],
                     ["Stay signed in to sites (cookies)", "", True, False]])
        assert v["picks"] == want, v["picks"]
        assert v["sections"] == ["Chrome profiles", "What to bring"], v["sections"]
        assert v["buttons"] == ["Cancel", "Import*"], v
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "chrome-chooser.png"))

        step("2. Import: each step says what came over; the locked password is said to be so")
        press("Import")
        v = sheet_with("Chrome is in Arcla")
        assert v["steps"] == here([["ok", "2 form entries, 1 address"],
                                   ["warn", "1 password, 1 locked by Chrome"],
                                   ["ok", "1 history page"],
                                   ["ok", "0 cookies"]]), v["steps"]
        if cdp.MAC:
            assert v["buttons"] == ["Close*"], v["buttons"]
        else:
            assert v["buttons"] == ["Close", "Import a password file\u2026*"], v["buttons"]
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "chrome-result.png"))

        step("3. Import a password file... opens Chrome's password page in a tab, where its file is imported")
        if cdp.MAC:  # (No passwords on a Mac: the sheet just closes.)
            press("Close")
        else:
            press("Import a password file\u2026")
            wait(lambda: [t["url"] for t in browser.targets() if t["type"] == "page"],
                 lambda urls: any(u.startswith("chrome://password-manager/settings") for u in urls),
                 "the password page")
        wait(sheet, lambda v: not v["shown"], "the sheet closed")

        step("4. A second import from the menu, form fill alone: the address is not added again")
        from_menu()
        sheet_with("Import from Chrome")
        for name in ("History",) if cdp.MAC else ("Saved passwords", "History", "Stay signed in to sites (cookies)"):
            pick(name)
        press("Import")
        v = sheet_with("Chrome is in Arcla")
        assert v["steps"] == [["ok", "2 form entries, 0 addresses"]], v["steps"]
        press("Close")
        time.sleep(2)  # the profile's databases write a moment later
    finally:
        cdp.quit(proc, browser, profile, keep_profile=True)

    step("5. In Arcla's own files: the form entries, the address, the password and the history page")
    d = os.path.join(profile, "Default")
    db = sqlite3.connect(os.path.join(d, "Web Data"))
    entries = sorted(db.execute("SELECT name, value FROM autofill").fetchall())
    assert entries == [("city", "Haifa"), ("email", "me@example.com")], entries
    guids = [r[0] for r in db.execute("SELECT guid FROM addresses")]
    assert guids == [guid], guids
    tokens = dict(db.execute("SELECT type, value FROM address_type_tokens WHERE guid = ?", (guid,)).fetchall())
    for t, v in ((7, "Dana Levi"), (9, "dana@example.com"), (33, "Haifa"), (35, "3100001"), (36, "IL")):
        assert tokens.get(t) == v, (t, tokens)
    db.close()
    db = sqlite3.connect(os.path.join(d, "Login Data"))
    logins = db.execute("SELECT origin_url, username_value, password_value FROM logins").fetchall()
    db.close()
    if cdp.MAC:
        assert logins == [], "a password came over on a Mac"
    else:
        mine = local_state_key(profile)
        logins = [(o, u, unseal(mine, p).decode()) for o, u, p in logins]
        assert logins == [("https://login.example.com/", "me@example.com", "chrome-secret-1")], [
            (o, u) for o, u, _ in logins]
    db = sqlite3.connect(os.path.join(d, "History"))
    urls = [r[0] for r in db.execute("SELECT url FROM urls")]
    db.close()
    assert "https://history.example.com/page" in urls, urls
    for folder in (profile, root):
        shutil.rmtree(folder, ignore_errors=True)
    print(f"chrome test passed; screenshots in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
