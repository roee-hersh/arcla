"""The command bar in the Chromium build (docs/firefox-design.md, "Command bar (new tab)" and "Editing an
address"), against the Firefox build 0.1.6's numbers.

    py -3 command.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Ctrl+T opens the bar in the middle of the page on screen, as in Arc: no tab is made until something is
chosen, which opens in a new tab, and Esc leaves all as it was. Ctrl+L and a click on the address pill open
it over the pill with the address. What is typed lists searches and pages, open tabs as "Switch to Tab", and
Arc's menu actions by name: New Folder, Duplicate, Change Profile, New Profile, Copy URL as Markdown (on a test
clipboard, a file) and the space's Appearance are run from it.

No real sites: the pages come from a server on this computer (127.0.0.1); every other name fails to resolve.
"""

import argparse
import http.server
import json
import os
import sys
import tempfile
import threading
import time

import cdp

INSIDE = (1440, 900)
OUTSIDE = cdp.outside(INSIDE)
# How far inside a box its edge is looked at. A Mac's display has two pixels a point, and the box's
# round edge is smoothed over the outer one: the point at the very edge is a mix of the box and its shadow.
IN = 1 if cdp.MAC else 0

TITLES = ["Alpha notes", "Alpine trip", "Album list"]


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    """/<name>.html is a page titled <name> (dashes for spaces)."""

    def do_GET(self):
        name = self.path.strip("/").removesuffix(".html").replace("-", " ")
        # A link first, as sites have "Skip to content": it must not get the keyboard when the bar closes.
        body = f"<!doctype html><title>{name}</title><a href='#main'>Skip</a><h1 id=main>{name}</h1>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def key(page, name, code, vk, ctrl=False, alt=False, text=None):
    """A key pressed and released in a page, as the keyboard would send it (the browser's own shortcuts
    included). Moves no real keyboard."""
    modifiers = (2 if ctrl else 0) | (1 if alt else 0)
    # With the key's native code the browser sees it too (its shortcuts: Ctrl+T, Ctrl+L).
    down = dict(type="rawKeyDown", key=name, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk,
                modifiers=modifiers)
    page.key_event(**down)
    if text:
        page.key_event(type="char", text=text, key=name, modifiers=modifiers)
    page.key_event(type="keyUp", key=name, code=code, windowsVirtualKeyCode=vk,
              nativeVirtualKeyCode=vk, modifiers=modifiers)


def type_in(bar, text):
    bar.js(f"(() => {{ const i = document.querySelector('#input'); i.value = {json.dumps(text)};"
           " i.dispatchEvent(new Event('input')); })()")


SHOWN = "document.visibilityState == 'visible'"
HIDDEN = "document.visibilityState == 'hidden'"

# The rows as drawn: [kind, title, detail].
ROWS = """[...document.querySelectorAll('.result')].map(r => [r.dataset.kind, r.querySelector('.title').textContent,
    r.querySelector('.detail')?.textContent ?? ''])"""


def check_pixels(browser, checks, timeout=3.0):
    """Each ((x, y), colour, what) is that colour on screen (3 apart per channel at most), x and y from the
    window's inside corner; a colour (None, c) means anything but c. The frame on screen can lag the page by a
    frame or two, so it looks again for up to `timeout` seconds."""
    near = lambda a, b: all(abs(p - q) <= 3 for p, q in zip(a, b))
    end = time.time() + timeout
    while True:
        width, height, pixel = browser.pixels()
        fx, fy = browser.frame()
        bad = []
        for (x, y), want, what in checks:
            got = pixel(fx + x, fy + y)
            ok = not near(got, want[1]) if isinstance(want[0], type(None)) else near(got, want)
            if not ok:
                bad.append(f"{what} at ({x}, {y}): {got}, design {want}")
        if not bad:
            return
        if time.time() > end:
            raise AssertionError("; ".join(bad))
        time.sleep(0.1)


def close(got, want, what, tolerance=1.0):
    assert len(got) == len(want) and all(abs(a - b) <= tolerance for a, b in zip(got, want)), \
        f"{what}: drawn {got}, design {want}"


def shade(browser, points):
    """Each ((x, y), least, (rx, ry), what): the point is darker than the reference point (the same page or
    sidebar, out of the shadow's reach) by at least that share: the box's shadow is there."""
    end = time.time() + 3  # the shadow can be drawn a frame or two after the box
    while True:
        width, height, pixel = browser.pixels()
        fx, fy = browser.frame()
        bad = []
        for (x, y), least, (rx, ry), what in points:
            got, behind = pixel(fx + x, fy + y), pixel(fx + rx, fy + ry)
            dark = 1 - sum(got) / sum(behind)
            if dark < least:
                bad.append(f"{what} at {(x, y)}: {got} against {behind}, {dark:.3f} darker, at least {least}")
        if not bad:
            return
        if time.time() > end:
            raise AssertionError("; ".join(bad))
        time.sleep(0.1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    url = lambda title: f"{base}/{title.replace(' ', '-')}.html"

    # Copy URL as Markdown writes to a file, not the system's clipboard.
    clip = os.path.join(tempfile.mkdtemp(prefix="arcla-clip-"), "clipboard.txt")
    proc, browser, profile = cdp.launch(args.binary, args=[url(TITLES[0]), f"--arcla-test-clipboard={clip}"],
                                        size=OUTSIDE)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        for title in TITLES[1:]:
            browser.new_tab(url(title))
        titles = "[...document.querySelectorAll('.row.tab .title')].map(e => e.textContent)"
        sidebar.wait(f"{titles}.length == 3", what="three rows")
        bar = browser.page("chrome://arcla/command.html")
        bar.wait("document.readyState == 'complete'", what="the command bar's page")
        assert bar.js(HIDDEN), "the bar is not shown until asked for"
        page = browser.page(url("Album list"))

        step("1. Ctrl+T: the bar in the middle of the page on screen, with nothing in it; no tab is made")
        # Keys reach the browser's shortcuts only from a page with the keyboard (no real keyboard is used).
        if not page.js("document.hasFocus()"):
            page.send("Page.bringToFront")
        page.wait("document.hasFocus()", what="the page has the keyboard")
        white = (255, 255, 255)
        check_pixels(browser, [((800, 700), white, "the page, before the bar")])
        _, _, pixel = browser.pixels()
        fx, fy = browser.frame()
        sidebar_before = pixel(fx + 120, fy + 400)
        key(page, "t", "KeyT", 84, ctrl=True)
        try:
            bar.wait(SHOWN, what="the bar shown")
        except AssertionError:
            print("pages:", [(t["url"][:60], t.get("attached")) for t in browser.targets() if t["type"] == "page"],
                  "page visible:", page.js("document.visibilityState"), "focus:", page.js("document.hasFocus()"),
                  flush=True)
            raise
        assert bar.js("document.documentElement.getAttribute('mode')") == "centered"
        assert bar.js("document.activeElement.id") == "input"
        assert bar.js("document.querySelector('#input').value") == ""
        # The page stays on screen and selected; no blank tab.
        blank = lambda: [t for t in browser.targets() if t.get("url") in ("chrome://newtab/", "chrome://arcla/blank.html")]
        assert not blank(), browser.targets()
        assert sidebar.js("document.querySelector('.row.tab[selected] .title')?.textContent") == "Album list"
        assert page.js("document.visibilityState") == "visible"
        assert sidebar.js(f"{titles}.length") == 3, sidebar.js(titles)

        step("2. The box: 640 wide, 160 under the page's top, white to its edge, on a large dark shadow; "
             "nothing round it dimmed, as in Arc")
        # Out of the shadow's reach the page and the sidebar are as they were.
        check_pixels(browser, [((800, 700), white, "the page round the box, not dimmed"),
                               ((270, 700), white, "the page's left side, not dimmed"),
                               ((1420, 700), white, "the page's right side, not dimmed"),
                               ((120, 400), sidebar_before, "the sidebar, not dimmed")])
        check_pixels(browser, [
            ((524 + IN, cdp.TOP + 186), white, "the box's left edge (no drawn line)"),
            ((1163 - IN, cdp.TOP + 186), white, "its right edge"),
            ((800, cdp.TOP + 160 + IN), white, "its top edge"), ((800, cdp.TOP + 211 - IN), white, "its bottom edge"),
        ])
        shade(browser, [((800, cdp.TOP + 226), 0.10, (800, 700), "the shadow under the box"),
                        ((800, cdp.TOP + 264), 0.04, (800, 700), "and far below it"),
                        ((510, cdp.TOP + 186), 0.03, (800, 700), "the shadow beside it")])
        browser.screenshot(os.path.join(args.out, "command-shadow.png"))
        box = bar.rect("#box")
        input_ = bar.rect("#input")
        assert box[2:] == [640, 52], box
        close([input_[0] - box[0]], [46], "where the text starts (16 in, an 18 glass, 12 more)")
        assert bar.js("getComputedStyle(document.querySelector('#input')).fontSize") == "17px"
        browser.screenshot(os.path.join(args.out, "command-centred-empty.png"))

        step("3. Typed text lists a search first, then the open tabs that match as Switch to Tab")
        type_in(bar, "al")
        bar.wait(f"(() => {{ const r = {ROWS}; return r.length >= 4 && r[0][0] == 'search'; }})()",
                 what="a search, the two other tabs and the page")
        rows = bar.js(ROWS)
        assert rows[0] == ["search", "al", "Search with Google"], rows[0]
        # (Not the tab on screen, which the bar is over: switching to it would change nothing.)
        tabs = sorted(r[1] for r in rows if r[0] == "tab")
        assert tabs == sorted(t for t in TITLES if t != "Album list"), rows
        assert all(r[2] == "Switch to Tab" for r in rows if r[0] == "tab"), rows
        assert bar.js("document.querySelector('.result[data-kind=tab] .title b').textContent") == "Al"

        step("4. Rows: 41.8 apart, 9 in from the box, icon 10 and title 40 into the row, the first selected")
        box = bar.rect("#box")
        first = bar.rect(".result")
        close([first[0] - box[0], first[1] - box[1], first[2], first[3]], [9, 58, 622, 41.8], "the first row")
        second = bar.js("(() => { const r = document.querySelectorAll('.result')[1].getBoundingClientRect();"
                        " return [r.x, r.y]; })()")
        close([second[1] - first[1]], [41.8], "the second row's place")
        close([bar.rect(".result .icon")[0] - first[0]], [10], "the icon")
        close([bar.rect(".result .title")[0] - first[0]], [40], "the title")
        assert bar.js("document.querySelector('.result').hasAttribute('selected')")
        inner = bar.js("getComputedStyle(document.querySelector('.result[selected] .inner')).backgroundColor")
        assert inner == "rgb(237, 237, 241)", inner
        last = bar.js("(() => { const r = [...document.querySelectorAll('.result')].pop()"
                      ".getBoundingClientRect(); return r.bottom; })()")
        close([box[1] + box[3] - last], [5], "the box's end under its last row")
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "command-centred.png"))

        step("5. Down and Enter on a tab: that tab is on screen, the bar is closed, no tab added")
        index = bar.js(f"{ROWS}.findIndex(r => r[1] == 'Alpine trip')")
        for _ in range(index):
            key(bar, "ArrowDown", "ArrowDown", 40)
        key(bar, "Enter", "Enter", 13)
        bar.wait(HIDDEN, what="the bar closed")
        sidebar.wait("document.querySelector('.row.tab[selected] .title').textContent == 'Alpine trip'",
                     what="Alpine trip on screen")
        sidebar.wait(f"JSON.stringify({titles}) == {json.dumps(json.dumps(TITLES[::-1], separators=(',', ':')))}",
                     what="the three tabs, and no other")
        assert not blank(), browser.targets()

        step("6. Ctrl+L on a page: the bar over the pill, the whole address in it, selected")
        page = browser.page(url("Alpine trip"))
        key(page, "l", "KeyL", 76, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        bar.wait("document.documentElement.getAttribute('mode') == 'anchored'", what="the bar over the pill")
        bar.wait(f"document.querySelector('#input').value == {json.dumps(url('Alpine trip'))}",
                 what="the whole address in the bar")
        value = bar.js("document.querySelector('#input').value")
        assert value == url("Alpine trip"), value
        assert bar.js("(() => { const i = document.querySelector('#input');"
                      " return i.selectionStart == 0 && i.selectionEnd == i.value.length; })()")
        fill = (237, 231, 250)
        check_pixels(browser, [(xy, fill, what) for xy, what in [
            ((8 + IN, 56), "the box's left edge (no drawn line)"), ((247 - IN, 56), "its right edge"),
            ((120, 38 + IN), "its top edge"), ((120, 73 - IN), "its bottom edge")]])
        shade(browser, [((120, 90), 0.08, (120, 400), "the shadow under the box")])
        check_pixels(browser, [((800, 700), white, "the page, not dimmed over the pill")])
        close([bar.rect("#input")[0] - bar.rect("#box")[0]], [12], "where the text starts (as in the pill, 20)")
        browser.screenshot(os.path.join(args.out, "command-anchored.png"))

        step("7. Escape closes it and the page has the keyboard again, not on its first link")
        key(bar, "Escape", "Escape", 27)
        bar.wait(HIDDEN, what="the bar closed")
        page.wait("document.hasFocus()", what="the page focused")
        assert page.js("document.activeElement === document.body"), page.js("document.activeElement.outerHTML")

        step("8. The pill opens it too; an address typed and Enter goes there in the same tab")
        sidebar.click("#pill")
        bar.wait(SHOWN, what="the bar shown")
        bar.wait("document.documentElement.getAttribute('mode') == 'anchored'", what="the bar over the pill")
        # (The bar fills in the page's address as it opens: typed after that.)
        bar.wait("document.querySelector('#input').value.startsWith('http')", what="the address in the bar")
        type_in(bar, url("Delta"))
        key(bar, "Enter", "Enter", 13)
        bar.wait(HIDDEN, what="the bar closed")
        sidebar.wait("document.querySelector('.row.tab[selected] .title').textContent == 'Delta'",
                     what="Delta in the tab that was on screen")
        assert sidebar.js(f"{titles}.length") == 3, sidebar.js(titles)

        step("9. Ctrl+T then Esc leaves all as it was; an address chosen opens in a new tab, the page stays")
        page = browser.page(url("Delta"))
        key(page, "t", "KeyT", 84, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        assert bar.js("document.documentElement.getAttribute('mode')") == "centered"
        key(bar, "Escape", "Escape", 27)
        bar.wait(HIDDEN, what="the bar closed")
        page.wait("document.hasFocus()", what="the page focused again")
        assert sidebar.js("document.querySelector('.row.tab[selected] .title')?.textContent") == "Delta"
        assert sidebar.js(f"{titles}.length") == 3 and not blank(), (sidebar.js(titles), browser.targets())
        key(page, "t", "KeyT", 84, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        type_in(bar, url("Echo"))
        key(bar, "Enter", "Enter", 13)
        bar.wait(HIDDEN, what="the bar closed")
        sidebar.wait(f"{titles}.includes('Echo') && {titles}.includes('Delta')", what="Echo in a new tab, Delta kept")
        sidebar.wait("document.querySelector('.row.tab[selected] .title')?.textContent == 'Echo'", what="Echo on screen")
        assert sidebar.js(f"{titles}.length") == 4, sidebar.js(titles)

        step("10. A click on the page closes the bar")
        page = browser.page(url("Echo"))
        key(page, "l", "KeyL", 76, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        browser.window_click(700, 400)  # the middle of the page
        bar.wait(HIDDEN, what="the bar closed by the click")
        page.wait("document.hasFocus()", what="the page focused")

        step("11. Ctrl+T in the middle: a click on the page closes the bar too, and opens no tab")
        key(page, "t", "KeyT", 84, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        check_pixels(browser, [((800, 700), white, "the page, not dimmed")])
        browser.window_click(800, 700)
        bar.wait(HIDDEN, what="the bar closed by the click")
        page.wait("document.hasFocus()", what="the page focused")
        assert sidebar.js(f"{titles}.length") == 4 and not blank(), (sidebar.js(titles), browser.targets())

        step("12. Arc's menu actions: found as they are typed, first when the name starts so; Enter does them")

        def run(typed, title):
            # The pill opens the bar for the tab on screen, whichever it is.
            sidebar.click("#pill")
            bar.wait(SHOWN, what="the bar shown")
            # (The bar fills in the page's address as it opens: typed after that.)
            bar.wait("document.querySelector('#input').value.startsWith('http')", what="the address in the bar")
            type_in(bar, typed)
            try:
                bar.wait(f"(() => {{ const r = {ROWS}; return r.length && r[0][0] == 'action'"
                         f" && r[0][1] == {json.dumps(title)}; }})()", what=f"{title} first for {typed!r}")
            except AssertionError:
                print("rows:", bar.js(ROWS), "typed:", bar.js("document.querySelector('#input').value"), flush=True)
                raise
            rows = bar.js(ROWS)
            assert rows[0][1] == title, (typed, rows)
            mask = bar.js("getComputedStyle(document.querySelector('.result[data-kind=action] .icon')).maskImage")
            assert "chrome://arcla/icons/" in mask, mask
            if typed == "new fol":
                assert bar.js("document.querySelector('.result .title b').textContent") == "New Fol"
                time.sleep(0.3)
                browser.screenshot(os.path.join(args.out, "command-action.png"))
            key(bar, "Enter", "Enter", 13)
            bar.wait(HIDDEN, what=f"the bar closed after {title}")

        folders = "document.querySelectorAll('#rows .row.folder').length"
        before = sidebar.js(folders)
        run("new fol", "New Folder")
        sidebar.wait(f"{folders} == {before + 1}", what="a new folder")
        sidebar.js("document.activeElement?.blur()")  # (the new folder's name is being edited)
        count = sidebar.js(f"{titles}.length")
        run("dupl", "Duplicate")
        sidebar.wait(f"{titles}.length == {count + 1}", what="the tab duplicated")
        # Archive Tab: the duplicate goes to the Archive, as Clear sends tabs there.
        count = sidebar.js(f"{titles}.length")
        run("archive t", "Archive Tab")
        sidebar.wait(f"{titles}.length == {count - 1}", what="the tab archived")
        run("view arch", "View Archive")
        sidebar.wait("!document.querySelector('#arcla-archive').hidden", what="the Archive open")
        sidebar.wait("[...document.querySelectorAll('#arcla-archive-list > *')].some(e => e.textContent.includes('Echo'))",
                     what="the archived tab in the Archive")
        sidebar.click("#arcla-archive-btn")
        sidebar.wait("document.querySelector('#arcla-archive').hidden", what="the Archive closed")
        page = browser.page(url("Echo"))
        run("copy url as", "Copy URL as Markdown")
        end = time.time() + 5
        while not (os.path.exists(clip) and open(clip).read()):
            assert time.time() < end, "nothing copied"
            time.sleep(0.1)
        assert open(clip).read() == f"[Echo]({url('Echo')})", open(clip).read()
        run("dark", "Switch to Dark Mode")
        sidebar.wait("document.documentElement.getAttribute('arcla-mode') == 'dark'", what="the space dark")
        run("autom", "Switch to Automatic Appearance")
        sidebar.wait("document.documentElement.getAttribute('arcla-mode') == 'light'", what="the space automatic")
        # Profiles, as in Arc (profiles.py does the rest): Change Profile lists them for the space on screen,
        # New Profile asks for a name at once.
        picker = "document.querySelector('#arcla-profile-picker')"
        run("change prof", "Change Profile")
        sidebar.wait(f"{picker}.matches(':popover-open') && !!{picker}.querySelector('[data-profile=\"\"].sel')",
                     what="Change Profile open, Default ticked")
        sidebar.js(f"{picker}.hidePopover()")
        run("new prof", "New Profile")
        sidebar.wait(f"{picker}.matches(':popover-open') && !{picker}.querySelector('.new-profile-form').hidden",
                     what="New Profile asking for a name")
        sidebar.js(f"{picker}.hidePopover()")
        # Two letters find by the start of words, after the first row; an address finds none.
        key(page, "l", "KeyL", 76, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        bar.wait("document.querySelector('#input').value.startsWith('http')", what="the address in the bar")
        type_in(bar, "zo")
        bar.wait(f"(() => {{ const r = {ROWS}; return r.length > 1 && r[1][0] == 'action'; }})()",
                 what="actions after the first row for 'zo'")
        assert bar.js(ROWS)[0][0] != "action", bar.js(ROWS)
        type_in(bar, "dark.example.com")
        bar.wait(f"{ROWS}.length > 0 && {ROWS}.every(r => r[0] != 'action')", what="no action for an address")
        key(bar, "Escape", "Escape", 27)
        bar.wait(HIDDEN, what="the bar closed")

        print(f"command test passed; screenshots in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
