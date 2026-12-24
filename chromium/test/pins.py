"""Favorites and pinned rows in the Chromium build, and that they are still there after a restart.

    py -3 pins.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

As the Firefox build: a favorite is one of the browser's own pinned tabs, drawn as a tile above the
space's name; a pinned row stays above the divider; a new tab is the first row under New Tab.

No real sites: the pages are data: URLs, and one page with an icon on a server of the test's (127.0.0.1).
"""

import argparse
import http.server
import json
import threading
import os
import sys
import time

import cdp
from dark import png

ECHO_HITS = []


class Echo(http.server.BaseHTTPRequestHandler):
    """A page with a red icon: /echo, and its icon."""

    def do_GET(self):
        if self.path == "/echo":
            ECHO_HITS.append(self.path)
            body, kind = b"<title>Echo</title><link rel=icon href=/echo.png><h1>Echo</h1>", "text/html"
        elif self.path == "/echo.png":
            import base64
            body, kind = base64.b64decode(png((220, 30, 30)).split(",", 1)[1]), "image/png"
        elif self.path == "/echo/commits":
            body, kind = b"<title>Echo's commits</title><h1>Commits</h1>", "text/html"
        elif self.path == "/echoes":
            body, kind = b"<title>Echoes</title><h1>Echoes</h1>", "text/html"
        elif self.path == "/other":
            body, kind = b"<title>Other page</title><link rel=icon href=/other.png><h1>Other</h1>", "text/html"
        elif self.path == "/other.png":
            import base64
            body, kind = base64.b64decode(png((30, 30, 220)).split(",", 1)[1]), "image/png"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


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
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Echo)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        echo = f"http://127.0.0.1:{server.server_port}/echo"
        browser.new_tab(echo)
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": ["Delta"], "below": ["Echo", "Beta", "Gamma"]}, "Echo")
        sidebar.wait("!![...document.querySelectorAll('.row.tab')].find(r => r.querySelector('.title').textContent"
                     " == 'Echo')?.querySelector('img.icon:not([hidden])')", what="Echo's icon")
        # Another tab is the one in front at quit, so Echo is restored but not loaded.
        beta = browser.page(page_url("Beta"))
        beta.send("Page.bringToFront")
        beta.wait("document.visibilityState == 'visible'", what="Beta in front")
        time.sleep(1)
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        # Started as a person starts it, with no switch: Arcla reopens the last session by itself.
        proc, browser, _ = cdp.launch(args.binary, profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": ["Delta"], "below": ["Echo", "Beta", "Gamma"]},
                   "the restored sidebar")

        step("9. A restored tab not loaded yet has its page's icon (the one the browser kept), not a letter")
        hits = len(ECHO_HITS)
        sidebar.wait("[...document.querySelectorAll('.row.tab')].find(r => r.querySelector('.title').textContent"
                     " == 'Echo')?.querySelector('img.icon:not([hidden])')?.getAttribute('src')"
                     "?.startsWith('data:image/png') === true", what="Echo's icon from history")
        assert len(ECHO_HITS) == hits, "Echo was loaded: its icon did not come from history"
        echo_icon = sidebar.js("[...document.querySelectorAll('.row.tab')].find(r => r.querySelector('.title')"
                               ".textContent == 'Echo').querySelector('img.icon').getAttribute('src')")

        step("10. A pinned row browsed away keeps its page's icon and title, a slash before it; its icon goes back")
        sidebar.js(f"arcla.sidebar.setPinnedRow({json.dumps(tab_id(sidebar, 'Echo'))}, true)")
        wait_state(sidebar, {"favorites": ["Alpha"], "pinned": ["Delta", "Echo"], "below": ["Beta", "Gamma"]},
                   "Echo pinned")
        row = ("[...document.querySelectorAll('.row.tab')].find(r => r.querySelector('.title').textContent"
               " == 'Echo')")
        sidebar.js(f"{row}.click()")
        page = browser.page(echo)
        page.wait("document.title == 'Echo'", what="Echo loaded")
        assert sidebar.js(f"!{row}.hasAttribute('away') && {row}.querySelector('.slash').hidden"), "away on its own page"
        # A page under its own is on it too (a pull request's commits); one whose name only starts the same is not.
        echo_id = sidebar.js(f"{row}.dataset.id")
        by_id = f"document.querySelector('.row.tab[data-id=\"' + {json.dumps(echo_id)} + '\"]')"
        page.js("location.href = '/echo/commits'")
        page.wait("document.title == \"Echo's commits\"", what="the page under Echo")
        time.sleep(0.8)
        assert sidebar.js(f"!{by_id}.hasAttribute('away')"), "away on a page under its own"
        page.js("location.href = '/echoes'")
        sidebar.wait(f"{by_id}?.hasAttribute('away') === true", what="the row away on /echoes")
        page.js("history.go(-2)")
        page.wait("document.title == 'Echo'", what="Echo again")
        sidebar.wait(f"{row}?.hasAttribute('away') === false", what="the row back on its page")
        page.js("location.href = '/other'")
        sidebar.wait(f"{row}?.hasAttribute('away') === true", what="the row away from its page")
        away = sidebar.js(f"""(() => {{ const r = {row}; return {{
            slash: !r.querySelector('.slash').hidden, back: !r.querySelector('.home').hidden,
            tip: r.title, icon: r.querySelector('img.icon').getAttribute('src') }}; }})()""")
        assert away["slash"] and away["back"] and away["tip"].startswith("Other page"), away
        # (Echo's icon as the browser keeps it, not the blue one of the page on screen.)
        sidebar.wait(f"{row}.querySelector('img.icon').getAttribute('src') == {json.dumps(echo_icon)} && "
                     f"{row}.querySelector('img.icon:not([hidden])') != null", what="the row's own icon")
        time.sleep(0.5)  # the frame on screen catches up with the page
        browser.screenshot(os.path.join(args.out, "pins-away.png"))
        sidebar.js(f"{row}.querySelector('.home').click()")
        sidebar.wait(f"{row}?.hasAttribute('away') === false", what="back on its own page")
        browser.page(echo).wait("document.title == 'Echo'", what="the tab back on Echo")
        sidebar.wait(f"{row}.title == ''", what="no tip back home")

        step("11. So does a row in a folder; made a favorite while away, it keeps its page; its icon goes back")
        sidebar.js(f"arcla.sidebar.moveToNewFolder({json.dumps(tab_id(sidebar, 'Echo'))})")
        sidebar.wait(f"{row}?.closest('[data-holder]') != null || {row}?.hasAttribute('infolder') || "
                     f"document.querySelectorAll('.row.folder').length > 0", what="Echo in a folder")
        browser.page(echo).js("location.href = '/other'")
        sidebar.wait(f"{row}?.hasAttribute('away') === true", what="the folder's row away from its page")
        # (Its arrow is over its icon, 16 further in than a pinned row's.)
        spots = sidebar.js(f"""(() => {{ const r = {row}; const box = e => {{ const b = e.getBoundingClientRect();
            return [b.x, b.y, b.width, b.height]; }}; return [box(r.querySelector('.home')),
            box(r.querySelector('.icon:not([hidden])'))]; }})()""")
        assert spots[0] == spots[1], spots
        sidebar.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(sidebar, 'Echo'))}, true)")
        wait_state(sidebar, {"favorites": ["Alpha", "Echo"], "pinned": ["Delta"], "below": ["Beta", "Gamma"]},
                   "Echo a favorite")
        tile = "[...document.querySelectorAll('#favs .fav')].find(t => t.title == 'Echo')"
        sidebar.wait(f"{tile}?.hasAttribute('away') === true", what="the favorite away from its page")
        assert sidebar.js(f"!{tile}.querySelector('.home').hidden"), "no way back on the favorite"
        time.sleep(3)  # the session is written every few seconds

        step("12. After a restart, a favorite away from its page still knows its page")
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        # (--arcla-test-files: Export Spaces writes where the test says, with no file dialog.)
        proc, browser, _ = cdp.launch(args.binary, args=["--arcla-test-files"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        sidebar.wait(f"{tile}?.hasAttribute('away') === true", what="the restored favorite away from its page")
        # Export Spaces writes its own page, not the one it is on.
        out = os.path.abspath(os.path.join(args.out, "pins-spaces.json")).replace("\\", "/")
        if os.path.exists(out):
            os.remove(out)
        sidebar.js(f"arcla.top.handler.exportSpaces({json.dumps(out)})")
        end = time.time() + 15
        while not os.path.exists(out) and time.time() < end:
            time.sleep(0.2)
        time.sleep(0.3)
        with open(out, encoding="utf-8") as f:
            favorites = json.load(f)["favorites"]
        assert [f for f in favorites if f["url"].startswith(echo.rsplit("/", 1)[0])] == [
            {"url": echo, "title": "Echo", "space": 0}], favorites
        sidebar.js(f"{tile}.querySelector('.home').click()")
        sidebar.wait(f"{tile}?.hasAttribute('away') === false", what="the favorite back on its page")
        server.shutdown()

        print(f"pins test passed; screenshot in {os.path.join(args.out, 'pins-window.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
