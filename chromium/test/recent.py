"""Ctrl+Tab in the Chromium build (docs/firefox-status.md, "Ctrl+Tab in the order tabs were used").

    py -3 recent.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Ctrl+Tab goes to the tab used last; with Ctrl still held each further Tab goes one further back and
Shift+Tab one forward, and letting go of Ctrl makes the tab on screen the one used last (the ones walked
past do not count as used). A folder's hidden holder tab is never gone to.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys

import cdp
from folders import type_name

SELECTED = "document.querySelector('.row.tab[selected] .title')?.textContent"


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, browser, profile = cdp.launch(args.binary, args=[page_url("Alpha")])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        titles = ["Alpha", "Beta", "Gamma", "Delta"]
        for title in titles[1:]:
            browser.new_tab(page_url(title))
        sidebar.wait("document.querySelectorAll('.row.tab').length == 4", what="four rows")
        pages = {title: browser.page(page_url(title)) for title in titles}

        def on_screen():
            return sidebar.js(SELECTED)

        def show(title):
            row = ("[...document.querySelectorAll('.row.tab')].find(e => "
                   f"e.querySelector('.title').textContent == {json.dumps(title)})")
            sidebar.wait(f"!!{row}", what=f"the row {title}")
            sidebar.js(f"{row}.click()")
            sidebar.wait(f"{SELECTED} == {json.dumps(title)}", what=f"{title} on screen")

        def press(name, code, vk, modifiers):
            page = pages[on_screen()]
            page.wait("document.visibilityState == 'visible' && document.hasFocus()",
                      what="the page on screen focused")
            for kind in ("rawKeyDown", "keyUp"):
                page.send("Input.dispatchKeyEvent", type=kind, key=name, code=code, windowsVirtualKeyCode=vk,
                          nativeVirtualKeyCode=vk, modifiers=modifiers)

        def tab(shift=False, then=None):
            """Tab with Ctrl held (and Shift); `then` is the tab that must come on screen."""
            before = on_screen()
            press("Tab", "Tab", 9, 2 | (8 if shift else 0))
            want = then or before
            sidebar.wait(f"{SELECTED} == {json.dumps(want)}", what=f"{want} on screen (from {before})")

        def let_go():
            # Through the window, as the keyboard's would go: the page under it may take no keys just
            # then (none after one the browser used, until the next key goes down).
            browser.window_key_up(0x11)

        # Used in this order: Alpha, Gamma, Beta, Delta. A folder (and so its holder tab) is made
        # first, so the holder is there all along.
        sidebar.js("document.querySelector('#arcla-new-folder').click()")
        type_name(sidebar, "Work")
        sidebar.wait("document.querySelector('.row.folder') != null", what="the folder Work")
        for title in ["Alpha", "Gamma", "Beta", "Delta"]:
            show(title)

        step("1. Ctrl+Tab goes to the tab used last, and again back")
        tab(then="Beta")
        let_go()
        tab(then="Delta")
        let_go()

        step("2. With Ctrl held, each Tab goes one further back; Shift+Tab one forward")
        tab(then="Beta")
        tab(then="Gamma")
        tab(then="Alpha")
        tab(shift=True, then="Gamma")
        tab(then="Alpha")

        step("3. All the way round is back where it began; the folder's holder is never on screen")
        tab(then="Delta")
        tab(then="Beta")
        tab(then="Gamma")
        tab(then="Alpha")
        let_go()

        step("4. The tabs walked past do not count as used: Ctrl+Tab from Alpha is Delta")
        tab(then="Delta")
        let_go()
        tab(then="Alpha")
        let_go()

        step("5. A tab gone to by a click counts as used")
        show("Gamma")
        tab(then="Alpha")
        let_go()
        tab(then="Gamma")
        let_go()

        browser.screenshot(os.path.join(args.out, "recent-window.png"))
        print(f"recent test passed; screenshot in {os.path.join(args.out, 'recent-window.png')}")
    finally:
        cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
