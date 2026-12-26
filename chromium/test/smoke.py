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
        assert (x, h) == (8, cdp.ROW), (x, y, w, h)
        assert w == width - 16, (w, width)
        icon = sidebar.rect(".row.tab .icon:not([hidden])")
        assert icon[2:] == [16, 16] and icon[0] == 18, icon
        # (Waited for: the card fades in, step 5.)
        sidebar.wait("getComputedStyle(document.querySelector('.row.tab[selected]')).backgroundColor"
                     " == 'rgba(255, 255, 255, 0.7)'", what="the selected row white at 70%", timeout=5)

        step("4. A tab opened elsewhere appears as the first row under New Tab, selected")
        browser.new_tab(page_url("Second"))
        sidebar.wait("document.querySelectorAll('.row.tab').length == 2", what="two tab rows")
        sidebar.wait("document.querySelector('.row.tab .title').textContent == 'Second'", what="the new tab's title")
        assert titles(sidebar) == ["Second", "First"], titles(sidebar)
        assert sidebar.js("document.querySelector('.row.tab[selected] .title').textContent") == "Second"

        step("5. Clicking a row switches to its tab; its card fades in as the other's fades out")
        # Each frame's background of the two rows, from just before the click.
        sidebar.js("""(() => {
          const rows = [...document.querySelectorAll('.row.tab')];
          window.__fade = [];
          const t0 = performance.now();
          const tick = () => {
            window.__fade.push(rows.map(r => getComputedStyle(r).backgroundColor));
            if (performance.now() - t0 < 1500) requestAnimationFrame(tick);
          };
          tick();
        })()""")
        sidebar.click(".row.tab:not([selected])")
        sidebar.wait(
            "document.querySelector('.row.tab[selected] .title').textContent == 'First'", what="First selected"
        )
        sidebar.wait("getComputedStyle(document.querySelector('.row.tab[selected]')).backgroundColor"
                     " == 'rgba(255, 255, 255, 0.7)' && getComputedStyle(document.querySelector("
                     "'.row.tab:not([selected])')).backgroundColor == 'rgba(0, 0, 0, 0)'",
                     what="the card on First only", timeout=5)
        time.sleep(1.6)
        alphas = sidebar.js("""window.__fade.map(f => f.map(c => {
          const m = c.match(/rgba?\\(([^)]*)\\)/); const p = m ? m[1].split(',') : [];
          return p.length == 4 ? +p[3] : (p.length == 3 ? 1 : 0); }))""")
        between = lambda i: any(0.05 < a[i] < 0.65 for a in alphas)
        assert between(0) and between(1), f"no frame half way, as a fade has: {alphas}"
        assert sidebar.js("getComputedStyle(document.querySelector('.row.tab')).transitionDuration") == "0.2s, 0.2s"
        first = browser.page(page_url("First"))
        assert first.js("document.visibilityState") == "visible"

        step("6. New Tab opens the command bar over the page on screen (no tab made, as in Arc); a row's close button closes it")
        sidebar.click(".row.newtab")
        bar = browser.page("chrome://arcla/command.html")
        bar.wait("document.visibilityState == 'visible' && document.documentElement.getAttribute('mode') == 'centered'",
                 what="the command bar, centred")
        assert sidebar.js("document.querySelector('.row.tab[selected] .title')?.textContent") == "First"
        assert sorted(titles(sidebar)) == ["First", "Second"], titles(sidebar)
        blank = lambda: [t for t in browser.targets() if t.get("url") in ("chrome://newtab/", "chrome://arcla/blank.html")]
        time.sleep(0.5)
        assert not blank(), browser.targets()
        bar.js("document.querySelector('#input').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
        bar.wait("document.visibilityState == 'hidden'",
                 what="the bar closed by Esc", timeout=5)
        sidebar.click(".row.tab:not([selected])")
        sidebar.wait("document.querySelector('.row.tab[selected] .title')?.textContent == 'Second'",
                     what="Second selected")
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
        assert page_size == [client[0] - 256 - 8, client[1] - cdp.TOP - 8], (page_size, client)

        time.sleep(0.5)
        shot = browser.screenshot(os.path.join(args.out, "smoke-window.png"))

        step("8. One background behind the sidebar and around the page, in the space's colours")
        _, _, pixel = browser.pixels()
        left, top = browser.frame()
        w, h = client
        spots = {
            "the sidebar, under the rows": (128, h - 60),
            "the sidebar's bottom left corner": (6, h - 6),
            "the strip above the page": (256 + 200, cdp.STRIP_Y),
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
        assert browser.hit(*cdp.SIDEBAR_GRIP) == "caption", browser.hit(*cdp.SIDEBAR_GRIP)
        assert browser.hit(256 + 200, cdp.STRIP_Y) == "caption", browser.hit(256 + 200, cdp.STRIP_Y)
        assert browser.hit(int(row[0] + 60), int(row[1] + 16)) == "client"
        assert browser.hit(256 + 200, 300) == "client"

        step("10. The sidebar's edge drags it wider than Chromium's 400, up to half the window")
        y = client[1] // 2

        def drag_edge(x, to_x):
            if not cdp.MAC:
                browser.window_drag(x, y, to_x)
                return
            # On a Mac the edge (a handle of the sidebar's page, which holds the pointer while it is
            # dragged) is dragged with the page's own mouse events: the system's are not taken for a
            # drag unless a real button is down.
            for kind, at, held in [("mouseMoved", x, 0), ("mousePressed", x, 1),
                                   *[("mouseMoved", x + (to_x - x) * i // 10, 1) for i in range(1, 11)],
                                   ("mouseReleased", to_x, 0)]:
                sidebar.send("Input.dispatchMouseEvent", type=kind, x=at, y=y, button="left" if kind != "mouseMoved" or held else "none",
                             buttons=held, clickCount=1 if kind != "mouseMoved" else 0)
                time.sleep(0.02)

        drag_edge(253, 560)
        sidebar.wait("innerWidth > 500", what="the sidebar past 400 wide", timeout=5)
        drag_edge(sidebar.js("innerWidth") - 3, 900)
        half = client[0] // 2
        sidebar.wait(f"innerWidth >= {half - 16} && innerWidth <= {half}", what="the sidebar stopping at half the window", timeout=5)
        browser.screenshot(os.path.join(args.out, "smoke-wide-sidebar.png"))

        print(f"smoke test passed; screenshot in {shot}")
    finally:
        cdp.quit(proc, browser, profile)


if __name__ == "__main__":
    sys.exit(main())
