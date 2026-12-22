"""Boosts in the Chromium build (docs/firefox-design.md, "Boosts"): zapping elements off a site, its
own CSS, a font and a tint, kept for that site only.

    py -3 boosts.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Two sites come from servers on this PC (127.0.0.1 on two ports, so two origins) and serve the same
page; "localhost" on the first port is a third. Nothing is fetched from the internet.

It checks: no bolt on one of the browser's own pages, and Boost This Site... off there; on a web page
the bolt is there (with Copy link, which puts the address on a test clipboard) and not lit, and
the card opens under the pill from it and from the
sidebar's menu; Zap closes the card, shows the bar and outlines the element under the pointer; a click
removes an element (and does not follow a link); Esc on the page, Esc in the sidebar and Done end it
and bring the card back; zaps stay after a reload, and the other sites keep the elements; a zap comes
back from the card's list; CSS applies as it is typed and after a reload, wins over the page's own
style, imports nothing and does not reach the other site; a font (code keeps its own) and a tint; all
of a site's Boosts off and on again; the site inside a frame of another site's page has its Boosts,
and the page around it none; everything is there after a restart and the page's text is not in the
profile; a private window applies them and shows the bolt lit, but opens no card; Remove all Boosts.
Screenshots: Zap, the card, the lit bolt.
"""
import argparse
import ctypes
import http.server
import json
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
from menus import popups, new_popup  # noqa: E402

user32 = cdp.user32()
VK_DOWN, VK_RETURN, VK_ESCAPE = 0x28, 0x0D, 0x1B

PAGE = """<!doctype html><meta charset=utf-8><title>{title}</title>
<style>body {{ font-family: Arial, sans-serif; margin: 24px; }} .banner {{ background: #ffd166; padding: 20px; }}</style>
<body><h1 id=title style="color: rgb(200, 0, 0)">{title}</h1>
<div class="banner promo"><p>Big sale banner</p></div>
<p class=text>Some text of the page.</p><h2>A second heading</h2>
<p><a id=link href="/elsewhere">A link that must not be followed while zapping</a></p>
<p><code id=code>code()</code></p><pre><span id=hl>highlighted()</span></pre>
<script>
// Inside a frame: what it looks like, told to the page around it.
if (parent != window) {{
  setInterval(() => parent.postMessage({{
    banner: getComputedStyle(document.querySelector('.banner')).display,
    h1: getComputedStyle(document.querySelector('h1')).color,
  }}, '*'), 150);
}}
</script>"""

FRAMED = """<!doctype html><meta charset=utf-8><title>Around</title>
<body><h1 style="color: rgb(200, 0, 0)">Around</h1><div class="banner promo"><p>Outer banner</p></div>
<iframe src="{inner}" width=600 height=300></iframe>
<script>window.inner = null; addEventListener('message', e => {{ window.inner = e.data; }});</script>"""

REQUESTS = []  # every path asked for, to see that nothing an imported sheet names is fetched
INNER = [""]


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    title = "Site"

    def do_GET(self):
        REQUESTS.append(self.path)
        path = self.path.split("?")[0]
        if path == "/":
            body, code = PAGE.format(title=self.title).encode(), 200
        elif path == "/framed":
            body, code = FRAMED.format(inner=INNER[0]).encode(), 200
        elif path == "/elsewhere":
            body, code = b"<!doctype html><title>Elsewhere</title>Followed the link", 200
        else:
            body, code = b"", 404
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve(title):
    handler = type("Handler", (Pages,), {"title": title})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


PILL = """
(() => {
  const b = document.getElementById('arcla-boost-btn');
  const pill = document.getElementById('pill');
  const r = e => { const x = e.getBoundingClientRect(); return [x.x, x.y, x.width, x.height].map(Math.round); };
  return {
    hidden: b.hidden, disabled: b.disabled, title: b.title,
    lit: pill.hasAttribute('arcla-boosted'),
    opacity: getComputedStyle(b).opacity,
    box: r(b), pill: r(pill), text: r(document.getElementById('pill-text')),
    shown: document.getElementById('pill-text').textContent,
  };
})()
"""

CARD = """
(() => {
  const c = document.getElementById('arcla-boosts');
  const open = c.matches(':popover-open');
  const b = c.getBoundingClientRect();
  return {
    open,
    box: [b.x, b.y, b.width, b.height].map(Math.round),
    site: c.querySelector('.site')?.textContent ?? '',
    on: c.querySelector('#arcla-boosts-on')?.getAttribute('aria-checked') ?? '',
    zaps: [...c.querySelectorAll('.zap-row .sel')].map(e => e.textContent),
    font: c.querySelector('[data-font].sel')?.dataset.font ?? null,
    tint: c.querySelector('[data-tint].sel')?.dataset.tint ?? null,
    css: c.querySelector('textarea')?.value ?? '',
    remove: !!c.querySelector('#arcla-boosts-remove') && !c.querySelector('#arcla-boosts-remove').hidden,
    width: innerWidth,
  };
})()
"""

LOOK = """
(() => {
  const d = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).display : 'missing'; };
  const c = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).color : 'missing'; };
  const f = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).fontFamily : 'missing'; };
  const after = getComputedStyle(document.documentElement, '::after');
  return {
    url: location.href, banner: d('.banner'), link: d('#link'), h1: c('h1'), h2: c('h2'),
    font: f('.text'), code: f('#code'), hl: f('#hl'),
    tint: after.content != 'none' && after.position == 'fixed',
    outline: !!document.getElementById('arcla-zap-outline'),
    inner: window.inner ?? null,
  };
})()
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server_a, port_a = serve("Site A")
    server_b, port_b = serve("Site B")
    site_a, site_b = f"http://127.0.0.1:{port_a}", f"http://127.0.0.1:{port_b}"
    site_c = f"http://localhost:{port_a}"
    INNER[0] = site_a + "/"

    state = {}
    clip = os.path.join(tempfile.mkdtemp(prefix="arcla-clip-"), "clipboard.txt")

    def start(profile=None, extra=(), first="chrome://newtab/"):
        # (Without an address the window opens on a new tab, one of the browser's own pages.)
        pages = [] if first.startswith("chrome:") else [first]
        proc, browser, profile = cdp.launch(args.binary, args=[*extra, *pages, f"--arcla-test-clipboard={clip}"],
                                            profile=profile)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        tab = browser.page(first)
        state.update(proc=proc, browser=browser, profile=profile, sidebar=sidebar, tab=tab)

    start()
    kept = False
    try:
        def sidebar():
            return state["sidebar"]

        def tab():
            return state["tab"]

        def pill():
            return sidebar().js(PILL)

        def card():
            return sidebar().js(CARD)

        def look():
            return tab().js(LOOK)

        def wait(read, test, what, timeout=10):
            end = time.time() + timeout
            while True:
                try:
                    value = read()
                except RuntimeError as e:  # the page is between two documents
                    value = {"error": str(e)}
                if "error" not in value and test(value):
                    return value
                assert time.time() < end, f"timed out waiting for {what}: {value}"
                time.sleep(0.15)

        def go(url):
            tab().js("window.__old = true")
            tab().send("Page.navigate", url=url)
            tab().wait("!window.__old && document.readyState == 'complete'", what=f"{url} loaded")
            web = not url.startswith("chrome:")
            wait(pill, lambda p: p["hidden"] != web, f"the pill for {url}")
            time.sleep(0.3)

        def click(selector):
            sidebar().wait(f"!!document.querySelector({json.dumps(selector)})?.getBoundingClientRect().width",
                           what=f"{selector} on screen")
            sidebar().click(selector)

        def point(page, x, y, press=True):
            page.send("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
            if press:
                for kind in ("mousePressed", "mouseReleased"):
                    page.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

        def point_at(selector, press=True, corner=False):
            x, y, w, h = tab().rect(selector)
            # (corner: on the element itself, not on what is inside it)
            point(tab(), x + (4 if corner else w / 2), y + (4 if corner else h / 2), press)

        def escape(page):
            for kind in ("rawKeyDown", "keyUp"):
                page.key_event(type=kind, key="Escape", code="Escape",
                          windowsVirtualKeyCode=27, nativeVirtualKeyCode=27)

        def zap_bar():
            """The bar Zap puts over the page (in a closed shadow root): its text and the middle of
            Done, or None when it is not there."""
            root = tab().send("DOM.getDocument", depth=-1, pierce=True)["root"]
            found = {"text": [], "done": None, "there": False}

            def walk(node, inside):
                attrs = node.get("attributes", [])
                if not inside and "arcla-zap-outline" in attrs:
                    found["there"] = True
                    for shadow in node.get("shadowRoots", []):
                        walk(shadow, True)
                    return
                if inside and node.get("nodeType") == 3:
                    found["text"].append(node.get("nodeValue", ""))
                if inside and "button" in attrs:
                    found["done"] = node["nodeId"]
                for child in node.get("children", []):
                    walk(child, inside)

            walk(root, False)
            if not found["there"]:
                return None
            quad = tab().send("DOM.getBoxModel", nodeId=found["done"])["model"]["content"]
            return {"text": "".join(found["text"]),
                    "done": ((quad[0] + quad[4]) / 2, (quad[1] + quad[5]) / 2)}

        def open_card():
            x, y, w, h = sidebar().rect("#pill")
            point(sidebar(), x + w / 2, y + h / 2, press=False)
            wait(pill, lambda p: p["opacity"] == "1", "the bolt under the pointer")
            click("#arcla-boost-btn")
            return wait(card, lambda c: c["open"], "the card")

        def close_card():
            sidebar().js("document.getElementById('arcla-boosts').hidePopover()")
            wait(card, lambda c: not c["open"], "the card to close")

        def menu(*keys):
            before = popups(state["browser"].pid)
            sidebar().js("arcla.top.handler.showSidebarMenu(120, 600)")
            root, _ = new_popup(state["browser"].pid, before, "the sidebar's menu")
            time.sleep(0.3)
            for vk in keys:
                user32.PostMessageW(root, 0x0100, vk, 0)
                time.sleep(0.25)
            for _ in range(3):
                if root in popups(state["browser"].pid):
                    user32.PostMessageW(root, 0x0100, VK_ESCAPE, 0)
                    time.sleep(0.25)
            assert root not in popups(state["browser"].pid), "the menu closed"

        def type_css(text):
            sidebar().js("(() => { const t = document.getElementById('arcla-boosts-css'); t.focus(); t.select(); })()")
            sidebar().send("Input.insertText", text=text)

        def shot(name):
            time.sleep(0.4)
            state["browser"].screenshot(os.path.join(args.out, name))

        def restart(extra=(), first=None):
            # Arcla reopens the last session, so the tab the test drives is one opened on a page only
            # it is on (the address is the test's server's).
            state["restarts"] = state.get("restarts", 0) + 1
            cdp.quit(state["proc"], state["browser"], state["profile"], keep_profile=True)
            start(state["profile"], extra, first or f"{site_b}/?restart={state['restarts']}")

        def saved():
            with open(os.path.join(state["profile"], "Default", "Preferences"), encoding="utf-8") as f:
                return json.load(f).get("arcla", {}).get("boosts", {})

        step("1. One of the browser's own pages has no Boosts: no bolt, and Boost This Site... is off")
        p = pill()
        assert p["hidden"] and not p["lit"], p
        assert sidebar().js("document.querySelector('#arcla-copy-btn').hidden"), "no Copy link for a new tab"
        menu(*[VK_DOWN] * 6, VK_RETURN)
        time.sleep(0.4)
        assert not card()["open"], "the card opened for a page that cannot have Boosts"

        step("2. A web page: the bolt is there, not lit, beside Copy link; the card opens under the pill, empty")
        go(site_a + "/")
        p = pill()
        assert not p["hidden"] and not p["disabled"] and not p["lit"] and p["opacity"] == "1", p
        copy = sidebar().rect("#arcla-copy-btn")
        assert copy[2:] == [24, 24] and copy[0] + 24 + 4 == p["box"][0] and copy[1] == p["box"][1], (copy, p)
        click("#arcla-copy-btn")
        end = time.time() + 5
        while not (os.path.exists(clip) and open(clip).read()) and time.time() < end:
            time.sleep(0.1)
        assert open(clip).read() == site_a + "/", "Copy link put the address on the clipboard"
        assert not sidebar().js("document.querySelector('#pill').matches(':focus')"), "the pill was not opened"
        assert p["title"] == "Boost this site", p
        c = open_card()
        p = pill()
        assert c["site"] == f"127.0.0.1:{port_a}" and c["on"] == "true" and not c["zaps"] and not c["remove"], c
        assert c["font"] == "" and c["tint"] == "" and c["css"] == "", c
        assert c["box"][2] == min(300, c["width"] - 4), ("the card is 300 wide, or as wide as the sidebar", c)
        assert abs(c["box"][1] - (p["pill"][1] + p["pill"][3] + 6)) <= 1, ("6 under the pill", c, p)
        assert p["box"][2:] == [24, 24] and p["pill"][0] + p["pill"][2] - (p["box"][0] + 24) == 6, p
        escape(sidebar())
        wait(card, lambda c: not c["open"], "Esc to close the card")
        menu(*[VK_DOWN] * 6, VK_RETURN)
        wait(card, lambda c: c["open"], "the card from the sidebar's menu")

        step("3. Zap: the card closes, a bar says what to do, the element under the pointer is outlined")
        click("#arcla-boosts-zap")
        wait(look, lambda r: r["outline"], "Zap on the page")
        assert not card()["open"], "the card stayed open while zapping"
        bar = zap_bar()
        assert bar["text"] == "Click anything on the page to remove it.Done", bar
        point_at(".banner", press=False, corner=True)
        shot("boosts-zap.png")

        step("4. A click removes the banner; a click on a link removes it and does not follow it")
        point_at(".banner", corner=True)
        wait(look, lambda r: r["banner"] == "none", "the banner to go")
        point_at("#link")
        r = wait(look, lambda r: r["link"] == "none", "the link to go")
        assert r["url"] == site_a + "/", f"the link was followed: {r['url']}"
        assert zap_bar()["text"].endswith("2 zappedDone"), zap_bar()

        step("5. Esc on the page ends Zap: the bar and the outline go, the card is back with the two zaps")
        escape(tab())
        wait(look, lambda r: not r["outline"], "the outline to go")
        c = wait(card, lambda c: c["open"] and len(c["zaps"]) == 2, "the card with two zaps")
        zaps = c["zaps"]
        assert all("{" not in z for z in zaps) and any("banner" in z for z in zaps) and "#link" in zaps, zaps
        assert c["remove"], c
        p = wait(pill, lambda p: p["lit"], "the bolt lit")
        assert p["title"] == "Boosts are on for this site" and p["opacity"] == "1", p
        assert p["text"][0] + p["text"][2] <= p["box"][0] + 1, ("the site's name ends before the bolt", p)

        step("6. Zap again and Esc at once with the keyboard in the sidebar; then again, and Done")
        click("#arcla-boosts-zap")
        wait(look, lambda r: r["outline"], "Zap on the page")
        escape(sidebar())
        wait(look, lambda r: not r["outline"], "Zap to end on Esc in the sidebar")
        c = wait(card, lambda c: c["open"], "the card back")
        assert c["zaps"] == zaps, c
        click("#arcla-boosts-zap")
        wait(look, lambda r: r["outline"], "Zap on the page")
        point(tab(), *zap_bar()["done"])
        wait(look, lambda r: not r["outline"], "Zap to end on Done")
        c = wait(card, lambda c: c["open"], "the card back after Done")
        r = look()
        assert c["zaps"] == zaps and r["url"] == site_a + "/", (c, r)

        step("7. The other sites still have the banner and the link, and no lit bolt")
        close_card()
        for other in (site_b, site_c):
            go(other + "/")
            r = look()
            assert r["banner"] == "block" and r["link"] != "none", (other, r)
            wait(pill, lambda p: not p["lit"], f"no lit bolt on {other}")

        step("8. Back on site A, and after a reload: still zapped")
        go(site_a + "/")
        r = look()
        assert r["banner"] == "none" and r["link"] == "none", r
        tab().js("window.__old = true")
        tab().send("Page.reload")
        tab().wait("!window.__old && document.readyState == 'complete'", what="the reload")
        r = look()
        assert r["banner"] == "none" and r["link"] == "none", r

        step("9. The link comes back from the card's list; the banner stays zapped")
        open_card()
        sidebar().js("""(() => { const row = [...document.querySelectorAll('#arcla-boosts .zap-row')]
            .find(r => r.querySelector('.sel').textContent == '#link'); row.querySelector('.back').click(); })()""")
        wait(look, lambda r: r["link"] != "none", "the link to come back")
        assert look()["banner"] == "none", "the banner came back too"
        c = wait(card, lambda c: len(c["zaps"]) == 1, "one zap in the list")
        assert c["zaps"] == [z for z in zaps if z != "#link"], c

        step("10. CSS applies as it is typed, over the page's own style; it imports nothing")
        css = (f'@import url("{site_b}/evil.css");\n'
               "h1 { color: rgb(1, 2, 3) }\n"
               f'@import url("{site_b}/evil2.css");\n'
               "@namespace svg url(http://www.w3.org/2000/svg);\n"
               "h2 { color: rgb(4, 5, 6)")
        REQUESTS.clear()
        type_css(css)
        r = wait(look, lambda r: r["h1"] == "rgb(1, 2, 3)" and r["h2"] == "rgb(4, 5, 6)", "the CSS to apply as typed")
        assert card()["css"] == css, card()

        step("11. After a reload the CSS is still there")
        close_card()
        go(site_a + "/")
        r = look()
        assert r["h1"] == "rgb(1, 2, 3)" and r["h2"] == "rgb(4, 5, 6)" and r["banner"] == "none", r

        step("12. Site B is untouched by site A's CSS, and nothing was imported")
        go(site_b + "/")
        r = look()
        assert r["h1"] == "rgb(200, 0, 0)" and r["h2"] != "rgb(4, 5, 6)" and r["banner"] == "block", r
        assert not any("evil" in p for p in REQUESTS), REQUESTS

        step("13. A font and a tint for site A; code keeps its own font")
        go(site_a + "/")
        open_card()
        click("#arcla-boosts [data-font='serif']")
        click("#arcla-boosts [data-tint='mint']")
        r = wait(look, lambda r: "Georgia" in r["font"] and r["tint"], "the font and the tint")
        assert "Georgia" not in r["code"] and "Georgia" not in r["hl"], r
        c = card()
        assert c["font"] == "serif" and c["tint"] == "mint", c

        step("14. Off: the site is as it was and the bolt is not lit; On: all of it is back")
        click("#arcla-boosts-on")
        wait(look, lambda r: r["banner"] == "block" and r["h1"] == "rgb(200, 0, 0)" and not r["tint"], "Boosts off")
        wait(pill, lambda p: not p["lit"], "the bolt not lit")
        assert card()["on"] == "false", card()
        click("#arcla-boosts-on")
        wait(look, lambda r: r["banner"] == "none" and r["h1"] == "rgb(1, 2, 3)" and r["tint"], "Boosts on again")
        wait(pill, lambda p: p["lit"], "the bolt lit again")
        assert card()["on"] == "true", card()
        # The CSS as someone would write it, for the picture of the card.
        type_css("h1 { color: rgb(1, 2, 3) }\n.text {\n  font-size: 18px;\n  line-height: 1.6;\n}")
        wait(look, lambda r: r["h2"] == "rgb(0, 0, 0)", "the new CSS")
        sidebar().js("document.getElementById('arcla-boosts-css').blur()")
        shot("boosts-card.png")
        close_card()
        shot("boosts-lit.png")

        step("15. Site A in a frame of site B's page has its Boosts; the page around it has none")
        go(site_b + "/framed")
        r = wait(look, lambda r: r["inner"] and r["inner"]["banner"] == "none", "the frame's Boosts")
        assert r["inner"]["h1"] == "rgb(1, 2, 3)", r
        assert r["h1"] == "rgb(200, 0, 0)" and r["banner"] == "block" and not r["tint"], r
        wait(pill, lambda p: not p["lit"], "no lit bolt for the page around the frame")

        step("16. After a restart: site A's Boosts are all there, site B has none; no page text is kept")
        restart()
        kept_now = saved()
        assert site_a in kept_now and "Big sale" not in json.dumps(kept_now), kept_now
        go(site_a + "/")
        r = wait(look, lambda r: r["banner"] == "none" and r["h1"] == "rgb(1, 2, 3)", "Boosts after a restart")
        assert "Georgia" in r["font"] and r["tint"] and r["link"] != "none", r
        wait(pill, lambda p: p["lit"], "the bolt lit after a restart")
        go(site_b + "/")
        r = look()
        assert r["banner"] == "block" and r["h1"] == "rgb(200, 0, 0)" and not r["tint"], r

        step("17. A private window applies them and shows the bolt lit, but opens no card")
        restart(extra=["--incognito"], first=site_a + "/")
        r = wait(look, lambda r: r["banner"] == "none" and r["h1"] == "rgb(1, 2, 3)", "Boosts in a private window")
        p = wait(pill, lambda p: p["lit"], "the bolt lit in a private window")
        assert p["disabled"] and not p["hidden"], p
        sidebar().js("document.getElementById('arcla-boost-btn').click()")
        time.sleep(0.4)
        assert not card()["open"], "the card opened in a private window"
        tab().send("Page.navigate", url=site_b + "/")
        wait(pill, lambda p: p["hidden"], "no bolt in a private window for a site without Boosts")

        step("18. Remove all Boosts: the site is as it was, and the profile no longer names it")
        restart()
        go(site_a + "/")
        wait(pill, lambda p: p["lit"], "the bolt lit")
        open_card()
        click("#arcla-boosts-remove")
        wait(look, lambda r: r["banner"] == "block" and r["h1"] == "rgb(200, 0, 0)" and not r["tint"], "no Boosts")
        wait(pill, lambda p: not p["lit"], "the bolt not lit")
        c = card()
        assert c["open"] and not c["zaps"] and c["css"] == "" and not c["remove"], c
        close_card()
        cdp.quit(state["proc"], state["browser"], state["profile"], keep_profile=True)
        left = saved()
        kept = True
        assert site_a not in left, left
        import shutil
        shutil.rmtree(state["profile"], ignore_errors=True)
        print("ok")
    finally:
        if not kept:
            cdp.quit(state["proc"], state["browser"], state["profile"])
        server_a.shutdown()
        server_b.shutdown()


if __name__ == "__main__":
    main()
