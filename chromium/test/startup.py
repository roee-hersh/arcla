"""Milestone 1 of the Chromium port: it is Arcla, and a first start shows the browser, nothing else.

    py -3 startup.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Started the way a person starts it: without the switches that tell a browser it is under test.
No real sites: the page is a data: URL.
"""

import argparse
import os
import re
import sys
import time

import cdp


def step(text):
    print(f"step {text}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    url = "data:text/html,<title>Hello</title><h1>Hello</h1>"
    proc, browser, profile = cdp.launch(args.binary, args=[url], as_a_person=True)
    try:
        step("1. A first start opens one window: the browser, with the page asked for")
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        sidebar.wait("document.querySelector('.row.tab .title')?.textContent == 'Hello'", what="the tab's title")
        time.sleep(3)  # a welcome window or a bar over the page would have come by now
        windows = browser.windows()
        assert len(windows) == 1, windows

        step("2. The window is Arcla's, by name")
        assert windows[0] == "Hello - Arcla", windows

        step("3. No sign-in screen, no welcome tab: one tab")
        tabs = [t for t in browser.targets() if t["type"] == "page" and not t["url"].startswith("chrome://arcla")]
        assert [t["url"] for t in tabs] == [url], tabs

        step("4. No bar over the page (API keys, default browser, pin to taskbar): the page has its full height")
        page = browser.page(url)
        # (Asked again for a moment: just after it opens the window can still be at its first, tiny size.)
        for _ in range(30):
            client = browser.window_size()
            inner = page.js("[innerWidth, innerHeight]")
            if inner == [client[0] - 256 - 8, client[1] - 36 - 8]:
                break
            time.sleep(0.1)
        assert inner == [client[0] - 256 - 8, client[1] - 36 - 8], (client, inner)

        step("5. The pages that name the browser call it Arcla")
        browser.new_tab("chrome://version/")
        version = browser.page("chrome://version/")
        version.wait("document.readyState == 'complete'", what="chrome://version")
        text = version.js("document.body.innerText")
        assert re.search(r"^Arcla\s+159\.", text, re.M), text[:200]
        assert "The Chromium Authors" in text  # the engine's authors keep their credit
        assert version.js("document.title") == "About Version"

        shot = browser.screenshot(os.path.join(args.out, "startup-window.png"))
        print(f"startup test passed; screenshot in {shot}")
    finally:
        cdp.quit(proc, browser, profile)


if __name__ == "__main__":
    sys.exit(main())
