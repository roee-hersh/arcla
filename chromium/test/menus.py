"""The bottom row's menu and extensions buttons in the Chromium build (docs/firefox-design.md, "Bottom row").

    py -3 menus.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

The menu button (at [8, 862 - 8] of the sidebar here) opens Chromium's own app menu at the button; the
extensions button next to it opens Chromium's extensions menu there. With no extensions there is nothing
to list (Chromium's own menu cannot open empty), so the button opens the Extensions page in a new tab.

No real sites. The extension is one this script writes into the profile folder and loads from there.
"""

import argparse
import ctypes
import ctypes.wintypes as wintypes
import json
import os
import sys
import time

import cdp

user32 = cdp.user32()


def step(text):
    print(f"step {text}", flush=True)


def popups(pid):
    """Visible top-level windows of the browser: {handle: (left, top, right, bottom)} on the screen."""
    if cdp.MAC:
        return cdp.popups(pid)
    found = {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            found[hwnd] = (r.left, r.top, r.right, r.bottom)
        return True

    user32.EnumWindows(each, 0)
    return found


def new_popup(pid, before, what, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        new = {h: r for h, r in popups(pid).items() if h not in before}
        if new:
            return next(iter(new.items()))
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for: {what}")


def close_popup(pid, hwnd):
    WM_KEYDOWN, VK_ESCAPE = 0x0100, 0x1B
    user32.PostMessageW(hwnd, WM_KEYDOWN, VK_ESCAPE, 0)
    end = time.time() + 5
    while hwnd in popups(pid) and time.time() < end:
        time.sleep(0.1)
    assert hwnd not in popups(pid), "the menu closed"


def button_on_screen(browser, sidebar, selector):
    """(x, y, width, height) of a sidebar button on the screen; asked before a menu opens (a menu is a
    window of the browser's too)."""
    x, y, w, h = sidebar.rect(selector)
    if cdp.MAC:
        left, top = cdp.popups(browser.pid)[browser.window()][:2]
        return left + x, top + y, w, h
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(browser.window(), ctypes.byref(origin))
    return origin.x + x, origin.y + y, w, h


def near_button(button, box, name):
    """The menu's box is next to the button: it overlaps the button's column, and its nearer edge is
    within 48 px of the button above or below (its shadow is part of its window)."""
    bx, by, w, h = button
    left, top, right, bottom = box
    assert left < bx + w + 40 and right > bx, (name, box, (bx, by, w, h))
    # Up against the button, or (the button below the screen's usable part) kept on the screen.
    if cdp.MAC:
        # (The system places its own menus: beside the button, or moved up or down to stay on the
        # screen, but always across the button's row or within 48 points of it.)
        assert top < by + h + 48 and bottom > by - 48, (name, box, button)
        return
    work = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA
    near = min(abs(bottom - by), abs(top - (by + h)), abs(bottom - (by + h))) < 48
    kept_on_screen = by + h > work.bottom and abs(bottom - work.bottom) < 48
    assert near or kept_on_screen, (name, box, (bx, by, w, h), work.bottom)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    # (Without the ad blocker that comes with Arcla, which is an extension: adblock.py is its test.)
    proc, browser, profile = cdp.launch(args.binary, args=["data:text/html,<title>Alpha</title><h1>Alpha</h1>",
                                                           "--arcla-no-adblock"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        assert sidebar.rect("#arcla-menu-btn") == [8, 854, 28, 28], sidebar.rect("#arcla-menu-btn")

        step("1. The menu button opens Chromium's app menu at the button")
        button = button_on_screen(browser, sidebar, "#arcla-menu-btn")
        before = popups(proc.pid)
        sidebar.click("#arcla-menu-btn")
        menu, box = new_popup(proc.pid, before, "the app menu")
        near_button(button, box, "app menu")
        time.sleep(0.8)  # it fades in
        width, height, data = cdp._grab_window(menu)
        cdp._write_png(os.path.join(args.out, "menus-app.png"), width, height, data)
        close_popup(proc.pid, menu)

        step("2. With no extensions, the extensions button opens the Extensions page")
        sidebar.click("#arcla-extensions-btn")
        sidebar.wait("[...document.querySelectorAll('.row.tab')].some(e => "
                     "e.querySelector('.title').textContent == 'Extensions')", what="the Extensions page's row")
        assert sidebar.js("document.querySelector('.row.tab[selected] .title').textContent") == "Extensions"
    finally:
        cdp.quit(proc, browser, profile)

    # A small extension of the test's own, loaded from a folder.
    extension = os.path.join(profile + "-ext")
    os.makedirs(extension, exist_ok=True)
    with open(os.path.join(extension, "manifest.json"), "w") as f:
        json.dump({"manifest_version": 3, "name": "Arcla Test Extension", "version": "1.0",
                   "action": {"default_title": "Arcla Test Extension"}}, f)
    proc, browser, profile = cdp.launch(args.binary, args=[
        "data:text/html,<title>Alpha</title><h1>Alpha</h1>", f"--load-extension={extension}",
        "--disable-features=DisableLoadExtensionCommandLineSwitch"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        time.sleep(1)  # the extension is loaded as the window opens

        step("3. With an extension, the extensions button opens Chromium's extensions menu at the button")
        button = button_on_screen(browser, sidebar, "#arcla-extensions-btn")
        before = popups(proc.pid)
        sidebar.click("#arcla-extensions-btn")
        menu, box = new_popup(proc.pid, before, "the extensions menu")
        near_button(button, box, "extensions menu")
        time.sleep(0.8)  # it fades in
        width, height, data = cdp._grab_window(menu)
        cdp._write_png(os.path.join(args.out, "menus-extensions.png"), width, height, data)
        assert sidebar.js("document.querySelectorAll('.row.tab').length") == 1, "no tab was opened"

        print(f"menus test passed; pictures in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
        for name in os.listdir(extension):
            os.remove(os.path.join(extension, name))
        os.rmdir(extension)
    return 0


if __name__ == "__main__":
    sys.exit(main())
