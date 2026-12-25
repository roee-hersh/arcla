"""The same tabs in every window, as in Arc (README.md, "Windows").

    python3 windows.py <Arcla.app/Contents/MacOS/Arcla> --out DIR

Every window shows the same rows: favorites, pinned rows, folders, splits and the tabs below the divider. A
row's page is in one window at a time; in the others its row stands for it. Choosing the row in another window
brings the page there (the same page: nothing reloads, what it holds is kept), and the window it left shows
"This tab is open in another window" with a button that brings it back. A tab opened, closed, pinned, made a
favorite or put in a folder in one window is so in all. A window that closes gives its pages to another
window. A private window shares nothing. A split moves whole. After a restart each row has one page.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys
import time
import urllib.request

import cdp


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><body style='background:%23fff'><h1>{title}</h1>"


# The rows as drawn: favorites as "*title", "folder:<name>" (open or closed is each window's own), a tab's
# title (indented in a folder), a split as "split:a+b", "|" for the divider.
ROWS = """
(() => [
  ...[...document.querySelectorAll('#favs:not([hidden]) .fav')].map(e => '*' + e.title),
  ...[...document.querySelectorAll('#rows > *')].map(e =>
    e.id == 'arcla-divider' ? '|' :
    e.matches('.row.folder') ? 'folder:' + e.querySelector('.title').textContent :
    e.matches('.row.split') ? 'split:' + [...e.querySelectorAll('.row.tab .title')].map(t => t.textContent).join('+') :
    e.matches('.row.tab') ? (e.hasAttribute('infolder') ? '  ' : '') + e.querySelector('.title').textContent :
    null).filter(x => x !== null)])()
"""
SELECTED = "document.querySelector('.row.tab[selected] .title')?.textContent"
READY = "document.documentElement.hasAttribute('arcla-ready')"
# The windows' widths, each its own (to know them apart). Each window stays partly uncovered by the other: a
# window the system sees as hidden draws nothing new.
FIRST, SECOND = 1040, 1000


def wait_rows(sidebar, want, what, timeout=cdp.TIMEOUT):
    try:
        sidebar.wait(f"JSON.stringify({ROWS}) == {json.dumps(json.dumps(want, separators=(',', ':')))}",
                     what=what, timeout=timeout)
    except AssertionError:
        print("rows:", sidebar.js(ROWS), flush=True)
        raise


def tab_row(title):
    return ("[...document.querySelectorAll('.row.tab, #favs .fav')].find(e => "
            f"(e.querySelector('.title')?.textContent ?? e.title) == {json.dumps(title)})")


def tab_id(sidebar, title):
    """The row's tab, as the browser knows it (its handle)."""
    return sidebar.js(f"{tab_row(title)}.dataset.id.split(':')[0]")


def choose(sidebar, title):
    """A click on the row, as a person's (the row's own click handler)."""
    sidebar.js(f"{tab_row(title)}.click()")


def browser_session(browser):
    """The browser's own debugging session (windows, targets, private profiles)."""
    with urllib.request.urlopen(f"http://127.0.0.1:{browser.port}/json/version", timeout=cdp.TIMEOUT) as r:
        url = json.load(r)["webSocketDebuggerUrl"]
    session = cdp.Page({"webSocketDebuggerUrl": url})
    browser.pages.append(session)
    return session


def sidebars(browser):
    return {t["id"]: t for t in browser.targets() if t.get("url") == "chrome://arcla/" and "webSocketDebuggerUrl" in t}


def new_sidebar(browser, before, what):
    end = time.time() + cdp.TIMEOUT
    while True:
        fresh = [t for i, t in sidebars(browser).items() if i not in before]
        if fresh:
            page = cdp.Page(fresh[0])
            browser.pages.append(page)
            page.wait(READY, what=f"{what}: its sidebar's first draw")
            return page
        if time.time() > end:
            raise AssertionError(f"no sidebar for {what}")
        time.sleep(0.1)


def pages_titled(browser, title):
    """The debugging targets of the pages with this title (a row stood for by another window is none)."""
    return [t for t in browser.targets() if t.get("type") == "page" and t.get("url") == page_url(title)]


def window_of(session, target_id):
    return session.send("Browser.getWindowForTarget", targetId=target_id)["windowId"]


def wait_window(session, target_id, window, what):
    end = time.time() + cdp.TIMEOUT
    while window_of(session, target_id) != window:
        if time.time() > end:
            raise AssertionError(f"timed out waiting for: {what} (it is in {window_of(session, target_id)})")
        time.sleep(0.05)


def mac_window(browser, width):
    """The browser's window of this width (the test gives each its own)."""
    end = time.time() + cdp.TIMEOUT
    while True:
        for w in browser._mac_windows():
            left, top, right, bottom = w["rect"]
            if right - left == width:
                return w["id"], (right - left, bottom - top)
        if time.time() > end:
            raise AssertionError(f"no window {width} wide: {browser._mac_windows()}")
        time.sleep(0.1)


def page_center(size):
    """The middle of the page's card: right of the 256 sidebar, inside the 8 around it."""
    w, h = size
    return (256 + w - 8) // 2, h // 2


def has_button(browser, window, size):
    """Whether the placeholder is drawn in the middle of the page: its dark line of text above the Bring It
    Here button. (The page's own text is at its top left.)"""
    width, height, data = browser._mac_grab(window)
    cx, cy = page_center(size)
    dark = 0
    for y in range(cy - 70, cy - 20):
        for x in range(cx - 150, cx + 150, 2):
            at = (y * width + x) * 4
            if max(data[at], data[at + 1], data[at + 2]) < 140:
                dark += 1
    return dark > 20


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, browser, profile = cdp.launch(args.binary, args=[page_url("Alpha")])
    kept = False
    try:
        s1 = browser.page("chrome://arcla/")
        s1.wait(READY, what="the sidebar's first draw")
        for title in ["Beta", "Gamma"]:
            browser.new_tab(page_url(title))
        wait_rows(s1, ["|", "Gamma", "Beta", "Alpha"], "three rows")
        choose(s1, "Alpha")
        s1.wait(f"{SELECTED} == 'Alpha'", what="Alpha on screen")
        session = browser_session(browser)
        alpha = browser.page(page_url("Alpha"))
        alpha.js("window.kept = 'still here'")
        w1 = window_of(session, alpha.info["id"])
        session.send("Browser.setWindowBounds", windowId=w1,
                     bounds={"left": 0, "top": 0, "width": FIRST, "height": 820})

        step("1. A second window shows the same rows, and its own new tab in all")
        before = sidebars(browser)
        delta = session.send("Target.createTarget", url=page_url("Delta"), newWindow=True)["targetId"]
        s2 = new_sidebar(browser, before, "the second window")
        w2 = window_of(session, delta)
        assert w2 != w1, "Delta opened in the first window"
        session.send("Browser.setWindowBounds", windowId=w2,
                     bounds={"left": 400, "top": 150, "width": SECOND, "height": 700})
        rows = ["|", "Delta", "Gamma", "Beta", "Alpha"]
        wait_rows(s2, rows, "the first window's rows in the second")
        wait_rows(s1, rows, "the second window's new tab in the first")
        for title in ["Alpha", "Beta", "Gamma", "Delta"]:
            assert len(pages_titled(browser, title)) == 1, f"{title} has a page in each window"
        mac1, size1 = mac_window(browser, FIRST)
        mac2, size2 = mac_window(browser, SECOND)

        step("2. Choosing a row in the second window brings its page there: the same page, nothing reloaded")
        choose(s2, "Alpha")
        wait_window(session, alpha.info["id"], w2, "Alpha's page in the second window")
        assert alpha.js("window.kept") == "still here", "Alpha's page was loaded again"
        s2.wait(f"{SELECTED} == 'Alpha'", what="Alpha on screen in the second window")
        assert s1.js(SELECTED) == "Alpha", "the first window went to another tab"
        wait_rows(s1, rows, "the first window's rows as they were")
        wait_rows(s2, rows, "the second window's rows as they were")
        assert len(pages_titled(browser, "Alpha")) == 1, "two pages for Alpha"

        step("3. The window it left says it is open in another window, with a button that brings it back")
        end = time.time() + cdp.TIMEOUT
        while not has_button(browser, mac1, size1):
            if time.time() > end:
                width, height, data = browser._mac_grab(mac1)
                cdp._write_png(os.path.join(args.out, "windows-placeholder.png"), width, height, data)
                raise AssertionError("no Bring It Here button in the first window")
            time.sleep(0.2)
        width, height, data = browser._mac_grab(mac1)
        cdp._write_png(os.path.join(args.out, "windows-placeholder.png"), width, height, data)
        cx, cy = page_center(size1)
        browser._mac_ask(f"click?id={mac1}&x={cx}&y={cy}")
        wait_window(session, alpha.info["id"], w1, "Alpha's page back in the first window")
        assert alpha.js("window.kept") == "still here", "Alpha's page was loaded again on the way back"
        assert s2.js(SELECTED) == "Alpha", "the second window went to another tab"
        end = time.time() + cdp.TIMEOUT
        while has_button(browser, mac1, size1):
            if time.time() > end:
                raise AssertionError("the button is still over Alpha's page")
            time.sleep(0.2)

        step("4. A tab opened, pinned, made a favorite or put in a named folder in one window is so in all")
        epsilon = session.send("Target.createTarget", url=page_url("Epsilon"))["targetId"]
        rows = ["|", "Epsilon", "Delta", "Gamma", "Beta", "Alpha"]
        wait_rows(s1, rows, "Epsilon in the first window")
        wait_rows(s2, rows, "Epsilon in the second window")
        s1.js(f"arcla.sidebar.setPinnedRow({json.dumps(tab_id(s1, 'Beta'))}, true)")
        rows = ["Beta", "|", "Epsilon", "Delta", "Gamma", "Alpha"]
        wait_rows(s1, rows, "Beta pinned in the first window")
        wait_rows(s2, rows, "Beta pinned in the second window")
        s2.js(f"arcla.sidebar.setFavorite({json.dumps(tab_id(s2, 'Gamma'))}, true)")
        rows = ["*Gamma", "Beta", "|", "Epsilon", "Delta", "Alpha"]
        wait_rows(s2, rows, "Gamma a favorite in the second window")
        wait_rows(s1, rows, "Gamma a favorite in the first window")
        s2.js(f"arcla.sidebar.moveToNewFolder({json.dumps(tab_id(s2, 'Delta'))})")
        s2.wait("document.activeElement?.matches('.arcla-folder-name')", what="the folder's name box")
        s2.js("(() => { const i = document.activeElement; i.value = 'Work'; "
              "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()")
        s2.js("[...document.querySelectorAll('.row.folder')].forEach(f => f.hasAttribute('open') || f.click())")
        s1.wait("!!document.querySelector('.row.folder')", what="the folder in the first window")
        s1.js("[...document.querySelectorAll('.row.folder')].forEach(f => f.hasAttribute('open') || f.click())")
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Epsilon", "Alpha"]
        wait_rows(s2, rows, "Delta in the folder Work in the second window")
        wait_rows(s1, rows, "Delta in the folder Work in the first window")

        step("5. A tab closed in one window closes in all, whichever window has its page")
        session.send("Target.closeTarget", targetId=epsilon)
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Alpha"]
        wait_rows(s1, rows, "Epsilon closed in the first window")
        wait_rows(s2, rows, "Epsilon closed in the second window")
        zeta = session.send("Target.createTarget", url=page_url("Zeta"))["targetId"]
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Zeta", "Alpha"]
        wait_rows(s1, rows, "Zeta in the first window")
        wait_rows(s2, rows, "Zeta in the second window")
        zeta_window = window_of(session, zeta)
        other = s2 if zeta_window == w1 else s1
        # Zeta's page goes on to a second page, so that it has history.
        browser.page(page_url("Zeta")).send("Page.navigate", url=page_url("Zeta2"))
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Zeta2", "Alpha"]
        wait_rows(s1, rows, "Zeta2 in the first window")
        wait_rows(s2, rows, "Zeta2 in the second window")
        # (Its row in the window without its page: the close button there.)
        other.js(f"{tab_row('Zeta2')}.querySelector('.close').click()")
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Alpha"]
        wait_rows(s1, rows, "Zeta closed from its stand-in, in the first window")
        wait_rows(s2, rows, "Zeta closed from its stand-in, in the second window")
        assert not pages_titled(browser, "Zeta2"), "Zeta's page is still open"

        step("5b. Reopen Closed Tab brings it back with its history")
        for kind in ("rawKeyDown", "keyUp"):
            alpha.key_event(type=kind, key="T", code="KeyT", windowsVirtualKeyCode=84, nativeVirtualKeyCode=84,
                            modifiers=10)
        end = time.time() + cdp.TIMEOUT
        while not pages_titled(browser, "Zeta2"):
            assert time.time() < end, "Zeta did not come back"
            time.sleep(0.1)
        back = cdp.Page(pages_titled(browser, "Zeta2")[0])
        browser.pages.append(back)
        back.wait("document.readyState == 'complete'", what="Zeta's page loaded again")
        assert back.js("history.length") >= 2, "Zeta came back without its history"
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Zeta2", "Alpha"]
        wait_rows(s1, rows, "Zeta back in the first window")
        wait_rows(s2, rows, "Zeta back in the second window")
        back.send("Page.close")
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Alpha"]
        wait_rows(s1, rows, "Zeta closed again, in the first window")
        wait_rows(s2, rows, "Zeta closed again, in the second window")

        step("5c. A sidebar that starts again keeps the rows, and a tab closed meanwhile stays closed")
        theta = session.send("Target.createTarget", url=page_url("Theta"))["targetId"]
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Theta", "Alpha"]
        wait_rows(s1, rows, "Theta in the first window")
        wait_rows(s2, rows, "Theta in the second window")
        s2.send("Runtime.evaluate", expression="location.reload()")
        session.send("Target.closeTarget", targetId=theta)
        s2.wait(READY, what="the second window's sidebar again")
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Alpha"]
        wait_rows(s1, rows, "Theta closed in the first window")
        wait_rows(s2, rows, "Theta closed in the second window, after its sidebar started again")
        time.sleep(1.5)  # (After the check a second after a window joins.)
        wait_rows(s1, rows, "Theta still closed in the first window")
        assert not pages_titled(browser, "Theta"), "Theta came back"

        step("6. A split moves whole")
        choose(s1, "Alpha")
        s1.wait(f"{SELECTED} == 'Alpha'", what="Alpha on screen")
        browser.new_tab(page_url("Eta"))
        rows = ["*Gamma", "folder:Work", "  Delta", "Beta", "|", "Eta", "Alpha"]
        wait_rows(s1, rows, "Eta in the first window")
        wait_rows(s2, rows, "Eta in the second window")
        eta = pages_titled(browser, "Eta")[0]
        eta_window = window_of(session, eta["id"])
        here, there = (s1, w2) if eta_window == w1 else (s2, w1)
        # (Both pages in the window that has Eta's.)
        choose(here, "Alpha")
        wait_window(session, alpha.info["id"], eta_window, "Alpha with Eta")
        here.js(f"arcla.top.handler.makeSplit({json.dumps(tab_id(here, 'Alpha'))}, {json.dumps(tab_id(here, 'Eta'))})")
        split_rows = lambda s: s.js(ROWS)
        end = time.time() + cdp.TIMEOUT
        while not (any(r.startswith("split:") for r in split_rows(s1)) and
                   any(r.startswith("split:") for r in split_rows(s2))):
            if time.time() > end:
                raise AssertionError(f"no split in both windows: {split_rows(s1)} / {split_rows(s2)}")
            time.sleep(0.05)
        split = [r for r in split_rows(s1) if r.startswith("split:")][0]
        assert split in split_rows(s2), f"the windows' splits differ: {split_rows(s1)} / {split_rows(s2)}"
        far = s2 if here is s1 else s1
        choose(far, "Eta")
        wait_window(session, eta["id"], there, "Eta's page in the other window")
        wait_window(session, alpha.info["id"], there, "Alpha's page with it, the split whole")
        assert alpha.js("window.kept") == "still here", "Alpha's page was loaded again in the split"

        step("7. A private window shares nothing")
        context = session.send("Target.createBrowserContext")["browserContextId"]
        before = sidebars(browser)
        private = session.send("Target.createTarget", url=page_url("Theta"), newWindow=True,
                               browserContextId=context)["targetId"]
        time.sleep(2)
        for s in (s1, s2):
            assert "Theta" not in json.dumps(s.js(ROWS)), "the private window's tab is in a shared window"
        fresh = [t for i, t in sidebars(browser).items() if i not in before]
        if fresh:
            ps = cdp.Page(fresh[0])
            browser.pages.append(ps)
            ps.wait(READY, what="the private window's sidebar")
            assert "Alpha" not in json.dumps(ps.js(ROWS)), f"the shared rows in the private window: {ps.js(ROWS)}"
        session.send("Target.closeTarget", targetId=private)
        session.send("Target.disposeBrowserContext", browserContextId=context)

        step("8. A window that closes gives its pages to the other window")
        if window_of(session, alpha.info["id"]) != w2:
            choose(s2, "Alpha")
            wait_window(session, alpha.info["id"], w2, "the split in the second window")
        rows = s1.js(ROWS)
        browser._asker = s1  # (asked through a sidebar that stays)
        browser._mac_ask(f"close?id={mac2}")
        wait_window(session, alpha.info["id"], w1, "Alpha's page in the first window")
        wait_window(session, eta["id"], w1, "Eta's page in the first window")
        assert alpha.js("window.kept") == "still here", "Alpha's page was loaded again"
        time.sleep(1)
        wait_rows(s1, rows, "the first window's rows as they were")
        for title in ["Alpha", "Beta", "Gamma", "Delta", "Eta"]:
            assert len(pages_titled(browser, title)) == 1, f"{title}: {len(pages_titled(browser, title))} pages"

        step("9. After a restart both windows have the same rows, and each row one page")
        before = sidebars(browser)
        session.send("Target.createTarget", url=page_url("Iota"), newWindow=True)
        s2 = new_sidebar(browser, before, "a new second window")
        rows = s1.js(ROWS)
        wait_rows(s2, rows, "the rows in the new second window")
        time.sleep(4)  # the session is written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        end = time.time() + cdp.TIMEOUT
        while len(sidebars(browser)) < 2:
            if time.time() > end:
                raise AssertionError("the two windows did not come back")
            time.sleep(0.1)
        restored = []
        for info in sidebars(browser).values():
            page = cdp.Page(info)
            browser.pages.append(page)
            page.wait(READY, what="a restored sidebar")
            restored.append(page)
        wait_rows(restored[1], restored[0].js(ROWS), "the same rows in both restored windows")
        time.sleep(3)  # (rows with no page get one a moment after the start)
        for title in ["Alpha", "Beta", "Gamma", "Delta", "Eta", "Iota"]:
            count = len(pages_titled(browser, title))
            assert count == 1, f"{title} has {count} pages after the restart"

        print(f"windows test passed; screenshot in {os.path.join(args.out, 'windows-placeholder.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
