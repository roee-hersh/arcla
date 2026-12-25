"""Split view in the Chromium build (docs/firefox-design.md, "Split view"; docs/firefox/19-split-view.png).

    py -3 split.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A tab dragged and held over the middle of another tab's row makes a split view with it: after a moment the row
is lit and the dragged tab shrinks into its right half, a moment later a drop makes the split. The tab held
over is on the left, the dragged one on the right and on screen. The split is one row (two halves); its two
pages are apart on the window's colour, each with its own corners, the one in use outlined in the space's
accent. A drag that only passes over a row makes none. The split row is dragged whole (above the divider it
is pinned, both tabs); separating it or closing one half leaves the tabs in place, a page each.

As in Arc, a split holds up to four pages, all side by side or all stacked: Add Split View (Control+Shift+=)
adds a blank page to it with the bar over it, and a fifth is refused; a tab dropped on the page's edge joins
it on that side; Close this Split Pane (Control+Shift+-) closes the page in use, Separate Page from Split
View takes one out, and Convert to Horizontal / Vertical Split View stacks the pages or puts them side by
side. A split of four is kept through a restart.

No real sites: the pages are data: URLs.
"""

import argparse
import colorsys
import json
import os
import sys
import time

import cdp
from command import HIDDEN, SHOWN, type_in
from command import ROWS as BAR_ROWS
from command import key as bar_key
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


def split_key(page, sign):
    """Control+Shift+= (Add Split View) or Control+Shift+- (Close this Split Pane) in a page, sent as
    the keyboard would (CDP input only)."""
    key, code, vk = {"=": ("+", "Equal", 187), "-": ("_", "Minus", 189)}[sign]
    for kind in ("rawKeyDown", "keyUp"):
        try:
            page.key_event(type=kind, key=key, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk,
                           modifiers=2 | 8)
        except ConnectionError:
            # Close this Split Pane closed the page the key was sent to, before it answered.
            if sign != "-":
                raise
            return


def blank_pages(browser):
    return [t for t in browser.targets() if t.get("url", "").startswith("chrome://arcla/blank.html")]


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

        def pages(titles):
            return {t: browser.page(f"data:text/html,<title>{t}") for t in titles}

        def widths(tabs):
            return [p.js("innerWidth") for p in tabs.values()]

        def heights(tabs):
            return [p.js("innerHeight") for p in tabs.values()]

        def wait_panes(tabs, count, stacked=False, what="the panes"):
            """Equal panes, the window's colour 4 px between them, each page 2 px in for its outline."""
            whole = (h - cdp.TOP - 8) if stacked else card
            want = (whole - 4 * (count - 1)) / count - 4
            end = time.time() + 5
            while True:
                got = heights(tabs) if stacked else widths(tabs)
                if all(abs(g - want) <= 2 for g in got):
                    break
                assert time.time() < end, (what, got, want)
                time.sleep(0.1)
            other = widths(tabs) if stacked else heights(tabs)
            full = card - 4 if stacked else h - cdp.TOP - 8 - 4
            assert all(abs(o - full) <= 1 for o in other), (what, other, full)

        def add_pane(on, title, rows, what):
            before = len(blank_pages(browser))
            split_key(on, "=")
            bar = browser.page("chrome://arcla/command.html")
            bar.wait("document.visibilityState == 'visible' && document.activeElement?.id == 'input'",
                     what=f"the command bar over the new pane ({what})")
            end = time.time() + 5
            while len(blank_pages(browser)) <= before:
                assert time.time() < end, f"no blank pane ({what})"
                time.sleep(0.05)
            blank = browser.page("chrome://arcla/blank.html")
            blank.wait("document.visibilityState == 'visible'", what=f"the blank pane on screen ({what})")
            blank.send("Page.navigate", url=page_url(title))
            wait_rows(sidebar, rows, what)
            sidebar.wait(f"{SELECTED} == {json.dumps(title)}", what=f"{title} on screen")
            if bar.js(SHOWN):
                bar_key(bar, "Escape", "Escape", 27)
                bar.wait(HIDDEN, what=f"the bar closed ({what})")

        def run_action(typed, title):
            """An action in the command bar by name, Enter to do it (as command.py)."""
            sidebar.click("#pill")
            bar = browser.page("chrome://arcla/command.html")
            bar.wait(SHOWN, what="the bar shown")
            bar.wait("document.querySelector('#input').value.startsWith('data:')", what="the address in the bar")
            type_in(bar, typed)
            try:
                bar.wait(f"(() => {{ const r = {BAR_ROWS}; return r.length && r[0][0] == 'action'"
                         f" && r[0][1] == {json.dumps(title)}; }})()", what=f"{title} first for {typed!r}")
            except AssertionError:
                print("rows:", bar.js(BAR_ROWS), flush=True)
                raise
            bar_key(bar, "Enter", "Enter", 13)
            bar.wait(HIDDEN, what=f"the bar closed after {title}")

        step("11. Add Split View (Control+Shift+=), as in Arc: a third pane, blank, the bar over it")
        epsilon = browser.page("data:text/html,<title>Epsilon")
        add_pane(epsilon, "Zeta", ["split:Alpha+Delta", "|", "split:Gamma+Epsilon+Zeta"], "three panes")
        three = pages(["Gamma", "Epsilon", "Zeta"])
        wait_panes(three, 3, what="three pages side by side")
        box = rect(sidebar, "document.querySelectorAll('.row.split')[1]")
        halves = sidebar.js("[...document.querySelectorAll('.row.split')[1].children].map(e => "
                            "Math.round(e.getBoundingClientRect().width))")
        assert len(halves) == 3 and max(halves) - min(halves) <= 1, halves
        assert abs(box[2] - 240) <= 1 and abs(box[3] - cdp.ROW) <= 1, box
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "split-three.png"))

        step("12. And a fourth: four pages side by side")
        add_pane(three["Zeta"], "Eta", ["split:Alpha+Delta", "|", "split:Gamma+Epsilon+Zeta+Eta"], "four panes")
        four = pages(["Gamma", "Epsilon", "Zeta", "Eta"])
        wait_panes(four, 4, what="four pages side by side")
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "split-four.png"))

        step("13. A fifth is refused: no blank pane, the split as it was")
        before = len(blank_pages(browser))
        split_key(four["Eta"], "=")
        time.sleep(1.5)
        assert len(blank_pages(browser)) == before, blank_pages(browser)
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Gamma+Epsilon+Zeta+Eta"], "still four")
        wait_panes(four, 4, what="still four pages")
        # Nor offered in the command bar.
        sidebar.click("#pill")
        bar = browser.page("chrome://arcla/command.html")
        bar.wait(SHOWN, what="the bar shown")
        type_in(bar, "add split")
        time.sleep(0.5)
        offered = [r[1] for r in bar.js(BAR_ROWS) if r[0] == "action"]
        assert "Add Split View" not in offered, offered
        bar_key(bar, "Escape", "Escape", 27)
        bar.wait(HIDDEN, what="the bar closed")

        step("14. A split of four is kept through a restart")
        time.sleep(3)  # the session is written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Gamma+Epsilon+Zeta+Eta"], "the four again")
        x, y, rw, rh = rect(sidebar, tab_row("Eta"))
        mouse(sidebar, "mousePressed", x + rw / 2, y + rh / 2, 1)
        mouse(sidebar, "mouseReleased", x + rw / 2, y + rh / 2, 0)
        sidebar.wait(f"{SELECTED} == 'Eta'", what="Eta on screen")
        four = pages(["Gamma", "Epsilon", "Zeta", "Eta"])
        wait_panes(four, 4, what="four pages after the restart")

        step("15. Convert to Horizontal Split View: the four stacked")
        run_action("convert to horiz", "Convert to Horizontal Split View")
        wait_panes(four, 4, stacked=True, what="four pages stacked")
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "split-stacked.png"))

        step("16. Close this Split Pane (Control+Shift+-): the page in use closes, the other three stay a split")
        split_key(four["Eta"], "-")
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Gamma+Epsilon+Zeta"], "three left")
        sidebar.wait(f"{SELECTED} == 'Zeta'", what="the pane before it on screen")
        three = pages(["Gamma", "Epsilon", "Zeta"])
        wait_panes(three, 3, stacked=True, what="three pages stacked")

        step("17. Separate Page from Split View: Epsilon comes out, a row after the split")
        tab_id = sidebar.js(f"{tab_row('Epsilon')}.dataset.id.split(':')[0]")
        sidebar.js(f"arcla.top.handler.separateSplit({json.dumps(tab_id)})")
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Gamma+Zeta", "Epsilon"], "Epsilon apart")
        two = pages(["Gamma", "Zeta"])
        wait_panes(two, 2, stacked=True, what="two pages stacked")

        step("18. Convert to Vertical Split View: side by side again")
        run_action("convert to vert", "Convert to Vertical Split View")
        wait_panes(two, 2, what="two pages side by side")

        step("19. A tab dropped on the page's left edge joins the split there")
        x, y, rw, rh = rect(sidebar, tab_row("Epsilon"))
        press(sidebar, x + rw / 2, y + rh / 2)
        over_x, over_y = 256 + 30, h // 2
        move(sidebar, x + rw / 2, y + rh / 2, over_x, over_y, steps=16)
        sidebar.wait(f"{tab_row('Epsilon')}.hasAttribute('pageoffered')", what="the split offered on the page")
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "split-join.png"))
        mouse(sidebar, "mouseReleased", over_x, over_y, 0)
        wait_rows(sidebar, ["split:Alpha+Delta", "|", "split:Epsilon+Gamma+Zeta"], "Epsilon on the left")
        sidebar.wait(f"{SELECTED} == 'Epsilon'", what="Epsilon on screen")
        wait_panes(pages(["Epsilon", "Gamma", "Zeta"]), 3, what="three pages side by side again")

        print(f"split test passed; screenshots in {args.out}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
