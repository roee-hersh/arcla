"""Favorites and pinned rows in the Chromium build, and that they are still there after a restart.

    py -3 pins.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

As the Firefox build: a favorite is one of the browser's own pinned tabs, drawn as a tile above the
space's name; a pinned row stays above the divider; a new tab is the first row under New Tab.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys
import time

import cdp


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


# The sidebar as it is drawn: favorites' titles, rows above the divider, rows below it.
STATE = """
(() => {
  const rows = [...document.querySelectorAll('#rows > *')];
  const line = rows.findIndex(e => e.id == 'arcla-divider');
  const title = e => e.querySelector('.title').textContent;
  return {
    favorites: [...document.querySelectorAll('#favs:not([hidden]) .fav')].map(e => e.title),
    pinned: rows.slice(0, line).filter(e => e.matches('.row.tab')).map(title),
    below: rows.slice(line).filter(e => e.matches('.row.tab')).map(title),
  };
})()
"""


def state(sidebar):
    return sidebar.js(STATE)


def wait_state(sidebar, want, what):
    sidebar.wait(f"JSON.stringify({STATE}) == {json.dumps(json.dumps(want, separators=(",", ":")))}", what=what)


def tab_id(sidebar, title):
    """The tab service's id of the row or tile with this title."""
    return sidebar.js(
        "[...document.querySelectorAll('.row.tab, #favs .fav')].find(e => "
        f"(e.querySelector('.title')?.textContent ?? e.title) == {json.dumps(title)}).dataset.id"
    )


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
        step("1. New tabs are the first row under New Tab")
        wait_state(sidebar, {"favorites": [], "pinned": [], "below": ["Gamma", "Beta", "Alpha"]}, "three rows")

        step("2. A pinned row goes above the divider")
        sidebar.js(f"arcla.sidebar.setPinnedRow({json.dumps(tab_id(sidebar, 'Beta'))}, true)")
        wait_state(sidebar, {"favorites": [], "pinned": ["Beta"], "below": ["Gamma", "Alpha"]}, "Beta pinned")
        assert sidebar.js("document.querySelector('.row.tab[pinned] .title').textContent") == "Beta"

        step("3. A new tab still goes under the divider, not above it")
        browser.new_tab(page_url("Delta"))
        wait_state(sidebar, {"favorites": [], "pinned": ["Beta"], "below": ["Delta", "Gamma", "Alpha"]}, "Delta")

        step("4. A favorite is a tile above the space's name, the row's full width, and no longer a row")
        sidebar.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(sidebar, 'Gamma'))}, true)")
        wait_state(sidebar, {"favorites": ["Gamma"], "pinned": ["Beta"], "below": ["Delta", "Alpha"]}, "Gamma a favorite")
        tile = sidebar.rect("#favs .fav")
        assert tile == [8, 84, 240, 44], tile
        icon = sidebar.rect("#favs .fav .icon:not([hidden])")
        assert icon[2:] == [20, 20] and icon[0] == 8 + 120 - 10 and icon[1] == 84 + 22 - 10, icon
        head = sidebar.rect("#arcla-space-head")
        assert head[1] == 140, head  # 12 under the favorites (docs/firefox-design.md)

        step("5. Two favorites share the row: 116 wide each, 8 apart")
        sidebar.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(sidebar, 'Alpha'))}, true)")
        wait_state(sidebar, {"favorites": ["Gamma", "Alpha"], "pinned": ["Beta"], "below": ["Delta"]}, "two favorites")
        tiles = sidebar.js("[...document.querySelectorAll('#favs .fav')].map(e => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })")
        assert tiles == [[8, 84, 116, 44], [132, 84, 116, 44]], tiles

        step("6. A favorite taken off is the first row under the divider")
        sidebar.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(sidebar, 'Gamma'))}, false)")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": ["Beta"], "below": ["Gamma", "Delta"]}, "Gamma back")

        step("7. Unpinned, a row is the first under the divider")
        sidebar.js(f"arcla.sidebar.setPinnedRow({json.dumps(tab_id(sidebar, 'Beta'))}, false)")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": [], "below": ["Beta", "Gamma", "Delta"]}, "Beta unpinned")
        sidebar.js(f"arcla.sidebar.setPinnedRow({json.dumps(tab_id(sidebar, 'Delta'))}, true)")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": ["Delta"], "below": ["Beta", "Gamma"]}, "Delta pinned")
        time.sleep(0.5)  # the frame on screen catches up with the page
        browser.screenshot(os.path.join(args.out, "pins-window.png"))
        time.sleep(3)  # the session is written every few seconds

        step("8. After a restart, favorites and pinned rows are where they were")
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        # Started as a person starts it, with no switch: Arcla reopens the last session by itself.
        proc, browser, _ = cdp.launch(args.binary, profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": ["Delta"], "below": ["Beta", "Gamma"]},
                   "the restored sidebar")

        print(f"pins test passed; screenshot in {os.path.join(args.out, 'pins-window.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
