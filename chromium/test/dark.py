"""Light and dark in the Chromium build (docs/firefox-design.md, "Light and dark").

    py -3 dark.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Until there are spaces the window has the first one, lavender, Appearance Auto: it follows the browser,
which follows the system. Here the browser is made dark (--force-dark-mode), and everything of Arcla's is
dark with it: the window's background (the dark space's two colours, the same gradient), its buttons, the
sidebar's text, the command bar's box (#2A2A30, light text), and what pages see (prefers-color-scheme).
The light look is what every other test checks.

No real sites: the page is a data: URL.
"""

import argparse
import os
import sys

import cdp
from command import check_pixels, key, SHOWN
from smoke import hsl, mix

import base64
import math
import struct
import time
import zlib


def step(text):
    print(f"step {text}", flush=True)


def dark_background(x, y, w, h, hue=258, saturation=72):
    """The dark space's window background (applyTheme in arcla.js): linear-gradient(172deg, bg1, bg2)."""
    bg1 = hsl(hue, saturation * 0.42, 19)
    bg2 = hsl(hue + 26, saturation * 0.46, 13)
    angle = math.radians(172)
    dx, dy = math.sin(angle), -math.cos(angle)
    length = abs(w * dx) + abs(h * dy)
    along = ((x - w / 2) * dx + (y - h / 2) * dy) / length + 0.5
    return tuple(round(c) for c in mix(bg1, bg2, min(1, max(0, along))))


def png(rgb):
    """A 16x16 PNG of one colour, as a data: URL."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + bytes(rgb) * 16 for _ in range(16))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(data).decode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    page_url = "data:text/html,<title>Dusk</title><h1>Dusk</h1>"
    proc, browser, profile = cdp.launch(args.binary, args=[page_url, "--force-dark-mode"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")

        step("1. The sidebar is dark: its mode, its text near white")
        assert sidebar.js("document.documentElement.getAttribute('arcla-mode')") == "dark"
        fg = sidebar.js("getComputedStyle(document.querySelector('.row.tab .title')).color")
        want = "rgb({}, {}, {})".format(*(round(c) for c in hsl(258, 35, 96)))
        assert fg == want, (fg, want)

        step("2. The window's background is the dark space's, under the rows and around the page")
        left, top = browser.frame()
        w, h = browser.window_size()
        spots = {"the sidebar, under the rows": (128, 600),
                 "the strip above the page": (456, cdp.STRIP_Y),
                 "next to the page's top left corner (no outline there)": (266, 3),
                 "next to its bottom left corner": (262, h - 3)}
        deadline = time.time() + 3  # the window repaints once the space's look is known
        while True:
            _, _, pixel = browser.pixels()
            wrong = [(name, (x, y), want, got) for name, (x, y) in spots.items()
                     for want, got in [(dark_background(x + 0.5, y + 0.5, w, h), pixel(left + x, top + y))]
                     if not all(abs(a - b) <= 3 for a, b in zip(want, got))]
            if not wrong or time.time() > deadline:
                break
            time.sleep(0.2)
        assert not wrong, wrong

        step("3. Pages see a dark browser")
        page = browser.page(page_url)
        assert page.js("matchMedia('(prefers-color-scheme: dark)').matches") is True

        step("4. The command bar on a blank tab: a dark box, light text")
        bar = browser.page("chrome://arcla/command.html")
        # A blank tab (Ctrl+T itself makes none: its bar is over the page on screen), then Ctrl+L on it.
        browser.new_tab("chrome://arcla/blank.html")
        page = browser.page("chrome://arcla/blank.html")
        page.wait("document.readyState == 'complete'", what="the blank tab")
        if not page.js("document.hasFocus()"):
            page.send("Page.bringToFront")
        page.wait("document.hasFocus()", what="the blank tab has the keyboard")
        key(page, "l", "KeyL", 76, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        assert bar.js("document.documentElement.getAttribute('arcla-mode')") == "dark"
        assert bar.js("getComputedStyle(document.querySelector('#box')).backgroundColor") == "rgb(42, 42, 48)"
        assert bar.js("getComputedStyle(document.querySelector('#input')).color") == "rgb(242, 242, 244)"
        check_pixels(browser, [((800, cdp.TOP + 186), (42, 42, 48), "inside the box")])
        _, _, pixel = browser.pixels()
        blank = pixel(left + 800, top + 700)
        assert sum(blank) < 150, ("the blank tab under it is dark too", blank)
        browser.screenshot(os.path.join(args.out, "dark-window.png"))

        step("5. A tab's black logo is drawn light in the dark space; a white or coloured one is left as it is")
        for title, rgb in (("Black", (0, 0, 0)), ("White", (255, 255, 255)), ("Red", (220, 30, 30))):
            browser.new_tab(f"data:text/html,<title>{title}</title><link rel=icon href='{png(rgb)}'>")
        tone = ("(t => { const row = [...document.querySelectorAll('.row.tab')].find("
                "r => r.querySelector('.title').textContent === t); const img = row && row.querySelector('img.icon');"
                " return img && img.getAttribute('src') && img.complete ? [img.getAttribute('arcla-icon-tone'),"
                " getComputedStyle(img).filter] : null; })")
        for title, want, filtered in (("Black", "dark", True), ("White", "light", False), ("Red", None, False)):
            sidebar.wait(f"!!{tone}('{title}')", what=f"the {title} tab's icon drawn")
            got = sidebar.js(f"{tone}('{title}')")
            assert got[0] == want and (got[1] != "none") == filtered, (title, got)
        print(f"dark test passed; screenshot in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
