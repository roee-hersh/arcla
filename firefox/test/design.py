#!/usr/bin/env python3
"""Measure the Arcla window against the design, pixel by pixel.

  design.py BINARY [--inject] [--out DIR] [--tolerance PX]

Sets up the window of the design's first screen (1440 x 900: four favorites, pinned rows with an
open folder, three tabs with one selected), measures where everything is drawn and compares it
with the numbers of the design (docs/firefox-design.md). Prints every difference and fails if any
is larger than the tolerance (default 1 px). Saves design-main.png to DIR.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

PAGE = "data:text/html,<title>%s</title><body style='font:16px system-ui;margin:60px'><h1>%s</h1>"

SETUP = """
  const [page] = arguments;
  const sp = Services.scriptSecurityManager.getSystemPrincipal();
  // In the order they are named: each is given the last place (a new tab left to itself goes to the top).
  const open = t => gBrowser.addTab(page.replaceAll('%s', t), { triggeringPrincipal: sp, tabIndex: gBrowser.tabs.length });
  const first = gBrowser.tabs[0];
  const favs = ['Mail', 'Calendar', 'Notes', 'Music'].map(open);
  const inbox = open('Inbox'), design = open('Design System'), roadmap = open('Roadmap'), docs = open('Docs');
  const tabs = ['Meeting notes', 'Weekly report', 'Release checklist'].map(open);
  gBrowser.selectedTab = tabs[1];
  gBrowser.removeTab(first, { animate: false });
  favs.forEach(t => gBrowser.pinTab(t));
  Arcla.setPinned(inbox, true);
  gBrowser.addTabGroup([design, roadmap], { label: 'Product', color: 'grey', insertBefore: design });
  Arcla.setPinned(docs, true);
  Arcla.applySpace();
"""

# [x, y, width, height] of what is drawn, in CSS pixels of the window.
MEASURE = """
  const r = e => { if (!e) return null; const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(v => Math.round(v * 10) / 10); };
  const q = s => document.querySelector(s);
  const tab = l => gBrowser.tabs.find(t => t.label == l);
  const bg = t => t.querySelector('.tab-background');
  const text = e => { const range = document.createRange(); range.selectNodeContents(e); return r(range); };
  const row = l => ({ box: r(bg(tab(l))), icon: r(tab(l).querySelector('.tab-icon-image')), label: text(tab(l).querySelector('.tab-label')) });
  const group = gBrowser.tabGroups[0];
  const out = {
    'window': [0, 0, innerWidth, innerHeight],
    'window close': r(q('#nav-bar .titlebar-close')),
    'window minimize': r(q('#nav-bar .titlebar-min')),
    'window maximize': r(q('#nav-bar .titlebar-max, #nav-bar .titlebar-restore')),
    'back': r(q('#back-button .toolbarbutton-icon')),
    'forward': r(q('#forward-button .toolbarbutton-icon')),
    'reload': r(q('#stop-reload-button .toolbarbutton-icon, #reload-button .toolbarbutton-icon')),
    'sidebar button': r(q('#sidebar-button')),
    'address pill': r(q('#urlbar-container')),
    'space name row': r(q('#arcla-space-head')),
    'space name text': text(q('#arcla-space-name')),
    'folder row': r(group.querySelector('.tab-group-label-container')),
    'folder name text': text(group.querySelector('.tab-group-label')),
    'divider': r(q('#arcla-divider')),
    'divider line': r(q('#arcla-divider .line')),
    'new tab row': r(q('#tabs-newtab-button')),
    'new tab icon': r(q('#tabs-newtab-button .toolbarbutton-icon')),
    'new tab text': (e => { const b = e.getBoundingClientRect(); return [b.x + parseFloat(getComputedStyle(e).paddingInlineStart), b.y, b.width, b.height]; })(q('#tabs-newtab-button .toolbarbutton-text')),
    'menu button': r(q('#PanelUI-menu-button .toolbarbutton-icon, #PanelUI-menu-button .toolbarbutton-badge-stack')),
    'extensions button': r(q('#unified-extensions-button .toolbarbutton-icon')),
    'new space button': r(q('#arcla-add-space')),
    'archive button': r(q('#arcla-archive-btn')),
    'space dots': r(q('#arcla-space-dots')),
    'page': r(q('#tabbrowser-tabbox')),
  };
  ['Mail', 'Calendar', 'Notes', 'Music'].forEach((l, i) => { out['favorite ' + (i + 1)] = r(bg(tab(l))); out['favorite ' + (i + 1) + ' icon'] = r(tab(l).querySelector('.tab-icon-image')); });
  for (const l of ['Inbox', 'Design System', 'Roadmap', 'Docs', 'Meeting notes', 'Weekly report', 'Release checklist']) {
    const m = row(l);
    out[l + ' row'] = m.box; out[l + ' icon'] = m.icon; out[l + ' title'] = m.label;
  }
  out['close on selected'] = r(tab('Weekly report').querySelector('.tab-close-button'));
  return out;
"""

STYLE = """
  const cs = (s, p) => getComputedStyle(typeof s == 'string' ? document.querySelector(s) : s)[p];
  const tab = l => gBrowser.tabs.find(t => t.label == l);
  return {
    'window colour': cs('body', 'backgroundColor') + ' / ' + cs('body', 'backgroundImage').slice(0, 24),
    'text colour': cs(tab('Inbox').querySelector('.tab-label'), 'color'),
    'text size': cs(tab('Inbox').querySelector('.tab-label'), 'fontSize'),
    'muted colour': cs('#arcla-space-name', 'color'),
    'space name size': cs('#arcla-space-name', 'fontSize') + ' / ' + cs('#arcla-space-name', 'fontWeight'),
    'selected row': cs(tab('Weekly report').querySelector('.tab-background'), 'backgroundColor'),
    'row radius': cs(tab('Inbox').querySelector('.tab-background'), 'borderRadius'),
    'favorite tile': cs(tab('Mail').querySelector('.tab-background'), 'backgroundColor') + ' / ' + cs(tab('Mail').querySelector('.tab-background'), 'borderRadius'),
    'page radius': cs('#tabbrowser-tabbox', 'borderRadius'),
  };
"""


def design():
    """The design's numbers, from the sidebar's layout rules (docs/firefox-design.md)."""
    d = {
        "window": [0, 0, 1440, 900],
        # Windows and Linux; on macOS the system draws its lights at the left and these three move right.
        "window minimize": [1312, 4, 40, 28],
        "window maximize": [1352, 4, 40, 28],
        "window close": [1392, 4, 40, 28],
        "back": [8, 4, 28, 28],
        "forward": [36, 4, 28, 28],
        "reload": [64, 4, 28, 28],
        "sidebar button": [220, 4, 28, 28],
        "address pill": [8, 38, 240, 36],
        "space name row": [8, 140, 240, 28],
        "page": [256, 36, 1176, 856],
        "menu button": [8, 862, 28, 28],
        "extensions button": [36, 862, 28, 28],
        "archive button": [64, 862, 28, 28],
        "new space button": [220, 862, 28, 28],
    }
    for i in range(4):
        d[f"favorite {i + 1}"] = [8 + 62 * i, 84, 54, 44]
        d[f"favorite {i + 1} icon"] = [8 + 62 * i + 17, 96, 20, 20]
    # Rows: 32 high, 2 apart, starting 2 under the space name.
    y = 170
    for name, indent in [("Inbox", 0), ("folder", 0), ("Design System", 16), ("Roadmap", 16), ("Docs", 0)]:
        if name == "folder":
            d["folder row"] = [8, y, 240, 32]
        else:
            d[f"{name} row"] = [8, y, 240, 32]
            d[f"{name} icon"] = [18 + indent, y + 8, 16, 16]
        y += 34
    y -= 2
    d["divider"] = [8, y, 240, 18]
    y += 18
    d["new tab row"] = [8, y, 240, 32]
    d["new tab icon"] = [18, y + 8, 16, 16]
    y += 34
    for name in ["Meeting notes", "Weekly report", "Release checklist"]:
        d[f"{name} row"] = [8, y, 240, 32]
        d[f"{name} icon"] = [18, y + 8, 16, 16]
        y += 34
    d["close on selected"] = [222, d["Weekly report row"][1] + 6, 20, 20]
    return d


# Text: only where it starts (x) is fixed by the design; its box depends on the font.
# The divider's line starts at 18 and runs to the quiet "Clear" at its right end (which ends at 238).
TEXT_X = {"divider line": 18, "space name text": 18, "folder name text": 42, "new tab text": 42, "Inbox title": 42, "Design System title": 58,
          "Roadmap title": 58, "Docs title": 42, "Meeting notes title": 42, "Weekly report title": 42, "Release checklist title": 42}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--tolerance", type=float, default=1.0)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, m, profile = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None, width=1440, height=900)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.js(SETUP, PAGE)
        m.wait("return gBrowser.tabs.every(t => !t.hasAttribute('busy'))", what="pages loaded")
        time.sleep(1.5)
        got = m.js(MEASURE)
        style = m.js(STYLE)
        m.screenshot(os.path.join(args.out, "design-main.png"))
    finally:
        close(proc, m, profile)

    want = design()
    bad = 0
    for name, w in want.items():
        g = got.get(name)
        if g is None:
            print(f"MISSING  {name}: not on screen, design {w}")
            bad += 1
            continue
        diff = [round(a - b, 1) for a, b in zip(g, w)]
        if max(abs(v) for v in diff) > args.tolerance:
            print(f"OFF      {name}: drawn {g}, design {w}, off by {diff}")
            bad += 1
    for name, x in TEXT_X.items():
        g = got.get(name)
        if g is None or abs(g[0] - x) > args.tolerance:
            print(f"OFF      {name}: starts at x={g and g[0]}, design x={x}")
            bad += 1
    print("styles:", style)
    total = len(want) + len(TEXT_X)
    if bad:
        print(f"{bad} of {total} measurements differ from the design by more than {args.tolerance} px")
        sys.exit(1)
    print(f"design check passed: {total} measurements within {args.tolerance} px; screenshot in {args.out}")


if __name__ == "__main__":
    main()
