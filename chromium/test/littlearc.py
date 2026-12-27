"""Little Arcla and links from other apps in the Chromium build (docs/firefox-design.md, "Little Arcla
and links from other apps").

    py -3 littlearc.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A link "from another app" is a second process started on the same profile with the address, which hands
it to the running browser, as Windows does when the browser is the default one. The default browser is
never changed, and nothing is registered with Windows. Pages come from a server on this PC (127.0.0.1,
and the same server as "localhost", a second site). The menus are the browser's own: they are opened
and chosen from with window messages. No real mouse or keyboard is used.

It checks: a link from another app opens in Little Arcla (a small window without the sidebar, with
Arcla's bar: the address and "Open in <space>"); the button moves the page into the space as the first
row, without loading it again; a rule made from the sidebar's menu sends a site's links to its space;
closing a Little Arcla closes the page; the default (Little Arcla, or the current space); Add a Site;
the most specific rule wins; a rule can be changed and removed; links clicked in Arcla are unchanged,
also from a Little Arcla (its new tab goes to the main window); the quick search (Ctrl+Alt+N); the
bar's menu of spaces; a Little Arcla and the rules come back after a restart; a link that starts Arcla
goes to a Little Arcla; on a Mac, a link macOS hands over opens, and Arcla does not offer to take
other apps' sign-in sessions.
"""
import argparse
import ctypes
import http.server
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
from menus import popups, new_popup  # noqa: E402

user32 = cdp.user32()
VK_UP, VK_DOWN, VK_RIGHT, VK_RETURN = 0x26, 0x28, 0x27, 0x0D
LITTLE = "chrome://arcla/little.html"
PORT = [0]


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.strip("/") or "a"
        title = "Page " + name.replace("/", " ").upper()
        body = (f"<!doctype html><meta charset=utf-8><title>{title}</title>"
                "<body style='margin:0;font:16px sans-serif;background:#fff'>"
                f"<a id=blank href='http://localhost:{PORT[0]}/clicked-{name.replace('/', '-')}' target=_blank "
                "style='position:absolute;left:20px;top:20px;width:200px;height:30px;font:18px sans-serif'>new tab</a>"
                f"<h1 style='position:absolute;left:20px;top:80px;font:28px sans-serif'>{title}</h1>"
                "<p style='position:absolute;left:20px;top:140px;width:600px;line-height:1.6'>"
                + "A page that came from another app. " * 14 + "</p></body>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# The main window's sidebar: the space on screen, its rows below the line, the row selected.
MAIN = """
(() => {
  const rows = [...document.querySelectorAll('#rows > *')];
  const line = rows.findIndex(e => e.id == 'arcla-divider');
  const title = e => e.querySelector('.title').textContent;
  return {
    space: document.querySelector('#arcla-space-name').textContent,
    below: rows.slice(line).filter(e => e.matches('.row.tab')).map(title),
    selected: document.querySelector('.row.tab[selected] .title')?.textContent ?? '',
  };
})()
"""

# Little Arcla's bar.
BAR = """
(() => {
  const r = e => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(Math.round); };
  const q = s => document.querySelector(s);
  const look = getComputedStyle(document.documentElement);
  return {
    size: [innerWidth, innerHeight],
    bar: r(q('#arcla-little-bar')),
    address: q('#arcla-little-address').value,
    focus: document.activeElement?.id || '',
    button: q('#arcla-little-open').textContent,
    off: q('#arcla-little-open').disabled,
    icon: !q('.arcla-little-icon').hidden,
    bg: look.getPropertyValue('--arcla-bg1'),
  };
})()
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    PORT[0] = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT[0]}"
    other = f"http://localhost:{PORT[0]}"

    def start(profile=None, extra=()):
        proc, browser, profile = cdp.launch(args.binary, args=list(extra), profile=profile, route_links=True, size=None)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        return proc, browser, profile, sidebar

    proc, browser, profile, sidebar = start()
    kept = False
    try:
        def send(url):
            """Another app opens a link with Arcla: a second process on the same profile hands it over."""
            r = subprocess.run([args.binary, f"--user-data-dir={profile}", "--no-first-run",
                                "--no-default-browser-check", url],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            assert r.returncode == 0, f"the second process for {url} ended with {r.returncode}"

        def targets(url=None):
            return [t for t in browser.targets() if url is None or t.get("url") == url]

        def wait(test, what, timeout=20):
            end = time.time() + timeout
            while True:
                found = test()
                if found:
                    return found
                assert time.time() < end, f"timed out waiting for: {what}"
                time.sleep(0.2)

        def attach(url, what):
            info = wait(lambda: targets(url), what)[0]
            page = cdp.Page(info)
            page.info = info
            return page

        def little_on(url, what):
            """The bar and the page of the Little Arcla showing `url`."""
            page = attach(url, what)
            bar = attach(LITTLE, "Little Arcla's bar")
            bar.wait(f"document.querySelector('#arcla-little-address').value == {json.dumps(url)} || "
                     f"document.activeElement?.id == 'arcla-little-address'", what=f"the bar on {url}")
            return bar, page

        def no_little():
            wait(lambda: not targets(LITTLE), "no Little Arcla open")

        def main_state():
            return sidebar.js(MAIN)

        def wait_main(want, what):
            end = time.time() + 20
            while True:
                s = main_state()
                if all(s[k] == v for k, v in want.items()):
                    return s
                assert time.time() < end, f"timed out waiting for {what}: {s}"
                time.sleep(0.2)

        def menu(*keys, shot=None):
            """The sidebar's own menu, opened where there is no row, and keys sent to it."""
            before = popups(browser.pid)
            sidebar.js("arcla.top.handler.showSidebarMenu(120, 600)")
            root, _ = new_popup(browser.pid, before, "the sidebar's menu")
            time.sleep(0.3)
            for vk in keys:
                had = len(popups(browser.pid))
                user32.PostMessageW(root, 0x0100, vk, 0)
                time.sleep(0.25)
                if vk == VK_RIGHT:
                    # A submenu is a window of its own: the next key is for it, so wait until it is
                    # there (on a busy computer 0.25 s is not always enough).
                    end = time.time() + 5
                    while len(popups(browser.pid)) <= had and time.time() < end:
                        time.sleep(0.05)
                    time.sleep(0.15)
            if shot:
                # The submenus are windows of their own: one picture each.
                for at, hwnd in enumerate(h for h in popups(browser.pid) if h not in before):
                    width, height, data = cdp._grab_window(hwnd)
                    cdp._write_png(os.path.join(args.out, shot.replace(".png", f"-{at}.png")), width, height, data)
                user32.PostMessageW(root, 0x0100, 0x1B, 0)
                user32.PostMessageW(root, 0x0100, 0x1B, 0)
                user32.PostMessageW(root, 0x0100, 0x1B, 0)
            end = time.time() + 10
            while root in popups(browser.pid) and time.time() < end:
                time.sleep(0.1)
            assert root not in popups(browser.pid), "the menu closed"
            time.sleep(0.3)

        # The menu's lines, by keys: Up from nothing is its last line, Keyboard Shortcuts...; above it are
        # Block Ads and Trackers, Profiles..., Import Spaces..., Export Spaces..., Import from Chrome... and then
        # "Links from other apps" (Import from Arc... is greyed without Arc, and passed over).
        APPS = (VK_UP, VK_UP, VK_UP, VK_UP, VK_UP, VK_UP, VK_UP, VK_RIGHT)

        def go_space(name):
            sidebar.js(f"document.querySelector('.arcla-space-dot[title={name}]').click()")
            wait_main({"space": name}, f"the {name} space")

        # A second space, Work.
        sidebar.js("document.querySelector('#arcla-add-space').click(); document.querySelector('#arcla-add-menu [data-item=space]').click()")
        sidebar.wait("document.querySelector('#arcla-editor').matches(':popover-open')", what="the new space's menu")
        sidebar.js("(() => { const i = document.querySelector('#arcla-sp-name'); i.value = 'Work';"
                   "i.dispatchEvent(new Event('input')); document.querySelector('#arcla-editor').hidePopover(); })()")
        wait_main({"space": "Work"}, "the Work space")
        go_space("Personal")
        first_window = set(popups(browser.pid))

        step("1. A link from another app opens in Little Arcla: a small window, no sidebar, Arcla's bar")
        send(base + "/a")
        bar, page = little_on(base + "/a", "a Little Arcla on page A")
        # In front of the main window, which is shown after the link went its way (a sign-in page a VPN
        # app opens must not be hidden behind it).
        wait(lambda: page.js("document.hasFocus()") and not sidebar.js("document.hasFocus()"),
             "the Little Arcla in front of the main window")
        s = bar.js(BAR)
        assert s["size"][1] == 36 and s["bar"] == [0, 0, s["size"][0], 36], s
        assert s["address"] == base + "/a" and s["button"] == "Open in Personal" and not s["off"] and s["icon"], s
        assert s["bg"] == "hsl(258 64.8% 85%)", s["bg"]
        assert len(targets("chrome://arcla/")) == 1, "the small window has a sidebar of its own"
        windows = {h: r for h, r in popups(browser.pid).items() if h not in first_window}
        assert len(windows) == 1, windows
        hwnd, (left, top, right, bottom) = next(iter(windows.items()))
        # 900 x 640 inside the window's frame: the bar and the page (the title bar is above them).
        assert 900 <= right - left <= 920 and 660 <= bottom - top <= 720, (right - left, bottom - top)
        time.sleep(1.5)
        width, height, data = cdp._grab_window(hwnd)
        cdp._write_png(os.path.join(args.out, "littlearc.png"), width, height, data)
        inner = page.js("[innerWidth, innerHeight]")
        # Nothing beside the page, and only the title bar and the bar above it.
        assert inner[0] == s["size"][0] == 900 and 560 <= inner[1] <= 640, (inner, s["size"])
        assert "Page A" not in main_state()["below"], main_state()
        width, height, data = cdp._grab_window(hwnd)
        cdp._write_png(os.path.join(args.out, "littlearc.png"), width, height, data)

        step("2. Its button moves the page into the space as the first row, without loading it again")
        page.js("window.kept = 'still here'")
        bar.js("document.querySelector('#arcla-little-open').click()")
        no_little()
        wait_main({"space": "Personal", "selected": "Page A"}, "page A a tab of Personal")
        assert main_state()["below"][0] == "Page A", main_state()
        assert page.js("window.kept") == "still here", "the page was loaded again"
        assert set(popups(browser.pid)) == first_window, ("the small window is still there",
                                                            popups(browser.pid), first_window)

        step("3. A rule from the menu (Send 127.0.0.1 to > Work): that site's links open as a tab of Work")
        menu(*APPS, VK_UP, VK_UP, VK_RIGHT, VK_DOWN, VK_DOWN, VK_RETURN)
        send(base + "/b")
        wait_main({"space": "Work", "selected": "Page B"}, "page B in Work, on screen")
        assert main_state()["below"][0] == "Page B", main_state()
        assert not targets(LITTLE), "a Little Arcla opened for a site with a rule"

        step("4. A site with no rule goes to the default, Little Arcla; closing it closes the page")
        send(other + "/c")
        bar, page = little_on(other + "/c", "a Little Arcla on page C")
        assert bar.js(BAR)["button"] == "Open in Work", bar.js(BAR)
        assert main_state()["space"] == "Work", "the space on screen changed"
        hwnd = [h for h in popups(browser.pid) if h not in first_window][0]
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE, as its close button sends
        no_little()
        wait(lambda: not targets(other + "/c"), "page C closed")

        step("5. Default set to the current space (the menu): a site with no rule opens there")
        go_space("Personal")
        menu(*APPS, VK_DOWN, VK_RETURN)
        send(other + "/d")
        wait_main({"space": "Personal", "selected": "Page D"}, "page D in Personal")
        assert main_state()["below"][0] == "Page D" and not targets(LITTLE), main_state()
        menu(*APPS, VK_RETURN)  # back to Little Arcla

        step("6. Add a Site: a card in the sidebar; what is not a site is refused")
        menu(*APPS, VK_UP, VK_RETURN)
        sidebar.wait("document.querySelector('#arcla-link-editor')?.matches(':popover-open')", what="the card")
        assert sidebar.js("document.activeElement?.id") == "arcla-link-site"
        assert sidebar.js("document.querySelector('#arcla-link-editor .hint').textContent") == \
            "Links to this site from other apps will open in Personal."

        def type_site(text):
            sidebar.js("(() => { const i = document.querySelector('#arcla-link-site'); i.value = "
                       f"{json.dumps(text)}; i.dispatchEvent(new Event('input'));"
                       "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()")

        type_site("not a site")
        sidebar.wait("document.querySelector('#arcla-link-editor .hint').hasAttribute('error')", what="the refusal")
        assert sidebar.js("document.querySelector('#arcla-link-editor .hint').textContent") == \
            "\u201cnot a site\u201d is not a web site."
        browser.screenshot(os.path.join(args.out, "littlearc-add-site.png"))
        type_site("localhost")
        sidebar.wait("!document.querySelector('#arcla-link-editor').matches(':popover-open')", what="the card closed")
        menu(*APPS, VK_UP, VK_RETURN)
        sidebar.wait("document.querySelector('#arcla-link-editor')?.matches(':popover-open')", what="the card again")
        type_site("www.localhost/deep/")
        sidebar.wait("!document.querySelector('#arcla-link-editor').matches(':popover-open')", what="the card closed")

        step("7. The most specific rule wins; a rule is changed and removed from its line")
        # The rules, in the menu's order: 127.0.0.1, localhost, localhost/deep (after the two defaults).
        rule = lambda i: (*APPS, *([VK_DOWN] * (2 + i)), VK_RIGHT)  # noqa: E731
        menu(*rule(2), VK_RETURN)  # localhost/deep to Little Arcla
        send(other + "/deep/x")
        bar, page = little_on(other + "/deep/x", "a Little Arcla for localhost/deep")
        user32.PostMessageW([h for h in popups(browser.pid) if h not in first_window][0], 0x0010, 0, 0)
        no_little()
        go_space("Work")
        send(other + "/e")
        wait_main({"space": "Personal", "selected": "Page E"}, "localhost's link in Personal")
        menu(*rule(1), shot="littlearc-rules-menu.png")
        menu(*rule(1), VK_DOWN, VK_DOWN, VK_RETURN)  # localhost to Work
        send(other + "/f")
        wait_main({"space": "Work", "selected": "Page F"}, "localhost's link in Work")
        menu(*rule(2), VK_UP, VK_RETURN)  # Remove localhost/deep
        send(other + "/deep/y")
        wait_main({"space": "Work", "selected": "Page DEEP Y"}, "localhost/deep follows localhost again")
        assert not targets(LITTLE), "the removed rule still sends to Little Arcla"

        step("8. Links clicked inside Arcla are unchanged: a link to a new tab opens a tab in the window")
        deep = attach(other + "/deep/y", "the page on screen")
        count = len(main_state()["below"])
        for kind in ("mousePressed", "mouseReleased"):
            deep.send("Input.dispatchMouseEvent", type=kind, x=60, y=35, button="left", clickCount=1)
        wait_main({"selected": "Page CLICKED-DEEP-Y"}, "the clicked link's tab")
        assert len(main_state()["below"]) == count + 1 and not targets(LITTLE), main_state()

        step("9. Quick search: Ctrl+Alt+N opens an empty Little Arcla, ready for an address")
        clicked = attach(other + "/clicked-deep-y", "the page on screen")
        for kind in ("rawKeyDown", "keyUp"):
            clicked.key_event(type=kind, key="n", code="KeyN", windowsVirtualKeyCode=78,
                         nativeVirtualKeyCode=78, modifiers=3)
        bar = attach(LITTLE, "an empty Little Arcla")
        bar.wait("document.activeElement?.id == 'arcla-little-address'", what="the cursor in the address box")
        s = bar.js(BAR)
        assert s["address"] == "" and not s["icon"] and s["button"] == "Open in Work", s
        hwnd = [h for h in popups(browser.pid) if h not in first_window][0]
        width, height, data = cdp._grab_window(hwnd)
        cdp._write_png(os.path.join(args.out, "littlearc-quick-search.png"), width, height, data)
        bar.js("(() => { const i = document.querySelector('#arcla-little-address'); i.value = "
               f"{json.dumps(base + '/g')}; i.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Enter', bubbles: true}})); }})()")
        page = attach(base + "/g", "the typed address in the Little Arcla")
        bar.wait(f"document.activeElement?.id != 'arcla-little-address' && "
                 f"document.querySelector('#arcla-little-address').value == {json.dumps(base + '/g')}",
                 what="the bar on page G")

        step("10. A link the page opens in a new tab goes to the main window as a tab")
        page.wait("document.readyState == 'complete'", what="page G loaded")
        for kind in ("mousePressed", "mouseReleased"):
            page.send("Input.dispatchMouseEvent", type=kind, x=60, y=35, button="left", clickCount=1)
        wait_main({"selected": "Page CLICKED-G"}, "the Little Arcla's link as a tab of the main window")
        assert len(targets(LITTLE)) == 1 and targets(base + "/g"), "the Little Arcla is gone"

        step("11. The bar's menu moves it into another space")
        go_space("Personal")
        bar.wait("document.querySelector('#arcla-little-open').textContent == 'Open in Personal'",
                 what="the button follows the main window's space")
        page.js("window.kept = 'still here'")
        before = popups(browser.pid)
        bar.js("document.querySelector('#arcla-little-more').click()")
        spaces, box = new_popup(browser.pid, before, "the bar's menu")
        time.sleep(0.3)
        width, height, data = cdp._grab_window(spaces)
        cdp._write_png(os.path.join(args.out, "littlearc-spaces-menu.png"), width, height, data)
        for vk in (VK_DOWN, VK_DOWN, VK_RETURN):  # Open in Personal, Open in Work
            user32.PostMessageW(spaces, 0x0100, vk, 0)
            time.sleep(0.25)
        no_little()
        wait_main({"space": "Work", "selected": "Page G"}, "page G in Work")
        assert main_state()["below"][0] == "Page G", main_state()
        # (A Little Arcla's page has the logins of the space the window was in when it opened, here Work's,
        # so it moves there as it is. Into a space with other logins it is opened again: logins.py, Move to Space.)
        assert page.js("window.kept") == "still here", "the page was loaded again"

        step("12. After a restart: a Little Arcla open at quit comes back as one; the rules are kept")
        send(other + "/h")  # localhost: a tab of Work
        wait_main({"space": "Work", "selected": "Page H"}, "page H in Work")
        menu(*rule(1), VK_RETURN)  # localhost to Little Arcla
        send(other + "/i")
        little_on(other + "/i", "a Little Arcla on page I")
        time.sleep(3)  # the session is written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        with open(os.path.join(profile, "Default", "Preferences"), encoding="utf-8") as f:
            links = json.load(f)["arcla"]["links"]
        work = [r["to"] for r in links["rules"] if r["site"] == "127.0.0.1"]
        assert sorted(r["site"] for r in links["rules"]) == ["127.0.0.1", "localhost"] and work, links
        assert {"site": "localhost", "to": "little"} in links["rules"], links
        proc, browser, profile, sidebar = start(profile, ["--restore-last-session"])
        kept = False
        bar, page = little_on(other + "/i", "the Little Arcla, back")
        s = bar.js(BAR)
        assert s["size"][1] == 36 and s["address"] == other + "/i" and s["button"].startswith("Open in "), s
        assert len(targets("chrome://arcla/")) == 1, "it came back as a main window"
        assert "Page I" not in main_state()["below"], main_state()
        send(base + "/j")
        wait_main({"space": "Work", "selected": "Page J"}, "127.0.0.1's rule after the restart")

        step("13. A link that starts Arcla goes to a Little Arcla; the main window opens as usual")
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, profile, sidebar = start(profile, [other + "/k"])
        kept = False
        bar, page = little_on(other + "/k", "a Little Arcla on page K")
        # In front of the main window restored behind it, and it stays there.
        wait(lambda: page.js("document.hasFocus()"), "the Little Arcla in front at start")
        time.sleep(2)
        assert page.js("document.hasFocus()"), "the restored main window came in front of the Little Arcla"
        assert len(targets("chrome://arcla/")) == 1 and "Page K" not in main_state()["below"], main_state()

        step("14. On a Mac, a link macOS hands over (an Apple event) to a window with only a New Tab opens there")
        # The link is inserted above the New Tab, which then closes: the index it had was the link's tab.
        # (`open -a` reaches the copy of the app that is running: only when no other Arcla runs.)
        others = subprocess.run(["pgrep", "-f", "Arcla.app/Contents/MacOS/Arcla( |$)"], capture_output=True,
                                text=True).stdout.split()
        mine = {str(proc.pid)}
        if sys.platform != "darwin" or set(others) - mine:
            print("  (skipped: not a Mac, or another Arcla is running)")
        else:
            cdp.quit(proc, browser, profile)
            fresh = tempfile.mkdtemp(prefix="arcla-cr-")
            os.makedirs(os.path.join(fresh, "Default"))
            with open(os.path.join(fresh, "Default", "Preferences"), "w") as f:
                json.dump({"arcla": {"links": {"default": "space"}}}, f)
            proc, browser, profile, sidebar = start(fresh)
            assert [t["url"] for t in targets() if t["url"].startswith("http")] == [], targets()
            app = os.path.abspath(os.path.join(os.path.dirname(args.binary), "..", ".."))
            subprocess.run(["open", "-a", app, other + "/l"], check=True, timeout=30)
            wait_main({"selected": "Page L"}, "page L as a tab of the window")
            wait(lambda: targets(other + "/l"), "page L kept open")
            time.sleep(1)
            assert targets(other + "/l") and not targets(LITTLE), main_state()

        step("15. On a Mac, Arcla does not offer to take other apps' sign-in sessions (macOS gives them to Safari)")
        # ASWebAuthenticationSession: an app signed ad hoc seems never to be handed one, and the app
        # that asked waits for ever (docs/chromium-mac.md, "Giving it to other people").
        if sys.platform != "darwin":
            print("  (skipped: not a Mac)")
        else:
            plist = os.path.join(os.path.dirname(os.path.abspath(args.binary)), "..", "Info.plist")
            with open(plist, "rb") as f:
                info = plistlib.load(f)
            assert "ASWebAuthenticationSessionWebBrowserSupportCapabilities" not in info, plist
            schemes = [s for t in info["CFBundleURLTypes"] for s in t["CFBundleURLSchemes"]]
            assert "https" in schemes, schemes
        print("littlearc: all 15 steps passed")
    finally:
        cdp.quit(proc, browser, profile, keep_profile=kept)
        server.shutdown()


if __name__ == "__main__":
    main()
