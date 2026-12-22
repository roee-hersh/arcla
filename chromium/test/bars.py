"""Chromium's bars over the page (infobars) in the Chromium build: in the page's card, at its top, as Firefox's
notification bars are in the Firefox build.

    py -3 bars.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

The bar is the card's top: 36 under the window's top, as wide as the page, with the card's rounded top corners
and inside its shadow; the page starts under it. Closed, the page is the whole card again. The bar shown is
Chromium's own "controlled by automated test software" (--enable-automation), which every test run may show.
"""

import argparse
import os
import sys
import time

import cdp
from smoke import window_background


def step(text):
    print(f"step {text}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    page_url = "data:text/html,<title>Alpha</title><body style='background:%23fff'>"
    proc, browser, profile = cdp.launch(args.binary, args=["--enable-automation", page_url])
    try:
        page = browser.page("data:")
        page.wait("document.title == 'Alpha'", what="the page")
        w, h = browser.window_size()

        step("1. The bar is the card's top; the page starts under it")
        bar = page.wait(f"innerHeight < {h - cdp.TOP - 8} && {h - cdp.TOP - 8} - innerHeight", what="a bar over the page")
        assert 30 <= bar <= 90, bar
        assert page.js("innerWidth") == w - 256 - 8, page.js("innerWidth")
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "bars-window.png"))
        _, _, pixel = browser.pixels()
        left, top = browser.frame()

        def at(x, y):
            return pixel(left + x, top + y)

        def background(x, y):
            want, got = window_background(x + 0.5, y + 0.5, w, h), at(x, y)
            return all(abs(a - b) <= 4 for a, b in zip(want, got)), want, got

        def light(x, y):
            return min(at(x, y)) >= 235

        # The strip above the card is the window's background; the bar is light from its first row of pixels.
        for x in (256 + 200, w // 2, w - 60):  # (the card starts at the sidebar's edge)
            ok, want, got = background(x, cdp.TOP - 6)
            assert ok, ("the strip above the bar", x, want, got)
            assert light(x, cdp.TOP + 1), ("the bar's top row", x, at(x, cdp.TOP + 1))
        # Its top corners are the card's (10): the corner pixel itself is the window's, a little in is the bar.
        for name, corner, inside in (("left", (256, cdp.TOP), (256 + 10, cdp.TOP + 10)),
                                     ("right", (w - 8 - 1, cdp.TOP), (w - 8 - 11, cdp.TOP + 10))):
            assert not light(*corner), (f"the bar's top {name} corner is round", corner, at(*corner))
            assert light(*inside), (f"the bar inside its top {name} corner", inside, at(*inside))
        # In the card's shadow: just right of the bar, the background is a little darker.
        x, y = w - 8 + 1, cdp.TOP + bar // 2
        want, got = window_background(x + 0.5, y + 0.5, w, h), at(x, y)
        dark = 1 - sum(got) / sum(want)
        assert 0.01 <= dark <= 0.25, ("the card's shadow beside the bar", (x, y), want, got, dark)

        # The strip above moves the window; the bar is the page's, not the strip's.
        assert browser.hit(w // 2, cdp.STRIP_Y) == "caption", browser.hit(w // 2, cdp.STRIP_Y)
        assert browser.hit(w // 2, cdp.TOP + 4) == "client", browser.hit(w // 2, cdp.TOP + 4)

        step("2. Its close button closes it: the page is the whole card again, with its own round corners")
        browser.window_click(w - 8 - 30, cdp.TOP + bar // 2)
        page.wait(f"innerHeight == {h - cdp.TOP - 8}", what="the bar closed")
        time.sleep(0.5)
        _, _, pixel = browser.pixels()
        assert not light(256, cdp.TOP), ("the page's top left corner is round", at(256, cdp.TOP))
        assert light(256 + 10, cdp.TOP + 10)

        print(f"bars test passed; screenshot in {os.path.join(args.out, 'bars-window.png')}")
    finally:
        cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
