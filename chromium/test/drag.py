"""Dragging a tab row in the Chromium build's sidebar (docs/firefox-design.md, "Dragging a tab").

    py -3 drag.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

While a row is dragged it is lifted and follows the pointer, and the other rows part live to show the place
it will land in. Let go: below the divider it is a loose tab at that place, above it a pinned row, on a
folder (its name row or between its rows) in the folder, over the favorites a favorite. Escape puts
everything back. The drop is not a click: the tab on screen stays.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys
import time

import cdp
from folders import ROWS, type_name, wait_rows


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


def row_rect(sidebar, title):
    return sidebar.js(
        "(() => { const e = [...document.querySelectorAll('.row')].find(e => "
        f"e.querySelector('.title')?.textContent == {json.dumps(title)}); if (!e) return null; "
        "const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")


def mouse(sidebar, kind, x, y, buttons):
    sidebar.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left" if kind != "mouseMoved" else
                 ("left" if buttons else "none"), buttons=buttons, clickCount=1 if kind != "mouseMoved" else 0)


def press_and_move(sidebar, title, to_y, to_x=None):
    """Presses on the row and moves the pointer to (to_x, to_y) in steps, still pressed."""
    x, y, w, h = row_rect(sidebar, title)
    x0, y0 = x + w / 2, y + h / 2
    x1 = x0 if to_x is None else to_x
    mouse(sidebar, "mouseMoved", x0, y0, 0)
    mouse(sidebar, "mousePressed", x0, y0, 1)
    for i in range(1, 13):
        mouse(sidebar, "mouseMoved", x0 + (x1 - x0) * i / 12, y0 + (to_y - y0) * i / 12, 1)
        time.sleep(0.02)
    time.sleep(0.25)  # the rows slide aside (140 ms)
    return x1, to_y


def drag(sidebar, title, to_y, to_x=None):
    x1, y1 = press_and_move(sidebar, title, to_y, to_x)
    mouse(sidebar, "mouseReleased", x1, y1, 0)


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
        for title in ["Beta", "Gamma"]:
            browser.new_tab(page_url(title))
        wait_rows(sidebar, ["|", "Gamma", "Beta", "Alpha"], "three rows")
        selected = "document.querySelector('.row.tab[selected] .title')?.textContent"
        assert sidebar.js(selected) == "Gamma"

        step("1. Lifted and followed; the rows part live to open the place it will land in")
        gamma = row_rect(sidebar, "Gamma")
        press_and_move(sidebar, "Alpha", gamma[1] + 4)
        state = sidebar.js("""(() => {
          const t = title => [...document.querySelectorAll('.row')].find(e => e.querySelector('.title')?.textContent == title);
          return {lifted: t('Alpha').hasAttribute('dragging'), gamma: t('Gamma').style.transform,
                  beta: t('Beta').style.transform, newtab: document.querySelector('#rows > :nth-child(2)').style.transform};
        })()""")
        assert state == {"lifted": True, "gamma": f"translateY({cdp.ROW_STEP}px)", "beta": f"translateY({cdp.ROW_STEP}px)", "newtab": ""}, state
        pin = "getComputedStyle(document.querySelector('#arcla-divider'), '::after').content"
        assert sidebar.js(pin) == '"Pin"', sidebar.js(pin)
        browser.screenshot(os.path.join(args.out, "drag-lifted.png"))

        step("2. Let go there: Alpha is the first row under New Tab; the tab on screen stays")
        mouse(sidebar, "mouseReleased", gamma[0] + gamma[2] / 2, gamma[1] + 4, 0)
        wait_rows(sidebar, ["|", "Alpha", "Gamma", "Beta"], "Alpha first")
        sidebar.wait("![...document.querySelectorAll('#rows > *')].some(e => e.style.transform)",
                     what="no row left moved")
        assert sidebar.js(selected) == "Gamma", "the drop was taken as a click"

        step("3. Escape while dragging puts everything back")
        divider = sidebar.rect("#arcla-divider")
        assert sidebar.js(pin) == "none", "the Pin slot is there only while a drag is on"
        press_and_move(sidebar, "Beta", divider[1] + divider[3] / 2)
        assert sidebar.js(pin) == "none", "over the Pin slot the row is drawn in its place"
        shot = sidebar.js("document.querySelector('#arcla-divider').style.transform")
        assert shot == f"translateY({cdp.ROW_STEP}px)", shot
        sidebar.key_event(type="rawKeyDown", key="Escape", code="Escape",
                     windowsVirtualKeyCode=27)
        sidebar.wait("!document.querySelector('#rows').hasAttribute('dragging')", what="the drag over")
        mouse(sidebar, "mouseReleased", 120, divider[1] + divider[3] / 2, 0)
        time.sleep(0.5)
        assert sidebar.js(ROWS) == ["|", "Alpha", "Gamma", "Beta"], sidebar.js(ROWS)

        step("4. Above the divider it is a pinned row")
        drag(sidebar, "Beta", divider[1] + 3)
        wait_rows(sidebar, ["Beta", "|", "Alpha", "Gamma"], "Beta pinned")
        assert sidebar.js("[...window.arcla.sidebar.pinnedRows_].length") == 1

        step("5. On a folder's name row it goes into the folder; the folder opens")
        sidebar.js("document.querySelector('#arcla-new-folder').click()")
        type_name(sidebar, "Work")
        wait_rows(sidebar, ["folder:Work+", "Beta", "|", "Alpha", "Gamma"], "the folder Work")
        sidebar.js("document.querySelector('.row.folder').click()")
        wait_rows(sidebar, ["folder:Work", "Beta", "|", "Alpha", "Gamma"], "Work closed")
        folder = sidebar.rect(".row.folder")
        drag(sidebar, "Gamma", folder[1] + folder[3] / 2)
        wait_rows(sidebar, ["folder:Work+", "  Gamma", "Beta", "|", "Alpha"], "Gamma in Work")

        step("6. Between a folder's rows, into the folder at that place; out of it, below the divider")
        gamma = row_rect(sidebar, "Gamma")
        # On a Mac (rows 39 high) the pointer goes into Gamma's top edge: 6 down, Alpha would stay
        # below it.
        drag(sidebar, "Alpha", gamma[1] + (2 if cdp.MAC else 6))
        wait_rows(sidebar, ["folder:Work+", "  Alpha", "  Gamma", "Beta", "|"], "Alpha first in Work")
        divider = sidebar.rect("#arcla-divider")
        drag(sidebar, "Gamma", divider[1] + 70)
        wait_rows(sidebar, ["folder:Work+", "  Alpha", "Beta", "|", "Gamma"], "Gamma loose again")

        step("7. Over the favorites it is a favorite")
        top = sidebar.js("document.querySelector('#rows').getBoundingClientRect().top")
        drag(sidebar, "Beta", top - 20)
        sidebar.wait("document.querySelectorAll('#favs .fav').length == 1", what="a favorite")
        wait_rows(sidebar, ["folder:Work+", "  Alpha", "|", "Gamma"], "Beta out of the list")
        sidebar.wait("!document.querySelector('#favs').hasAttribute('droptarget')", what="the favorites' mark gone")

        favs = "[...document.querySelectorAll('#favs > .fav')].map(e => e.classList.contains('free') ? '+' : e.title)"

        step("8. While a row is dragged, a free place among fewer than four favorites; over them it moves there")
        x, y, w, h = row_rect(sidebar, "Gamma")
        mouse(sidebar, "mouseMoved", x + w / 2, y + h / 2, 0)
        mouse(sidebar, "mousePressed", x + w / 2, y + h / 2, 1)
        mouse(sidebar, "mouseMoved", x + w / 2, y + h / 2 + 12, 1)
        mouse(sidebar, "mouseMoved", x + w / 2, y + h / 2 + 20, 1)
        assert sidebar.js(favs) == ["Beta", "+"], sidebar.js(favs)
        tile = sidebar.rect("#favs > .fav:not(.free)")
        for i in range(1, 9):
            mouse(sidebar, "mouseMoved", x + w / 2 + (tile[0] + 10 - x - w / 2) * i / 8,
                  y + h / 2 + (tile[1] + tile[3] / 2 - y - h / 2) * i / 8, 1)
            time.sleep(0.02)
        assert sidebar.js(favs) == ["+", "Beta"], sidebar.js(favs)
        browser.screenshot(os.path.join(args.out, "drag-free-place.png"))
        mouse(sidebar, "mouseReleased", tile[0] + 10, tile[1] + tile[3] / 2, 0)
        sidebar.wait(f"JSON.stringify({favs}) == '[\"Gamma\",\"Beta\"]'", what="Gamma the first favorite")
        assert sidebar.js("document.querySelectorAll('#favs .free').length") == 0

        step("9. A favorite dragged in the grid: the others slide to their places to be")
        gamma_tile, beta_tile = sidebar.js("[...document.querySelectorAll('#favs > .fav')].map(e => { "
                                           "const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })")
        x0, y0 = beta_tile[0] + beta_tile[2] / 2, beta_tile[1] + beta_tile[3] / 2
        x1 = gamma_tile[0] + 10
        mouse(sidebar, "mouseMoved", x0, y0, 0)
        mouse(sidebar, "mousePressed", x0, y0, 1)
        for i in range(1, 9):
            mouse(sidebar, "mouseMoved", x0 + (x1 - x0) * i / 8, y0, 1)
            time.sleep(0.02)
        time.sleep(0.25)
        moved = sidebar.js("document.querySelector('#favs > .fav').style.transform")
        assert moved == f"translate({round(beta_tile[0] - gamma_tile[0])}px, 0px)", moved
        mouse(sidebar, "mouseReleased", x1, y0, 0)
        sidebar.wait(f"JSON.stringify({favs}) == '[\"Beta\",\"Gamma\"]'", what="Beta the first favorite")
        sidebar.wait("![...document.querySelectorAll('#favs > .fav')].some(e => e.style.transform)",
                     what="no tile left moved")

        step("10. A favorite dragged down into the list is a tab there again")
        divider = sidebar.rect("#arcla-divider")
        g = sidebar.js("(() => { const r = document.querySelectorAll('#favs > .fav')[1].getBoundingClientRect(); "
                       "return [r.x + r.width / 2, r.y + r.height / 2]; })()")
        mouse(sidebar, "mouseMoved", g[0], g[1], 0)
        mouse(sidebar, "mousePressed", g[0], g[1], 1)
        for i in range(1, 13):
            mouse(sidebar, "mouseMoved", g[0], g[1] + (divider[1] + 70 - g[1]) * i / 12, 1)
            time.sleep(0.02)
        mouse(sidebar, "mouseReleased", g[0], divider[1] + 70, 0)
        sidebar.wait(f"JSON.stringify({favs}) == '[\"Beta\"]'", what="Gamma out of the favorites")
        wait_rows(sidebar, ["folder:Work+", "  Alpha", "|", "Gamma"], "Gamma a row again")

        step("11. A folder dragged by its name row carries its rows; above the divider, to another place")
        divider = sidebar.rect("#arcla-divider")
        drag(sidebar, "Gamma", divider[1] + 3)
        wait_rows(sidebar, ["folder:Work+", "  Alpha", "Gamma", "|"], "Gamma pinned under the folder")
        divider = sidebar.rect("#arcla-divider")
        folder = sidebar.rect(".row.folder")
        x0, y0 = folder[0] + folder[2] / 2, folder[1] + folder[3] / 2
        mouse(sidebar, "mouseMoved", x0, y0, 0)
        mouse(sidebar, "mousePressed", x0, y0, 1)
        for i in range(1, 13):
            mouse(sidebar, "mouseMoved", x0, y0 + (divider[1] + 3 - y0) * i / 12, 1)
            time.sleep(0.02)
        time.sleep(0.25)
        carried = sidebar.js("[document.querySelector('.row.folder').style.transform, "
                             "document.querySelector('.row[infolder]').style.transform, "
                             "[...document.querySelectorAll('.row.tab')].find(e => "
                             "e.querySelector('.title').textContent == 'Gamma').style.transform]")
        assert carried[0] == carried[1] and carried[0].startswith("translateY("), carried
        assert carried[2] == f"translateY({-2 * cdp.ROW_STEP}px)", carried
        browser.screenshot(os.path.join(args.out, "drag-folder.png"))
        mouse(sidebar, "mouseReleased", x0, divider[1] + 3, 0)
        wait_rows(sidebar, ["Gamma", "folder:Work+", "  Alpha", "|"], "Work under Gamma")
        sidebar.wait("![...document.querySelectorAll('#rows > *')].some(e => e.style.transform)",
                     what="no row left moved")

        step("12. A folder dropped on another folder's name row goes into it; dragged above the divider, out again")
        sidebar.js("document.querySelector('#arcla-new-folder').click()")
        type_name(sidebar, "Inner")
        wait_rows(sidebar, ["folder:Inner+", "Gamma", "folder:Work+", "  Alpha", "|"], "the folder Inner")
        inner = row_rect(sidebar, "Inner")
        gamma = row_rect(sidebar, "Gamma")
        work = row_rect(sidebar, "Work")
        # With Inner lifted the rows under it close up by its place.
        drag(sidebar, "Inner", work[1] + work[3] / 2 - (gamma[1] - inner[1]))
        wait_rows(sidebar, ["Gamma", "folder:Work+", "  Alpha", "  folder:Inner+", "|"], "Inner in Work")
        sidebar.wait("![...document.querySelectorAll('#rows > *')].some(e => e.style.transform)",
                     what="no row left moved")
        x = sidebar.js("[...document.querySelectorAll('.row.folder')].find(e => e.textContent.includes('Inner'))"
                       ".querySelector('.icon').getBoundingClientRect().x")
        assert x == 34, x
        divider = sidebar.rect("#arcla-divider")
        drag(sidebar, "Inner", divider[1] + 3)
        wait_rows(sidebar, ["Gamma", "folder:Work+", "  Alpha", "folder:Inner+", "|"], "Inner out of Work")
        sidebar.wait("![...document.querySelectorAll('#rows > *')].some(e => e.style.transform)",
                     what="no row left moved")

        browser.screenshot(os.path.join(args.out, "drag-window.png"))
        print(f"drag test passed; screenshots in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
