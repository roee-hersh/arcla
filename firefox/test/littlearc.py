#!/usr/bin/env python3
"""Little Arcla and links from other apps (issues #81, #82; docs/firefox-design.md).

  littlearc.py BINARY [--out DIR] [--screen]

BINARY is a preview copy (firefox/test/preview.py), which gives every window Arcla's interface, the small
ones too. The browser is started on a profile of its own; a link "from another app" is a second process
started on the same profile with the address, which hands it to the running browser as Windows and macOS
do when the browser is the default one (Firefox's remote-open). The default browser is never changed.

Checked: a link from another app opens in Little Arcla (a small window without the sidebar); its button
moves the page into the space as a tab without loading it again; closing it closes the page; a site's rule
sends a link to its space; a link with no rule goes to the default (Little Arcla, then the current space);
the most specific rule wins and a rule can be removed; links clicked inside Arcla are unchanged; the quick
search shortcut; the rules survive a restart; a link that starts Arcla goes to Little Arcla too.
Screenshots of the small window and the rules menu go to --out. The menu is a separate native window that
a page screenshot does not hold: with --screen (a desktop session, not headless) the screen is captured
with the menu open; otherwise the menu's lines are checked and written to a text file.
The pages come from a server of its own on 127.0.0.1 (and the same server as "localhost", a second site).
The real mouse and keyboard are not used.
"""
import argparse
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close, capture_screen, powershell  # noqa: E402

PORT = [0]


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.strip("/") or "a"
        title = "Page " + name.replace("/", " ").upper()
        body = (f"<!doctype html><title>{title}</title><body style='margin:0;font:16px sans-serif;background:#fff'>"
                f"<a id=blank href='http://localhost:{PORT[0]}/clicked' target=_blank "
                "style='position:absolute;left:20px;top:20px;width:200px;height:30px;font:18px sans-serif'>new tab</a>"
                f"<h1 style='position:absolute;left:20px;top:80px;font:28px sans-serif'>{title}</h1>"
                "<p style='position:absolute;left:20px;top:140px;width:600px;line-height:1.6'>"
                + "A page that came from another app. " * 14 + "</p></body>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


# Every browser window, main and small: what it shows and how it is drawn.
WINDOWS = """
  const r = x => Math.round(x);
  const box = e => { if (!e) return null; const b = e.getBoundingClientRect(); return [r(b.left), r(b.top), r(b.width), r(b.height)]; };
  return [...Services.wm.getEnumerator("navigator:browser")].filter(w => !w.closed).map(w => {
    const d = w.document;
    const b = w.gBrowser?.selectedBrowser;
    return {
      little: d.documentElement.hasAttribute("arcla-little"),
      arcla: d.documentElement.getAttribute("arcla") == "true",
      toolbar: w.toolbar.visible,
      tabs: w.gBrowser.tabs.length,
      url: b?.currentURI.spec,
      loaded: !!b && !w.gBrowser.selectedTab.hasAttribute("busy"),
      title: w.gBrowser.selectedTab.label,
      inner: b?.browsingContext?.currentWindowGlobal?.innerWindowId ?? null,
      bar: box(d.getElementById("arcla-little-bar")),
      toolbox: box(d.getElementById("navigator-toolbox")),
      sidebar: box(d.getElementById("arcla-space-head")),
      page: box(b),
      address: d.getElementById("arcla-little-address")?.value ?? null,
      focus: d.activeElement?.id || null,
      button: d.getElementById("arcla-little-open")?.textContent ?? null,
    };
  });
"""

# The main window: its spaces, the space on screen and its tabs.
MAIN = """
  const tabs = gBrowser.tabs.filter(t => !t.closing);
  return {
    active: Arcla.activeId,
    spaces: Arcla.spaces.map(s => [s.id, s.name]),
    selected: gBrowser.selectedBrowser.currentURI.spec,
    selectedSpace: Arcla.spaceOf(gBrowser.selectedTab),
    selectedInner: gBrowser.selectedBrowser.browsingContext?.currentWindowGlobal?.innerWindowId ?? null,
    first: Arcla.firstLoose()?.linkedBrowser.currentURI.spec || null,
    urls: tabs.map(t => [t.linkedBrowser.currentURI.spec, Arcla.spaceOf(t)]),
    rules: Services.prefs.getStringPref("arcla.links.rules", ""),
    default: Services.prefs.getStringPref("arcla.links.default", ""),
  };
"""

# The sidebar's "Links from other apps" menu as it is filled when it opens: every line, submenus included.
MENU_LINES = """
  const popup = document.getElementById("arcla-links-menu");
  Arcla.fillLinksMenu(popup);
  const lines = el => [...el.children].map(c => {
    if (c.localName == "menuseparator") return "----";
    const mark = c.getAttribute("checked") == "true" ? "(x) " : c.getAttribute("type") == "radio" ? "( ) " : "";
    const sub = c.localName == "menu" ? lines(c.menupopup).map(l => "    " + l) : [];
    return [mark + c.getAttribute("label") + (c.localName == "menu" ? "  >" : "") + (c.getAttribute("disabled") == "true" ? "  (greyed)" : ""), ...sub];
  }).flat();
  return lines(popup);
"""

# Chooses a line of the links menu as a click on it would: by its label, inside a submenu by the
# submenu's label (or its id).
MENU_CHOOSE = """
  const [submenu, label] = arguments;
  const popup = document.getElementById("arcla-links-menu");
  Arcla.fillLinksMenu(popup);
  let where = popup;
  if (submenu) {
    const m = [...popup.children].find(c => c.localName == "menu" && (c.id == submenu || c.getAttribute("label") == submenu));
    if (!m) return "no submenu " + submenu;
    where = m.menupopup;
  }
  const item = [...where.children].find(c => c.localName == "menuitem" && c.getAttribute("label") == label);
  if (!item) return "no item " + label;
  item.doCommand();
  return "ok";
"""

# A real-looking key press in a window (its own listeners see it as they would a key).
KEY = """
  const [code, key, little] = arguments;
  const mac = AppConstants.platform == "macosx";
  const w = little ? [...Services.wm.getEnumerator("navigator:browser")].find(x => x.document.documentElement.hasAttribute("arcla-little")) : window;
  const target = little ? w.document.getElementById("arcla-little-address") : w;
  target.dispatchEvent(new w.KeyboardEvent("keydown", { code, key, bubbles: true, cancelable: true,
    ctrlKey: code == "KeyN" && !mac, metaKey: code == "KeyN" && mac, altKey: code == "KeyN" }));
"""

# Cuts a picture down to a rectangle of the screen ($args: file, x, y, width, height).
CROP = r"""
Add-Type -AssemblyName System.Drawing
$src = [System.Drawing.Image]::FromFile($args[0])
$x = [Math]::Max(0, [int]$args[1]); $y = [Math]::Max(0, [int]$args[2])
$w = [Math]::Min([int]$args[3], $src.Width - $x); $h = [Math]::Min([int]$args[4], $src.Height - $y)
$out = New-Object System.Drawing.Bitmap $w, $h
[System.Drawing.Graphics]::FromImage($out).DrawImage($src, (New-Object System.Drawing.Rectangle 0, 0, $w, $h), (New-Object System.Drawing.Rectangle $x, $y, $w, $h), [System.Drawing.GraphicsUnit]::Pixel)
$src.Dispose()
$out.Save($args[0], [System.Drawing.Imaging.ImageFormat]::Png)
"""

CLICK_PAGE = """
  const [x, y] = arguments;
  const r = gBrowser.selectedBrowser.getBoundingClientRect();
  for (const type of ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, r.x + x, r.y + y, { button: 0, clickCount: 1, buttons: type == "mousedown" ? 1 : 0 }, {});
  }
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--screen", action="store_true", help="capture the screen with the rules menu open (not headless)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    PORT[0] = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT[0]}"
    other = f"http://localhost:{PORT[0]}"
    profile = tempfile.mkdtemp(prefix="arcla-littlearc-")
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

    def send(url):
        """Another app opens a link with Arcla: a second process on the same profile hands it over."""
        # Not headless: Firefox turns the handing over off in a headless process. It shows no window of
        # its own either way: it hands the address over and ends.
        env = {k: v for k, v in os.environ.items() if k != "MOZ_HEADLESS"}
        r = subprocess.run([args.binary, "--profile", profile, url], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=90, env=env)
        check(r.returncode == 0, f"the second process for {url} ended with {r.returncode}")

    def windows(m):
        return m.js(WINDOWS)

    def littles(m):
        return [w for w in windows(m) if w["little"]]

    def main_state(m):
        return m.js(MAIN)

    def wait_little(m, url, what):
        m.wait("""return [...Services.wm.getEnumerator("navigator:browser")].some(w => !w.closed &&
                  w.document.documentElement.hasAttribute("arcla-little") && w.Arcla?._little &&
                  w.gBrowser.selectedBrowser.currentURI.spec == arguments[0] && !w.gBrowser.selectedTab.hasAttribute("busy"))""",
               url, timeout=40, what=what)
        time.sleep(0.5)
        return [w for w in littles(m) if w["url"] == url][0]

    def no_little(m):
        m.wait("""return ![...Services.wm.getEnumerator("navigator:browser")].some(w => !w.closed &&
                  w.document.documentElement.hasAttribute("arcla-little"))""", timeout=20, what="no Little Arcla open")

    def little_js(m, script, *a):
        """Run a script in the (only) Little Arcla's window: `w` is that window."""
        return m.js("const w = [...Services.wm.getEnumerator('navigator:browser')].find(x => !x.closed && "
                    "x.document.documentElement.hasAttribute('arcla-little'));" + script, *a)

    def shot_little(m, tag):
        """A picture of the Little Arcla's window (Marionette switched to it, then back)."""
        main = m.send("WebDriver:GetWindowHandle")
        for handle in m.send("WebDriver:GetWindowHandles"):
            m.send("WebDriver:SwitchToWindow", {"handle": handle, "focus": False})
            if m.js("return document.documentElement.hasAttribute('arcla-little')"):
                m.screenshot(os.path.join(args.out, f"littlearc-{n['step']:02d}-{tag}.png"))
                break
        m.send("WebDriver:SwitchToWindow", {"handle": main, "focus": False})

    def ready(m):
        m.chrome()
        # Marionette starts on the window in front, which may be a Little Arcla: drive the main window.
        deadline = time.time() + 60
        while True:
            found = False
            for handle in m.send("WebDriver:GetWindowHandles"):
                m.send("WebDriver:SwitchToWindow", {"handle": handle, "focus": False})
                if m.js("return !!window.Arcla?._ready"):
                    found = True
                    break
            if found:
                break
            if time.time() > deadline:
                raise AssertionError("timed out waiting for: Arcla interface")
            time.sleep(0.5)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.wait("return SessionStore.promiseAllWindowsRestored && true", what="session")
        m.js_async("SessionStore.promiseAllWindowsRestored.then(() => arguments[0](true))")
        time.sleep(1)

    proc, m, _ = launch(args.binary, profile=profile, remote=True)
    try:
        ready(m)
        work = m.js("""
          // With logins of its own (a container), as a space made with + has.
          const c = Arcla.makeContainer("Work");
          const sp = Arcla.newSpace("Work", "sky", c); Arcla.spaces.push(sp); Arcla.saveState(); Arcla.render();
          return sp.id;""")
        work_container = m.js("return Arcla.containerOf(arguments[0])", work)
        if not work_container:
            problems.append("setup: the Work space got no container of its own")
        home = m.js("return Arcla.spaces[0].id")
        m.js("Arcla.switchSpace(arguments[0])", home)
        home_name = m.js("return Arcla.spaces[0].name")

        step("A link from another app opens in Little Arcla: a small window, no sidebar")
        check(main_state(m)["default"] in ("", "little"), "the default is not Little Arcla")
        send(base + "/a")
        w = wait_little(m, base + "/a", "a Little Arcla on page A")
        check(not w["arcla"], f"the small window has Arcla's main interface: {w}")
        check(w["sidebar"] is None, f"the small window has a sidebar: {w['sidebar']}")
        check(not w["toolbar"], f"the small window has Firefox's toolbar: {w}")
        check(w["toolbox"] is None or w["toolbox"][3] == 0, f"Firefox's toolbars are drawn: {w['toolbox']}")
        check(w["bar"] and w["bar"][1] == 0 and w["bar"][3] == 36, f"the bar is not 36 high at the top: {w['bar']}")
        check(w["page"] and w["page"][1] == 36, f"the page does not start under the bar: {w['page']}")
        check(w["tabs"] == 1, f"the small window has {w['tabs']} tabs")
        check(w["address"] == base + "/a", f"the address box shows {w['address']!r}")
        check(w["button"] == f"Open in {home_name}", f"the button says {w['button']!r}")
        check(not any(u == base + "/a" for u, _ in main_state(m)["urls"]), "page A is also a tab of the main window")
        mains = [x for x in windows(m) if not x["little"]]
        check(len(mains) == 1, f"main windows: {len(mains)}")
        shot_little(m, "small-window")
        inner = w["inner"]

        step("Its button moves the page into the space as a tab, without loading it again")
        little_js(m, "w.document.getElementById('arcla-little-open').click()")
        no_little(m)
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0]", base + "/a", what="page A selected")
        s = main_state(m)
        check(s["active"] == home and s["selectedSpace"] == home, f"not a tab of {home}: {s}")
        check(s["first"] == base + "/a", f"not the first row under New Tab: {s['first']}")
        check(s["selectedInner"] == inner, f"the page was loaded again ({inner} -> {s['selectedInner']})")

        step("A rule from the menu (Send 127.0.0.1 to Work) sends that site's links to the space as a tab")
        check(m.js(MENU_CHOOSE, "arcla-links-send", "Work") == "ok", "no 'Send 127.0.0.1 to' > Work")
        check('"site":"127.0.0.1"' in main_state(m)["rules"], f"the rule was not saved: {main_state(m)['rules']}")
        send(base + "/b")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0]", base + "/b", timeout=40, what="page B selected")
        time.sleep(1)
        s = main_state(m)
        check(not littles(m), "a Little Arcla opened for a site with a rule")
        check(s["active"] == work and s["selectedSpace"] == work, f"page B is not in Work, on screen: {s}")
        check(s["first"] == base + "/b", f"page B is not the first row under New Tab: {s['first']}")
        check(m.js("return gBrowser.selectedTab.userContextId") == work_container, "page B does not have Work's logins")

        step("A site with no rule goes to the default, Little Arcla; closing it closes the page")
        send(other + "/c")
        wait_little(m, other + "/c", "a Little Arcla on page C")
        check(m.js("return Arcla.activeId") == work, "the space on screen changed")
        little_js(m, "w.close()")
        no_little(m)
        check(not any(u.endswith("/c") for u, _ in main_state(m)["urls"]), "page C is still open in the main window")

        step("Default set to the current space (sidebar menu): a site with no rule opens there")
        m.js("Arcla.switchSpace(arguments[0])", home)
        check(m.js(MENU_CHOOSE, "", "Open in the current space") == "ok", "no 'Open in the current space'")
        check(main_state(m)["default"] == "space", "the default was not saved")
        send(other + "/d")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0]", other + "/d", timeout=40, what="page D selected")
        time.sleep(1)
        s = main_state(m)
        check(not littles(m), "a Little Arcla opened with the default on the current space")
        check(s["active"] == home and s["selectedSpace"] == home and s["first"] == other + "/d", f"page D: {s}")
        check(m.js(MENU_CHOOSE, "", "Open in Little Arcla") == "ok", "no 'Open in Little Arcla'")

        step("The most specific rule wins; a rule can be changed and removed from its line")
        m.js("Arcla.setLinkRule('localhost', arguments[0]); Arcla.setLinkRule('www.localhost/deep/', 'little')", home)
        rules = main_state(m)["rules"]
        check('"site":"localhost/deep"' in rules, f"a typed site is not cleaned up (www., the last /): {rules}")
        send(other + "/deep/x")
        wait_little(m, other + "/deep/x", "a Little Arcla for localhost/deep")
        little_js(m, "w.close()")
        no_little(m)
        m.js("Arcla.switchSpace(arguments[0])", work)
        send(other + "/e")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0]", other + "/e", timeout=40, what="page E selected")
        check(m.js("return Arcla.activeId") == home, "localhost did not go to its space")
        lines = m.js(MENU_LINES)
        check(f"localhost → {home_name}  >" in lines and "localhost/deep → Little Arcla  >" in lines
              and f"127.0.0.1 → Work  >" in lines, f"the rules are not listed: {lines}")
        check(m.js(MENU_CHOOSE, f"localhost → {home_name}", "Work") == "ok", "could not change localhost's rule")
        check('"site":"localhost","to":"' + work in main_state(m)["rules"], f"not changed: {main_state(m)['rules']}")
        check(m.js(MENU_CHOOSE, "localhost/deep → Little Arcla", "Remove") == "ok", "no Remove")
        check("localhost/deep" not in main_state(m)["rules"], f"not removed: {main_state(m)['rules']}")

        step("Links clicked inside Arcla are unchanged: a link to a new tab opens a tab in the window")
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", base + "/links")
        m.wait("return gBrowser.selectedTab.label == 'Page LINKS' && !gBrowser.selectedTab.hasAttribute('busy')", what="the links page")
        time.sleep(0.5)
        before = m.js("return [gBrowser.tabs.length, Arcla.activeId]")
        m.js(CLICK_PAGE, 60, 35)
        m.wait("return gBrowser.tabs.some(t => t.linkedBrowser.currentURI.spec == arguments[0])", other + "/clicked", what="the clicked link's tab")
        time.sleep(1)
        check(not littles(m), "a clicked link opened a Little Arcla")
        check(m.js("return [gBrowser.tabs.length, Arcla.activeId]") == [before[0] + 1, before[1]],
              f"tabs and space: {before} -> {m.js('return [gBrowser.tabs.length, Arcla.activeId]')}")

        step("Quick search: Ctrl+Alt+N (Cmd+Option+N) opens an empty Little Arcla, ready for an address")
        m.js(KEY, "KeyN", "n", False)
        m.wait("""return [...Services.wm.getEnumerator("navigator:browser")].some(w => w.Arcla?._little &&
                  w.document.activeElement?.id == "arcla-little-address")""", timeout=30, what="an empty Little Arcla")
        w = littles(m)[0]
        check(w["address"] == "" and w["focus"] == "arcla-little-address", f"not empty and ready: {w}")
        shot_little(m, "quick-search")
        little_js(m, "w.document.getElementById('arcla-little-address').value = arguments[0]", base + "/g")
        m.js(KEY, "Enter", "Enter", True)
        wait_little(m, base + "/g", "the typed address in the Little Arcla")

        step("The bar's menu moves a Little Arcla into another space, one with logins of its own")
        m.js("Arcla.switchSpace(arguments[0])", home)
        check(little_js(m, """
          const menu = w.document.getElementById("arcla-little-spaces");
          menu.dispatchEvent(new w.Event("popupshowing"));
          const item = [...menu.children].find(c => c.getAttribute("label") == "Open in Work");
          if (!item) return false;
          item.doCommand();
          return true;""") is True, "no 'Open in Work' in the bar's menu")
        no_little(m)
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0] && !gBrowser.selectedTab.closing", base + "/g", timeout=30, what="page G selected in the main window")
        time.sleep(1)
        s = main_state(m)
        check(s["active"] == work and s["selectedSpace"] == work, f"page G is not in Work: {s}")
        check(s["first"] == base + "/g", f"page G is not the first row under New Tab: {s['first']}")
        check(m.js("return gBrowser.selectedTab.userContextId") == work_container, "page G does not have Work's logins")

        step("The rules menu (sidebar right-click > Links from other apps)")
        lines = m.js(MENU_LINES)
        with open(os.path.join(args.out, f"littlearc-{n['step']:02d}-rules-menu.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        check(lines[:2] == ["(x) Open in Little Arcla", "( ) Open in the current space"], f"the default lines: {lines[:3]}")
        check("Add a Site…" in lines, "no Add a Site")
        if args.screen:
            m.js("""
              const side = document.getElementById("sidebar-container").getBoundingClientRect();
              const menu = document.getElementById("arcla-sidebar-menu");
              menu.openPopupAtScreen(window.mozInnerScreenX + side.left + 40, window.mozInnerScreenY + side.top + 120, true);""")
            time.sleep(0.8)
            m.js("document.getElementById('arcla-sidebar-links').openMenu(true)")
            time.sleep(0.8)
            m.js("""const m = [...document.getElementById('arcla-links-menu').children].find(c => c.classList.contains('arcla-links-rule'));
                    m?.openMenu(true);""")
            time.sleep(0.8)
            path = os.path.join(args.out, f"littlearc-{n['step']:02d}-rules-menu.png")
            # Only Arcla's window: the rest of the desktop is someone's own.
            rect = m.js("return [screenX, screenY, outerWidth, outerHeight].map(v => Math.round(v * devicePixelRatio))")
            if capture_screen(path) and sys.platform == "win32":
                powershell(CROP, path, *rect, check=True)
            m.js("document.getElementById('arcla-sidebar-menu').hidePopup()")
        rules_before = main_state(m)["rules"]

        step("The rules and the default survive a restart, and a Little Arcla open at quit comes back")
        m.js("Arcla.openLittle(arguments[0])", other + "/keep")
        wait_little(m, other + "/keep", "a Little Arcla on page KEEP")
        m.js_async("const done = arguments[0]; SessionStore.flushAllWindowsAsync?.().then(() => done(true), () => done(true)) ?? done(true)")
        close(proc, m)
        proc, m, _ = launch(args.binary, profile=profile, remote=True)
        ready(m)
        s = main_state(m)
        check(s["rules"] == rules_before, f"rules after restart: {s['rules']!r}, before: {rules_before!r}")
        check(s["default"] == "little", f"default after restart: {s['default']}")
        send(base + "/h")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0]", base + "/h", timeout=40, what="page H (rule to Work) selected")
        check(m.js("return Arcla.activeId") == work, "the rule did not apply after the restart")
        w = wait_little(m, other + "/keep", "the Little Arcla back after the restart")
        check(bool(w["bar"]) and w["bar"][3] == 36 and (w["toolbox"] is None or w["toolbox"][3] == 0), f"it came back without its bar: {w}")
        little_js(m, "w.close()")
        no_little(m)

        step("Links that start Arcla go where they would have gone: Little Arcla, and Work by its rule")
        m.js("Arcla.removeLinkRule('localhost')")
        close(proc, m)
        proc, m, _ = launch(args.binary, profile=profile, remote=True, args=[other + "/start", base + "/start2"])
        ready(m)
        wait_little(m, other + "/start", "a Little Arcla on the start link")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec == arguments[0] && Arcla.activeId == arguments[1]", base + "/start2", work, timeout=30, what="the second start link selected in Work")
        time.sleep(1)
        s = main_state(m)
        check(not any(u.endswith("/start") for u, _ in s["urls"]), "the start link is also a tab of the main window")
        check([sp for u, sp in s["urls"] if u.endswith("/start2")] == [work], f"the second start link: {s['urls']}")
        check(m.js("return gBrowser.selectedTab.userContextId") == work_container, "the second start link does not have Work's logins")
        check(len([x for x in windows(m) if not x["little"]]) == 1, "no main window, or more than one")
    except Exception as e:
        problems.append(f"step {n['step']} ({n['name']}): {e!r}")
        print("   ERROR:", repr(e), flush=True)
    finally:
        close(proc, m)
        server.shutdown()
        shutil.rmtree(profile, ignore_errors=True)
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nall checks passed")


if __name__ == "__main__":
    main()
