"""The Chromium build's window against the design, pixel by pixel.

    py -3 design.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR [--tolerance PX]

The same numbers as the Firefox build's firefox/test/design.py checks (docs/firefox-design.md), in a
window whose inside is 1440 x 900. It measures where each part is drawn and fails if any is more than
the tolerance (1 px) off. It covers what the Chromium build has so far and grows with it: favorites
and folders are not in it yet, so the space's name is measured from the pill and the rows from the
name, by the same distances as the design's.

No real sites: the pages are data: URLs.
"""

import argparse
import os
import re
import sys
import time

import cdp

# The frame Windows adds round a window: 8 left, right and bottom, none at the top.
INSIDE = (1440, 900)
OUTSIDE = cdp.outside(INSIDE)

MEASURE = """
(() => {
  const r = e => { if (!e) return null; const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(v => Math.round(v * 10) / 10); };
  const q = s => document.querySelector(s);
  const text = e => { const range = document.createRange(); range.selectNodeContents(e); return r(range); };
  const row = t => [...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == t);
  const out = {
    'back': r(q('#back')), 'forward': r(q('#forward')), 'reload': r(q('#reload')),
    'sidebar button': r(q('#sidebar-button')),
    'address pill': r(q('#pill')), 'address pill text': text(q('#pill-text')),
    'space name row': r(q('#arcla-space-head')), 'space name text': text(q('#arcla-space-name')),
    'divider': r(q('#arcla-divider')), 'divider line': r(q('#arcla-divider .line')), 'clear': r(q('#arcla-clear')),
    'new tab row': r(q('.row.newtab')), 'new tab icon': r(q('.row.newtab .icon')), 'new tab text': text(q('.row.newtab .title')),
    'menu button': r(q('#arcla-menu-btn')), 'extensions button': r(q('#arcla-extensions-btn')),
    'archive button': r(q('#arcla-archive-btn')), 'new space button': r(q('#arcla-add-space')),
    'space dots': r(q('#arcla-space-dots')),
  };
  for (const t of %s) {
    const e = row(t);
    out[t + ' row'] = r(e);
    out[t + ' icon'] = r(e.querySelector('.icon:not([hidden])'));
    out[t + ' title'] = text(e.querySelector('.title'));
  }
  out['close on selected'] = r(q('.row.tab[selected] .close'));
  return out;
})()
"""

STYLE = """
(() => {
  const cs = (s, p) => getComputedStyle(typeof s == 'string' ? document.querySelector(s) : s)[p];
  return {
    'text colour': cs('.row.tab .title', 'color'),
    'text size': cs('.row.tab .title', 'fontSize'),
    'text weight': cs('.row.tab .title', 'fontWeight'),
    'muted colour': cs('#arcla-space-name', 'color'),
    'space name size': cs('#arcla-space-name', 'fontSize') + ' / ' + cs('#arcla-space-name', 'fontWeight'),
    'selected row': cs('.row.tab[selected]', 'backgroundColor'),
    'row radius': cs('.row.tab', 'borderRadius'),
    'pill': cs('#pill', 'backgroundColor') + ' / ' + cs('#pill', 'borderRadius'),
    'icon of a page without one': document.querySelector('.row.tab .icon:not([hidden])').textContent + ' / ' +
        cs('.row.tab .icon:not([hidden])', 'borderRadius') + ' / ' + cs('.row.tab .icon:not([hidden])', 'color'),
  };
})()
"""

TABS = ["Meeting notes", "Weekly report", "Release checklist"]  # top to bottom
SELECTED = "Weekly report"


def page_url(title):
    return f"data:text/html,<title>{title}</title><body style='font:16px system-ui;margin:60px'><h1>{title}</h1>"


def design():
    """The design's numbers, [x, y, width, height]."""
    d = {
        # On a Mac the window's own buttons are at the row's left, and the sidebar's are at its right end
        # (docs/chromium-mac.md), the AI panel's last.
        "back": [164, 4, 28, 28] if cdp.MAC else [8, 4, 28, 28],
        "forward": [192, 4, 28, 28] if cdp.MAC else [36, 4, 28, 28],
        "reload": [220, 4, 28, 28] if cdp.MAC else [64, 4, 28, 28],
        "sidebar button": [78, 4, 28, 28] if cdp.MAC else [220, 4, 28, 28],
        "address pill": [8, 38, 240, 36],
        "menu button": [8, 862, 28, 28],
        "extensions button": [36, 862, 28, 28],
        "archive button": [64, 862, 28, 28],
        "new space button": [220, 862, 28, 28],
    }
    # With one row of favorites the name is at 140: 10 under the pill, a 44 row, 12 more. With none, 12 under
    # the pill.
    y = 38 + 36 + 12
    d["space name row"] = [8, y, 240, 28]
    # Rows start 2 under the space name; with nothing pinned the divider is first, right under it (1 below
    # the name, as the last pinned row's own 1 would be).
    y += 28 + 1
    d["divider"] = [8, y, 240, 18]
    y += 18
    # (A Mac has Arc's sizes there: rows 39 high, 41 apart.)
    row = 39 if cdp.MAC else 32
    d["new tab row"] = [8, y, 240, row]
    d["new tab icon"] = [18, y + (row - 16) / 2, 16, 16]
    y += row + 2
    for name in TABS:
        d[f"{name} row"] = [8, y, 240, row]
        d[f"{name} icon"] = [18, y + (row - 16) / 2, 16, 16]
        y += row + 2
    d["close on selected"] = [222, d[f"{SELECTED} row"][1] + (row - 20) / 2, 20, 20]
    return d


# Text: only where it starts (x) is fixed by the design; its box depends on the font.
TEXT_X = {"divider line": 18, "space name text": 18, "new tab text": 42, "address pill text": 20,
          **{f"{name} title": 42 for name in TABS}}

# As the Firefox build 0.1.6 computes them for the lavender space (measured 2026-12-06).
STYLES = {
    "text colour": "rgb(43, 34, 63)",          # hsl(258 29% 19%)
    "text size": "14px" if cdp.MAC else "13px",
    "text weight": "400",  # as in Arc: only a folder's name is bold
    "muted colour": "rgb(78, 69, 104)",        # hsl(258 20% 34%)
    "space name size": "13px / 600" if cdp.MAC else "12px / 600",
    "selected row": "rgba(255, 255, 255, 0.7)",
    "row radius": "8px",
    "pill": "rgba(255, 255, 255, 0.22) / 10px",
    "icon of a page without one": "M / 4px / rgb(255, 255, 255)",   # a letter tile
}

# The window's own buttons: 40 x 28 each, 4 from the top, 8 from the right. What Windows is told is at
# each spot (8 minimize, 9 maximize, 20 close), just inside each button's corners and just outside the row.
RIGHT = INSIDE[0] - 8
WINDOW_BUTTONS = {
    "minimize, top left": (RIGHT - 119, 5, 8), "minimize, bottom right": (RIGHT - 81, 31, 8),
    "maximize, top left": (RIGHT - 79, 5, 9), "maximize, bottom right": (RIGHT - 41, 31, 9),
    "close, top left": (RIGHT - 39, 5, 20), "close, bottom right": (RIGHT - 1, 31, 20),
    "left of the buttons": (RIGHT - 122, 18, "caption"), "right of the buttons": (RIGHT + 2, 18, "caption"),
    "under the buttons": (RIGHT - 60, 34, "caption"),
}
if cdp.MAC:
    # A Mac has the system's own three, at the sidebar's top left: Arcla draws none. What is asked here is
    # that the row beside them and the strip above the page move the window.
    WINDOW_BUTTONS = {
        "beside the window's buttons": (*cdp.SIDEBAR_GRIP, "caption"),
        "above the page": (800, cdp.STRIP_Y, "caption"),
        "above the page, at the right end": (RIGHT, cdp.STRIP_Y, "caption"),
    }


def same_style(got, want):
    """Equal, with colour channels allowed 1 apart (the two engines round hsl() differently)."""
    numbers = lambda text: [float(n) for n in re.findall(r"[\d.]+", text or "")]
    words = lambda text: re.sub(r"[\d.]+", "#", text or "")
    a, b = numbers(got), numbers(want)
    return words(got) == words(want) and len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    parser.add_argument("--tolerance", type=float, default=1.0)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    # Opened last to first: a new tab is the first row under New Tab.
    proc, browser, profile = cdp.launch(args.binary, args=[page_url(TABS[-1])], size=OUTSIDE)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        for title in reversed(TABS[:-1]):
            browser.new_tab(page_url(title))
        titles = "[...document.querySelectorAll('.row.tab .title')].map(e => e.textContent)"
        sidebar.wait(f"JSON.stringify({titles}) == JSON.stringify({TABS!r})".replace("'", '"'), what="the three rows")
        sidebar.js(f"[...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == '{SELECTED}').click()")
        sidebar.wait(f"document.querySelector('.row.tab[selected] .title').textContent == '{SELECTED}'", what="the selected row")
        time.sleep(1)

        assert list(browser.window_size()) == list(INSIDE), browser.window_size()
        got = sidebar.js(MEASURE % repr(TABS))
        style = sidebar.js(STYLE)
        page = browser.page(page_url(SELECTED))
        got["page"] = [256, cdp.TOP, *page.js("[innerWidth, innerHeight]")]  # its place is checked by smoke.py
        hits = {name: browser.hit(x, y) for name, (x, y, _) in WINDOW_BUTTONS.items()}
        browser.screenshot(os.path.join(args.out, "design-main.png"))
    finally:
        cdp.quit(proc, browser, profile)

    want = design()
    want["page"] = [256, cdp.TOP, 1176, 900 - cdp.TOP - 8]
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
    for name, w in STYLES.items():
        if not same_style(style.get(name), w):
            print(f"OFF      {name}: {style.get(name)}, design {w}")
            bad += 1
    for name, (x, y, w) in WINDOW_BUTTONS.items():
        if hits[name] != w:
            print(f"OFF      window buttons, {name} ({x}, {y}): {hits[name]}, design {w}")
            bad += 1
    total = len(want) + len(TEXT_X) + len(STYLES) + len(WINDOW_BUTTONS)
    if bad:
        print(f"{bad} of {total} measurements differ from the design")
        return 1
    print(f"design test passed: {total} measurements within {args.tolerance} px; screenshot in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
