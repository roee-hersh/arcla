"""Hiding the sidebar in the Chromium build (docs/firefox-design.md: the sidebar button, Ctrl+S).

    py -3 hide.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Hidden, the page has the whole window but the 8 px frame round it and the 36 px strip above it, and of the
sidebar only its button is left, 28 x 28 at [8, 4]. The command bar opens in the middle of the page then,
whatever the tab. The button or Ctrl+S shows the sidebar again; a new window always has its sidebar.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys
import time

import cdp
from command import key
from pins import tab_id, wait_state

INSIDE = (1440, 900)
OUTSIDE = cdp.outside(INSIDE)
# The sidebar's button, hidden and shown: on a Mac after the window's own buttons, and in the top row's
# right end before the AI panel's (docs/chromium-mac.md).
BUTTON = [78, 4, 28, 28] if cdp.MAC else [8, 4, 28, 28]
SHOWN_BUTTON = [78, 4, 28, 28] if cdp.MAC else [220, 4, 28, 28]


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

    proc, browser, profile = cdp.launch(args.binary, args=[page_url("Alpha")], size=OUTSIDE)
    kept = False
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        page = browser.page(page_url("Alpha"))
        assert page.js("[innerWidth, innerHeight]") == [INSIDE[0] - 256 - 8, INSIDE[1] - cdp.TOP - 8]

        step("1. The sidebar button hides the sidebar: the page is 8 from the left, the button at [8, 4]")
        sidebar.click("#sidebar-button")
        page.wait(f"innerWidth == {INSIDE[0] - 16}", what="the page the window's width")
        # (A Mac: the button is after the window's own, which would be over the page: it starts under them.)
        assert page.js("innerHeight") == INSIDE[1] - 36 - 8
        sidebar.wait("innerWidth < 150", what="the sidebar down to its button")
        assert sidebar.rect("#sidebar-button") == BUTTON, sidebar.rect("#sidebar-button")
        assert sidebar.js("document.querySelector('#pill').getBoundingClientRect().width") == 0
        assert sidebar.js("document.querySelector('#sidebar-button').title") == "Show sidebar"
        time.sleep(0.5)
        hits = {name: browser.hit(x, y) for name, (x, y) in
                {"button": (BUTTON[0] + 14, 18), "beside the button": (220, 18), "the page": (400, 300)}.items()}
        assert hits == {"button": "client", "beside the button": "caption", "the page": "client"}, hits
        browser.screenshot(os.path.join(args.out, "hide-window.png"))

        step("2. Hidden, Ctrl+L opens the command bar in the middle of the page")
        bar = browser.page("chrome://arcla/command.html")
        key(page, "l", "KeyL", 76, ctrl=True)
        bar.wait("document.visibilityState == 'visible'", what="the bar shown")
        assert bar.js("document.documentElement.getAttribute('mode')") == "centered"
        key(bar, "Escape", "Escape", 27)
        bar.wait("document.visibilityState == 'hidden'", what="the bar closed")

        step("3. Ctrl+S shows it again, as it was")
        key(page, "s", "KeyS", 83, ctrl=True)
        page.wait(f"innerWidth == {INSIDE[0] - 256 - 8}", what="the page beside the sidebar again")
        sidebar.wait("innerWidth == 256", what="the whole sidebar")
        assert sidebar.rect("#sidebar-button") == SHOWN_BUTTON, sidebar.rect("#sidebar-button")
        assert sidebar.rect("#pill") == [8, 38, 240, 36], sidebar.rect("#pill")

        step("4. With a favorite, hiding and showing again and again keeps the browser up")
        # A favorite is one of Chromium's own pinned tabs. Its hidden strip shrinks to 8 px with the
        # sidebar, narrower than a pinned tab, and the pinned tabs' layout divided by 0 on the way.
        sidebar.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(sidebar, 'Alpha'))}, true)")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": [], "below": []}, "Alpha a favorite")
        for _ in range(5):
            key(page, "s", "KeyS", 83, ctrl=True)
            page.wait(f"innerWidth == {INSIDE[0] - 16}", what="hidden")
            assert proc.poll() is None, "the browser closed hiding the sidebar"
            key(page, "s", "KeyS", 83, ctrl=True)
            page.wait(f"innerWidth == {INSIDE[0] - 256 - 8}", what="shown")
            assert proc.poll() is None, "the browser closed showing the sidebar"

        step("5. Ctrl+S hides it; a restart brings the window back with its sidebar")
        key(page, "s", "KeyS", 83, ctrl=True)
        page.wait(f"innerWidth == {INSIDE[0] - 16}", what="hidden again")
        time.sleep(3)  # the session and the window's state are written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile, size=OUTSIDE)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        sidebar.wait("innerWidth == 256", what="the sidebar shown")
        page = browser.page(page_url("Alpha"))
        page.wait(f"innerWidth == {INSIDE[0] - 256 - 8}", what="the page beside it")

        print(f"hide test passed; screenshot in {os.path.join(args.out, 'hide-window.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
