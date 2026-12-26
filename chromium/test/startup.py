"""Milestone 1 of the Chromium port: it is Arcla, and a first start shows the browser, nothing else.

    py -3 startup.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Started the way a person starts it: without the switches that tell a browser it is under test.
No real sites: the page is a data: URL.
"""

import argparse
import json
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
        # (A Mac's window has the page's name alone; the application's is in the menu bar.)
        assert windows[0] == ("Hello" if cdp.MAC else "Hello - Arcla"), windows

        step("3. No sign-in screen, no welcome tab: one tab")
        tabs = [t for t in browser.targets() if t["type"] == "page" and not t["url"].startswith("chrome://arcla")]
        assert [t["url"] for t in tabs] == [url], tabs

        step("4. No bar over the page (API keys, default browser, pin to taskbar): the page has its full height")
        page = browser.page(url)
        # (Asked again for a moment: just after it opens the window can still be at its first, tiny size.)
        for _ in range(30):
            client = browser.window_size()
            inner = page.js("[innerWidth, innerHeight]")
            if inner == [client[0] - 256 - 8, client[1] - cdp.TOP - 8]:
                break
            time.sleep(0.1)
        assert inner == [client[0] - 256 - 8, client[1] - cdp.TOP - 8], (client, inner)

        step("5. The pages that name the browser call it Arcla")
        browser.new_tab("chrome://version/")
        version = browser.page("chrome://version/")
        # readyState can be "complete" on the document the tab had before
        # chrome://version replaced it, with no body yet: wait for the text.
        version.wait("document.readyState == 'complete' && document.body"
                     " && document.body.innerText.includes('Chromium Authors')",
                     what="chrome://version")
        text = version.js("document.body.innerText")
        assert re.search(r"^Arcla\s+159\.", text, re.M), text[:200]
        assert "The Chromium Authors" in text  # the engine's authors keep their credit
        assert version.js("document.title") == "About Version"

        shot = browser.screenshot(os.path.join(args.out, "startup-window.png"))
    finally:
        cdp.quit(proc, browser, profile, keep_profile=True)

    def crash():
        """The last run ended without a clean exit (killed, a crash): what its Preferences say then."""
        preferences = os.path.join(profile, "Default", "Preferences")
        with open(preferences, encoding="utf-8") as f:
            prefs = json.load(f)
        prefs.setdefault("profile", {})["exit_type"] = "Crashed"
        with open(preferences, "w", encoding="utf-8") as f:
            json.dump(prefs, f)

    def restore_bubble(browser, wait=10):
        end = time.time() + wait
        while time.time() < end and not any("Restore" in w for w in browser.windows()):
            time.sleep(0.2)
        return any("Restore" in w for w in browser.windows())

    step("6. A start after a crash brings the window back as it was, as in Arc: its tabs, no restore bubble")
    # (Chromium opened a new tab and asked in a bubble; the next save, bubble missed, lost every tab: the
    # spaces' pinned tabs and favorites with them.)
    crash()
    proc, browser, profile = cdp.launch(args.binary, profile=profile, as_a_person=True)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar after a crash")
        sidebar.wait("[...document.querySelectorAll('.row.tab .title')].some(t => t.textContent == 'Hello')",
                     what="the tab from before the crash")
        assert proc.poll() is None, f"the browser stopped, code {proc.poll()}"
        assert not restore_bubble(browser, wait=3), browser.windows()
    finally:
        cdp.quit(proc, browser, profile, keep_profile=True)

    step("7. A second crash right after that start is Chromium's way: a restore bubble, at the window's top right")
    # (The restore itself may be what crashed: a crash at every start must not come back every time.)
    # (Chromium anchors that bubble to its menu button, hidden in Arcla: it stopped there, at every start.)
    crash()
    proc, browser, profile = cdp.launch(args.binary, profile=profile, as_a_person=True)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar after a second crash")
        found = restore_bubble(browser)
        assert proc.poll() is None, f"the browser stopped, code {proc.poll()}"
        assert found, browser.windows()
        # The bubble is at the window's top right, as in Chrome, not somewhere off it (it has no menu button to
        # point at). A bubble's window takes in its shadow: 16 px of it may stand out.
        rects = dict(browser.window_rects())
        bubble = next(r for t, r in rects.items() if "Restore" in t)
        main = next(r for t, r in rects.items() if t.endswith("- Arcla") or (cdp.MAC and "Restore" not in t))
        assert main[0] - 16 <= bubble[0] and bubble[2] <= main[2] + 16, rects
        assert main[1] - 16 <= bubble[1] <= main[1] + 80 and bubble[3] <= main[3] + 16, rects
        assert bubble[0] > (main[0] + main[2]) / 2, rects
        print(f"startup test passed; screenshot in {shot}")
    finally:
        cdp.quit(proc, browser, profile)


if __name__ == "__main__":
    sys.exit(main())
