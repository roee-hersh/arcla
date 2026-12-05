"""Boosts: zapping elements off a site, its own CSS, a font and a tint, kept for that site only.

  python firefox/test/boosts.py <browser> [--inject] [--out DIR]

Two sites come from servers on this PC (127.0.0.1 on two ports, so two origins) and serve the same page.
Nothing is fetched from the internet.

It checks (docs/firefox-design.md, "Boosts"): no bolt on an about: page and the sidebar's Boost This Site...
off there; Zap mode outlines the element under the pointer, a click removes it (and does not follow a
link), Esc ends it; the zap stays after a reload and the other site keeps the element; a zap comes back
from the card's list; CSS applies as it is typed and after a reload, wins over the page's own style,
and cannot reach the other site, import a sheet or escape its block; a font and a tint; all of a
site's Boosts off and on again; the bolt is lit only on a site with Boosts on; everything is there after
a restart, from the profile's arcla-boosts.json; Remove all Boosts. Screenshots: Zap mode, the card,
the lit bolt.
"""
import argparse
import http.server
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, CONTENT, inject  # noqa: E402

PAGE = """<!doctype html><meta charset=utf-8><title>{title}</title>
<style>body {{ font-family: Arial, sans-serif; margin: 24px; }} .banner {{ background: #ffd166; padding: 20px; }}</style>
<body><h1 id=title style="color: rgb(200, 0, 0)">{title}</h1>
<div class="banner promo"><p>Big sale banner</p></div>
<p class=text>Some text of the page.</p><h2>A second heading</h2>
<p><a id=link href="/elsewhere">A link that must not be followed while zapping</a></p>
<p><code id=code>code()</code></p><pre><span id=hl>highlighted()</span></pre>"""

REQUESTS = []  # every path asked for, to see that nothing an imported sheet names is fetched


class Pages(http.server.BaseHTTPRequestHandler):
    title = "Site"

    def do_GET(self):
        REQUESTS.append(self.path)
        if self.path.split("?")[0] == "/":
            body = PAGE.format(title=self.title).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
        elif self.path.startswith("/elsewhere"):
            body = b"<!doctype html><title>Elsewhere</title>Followed the link"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
        else:
            body = b""
            self.send_response(404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve(title):
    handler = type("P" + title.replace(" ", ""), (Pages,), {"title": title})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


# What the page on screen looks like, read in the page.
LOOK = """
  const s = (sel, p) => { const e = document.querySelector(sel); return e ? getComputedStyle(e)[p] : null; };
  const after = getComputedStyle(document.documentElement, "::after");
  return {
    url: location.href,
    banner: s(".banner", "display"),
    link: s("#link", "display"),
    h1: s("#title", "color"),
    h2: s("h2", "color"),
    font: s(".text", "fontFamily"),
    code: s("#code", "fontFamily"),
    hl: s("#hl", "fontFamily"),
    tint: after.content != "none" && after.mixBlendMode == "multiply",
  };
"""

CARD = """
  const c = document.getElementById("arcla-boosts");
  return {
    open: c.matches(":popover-open"),
    site: c.querySelector(".site")?.textContent,
    on: c.querySelector("#arcla-boosts-on")?.getAttribute("aria-checked"),
    zaps: [...c.querySelectorAll(".zap-row .sel")].map(e => e.textContent),
    font: c.querySelector("[data-font].sel")?.dataset.font,
    tint: c.querySelector("[data-tint].sel")?.dataset.tint,
  };
"""

PILL = """
  const b = document.getElementById("arcla-boost-btn");
  return { hidden: b.hidden, disabled: b.disabled,
           lit: document.getElementById("urlbar-container").hasAttribute("arcla-boosted"),
           shown: getComputedStyle(b).opacity == "1" && !b.hidden };
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server_a, site_a = serve("Site A")
    server_b, site_b = serve("Site B")
    problems = []
    n = {"step": 0, "name": ""}

    def step(name):
        n["step"] += 1
        n["name"] = name
        print(f"step {n['step']}. {name}", flush=True)

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(f"step {n['step']} ({n['name']}): {text}")
        return ok

    def shot(tag):
        m.chrome()
        m.screenshot(os.path.join(args.out, f"boosts-{n['step']:02d}-{tag}.png"))

    def go(url):
        """Loads a page in the tab Marionette drives, and waits for it."""
        m.content()
        m.navigate(url)
        m.wait("return document.readyState == 'complete'", what=url)
        m.chrome()
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0] || gBrowser.selectedBrowser.currentURI.spec == arguments[0] + '/'",
               url, what="the pill to have " + url)

    def look():
        m.content()
        r = m.js(LOOK)
        m.chrome()
        return r

    def wait_look(test, what, timeout=10):
        deadline = time.time() + timeout
        while True:
            r = look()
            if test(r):
                return r
            if time.time() > deadline:
                check(False, f"timed out waiting for {what}: {r}")
                return r
            time.sleep(0.2)

    def card():
        m.chrome()
        return m.js(CARD)

    def pill():
        m.chrome()
        return m.js(PILL)

    def click(selector):
        m.chrome()
        m.js("document.querySelector(arguments[0]).click()", selector)

    def open_card():
        click("#arcla-boost-btn")
        m.wait("return document.getElementById('arcla-boosts').matches(':popover-open')", what="the Boosts card")

    def type_css(text):
        m.chrome()
        m.js("""const t = document.getElementById('arcla-boosts-css'); t.focus(); t.value = arguments[0];
                t.dispatchEvent(new InputEvent('input', { bubbles: true }));""", text)

    def pointer(selector, press=True, corner=False):
        """Moves the mouse to the middle of an element of the page (or 5 px into its top left corner, which is
        the element itself and not what is inside it), and clicks there (real, trusted events)."""
        m.content()
        box = m.js("""const b = document.querySelector(arguments[0]).getBoundingClientRect();
                      return arguments[1] ? [b.x + 5, b.y + 5] : [b.x + b.width / 2, b.y + b.height / 2];""", selector, corner)
        acts = [{"type": "pointerMove", "x": int(box[0]), "y": int(box[1]), "origin": "viewport", "duration": 0}]
        if press:
            acts += [{"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]
        m.send("WebDriver:PerformActions", {"actions": [{"type": "pointer", "id": "mouse", "parameters": {"pointerType": "mouse"}, "actions": acts}]})
        m.chrome()

    def key(k):
        m.content()
        m.send("WebDriver:PerformActions", {"actions": [{"type": "key", "id": "kb", "actions": [{"type": "keyDown", "value": k}, {"type": "keyUp", "value": k}]}]})
        m.send("WebDriver:ReleaseActions")
        m.chrome()

    def saved():
        m.chrome()
        return m.js_async("""const done = arguments[arguments.length - 1];
          const p = PathUtils.join(PathUtils.profileDir, 'arcla-boosts.json');
          IOUtils.exists(p).then(x => x ? IOUtils.readJSON(p) : null).then(done, e => done(String(e)));""")

    def start(profile=None):
        # A preview copy lets page processes read the interface's folder (preview.py); with --inject it is set here.
        prefs = dict(ARCLA_PREFS if args.inject else {})
        prefs["security.sandbox.content.read_path_whitelist"] = os.path.join(os.path.realpath(CONTENT), "")
        proc, m, profile = launch(args.binary, prefs=prefs, profile=profile)
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready && !!Arcla.boosts", what="Arcla interface")
        m.js_async("const done = arguments[arguments.length - 1]; Arcla.boosts.ready.then(() => done(true));")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        # Marionette drives a tab that is there now (after a restart the one it started on may be gone).
        m.content()
        m.send("WebDriver:SwitchToWindow", {"handle": m.send("WebDriver:GetWindowHandles")[-1], "focus": True})
        m.chrome()
        return proc, m, profile

    host_a = site_a.split("//")[1]
    proc, m, profile = start()
    try:
        step("An about: page has no Boosts: no bolt, and Boost This Site... is off in the sidebar's menu")
        go("about:robots")
        p = pill()
        check(p["hidden"], f"bolt on about:robots: {p}")
        m.js("const p = document.getElementById('arcla-sidebar-menu'); p.openPopupAtScreen(100, 300, true);")
        m.wait("return document.getElementById('arcla-sidebar-menu').state == 'open'", what="sidebar menu")
        check(m.js("return document.getElementById('arcla-sidebar-boosts').disabled") is True, "Boost This Site... is on for about:robots")
        m.js("document.getElementById('arcla-sidebar-menu').hidePopup()")

        step("A web page: the bolt is there on hover, not lit; the card opens for the site, empty")
        go(site_a + "/")
        p = pill()
        check(not p["hidden"] and not p["lit"], f"bolt on site A: {p}")
        m.js("const p = document.getElementById('arcla-sidebar-menu'); p.openPopupAtScreen(100, 300, true);")
        m.wait("return document.getElementById('arcla-sidebar-menu').state == 'open'", what="sidebar menu")
        check(m.js("return document.getElementById('arcla-sidebar-boosts').disabled") is False, "Boost This Site... is off for a web page")
        m.js("document.getElementById('arcla-sidebar-menu').hidePopup()")
        open_card()
        c = card()
        check(c["site"] == host_a and c["zaps"] == [] and c["on"] == "true" and c["font"] == "" and c["tint"] == "", f"card: {c}")
        before = look()
        check(before["banner"] == "block" and before["h1"] == "rgb(200, 0, 0)", f"page before Boosts: {before}")

        step("Zap: the card closes, a bar says what to do, the element under the pointer is outlined")
        click("#arcla-boosts-zap")
        m.wait("return document.getElementById('arcla-zap-bar').matches(':popover-open') && !!Arcla.zapping", what="Zap mode")
        check(not card()["open"], "the card stayed open in Zap mode")
        pointer(".banner", press=False, corner=True)
        m.content()
        m.wait("return !!document.getElementById('arcla-zap-outline')", what="the outline in the page")
        m.chrome()
        time.sleep(0.3)
        shot("zap-mode")

        step("A click removes the banner; a click on a link removes it and does not follow it")
        pointer(".banner", corner=True)
        wait_look(lambda r: r["banner"] == "none", "the banner to go")
        pointer("#link")
        r = wait_look(lambda r: r["link"] == "none", "the link to go")
        check(r["url"] == site_a + "/", f"the link was followed: {r['url']}")
        check(m.js("return document.getElementById('arcla-zap-bar').textContent").endswith("2 zappedDone"),
              f"bar: {m.js('return document.getElementById(\"arcla-zap-bar\").textContent')}")

        step("Esc ends Zap mode: the bar goes, the outline goes, the card comes back with the two zaps")
        key("")  # Escape
        m.wait("return !Arcla.zapping && !document.getElementById('arcla-zap-bar').matches(':popover-open')", what="Zap mode to end")
        m.content()
        m.wait("return !document.getElementById('arcla-zap-outline')", what="the outline to go")
        m.chrome()
        c = card()
        check(c["open"] and len(c["zaps"]) == 2, f"card after zapping: {c}")
        check(all("{" not in z for z in c["zaps"]) and any("banner" in z for z in c["zaps"]) and "#link" in c["zaps"], f"zaps: {c['zaps']}")
        check(pill()["lit"], "the bolt is not lit for a site with zaps")
        d = saved() or {}
        site = (d.get("sites") or {}).get(site_a) or {}
        check(sorted(site.get("zaps", [])) == sorted(c["zaps"]), f"saved: {d}")
        check("Big sale" not in json.dumps(d), "page text was saved")

        step("Zap again and press Esc at once, before touching the page: Zap ends and nothing is zapped")
        click("#arcla-boosts-zap")
        m.wait("return !!Arcla.zapping", what="Zap mode")
        m.send("WebDriver:PerformActions", {"actions": [{"type": "key", "id": "kb", "actions": [{"type": "keyDown", "value": ""}, {"type": "keyUp", "value": ""}]}]})
        m.send("WebDriver:ReleaseActions")
        m.wait("return !Arcla.zapping", what="Zap mode to end on Esc from the window")
        check(len(card()["zaps"]) == 2, f"zaps after Esc: {card()['zaps']}")

        step("The other site still has the banner and the link, and no lit bolt")
        m.js("document.getElementById('arcla-boosts').hidePopover()")
        go(site_b + "/")
        r = look()
        check(r["banner"] == "block" and r["link"] != "none", f"site B: {r}")
        check(not pill()["lit"], f"bolt lit on site B: {pill()}")

        step("Back on site A after a reload: still zapped")
        go(site_a + "/")
        r = look()
        check(r["banner"] == "none" and r["link"] == "none", f"site A again: {r}")

        step("The link comes back from the card's list; the banner stays zapped")
        open_card()
        m.js("""const row = [...document.querySelectorAll('#arcla-boosts .zap-row')].find(r => r.querySelector('.sel').textContent == '#link');
                row.querySelector('.back').click();""")
        wait_look(lambda r: r["link"] != "none", "the link to come back")
        check(look()["banner"] == "none", "the banner came back too")
        check(card()["zaps"] == [z for z in c["zaps"] if z != "#link"], f"list: {card()['zaps']}")

        step("CSS applies as it is typed, over the page's own style; what would leave its block is dropped")
        css = ("h1 { color: rgb(1, 2, 3) }\n"
               f'@import url("{site_b}/evil.css");\n'
               '} @-moz-document url-prefix("") { h2 { color: rgb(7, 8, 9) } }\n'
               "h2 { color: rgb(4, 5, 6)")
        REQUESTS.clear()
        type_css(css)
        r = wait_look(lambda r: r["h1"] == "rgb(1, 2, 3)", "the CSS to apply live")
        check(r["h2"] != "rgb(7, 8, 9)", f"an @-moz-document rule from the CSS was applied: {r}")
        shot("card-css")

        step("After a reload the CSS is still there")
        m.js("document.getElementById('arcla-boosts').hidePopover()")
        go(site_a + "/")
        r = look()
        check(r["h1"] == "rgb(1, 2, 3)" and r["h2"] != "rgb(7, 8, 9)", f"after reload: {r}")
        css_now = m.js("return Arcla.boosts.css")
        check("url-prefix(\"\")" not in css_now and "@import" not in css_now and "evil" not in css_now,
              f"the stylesheet: {css_now}")

        step("Site B is untouched by site A's CSS, and nothing was imported")
        go(site_b + "/")
        r = look()
        check(r["h1"] == "rgb(200, 0, 0)" and r["h2"] not in ("rgb(7, 8, 9)", "rgb(4, 5, 6)"), f"site B: {r}")
        check(not any("evil" in p for p in REQUESTS), f"requests: {REQUESTS}")

        step("A font and a tint for site A; code keeps its own font")
        go(site_a + "/")
        open_card()
        click("#arcla-boosts [data-font='serif']")
        click("#arcla-boosts [data-tint='mint']")
        r = wait_look(lambda r: "Georgia" in r["font"] and r["tint"], "the font and the tint")
        check("Georgia" not in r["code"] and "Georgia" not in r["hl"], f"code took the font: {r['code']} / {r['hl']}")
        c = card()
        check(c["font"] == "serif" and c["tint"] == "mint", f"card: {c}")

        step("Off: the site is as it was and the bolt is not lit; On: all of it is back")
        click("#arcla-boosts-on")
        r = wait_look(lambda r: r["banner"] == "block" and r["h1"] == "rgb(200, 0, 0)" and not r["tint"], "Boosts off")
        check(card()["on"] == "false" and not pill()["lit"], f"off: {card()} {pill()}")
        click("#arcla-boosts-on")
        wait_look(lambda r: r["banner"] == "none" and r["h1"] == "rgb(1, 2, 3)" and r["tint"], "Boosts on again")
        check(card()["on"] == "true" and pill()["lit"], f"on: {card()} {pill()}")
        # The CSS as someone would write it, for the picture of the card.
        type_css("h1 { color: rgb(1, 2, 3) }\n.text {\n  font-size: 18px;\n  line-height: 1.6;\n}")
        wait_look(lambda r: r["h2"] == "rgb(0, 0, 0)", "the new CSS")
        m.js("document.getElementById('arcla-boosts-css').blur()")
        shot("card")
        m.js("document.getElementById('arcla-boosts').hidePopover()")
        time.sleep(0.3)
        shot("lit-bolt")

        step("Restart: site A's Boosts are all there, site B has none")
        m.chrome()
        close(proc, m)
        proc, m, profile = start(profile)
        go(site_a + "/")
        r = wait_look(lambda r: r["banner"] == "none" and r["h1"] == "rgb(1, 2, 3)", "Boosts after a restart")
        check("Georgia" in r["font"] and r["tint"] and r["link"] != "none", f"after restart: {r}")
        check(pill()["lit"], "the bolt is not lit after a restart")
        go(site_b + "/")
        r = look()
        check(r["banner"] == "block" and r["h1"] == "rgb(200, 0, 0)" and not r["tint"], f"site B after restart: {r}")

        step("Remove all Boosts: the site is as it was, and the file no longer names it")
        go(site_a + "/")
        open_card()
        click("#arcla-boosts-remove")
        wait_look(lambda r: r["banner"] == "block" and r["h1"] == "rgb(200, 0, 0)" and not r["tint"], "no Boosts")
        check(not pill()["lit"], "the bolt is still lit")
        m.js_async("const done = arguments[arguments.length - 1]; Arcla.boosts.save().then(() => done(true));")
        d = saved() or {}
        check(site_a not in (d.get("sites") or {}), f"saved after removing: {d}")

        errors = m.js("return window._arclaErrors || []")
        check(not errors, f"script errors: {errors}")
    finally:
        try:
            m.chrome()
        except Exception:
            pass
        close(proc, m, profile)
        server_a.shutdown()
        server_b.shutdown()

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"boosts check passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
