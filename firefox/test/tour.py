#!/usr/bin/env python3
"""Walk through the states a person meets and save a full-window screenshot of each, to be looked at.

  tour.py BINARY [--inject] [--profile DIR] [--out DIR] [--size WxH]

The other tests say pass or fail on what they were told to check; this one is for looking. Each
screenshot (tour-NN-*.png in DIR, default test/out) comes with a line of facts that are cheap to
get wrong: is anything drawn over anything else, is anything cut off by the window. With --profile
it starts on a COPY of that profile, the way a real, used profile starts (hidden sidebar, a
sidebar dragged wider, restored tabs), not on a clean one.
"""
import argparse
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

CLICK = """
  const [x, y] = arguments;
  for (const type of ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, x, y, { button: 0, clickCount: 1, buttons: type == "mousedown" ? 1 : 0 }, {});
  }
"""
HOVER = "window.synthesizeMouseEvent('mousemove', arguments[0], arguments[1], { button: 0, buttons: 0 }, {});"
CENTER = """
  const e = typeof arguments[0] == 'string' && arguments[0].startsWith('tab:')
    ? gBrowser.tabs.find(t => t.label.startsWith(arguments[0].slice(4)) && !t.hidden)
    : document.querySelector(arguments[0]);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return r.width && r.height ? [r.x + r.width / 2, r.y + r.height / 2] : null;
"""

# Things that are wrong whatever the design says: sidebar parts drawn over each other, or outside the window.
FACTS = """
  const out = [];
  const r = e => e.getBoundingClientRect();
  const shown = e => { const b = r(e); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility != 'hidden'; };
  const name = e => e.id || (e.classList.contains('tabbrowser-tab') ? 'tab ' + JSON.stringify(e.label.slice(0, 18)) : e.localName + '.' + e.className);
  const hidden = document.documentElement.getAttribute('arcla-sidebar') == 'hidden';
  out.push('sidebar ' + (hidden ? 'HIDDEN' : Math.round(r(document.getElementById('sidebar-container')).width) + ' wide') +
           ', window ' + innerWidth + 'x' + innerHeight + ', space ' + JSON.stringify(Arcla.activeSpace.name) +
           ', cmd ' + document.documentElement.getAttribute('arcla-cmd'));
  if (!hidden) {
    const list = document.getElementById('tabbrowser-arrowscrollbox');
    const clip = r(list);
    const parts = [];
    for (const t of gBrowser.tabs) if (!t.hidden && shown(t)) parts.push(t.pinned ? t.querySelector('.tab-background') : t.querySelector('.tab-background'));
    for (const g of gBrowser.tabGroups) { const l = g.querySelector('.tab-group-label-container'); if (shown(l)) parts.push(l); }
    for (const id of ['arcla-space-head', 'arcla-divider', 'tabs-newtab-button', 'arcla-bottom', 'urlbar-container']) { const e = document.getElementById(id); if (e && shown(e)) parts.push(e); }
    const label = e => name(e.closest('.tabbrowser-tab') || e);
    // Parts inside the scrolling list only count where the list shows them.
    const box = e => { const b = r(e); let top = b.top, bottom = b.bottom; if (list.contains(e)) { top = Math.max(top, clip.top); bottom = Math.min(bottom, clip.bottom); } return { left: b.left, right: b.right, top, bottom }; };
    const boxes = parts.map(e => [label(e), box(e)]).filter(([, b]) => b.bottom - b.top > 1);
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const [a, A] = boxes[i], [b, B] = boxes[j];
      const w = Math.min(A.right, B.right) - Math.max(A.left, B.left), h = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top);
      if (w > 2 && h > 2) out.push('OVERLAP ' + a + ' and ' + b + ' by ' + Math.round(w) + 'x' + Math.round(h));
    }
    for (const [a, A] of boxes) if (A.right > innerWidth + 1 || A.bottom > innerHeight + 1 || A.left < -1) out.push('OUTSIDE the window: ' + a);
    const side = r(document.getElementById('sidebar-container'));
    for (const [a, A] of boxes) if (A.right > side.right + 1) out.push('WIDER than the sidebar: ' + a + ' ends at ' + Math.round(A.right) + ', sidebar at ' + Math.round(side.right));
    // Rows, the space name and New Tab span the sidebar, 8 in from each edge, however wide it has been dragged.
    for (const [a, A] of boxes) if (!/favorite|arcla-bottom|urlbar/.test(a) && !gBrowser.tabs.some(t => t.pinned && name(t) == a) && Math.abs(A.right - (side.right - 8)) > 1.5) out.push('NOT AS WIDE as the sidebar: ' + a + ' ends at ' + Math.round(A.right) + ', expected ' + Math.round(side.right - 8));
    if (list.hasAttribute('overflowing')) out.push('list scrolls');
  }
  for (const id of hidden ? ['sidebar-button'] : ['sidebar-button', 'PanelUI-button', 'unified-extensions-button', 'back-button']) {
    const e = document.getElementById(id); if (!e) { out.push('no ' + id); continue; }
    const b = r(e);
    if (!b.width) { out.push(id + ' not drawn'); continue; }
    const hit = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2);
    if (!hit || !(hit == e || e.contains(hit))) out.push('COVERED ' + id + ' by ' + (hit ? name(hit) : 'nothing'));
    const page = r(document.getElementById('tabbrowser-tabbox'));
    if (b.x + b.width / 2 > page.left && b.y + b.height / 2 > page.top && b.x + b.width / 2 < page.right && b.y + b.height / 2 < page.bottom) out.push('OVER THE PAGE: ' + id);
  }
  return out;
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--profile", help="start on a copy of this profile")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--size", default="1440x900")
    ap.add_argument("--tag", default="tour")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    width, height = (int(v) for v in args.size.split("x"))

    profile = None
    if args.profile:
        profile = os.path.join(tempfile.mkdtemp(prefix="arcla-tour-"), "profile")
        shutil.copytree(args.profile, profile, ignore=shutil.ignore_patterns("parent.lock", ".parentlock", "lock", "cache2"),
                        ignore_dangling_symlinks=True, dirs_exist_ok=True)

    proc, m, profile = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None, profile=profile, width=width, height=height)
    n = [0]
    flagged = []

    def shot(name):
        n[0] += 1
        time.sleep(0.5)
        m.screenshot(os.path.join(args.out, f"{args.tag}-{n[0]:02d}-{name}.png"))
        facts = m.js(FACTS)
        print(f"{n[0]:02d} {name}: " + "; ".join(facts), flush=True)
        flagged.extend(f"{n[0]:02d} {name}: {f}" for f in facts if f.split(" ")[0].isupper() and f.split(" ")[0] not in ("HIDDEN",))

    def click(target):
        p = m.js(CENTER, target)
        if not p:
            print(f"   nothing to click for {target}")
            return False
        m.js(CLICK, *p)
        time.sleep(0.6)
        return True

    def close_panels():
        m.js("for (const p of document.querySelectorAll('panel')) { if (p.state == 'open') p.hidePopup(); } for (const p of document.querySelectorAll('[popover]')) { try { p.hidePopover(); } catch (e) {} }")

    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        time.sleep(3)
        shot("as-it-starts")

        if m.js("return document.documentElement.getAttribute('arcla-sidebar')") == "hidden":
            print("   the profile starts with the sidebar hidden: clicking the sidebar button")
            click("#sidebar-button")
            shot("sidebar-brought-back")

        for url in ["https://en.wikipedia.org/wiki/Web_browser", "https://github.com/mozilla", "https://news.ycombinator.com", "https://www.youtube.com"]:
            m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", url)
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", "data:text/html;charset=utf-8,<title>אתר החדשות של ישראל - כותרת ארוכה מאוד לבדיקה</title>שלום")
        try:
            m.wait("return gBrowser.tabs.every(t => t.hidden || !t.hasAttribute('busy'))", what="pages loaded")
        except AssertionError:
            print("   some pages are still loading")
        time.sleep(2)
        shot("real-sites")

        p = m.js(CENTER, "tab:Hacker")
        if p:
            m.js(HOVER, *p)
            shot("hover-a-row")

        click("#tabs-newtab-button")
        shot("new-tab-command-bar")
        m.js("gURLBar.value = 'wiki'; gURLBar.startQuery({ allowAutofill: false })")
        try:
            m.wait("return gURLBar.view.isOpen", what="results")
        except AssertionError:
            print("   no results list opened")
        shot("command-bar-results")
        m.js("gURLBar.handleRevert(); gURLBar.blur()")
        click("tab:Hacker")
        shot("a-real-site-selected")
        click("#urlbar")  # the way a person edits the address: a click on the pill
        time.sleep(0.6)
        shot("editing-the-address")
        m.js("gURLBar.handleRevert(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")
        p = m.js(CENTER, "tab:Mozilla")
        if p:
            m.js(HOVER, *p)
            shot("hover-another-row")
        p = m.js(CENTER, "#tabs-newtab-button")
        if p:
            m.js(HOVER, *p)
            shot("hover-new-tab")

        m.js("""
          const find = l => gBrowser.tabs.find(t => t.label.startsWith(l));
          for (const l of ['Web browser', 'Mozilla']) { const t = find(l); if (t) gBrowser.pinTab(t); }
          const hn = find('Hacker'); if (hn) Arcla.setPinned(hn, true);
          const yt = find('YouTube'); if (yt) gBrowser.addTabGroup([yt], { label: 'Watch later', color: 'grey', insertBefore: yt });
          Arcla.applySpace();
        """)
        close_panels()
        shot("favorites-pinned-folder")
        p = m.js(CENTER, "#pinned-tabs-container .tabbrowser-tab")
        if p:
            m.js(HOVER, *p)
            shot("hover-a-favorite")
        click("#pinned-tabs-container .tabbrowser-tab")
        shot("a-favorite-selected")
        click("tab:Hacker")
        click("tab-group .tab-group-label-container")
        shot("folder-closed")
        click("tab-group .tab-group-label-container")

        m.js("""
          const sp = Services.scriptSecurityManager.getSystemPrincipal();
          for (let i = 1; i <= 26; i++) gBrowser.addTab('data:text/html,<title>Tab number ' + i + '</title>' + i, { triggeringPrincipal: sp });
        """)
        time.sleep(2.5)
        shot("thirty-tabs")
        m.js("gBrowser.selectedTab = gBrowser.tabs.at(-1)")
        time.sleep(1)
        shot("thirty-tabs-last-selected")
        m.js("document.getElementById('tabbrowser-arrowscrollbox').scrollbox.scrollTop = 0")
        shot("thirty-tabs-scrolled-to-top")

        click("#arcla-space-more") or m.js("Arcla.openEditor(document.getElementById('arcla-space-more'))")
        shot("space-editor")
        close_panels()
        m.js("Arcla.activeSpace.mode = 'dark'; Arcla.saveState(); Arcla.render();")
        shot("dark-space")
        m.js("Arcla.activeSpace.mode = 'light'; Arcla.saveState(); Arcla.render();")

        m.js("document.querySelector('sidebar-main').style.width = '348px'")
        time.sleep(0.8)
        shot("sidebar-348-wide")
        m.js("document.querySelector('sidebar-main').style.width = ''")
        m.js("window.resizeTo(1000, 700)")
        time.sleep(1)
        shot("window-1000x700")
        m.js("window.resizeTo(arguments[0], arguments[1])", width, height)

        click("#sidebar-button")
        shot("sidebar-hidden")
        click("#sidebar-button")
        shot("sidebar-shown-again")
    finally:
        close(proc, m, profile)

    print(f"\n{n[0]} screenshots in {args.out} ({args.tag}-NN-*.png)")
    if flagged:
        print(f"{len(flagged)} thing(s) flagged:")
        for f in flagged:
            print(" -", f)
        sys.exit(1)


if __name__ == "__main__":
    main()
