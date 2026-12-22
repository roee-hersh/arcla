"""History per space in the Chromium build (issue #87): a space's menu offers History Shared or This Space Only.
A space that keeps its history apart has the command bar suggest only pages visited in it, and the other
spaces do not suggest pages visited only there. Shared again, they are suggested everywhere. The choice and
what was visited where stay after a restart.

    py -3 spacehistory.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

No real sites: the pages come from a server on 127.0.0.1 started here.
"""

import argparse
import http.server
import json
import os
import sys
import threading
import time
import urllib.request

import cdp
from command import ROWS, type_in, SHOWN, HIDDEN
from spaces import background


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    """/<name>.html is a page titled <name> (dashes for spaces)."""

    def do_GET(self):
        name = self.path.strip("/").removesuffix(".html").replace("-", " ")
        body = f"<!doctype html><title>{name}</title><h1>{name}</h1>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def editor(sidebar, js):
    return sidebar.js(f"(() => {{ const e = document.querySelector('#arcla-editor'); {js} }})()")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    url = lambda title: f"{base}/{title.replace(' ', '-')}.html"  # noqa: E731

    proc, browser, profile = cdp.launch(args.binary, args=[url("Start page")])
    kept = False
    s = {"browser": browser, "sidebar": None, "bar": None}

    def attach():
        sidebar = s["browser"].page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        bar = s["browser"].page("chrome://arcla/command.html")
        bar.wait("document.readyState == 'complete'", what="the command bar's page")
        s["sidebar"], s["bar"] = sidebar, bar

    def go(space):
        s["sidebar"].js(f"document.querySelector('.arcla-space-dot[title={space}]').click()")
        try:
            s["sidebar"].wait(f"document.querySelector('#arcla-space-name').textContent == {json.dumps(space)}",
                              what=f"{space} on screen")
        except AssertionError:
            print("DIAG", s["sidebar"].js("JSON.stringify({name: document.querySelector('#arcla-space-name')"
                                          ".textContent, active: arcla.spaces.activeId, spaces: arcla.spaces.spaces"
                                          ".map(x => x.id + ':' + x.name), dots: [...document.querySelectorAll("
                                          "'.arcla-space-dot')].map(d => d.title + (d.matches('[selected],.sel,"
                                          "[active]') ? '*' : '')), tabs: [...document.querySelectorAll('.row.tab')]"
                                          ".map(r => r.textContent.trim())})"), flush=True)
            raise

    def visit(title):
        """A page opened in a new tab in the space on screen, loaded, then closed: it is only in history."""
        tab = s["browser"].new_tab(url(title))
        page = s["browser"].page(url(title))
        page.wait(f"document.title == {json.dumps(title)}", what=f"{title} loaded")
        time.sleep(0.5)  # history has its title
        with urllib.request.urlopen(f"http://127.0.0.1:{s['browser'].port}/json/close/{tab['id']}", timeout=10):
            pass
        # Closed for good, and the sidebar has drawn it, before anything else is done.
        end = time.time() + 10
        while any(t.get("id") == tab["id"] for t in s["browser"].targets()):
            assert time.time() < end, f"{title} not closed"
            time.sleep(0.1)
        s["sidebar"].wait(f"![...document.querySelectorAll('.row.tab')].some(r => r.textContent.includes("
                          f"{json.dumps(title)}))", what=f"{title} gone from the sidebar")
        time.sleep(0.3)

    def pages_for(text, want_present, want_absent):
        """The command bar, opened from New Tab, with `text` typed: the pages from history it lists."""
        sidebar, bar = s["sidebar"], s["bar"]
        sidebar.js("document.querySelector('.row.newtab').click()")
        bar.wait(SHOWN, what="the bar shown")
        found = None
        end = time.time() + 15
        while time.time() < end:
            # Typed again now and then: history may still be taking in a visit.
            type_in(bar, text)
            time.sleep(1.0)
            rows = bar.js(ROWS)
            found = sorted({r[1] for r in rows if r[0] == "page"})
            if all(p in found for p in want_present) and not any(p in found for p in want_absent):
                break
        bar.js("document.querySelector('#input').dispatchEvent("
               "new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
        bar.wait(HIDDEN, what="the bar closed")
        return found

    def check(text, present, absent, what):
        found = pages_for(text, present, absent)
        for p in present:
            assert p in found, f"{what}: {p} should be suggested; got {found}"
        for p in absent:
            assert p not in found, f"{what}: {p} should not be suggested; got {found}"

    try:
        attach()
        sidebar = s["sidebar"]

        step("1. A new space, Work; its menu has History: Shared, as every space starts")
        sidebar.js("arcla.spaces.newSpace()")
        sidebar.wait("document.querySelector('#arcla-editor').matches(':popover-open')", what="its menu")
        editor(sidebar, "const i = e.querySelector('#arcla-sp-name'); i.value = 'Work';"
                        "i.dispatchEvent(new Event('input'));")
        sidebar.wait("document.querySelector('#arcla-space-name').textContent == 'Work'", what="renamed Work")
        sel = "document.querySelector('#arcla-editor [data-history].sel')?.textContent"
        sidebar.wait(f"{sel} == 'Shared'", what="Shared chosen")

        step("2. This Space Only: chosen, and the menu says what it does")
        editor(sidebar, "e.querySelector('[data-history=own]').click();")
        sidebar.wait(f"{sel} == 'This Space Only'", what="This Space Only chosen")
        hint = sidebar.js("document.querySelector('#arcla-editor .history-hint').textContent")
        assert "only pages visited in this space" in hint, hint
        background(browser, 336, 78, "Work's rose on screen")
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "spacehistory-menu.png"))
        editor(sidebar, "e.hidePopover();")

        step("3. A page visited in Work, one in Personal")
        visit("Secret plans")
        go("Personal")
        visit("Public notes")

        # (Each page is first seen suggested where it may be, so that its absence elsewhere is not history
        # still taking it in.)
        step("4. Personal suggests its own page; Work suggests only its own")
        check("notes", ["Public notes"], [], "Personal, typing notes")
        go("Work")
        check("plans", ["Secret plans"], [], "Work, typing plans")
        check("notes", [], ["Public notes"], "Work, typing notes")

        step("5. Personal does not suggest Work's page")
        go("Personal")
        check("plans", [], ["Secret plans"], "Personal, typing plans")

        step("6. After a restart, the same")
        time.sleep(3)  # the file is written two seconds after a change
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        s["browser"] = browser
        attach()
        go("Personal")
        check("plans", [], ["Secret plans"], "Personal after a restart")
        go("Work")
        check("plans", ["Secret plans"], [], "Work after a restart")

        step("7. Work shared again: Personal suggests its page too")
        s["sidebar"].js("arcla.spaces.openEditor()")
        s["sidebar"].wait("document.querySelector('#arcla-editor').matches(':popover-open')", what="Work's menu")
        editor(s["sidebar"], "e.querySelector('[data-history=\"\"]').click();")
        s["sidebar"].wait(f"{sel} == 'Shared'", what="Shared again")
        editor(s["sidebar"], "e.hidePopover();")
        go("Personal")
        check("plans", ["Secret plans"], [], "Personal, Work shared")

        print("spacehistory test passed")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
