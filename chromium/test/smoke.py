"""Milestone 1 of the Chromium port: the window has Arcla's sidebar and it shows the tabs, live.

    py -3 smoke.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

No real sites: the pages are data: URLs.
"""

import argparse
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
        assert titles(sidebar) == ["First"], titles(sidebar)

        step("2. It is 256 wide at the window's left edge, full height, in the space's colour")
        width, height = sidebar.js("[innerWidth, innerHeight]")
        client = browser.window_size()
        # The strip is 256; its last few pixels are the edge that resizes it.
        assert 244 <= width <= 256, width
        assert height >= client[1] - 2, (height, client)
        background = sidebar.js("getComputedStyle(document.body).backgroundImage")
        assert "207, 194, 242" in background, background  # #CFC2F2 at the top

        step("3. Rows are to the design: 32 high, 8 from the sides, icon 16, selected row white at 70%")
        x, y, w, h = sidebar.rect(".row.tab")
        assert (x, h) == (8, 32), (x, y, w, h)
        assert w == width - 16, (w, width)
        icon = sidebar.rect(".row.tab .icon")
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

        step("6. New Tab opens a tab; its close button closes it")
        sidebar.click(".row.newtab")
        sidebar.wait("document.querySelectorAll('.row.tab').length == 3", what="three tab rows")
        sidebar.wait("document.querySelector('.row.tab').hasAttribute('selected')", what="the new tab selected")
        sidebar.click(".row.tab[selected] .close")
        sidebar.wait("document.querySelectorAll('.row.tab').length == 2", what="two tab rows again")
        assert sorted(titles(sidebar)) == ["First", "Second"], titles(sidebar)

        step("7. No tab strip and no toolbar of Chromium's: the page starts at the sidebar's edge")
        page = browser.page(page_url("First"))
        page_width = page.js("innerWidth")
        assert page_width <= client[0] - 244, (page_width, client)

        time.sleep(0.5)
        shot = browser.screenshot(os.path.join(args.out, "smoke-window.png"))
        print(f"smoke test passed; screenshot in {shot}")
    finally:
        cdp.quit(proc, browser, profile)


if __name__ == "__main__":
    sys.exit(main())
