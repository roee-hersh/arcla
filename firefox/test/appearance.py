#!/usr/bin/env python3
"""Check that a space's Appearance (Auto, Light, Dark) decides light or dark for its whole window.

  appearance.py BINARY [--inject] [--out DIR]

One space is Dark and one is Light, and Firefox itself is set to the opposite of each in turn
(Settings' "Website appearance" and a light or dark Firefox theme). For each state this reads the
colours of the sidebar, the space menu, the search box, a context menu (Marionette screenshots do not
show menus, so their computed colours), the Settings page, and a test page that prints its
prefers-color-scheme in its title; switching spaces must flip all of them. It also checks a new tab,
a tab reopened after closing, tabs restored after a restart, an Auto space following Firefox, and two
windows on spaces with different Appearance at the same time. Screenshots go to --out.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

PAGE = ("data:text/html,<title>?</title><script>const q=matchMedia('(prefers-color-scheme: dark)');"
        "const f=()=>document.title='CS-'+(q.matches?'dark':'light');f();q.onchange=f;</script>"
        "<style>:root{color-scheme:light dark}</style><p>test page")

SETUP = """
  const [page] = arguments;
  // Each tab is given the last place: these are made for spaces that are not on screen, and a new tab
  // left to itself goes to the top of the list of the space that is.
  const open = (url, space) => {
    const t = gBrowser.addTrustedTab(url, { tabIndex: gBrowser.tabs.length });
    Arcla.setSpace(t, space);
    return t;
  };
  Arcla.spaces = [
    { id: 'sdark', name: 'Night', icon: '', color: 'lavender', mode: 'dark' },
    { id: 'slight', name: 'Day', icon: '', color: 'sky', mode: 'light' },
    { id: 'sauto', name: 'Follow', icon: '', color: 'mint', mode: 'auto' },
  ].map(s => ({ ...s, color: Arcla.THEMES.some(t => t.id == s.color) ? s.color : Arcla.THEMES[0].id }));
  Arcla.activeId = 'sdark';
  Arcla.saveState();
  for (const id of ['sdark', 'slight', 'sauto']) {
    open(page, id).setAttribute('arcla-test', id + '-page');
    open('about:preferences', id).setAttribute('arcla-test', id + '-prefs');
  }
  for (const t of gBrowser.tabs.filter(t => !t.hasAttribute('arcla-test'))) {
    gBrowser.removeTab(t);
  }
  Arcla.render();
  Arcla.applySpace();
"""

# Colours of everything in the window, for the space on screen and its tabs.
READ = """
  const win = arguments[0] ? [...Services.wm.getEnumerator('navigator:browser')][arguments[0]] : window;
  const doc = win.document, A = win.Arcla, gB = win.gBrowser;
  const lum = c => {
    const v = (c.startsWith('color(') ? c.match(/[0-9.]+/g).map(x => Number(x) * 255) : c.match(/[0-9.]+/g).map(Number));
    return Math.round(0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]);
  };
  const cs = e => win.getComputedStyle(e);
  const out = { space: A.activeId, mode: doc.documentElement.getAttribute('arcla-mode'),
                window: win.browsingContext.prefersColorSchemeOverride };
  out.sidebar = { bg1: doc.documentElement.style.getPropertyValue('--arcla-bg1'), text: cs(doc.getElementById('arcla-space-name')).color };
  out.sidebarText = lum(out.sidebar.text);

  // The space menu.
  const ed = doc.getElementById('arcla-editor');
  A.openEditor(doc.getElementById('arcla-space-more'));
  out.menuBg = cs(ed).backgroundColor; out.menuText = cs(ed).color;
  ed.hidePopover();

  // A context menu: the tab menu, opened off screen of the pointer.
  const ctx = doc.getElementById('tabContextMenu');
  ctx.openPopupAtScreen(win.mozInnerScreenX + 600, win.mozInnerScreenY + 300, true);
  const content = ctx.shadowRoot?.querySelector('[part~="content"]');
  out.ctxBg = content ? cs(content).backgroundColor : cs(ctx).backgroundColor;
  out.ctxText = cs(ctx.querySelector('menuitem:not([hidden])')).color;
  ctx.hidePopup();

  // Tabs: what each page reports, and the Settings page's own colours.
  out.tabs = {};
  for (const t of gB.tabs) {
    const id = t.getAttribute('arcla-test');
    if (!id) continue;
    const b = t.linkedBrowser;
    if (id.endsWith('-prefs')) {
      const w = b.contentWindow;
      out.tabs[id] = w && b.currentURI.spec.startsWith('about:preferences')
        ? { dark: w.matchMedia('(prefers-color-scheme: dark)').matches, bg: w.getComputedStyle(b.contentDocument.documentElement).backgroundColor }
        : { pending: true };
    } else {
      out.tabs[id] = t.label;
    }
  }
  return out;
"""

SEARCH = """
  // The address box in the pill (on a page) or the search box (on a new tab). Marionette stripes the
  // address bar of a remote-controlled browser; the stripes are taken off so the screenshot shows it.
  document.documentElement.removeAttribute('remotecontrol');
  document.getElementById(arguments[0] ? 'cmd_newNavigatorTab' : 'Browser:OpenLocation').doCommand();
  const e = document.querySelector('#urlbar > .urlbar-background');
  return getComputedStyle(e).backgroundColor;
"""


# The box and its results, open: every piece of text that shows, with its colour and the surface under it.
BOX_TEXT = """
  const rgba = c => {
    const v = c.match(/[0-9.]+/g).map(Number);
    return c.startsWith('color(') ? [v[0] * 255, v[1] * 255, v[2] * 255, v.length > 3 ? v[3] : 1] : [v[0], v[1], v[2], v.length > 3 ? v[3] : 1];
  };
  const over = (top, under) => top.slice(0, 3).map((x, i) => x * top[3] + under[i] * (1 - top[3])).concat(1);
  const urlbar = document.getElementById('urlbar');
  const bg = document.querySelector('#urlbar > .urlbar-background');
  const surface = rgba(getComputedStyle(bg).backgroundColor);
  // Opacity on the way up multiplies into the text's own alpha.
  const alpha = e => { let a = 1; for (let n = e; n && n != urlbar; n = n.parentElement) a *= Number(getComputedStyle(n).opacity); return a; };
  const shown = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility == 'visible' && e.textContent.trim(); };
  const out = [];
  const add = (what, e, under) => {
    const c = rgba(getComputedStyle(e).color);
    c[3] *= alpha(e);
    out.push({ what, text: (e.value ?? e.textContent).trim().slice(0, 40), color: over(c, under).map(Math.round), surface: under.map(Math.round) });
  };
  add('input', document.getElementById('urlbar-input'), surface);
  // Every element in a row with text of its own (titles, addresses, "Search with Google", labels,
  // buttons), against the backgrounds stacked under it from the row down.
  const ownText = e => [...e.childNodes].some(n => n.nodeType == 3 && n.textContent.trim());
  for (const row of document.querySelectorAll('.urlbarView-row')) {
    if (!shown(row)) continue;
    const sel = row.hasAttribute('selected') || row.querySelector('[selected]');
    for (const part of [row, ...row.querySelectorAll('*')]) {
      if (!ownText(part) || !shown(part)) continue;
      const chain = [];
      for (let n = part; n && n != urlbar; n = n.parentElement) chain.unshift(n);
      let under = surface;
      for (const n of chain.slice(chain.indexOf(row))) under = over(rgba(getComputedStyle(n).backgroundColor), under);
      add((sel ? 'selected ' : '') + (part.className || part.localName).toString().replace(/urlbarView-/g, ''), part, under);
    }
  }
  const root = document.documentElement;
  return { scheme: getComputedStyle(urlbar).colorScheme, surface: surface.map(Math.round), parts: out,
           field: [root.getAttribute('lwt-toolbar-field'), root.getAttribute('lwt-toolbar-field-focus')] };
"""


def contrast(a, b):
    def rel(c):
        out = []
        for v in c[:3]:
            v /= 255
            out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]
    hi, lo = sorted((rel(a), rel(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def lum(c):
    import re
    v = [float(x) for x in re.findall(r"[0-9.]+", c)]
    if c.startswith("color("):
        v = [x * 255 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    problems = []

    def check(ok, text):
        print(("   ok: " if ok else "   PROBLEM: ") + text, flush=True)
        if not ok:
            problems.append(text)

    def start(profile=None):
        proc, m, prof = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None, profile=profile,
                               width=1457, height=902)
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("document.getElementById('sidebar-container').style.width = '348px'")
        return proc, m, prof

    def firefox(m, dark):
        """Set Firefox itself to dark or light: Website appearance and the theme."""
        m.js_async("""const [dark, done] = arguments;
          Services.prefs.setIntPref('layout.css.prefers-color-scheme.content-override', dark ? 0 : 1);
          AddonManager.getAddonByID(dark ? 'firefox-compact-dark@mozilla.org' : 'firefox-compact-light@mozilla.org')
            .then(a => a.enable()).then(() => setTimeout(done, 800));""", dark)

    def settle(m):
        m.js("gURLBar.handleRevert(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")
        # Settings pages load when first shown; show each one once so it has a document.
        m.js_async("""const done = arguments[0]; const keep = gBrowser.selectedTab;
          const prefs = gBrowser.tabs.filter(t => t.getAttribute('arcla-test')?.endsWith('-prefs') && !t.hidden);
          (async () => { for (const t of prefs) { gBrowser.selectedTab = t; await new Promise(r => setTimeout(r, 900)); }
            gBrowser.selectedTab = keep; setTimeout(done, 500); })();""")

    def expect(name, r, dark, sp):
        want = "dark" if dark else "light"
        print(f"{name}: {r}", flush=True)
        check(r["mode"] == want, f"{name}: the sidebar is {r['mode']}")
        check((r["sidebarText"] > 160) == dark, f"{name}: sidebar text {r['sidebar']['text']}")
        check((lum(r["menuBg"]) < 100) == dark, f"{name}: the space menu is {r['menuBg']} on {r['menuText']}")
        check(r["window"] == want, f"{name}: Firefox's menus are told {r['window']}")
        check((lum(r["ctxText"]) > 160) == dark, f"{name}: the context menu's text is {r['ctxText']} on {r['ctxBg']}")
        check((lum(r["ctxBg"]) < 100) == dark if r["ctxBg"] not in ("rgba(0, 0, 0, 0)", "transparent") else True,
              f"{name}: the context menu's background is {r['ctxBg']}")
        page = r["tabs"].get(sp + "-page")
        check(page == "CS-" + want, f"{name}: the test page in the space says {page}")
        prefs = r["tabs"].get(sp + "-prefs")
        check(bool(prefs) and prefs.get("dark") == dark and (lum(prefs["bg"]) < 100) == dark,
              f"{name}: the Settings page is {prefs}")

    def search(m, name, dark):
        for new_tab, what in ((False, "address"), (True, "search")):
            m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.getAttribute('arcla-test') == Arcla.activeId + '-page')")
            time.sleep(0.3)
            bg = m.js(SEARCH, new_tab)
            time.sleep(0.6)
            m.screenshot(os.path.join(args.out, f"appearance-{name}-{what}.png"))
            m.js("gURLBar.handleRevert(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")
            if new_tab:
                m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")
            check((lum(bg) < 100) == dark, f"{name}: the {what} box is {bg}")

    proc, m, profile = start()
    try:
        m.js(SETUP, PAGE)
        time.sleep(1.5)
        settle(m)

        for fx_dark in (False, True):
            firefox(m, fx_dark)
            fx = "Firefox dark" if fx_dark else "Firefox light"
            for sp, dark in (("sdark", True), ("slight", False)):
                m.js("Arcla.switchSpace(arguments[0])", sp)
                time.sleep(0.8)
                settle(m)
                name = f"{'Dark' if dark else 'Light'} space, {fx}"
                m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.getAttribute('arcla-test') == arguments[0] + '-prefs')", sp)
                time.sleep(0.8)
                m.screenshot(os.path.join(args.out, f"appearance-{sp}-{'fxdark' if fx_dark else 'fxlight'}-settings.png"))
                m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.getAttribute('arcla-test') == arguments[0] + '-page')", sp)
                time.sleep(0.6)
                m.js("Arcla.openEditor(document.getElementById('arcla-space-more'))")
                time.sleep(0.4)
                m.screenshot(os.path.join(args.out, f"appearance-{sp}-{'fxdark' if fx_dark else 'fxlight'}-menu.png"))
                m.js("document.getElementById('arcla-editor').hidePopover()")
                expect(name, m.js(READ, 0), dark, sp)
                search(m, f"{sp}-{'fxdark' if fx_dark else 'fxlight'}", dark)
            # The other space's tabs, hidden, keep their own space's scheme.
            r = m.js(READ, 0)
            check(r["tabs"].get("sdark-page") == "CS-dark", f"{fx}: the Dark space's page while hidden says {r['tabs'].get('sdark-page')}")

            # Auto follows Firefox.
            m.js("Arcla.switchSpace('sauto')")
            time.sleep(0.8)
            settle(m)
            expect(f"Auto space, {fx}", m.js(READ, 0), fx_dark, "sauto")

        # Website appearance alone (default theme), for Auto: it is what Auto follows.
        m.js_async("""const done = arguments[0];
          AddonManager.getAddonByID('default-theme@mozilla.org').then(a => a.enable()).then(() => setTimeout(done, 800));""")
        for site, dark in ((0, True), (1, False)):
            m.js("Services.prefs.setIntPref('layout.css.prefers-color-scheme.content-override', arguments[0])", site)
            time.sleep(0.8)
            r = m.js(READ, 0)
            expect(f"Auto space, Website appearance {'Dark' if dark else 'Light'}", r, dark, "sauto")
        # Website appearance Automatic with the default theme: Auto follows the system (stood in for by
        # ui.systemUsesDarkTheme, which Firefox reads in place of the system's own setting).
        m.js("Services.prefs.setIntPref('layout.css.prefers-color-scheme.content-override', 2)")
        for system, dark in ((1, True), (0, False)):
            m.js("Services.prefs.setIntPref('ui.systemUsesDarkTheme', arguments[0])", system)
            time.sleep(1)
            expect(f"Auto space, system {'dark' if dark else 'light'}", m.js(READ, 0), dark, "sauto")
        # The address box in the pill and the search box on a new tab, results open, readable, with Firefox
        # set to the opposite of the space: the default theme over the system, then a light or dark theme
        # (which gives Firefox's text fields its own colour scheme, :root[lwt-toolbar-field]).
        m.js_async("""const done = arguments[0];
          PlacesUtils.history.insertMany(['one', 'two', 'three'].map((n, i) => ({ url: `https://example.com/settings-${n}`,
            title: `Settings page ${n}`, visits: [{ date: new Date(Date.now() - i * 1000) }] }))).then(() => done(), () => done());""")
        for theme, sp, dark in (("default", "sdark", True), ("default", "slight", False),
                                ("light", "sdark", True), ("dark", "slight", False)):
            m.js("Services.prefs.setIntPref('ui.systemUsesDarkTheme', arguments[0])", 0 if dark else 1)
            m.js_async("""const [id, done] = arguments;
              AddonManager.getAddonByID(id).then(a => a.enable()).then(() => setTimeout(done, 800));""",
                       {"default": "default-theme@mozilla.org", "light": "firefox-compact-light@mozilla.org",
                        "dark": "firefox-compact-dark@mozilla.org"}[theme])
            m.js("Arcla.switchSpace(arguments[0])", sp)
            time.sleep(1)
            for new_tab, what in ((False, "address"), (True, "search")):
                m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.getAttribute('arcla-test') == arguments[0] + '-page')", sp)
                time.sleep(0.4)
                m.js(SEARCH, new_tab)
                m.js("gURLBar.search('settings')")
                m.wait("return gURLBar.view.isOpen && document.querySelectorAll('.urlbarView-row:not([hidden])').length > 1", what="results")
                time.sleep(0.8)
                r = m.js(BOX_TEXT)
                over = f"a {'light' if dark else 'dark'} system" if theme == "default" else f"Firefox's {theme} theme"
                name = f"{'Dark' if dark else 'Light'} space over {over}, {what} box with results"
                m.screenshot(os.path.join(args.out, f"appearance-{sp}-{theme}-{what}-results.png"))
                m.js("gURLBar.handleRevert(); gURLBar.view.close(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")
                if new_tab:
                    m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")
                print(f"{name}: scheme {r['scheme']}, surface {r['surface']}, theme's field {r['field']}", flush=True)
                check((lum("rgb(%d, %d, %d)" % tuple(r["surface"][:3])) < 100) == dark, f"{name}: the surface is {r['surface']}")
                check(len(r["parts"]) > 3, f"{name}: {len(r['parts'])} pieces of text found")
                for part in r["parts"]:
                    ratio = contrast(part["color"], part["surface"])
                    check(ratio >= 4.5, f"{name}: {part['what']} {part['text']!r} {part['color'][:3]} on {part['surface'][:3]}: {ratio:.1f}:1")
        m.js("Services.prefs.clearUserPref('ui.systemUsesDarkTheme')")
        m.js("Services.prefs.setIntPref('layout.css.prefers-color-scheme.content-override', 1)")

        # A space on a Firefox theme is light or dark by the theme, whatever its Appearance says and
        # whatever Firefox is set to: the Dark space on Firefox's Light theme is light, the Light space
        # on the Dark theme is dark (Firefox itself on the default theme, opposite each time).
        m.js_async("""const done = arguments[0];
          AddonManager.getAddonByID('default-theme@mozilla.org').then(a => a.enable()).then(() => setTimeout(done, 800));""")
        m.wait("return Arcla.installedThemes?.some(t => t.id == 'firefox-compact-dark@mozilla.org')", what="the theme list")
        for sp, theme, dark in (("sdark", "firefox-compact-light@mozilla.org", False),
                                ("slight", "firefox-compact-dark@mozilla.org", True)):
            m.js("Services.prefs.setIntPref('ui.systemUsesDarkTheme', arguments[0])", 1 if not dark else 0)
            m.js("Services.prefs.setIntPref('layout.css.prefers-color-scheme.content-override', arguments[0])", 0 if not dark else 1)
            m.js("""const [sp, id] = arguments; Arcla.switchSpace(sp);
                    Arcla.setSpaceTheme(Arcla.activeSpace, Arcla.installedThemes.find(t => t.id == id))""", sp, theme)
            time.sleep(1)
            settle(m)
            expect(f"{'Dark' if sp == 'sdark' else 'Light'} space on Firefox's {'Light' if not dark else 'Dark'} theme",
                   m.js(READ, 0), dark, sp)
            m.js("Arcla.setSpaceTheme(Arcla.activeSpace, null)")
        m.js("Services.prefs.clearUserPref('ui.systemUsesDarkTheme')")
        m.js("Services.prefs.setIntPref('layout.css.prefers-color-scheme.content-override', 1)")

        # A new tab in the Dark space, and a closed tab reopened.
        m.js("Arcla.switchSpace('sdark')")
        time.sleep(0.6)
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", PAGE)
        time.sleep(1.2)
        label = m.js("return gBrowser.selectedTab.label")
        check(label == "CS-dark", f"a new tab in the Dark space says {label}")
        m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
        time.sleep(0.6)
        m.js("gURLBar.handleRevert(); gURLBar.blur()")
        m.js("openTrustedLinkIn('https://example.com/', 'current')")
        time.sleep(3)
        m.js("openTrustedLinkIn(arguments[0], 'current')", PAGE)
        time.sleep(1.5)
        label = m.js("return gBrowser.selectedTab.label")
        check(label == "CS-dark", f"a New Tab in the Dark space, after a page in another process, says {label}")
        m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")
        time.sleep(0.4)
        m.js("SessionStore.undoCloseTab(window, 0)")
        time.sleep(1.5)
        label = m.js("return gBrowser.selectedTab.label")
        check(label == "CS-dark", f"a closed tab reopened in the Dark space says {label}")
        m.screenshot(os.path.join(args.out, "appearance-newtab-dark.png"))

        # Two windows on spaces with different Appearance.
        m.js("window._two = OpenBrowserWindow()")
        m.wait("return window._two.Arcla?._ready && window._two.gBrowserInit?.delayedStartupFinished", what="second window")
        m.js("const w = window._two; w.Arcla.switchSpace('slight')")
        time.sleep(1.5)
        m.js("""const w = window._two; w.gBrowser.selectedTab = w.gBrowser.addTrustedTab(arguments[0]);
                w.Arcla.setSpace(w.gBrowser.selectedTab, 'slight')""", PAGE)
        time.sleep(1.5)
        two = m.js("""const w = window._two; return [w.document.documentElement.getAttribute('arcla-mode'),
                      w.browsingContext.prefersColorSchemeOverride, w.gBrowser.selectedTab.label]""")
        one = m.js("""return [document.documentElement.getAttribute('arcla-mode'), window.browsingContext.prefersColorSchemeOverride,
                      gBrowser.tabs.find(t => t.getAttribute('arcla-test') == 'sdark-page').label]""")
        print("two windows:", one, two, flush=True)
        check(one == ["dark", "dark", "CS-dark"], f"window 1 on the Dark space: {one}")
        check(two == ["light", "light", "CS-light"], f"window 2 on the Light space: {two}")
        m.js("window._two.close()")
        # Firefox takes a window closed just before a quit for part of the quit and opens it again at the
        # next start, unless something was done in another window since: the restart then came up with
        # two windows at times, and the checks below on the wrong one (#24). So do something here, as a
        # user would (another tab and back), and have the session written as it now is.
        m.wait("return SessionStore.getClosedWindowCount() >= 1", what="the second window closed")
        m.js("""const tab = gBrowser.selectedTab;
                gBrowser.selectedTab = gBrowser.visibleTabs.find(t => t != tab && !t.pinned);
                gBrowser.selectedTab = tab;""")
        m.js_async("""const done = arguments[0];
          ChromeUtils.importESModule("moz-src:///browser/components/sessionstore/SessionSaver.sys.mjs")
            .SessionSaver.run().then(() => done(), () => done());""")
    finally:
        close(proc, m, None)

    # Restored tabs: start again on the same profile.
    proc, m, _ = start(profile)
    try:
        # Firefox brings the tabs back one by one: wait for the whole window, not only the first tab.
        m.js_async("const done = arguments[0]; SessionStore.promiseAllWindowsRestored.then(() => setTimeout(done, 500));")
        m.wait("return gBrowser.tabs.filter(t => t.getAttribute('arcla-space') == 'sdark' && !t.selected && !t.pinned).length >= 2",
               what="the Dark space's restored tabs")
        m.js("Arcla.switchSpace('sdark')")
        time.sleep(0.6)
        m.js("""const t = gBrowser.tabs.find(t => t.getAttribute('arcla-space') == 'sdark' && !t.selected && !t.pinned);
                window._restored = t; gBrowser.selectedTab = t;""")
        time.sleep(2)
        r = m.js("""const t = window._restored; return [t.label, t.linkedBrowser.currentURI.spec.slice(0, 30),
                    t.linkedBrowser.browsingContext?.prefersColorSchemeOverride]""")
        print("restored:", r, flush=True)
        check(r[2] == "dark" and (not r[1].startswith("data:") or r[0] == "CS-dark"), f"a restored tab in the Dark space: {r}")
        page = m.js("""const t = gBrowser.tabs.find(t => t.getAttribute('arcla-space') == 'sdark' && t.linkedBrowser.currentURI.spec.startsWith('data:'));
                       if (!t) return null; gBrowser.selectedTab = t; return true""")
        if page:
            time.sleep(1.5)
            label = m.js("return gBrowser.selectedTab.label")
            check(label == "CS-dark", f"the restored test page in the Dark space says {label}")
        else:
            check(False, "no test page was restored in the Dark space")
        m.screenshot(os.path.join(args.out, "appearance-restored-dark.png"))
    finally:
        close(proc, m, profile)

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" - " + p)
        sys.exit(1)
    print(f"\nappearance check passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
