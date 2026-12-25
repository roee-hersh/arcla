"""Keyboard shortcuts in the Chromium build: the one list of them, the editor, and Copy link
(docs/firefox-design.md, "Keyboard shortcuts").

    py -3 shortcuts.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Pages come from a server on 127.0.0.1 started here. Keys are sent to the page and to the editor
through the debugging protocol (no real keyboard). "Copy link" writes to a file named with
--arcla-test-clipboard, so the system's clipboard is left alone.

It checks: Ctrl+Shift+C copies the page's address without tracking parameters and shows "Copied
link" in the page's top corner for a moment; nothing for an empty tab; Keyboard Shortcuts... is the
last line of the sidebar's menu and opens the editor: a card 560 wide with Arcla's shortcuts and the
browser's, each with its keys, Change and (when changed) a reset; Ctrl+Tab cannot be changed; Change
waits for keys and Esc gives up; a letter alone, a key the system keeps, a key the browser uses and
a second key of the same command are refused with the reason; a key another row has is refused with
Swap, which exchanges the two; new keys work at once and the old ones no longer do; the spaces' keys
take other modifiers; one of the browser's shortcuts (Reload) gets other keys, its second key (F5)
stays; a row's reset and Reset all; Esc closes the editor; changed keys are there after a restart.
Screenshots: the toast, the editor, a row waiting for keys.
"""
import argparse
import ctypes
import http.server
import json
import re
import os
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
from menus import popups, new_popup  # noqa: E402

user32 = cdp.user32()
ALT, CTRL, SHIFT = 1, 2, 8

# A Mac's editor writes keys as the Mac's menus do (⇧⌘C, docs/chromium-mac.md), and some of its defaults
# are the Mac's own. The test is written in Windows' words: on a Mac what the editor shows is turned into
# them here, each Mac text into the one Windows text it stands for, so a wrong Mac text still fails.
MAC_DEFAULTS = {"⌃X": "Ctrl+Alt+X", "⌃Tab": "Ctrl+Tab", "⌘[": "Alt+\u2190", "⌘]": "Alt+\u2192",
                "⌘Y": "Ctrl+H", "⇧⌘J": "Ctrl+J", "⌥⌘B": "Ctrl+Shift+O"}
# The pin's new keys in step 6: Ctrl+Alt+P, but on a Mac ⌥⌘P is the browser's (print with the system's
# dialog), so ⌥⌘K there.
PIN = "K" if cdp.MAC else "P"
# Reload's new keys in step 8: Ctrl+Alt+R, on a Mac ⌥⌘E (⌥⌘R is the browser's there).
RELOAD = "E" if cdp.MAC else "R"
MAC_WORDS = {"Add ⌘, ⌥ or ⌃.": "Add Ctrl or Alt.", "for example ⌥1.": "for example Alt+1."}


def as_windows(value):
    """The editor's state with its Mac key texts in Windows' words (on Windows, as it is)."""
    if not cdp.MAC:
        return value
    if isinstance(value, dict):
        return {k: as_windows(v) for k, v in value.items()}
    if isinstance(value, list):
        return [as_windows(v) for v in value]
    if not isinstance(value, str):
        return value
    for mac, win in MAC_WORDS.items():
        value = value.replace(mac, win)

    def one(m):
        text = m.group(0)
        if text in MAC_DEFAULTS:
            return MAC_DEFAULTS[text]
        signs, key = m.group(1), m.group(2)
        # (Windows writes Ctrl, Shift, Alt in that order. A Mac's ⌃ is no key Windows has: kept.)
        if "⌃" in signs:
            return text
        return ("Ctrl+" if "⌘" in signs else "") + ("Shift+" if "⇧" in signs else "") + \
            ("Alt+" if "⌥" in signs else "") + key
    return re.sub(r"([⌃⌥⇧⌘]+)(1 \u2026 9|Tab|Enter|Esc|[\[\]]|[\u2190-\u2193]|[A-Z0-9]\b|F\d+)", one, value)

LOADS = []


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/p/"):
            LOADS.append(self.path)
            title = path[3:]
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


# The editor as drawn.
EDITOR = """
(() => {
  const c = document.querySelector('#arcla-keys');
  const b = c.getBoundingClientRect();
  const row = r => ({
    id: r.dataset.id,
    what: r.querySelector('.what').textContent,
    keys: r.querySelector('kbd')?.textContent ?? r.querySelector('.rec')?.textContent ?? '',
    custom: r.classList.contains('custom'),
    now: r.classList.contains('now'),
    fixed: r.querySelector('.fixed')?.textContent ?? '',
    change: r.querySelector('button.change')?.textContent ?? '',
    reset: !!r.querySelector('button.reset') && !r.querySelector('button.reset').disabled,
  });
  const note = c.querySelector('.note');
  return {
    open: !c.hidden && document.visibilityState == 'visible' && c.childElementCount > 0,
    title: c.querySelector('h2')?.textContent ?? '',
    sections: [...c.querySelectorAll('.sec')].map(e => e.textContent),
    rows: [...c.querySelectorAll('.row')].map(row),
    note: note?.querySelector('span')?.textContent ?? '',
    bad: !!note?.classList.contains('bad'),
    swap: note?.querySelector('button.swap')?.textContent ?? '',
    buttons: [...c.querySelectorAll('.btns button')].map(e => e.textContent),
    box: [b.x, b.y, b.width, b.height].map(Math.round),
    width: innerWidth, height: innerHeight,
    focus: document.activeElement?.className ?? '',
  };
})()
"""

# What a key is called, where it is on the keyboard, and its number.
KEYS = {
    "P": ("p", "KeyP", 0x50), "S": ("s", "KeyS", 0x53), "D": ("d", "KeyD", 0x44), "R": ("r", "KeyR", 0x52),
    "C": ("c", "KeyC", 0x43), "T": ("t", "KeyT", 0x54), "K": ("k", "KeyK", 0x4B), "E": ("e", "KeyE", 0x45),
    "1": ("1", "Digit1", 0x31), "2": ("2", "Digit2", 0x32), "3": ("3", "Digit3", 0x33),
    "Tab": ("Tab", "Tab", 0x09), "Escape": ("Escape", "Escape", 0x1B), "F5": ("F5", "F5", 0x74),
    "F8": ("F8", "F8", 0x77), "Backspace": ("Backspace", "Backspace", 0x08),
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
    files = tempfile.mkdtemp(prefix="arcla-keys-")
    clip = os.path.join(files, "clipboard.txt")
    first = f"{site}/p/Alpha?utm_source=news&id=7&fbclid=abc&UTM_Medium=x#part"

    s = {}

    def start(profile=None, extra=()):
        proc, browser, profile = cdp.launch(
            args.binary, args=["--arcla-test-files", f"--arcla-test-clipboard={clip}", *extra], profile=profile)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        s.update(proc=proc, browser=browser, profile=profile, sidebar=sidebar, sheet=None, tab=None)

    def wait(read, test, what, timeout=10):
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

    def send(page, name, mods=0):
        key, code, vk = KEYS[name]
        if mods & SHIFT and len(key) == 1:
            key = key.upper()
        for kind in ("rawKeyDown", "keyUp"):
            page.key_event(type=kind, key=key, code=code, windowsVirtualKeyCode=vk,
                      nativeVirtualKeyCode=vk, modifiers=mods)

    def press(name, mods=0):
        """A key pressed in the page."""
        page = s["tab"]
        if not page.js("document.hasFocus()"):
            page.send("Page.bringToFront")
        try:
            page.wait("document.visibilityState == 'visible' && document.hasFocus()", what="the page focused")
        except AssertionError:
            where = {t.get("url", "")[-24:]: None for t in s["browser"].targets() if t.get("type") == "page"}
            raise AssertionError(("the page is not focused", page.js("[location.href, document.visibilityState, "
                                 "document.hasFocus()]"), s["sidebar"].js("document.hasFocus()"), list(where)))
        send(page, name, mods)

    def editor():
        if not s["sheet"]:
            s["sheet"] = s["browser"].page("chrome://arcla/sheet.html")
            s["sheet"].wait("!!document.querySelector('#arcla-keys')", what="the sheet's page")
        return as_windows(s["sheet"].js(EDITOR))

    def row(v, rid):
        return next(r for r in v["rows"] if r["id"] == rid)

    def open_editor():
        s["sidebar"].js("arcla.top.handler.showShortcuts()")
        return wait(editor, lambda v: v["open"] and len(v["rows"]) > 20, "the editor")

    def click(selector):
        s["sheet"].wait(f"!!document.querySelector({json.dumps(selector)})?.getBoundingClientRect().width",
                        what=f"{selector} on screen")
        s["sheet"].js(f"document.querySelector({json.dumps(selector)}).scrollIntoView({{block: 'nearest'}})")
        s["sheet"].click(selector)

    def change(rid):
        click(f'#arcla-keys .row[data-id="{rid}"] button.change')
        return wait(editor, lambda v: row(v, rid)["now"], f"{rid} waiting for keys")

    def record(name, mods=0):
        send(s["sheet"], name, mods)

    def done():
        click("#arcla-keys button.done")
        wait(editor, lambda v: not v["open"], "the editor closed")

    def copied():
        try:
            with open(clip, encoding="utf-8") as f:
                return {"text": f.read()}
        except OSError:
            return {"text": None}

    def pinned():
        return {"rows": s["sidebar"].js(
            "[...document.querySelectorAll('#rows .row.tab[pinned] .title')].map(e => e.textContent)")}

    def toast_shown():
        """The toast's dark pill, looked for near the page's top corner at the window's end."""
        width, height, pixel = s["browser"].pixels()
        for y in range(30, 110, 4):
            for x in range(width - 220, width - 20, 4):
                if pixel(x, y) == (0x2A, 0x27, 0x30):
                    return {"at": (x, y)}
        return {"at": None}

    start(extra=[first])
    try:
        browser = s["browser"]
        s["tab"] = browser.page(f"{site}/p/Alpha")
        s["tab"].wait("document.readyState == 'complete'", what="the page")

        step("1. Ctrl+Shift+C copies the page's link without tracking parameters, and says so")
        assert not toast_shown()["at"], "no toast yet"
        press("C", CTRL | SHIFT)
        v = wait(copied, lambda v: v["text"] is not None, "the link copied")
        assert v["text"] == f"{site}/p/Alpha?id=7#part", v
        at = wait(toast_shown, lambda v: v["at"], "the toast")
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "shortcuts-toast.png"))
        wait(toast_shown, lambda v: not v["at"], "the toast gone by itself", timeout=6)
        print("toast at", at["at"], flush=True)

        step("2. Keyboard Shortcuts... is the last line of the sidebar's menu and opens the editor")
        before = popups(browser.pid)
        s["sidebar"].js("arcla.top.handler.showSidebarMenu(120, 600)")
        root, _ = new_popup(browser.pid, before, "the sidebar's menu")
        time.sleep(0.4)
        for vk in (0x26, 0x0D):  # Up from nothing is the last line; Enter
            user32.PostMessageW(root, 0x0100, vk, 0)
            time.sleep(0.25)
        v = wait(editor, lambda v: v["open"] and len(v["rows"]) > 20, "the editor from the menu")
        assert v["title"] == "Keyboard shortcuts" and v["sections"] == ["Arcla", "Browser"], v
        assert v["buttons"] == ["Reset all", "Done"], v
        x, y, w, h = v["box"]
        assert w == 560 and abs(x - (v["width"] - 560) / 2) <= 1 and abs(y - (v["height"] - h) / 2) <= 1, v["box"]
        want = [
            ("pin", "Pin or unpin a tab", "Ctrl+D"),
            ("sidebar", "Hide or show the sidebar", "Ctrl+S"),
            ("nextSpace", "Next space", "Ctrl+Alt+\u2192"),
            ("previousSpace", "Previous space", "Ctrl+Alt+\u2190"),
            ("space", "Go to space 1 to 9", "Ctrl+1 \u2026 9"),
            ("copyLink", "Copy the page's link, without tracking parameters", "Ctrl+Shift+C"),
            ("capture", "Capture a part of the page", "Ctrl+Shift+2"),
            # Arc's split view keys: the Control key on a Mac; Ctrl+Alt elsewhere (Ctrl+Shift+= zooms in).
            ("addSplit", "Add a page to the split view", "⌃⇧=" if cdp.MAC else "Ctrl+Alt+="),
            ("closeSplitPane", "Close the page in use in the split view",
             "⌃⇧-" if cdp.MAC else "Ctrl+Alt+-"),
            ("ai", "Open or close the AI panel", "Ctrl+Alt+X"),
            ("littleArc", "A Little Arcla for a quick search", "Ctrl+Alt+N"),
            ("peekClose", "In a Peek: close it", "Esc"),
            ("peekKeep", "In a Peek: keep it as a tab", "Ctrl+Enter"),
            ("recentTab", "The tab used last, and back", "Ctrl+Tab"),
            ("browser.newTab", "New tab", "Ctrl+T"),
            ("browser.closeTab", "Close tab", "Ctrl+W"),
            ("browser.reopenTab", "Reopen the closed tab", "Ctrl+Shift+T"),
            ("browser.address", "Edit the address", "Ctrl+L"),
            ("browser.find", "Find in page", "Ctrl+F"),
            ("browser.reload", "Reload", "Ctrl+R"),
            ("browser.back", "Back", "Alt+\u2190"),
            ("browser.forward", "Forward", "Alt+\u2192"),
            ("browser.newWindow", "New window", "Ctrl+N"),
            ("browser.privateWindow", "New private window", "Ctrl+Shift+N"),
            ("browser.bookmarks", "Bookmarks", "Ctrl+Shift+O"),
            ("browser.history", "History", "Ctrl+H"),
            ("browser.downloads", "Downloads", "Ctrl+J"),
        ]
        assert [(r["id"], r["what"], r["keys"]) for r in v["rows"]] == want, v["rows"]
        assert not any(r["custom"] or r["reset"] for r in v["rows"]), v["rows"]
        fixed = row(v, "recentTab")
        assert fixed["fixed"] == "Can't be changed" and fixed["change"] == "", fixed
        assert all(r["change"] == "Change" for r in v["rows"] if r["id"] != "recentTab"), v["rows"]
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "shortcuts.png"))

        step("3. Change waits for keys; Esc gives up; keys that cannot be used say why")
        v = change("pin")
        assert row(v, "pin")["keys"] == "Press the new keys\u2026 (Esc: cancel)" and row(v, "pin")["change"] == "Cancel", v
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "shortcuts-recording.png"))
        record("Escape")
        v = wait(editor, lambda v: not row(v, "pin")["now"], "Esc gives up")
        assert v["open"] and row(v, "pin")["keys"] == "Ctrl+D" and v["note"] == "", v
        change("pin")
        refused = [
            ("P", 0, "P is needed for typing and moving around. Add Ctrl or Alt."),
            ("P", SHIFT, "Shift+P is needed for typing and moving around. Add Ctrl or Alt."),
            ("Tab", CTRL, "Ctrl+Tab belongs to the system or the browser and cannot be changed. Try another."),
            ("Backspace", CTRL, "That key cannot be used for a shortcut. Try another."),
            ("P", CTRL, "The browser already uses Ctrl+P. Try another."),
        ]
        for name, mods, why in refused:
            record(name, mods)
            v = wait(editor, lambda v: v["note"] == why, why)
            assert row(v, "pin")["now"] and v["swap"] == "", v
        record("S", CTRL)
        v = wait(editor, lambda v: v["note"] == "Ctrl+S is already \u201cHide or show the sidebar\u201d.", "a clash")
        assert v["bad"] and v["swap"] == "Swap: \u201cHide or show the sidebar\u201d gets Ctrl+D", v

        step("4. Swap exchanges two rows' keys, and they work at once")
        click("#arcla-keys button.swap")
        v = wait(editor, lambda v: row(v, "pin")["keys"] == "Ctrl+S" and row(v, "sidebar")["keys"] == "Ctrl+D", "swapped")
        assert v["note"] == ("Swapped: \u201cPin or unpin a tab\u201d is Ctrl+S, "
                             "\u201cHide or show the sidebar\u201d is Ctrl+D."), v
        assert row(v, "pin")["custom"] and row(v, "pin")["reset"] and row(v, "sidebar")["custom"], v
        assert not v["bad"] and not row(v, "pin")["now"], v
        done()
        press("S", CTRL)
        wait(pinned, lambda v: v["rows"] == ["Alpha"], "Ctrl+S pins now")
        press("S", CTRL)
        wait(pinned, lambda v: v["rows"] == [], "and unpins")
        wide = s["tab"].js("innerWidth")
        press("D", CTRL)
        s["tab"].wait(f"innerWidth > {wide}", what="Ctrl+D hides the sidebar now")
        press("D", CTRL)
        s["tab"].wait(f"innerWidth == {wide}", what="and shows it")
        assert pinned()["rows"] == [], pinned()

        step("5. A row's reset puts its keys back")
        v = open_editor()
        assert row(v, "pin")["keys"] == "Ctrl+S" and row(v, "pin")["custom"], v
        click('#arcla-keys .row[data-id="sidebar"] button.reset')
        v = wait(editor, lambda v: not row(v, "sidebar")["custom"], "the sidebar's key reset")
        # (Ctrl+S is the pin's now, so the sidebar's default is taken: it is given all the same, as in the
        # Firefox build, and the row that was changed last is the one a person sees to.)
        assert v["note"] == "\u201cHide or show the sidebar\u201d is back to Ctrl+S.", v
        click('#arcla-keys .row[data-id="pin"] button.reset')
        v = wait(editor, lambda v: not row(v, "pin")["custom"], "the pin's key reset")
        assert v["note"] == "\u201cPin or unpin a tab\u201d is back to Ctrl+D." and row(v, "pin")["keys"] == "Ctrl+D", v
        assert not any(r["custom"] for r in v["rows"]), v["rows"]

        step("6. New keys for a row: Ctrl+Alt+P pins, Ctrl+D no longer does")
        change("pin")
        record(PIN, CTRL | ALT)
        v = wait(editor, lambda v: row(v, "pin")["keys"] == f"Ctrl+Alt+{PIN}", "the pin's new keys")
        assert v["note"] == f"\u201cPin or unpin a tab\u201d is now Ctrl+Alt+{PIN}." and not v["bad"], v
        done()
        press(PIN, CTRL | ALT)
        wait(pinned, lambda v: v["rows"] == ["Alpha"], f"Ctrl+Alt+{PIN} pins")
        press(PIN, CTRL | ALT)
        wait(pinned, lambda v: v["rows"] == [], "and unpins")

        step("7. The spaces' keys take other modifiers")
        open_editor()
        change("space")
        record("K", ALT)
        v = wait(editor, lambda v: v["note"] == "Press a number key with the keys to use, for example Alt+1.", "a number is asked for")
        assert row(v, "space")["now"], v
        record("3", ALT)
        v = wait(editor, lambda v: row(v, "space")["keys"] == "Alt+1 \u2026 9", "Alt and a number")
        assert v["note"] == "\u201cGo to space 1 to 9\u201d is now Alt+1 \u2026 9.", v
        done()
        # A second space, to go between.
        second = os.path.join(files, "second.json").replace("\\", "/")
        with open(second, "w", encoding="utf-8") as f:
            json.dump({"format": "arcla-spaces", "version": 1, "spaces": [
                {"name": "Second", "icon": "", "color": "sky", "appearance": "auto", "logins": "firefox",
                 "pinned": [{"type": "tab", "url": f"{site}/p/Beta", "title": "Beta"}]}], "favorites": []}, f)
        s["sidebar"].js(f"arcla.top.handler.importSpaces({json.dumps(second)})")
        s["sheet"].wait("document.querySelector('#arcla-arc h2')?.textContent == 'Import Spaces'", what="the import sheet")
        s["sheet"].click("#arcla-arc button.pri")
        s["sheet"].wait("document.querySelector('#arcla-arc h2')?.textContent == 'Spaces imported'", what="imported")
        s["sheet"].click("#arcla-arc button.pri")
        name = lambda: {"name": s["sidebar"].js("document.querySelector('#arcla-space-name').textContent")}  # noqa: E731
        wait(name, lambda v: v["name"] == "Second", "the second space")
        s["sheet"].wait("document.visibilityState == 'hidden'", what="the sheet closed")
        s["tab"] = browser.page(f"{site}/p/Beta")
        s["tab"].wait("document.readyState == 'complete'", what="the second space's page")
        press("1", ALT)
        wait(name, lambda v: v["name"] == "Personal", "Alt+1: the first space")
        s["tab"] = browser.page(f"{site}/p/Alpha")
        press("2", CTRL)
        time.sleep(0.6)
        assert name()["name"] == "Personal", "Ctrl+2 is no longer the spaces' key"
        press("2", ALT)
        wait(name, lambda v: v["name"] == "Second", "Alt+2: the second space")
        s["tab"] = browser.page(f"{site}/p/Beta")
        press("1", ALT)
        wait(name, lambda v: v["name"] == "Personal", "back in the first space")

        step("8. One of the browser's shortcuts: Reload gets other keys, F5 stays")
        s["tab"] = browser.page(f"{site}/p/Alpha")
        loads = lambda: {"n": len([p for p in LOADS if p.startswith("/p/Alpha")])}  # noqa: E731
        n = loads()["n"]
        press("R", CTRL)
        wait(loads, lambda v: v["n"] == n + 1, "Ctrl+R reloads")
        s["tab"].wait("document.readyState == 'complete'", what="reloaded")
        open_editor()
        change("browser.reload")
        if not cdp.MAC:  # (A Mac's browser has no second key for Reload.)
            record("F5")
            v = wait(editor, lambda v: v["note"].startswith("F5 already does this"), "its second key is refused")
            assert v["note"] == "F5 already does this (a second key the browser has for it). Try another.", v
        record("T", CTRL)
        v = wait(editor, lambda v: v["note"] == "Ctrl+T is already \u201cNew tab\u201d.", "another row's key")
        assert v["swap"] == "Swap: \u201cNew tab\u201d gets Ctrl+R", v
        record(RELOAD, CTRL | ALT)
        v = wait(editor, lambda v: row(v, "browser.reload")["keys"] == f"Ctrl+Alt+{RELOAD}", "Reload's new keys")
        assert v["note"] == f"\u201cReload\u201d is now Ctrl+Alt+{RELOAD}." and row(v, "browser.reload")["custom"], v
        done()
        n = loads()["n"]
        press("R", CTRL)
        time.sleep(1)
        assert loads()["n"] == n, "Ctrl+R no longer reloads"
        press(RELOAD, CTRL | ALT)
        wait(loads, lambda v: v["n"] == n + 1, f"Ctrl+Alt+{RELOAD} reloads")
        s["tab"].wait("document.readyState == 'complete'", what="reloaded")
        if not cdp.MAC:
            press("F5")
            wait(loads, lambda v: v["n"] == n + 2, "F5 still reloads")
            s["tab"].wait("document.readyState == 'complete'", what="reloaded")

        step("9. Esc closes the editor; the changed keys are there after a restart")
        v = open_editor()
        assert [r["id"] for r in v["rows"] if r["custom"]] == ["pin", "space", "browser.reload"], v["rows"]
        record("Escape")
        wait(editor, lambda v: not v["open"], "Esc closes the editor")
        cdp.quit(s["proc"], browser, s["profile"], keep_profile=True)
        start(profile=s["profile"], extra=["--restore-last-session"])
        browser = s["browser"]
        s["tab"] = browser.page(f"{site}/p/Alpha")
        s["tab"].wait("document.readyState == 'complete'", what="the page after a restart")
        v = open_editor()
        assert [(r["id"], r["keys"]) for r in v["rows"] if r["custom"]] == [
            ("pin", f"Ctrl+Alt+{PIN}"), ("space", "Alt+1 \u2026 9"), ("browser.reload", f"Ctrl+Alt+{RELOAD}")], v["rows"]
        done()
        n = loads()["n"]
        press(RELOAD, CTRL | ALT)
        wait(loads, lambda v: v["n"] == n + 1, f"Ctrl+Alt+{RELOAD} reloads after a restart")
        s["tab"].wait("document.readyState == 'complete'", what="reloaded")

        step("10. Reset all puts every row back")
        open_editor()
        click("#arcla-keys button.reset-all")
        v = wait(editor, lambda v: not any(r["custom"] for r in v["rows"]), "every row at its default")
        assert v["note"] == "All of these shortcuts are back to their defaults.", v
        assert row(v, "pin")["keys"] == "Ctrl+D" and row(v, "browser.reload")["keys"] == "Ctrl+R", v
        done()
        n = loads()["n"]
        press("R", CTRL)
        wait(loads, lambda v: v["n"] == n + 1, "Ctrl+R reloads again")
        s["tab"].wait("document.readyState == 'complete'", what="reloaded")
        press("D", CTRL)
        wait(pinned, lambda v: "Alpha" in v["rows"], "Ctrl+D pins again")
        print("ok", flush=True)
    finally:
        try:
            cdp.quit(s["proc"], s["browser"], s["profile"])
        except Exception:
            pass
        server.shutdown()
        shutil.rmtree(files, ignore_errors=True)


if __name__ == "__main__":
    main()
