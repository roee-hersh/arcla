"""Split view in the Chromium build (docs/firefox-design.md, "Split view"; docs/firefox/19-split-view.png).

    py -3 split.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A tab dragged and held over the middle of another tab's row makes a split view with it: after a moment the row
is lit and the dragged tab shrinks into its right half, a moment later a drop makes the split. The tab held
over is on the left, the dragged one on the right and on screen. The split is one row (two halves); its two
pages are apart on the window's colour, each with its own corners, the one in use outlined in the space's
accent. A drag that only passes over a row makes none. The split row is dragged whole (above the divider it
is pinned, both tabs); separating it or closing one half leaves the tabs in place, a page each.

No real sites: the pages are data: URLs.
"""

import argparse
import colorsys
import json
import os
import sys
import time

import cdp
from drag import mouse
from smoke import window_background


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><body style='background:%23fff'><h1>{title}</h1>"


ROWS = """
(() => [...document.querySelectorAll('#rows > *')].map(e =>
  e.id == 'arcla-divider' ? '|' :
  e.matches('.row.split') ? 'split:' + [...e.querySelectorAll('.row.tab .title')].map(t => t.textContent).join('+') :
  e.matches('.row.tab') ? (e.hasAttribute('infolder') ? '  ' : '') + e.querySelector('.title').textContent :
  null).filter(x => x !== null))()
"""
SELECTED = "document.querySelector('.row.tab[selected] .title')?.textContent"


def wait_rows(sidebar, want, what):
    try:
        sidebar.wait(f"JSON.stringify({ROWS}) == {json.dumps(json.dumps(want, separators=(',', ':')))}", what=what)
    except AssertionError:
        print("rows:", sidebar.js(ROWS), flush=True)
        raise


def rect(sidebar, selector_js):
    return sidebar.js(f"(() => {{ const e = {selector_js}; if (!e) return null; "
                      "const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")


def tab_row(title):
    return ("[...document.querySelectorAll('.row.tab')].find(e => "
            f"e.querySelector('.title').textContent == {json.dumps(title)})")


def press(sidebar, x, y):
    mouse(sidebar, "mouseMoved", x, y, 0)
    mouse(sidebar, "mousePressed", x, y, 1)


def move(sidebar, x0, y0, x1, y1, steps=12, pause=0.02):
    for i in range(1, steps + 1):
        mouse(sidebar, "mouseMoved", x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps, 1)
        time.sleep(pause)


def accent():
    # The first space's (lavender) accent, as the window draws it: hsl(258 57.6% 52%).
    r, g, b = colorsys.hls_to_rgb(258 / 360, 0.52, 0.576)
    return round(r * 255), round(g * 255), round(b * 255)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, browser, profile = cdp.launch(args.binary, args=[page_url("Alpha")])
    kept = False
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        for title in ["Beta", "Gamma"]:
            browser.new_tab(page_url(title))
        wait_rows(sidebar, ["|", "Gamma", "Beta", "Alpha"], "three rows")
        w, h = browser.window_size()

        step("1. Passing over a row makes no split: the tab only moves")
        x, y, rw, rh = rect(sidebar, tab_row("Beta"))
        ax, ay, _, ah = rect(sidebar, tab_row("Alpha"))
        press(sidebar, x + rw / 2, y + rh / 2)
        move(sidebar, x + rw / 2, y + rh / 2, x + rw / 2, ay + ah + 12, steps=8, pause=0.01)
        assert not sidebar.js("!!document.querySelector('[splitting]')"), "lit while passing"
        mouse(sidebar, "mouseReleased", x + rw / 2, ay + ah + 12, 0)
        wait_rows(sidebar, ["|", "Gamma", "Alpha", "Beta"], "Beta moved below Alpha")

        step("2. Held over the middle of a row: it is lit, the dragged tab in its right half; then ready")
        x, y, rw, rh = rect(sidebar, tab_row("Gamma"))
        press(sidebar, x + rw / 2, y + rh / 2)
        move(sidebar, x + rw / 2, y + rh / 2, x + rw / 2, y + rh / 2 + 10, steps=4)
        time.sleep(0.3)  # the rows slide to their places (140 ms)
        ax, ay, aw, ah = rect(sidebar, tab_row("Alpha"))
        target_y = ay + ah / 2
        move(sidebar, x + rw / 2, y + rh / 2 + 10, x + rw / 2, target_y, steps=6)
        start = time.time()
        sidebar.wait(f"{tab_row('Alpha')}.hasAttribute('splitting')", what="Alpha lit")
        lit_after = time.time() - start
        sidebar.wait(f"{tab_row('Gamma')}.hasAttribute('halved')", what="Gamma in the right half")
        sidebar.wait(f"{tab_row('Gamma')}.hasAttribute('splitready')", what="the split ready")
        ready_after = time.time() - start
        assert 0.05 <= lit_after < ready_after <= 1.5, (lit_after, ready_after)
        time.sleep(0.2)  # the half settles (120 ms)
        gx, gy, gw, gh = rect(sidebar, tab_row("Gamma"))
        ax, ay, aw, ah = rect(sidebar, tab_row("Alpha"))  # the box, where it is shown now
        assert abs(gh - 28) <= 1 and abs(gw - (aw - 6) / 2) <= 1, (gx, gy, gw, gh, aw)
        assert abs(gx - (ax + 4 + (aw - 6) / 2)) <= 1 and abs(gy - (ay + 2)) <= 1, (gx, gy, ax, ay)
        browser.screenshot(os.path.join(args.out, "split-hold.png"))

        step("3. Dropped: one row, Alpha on the left, Gamma on screen; two pages apart, Gamma's outlined")
        mouse(sidebar, "mouseReleased", x + rw / 2, target_y, 0)
        wait_rows(sidebar, ["|", "split:Alpha+Gamma", "Beta"], "the split in Alpha's place")
        sidebar.wait(f"{SELECTED} == 'Gamma'", what="Gamma on screen")
        box = rect(sidebar, "document.querySelector('.row.split')")
        assert abs(box[2] - 240) <= 1 and abs(box[3] - cdp.ROW) <= 1, box
        alpha = browser.page("data:text/html,<title>Alpha")
        gamma = browser.page("data:text/html,<title>Gamma")
        card = w - 256 - 8
        start_w = round(0.5 * (card - 4))
        gamma.wait(f"innerWidth == {card - start_w - 4 - 4}", what="Gamma's page in the right half")
        alpha.wait(f"innerWidth == {start_w - 4}", what="Alpha's page in the left half")
        assert gamma.js("innerHeight") == h - cdp.TOP - 8 - 4, gamma.js("innerHeight")
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "split-window.png"))
        _, _, pixel = browser.pixels()
        left, top = browser.frame()

        def at(px, py):
            return pixel(left + px, top + py)

        def near(a, b, tol):
            return all(abs(p - q) <= tol for p, q in zip(a, b))

        mid = h // 2
        gap = 256 + start_w + 2
        want = window_background(gap + 0.5, mid + 0.5, w, h)
        assert near(at(gap, mid), want, 4), ("the window's colour between the pages", at(gap, mid), want)
        right_edge = 256 + start_w + 4
        assert near(at(right_edge, mid), accent(), 40), ("Gamma's outline", at(right_edge, mid), accent())
        assert near(at(right_edge + 1, mid), accent(), 40), ("Gamma's outline, 2 px", at(right_edge + 1, mid))
        assert not near(at(256, mid), accent(), 60), ("Alpha has no outline", at(256, mid))
        assert min(at(256 + 2 + 20, mid)) >= 235, ("Alpha's page", at(256 + 2 + 20, mid))
        # Each page has its own round corners: the corner pixel is the window's.
        for corner in ((256, cdp.TOP), (256 + start_w - 1, cdp.TOP), (right_edge, cdp.TOP), (w - 8 - 1, h - 8 - 1)):
            assert min(at(*corner)) < 235, ("a round corner", corner, at(*corner))
        # No card shadow: right of the pages, the window's own colour.
        sx, sy = w - 8 + 2, mid
        want = window_background(sx + 0.5, sy + 0.5, w, h)
        assert near(at(sx, sy), want, 3), ("no shadow beside a split", at(sx, sy), want)

        step("4. A click on the other half: Alpha on screen, its page outlined")
        lx, ly, lw, lh = rect(sidebar, tab_row("Alpha"))
        mouse(sidebar, "mousePressed", lx + lw / 2, ly + lh / 2, 1)
        mouse(sidebar, "mouseReleased", lx + lw / 2, ly + lh / 2, 0)
        sidebar.wait(f"{SELECTED} == 'Alpha'", what="Alpha on screen")
        time.sleep(0.5)
        _, _, pixel = browser.pixels()
        assert near(at(256, mid), accent(), 40), ("Alpha's outline", at(256, mid))
        assert not near(at(right_edge, mid), accent(), 60), ("Gamma's outline gone", at(right_edge, mid))

        step("5. The split is dragged whole: above the divider both tabs are pinned")
        bx, by, bw, bh = rect(sidebar, "document.querySelector('.row.split')")
        dx, dy, dw, dh = rect(sidebar, "document.querySelector('#arcla-divider')")
        press(sidebar, bx + bw / 2, by + bh / 2)
        move(sidebar, bx + bw / 2, by + bh / 2, bx + bw / 2, dy + 3)
        time.sleep(0.25)
        mouse(sidebar, "mouseReleased", bx + bw / 2, dy + 3, 0)
        wait_rows(sidebar, ["split:Alpha+Gamma", "|", "Beta"], "the split pinned")

        step("6. Separate Split View: two pinned rows in its place, a page each")
        split_tab = sidebar.js(f"{tab_row('Alpha')}.dataset.id.split(':')[0]")
        sidebar.js(f"arcla.top.handler.separateSplit({json.dumps(split_tab)})")
        wait_rows(sidebar, ["Alpha", "Gamma", "|", "Beta"], "two pinned rows")
        alpha.wait(f"innerWidth == {card}", what="Alpha's page the whole card")

        step("7. Closing one half of a split leaves the other a row of its own")
        x, y, rw, rh = rect(sidebar, tab_row("Beta"))
        ax, ay, aw, ah = rect(sidebar, tab_row("Gamma"))
        press(sidebar, x + rw / 2, y + rh / 2)
        # A hand's pace: a row's height in about ten moves.
        move(sidebar, x + rw / 2, y + rh / 2, x + rw / 2, ay + ah / 2, steps=40, pause=0.01)
        sidebar.wait(f"{tab_row('Beta')}.hasAttribute('splitready')", what="the split ready")
        mouse(sidebar, "mouseReleased", x + rw / 2, ay + ah / 2, 0)
        wait_rows(sidebar, ["Alpha", "split:Gamma+Beta", "|"], "a pinned split, as Gamma was")
        sidebar.js(f"{tab_row('Beta')}.querySelector('.close').click()")
        wait_rows(sidebar, ["Alpha", "Gamma", "|"], "Gamma alone")
        gamma.wait(f"innerWidth == {card}", what="Gamma's page the whole card")

        step("8. A tab dragged out over the page: the half under the pointer is offered; dropped, it is a split")
        browser.new_tab(page_url("Delta"))
        wait_rows(sidebar, ["Alpha", "Gamma", "|", "Delta"], "Delta on screen")
        sidebar.wait(f"{SELECTED} == 'Delta'", what="Delta on screen")
        x, y, rw, rh = rect(sidebar, tab_row("Gamma"))
        press(sidebar, x + rw / 2, y + rh / 2)
        over_x, over_y = 256 + card * 3 // 4, h // 2
        move(sidebar, x + rw / 2, y + rh / 2, over_x, over_y, steps=16)
        sidebar.wait(f"{tab_row('Gamma')}.hasAttribute('pageoffered')", what="a split offered on the page")
        assert sidebar.js(f"getComputedStyle({tab_row('Gamma')}).opacity") == "0.45"
        wait_rows(sidebar, ["Alpha", "Gamma", "|", "Delta"], "the rows in their places")
        time.sleep(0.4)  # in over 160 ms
        browser.screenshot(os.path.join(args.out, "split-page.png"))
        _, _, pixel = browser.pixels()
        lit = tuple(round(255 * 0.8 + c * 0.2) for c in accent())
        assert near(at(256 + card - 40, h - 100), lit, 6), ("the right half lit", at(256 + card - 40, h - 100), lit)
        assert min(at(256 + 40, h - 100)) >= 245, ("the left half not", at(256 + 40, h - 100))
        # Across to the other half.
        move(sidebar, over_x, over_y, 256 + card // 4, over_y, steps=6)
        time.sleep(0.4)
        _, _, pixel = browser.pixels()
        assert near(at(256 + 40, h - 100), lit, 6), ("the left half lit", at(256 + 40, h - 100), lit)
        move(sidebar, 256 + card // 4, over_y, over_x, over_y, steps=6)
        time.sleep(0.4)
        mouse(sidebar, "mouseReleased", over_x, over_y, 0)
        wait_rows(sidebar, ["Alpha", "|", "split:Delta+Gamma"], "the split in Delta's place, Gamma on the right")
        sidebar.wait(f"{SELECTED} == 'Gamma'", what="Gamma on screen")
        gamma.wait(f"innerWidth == {card - start_w - 4 - 4}", what="Gamma's page in the right half")
        time.sleep(0.3)
        _, _, pixel = browser.pixels()
        assert min(at(256 + 40, h - 100)) >= 245, ("nothing left over the page", at(256 + 40, h - 100))

        step("9. A split is kept through a restart, in its place")
        ids = [sidebar.js(f"{tab_row(t)}.dataset.id.split(':')[0]") for t in ("Alpha", "Delta")]
        sidebar.js(f"arcla.top.handler.separateSplit({json.dumps(ids[1])})")
        wait_rows(sidebar, ["Alpha", "|", "Delta", "Gamma"], "Delta and Gamma apart")
        sidebar.js(f"arcla.top.handler.makeSplit({json.dumps(ids[0])}, {json.dumps(ids[1])})")
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "Gamma"], "a pinned split")
        time.sleep(3)  # the session is written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "Gamma"], "the split again")

        step("10. The + menu's New Split, as in Arc: the tab on screen and a new blank half, the bar over it")
        menu_open = "document.querySelector('#arcla-add-menu').matches(':popover-open')"
        item = "document.querySelector('#arcla-add-menu [data-item=split]')"
        x, y, rw, rh = rect(sidebar, tab_row("Gamma"))
        press(sidebar, x + rw / 2, y + rh / 2)
        mouse(sidebar, "mouseReleased", x + rw / 2, y + rh / 2, 0)
        sidebar.wait(f"{SELECTED} == 'Gamma'", what="Gamma on screen")
        sidebar.click("#arcla-add-space")
        sidebar.wait(menu_open, what="the + menu")
        assert sidebar.js(f"{item}.getAttribute('aria-disabled')") is None, "New Split greyed for a single tab"
        sidebar.click("#arcla-add-menu [data-item=split]")
        bar = browser.page("chrome://arcla/command.html")
        bar.wait("document.visibilityState == 'visible' && document.activeElement?.id == 'input'",
                 what="the command bar over the new half, with the keyboard")
        # The blank half is no row until a page loads in it (as a blank tab).
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Gamma"], "Gamma in a split")
        blank = browser.page("chrome://arcla/blank.html")
        assert blank.js("document.visibilityState") == "visible", "the blank half is not on screen"
        browser.screenshot(os.path.join(args.out, "split-new.png"))
        blank.send("Page.navigate", url=page_url("Epsilon"))
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Gamma+Epsilon"], "Epsilon in the right half")
        sidebar.wait(f"{SELECTED} == 'Epsilon'", what="Epsilon on screen")
        # In a split already: New Split is greyed.
        sidebar.click("#arcla-add-space")
        sidebar.wait(menu_open, what="the + menu")
        assert sidebar.js(f"{item}.getAttribute('aria-disabled')") == "true", "New Split not greyed in a split"
        sidebar.js("document.querySelector('#arcla-add-menu').hidePopover()")

        print(f"split test passed; screenshots in {args.out}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
