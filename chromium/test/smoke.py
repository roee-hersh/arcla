"""Milestone 1 of the Chromium port: the window has Arcla's sidebar and it shows the tabs, live.

    py -3 smoke.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

No real sites: the pages are data: URLs.
"""

import argparse
import math
import os
import sys
import time

import cdp


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


def titles(sidebar):
    return sidebar.js("[...document.querySelectorAll('.row.tab .title')].map(e => e.textContent)")


def hsl(h, s, l):
    s, l = s / 100, l / 100
    a = s * min(l, 1 - l)

    def channel(n):
        k = (n + h / 30) % 12
        return 255 * (l - a * max(-1, min(k - 3, 9 - k, 1)))

    return channel(0), channel(8), channel(4)


def mix(a, b, amount):
    return tuple(x + (y - x) * amount for x, y in zip(a, b))


def window_background(x, y, w, h, hue=258, saturation=72):
    """The colour the Firefox build's window background has at (x, y) of a w by h window.

    Its rule, from arcla.css ("The design"), for a light space, bg1 and bg2 as arcla.js's applyTheme makes them:

        linear-gradient(172deg, bg1, bg2)
    """
    bg1 = hsl(hue, saturation * 0.9, 85)
    bg2 = hsl(hue + 28, saturation * 0.9, 84)
    angle = math.radians(172)
    dx, dy = math.sin(angle), -math.cos(angle)
    length = abs(w * dx) + abs(h * dy)
    along = ((x - w / 2) * dx + (y - h / 2) * dy) / length + 0.5
    return tuple(round(c) for c in mix(bg1, bg2, min(1, max(0, along))))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, browser, profile = cdp.launch(args.binary, args=[page_url("First")])
    try:
        step("1. The sidebar page is in the window and has drawn its rows")
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        sidebar.wait("document.querySelectorAll('.row.tab').length == 1", what="one tab row")
        # The row follows the tab: its title is the address until the page has one.
        sidebar.wait("document.querySelector('.row.tab .title').textContent == 'First'", what="the tab's title")

        step("2. It is 256 wide at the window's left edge, full height")
        width, height = sidebar.js("[innerWidth, innerHeight]")
        client = browser.window_size()
        # The strip is 256; its last few pixels are the edge that resizes it.
        assert 244 <= width <= 256, width
        assert height >= client[1] - 2, (height, client)
        # The page has no background of its own: the window's shows through (step 8 looks at it).
        background = sidebar.js("getComputedStyle(document.body).backgroundImage")
        assert background == "none", background

        step("3. Rows are to the design: 32 high, 8 from the sides, icon 16, selected row white at 70%")
        x, y, w, h = sidebar.rect(".row.tab")
        assert (x, h) == (8, 32), (x, y, w, h)
        assert w == width - 16, (w, width)
        icon = sidebar.rect(".row.tab .icon:not([hidden])")
        assert icon[2:] == [16, 16] and icon[0] == 18, icon
        selected = sidebar.js("getComputedStyle(document.querySelector('.row.tab[selected]')).backgroundColor")
        assert selected == "rgba(255, 255, 255, 0.7)", selected

        step("4. A tab opened elsewhere appears as the first row under New Tab, selected")
        browser.new_tab(page_url("Second"))
        sidebar.wait("document.querySelectorAll('.row.tab').length == 2", what="two tab rows")
        sidebar.wait("document.querySelector('.row.tab .title').textContent == 'Second'", what="the new tab's title")
        assert titles(sidebar) == ["Second", "First"], titles(sidebar)
        assert sidebar.js("document.querySelector('.row.tab[selected] .title').textContent") == "Second"

        step("5. Clicking a row switches to its tab")
        sidebar.click(".row.tab:not([selected])")
        sidebar.wait(
            "document.querySelector('.row.tab[selected] .title').textContent == 'First'", what="First selected"
        )
        first = browser.page(page_url("First"))
        assert first.js("document.visibilityState") == "visible"

        step("6. New Tab opens a blank tab with the command bar over it (no row); a row's close button closes it")
        sidebar.click(".row.newtab")
        bar = browser.page("chrome://arcla/command.html")
        bar.wait("document.visibilityState == 'visible' && document.documentElement.getAttribute('mode') == 'centered'",
                 what="the command bar, centred")
        sidebar.wait("!document.querySelector('.row.tab[selected]')", what="the blank tab on screen, no row for it")
        assert sorted(titles(sidebar)) == ["First", "Second"], titles(sidebar)
        blank = lambda: [t for t in browser.targets() if t.get("url") in ("chrome://newtab/", "chrome://arcla/blank.html")]
        end = time.time() + 10
        while not blank() and time.time() < end:
            time.sleep(0.1)
        assert len(blank()) == 1, browser.targets()
        time.sleep(0.5)
        sidebar.click(".row.tab:not([selected])")  # leaving the blank tab closes it
        sidebar.wait("!!document.querySelector('.row.tab[selected]')", what="a row selected again")
        sidebar.click(".row.tab[selected] .close")
        sidebar.wait("document.querySelectorAll('.row.tab').length == 1", what="one tab row left")
        browser.new_tab(page_url("Second"))
        sidebar.wait("JSON.stringify([...document.querySelectorAll('.row.tab .title')].map(e => e.textContent).sort())"
                     " == '[\"First\",\"Second\"]'", what="two tab rows again, First and Second")

        step("7. No tab strip and no toolbar of Chromium's: the page starts at the sidebar's edge")
        page = browser.page(page_url("First"))
        page_width = page.js("innerWidth")
        assert page_width <= client[0] - 244, (page_width, client)
        # A card: 36 under the window's top (the strip with the window's buttons), 8 from its right and bottom.
        page_size = page.js("[innerWidth, innerHeight]")
        assert page_size == [client[0] - 256 - 8, client[1] - 36 - 8], (page_size, client)

        time.sleep(0.5)
        shot = browser.screenshot(os.path.join(args.out, "smoke-window.png"))

        step("8. One background behind the sidebar and around the page, in the space's colours")
        _, _, pixel = browser.pixels()
        left, top = browser.frame()
        w, h = client
        spots = {
            "the sidebar, under the rows": (128, h - 60),
            "the sidebar's bottom left corner": (6, h - 6),
            "the strip above the page": (256 + 200, 18),
            "right of the page": (w - 4, h // 2),
            "far under the page's middle (out of its shadow's reach)": (256 + (w - 256) // 2, h - 1),
        }
        for name, (x, y) in spots.items():
            want, got = window_background(x + 0.5, y + 0.5, w, h), pixel(left + x, top + y)
            assert all(abs(a - b) <= 3 for a, b in zip(want, got)), (name, (x, y), want, got)
        # The page is a card with a soft shadow (0 2px 10px, black at 12%): under it, 4 px down, the
        # background is a little darker; above it, at the strip's middle, not at all (checked above).
        x, y = 256 + (w - 256) // 2, h - 4
        want, got = window_background(x + 0.5, y + 0.5, w, h), pixel(left + x, top + y)
        dark = 1 - sum(got) / sum(want)
        assert 0.01 <= dark <= 0.10, ("the page's shadow under it", (x, y), want, got, dark)

        step("9. The sidebar's top row and the strip above the page move the window; rows and the page do not")
        row = sidebar.rect(".row.tab")
        assert browser.hit(128, 18) == "caption", browser.hit(128, 18)
        assert browser.hit(256 + 200, 18) == "caption", browser.hit(256 + 200, 18)
        assert browser.hit(int(row[0] + 60), int(row[1] + 16)) == "client"
        assert browser.hit(256 + 200, 300) == "client"

        print(f"smoke test passed; screenshot in {shot}")
    finally:
        cdp.quit(proc, browser, profile)


if __name__ == "__main__":
    sys.exit(main())
