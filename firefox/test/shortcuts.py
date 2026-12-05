#!/usr/bin/env python3
"""The shortcut editor (issue #86; docs/firefox-design.md, "Keyboard shortcuts").

  shortcuts.py BINARY [--inject] [--out DIR]

Keys are pressed through nsITextInputProcessor into the browser window, as a keyboard would press them
(not the real keyboard). It checks: the editor opens from the sidebar's right-click menu and lists
Arcla's shortcuts, the same ones README's table lists, with the same keys, and Firefox's common ones;
an Arcla shortcut (pin) and a Firefox one (new tab) get new keys, the new keys do it and the old ones no
longer do; keys that clash with another shortcut are refused naming it and a swap is offered and works;
keys Firefox or the system keep, and keys needed for typing, are refused; a second window follows,
also a change made while it is open; the keys stay after a restart; reset one, and reset all.
No page from the internet is opened.
"""
import argparse
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

README = os.path.join(HERE, "..", "..", "README.md")
MAC = sys.platform == "darwin"

# Keys pressed in a window, as the keyboard would: the modifiers go down, the key, then all come up.
# arguments: [window index (0 the first window, 1 the newest), modifiers, key, code, keyCode]
PRESS = """
  const [which, mods, key, code, keyCode] = arguments;
  const wins = [...Services.wm.getEnumerator("navigator:browser")];
  const win = which == 0 ? window : wins[wins.length - 1];
  const tip = Cc["@mozilla.org/text-input-processor;1"].createInstance(Ci.nsITextInputProcessor);
  tip.beginInputTransactionForTests(win);
  const mac = AppConstants.platform == "macosx";
  const MODS = {
    accel: mac ? ["Meta", "MetaLeft"] : ["Control", "ControlLeft"],
    control: ["Control", "ControlLeft"],
    alt: ["Alt", "AltLeft"],
    shift: ["Shift", "ShiftLeft"],
  };
  for (const m of mods) tip.keydown(new KeyboardEvent("", { key: MODS[m][0], code: MODS[m][1] }));
  const e = new KeyboardEvent("", { key, code, keyCode });
  tip.keydown(e);
  tip.keyup(e);
  for (const m of [...mods].reverse()) tip.keyup(new KeyboardEvent("", { key: MODS[m][0], code: MODS[m][1] }));
"""

# Keys by name: (key, code, keyCode) without Shift, and with it.
KEYS = {
    "D": ("d", "KeyD", 68), "T": ("t", "KeyT", 84), "P": ("p", "KeyP", 80), "K": ("k", "KeyK", 75),
    "Left": ("ArrowLeft", "ArrowLeft", 37), "Right": ("ArrowRight", "ArrowRight", 39),
    "Tab": ("Tab", "Tab", 9), "Esc": ("Escape", "Escape", 27), "1": ("1", "Digit1", 49), "N": ("n", "KeyN", 78),
    "F5": ("F5", "F5", 116),
}
SHIFTED = {"1": "!"}  # a US keyboard

ROWS = """
  return Arcla.shortcutRows().map(r => ({ id: r.id, label: r.label, keys: Arcla.prettyKeys(r.keys),
    defaults: Arcla.prettyKeys(r.defaults), custom: r.custom, firefox: !!r.firefox, fixed: r.fixed }));
"""
SHEET = """
  const s = document.getElementById("arcla-keys");
  return { open: s.matches(":popover-open"), note: s.querySelector(".note")?.textContent || "",
    swap: s.querySelector("button.swap")?.textContent || "",
    recording: Arcla._recordingShortcut };
"""
# Click a button of a row ("change" or "reset") or of the sheet.
CLICK = """
  const [id, cls] = arguments;
  const s = document.getElementById("arcla-keys");
  const b = id ? s.querySelector(`[data-id="${id}"] button.${cls}`) : s.querySelector(`button.${cls}`);
  if (!b) return false;
  b.focus();
  b.click();
  return true;
"""
TABS = "return gBrowser.tabs.length"
# A page in the selected tab of a window (0 the first, 1 the newest), with the focus on it: from an empty
# new tab Ctrl+T only goes to the command bar, so a new tab is counted from a page. about:robots is
# built into Firefox (no network).
ON_PAGE = """
  const wins = [...Services.wm.getEnumerator("navigator:browser")];
  const w = arguments[0] == 0 ? window : wins[wins.length - 1];
  const done = arguments[arguments.length - 1];
  const b = w.gBrowser.selectedBrowser;
  const ready = () => { b.focus(); done(true); };
  if (b.currentURI.spec == "about:robots") return ready();
  b.loadURI(Services.io.newURI("about:robots"), { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
  const t = setInterval(() => {
    if (b.currentURI.spec == "about:robots" && !b.webProgress?.isLoadingDocument) { clearInterval(t); setTimeout(ready, 200); }
  }, 100);
"""
PINNED = "return Arcla.isRowPinned(gBrowser.selectedTab)"


def readme_shortcuts():
    """README's table of Arcla's shortcuts: [(action, keys cell)]."""
    text = open(README, encoding="utf-8").read()
    start = text.index("| Arcla's own shortcuts |")
    rows = []
    for line in text[start:].splitlines()[1:]:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if cells[0] and not set(cells[0]) <= {"-"}:
                rows.append((cells[0], cells[1]))
        elif rows:
            break
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="arcla-shortcuts-")
    prefs = dict(ARCLA_PREFS) if args.inject else {}
    state = {"n": 0}

    def start():
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def step(name):
        print(f"step {name}", flush=True)

    def shot(m, name):
        state["n"] += 1
        time.sleep(0.5)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, f"shortcuts-{state['n']:02d}-{name}.png"))

    def press(m, combo, which=0):
        """combo like "accel+shift+T"; settles for a moment after."""
        *mods, name = combo.split("+")
        key, code, key_code = KEYS[name]
        if "shift" in mods and len(key) == 1:
            key = SHIFTED.get(key, key.upper())
        m.js(PRESS, which, mods, key, code, key_code)
        time.sleep(0.4)

    def record(m, row, combo):
        """Click Change on a row and press the keys; returns the sheet's state after."""
        assert m.js(CLICK, row, "change"), f"no Change button for {row}"
        m.wait("return Arcla._recordingShortcut == arguments[0]", row, what=f"recording {row}")
        press(m, combo)
        return m.js(SHEET)

    def on_page(m, which=0):
        m.js_async(ON_PAGE, which)

    def rows(m):
        return {r["id"]: r for r in m.js(ROWS)}

    proc, m = start()
    try:
        step("1. The editor opens from the sidebar's right-click menu and lists every shortcut")
        m.js("""
          const menu = document.getElementById("arcla-sidebar-menu");
          menu.openPopupAtScreen(200, 300, true);
        """)
        m.wait("return document.getElementById('arcla-sidebar-menu').state == 'open'", what="sidebar menu")
        assert m.js("return document.getElementById('arcla-sidebar-shortcuts')?.label") == "Keyboard Shortcuts…"
        m.js("""
          const menu = document.getElementById("arcla-sidebar-menu");
          menu.activateItem(document.getElementById("arcla-sidebar-shortcuts"));
        """)
        m.wait("return document.getElementById('arcla-keys').matches(':popover-open')", what="the editor")
        r = m.js(ROWS)
        arcla = [x for x in r if not x["firefox"]]
        firefox = [x for x in r if x["firefox"]]
        assert [x["id"] for x in arcla] == ["pin", "sidebar", "nextSpace", "previousSpace", "space", "copyLink", "ai",
                                            "littleArc", "peekClose", "peekKeep", "recentTab"], arcla
        assert [x["id"] for x in firefox] == [
            "key_newNavigatorTab", "key_close", "key_restoreLastClosedTabOrWindowOrSession", "focusURLBar", "key_find",
            "key_reload", "goBackKb", "goForwardKb", "key_newNavigator", "key_privatebrowsing", "manBookmarkKb",
            "showAllHistoryKb", "key_openDownloads"], firefox
        assert not any(x["custom"] for x in r), r
        if not MAC:
            keys = {x["id"]: x["keys"] for x in r}
            assert keys["pin"] == "Ctrl+D" and keys["space"] == "Ctrl+1 … 9" and keys["ai"] == "Ctrl+Alt+X", keys
            assert keys["key_newNavigatorTab"] == "Ctrl+T" and keys["goBackKb"] == "Alt+←", keys
        else:
            keys = {x["id"]: x["keys"] for x in r}
            assert keys["pin"] == "⌘D" and keys["ai"] == "⌃X", keys
        shot(m, "editor")

        step("2. README's table is the editor's list: the same actions, in order, with the same keys")
        table = readme_shortcuts()
        assert [t[0] for t in table] == [x["label"] for x in arcla], (table, [x["label"] for x in arcla])
        if not MAC:
            for (label, cell), x in zip(table, arcla):
                first = re.search(r"`([^`]+)`", cell)
                assert first and first.group(1) == x["defaults"], (label, cell, x["defaults"])

        step("3. Keys that clash, that Firefox or the system keep, or that are for typing are refused")
        s = record(m, "pin", "accel+alt+Left")
        assert "already “Previous space”" in s["note"] and s["recording"] == "pin", s
        assert "Swap" in s["swap"], s
        shot(m, "clash")
        s = (press(m, "accel+P"), m.js(SHEET))[1]
        assert "Print" in s["note"] and s["recording"] == "pin" and not s["swap"], s
        s = (press(m, "accel+Tab"), m.js(SHEET))[1]
        assert "cannot be changed" in s["note"] and s["recording"] == "pin", s
        s = (press(m, "K"), m.js(SHEET))[1]
        assert "typing" in s["note"] and s["recording"] == "pin", s
        assert rows(m)["pin"]["keys"] == ("⌘D" if MAC else "Ctrl+D")
        press(m, "Esc")
        assert m.js(SHEET)["recording"] is None and m.js(SHEET)["open"], "Esc should only stop the recording"
        # A click into the page stops the recording, so typing there works.
        record(m, "pin", "accel+alt+Left")
        m.js("gBrowser.selectedBrowser.focus()")
        m.wait("return Arcla._recordingShortcut == null", what="recording stopped by leaving the editor")
        m.js("document.getElementById('arcla-keys').querySelector('button.change').focus()")
        # Firefox's Reload already has F5 as its second key: refused as such.
        s = record(m, "key_reload", "F5")
        assert "already does this" in s["note"], s
        press(m, "Esc")

        step("4. Pin gets Alt+Shift+P: the new keys pin, Ctrl+D no longer does")
        s = record(m, "pin", "alt+shift+P")
        assert s["recording"] is None and "is now" in s["note"], s
        saved = m.js("return JSON.parse(Services.prefs.getStringPref('arcla.shortcuts'))")
        assert saved == {"pin": {"modifiers": "alt,shift", "key": "P"}}, saved
        assert rows(m)["pin"]["custom"]
        m.js("document.getElementById('arcla-keys').hidePopover()")
        m.js("gBrowser.selectedBrowser.focus()")
        before = m.js(PINNED)
        press(m, "alt+shift+P")
        assert m.js(PINNED) != before, "the new keys did not pin"
        press(m, "alt+shift+P")
        assert m.js(PINNED) == before, "the new keys did not unpin"
        press(m, "accel+D")
        assert m.js(PINNED) == before, "Ctrl+D still pins"
        # Ctrl+D is Firefox's own again: it bookmarks the page (a panel); close it.
        m.js("for (const p of document.querySelectorAll('panel')) if (p.state == 'open') p.hidePopup();")

        step("4b. Little Arcla's key (Ctrl+Alt+N) moves to Ctrl+Alt+K, and back")
        m.js("window.__little = 0; Arcla.openLittle = () => window.__little++;")
        m.js("Arcla.openShortcuts()")
        s = record(m, "littleArc", "accel+alt+K")
        assert s["recording"] is None and "is now" in s["note"], s
        m.js("Arcla.closeShortcuts(); gBrowser.selectedBrowser.focus()")
        press(m, "accel+alt+K")
        assert m.js("return window.__little") == 1, "the new keys did not open a Little Arcla"
        press(m, "accel+alt+N")
        assert m.js("return window.__little") == 1, "Ctrl+Alt+N still opens a Little Arcla"
        m.js("Arcla.openShortcuts()")
        assert m.js(CLICK, "littleArc", "reset")
        m.js("Arcla.closeShortcuts(); gBrowser.selectedBrowser.focus()")
        press(m, "accel+alt+N")
        assert m.js("return window.__little") == 2, "Ctrl+Alt+N does not open a Little Arcla after the reset"

        step("5. Firefox's New tab gets Alt+Shift+T: the new keys open a tab, Ctrl+T no longer does")
        m.js("Arcla.openShortcuts()")
        s = record(m, "key_newNavigatorTab", "alt+shift+T")
        assert s["recording"] is None and "is now" in s["note"], s
        r = rows(m)["key_newNavigatorTab"]
        assert r["custom"] and r["keys"] == ("⌥⇧T" if MAC else "Shift+Alt+T") and r["defaults"] == ("⌘T" if MAC else "Ctrl+T"), r
        m.js("Arcla.closeShortcuts()")
        on_page(m)
        n = m.js(TABS)
        press(m, "alt+shift+T")
        m.wait("return gBrowser.tabs.length == arguments[0]", n + 1, what="a tab from the new keys")
        on_page(m)
        press(m, "accel+T")
        time.sleep(0.5)
        assert m.js(TABS) == n + 1, "Ctrl+T still opens a tab"

        step("5b. A Firefox shortcut with Shift and a digit is kept as Firefox will see it (Ctrl+!), and works")
        m.js("Arcla.openShortcuts()")
        s = record(m, "key_newNavigatorTab", "accel+shift+1")
        assert s["recording"] is None, s
        el = m.js("const k = document.getElementById('key_newNavigatorTab'); return [k.getAttribute('modifiers'), k.getAttribute('key')]")
        assert el == ["accel,shift", "!"], el
        m.js("Arcla.closeShortcuts()")
        on_page(m)
        n = m.js(TABS)
        press(m, "accel+shift+1")
        m.wait("return gBrowser.tabs.length == arguments[0]", n + 1, what="a tab from Ctrl+Shift+1")
        m.js("Arcla.openShortcuts()")
        s = record(m, "key_newNavigatorTab", "alt+shift+T")
        assert s["recording"] is None, s

        step("6. A clash offers a swap, and the swap swaps")
        m.js("Arcla.openShortcuts()")
        s = record(m, "nextSpace", "accel+alt+Left")
        assert "already “Previous space”" in s["note"] and s["swap"], s
        assert m.js(CLICK, None, "swap")
        r = rows(m)
        assert r["nextSpace"]["keys"] == ("⌥⌘←" if MAC else "Ctrl+Alt+←") and r["previousSpace"]["keys"] == ("⌥⌘→" if MAC else "Ctrl+Alt+→"), r
        assert m.js(SHEET)["recording"] is None

        step("7. A second window follows, also a change made while it is open")
        m.js("OpenBrowserWindow()")
        m.wait("""
          const wins = [...Services.wm.getEnumerator("navigator:browser")];
          return wins.length == 2 && wins[1].Arcla?._ready;
        """, what="second window")
        win2 = "const w = [...Services.wm.getEnumerator('navigator:browser')][1];"
        pinned2 = win2 + "return w.Arcla.isRowPinned(w.gBrowser.selectedTab)"
        tabs2 = win2 + "return w.gBrowser.tabs.length"
        m.js(win2 + "w.focus(); w.gBrowser.selectedBrowser.focus();")
        before = m.js(pinned2)
        press(m, "alt+shift+P", which=1)
        assert m.js(pinned2) != before, "the second window did not pin with the new keys"
        press(m, "alt+shift+P", which=1)
        on_page(m, 1)
        n2 = m.js(tabs2)
        press(m, "alt+shift+T", which=1)
        m.wait(tabs2 + " == arguments[0]", n2 + 1, what="a tab in the second window")
        # Changed while the second window is open: Pin gets Alt+Shift+K.
        s = record(m, "pin", "alt+shift+K")
        assert s["recording"] is None, s
        before = m.js(pinned2)
        press(m, "alt+shift+K", which=1)
        assert m.js(pinned2) != before, "the second window did not follow a change"
        press(m, "alt+shift+K", which=1)
        m.js(win2 + "w.close()")
        m.wait("return [...Services.wm.getEnumerator('navigator:browser')].length == 1", what="second window closed")
    finally:
        close(proc, m)

    proc, m = start()
    try:
        step("8. After a restart the changed keys are still there")
        r = rows(m)
        assert r["pin"]["custom"] and r["pin"]["keys"] == ("⌥⇧K" if MAC else "Shift+Alt+K"), r["pin"]
        assert r["key_newNavigatorTab"]["custom"] and r["key_newNavigatorTab"]["keys"] == ("⌥⇧T" if MAC else "Shift+Alt+T"), r["key_newNavigatorTab"]
        m.js("gBrowser.selectedBrowser.focus()")
        before = m.js(PINNED)
        press(m, "alt+shift+K")
        assert m.js(PINNED) != before, "the kept keys did not pin"
        press(m, "alt+shift+K")
        on_page(m)
        n = m.js(TABS)
        press(m, "alt+shift+T")
        m.wait("return gBrowser.tabs.length == arguments[0]", n + 1, what="a tab from the kept keys")
        m.js("Arcla.openShortcuts()")
        shot(m, "changed")

        step("9. Reset one: Pin is Ctrl+D again")
        assert m.js(CLICK, "pin", "reset")
        r = rows(m)
        assert not r["pin"]["custom"] and r["pin"]["keys"] == ("⌘D" if MAC else "Ctrl+D"), r["pin"]
        m.js("Arcla.closeShortcuts(); gBrowser.selectedBrowser.focus()")
        before = m.js(PINNED)
        press(m, "accel+D")
        assert m.js(PINNED) != before, "Ctrl+D does not pin after the reset"
        press(m, "accel+D")

        step("10. Reset all: every shortcut is back, Firefox's too")
        m.js("Arcla.openShortcuts()")
        assert m.js(CLICK, None, "reset-all")
        r = m.js(ROWS)
        assert not any(x["custom"] for x in r), [x for x in r if x["custom"]]
        assert not m.js("return Services.prefs.prefHasUserValue('arcla.shortcuts')")
        m.js("Arcla.closeShortcuts()")
        on_page(m)
        n = m.js(TABS)
        press(m, "accel+T")
        m.wait("return gBrowser.tabs.length == arguments[0]", n + 1, what="Ctrl+T opens a tab again")
        on_page(m)
        press(m, "alt+shift+T")
        time.sleep(0.5)
        assert m.js(TABS) == n + 1, "the old custom keys still open a tab"
        print("PASS", flush=True)
    finally:
        close(proc, m)
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
