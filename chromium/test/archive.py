"""The Archive in the Chromium build (docs/firefox-design.md, "Auto-archive"; docs/firefox/20-auto-archive.png).

    py -3 archive.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Clear sends the tabs below the line to the Archive; the box in the bottom row opens it in place of the space's
rows: newest first under the day, search, this space or all spaces, a click opens a tab again (with its back
and forward history), x removes one. Tabs below the line unused for the space's time (12 hours unless the space
menu says otherwise) go by themselves; the clock is moved ahead with --arcla-clock-offset, as the Firefox build's
test moves Arcla.now(). The Archive is kept through a restart.

No real sites: the pages come from a server on this computer (127.0.0.1).
"""

import argparse
import http.server
import json
import os
import re
import sys
import threading
import time

import cdp
from command import Pages


def step(text):
    print(f"step {text}", flush=True)


ROWS = "[...document.querySelectorAll('#rows .row.tab .title')].map(e => e.textContent)"
LIST = ("[...document.querySelectorAll('#arcla-archive-list > *')].map(e => e.classList.contains('day') ? "
        "'# ' + e.textContent : e.querySelector('.label').textContent + ' | ' + "
        "e.querySelector('.when, .space').textContent)")
SHOWN = "!document.querySelector('#arcla-archive').hidden"


def wait_json(page, expression, want, what):
    try:
        page.wait(f"JSON.stringify({expression}) == {json.dumps(json.dumps(want, separators=(',', ':')))}",
                  what=what)
    except AssertionError:
        print("drawn:", page.js(expression), flush=True)
        raise


def titles_only(items):
    return [i.split(" | ")[0] for i in items if not i.startswith("# ")]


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

    proc, browser, profile = cdp.launch(args.binary, args=[url("Alpha")])
    kept = False
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        browser.new_tab(url("Beta"))
        browser.new_tab(url("Gamma"))
        beta = browser.page(url("Beta"))
        beta.wait("document.title == 'Beta' && document.readyState == 'complete'", what="Beta loaded")
        beta.send("Page.navigate", url=url("Beta two"))
        try:
            wait_json(sidebar, ROWS, ["Gamma", "Beta two", "Alpha"], "three rows, Beta with two pages")
        except AssertionError:
            print("targets:", [(t.get("type"), t.get("url"), t.get("title")) for t in browser.targets()])
            raise

        beta2 = browser.page(url("Beta two"))
        beta2.wait("document.readyState == 'complete'", what="Beta two loaded")
        assert beta2.js("history.length") == 2, beta2.js("history.length")
        step("1. The box in the bottom row opens the Archive in place of the rows; nothing in it yet")
        sidebar.wait("!document.querySelector('#arcla-archive-btn').hasAttribute('unavailable')",
                     what="the Archive button")
        assert sidebar.rect("#arcla-archive-btn") == [64, 854, 28, 28], sidebar.rect("#arcla-archive-btn")
        sidebar.click("#arcla-archive-btn")
        sidebar.wait(SHOWN, what="the Archive open")
        assert sidebar.js("getComputedStyle(document.querySelector('#rows')).display") == "none"
        assert sidebar.js("document.querySelector('#arcla-archive-btn').hasAttribute('open')")
        assert sidebar.js("document.activeElement.id") == "arcla-archive-search"
        assert sidebar.js("document.querySelector('#arcla-archive .empty').textContent") == "Nothing archived yet"
        sidebar.js("document.querySelector('#arcla-archive-back').click()")
        sidebar.wait("!(" + SHOWN + ")", what="the Archive closed")

        step("2. Clear: the tabs below the line go to the Archive")
        assert sidebar.js("document.querySelector('#arcla-clear').title") == "Archive all unpinned tabs"
        sidebar.js("document.querySelector('#arcla-clear').click()")
        wait_json(sidebar, ROWS, [], "no rows left")
        sidebar.click("#arcla-archive-btn")
        sidebar.wait(SHOWN, what="the Archive open")
        sidebar.wait(f"{LIST}.length == 4", what="Today and three tabs")
        items = sidebar.js(LIST)
        assert items[0] == "# Today", items
        assert sorted(titles_only(items)) == ["Alpha", "Beta two", "Gamma"], items
        assert all(re.fullmatch(r"\d{1,2}:\d\d( [AP]M)?", i.split(" | ")[1]) for i in items[1:]), items  # the time
        scope = "[...document.querySelectorAll('#arcla-archive .seg button')].map(b => b.textContent + (b.classList.contains('sel') ? '*' : ''))"
        assert sidebar.js(scope) == ["Personal*", "All spaces"], sidebar.js(scope)

        step("3. Search: every word, in the title or the address")
        def search(text):
            sidebar.js("(() => { const i = document.querySelector('#arcla-archive-search'); "
                       f"i.value = {json.dumps(text)}; i.dispatchEvent(new Event('input')); }})()")
        search("bet")
        wait_json(sidebar, f"{LIST}.filter(i => !i.startsWith('# ')).map(i => i.split(' | ')[0])", ["Beta two"],
                  "only Beta")
        search("127.0.0.1 alpha")
        wait_json(sidebar, f"{LIST}.filter(i => !i.startsWith('# ')).map(i => i.split(' | ')[0])", ["Alpha"],
                  "the address and a word")
        search("nothing like it")
        assert sidebar.js("document.querySelector('#arcla-archive .empty').textContent") == "Nothing archived matches"
        search("")

        step("4. All spaces: each row says its space")
        sidebar.js("document.querySelector('#arcla-archive .seg [data-scope=all]').click()")
        sidebar.wait(f"{LIST}.slice(1).every(i => i.endsWith(' | Personal'))", what="the space's name on rows")
        sidebar.js("document.querySelector('#arcla-archive .seg [data-scope=space]').click()")
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "archive-window.png"))

        step("5. A click opens it again: the first row, on screen, with its history; it leaves the Archive")
        sidebar.js("[...document.querySelectorAll('#arcla-archive .row')].find(r => r.textContent.includes('Beta two')).click()")
        sidebar.wait("!(" + SHOWN + ")", what="the Archive closed")
        wait_json(sidebar, ROWS, ["Beta two"], "Beta back")
        sidebar.wait("document.querySelector('.row.tab[selected] .title')?.textContent == 'Beta two'",
                     what="Beta on screen")
        page = browser.page(url("Beta two"))
        page.wait("document.readyState == 'complete'", what="Beta loaded")
        assert page.js("history.length") == 2, page.js("history.length")
        sidebar.wait("!document.querySelector('#back').disabled", what="Back can go to Beta")
        sidebar.click("#arcla-archive-btn")
        sidebar.wait(SHOWN, what="the Archive open")
        assert sorted(titles_only(sidebar.js(LIST))) == ["Alpha", "Gamma"], sidebar.js(LIST)

        step("6. x removes a tab from the Archive")
        sidebar.js("[...document.querySelectorAll('#arcla-archive .row')].find(r => r.textContent.includes('Gamma'))"
                   ".querySelector('.remove').click()")
        sidebar.wait(f"{LIST}.length == 2", what="Gamma gone")
        assert titles_only(sidebar.js(LIST)) == ["Alpha"]
        sidebar.js("document.querySelector('#arcla-archive-search').dispatchEvent("
                   "new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
        sidebar.wait("!(" + SHOWN + ")", what="Escape closes it")

        step("7. The space menu: Archive tabs after, 12 hours for a new space")
        sidebar.js("arcla.spaces.openEditor()")
        sel = "document.querySelector('#arcla-editor [data-archive].sel')?.textContent"
        assert sidebar.js(sel) == "12 hours", sidebar.js(sel)
        sidebar.js("document.querySelector('#arcla-editor [data-archive=\"168\"]').click()")
        sidebar.wait(f"{sel} == '7 days' && arcla.spaces.active.archiveAfter == 168", what="7 days")
        sidebar.js("document.querySelector('#arcla-editor [data-archive=\"12\"]').click()")
        sidebar.wait(f"{sel} == '12 hours'", what="back to 12 hours")
        sidebar.js("document.querySelector('#arcla-editor').hidePopover()")

        step("8. Thirteen hours later (after a restart): unused tabs below the line went; the rest stayed")
        browser.new_tab(url("Delta"))
        browser.new_tab(url("Epsilon"))
        wait_json(sidebar, ROWS, ["Epsilon", "Delta", "Beta two"], "three tabs")
        beta_id = sidebar.js("[...document.querySelectorAll('.row.tab')].find(r => r.textContent.includes('Beta two')).dataset.id")
        sidebar.js(f"arcla.top.handler.setPinnedRow({json.dumps(beta_id.split(':')[0])}, true)")
        wait_json(sidebar, ROWS, ["Beta two", "Epsilon", "Delta"], "Beta pinned")
        x, y, w, h = sidebar.js("(() => { const r = [...document.querySelectorAll('.row.tab')].find("
                                "r => r.textContent.includes('Epsilon')).getBoundingClientRect(); "
                                "return [r.x, r.y, r.width, r.height]; })()")
        for kind in ("mousePressed", "mouseReleased"):
            sidebar.send("Input.dispatchMouseEvent", type=kind, x=x + w / 2, y=y + h / 2, button="left", clickCount=1)
        sidebar.wait("document.querySelector('.row.tab[selected] .title')?.textContent == 'Epsilon'",
                     what="Epsilon on screen")
        time.sleep(3)  # the session and the Archive are written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session",
                                                         f"--arcla-clock-offset={13 * 3600}"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        try:
            wait_json(sidebar, ROWS, ["Beta two", "Epsilon"],
                      "Delta archived; the pinned row and the tab on screen stay")
        except AssertionError:
            print("targets:", [(t.get("type"), t.get("url")) for t in browser.targets()])
            sidebar.click("#arcla-archive-btn")
            time.sleep(1)
            print("archive:", sidebar.js("document.querySelector('#arcla-archive-list').innerText"))
            sidebar.js("document.querySelector('#arcla-archive .seg [data-scope=all]').click()")
            print("all:", sidebar.js("document.querySelector('#arcla-archive-list').innerText"))
            raise
        sidebar.click("#arcla-archive-btn")
        sidebar.wait(SHOWN, what="the Archive open")
        assert sorted(titles_only(sidebar.js(LIST))) == ["Alpha", "Delta"], sidebar.js(LIST)

        print(f"archive test passed; screenshot in {os.path.join(args.out, 'archive-window.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
