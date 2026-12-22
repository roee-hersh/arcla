"""Peek in the Chromium build (docs/firefox-design.md, "Peek"; docs/firefox/20-peek.png).

    py -3 peek.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A Shift+click on a link opens it floating over the page in a card (56 in from the page's sides, 28 from its
top and bottom) with a bar in the space's colours, over the page dimmed (black at 32%, 50% in a dark space).
The tab it came from stays selected, outlined dashed, and no row is added. From a favorite or a pinned tab, a
plain click on a link to another site does the same; a link to the same site opens in place. Esc, a click on
the dimmed page, the close button or Ctrl+W close it; Ctrl+Enter or the arrows button keep it as a tab right
under the one it was over (the same page: nothing reloads); the split button makes a split with that tab.
Back, Forward and the pill act on it while it is open. A Peek open when the window closes comes back as a tab.

No real sites: a local server on 127.0.0.1, reached as 127.0.0.1 and as localhost (two sites).
"""

import argparse
import functools
import http.server
import json
import os
import sys
import tempfile
import threading
import time

import cdp


def step(text):
    print(f"step {text}", flush=True)


ROWS = """
(() => [...document.querySelectorAll('#rows > *')].map(e =>
  e.id == 'arcla-divider' ? '|' :
  e.matches('.row.split') ? 'split:' + [...e.querySelectorAll('.row.tab .title')].map(t => t.textContent).join('+') :
  e.matches('.row.tab') ? e.querySelector('.title').textContent :
  null).filter(x => x !== null))()
"""
SELECTED = "document.querySelector('.row.tab[selected] .title')?.textContent"
OUTLINED = ("[...document.querySelectorAll('[peekover]')].map(e => "
            "e.querySelector('.title')?.textContent ?? e.title)")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(root):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=root))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def write_pages(root, port):
    other = f"http://localhost:{port}"
    same = f"http://127.0.0.1:{port}"
    link = "display:block;font-size:30px;padding:12px"
    pages = {
        "origin.html": ("Origin", f"<a id=other style='{link}' href='{other}/peeked.html'>Peeked</a>"
                                  f"<a id=second style='{link}' href='{other}/second.html'>Second</a>"
                                  f"<a id=same style='{link}' href='{same}/same.html'>Same</a>"),
        "peeked.html": ("Peeked", f"<h1>Peeked</h1><a id=inside style='{link}' href='{other}/inside.html'>Inside</a>"),
        "second.html": ("Second", "<h1>Second</h1>"),
        "same.html": ("Same", "<h1>Same</h1>"),
        "inside.html": ("Inside", "<h1>Inside</h1>"),
        # Gmail and its sign-in: two hosts, one site (example.com).
        "mail.html": ("Mail", f"<a id=signin style='{link}' href='http://accounts.example.com:{port}/signin.html'>Sign in</a>"),
        "signin.html": ("Sign in", "<h1>Sign in</h1>"),
    }
    for name, (title, body) in pages.items():
        with open(os.path.join(root, name), "w") as f:
            f.write(f"<title>{title}</title><body style='margin:0;background:#fff'>{body}")
    return same, other


def wait_rows(sidebar, want, what):
    try:
        sidebar.wait(f"JSON.stringify({ROWS}) == {json.dumps(json.dumps(want, separators=(',', ':')))}", what=what)
    except AssertionError:
        print("rows:", sidebar.js(ROWS), flush=True)
        raise


def click(page, selector, shift=False):
    x, y, w, h = page.rect(selector)
    for kind in ("mousePressed", "mouseReleased"):
        page.send("Input.dispatchMouseEvent", type=kind, x=x + 20, y=y + h / 2, button="left", clickCount=1,
                  modifiers=8 if shift else 0)


def key(page, name, code, vk, ctrl=False):
    modifiers = 2 if ctrl else 0
    for kind in ("rawKeyDown", "keyUp"):
        page.key_event(type=kind, key=name, code=code, windowsVirtualKeyCode=vk,
                  nativeVirtualKeyCode=vk, modifiers=modifiers)


def urls(browser):
    return [t["url"] for t in browser.targets() if t["type"] == "page"]


def wait_gone(browser, url, what):
    end = time.time() + 10
    while url in urls(browser):
        assert time.time() < end, f"{what}: {url} still open"
        time.sleep(0.05)


def tab_id(sidebar, title):
    return sidebar.js(
        "[...document.querySelectorAll('.row.tab, #favs .fav')].find(e => "
        f"(e.querySelector('.title')?.textContent ?? e.title) == {json.dumps(title)}).dataset.id")


def card(w, h):
    """The card, in the window's client area: 56 in from the page's sides, 28 from its top and bottom."""
    return 256 + 56, cdp.TOP + 28, w - 8 - 56, h - 8 - 28


def near(got, want, tolerance, what):
    assert all(abs(a - b) <= tolerance for a, b in zip(got, want)), f"{what}: {got}, want {want}"


def wait_pixel(browser, x, y, want, tolerance, what):
    """The colour at (x, y) of the client area, once the window has drawn it (up to 5 s)."""
    end = time.time() + 5
    while True:
        _, _, pixel = browser.pixels()
        fx, fy = browser.frame()
        got = pixel(fx + x, fy + y)
        if all(abs(a - b) <= tolerance for a, b in zip(got, want)) or time.time() > end:
            near(got, want, tolerance, what)
            return pixel, fx, fy
        time.sleep(0.1)


def open_peek(browser, origin, sidebar, selector, url, title):
    origin.wait(f"!!document.querySelector({json.dumps(selector)})", what=f"the link {selector}")
    click(origin, selector, shift=True)
    peek = browser.page(url)
    peek.wait(f"document.title == {json.dumps(title)}", what=f"{title} in Peek")
    sidebar.wait(f"JSON.stringify({OUTLINED}) == '[\"Origin\"]'", what="Origin outlined")
    time.sleep(0.3)  # it fades in (180 ms)
    return peek


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    root = tempfile.mkdtemp(prefix="arcla-peek-")
    server = serve(root)
    same, other = write_pages(root, server.server_address[1])

    proc, browser, profile = cdp.launch(args.binary, args=[f"{same}/origin.html"])
    kept = False
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        origin = browser.page(f"{same}/origin.html")
        wait_rows(sidebar, ["|", "Origin"], "one row")
        w, h = browser.window_size()
        left, top, right, bottom = card(w, h)

        step("1. Shift+click: the link opens in Peek over the page; the tab stays selected, outlined, no row")
        peek = open_peek(browser, origin, sidebar, "#other", f"{other}/peeked.html", "Peeked")
        assert peek.js("innerWidth") == right - left, (peek.js("innerWidth"), right - left)
        assert peek.js("innerHeight") == bottom - top - 36, (peek.js("innerHeight"), bottom - top - 36)
        wait_rows(sidebar, ["|", "Origin"], "still one row")
        assert sidebar.js(SELECTED) == "Origin"
        sidebar.wait("document.querySelector('#pill-text').textContent.includes('localhost')",
                     what="the pill shows the Peek's site")
        # The page around the card dimmed: white under black at 32%.
        pixel, fx, fy = wait_pixel(browser, left - 28, (top + bottom) // 2, (174, 174, 174), 6, "the dimmed page")
        # The bar: the space's colours, not the page's white.
        bar = pixel(fx + left + 200, fy + top + 18)
        assert bar != (255, 255, 255) and min(bar) > 150, bar
        browser.screenshot(os.path.join(args.out, "peek-open.png"))

        step("2. Inside Peek: links open in it; Back goes back in it")
        click(peek, "#inside")
        peek.wait("document.title == 'Inside'", what="Inside in Peek")
        wait_rows(sidebar, ["|", "Origin"], "no row for it")
        sidebar.js("arcla.top.handler.goBack()")
        peek.wait("document.title == 'Peeked'", what="back in Peek")
        assert origin.js("document.title") == "Origin"

        step("3. Esc closes it; nothing is left")
        key(peek, "Escape", "Escape", 0x1B)
        wait_gone(browser, f"{other}/peeked.html", "closed by Esc")
        sidebar.wait(f"{OUTLINED}.length == 0", what="no outline")
        wait_rows(sidebar, ["|", "Origin"], "one row")

        step("4. A click on the dimmed page closes it")
        open_peek(browser, origin, sidebar, "#other", f"{other}/peeked.html", "Peeked")
        browser.window_click(left - 30, (top + bottom) // 2)
        wait_gone(browser, f"{other}/peeked.html", "closed by a click outside")

        step("5. The close button closes it")
        open_peek(browser, origin, sidebar, "#other", f"{other}/peeked.html", "Peeked")
        browser.window_click(right - 4 - 14, top + 18)
        wait_gone(browser, f"{other}/peeked.html", "closed by its button")

        step("6. Ctrl+W closes the Peek, not the tab")
        peek = open_peek(browser, origin, sidebar, "#other", f"{other}/peeked.html", "Peeked")
        key(peek, "w", "KeyW", 0x57, ctrl=True)
        wait_gone(browser, f"{other}/peeked.html", "closed by Ctrl+W")
        time.sleep(0.3)
        wait_rows(sidebar, ["|", "Origin"], "the tab still there")

        step("7. Ctrl+Enter keeps it as a tab right under Origin: the same page, nothing reloads")
        peek = open_peek(browser, origin, sidebar, "#other", f"{other}/peeked.html", "Peeked")
        peek.js("window.kept = 42")
        key(peek, "Enter", "Enter", 0x0D, ctrl=True)
        wait_rows(sidebar, ["|", "Origin", "Peeked"], "Peeked under Origin")
        sidebar.wait(f"{SELECTED} == 'Peeked'", what="Peeked on screen")
        sidebar.wait(f"{OUTLINED}.length == 0", what="no outline")
        assert browser.page(f"{other}/peeked.html").js("window.kept") == 42, "the page was reloaded"
        browser.screenshot(os.path.join(args.out, "peek-kept.png"))

        step("8. The split button: Origin on the left, the Peek on the right, in Origin's place")
        sidebar.js("[...document.querySelectorAll('.row.tab')].find(e => "
                   "e.querySelector('.title').textContent == 'Origin').click()")
        origin.wait("document.visibilityState == 'visible'", what="Origin on screen")
        sidebar.wait(f"{SELECTED} == 'Origin'", what="Origin selected")
        open_peek(browser, origin, sidebar, "#second", f"{other}/second.html", "Second")
        browser.window_click(right - 4 - 28 - 4 - 28 - 4 - 14, top + 18)
        wait_rows(sidebar, ["|", "split:Origin+Second", "Peeked"], "the split in Origin's place")
        sidebar.wait(f"{SELECTED} == 'Second'", what="Second on screen")
        sidebar.js(f"arcla.top.handler.separateSplit({json.dumps(tab_id(sidebar, 'Origin').split(':')[0])})")
        wait_rows(sidebar, ["|", "Origin", "Second", "Peeked"], "apart again")

        step("9. From a favorite: a plain click to another site opens in Peek, to the same site (any of its hosts) in place")
        sidebar.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(sidebar, 'Origin'))}, true)")
        wait_rows(sidebar, ["|", "Second", "Peeked"], "Origin a favorite")
        sidebar.js("document.querySelector('#favs .fav').click()")
        origin.wait("document.visibilityState == 'visible'", what="Origin on screen")
        click(origin, "#other")
        browser.page(f"{other}/peeked.html", timeout=10)
        sidebar.wait(f"JSON.stringify({OUTLINED}) == '[\"Origin\"]'", what="the favorite outlined")
        assert origin.js("document.title") == "Origin", "the favorite left its page"
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "peek-favorite.png"))
        peeks = [u for u in urls(browser) if u == f"{other}/peeked.html"]
        assert len(peeks) == 2, peeks  # the kept tab and this Peek
        key(browser.page(f"{other}/peeked.html"), "Escape", "Escape", 0x1B)
        sidebar.wait(f"{OUTLINED}.length == 0", what="closed")
        click(origin, "#same")
        origin.wait("document.title == 'Same'", what="the same site in place")
        assert f"{same}/same.html" in urls(browser)
        # Another host of the same site (mail. to accounts., as a Gmail sign-in) is the same site: in place.
        port = same.rsplit(":", 1)[1]
        origin.send("Page.navigate", url=f"http://mail.example.com:{port}/mail.html")
        origin = browser.page(f"http://mail.example.com:{port}/mail.html", timeout=10)
        origin.wait("document.title == 'Mail'", what="the mail page")
        click(origin, "#signin")
        origin.wait("document.title == 'Sign in'", what="the sign-in in place, not in Peek")
        assert sidebar.js(f"{OUTLINED}.length") == 0, "a Peek opened for the same site"
        assert len([u for u in urls(browser) if u.endswith("/signin.html")]) == 1, urls(browser)
        origin.js("history.go(-2)")
        origin = browser.page(f"{same}/same.html", timeout=10)
        origin.wait("document.title == 'Same'", what="back on Same")

        step("10. A Peek open when the window closes comes back as a tab")
        origin = browser.page(f"{same}/same.html")
        origin.js("history.back()")
        origin = browser.page(f"{same}/origin.html")
        origin.wait("document.title == 'Origin'", what="Origin again")
        open_peek(browser, origin, sidebar, "#second", f"{other}/second.html", "Second")
        time.sleep(3)  # the session is written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_rows(sidebar, ["|", "Second", "Second", "Peeked"], "the Peek back as a tab")
        cdp.quit(proc, browser, profile)
        kept = True

        step("11. In a dark space: the page dimmed at 50%")
        proc, browser, profile = cdp.launch(args.binary, args=[f"{same}/origin.html", "--force-dark-mode"])
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        origin = browser.page(f"{same}/origin.html")
        open_peek(browser, origin, sidebar, "#other", f"{other}/peeked.html", "Peeked")
        pixel, fx, fy = wait_pixel(browser, left - 28, (top + bottom) // 2, (128, 128, 128), 6,
                                   "the dimmed page, dark")
        browser.screenshot(os.path.join(args.out, "peek-dark.png"))
        bar = pixel(fx + left + 200, fy + top + 18)
        assert max(bar) < 110, bar

        print(f"peek test passed; screenshots in {args.out}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
