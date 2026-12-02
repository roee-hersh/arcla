#!/usr/bin/env python3
"""A space's Look: one of Arcla's colours or an installed Firefox theme, never both.

  look.py BINARY [--inject] [--out DIR] [--xpi FILE ...]

Every step is a click in the space menu (synthesized inside the browser, as in e2e.py). Three
themes are made on the spot and installed as temporary add-ons (a light one with a gradient like
Firefox's "Nova" themes, a dark one, and a strongly coloured one); --xpi installs real theme files
as well (a copy of each), to see them painted too. Checks: the switch, choosing a theme, two spaces
with two themes in two windows without the theme being turned on for the browser, a colour dot
switching back, "Get more themes", a restart keeping the theme, and the quiet fallback to the
space's colour when its theme is uninstalled. Screenshots go to DIR (default test/out), look-*.png,
at the size of the maintainer's window (1457 wide, sidebar 348).
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

WIDTH, HEIGHT, SIDEBAR = 1457, 900, 348

THEMES = {
    "look-sun@arcla.test": {
        "name": "Test Sun",
        "theme": {
            "colors": {"frame": [249, 245, 230], "toolbar": [255, 255, 255, 0.4], "tab_background_text": [39, 15, 0],
                       "tab_line": [243, 168, 30], "popup_highlight": [219, 130, 14]},
            "images": {"additional_backgrounds": [{"linear-gradient": "90deg, #F9F5E6 0%, #FDE8B5 60%, #FBCC77 100%"}]},
        },
        "dark_theme": {"colors": {"frame": [39, 15, 0], "toolbar": [0, 0, 0, 0.2], "tab_background_text": [242, 240, 248]}},
    },
    "look-night@arcla.test": {
        "name": "Test Night",
        "theme": {"colors": {"frame": "rgb(8, 11, 33)", "toolbar": "rgba(31, 34, 61, 0.4)",
                             "tab_background_text": "rgb(215, 226, 239)", "tab_line": "rgb(205, 35, 185)"}},
    },
    # Strongly coloured, and its own text colour is too faint on it: Arcla has to make it readable.
    "look-poppy@arcla.test": {
        "name": "Test Poppy",
        "theme": {"colors": {"frame": "#d7263d", "toolbar": "#e8505b", "tab_background_text": "#f08080", "tab_line": "#ffd23f"}},
    },
}

CLICK = """
  const [sel] = arguments;
  const e = typeof sel == "string" ? document.querySelector(sel) : null;
  if (!e) return null;
  e.scrollIntoView({ block: "nearest" });
  const r = e.getBoundingClientRect();
  if (!r.width) return null;
  const x = r.x + r.width / 2, y = r.y + r.height / 2;
  const hit = document.elementFromPoint(x, y);
  for (const type of ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, x, y, { button: 0, clickCount: 1, buttons: type == "mousedown" ? 1 : 0 }, {});
  }
  return hit?.closest(sel) ? true : "covered by " + (hit?.id || hit?.className || hit?.localName);
"""
STATE = """
  const root = document.documentElement, ed = document.getElementById("arcla-editor");
  const v = k => root.style.getPropertyValue(k).trim();
  const shown = sel => { const e = ed.querySelector(sel); return !!e && e.getBoundingClientRect().height > 0; };
  return {
    space: Arcla.activeSpace.name, look: root.getAttribute("arcla-look"), mode: root.getAttribute("arcla-mode"),
    colour: root.getAttribute("arcla-theme"), theme: Arcla.activeSpace.theme?.id || null, dark: Arcla.isDark(),
    bg1: v("--arcla-bg1"), bg2: v("--arcla-bg2"), fg: v("--arcla-fg"), muted: v("--arcla-muted"),
    open: ed.matches(":popover-open"),
    switch: [...ed.querySelectorAll("[data-look]")].map(b => b.textContent + (b.classList.contains("sel") ? "*" : "")),
    labels: [...ed.querySelectorAll("label")].filter(l => l.getBoundingClientRect().height > 0).map(l => l.textContent),
    dots: shown(".swatches"), appearance: shown("[data-mode]"), list: shown(".themes"), more: shown(".more"),
    themes: [...ed.querySelectorAll("[data-theme]")].map(b => b.querySelector(".name").textContent + (b.classList.contains("sel") ? "*" : "")),
    ticked: [...ed.querySelectorAll("[data-theme].sel .tick")].map(t => getComputedStyle(t).maskImage != "none"),
  };
"""
CONTRAST = """
  const s = getComputedStyle(document.documentElement);
  const rgb = k => InspectorUtils.colorToRGBA(s.getPropertyValue(k).trim());
  const lum = c => [c.r, c.g, c.b].map(v => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((a, v, i) => a + v * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const fg = rgb("--arcla-fg"), muted = rgb("--arcla-muted"), b1 = rgb("--arcla-bg1"), b2 = rgb("--arcla-bg2");
  return { fg: Math.min(ratio(fg, b1), ratio(fg, b2)), muted: Math.min(ratio(muted, b1), ratio(muted, b2)) };
"""
INSTALL_TEMP = """
  const [dir, done] = arguments;
  const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
  AddonManager.installTemporaryAddon(new FileUtils.File(dir)).then(a => done(a.id), e => done("ERROR " + e));
"""
INSTALL_XPI = """
  const [path, done] = arguments;
  const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
  AddonManager.getInstallForFile(new FileUtils.File(path)).then(i => i.install()).then(a => done([a.id, a.name]), e => done("ERROR " + e));
"""
BROWSER_THEME = """
  const [done] = arguments;
  const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
  AddonManager.getAddonsByTypes(["theme"]).then(l => done(l.filter(a => a.isActive).map(a => a.id)));
"""


class Run:
    def __init__(self, out):
        self.out, self.problems, self.name = out, [], ""

    def step(self, name):
        self.name = name
        print("step", name, flush=True)

    def check(self, ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            self.problems.append(f"{self.name}: {text}")
        return ok

    def shot(self, m, tag):
        time.sleep(0.5)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(self.out, f"look-{tag}.png"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--xpi", action="append", default=[], help="a real theme file to install (a copy) and paint a space with")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="arcla-look-")
    profile = os.path.join(work, "profile")
    os.makedirs(profile)
    dirs = {}
    for tid, spec in THEMES.items():
        d = os.path.join(work, tid.split("@")[0])
        os.makedirs(d)
        manifest = {"manifest_version": 2, "name": spec["name"], "version": "1.0",
                    "browser_specific_settings": {"gecko": {"id": tid}}, "theme": spec["theme"]}
        if "dark_theme" in spec:
            manifest["dark_theme"] = spec["dark_theme"]
        with open(os.path.join(d, "manifest.json"), "w") as f:
            json.dump(manifest, f)
        dirs[tid] = d
    r = Run(args.out)

    def start():
        proc, m, _ = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None, profile=profile, width=WIDTH, height=HEIGHT)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
            # Firefox sets the sidebar's width once it has started; the maintainer's is dragged to 348.
            m.wait("""
              document.getElementById('sidebar-container').style.width = arguments[0] + 'px';
              return Math.round(document.getElementById('sidebar-container').getBoundingClientRect().width) == arguments[0];
            """, SIDEBAR, what=f"a sidebar {SIDEBAR} wide")
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def click(m, sel):
        hit = m.js(CLICK, sel)
        r.check(hit is True, f"could not click {sel}: {hit}")
        time.sleep(0.3)

    def open_menu(m):
        if not m.js("return document.getElementById('arcla-editor').matches(':popover-open')"):
            click(m, "#arcla-space-more")
        m.wait("return document.getElementById('arcla-editor').matches(':popover-open')", what="space menu")

    def close_menu(m):
        m.js("document.getElementById('arcla-editor').hidePopover()")

    def pick(m, name):
        """Theme half of the switch, then the theme's row."""
        open_menu(m)
        click(m, '#arcla-editor [data-look="theme"]')
        tid = m.js("return Arcla.installedThemes.find(t => t.name == arguments[0])?.id", name)
        if r.check(tid, f"no theme {name!r} in the list"):
            click(m, f'#arcla-editor [data-theme="{tid}"]')
        return tid

    proc, m = start()
    try:
        r.step("1. Install the test themes, then put the browser's own theme back (Firefox turns on what it installs)")
        browser_theme = m.js_async(BROWSER_THEME)
        for tid, d in dirs.items():
            got = m.js_async(INSTALL_TEMP, d)
            r.check(got == tid, f"installing {tid}: {got}")
        real = []
        for x in args.xpi:
            copy = os.path.join(work, os.path.basename(x))
            shutil.copy(x, copy)
            got = m.js_async(INSTALL_XPI, copy, timeout_ms=60000)
            if r.check(isinstance(got, list), f"installing {x}: {got}"):
                real.append(got[1])
        m.js_async("""
          const [id, done] = arguments;
          const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
          AddonManager.getAddonByID(id).then(a => a.enable()).then(() => done(true));
        """, browser_theme[0])
        r.check(m.js_async(BROWSER_THEME) == browser_theme, "could not put the browser's theme back")
        m.wait("return Arcla.installedThemes?.length >= arguments[0]", 6 + len(real), what="the theme list")
        print("   browser-wide theme:", browser_theme)
        # A few rows, so the pictures show text on the theme: a pinned row, the selected tab, others.
        m.js("""
          const tabs = ["Inbox", "Roadmap", "Recipes", "Weather"].map(t =>
            gBrowser.selectedTab = gBrowser.addTrustedTab("data:text/html,<title>" + t + "</title><body style='font:16px system-ui;margin:60px'><h1>" + t + "</h1>"));
          Arcla.setPinned(tabs[0], true);
          gBrowser.selectedTab = tabs[1];
        """)
        m.wait("return gBrowser.tabs.filter(t => !t.hidden).some(t => t.label == 'Weather')", what="sample tabs")

        r.step("2. Space menu on Colour: the switch, the dots and Appearance, as before")
        open_menu(m)
        s = m.js(STATE)
        r.check(s["switch"] == ["Colour*", "Theme"], f"switch {s['switch']}")
        r.check(s["labels"] == ["Space", "Look", "Appearance", "Archive tabs after", "AI panel"], f"labels {s['labels']}")
        r.check(s["dots"] and s["appearance"] and not s["list"] and not s["more"], f"Colour half shows {s}")
        r.check(s["look"] == "colour" and s["colour"] == "lavender", s)
        r.shot(m, "01-menu-colour")

        r.step("3. Theme half: the installed themes and Get more themes; no dots, no Appearance; nothing changes yet")
        click(m, '#arcla-editor [data-look="theme"]')
        s = m.js(STATE)
        r.check(s["switch"] == ["Colour", "Theme*"], f"switch {s['switch']}")
        r.check(s["list"] and s["more"] and not s["dots"] and not s["appearance"], f"Theme half shows {s}")
        r.check(s["labels"] == ["Space", "Look", "Archive tabs after", "AI panel"], f"labels {s['labels']}")
        for name in ["Test Sun", "Test Night", "Test Poppy", "Firefox Alpenglow", "Light", "Dark"]:
            r.check(name in s["themes"], f"{name!r} missing from {s['themes']}")
        r.check(not any(t.startswith("Default") or t.startswith("System") for t in s["themes"]), f"the system theme is listed: {s['themes']}")
        r.check(s["look"] == "colour" and s["theme"] is None, f"opening the Theme half alone changed the space: {s}")

        r.step("4. Choose Test Sun: painted from its colours, ticked, and not turned on for the browser")
        sun = pick(m, "Test Sun")
        s = m.js(STATE)
        r.check(s["theme"] == sun and s["look"] == "theme" and s["mode"] == "light" and not s["dark"], s)
        r.check(s["bg1"] == "rgb(249, 245, 230)" and s["bg2"] == "rgb(251, 204, 119)", f"Sun's gradient not used: {s['bg1']} {s['bg2']}")
        r.check(s["themes"].count("Test Sun*") == 1 and sum(t.endswith("*") for t in s["themes"]) == 1 and s["ticked"] == [True], f"tick {s['themes']} {s['ticked']}")
        r.check(m.js_async(BROWSER_THEME) == browser_theme, "choosing a theme for a space turned it on for the browser")
        r.shot(m, "02-menu-theme")
        close_menu(m)
        r.shot(m, "03-space-sun")

        r.step("5. Text stays readable on a light, a dark and a strongly coloured theme")
        for name, dark in [("Test Sun", False), ("Test Night", True), ("Test Poppy", None), ("Firefox Alpenglow", False), ("Light", False), ("Dark", True)] + [(n, None) for n in real]:
            pick(m, name)
            close_menu(m)
            s, c = m.js(STATE), m.js(CONTRAST)
            print(f"   {name}: {s['mode']}, bg {s['bg1']} -> {s['bg2']}, text {s['fg']} ({c['fg']:.1f}:1), quiet text {s['muted']} ({c['muted']:.1f}:1)")
            r.check(c["fg"] >= 4.5 and c["muted"] >= 3.5, f"{name}: text contrast {c}")
            if dark is not None:
                r.check(s["dark"] == dark and s["mode"] == ("dark" if dark else "light"), f"{name}: dark should be {dark}: {s}")
            r.shot(m, "04-space-" + name.lower().replace(" ", "-"))

        r.step("6. A second space with another theme; switching spaces repaints, the other window keeps its own")
        pick(m, "Test Sun")
        close_menu(m)
        click(m, "#arcla-add-space")  # opens the menu of the new space
        night = pick(m, "Test Night")
        close_menu(m)
        s = m.js(STATE)
        r.check(s["space"] == "Space 2" and s["theme"] == night and s["dark"], s)
        m.js("OpenBrowserWindow()")
        m.wait("return Services.wm.getEnumerator('navigator:browser').hasMoreElements() && [...Services.wm.getEnumerator('navigator:browser')].length == 2 && [...Services.wm.getEnumerator('navigator:browser')].every(w => w.Arcla?._ready)", what="second window")
        other = """
          const w = [...Services.wm.getEnumerator('navigator:browser')].find(w => w != window);
          if (arguments[0]) w.Arcla.switchSpace(w.Arcla.spaces[0].id);
          return [w.Arcla.activeSpace.name, w.document.documentElement.style.getPropertyValue('--arcla-bg1'), w.document.documentElement.getAttribute('arcla-mode')];
        """
        before = m.js(other, True)
        r.check(before[0] == "Personal" and before[1] == "rgb(249, 245, 230)" and before[2] == "light", f"second window on Personal: {before}")
        m.js("Arcla.stepSpace(-1)")
        s = m.js(STATE)
        r.check(s["space"] == "Personal" and s["theme"] == sun and s["bg1"] == "rgb(249, 245, 230)", f"back on Personal: {s}")
        m.js("Arcla.stepSpace(1)")
        s = m.js(STATE)
        r.check(s["space"] == "Space 2" and s["theme"] == night and s["mode"] == "dark", f"on Space 2 again: {s}")
        r.check(m.js(other, False) == before, f"switching spaces here changed the other window: {m.js(other, False)} (was {before})")
        r.check(m.js_async(BROWSER_THEME) == browser_theme, "the browser's own theme changed")
        r.shot(m, "05-space-2-night")
        m.js("[...Services.wm.getEnumerator('navigator:browser')].find(w => w != window).close()")

        r.step("7. The Colour half puts back the colour the space had; a dot chooses another")
        open_menu(m)
        s = m.js(STATE)
        r.check(s["switch"] == ["Colour", "Theme*"] and s["list"], f"the menu of a theme space does not open on Theme: {s}")
        click(m, '#arcla-editor [data-look="colour"]')
        s = m.js(STATE)
        r.check(s["theme"] is None and s["look"] == "colour" and s["colour"] == "rose", f"the Colour half did not put rose back: {s}")
        r.check(s["switch"] == ["Colour*", "Theme"] and s["dots"] and s["appearance"], f"menu on Colour: {s}")
        click(m, '#arcla-editor [data-look="theme"]')
        click(m, f'#arcla-editor [data-theme="{night}"]')
        r.check(m.js(STATE)["theme"] == night, "Night not chosen again")
        click(m, '#arcla-editor [data-look="colour"]')
        click(m, '#arcla-editor [data-color="sky"]')
        s = m.js(STATE)
        r.check(s["theme"] is None and s["look"] == "colour" and s["colour"] == "sky", f"after the sky dot: {s}")
        close_menu(m)

        r.step("8. Get more themes opens the Themes page of the add-ons manager")
        open_menu(m)
        click(m, '#arcla-editor [data-look="theme"]')
        click(m, "#arcla-editor .more")
        m.wait("return gBrowser.currentURI.spec.startsWith('about:addons')", what="about:addons")
        m.wait("return gBrowser.selectedBrowser.contentDocument?.querySelector('addon-list[type=theme]') != null || gBrowser.selectedBrowser.contentWindow?.location.hash.includes('theme')", what="the Themes page")
        r.check(not m.js("return document.getElementById('arcla-editor').matches(':popover-open')"), "the menu stayed open")
        r.shot(m, "06-get-more-themes")
        m.js("gBrowser.removeTab(gBrowser.selectedTab)")

        r.step("9. Choose a built-in theme for Personal and a temporary one for Space 2, then restart")
        m.js("Arcla.switchSpace(Arcla.spaces[0].id)")
        alpenglow = pick(m, "Firefox Alpenglow")
        close_menu(m)
        m.js("Arcla.switchSpace(Arcla.spaces[1].id)")
        pick(m, "Test Poppy")
        close_menu(m)
        saved = m.js("return Arcla.spaces.map(s => [s.name, s.color, s.theme?.id])")
        print("   before restart:", saved)
        close(proc, m)
    except BaseException:
        close(proc, m)
        raise

    proc, m = start()
    try:
        r.step("10. After the restart: the built-in theme is kept; the temporary one is gone, so its space has its colour back")
        s = m.js("return [Arcla.activeSpace.name, document.documentElement.getAttribute('arcla-look'), Arcla.spaces.map(s => s.theme?.id || null)]")
        print("   at start:", s)
        m.wait("return Arcla.installedThemes != null", what="the theme list")
        m.wait("return Arcla.spaces[1].theme == null", timeout=10, what="Space 2 falling back")
        spaces = m.js("return Arcla.spaces.map(s => [s.name, s.color, s.theme?.id || null])")
        r.check(spaces == [["Personal", "lavender", alpenglow], ["Space 2", "sky", None]], f"after restart: {spaces}")
        m.js("Arcla.switchSpace(Arcla.spaces[0].id)")
        s = m.js(STATE)
        r.check(s["look"] == "theme" and s["theme"] == alpenglow, f"Personal after restart: {s}")
        r.shot(m, "07-after-restart-alpenglow")

        r.step("11. Uninstalling a space's theme puts the colour it had before back, quietly")
        got = m.js_async(INSTALL_TEMP, dirs["look-poppy@arcla.test"])
        r.check(got == "look-poppy@arcla.test", got)
        m.wait("return Arcla.installedThemes.some(t => t.id == 'look-poppy@arcla.test')", what="Poppy listed")
        m.js("Arcla.switchSpace(Arcla.spaces[1].id)")
        pick(m, "Test Poppy")
        close_menu(m)
        r.check(m.js(STATE)["look"] == "theme", "Poppy not chosen")
        m.js_async("""
          const [done] = arguments;
          const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
          AddonManager.getAddonByID("look-poppy@arcla.test").then(a => a.uninstall()).then(() => done(true));
        """)
        m.wait("return Arcla.activeSpace.theme == null", timeout=10, what="fallback after uninstall")
        s = m.js(STATE)
        r.check(s["look"] == "colour" and s["colour"] == "sky", f"after uninstall: {s}")
        r.check(not any(t.startswith("Test Poppy") for t in m.js("return Arcla.installedThemes.map(t => t.name)")), "Poppy still listed")
        stored = m.js("return JSON.parse(Services.prefs.getStringPref('arcla.spaces')).map(s => s.theme?.id || null)")
        r.check(stored == [alpenglow, None], f"saved spaces after uninstall: {stored}")
        r.shot(m, "08-after-uninstall")

        errors = m.js("return window._arclaErrors || []")
        r.check(not errors, f"script errors: {errors}")
    finally:
        close(proc, m)
        shutil.rmtree(work, ignore_errors=True)

    if r.problems:
        print(f"\n{len(r.problems)} problem(s):")
        for p in r.problems:
            print(" -", p)
        sys.exit(1)
    print(f"look passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
