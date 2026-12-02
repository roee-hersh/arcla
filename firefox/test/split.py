#!/usr/bin/env python3
"""Split view in the sidebar (docs/firefox/19-split-view.png): where a split goes, how it moves, and
what is left when it is separated. Two tabs side by side are Firefox's own; its row is one element
(tab-split-view-wrapper) that holds both.

  split.py BINARY [--inject] [--out DIR]

Every step checks what is drawn from top to bottom, and that nothing is drawn over anything else.
The real mouse is not used (see drag.py).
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
from drag import Drag  # noqa: E402
from e2e import CLICK, DRAG_MARKS, PAGE  # noqa: E402

# What is drawn in the sidebar, top to bottom: [name, top, height]. A split is "A+B"; "line" is the
# divider, "new" the New Tab row, and a folder's name has a slash after it.
DRAWN = """
  const out = [];
  const add = (name, e) => { const r = e.getBoundingClientRect(); if (r.height > 0 && r.width > 0) out.push([name, Math.round(r.y), Math.round(r.height)]); };
  for (const t of gBrowser.tabs) if (!t.hidden && !t.pinned && !t.splitview) add(t.label, t);
  for (const s of document.querySelectorAll("tab-split-view-wrapper")) add(s.tabs.map(t => t.label).join("+"), s);
  for (const g of gBrowser.tabGroups) add(g.label + "/", g.querySelector(".tab-group-label-container"));
  add("line", Arcla.divider);
  add("new", document.getElementById("tabs-newtab-button"));
  return out.sort((a, b) => a[1] - b[1]);
"""
# {label: [pinned, folder, in a split, saved as pinned]}
STATE = """
  return Object.fromEntries(gBrowser.tabs.filter(t => !Arcla.isHolder(t)).map(t =>
    [t.label, [t.hasAttribute("arcla-pinned"), t.group?.label || "", !!t.splitview, SessionStore.getCustomTabValue(t, "arcla-pinned") == "1"]]));
"""
TAB = "gBrowser.tabs.find(t => t.label == %r)"
# A drag as a hand does it: a move in every frame along `path` ([[ms, x, y], ...], straight between them), each
# off by up to `shake` px: most of it the slow shake every hand has (about 9 times a second), the rest at random. Gives, for every frame, [ms, pointer y, the dragged row's middle as drawn, what
# is shown, the left edge of what is drawn of it].
HAND = """
  const [path, shake, label, seed, done] = arguments;
  const d = window._drag;
  let n = seed;
  const random = () => { n = (n * 1103515245 + 12345) % 2147483648; return (n / 2147483648 - 0.5) * 2; };
  const turn = random() * Math.PI;
  const off = (ms, which) => shake * (0.7 * Math.sin(ms * 0.0565 + turn + which) + 0.3 * random());
  const tab = gBrowser.tabs.find(t => t.label == label);
  const out = [];
  const start = performance.now();
  let x = 0, y = 0;
  const frame = () => {
    const ms = performance.now() - start;
    const r = tab.getBoundingClientRect();
    if (y) out.push([ms, y, (r.top + r.height / 2), Arcla._split?.shown || "", tab.querySelector(".tab-stack").getBoundingClientRect().left]);
    if (ms > path.at(-1)[0]) return done(out);
    const i = Math.max(1, path.findIndex(p => ms <= p[0]));
    const [a, ax, ay] = path[i - 1], [b, bx, by] = path[i], f = (ms - a) / (b - a);
    x = ax + (bx - ax) * f + off(ms, 0);
    y = ay + (by - ay) * f + off(ms, 1);
    window.windowUtils.dispatchDOMEventViaPresShellForTesting(document.elementFromPoint(x, y), new DragEvent("dragover", { bubbles: true,
      cancelable: true, view: window, clientX: x, clientY: y, screenX: window.mozInnerScreenX + x, screenY: window.mozInnerScreenY + y,
      dataTransfer: d.session.dataTransfer }));
    d.x = x; d.y = y;
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
"""
# The middle of a row, by its name as in DRAWN.
POINT = """
  const [name] = arguments;
  const e = name == "line" ? Arcla.divider
    : name.endsWith("/") ? gBrowser.tabGroups.find(g => g.label + "/" == name).querySelector(".tab-group-label-container")
    : name.includes("+") ? [...document.querySelectorAll("tab-split-view-wrapper")].find(s => s.tabs.map(t => t.label).join("+") == name)
    : gBrowser.tabs.find(t => t.label == name && !t.hidden);
  const r = e?.getBoundingClientRect();
  return r?.height ? [r.x + r.width / 2, r.y + r.height / 2, r.height] : null;
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="arcla-split-")
    problems = []
    n = {"step": 0, "name": ""}

    def start():
        proc, m, _ = launch(args.binary, prefs={**(ARCLA_PREFS if args.inject else {}), "arcla.github.base": "http://localhost:9"}, profile=profile)  # never github.com
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
            m.js("document.documentElement.removeAttribute('remotecontrol')")
            time.sleep(0.5)
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def step(name):
        n["step"] += 1
        n["name"] = name
        print(f"step {n['step']}. {name}", flush=True)

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(f"step {n['step']} ({n['name']}): {text}")
        return ok

    def shot(m, tag):
        m.screenshot(os.path.join(args.out, f"split-{n['step']:02d}-{tag}.png"))

    def drawn(m, want, tag=None):
        """The sidebar shows exactly `want`, top to bottom, and nothing covers anything."""
        time.sleep(0.9)  # rows slide into place
        m.js("window.synthesizeMouseEvent('mousemove', window.innerWidth - 200, window.innerHeight - 200, {}, {})")
        got = m.js(DRAWN)
        check([g[0] for g in got] == want, f"drawn {[g[0] for g in got]}, expected {want}")
        for (a, ay, ah), (b, by, _) in zip(got, got[1:]):
            check(by >= ay + ah - 1, f"{a!r} ({ay} to {ay + ah}) is covered by {b!r} (from {by}): {got}")
        if tag:
            shot(m, tag)

    def state(m, want):
        """want: {label: (pinned, folder, in a split)}"""
        got = m.js(STATE)
        for label, (pinned, folder, split) in want.items():
            g = got.get(label)
            if not check(g is not None, f"{label!r} is gone: {got}"):
                continue
            check(g[1:3] == [folder, split], f"{label!r}: folder {g[1]!r}, in a split {g[2]}; expected {folder!r}, {split}")
            if not folder:
                check(g[0] == pinned and g[3] == pinned, f"{label!r}: pinned {g[0]}, saved as pinned {g[3]}; expected {pinned}")

    def open_page(m, title):
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", PAGE % (title, title))
        m.wait("return gBrowser.selectedTab.label == arguments[0]", title, what=f"page {title}")

    def alt_click(m, current, other):
        """Firefox's own way: on one tab, Alt+click another one."""
        m.js(f"gBrowser.selectedTab = {TAB % current}")
        m.js(f"""
          const t = {TAB % other};
          t.querySelector(".tab-content").dispatchEvent(new MouseEvent("click", {{ bubbles: true, cancelable: true, button: 0, altKey: true, view: window }}));
        """)
        m.wait(f"return {TAB % current}.splitview && {TAB % current}.splitview == {TAB % other}.splitview", what=f"{current} and {other} in a split")

    def separate(m, label):
        m.js(f"{TAB % label}.splitview.unsplitTabs('menu_separate')")
        m.wait(f"return !{TAB % label}.splitview", what="the split separated")

    def command(m, label, item):
        """An entry of the tab's right-click menu."""
        m.js(f"TabContextMenu.contextTab = {TAB % label}; Arcla.updateTabMenu(TabContextMenu.contextTab); document.getElementById(arguments[0]).doCommand();", item)
        time.sleep(0.4)

    def drag(m, name, to, where, tag, during=None, grab="row"):
        """Drag a row (by its name as drawn) to above, below or onto another one. A split can be
        grabbed by the gap between its tabs ("gap") or by its bottom edge ("edge")."""
        x, y, h = m.js(POINT, name)
        gx, gy = {"row": (x - 60, y), "gap": (x, y), "edge": (x - 60, y + h / 2 - 2)}[grab]
        if grab != "row":
            on = m.js("return document.elementFromPoint(arguments[0], arguments[1])?.localName", gx, gy)
            check(on == "tab-split-view-wrapper", f"grabbing by the {grab}: the pointer is on {on}")
        with Drag(m, gx, gy) as d:
            for _ in range(4):  # rows part for the dragged one: follow the target
                tx, ty, th = m.js(POINT, to)
                # (Firefox goes by where the dragged row is, not the pointer: allow for where it was grabbed.)
                d.to(d.x, ty + gy - y + {"above": -th * 0.45, "below": th * 0.45, "onto": 0}[where], steps=5)
            shot(m, tag + "-drag")
            if during:
                during(d)
            d.drop()
        time.sleep(0.6)
        marks = m.js(DRAG_MARKS)
        check(marks["clean"], f"left over after the drag: {marks['left']}")

    proc, m = start()
    try:
        for title in ("Docs", "Calendar", "Hacker News", "Reddit", "YouTube"):
            open_page(m, title)
        m.js(f"for (const t of [{TAB % 'Docs'}, {TAB % 'Calendar'}]) Arcla.setPinned(t, true)")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News", "Reddit", "YouTube"])

        step("Two unpinned tabs: the split stays below the line, and New Tab keeps its own row")
        alt_click(m, "Hacker News", "Reddit")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News+Reddit", "YouTube"], "unpinned")
        state(m, {"Hacker News": (False, "", True), "Reddit": (False, "", True), "Docs": (True, "", False)})

        step("The two pages are apart, and only the one in use has the outline")
        for label in ("Hacker News", "Reddit"):
            m.js(f"gBrowser.selectedTab = {TAB % label}")
            time.sleep(0.6)
            pages = m.js("""
              const box = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
              return [box.left, box.right, ...gBrowser.selectedTab.splitview.tabs.map(t => {
                const c = document.getElementById(t.linkedPanel).querySelector(".browserContainer");
                const r = c.getBoundingClientRect(), s = getComputedStyle(c);
                return [t.label, r.left, r.right, s.outlineStyle == "solid" ? parseFloat(s.outlineWidth) : 0, s.borderTopLeftRadius];
              })];
            """)
            left, right, a, b = pages
            check(4 <= b[1] - a[2] <= 12, f"the pages are {b[1] - a[2]} apart: {pages}")
            check(abs(a[1] - left) <= 1 and abs(b[2] - right) <= 1, f"the pages do not reach the page area's edges: {pages}")
            check({p[0]: p[3] for p in (a, b)} == {l: (2 if l == label else 0) for l in ("Hacker News", "Reddit")}, f"outlines with {label} in use: {pages}")
            check(a[4] == b[4] == "10px", f"corners: {pages}")
            shot(m, "pages-" + label.split()[0].lower())
        m.js(f"gBrowser.selectedTab = {TAB % 'YouTube'}")
        time.sleep(0.6)
        # Firefox's label on the page that is not in use, in a dark and in a light space.
        m.js(f"gBrowser.selectedTab = {TAB % 'Reddit'}")
        for mode in ("dark", "light"):
            m.js("Arcla.activeSpace.mode = arguments[0]; Arcla.applyTheme()", mode)
            time.sleep(0.6)
            label = m.js(f"""
              const e = document.getElementById({TAB % 'Hacker News'}.linkedPanel).querySelector("split-view-footer");
              const s = getComputedStyle(e);
              const lum = v => {{ const c = InspectorUtils.colorToRGBA(v); return [c.r, c.g, c.b].map(x => (x /= 255) <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4).reduce((a, x, i) => a + x * [0.2126, 0.7152, 0.0722][i], 0); }};
              const [bg, fg] = [lum(s.backgroundColor), lum(s.color)];
              return [e.getBoundingClientRect().width > 0, bg, (Math.max(bg, fg) + 0.05) / (Math.min(bg, fg) + 0.05)];
            """)
            check(label[0] and (label[1] < 0.2) == (mode == "dark") and label[2] >= 4.5, f"the other page's label in a {mode} space (shown, lightness, contrast): {label}")
        m.js("Arcla.activeSpace.mode = 'auto'; Arcla.applyTheme()")
        # A page that has drawn nothing yet has a colour under it, but not under its edges, where it would show
        # round the corners of a dark page.
        def under(m, script):
            return m.js(f"""
              const e = {script}, s = getComputedStyle(e), b = getComputedStyle(e, "::before");
              const probe = document.createElement("div"); document.documentElement.append(probe);
              probe.style.backgroundColor = "Canvas"; const canvas = getComputedStyle(probe).backgroundColor; probe.remove();
              return [s.backgroundColor, b.backgroundColor == canvas, b.content != "none", b.top, b.left];
            """)
        page = under(m, f"document.getElementById({TAB % 'Reddit'}.linkedPanel).querySelector('.browserContainer')")
        check(page == ["rgba(0, 0, 0, 0)", True, True, "1px", "1px"], f"under a page of a split: {page}")
        m.js(f"gBrowser.selectedTab = {TAB % 'YouTube'}")
        time.sleep(0.6)
        line = m.js("return [...document.querySelectorAll('tab-split-view-wrapper .tab-stack')].map(e => getComputedStyle(e).borderInlineStartWidth)")
        check(line == ["0px", "0px"], f"a line between the tabs of a split that is not on screen: {line}")
        alone = m.js("""
          const c = document.getElementById(gBrowser.selectedTab.linkedPanel).querySelector(".browserContainer");
          const s = getComputedStyle(c), r = c.getBoundingClientRect(), box = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
          return [s.outlineStyle == "solid", Math.abs(r.width - box.width) <= 1];
        """)
        check(alone == [False, True], f"a single page after a split: outlined, the full width: {alone}")
        page = under(m, "document.getElementById('tabbrowser-tabbox')")
        check(page == ["rgba(0, 0, 0, 0)", True, True, "1px", "1px"], f"under a single page: {page}")
        shot(m, "single-page")
        m.js(f"gBrowser.selectedTab = {TAB % 'Hacker News'}")

        step("The same with nothing pinned but a folder, as first reported")
        m.js(f"for (const t of [{TAB % 'Docs'}, {TAB % 'Calendar'}]) Arcla.setPinned(t, false)")
        m.js("Arcla.newEmptyFolder('Work', { edit: false })")
        drawn(m, ["Work/", "line", "new", "Calendar", "Docs", "Hacker News+Reddit", "YouTube"])
        m.js(f"for (const t of [{TAB % 'Docs'}, {TAB % 'Calendar'}]) gBrowser.hideTab(t)")
        m.js("Arcla.updateDivider()")
        drawn(m, ["Work/", "line", "new", "Hacker News+Reddit", "YouTube"], "first-below-the-line")
        m.js("Arcla.applySpace()")
        m.js("gBrowser.removeTabGroup(gBrowser.tabGroups[0])")
        m.wait("return !gBrowser.tabGroups.length", what="the folder deleted")
        m.js(f"for (const t of [{TAB % 'Docs'}, {TAB % 'Calendar'}]) Arcla.setPinned(t, true)")

        step("Separate it: both tabs next to each other, in the same place")
        separate(m, "Reddit")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News", "Reddit", "YouTube"], "separated")
        state(m, {"Hacker News": (False, "", False), "Reddit": (False, "", False)})

        step("From a pinned tab, with an unpinned one: the split is pinned, both tabs")
        alt_click(m, "Docs", "Reddit")
        drawn(m, ["Docs+Reddit", "Calendar", "line", "new", "Hacker News", "YouTube"], "pinned")
        state(m, {"Docs": (True, "", True), "Reddit": (True, "", True)})
        separate(m, "Docs")
        drawn(m, ["Docs", "Reddit", "Calendar", "line", "new", "Hacker News", "YouTube"], "pinned-separated")
        state(m, {"Docs": (True, "", False), "Reddit": (True, "", False)})

        step("From an unpinned tab, with a pinned one: the split is unpinned, both tabs")
        alt_click(m, "Hacker News", "Reddit")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News+Reddit", "YouTube"])
        state(m, {"Hacker News": (False, "", True), "Reddit": (False, "", True)})

        step("Pin and Unpin in the menu of either half act on the whole split; Favorites are not offered")
        command(m, "Reddit", "arcla-ctx-pin")
        drawn(m, ["Docs", "Calendar", "Hacker News+Reddit", "line", "new", "YouTube"])
        state(m, {"Hacker News": (True, "", True), "Reddit": (True, "", True)})
        hidden = m.js(f"Arcla.updateTabMenu({TAB % 'Reddit'}); return document.getElementById('arcla-ctx-favorite').hidden")
        check(hidden, "a tab in a split is offered as a favorite")
        m.js(f"gBrowser.selectedTab = {TAB % 'Reddit'}; Arcla.togglePinned()")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News+Reddit", "YouTube"])
        state(m, {"Hacker News": (False, "", True), "Reddit": (False, "", True)})

        step("Drag the split above the line: both are pinned. Below it again: both are unpinned")
        drag(m, "Hacker News+Reddit", "Calendar", "above", "to-pinned")
        drawn(m, ["Docs", "Hacker News+Reddit", "Calendar", "line", "new", "YouTube"], "dragged-up")
        state(m, {"Hacker News": (True, "", True), "Reddit": (True, "", True)})
        drag(m, "Hacker News+Reddit", "YouTube", "below", "to-unpinned")
        drawn(m, ["Docs", "Calendar", "line", "new", "YouTube", "Hacker News+Reddit"], "dragged-down")
        state(m, {"Hacker News": (False, "", True), "Reddit": (False, "", True)})

        step("Dragged by its edge and by the gap between its tabs, it follows the same rules")
        drag(m, "Hacker News+Reddit", "Calendar", "above", "by-the-gap", grab="gap")
        drawn(m, ["Docs", "Hacker News+Reddit", "Calendar", "line", "new", "YouTube"])
        state(m, {"Hacker News": (True, "", True), "Reddit": (True, "", True)})
        drag(m, "Hacker News+Reddit", "YouTube", "below", "by-the-edge", grab="edge")
        drawn(m, ["Docs", "Calendar", "line", "new", "YouTube", "Hacker News+Reddit"])
        state(m, {"Hacker News": (False, "", True), "Reddit": (False, "", True)})

        step("Its right-click menu has Arcla's folder entries, not Firefox's as well")
        def tab_menu(m, label):
            """Right-click a tab: the entries that show."""
            x, y = m.js(f"const r = {TAB % label}.getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2]")
            m.js(CLICK, x, y, 2)
            m.wait("return document.getElementById('tabContextMenu').state == 'open'", what=f"the menu of {label}")
            got = m.js("return [TabContextMenu.contextTab.label, [...document.getElementById('tabContextMenu').children].filter(i => i.getBoundingClientRect().height > 0).map(i => i.id)]")
            m.js("document.getElementById('tabContextMenu').hidePopup()")
            time.sleep(0.5)
            check(got[0] == label, f"the menu is for {got[0]!r}, not {label!r}")
            return got[1]
        shown = tab_menu(m, "Reddit")
        check("arcla-ctx-folder" in shown and not {"context_moveSplitViewToNewGroup", "context_ungroupSplitView", "context_moveTabToGroup"} & set(shown),
              f"the menu of a split shows {shown}")
        check("context_moveTabToSplitView" in tab_menu(m, "YouTube"), "Add Split View is not offered for an ordinary tab")
        m.js(f"{TAB % 'YouTube'}.setAttribute('arcla-gh-signin', 'true')")
        check("context_moveTabToSplitView" not in tab_menu(m, "YouTube"), "Add Split View is offered for a sign-in row")
        m.js(f"{TAB % 'YouTube'}.removeAttribute('arcla-gh-signin')")
        for row in m.js("return gBrowser.tabs.filter(t => t.linkedBrowser.currentURI.spec.endsWith('/login')).map(t => t.label)"):
            print("   (a sign-in page opened:", row, ")", flush=True)
            m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.linkedBrowser.currentURI.spec.endsWith('/login')), { animate: false })")

        step("A blank half does not stay behind, with no row, when the split is separated")
        for how in ("", "pinned", "folder"):
            m.js(f"gBrowser.selectedTab = {TAB % 'YouTube'}")
            before = m.js("return gBrowser.tabs.filter(t => !Arcla.isHolder(t)).length")
            m.js(f"""
              const blank = gBrowser.addTrustedTab("about:blank", {{ skipAnimation: true }});
              window._blank = blank;
              gBrowser.selectedTab = blank;
            """)
            time.sleep(0.6)
            m.js(f"gBrowser.addTabSplitView([window._blank, {TAB % 'YouTube'}], {{ insertBefore: window._blank }}); gBrowser.selectedTab = {TAB % 'YouTube'}")
            time.sleep(0.7)
            check(m.js("return window._blank.isConnected && window._blank.getBoundingClientRect().width > 50"), "the blank half is not shown")
            if how == "pinned":
                m.js(f"Arcla.setPinned({TAB % 'YouTube'}, true)")
            elif how == "folder":
                command(m, "YouTube", "arcla-ctx-folder")
                m.js("for (const p of document.querySelectorAll('panel')) { if (p.state == 'open') p.hidePopup(); }")
            separate(m, "YouTube")
            time.sleep(0.8)
            left = m.js("return [window._blank.isConnected && !window._blank.closing, gBrowser.tabs.filter(t => !Arcla.isHolder(t)).length]")
            check(left == [False, before], f"after separating ({how or 'plain'}): the blank tab is still open {left[0]}, tabs {before} -> {left[1]}")
            if how == "folder":
                m.js(f"gBrowser.ungroupTab({TAB % 'YouTube'})")
                time.sleep(0.4)
                m.js("gBrowser.removeTabGroup(gBrowser.tabGroups.find(g => g.label == 'New Folder'))")
                m.wait("return !gBrowser.tabGroups.length", what="the folder deleted")
            m.js(f"Arcla.setPinned({TAB % 'YouTube'}, false)")
        m.js(f"gBrowser.moveTabBefore({TAB % 'YouTube'}, {TAB % 'Hacker News'}.splitview)")
        drawn(m, ["Docs", "Calendar", "line", "new", "YouTube", "Hacker News+Reddit"])

        step("A change event for a split whose tabs it already has changes nothing (a session being restored)")
        kept = m.js(f"""
          const row = {TAB % 'Reddit'}.splitview;
          SessionStore.setCustomTabValue(row.tabs[0], "arcla-pinned", "1");
          row.dispatchEvent(new CustomEvent("SplitViewTabChange", {{ bubbles: true }}));
          const value = SessionStore.getCustomTabValue(row.tabs[0], "arcla-pinned");
          SessionStore.setCustomTabValue(row.tabs[0], "arcla-pinned", "");
          return value;
        """)
        check(kept == "1", f"the saved pinned state was overwritten: {kept!r}")

        step("Drag another tab past a split, and the first row below the line past the line")
        drag(m, "YouTube", "Hacker News+Reddit", "below", "past-split")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News+Reddit", "YouTube"])
        drag(m, "Hacker News+Reddit", "Docs", "above", "first-row-up")
        drawn(m, ["Hacker News+Reddit", "Docs", "Calendar", "line", "new", "YouTube"])
        state(m, {"Hacker News": (True, "", True), "Reddit": (True, "", True), "YouTube": (False, "", False)})

        step("With only the split below the line, and then with nothing below it")
        m.js(f"Arcla.setPinned({TAB % 'YouTube'}, true); Arcla.setPinned({TAB % 'Reddit'}, false)")
        drawn(m, ["Docs", "Calendar", "YouTube", "line", "new", "Hacker News+Reddit"], "only-below")
        m.js(f"Arcla.setPinned({TAB % 'Hacker News'}, true)")
        drawn(m, ["Docs", "Calendar", "YouTube", "Hacker News+Reddit", "line", "new"], "only-above")
        m.js(f"Arcla.setPinned({TAB % 'YouTube'}, false); Arcla.setPinned({TAB % 'Hacker News'}, false)")
        drawn(m, ["Docs", "Calendar", "line", "new", "Hacker News+Reddit", "YouTube"])

        step("Into a folder and out of it, as one row")
        m.js("Arcla.newEmptyFolder('Work', { edit: false })")
        drawn(m, ["Work/", "Docs", "Calendar", "line", "new", "Hacker News+Reddit", "YouTube"])
        drag(m, "Hacker News+Reddit", "Work/", "onto", "into-folder")
        drawn(m, ["Work/", "Hacker News+Reddit", "Docs", "Calendar", "line", "new", "YouTube"], "in-folder")
        state(m, {"Hacker News": (False, "Work", True), "Reddit": (False, "Work", True)})
        check(m.js("return gBrowser.tabs.filter(t => Arcla.isHolder(t)).length") == 0, "the folder kept its holder with a split in it")
        indent = m.js("""
          const s = document.querySelector("tab-split-view-wrapper").getBoundingClientRect();
          const l = document.querySelector("tab-group .tab-group-label-container").getBoundingClientRect();
          return [Math.round(s.left - l.left), Math.round(s.right - l.right), Math.round(s.height)];
        """)
        check(indent == [16, 0, 34], f"a split in a folder is {indent} (from the folder's left, its right, height), expected [16, 0, 34]")
        command(m, "Reddit", "arcla-ctx-unfolder")
        drawn(m, ["Work/", "Hacker News+Reddit", "Docs", "Calendar", "line", "new", "YouTube"])
        got = m.js(STATE)
        check(got["Reddit"][1:3] == ["", True] and got["Hacker News"][1:3] == ["", True], f"Remove from Folder: {got}")
        state(m, {"Hacker News": (True, "", True), "Reddit": (True, "", True)})
        check(m.js("return gBrowser.tabs.filter(t => Arcla.isHolder(t)).length") == 1, "the emptied folder has no holder")

        step("A split that is the last row of a folder stays in the folder when separated")
        drag(m, "Hacker News+Reddit", "Work/", "onto", "into-folder-again")
        separate(m, "Reddit")
        drawn(m, ["Work/", "Hacker News", "Reddit", "Docs", "Calendar", "line", "new", "YouTube"], "separated-in-folder")
        state(m, {"Hacker News": (False, "Work", False), "Reddit": (False, "Work", False)})

        step("In a folder, from a folder's tab with a tab outside: the split is in the folder")
        alt_click(m, "Hacker News", "YouTube")
        drawn(m, ["Work/", "Hacker News+YouTube", "Reddit", "Docs", "Calendar", "line", "new"])
        state(m, {"Hacker News": (False, "Work", True), "YouTube": (False, "Work", True), "Reddit": (False, "Work", False)})

        step("Close one half: the other stays in the same place as an ordinary tab")
        m.js(f"gBrowser.removeTab({TAB % 'YouTube'}, {{ animate: false }})")
        drawn(m, ["Work/", "Hacker News", "Reddit", "Docs", "Calendar", "line", "new"])
        state(m, {"Hacker News": (False, "Work", False)})
        alt_click(m, "Docs", "Calendar")
        m.js(f"gBrowser.removeTab({TAB % 'Docs'}, {{ animate: false }})")
        drawn(m, ["Work/", "Hacker News", "Reddit", "Calendar", "line", "new"])
        state(m, {"Calendar": (True, "", False)})

        step("Hold a tab over the middle of another: lit, then the split as it will be; a drop makes it")
        for title in ("India", "Juliet", "Kilo"):
            open_page(m, title)
        m.js(f"Arcla.setPinned({TAB % 'Kilo'}, true)")
        base = ["Work/", "Hacker News", "Reddit", "Calendar", "Kilo", "line", "new", "India", "Juliet"]
        drawn(m, base)

        def held(m):
            return m.js("""
              const s = Arcla._split, box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
              const at = k => gBrowser.tabs.filter(t => t.hasAttribute(k)).map(t => t.label + ":" + t.getAttribute(k));
              const drop = document.getElementById("arcla-split-drop");
              return { target: at("arcla-split-target"), drag: at("arcla-split-drag"),
                       preview: drop && !drop.hidden ? [box(drop), [...drop.querySelectorAll(".name")].map(n => n.textContent)] : null };
            """)

        def clean(m):
            h = held(m)
            check(h == {"target": [], "drag": [], "preview": None}, f"left over from the split drag: {h}")
            marks = m.js(DRAG_MARKS)
            check(marks["clean"], f"left over after the drag: {marks['left']}")

        def hold(m, name, target, then, tag):
            """Drag a tab to the middle of another one's row, as far as Arcla lets that row stay there."""
            x, y, _ = m.js(POINT, name)
            tx, ty, _ = m.js(POINT, target)
            with Drag(m, x - 60, y) as d:
                # To the edge of the row on the near side, then straight to its middle.
                d.to(d.x, ty + (-20 if y < ty else 20), steps=6)
                d.to(d.x, ty, steps=3, pause=0.02)
                then(d, ty)
                shot(m, tag)
            time.sleep(0.8)
            clean(m)

        def ready_and_drop(dragged, target):
            def then(d, ty):
                time.sleep(0.6)
                h = held(m)
                check(h["target"] == [target + ":ready"] and h["drag"] == [dragged + ":ready"], f"held over {target}: {h}")
                if check(h["preview"], "the split is not shown before the drop"):
                    (_, top, _, bottom), names = h["preview"]
                    check(names == [target, dragged] and top <= ty <= bottom and bottom - top == 32, f"the split shown is {h['preview']}, pointer at {ty}")
                shot(m, "ready")
                then.preview = h["preview"]
                d.drop()
            return then

        # Lit first: both names can be read.
        def lit(d, ty):
            h = None
            for _ in range(12):
                h = held(m)
                if h["target"]:
                    break
                time.sleep(0.02)
            check(h["target"] in (["India:lit"], ["India:ready"]), f"held over India: {h}")
        m.js("Arcla.SPLIT_READY_MS = 1e6")

        def lit_only(d, ty):
            lit(d, ty)
            boxes = m.js(f"""
              const name = t => {{ const r = document.createRange(); r.selectNodeContents(t.querySelector(".tab-label")); const b = r.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }};
              return [name({TAB % 'India'}), {TAB % 'Juliet'}.querySelector(".tab-background").getBoundingClientRect().toJSON()];
            """)
            (l, t, r, b), chip = boxes
            check(chip["left"] >= r, f"the dragged tab covers the other's name: {boxes}")
            check(abs((chip["top"] + chip["bottom"]) / 2 - d.y) <= 14, f"the dragged tab is not at the pointer ({d.y}): {boxes}")
            check(chip["width"] < 150, f"the dragged tab is not small: {boxes}")
            shot(m, "lit")
            d.drop()
        hold(m, "Juliet", "India", lit_only, "lit-dropped")
        check(m.js("return !document.querySelector('tab-split-view-wrapper')"), "a drop before it was ready made a split")
        drawn(m, base)
        m.js("Arcla.SPLIT_READY_MS = 300")

        then = ready_and_drop("Juliet", "India")
        hold(m, "Juliet", "India", then, "dropped")
        drawn(m, base[:7] + ["India+Juliet"], "made-unpinned")
        state(m, {"India": (False, "", True), "Juliet": (False, "", True)})
        check(m.js("return gBrowser.selectedTab.label") == "Juliet", "the dragged tab is not selected")
        real = m.js("return (r => [r.left, r.top + 1, r.right, r.bottom - 1].map(Math.round))(document.querySelector('tab-split-view-wrapper').getBoundingClientRect())")
        check(then.preview and then.preview[0] == real, f"the split was shown at {then.preview and then.preview[0]} and is at {real}")

        step("A pinned tab held over an unpinned one: both unpinned. An unpinned one over a pinned one: both pinned")
        separate(m, "India")
        drawn(m, base)
        hold(m, "Kilo", "India", ready_and_drop("Kilo", "India"), "pinned-onto-unpinned")
        drawn(m, ["Work/", "Hacker News", "Reddit", "Calendar", "line", "new", "India+Kilo", "Juliet"])
        state(m, {"India": (False, "", True), "Kilo": (False, "", True)})
        separate(m, "India")
        hold(m, "Juliet", "Calendar", ready_and_drop("Juliet", "Calendar"), "unpinned-onto-pinned")
        drawn(m, ["Work/", "Hacker News", "Reddit", "Calendar+Juliet", "line", "new", "India", "Kilo"], "made-pinned")
        state(m, {"Calendar": (True, "", True), "Juliet": (True, "", True)})

        step("Held over a tab in a folder: the split is in the folder")
        hold(m, "Kilo", "Reddit", ready_and_drop("Kilo", "Reddit"), "onto-folder-tab")
        drawn(m, ["Work/", "Hacker News", "Reddit+Kilo", "Calendar+Juliet", "line", "new", "India"], "made-in-folder")
        state(m, {"Reddit": (False, "Work", True), "Kilo": (False, "Work", True)})

        step("A folder's last tab taken out to make a split leaves the folder, empty")
        separate(m, "Kilo")
        m.js(f"for (const t of [{TAB % 'Kilo'}, {TAB % 'Hacker News'}]) gBrowser.ungroupTab(t)")
        m.js(f"for (const t of [{TAB % 'Kilo'}, {TAB % 'Hacker News'}]) Arcla.setPinned(t, false)")
        drawn(m, now := [x[0] for x in m.js(DRAWN)])
        check(now[:3] == ["Work/", "Reddit", "Calendar+Juliet"], f"only Reddit is in the folder: {now}")
        hold(m, "Reddit", "India", ready_and_drop("Reddit", "India"), "last-out")
        state(m, {"India": (False, "", True), "Reddit": (False, "", True)})
        check(m.js("return gBrowser.tabGroups.map(g => [g.label, g.tabs.every(t => Arcla.isHolder(t))])") == [["Work", True]], "the folder did not stay, empty")

        step("Moving away closes it, and a drop between two rows moves the tab, as ever")
        separate(m, "India")
        m.js(f"gBrowser.tabGroups[0].addTabs([{TAB % 'Reddit'}])")
        m.js(f"for (const t of gBrowser.tabs.filter(t => !t.pinned && !t.group && !t.splitview)) Arcla.setPinned(t, false)")
        time.sleep(0.6)
        loose = [x[0] for x in m.js(DRAWN)]
        loose = loose[loose.index("new") + 1:]
        check(len(loose) >= 3, f"three rows below the line: {loose}")
        a, b, c = loose[:3]

        def away(d, ty):
            time.sleep(0.6)
            check(held(m)["target"] == [b + ":ready"], f"held over {b}: {held(m)}")
            d.to(d.x, ty + 21, steps=2)
            time.sleep(0.3)
            check(held(m)["target"] == [b + ":ready"], f"4 px off {b}'s row: {held(m)}")
            # Off it, and no new one starts.
            m.js("Arcla.SPLIT_LIT_MS = Arcla.SPLIT_READY_MS = 1e6")
            d.to(d.x, ty + 26, steps=2)
            time.sleep(0.3)
            check(held(m) == {"target": [], "drag": [], "preview": None}, f"moved away from {b}: {held(m)}")
            d.drop()
            m.js("Arcla.SPLIT_LIT_MS = 100; Arcla.SPLIT_READY_MS = 300")
        hold(m, a, b, away, "away")
        got = [x[0] for x in m.js(DRAWN)]
        check(not any("+" in x and a in x for x in got), f"moving away still made a split: {got}")
        got = got[got.index("new") + 1:]
        check(sorted(got) == sorted(loose), f"rows below the line: {got}")

        step("A slow drag past a row does not make a split: the pointer has to be held still")
        drawn(m, start_rows := [x[0] for x in m.js(DRAWN)])
        below = start_rows[start_rows.index("new") + 1:]
        first, second = below[:2]
        x, y, _ = m.js(POINT, first)
        seen = []
        with Drag(m, x - 60, y) as d:
            m.js("Arcla._seen = []; Arcla._oldShow = Arcla.showSplitDrop; Arcla.showSplitDrop = s => { Arcla._seen.push(s); Arcla._oldShow.call(Arcla, s); };")
            for _ in range(8):
                m.js("""
                  const d = window._drag, y = d.y + 6;
                  const target = document.elementFromPoint(d.x, y);
                  window.windowUtils.dispatchDOMEventViaPresShellForTesting(target, new DragEvent("dragover", { bubbles: true, cancelable: true, view: window,
                    clientX: d.x, clientY: y, screenX: window.mozInnerScreenX + d.x, screenY: window.mozInnerScreenY + y, dataTransfer: d.session.dataTransfer }));
                  d.y = y;
                """)
                d.y += 6
                time.sleep(0.1)
            # Let go on the move: stopping over a row first would mean a split.
            d.drop()
            seen = m.js("Arcla.showSplitDrop = Arcla._oldShow; return Arcla._seen")
        time.sleep(0.8)
        check("ready" not in seen, f"a slow drag showed {seen}")
        got = [x[0] for x in m.js(DRAWN)]
        got = got[got.index("new") + 1:]
        check(got[:2] == [second, first], f"after a slow drag past {second!r}: {got}, before: {below}")
        clean(m)

        step("As a hand drags: easy to hit, never a jump, and reordering makes no splits (looked at frame by frame)")
        m.js("for (const t of gBrowser.tabs.filter(t => !t.pinned && !t.group && !t.splitview && !Arcla.isRowPinned(t) && !t.selected)) gBrowser.removeTab(t, { animate: false })")
        for title in ("Tango", "Uniform", "Victor", "Whiskey"):
            open_page(m, title)
        m.js("for (const t of gBrowser.tabs.filter(t => !['Tango', 'Uniform', 'Victor', 'Whiskey'].includes(t.label) && !t.pinned && !t.group && !t.splitview && !Arcla.isRowPinned(t))) gBrowser.removeTab(t, { animate: false })")
        time.sleep(0.8)

        def hand(m, label, points, shake, seed):
            """One drag, let go of nowhere: [frames, when first ready, biggest jump]. A jump is how far the dragged
            row moves between two frames beyond what the pointer did, after the first tenth of a second."""
            x, y, _ = m.js(POINT, label)
            with Drag(m, x - 60, y) as d:
                path = [[0, d.x, d.y]] + points(d.x)
                frames = m.js_async(HAND, path, shake, label, seed)
                d.y = frames[-1][1]
            time.sleep(0.5)
            check(len(frames) > 20, f"only {len(frames)} frames")
            late = [f for f in frames if f[0] > 100 and f[3] != "ready"]
            jump = max((abs((b[2] - a[2]) - (b[1] - a[1])) for a, b in zip(late, late[1:]) if b[0] - a[0] < 60), default=0)
            ready = next((f[0] for f in frames if f[3] == "ready"), None)
            return frames, ready, jump

        m.js("Services.prefs.setBoolPref('browser.tabs.allowTabDetach', false)")  # these drags are not dropped
        uniform = m.js(POINT, "Uniform")[1]
        for shake, offs in ((0, (0, -12, 12)), (3, (0, -10, 10)), (5, (0, -6, 6)), (7, (0,))):
            for off in offs:
                for seed in (7, 99, 1234):
                    _, ready, jump = hand(m, "Whiskey", lambda x: [[400, x, uniform + off], [1800, x, uniform + off]], shake, seed)
                    print(f"   kept {off:+} px off the middle, shaking {shake} px: ready {ready and round(ready)} ms, biggest jump {jump:.1f} px", flush=True)
                    check(ready and ready < 1200, f"kept {off:+} px off the middle by a hand that shakes {shake} px: ready at {ready} ms")
                    # A shaking pointer is drawn a frame late at times: allow for how far it shakes.
                    check(jump <= 3 + 2 * shake, f"kept {off:+} px off, shaking {shake} px: the dragged row jumped {jump:.1f} px")
        # From above, sideways while it is there, and slightly off the row once it is ready.
        tango = m.js(POINT, "Victor")[1]
        _, ready, jump = hand(m, "Tango", lambda x: [[400, x, tango], [700, x + 40, tango + 2], [1000, x - 30, tango - 2], [1500, x, tango]], 2, 5)
        check(ready and ready < 1200 and jump <= 7, f"moved sideways over the row: ready {ready}, biggest jump {jump}")
        frames, ready, _ = hand(m, "Tango", lambda x: [[400, x, tango], [1200, x, tango], [1300, x, tango + 20], [1800, x, tango + 20]], 1, 5)
        check(ready and frames[-1][3] == "ready", f"4 px off the row once ready: {ready}, at the end {frames[-1][3]!r}")
        # The small one shrinks by degrees.
        frames, _, _ = hand(m, "Whiskey", lambda x: [[400, x, uniform], [1500, x, uniform]], 0, 5)
        widths = sorted({round(f[4]) for f in frames if f[3] == "lit"})
        check(len(widths) >= 4, f"the dragged row did not shrink gradually: left edges {widths}")
        # Past every row and back to where it began, at any speed.
        top, bottom = m.js(POINT, "Tango")[1], m.js(POINT, "Whiskey")[1]
        for ms in (300, 800, 1600, 3000):
            frames, ready, jump = hand(m, "Whiskey", lambda x: [[ms, x, top - 8], [ms + 60, x, top - 8]], 1, 5)
            print(f"   reordering up, {ms} ms: ready {ready}, biggest jump {jump:.1f} px", flush=True)
            check(ready is None, f"reordering up in {ms} ms showed a split at {ready} ms")
            check(not any(f[3] for f in frames), f"reordering up in {ms} ms lit a row or made the dragged one small")
            check(jump <= 5, f"reordering up in {ms} ms: the dragged row jumped {jump:.1f} px")
            frames, ready, jump = hand(m, "Tango", lambda x: [[ms, x, bottom + 8], [ms + 60, x, bottom + 8]], 1, 5)
            print(f"   reordering down, {ms} ms: ready {ready}, biggest jump {jump:.1f} px", flush=True)
            check(ready is None, f"reordering down in {ms} ms showed a split at {ready} ms")
            check(jump <= 5, f"reordering down in {ms} ms: the dragged row jumped {jump:.1f} px")
        m.js("Services.prefs.clearUserPref('browser.tabs.allowTabDetach')")
        clean(m)

        step("On the way over a row, the place beside it is open, and a drop there changes nothing more")
        for title in ("Quebec", "Romeo", "Sierra"):
            open_page(m, title)
        rows_now = [x[0] for x in m.js(DRAWN)]
        rows_now = rows_now[rows_now.index("new") + 1:]
        check(rows_now[-3:] == ["Quebec", "Romeo", "Sierra"], f"rows: {rows_now}")
        m.js("Arcla.SPLIT_LIT_MS = Arcla.SPLIT_READY_MS = 1e6")
        q = m.js(POINT, "Quebec")[1]
        # From below over Quebec's lower half, in steps of one row's third: Romeo has made way, Quebec has not.
        x, y, _ = m.js(POINT, "Sierra")
        for stop in (14, 4):
            x, y, _ = m.js(POINT, "Sierra")
            with Drag(m, x - 60, y) as d:
                while d.y - 12 > q + stop:
                    d.to(d.x, d.y - 12, steps=1)
                d.to(d.x, q + stop, steps=1)
                time.sleep(0.4)
                tops = {name: top for name, top, _ in m.js(DRAWN)}
                check(tops["Romeo"] - tops["Quebec"] == 68, f"pointer {stop} under Quebec's middle: {tops}")
                mid = m.js(POINT, "Sierra")[1]
                check(abs(mid - d.y) <= 8, f"the dragged row is drawn at {mid}, the pointer is at {d.y}")
                shot(m, f"beside-{stop}")
                d.drop()
            time.sleep(0.9)
            after_drop = {name: top for name, top, _ in m.js(DRAWN)}
            check([k for k in after_drop][-3:] == ["Quebec", "Sierra", "Romeo"], f"dropped beside Quebec: {after_drop}")
            check(after_drop["Romeo"] == tops["Romeo"] and after_drop["Quebec"] == tops["Quebec"], f"the drop moved rows: {tops} -> {after_drop}")
            clean(m)
            m.js(f"gBrowser.moveTabAfter({TAB % 'Sierra'}, {TAB % 'Romeo'})")
            time.sleep(0.6)
        # From above over Sierra's upper half.
        s_mid = m.js(POINT, "Sierra")[1]
        x, y, _ = m.js(POINT, "Quebec")
        with Drag(m, x - 60, y) as d:
            while d.y + 12 < s_mid - 4:
                d.to(d.x, d.y + 12, steps=1)
            d.to(d.x, s_mid - 4, steps=1)
            time.sleep(0.4)
            tops = {name: top for name, top, _ in m.js(DRAWN)}
            check(tops["Sierra"] - tops["Romeo"] == 68, f"pointer over Sierra's upper half: {tops}")
            d.drop()
        time.sleep(0.9)
        after_drop = {name: top for name, top, _ in m.js(DRAWN)}
        check([k for k in after_drop][-3:] == ["Romeo", "Quebec", "Sierra"], f"dropped beside Sierra: {after_drop}")
        clean(m)
        m.js("Arcla.SPLIT_LIT_MS = 100; Arcla.SPLIT_READY_MS = 300")
        for label in ("Quebec", "Romeo", "Sierra"):
            m.js(f"gBrowser.removeTab({TAB % label}, {{ animate: false }})")
        time.sleep(0.8)

        step("Where a row waits, the place shown is the place dropped: first row, line, folder, also while lit")
        m.js("for (const g of [...gBrowser.tabGroups]) gBrowser.removeTabGroup(g, { animate: false })")
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab('about:robots')")
        m.js("for (const t of gBrowser.tabs.filter(t => !t.selected)) gBrowser.removeTab(t, { animate: false })")
        time.sleep(1.0)
        names = ["P1", "P2", "U1", "U2", "F1", "F2", "F3"]
        for title in names:
            open_page(m, title)
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.linkedBrowser.currentURI.spec == 'about:robots'), { animate: false })")
        m.js("Arcla.newEmptyFolder('Box', { edit: false }); gBrowser.tabGroups[0].addTabs(['F1', 'F2', 'F3'].map(l => gBrowser.tabs.find(t => t.label == l)))")

        def reset(m, folder=True):
            m.js("""
              const [folder] = arguments;
              const tab = l => gBrowser.tabs.find(t => t.label == l);
              const group = gBrowser.tabGroups[0];
              for (const l of ["P1", "P2", "U1", "U2"]) if (tab(l).group) gBrowser.ungroupTab(tab(l));
              for (const l of ["F1", "F2", "F3"]) { if (tab(l).group != group) group.addTabs([tab(l)]); }
              for (const l of ["F1", "F2", "F3"]) gBrowser.moveTabAfter(tab(l), group.tabs.at(-1));
              for (const l of ["P1", "P2"]) Arcla.setPinned(tab(l), true);
              for (const l of ["U1", "U2"]) Arcla.setPinned(tab(l), false);
              Arcla._ordering = true;
              gBrowser.moveTabBefore(tab("P1"), tab("P2"));
              gBrowser.moveTabBefore(tab("U1"), tab("U2"));
              if (folder) gBrowser.moveTabBefore(group, tab("P1")); else gBrowser.moveTabAfter(group, tab("P2"));
              Arcla._ordering = false;
              Arcla.scheduleApply();
            """, folder)
            time.sleep(0.9)
        box = ["Box/", "F1", "F2", "F3"]

        def waits(m, dragged, over, off, want, pinned, folder="", first="folder", tag=""):
            """Drag a tab to `off` px from the middle of a row that waits; what is shown does not change on the drop."""
            reset(m, folder=first == "folder")
            drawn(m, (box if first == "folder" else []) + ["P1", "P2"] + ([] if first == "folder" else box) + ["line", "new", "U1", "U2"])
            x, y, _ = m.js(POINT, dragged)
            with Drag(m, x - 60, y) as d:
                down = m.js(POINT, over)[1] > y
                for _ in range(40):
                    goal = m.js(POINT, over)[1] + off
                    left = goal - d.y
                    if abs(left) < 1:
                        break
                    d.to(d.x, d.y + max(-9, min(9, left)), steps=1, pause=0.01)
                time.sleep(0.6)
                held_now = m.js("return Arcla.heldRow && [Arcla.heldRow.tab.label, Arcla.heldRow.down]")
                check(held_now == [over, down], f"{dragged} over {over}: the row that waits is {held_now}")
                shown = {name: top for name, top, _ in m.js(DRAWN) if name != dragged}
                shot(m, "waits-" + (tag or f"{dragged}-{over}"))
                d.drop()
            time.sleep(1.0)
            m.js("window.synthesizeMouseEvent('mousemove', window.innerWidth - 200, window.innerHeight - 200, {}, {})")
            got = m.js(DRAWN)
            check([g[0] for g in got] == want, f"{dragged} dropped over {over} ({off}): {[g[0] for g in got]}, expected {want}")
            moved = {name: (shown[name], top) for name, top, _ in got if name != dragged and abs(shown[name] - top) > 1}
            check(not moved, f"{dragged} dropped over {over} ({off}) moved (shown, after): {moved}")
            state(m, {dragged: (pinned, folder, False)})
            clean(m)

        for lit_ms in (1e6, 100):
            m.js("Arcla.SPLIT_LIT_MS = arguments[0]; Arcla.SPLIT_READY_MS = 1e6", lit_ms)
            tag = "lit" if lit_ms == 100 else ""
            for off in (-5, 5):
                # The first row of the list, from below: after it.
                waits(m, "U1", "P1", off, ["P1", "U1", "P2"] + box + ["line", "new", "U2"], True, first="rows", tag=tag and f"first-{off}-lit")
                # Rows of a folder, from above and from below.
                waits(m, "F1", "F2", off, ["Box/", "F1", "F2", "F3", "P1", "P2", "line", "new", "U1", "U2"], True, "Box")
                waits(m, "P1", "F2", off, ["Box/", "F1", "F2", "P1", "F3", "P2", "line", "new", "U1", "U2"], True, "Box", tag=tag and f"folder-{off}-lit")
                # The last pinned row from below the line, and the first unpinned one from above it.
                waits(m, "U1", "P2", off, box + ["P1", "P2", "U1", "line", "new", "U2"], True, tag=tag and f"up-{off}-lit")
                waits(m, "U2", "P2", off, box + ["P1", "P2", "U2", "line", "new", "U1"], True)
                waits(m, "P2", "U1", off, box + ["P1", "line", "new", "P2", "U1", "U2"], False, tag=tag and f"down-{off}-lit")
                waits(m, "P1", "U1", off, box + ["P2", "line", "new", "P1", "U1", "U2"], False)
        m.js("Arcla.SPLIT_LIT_MS = 100; Arcla.SPLIT_READY_MS = 300")

        step("Ctrl held, for a copy: no split is shown or made")
        reset(m)
        x, y, _ = m.js(POINT, "U2")
        with Drag(m, x - 60, y) as d:
            m.js("""
              window._copy = e => { e.dataTransfer.dropEffect = "copy"; window._effects = (window._effects || new Set()).add(e.dataTransfer.dropEffect); };
              // Before Arcla's own listener on the window.
              document.defaultView.windowRoot.addEventListener("dragover", window._copy, true);
              document.defaultView.windowRoot.addEventListener("drop", window._copy, true);
            """)
            for _ in range(3):
                d.to(d.x, m.js(POINT, "U1")[1], steps=2)
            time.sleep(0.8)
            h = held(m)
            row = m.js("return [Arcla.heldRow, [...(window._effects || [])]]")
            d.drop()
            m.js("for (const type of ['dragover', 'drop']) document.defaultView.windowRoot.removeEventListener(type, window._copy, true)")
        time.sleep(1.2)
        check(row == [None, ["copy"]], f"the row that waits, and the drop effect: {row}")
        check(h == {"target": [], "drag": [], "preview": None}, f"a copy held over U1 shows {h}")
        check(m.js("return !document.querySelector('tab-split-view-wrapper')"), "a copy made a split")
        copies = m.js("return gBrowser.tabs.filter(t => t.label == 'U2').length")
        print("   tabs called U2 after the copy:", copies, flush=True)
        check(copies == 2, f"the tab was not copied: {copies} tabs called U2")
        m.js("const t = gBrowser.tabs.filter(t => t.label == 'U2'); if (t.length > 1) gBrowser.removeTab(t.at(-1), { animate: false })")
        time.sleep(0.6)

        step("A row scrolled out of view is not a place to drop on")
        for i in range(28):
            m.js("gBrowser.addTrustedTab(arguments[0])", PAGE % (f"Many {i}", f"Many {i}"))
        time.sleep(1.5)
        m.js("gBrowser.tabs.at(-1).scrollIntoView({ block: 'end', behavior: 'instant' })")
        time.sleep(0.8)
        hidden = m.js("""
          const list = gBrowser.tabContainer.arrowScrollbox.scrollbox.getBoundingClientRect();
          const side = document.getElementById("sidebar-container").getBoundingClientRect();
          Arcla._dragTabs = [gBrowser.tabs.at(-1)];
          const rows = gBrowser.tabs.filter(t => t != gBrowser.tabs.at(-1) && Arcla.canSplit(t)).map(t => [t, t.getBoundingClientRect()]).filter(([, r]) => r.height);
          const above = rows.filter(([, r]) => r.bottom < list.top).map(([t, r]) => Arcla.splitRowAt(side.x + 100, r.top + r.height / 2)?.tab.label || null);
          const inView = rows.filter(([, r]) => r.top > list.top && r.bottom < list.bottom).map(([t, r]) => Arcla.splitRowAt(side.x + 100, r.top + r.height / 2)?.tab == t);
          Arcla._dragTabs = null;
          return [above, inView];
        """)
        check(hidden[0] and not any(hidden[0]), f"rows above the visible part: {hidden[0]}")
        check(hidden[1] and all(hidden[1]), f"rows in view: {hidden[1]}")
        m.js("for (const t of gBrowser.tabs.filter(t => /^Many/.test(t.label))) gBrowser.removeTab(t, { animate: false })")
        # Back to what the steps below start from.
        for title in ("India", "Calendar", "Reddit", "Kilo", "Juliet"):
            open_page(m, title)
        m.js("for (const g of [...gBrowser.tabGroups]) gBrowser.removeTabGroup(g, { animate: false })")
        m.js("for (const t of gBrowser.tabs.filter(t => /^[PUF][0-9]$/.test(t.label))) gBrowser.removeTab(t, { animate: false })")
        time.sleep(0.8)
        m.js(f"Arcla.setPinned({TAB % 'Calendar'}, true)")
        alt_click(m, "Calendar", "Juliet")
        m.js(f"Arcla.newEmptyFolder('Work', {{ edit: false }}); gBrowser.tabGroups[0].addTabs([{TAB % 'Reddit'}])")
        time.sleep(0.8)

        step("Not with a split, several tabs, or a GitHub folder's rows; and not when Firefox's split view is off")
        can = m.js(f"""
          const [a, b] = [{TAB % 'India'}, {TAB % 'Calendar'}];
          const at = (dragged, target) => {{
            Arcla._dragTabs = dragged;
            const r = target.getBoundingClientRect();
            const got = Arcla.splitRowAt(r.x + r.width / 2, r.y + r.height / 2);
            Arcla._dragTabs = null;
            return got?.tab == target;
          }};
          const other = gBrowser.tabs.find(t => t != a && Arcla.canSplit(t));
          const out = {{ plain: at([a], other), onSplit: at([a], b), ofSplit: at([b], a), several: at([a, gBrowser.selectedTab], other) }};
          other.setAttribute("arcla-gh", "x/y#1");
          out.github = at([a], other);
          out.ofGithub = at([other], a);
          other.removeAttribute("arcla-gh");
          Services.prefs.setBoolPref("browser.tabs.splitView.enabled", false);
          out.off = at([a], other);
          Services.prefs.clearUserPref("browser.tabs.splitView.enabled");
          return out;
        """)
        check(can == {"plain": True, "onSplit": False, "ofSplit": False, "several": False, "github": False, "ofGithub": False, "off": False}, f"which drags can make a split: {can}")
        for label in ("India", "Kilo", "Juliet"):
            m.js(f"if ({TAB % label}) gBrowser.removeTab({TAB % label}, {{ animate: false }})")
        time.sleep(0.8)

        step("Move to New Folder takes the whole split")
        for title in ("Alpha", "Bravo", "Charlie", "Delta"):
            open_page(m, title)
        alt_click(m, "Alpha", "Bravo")
        command(m, "Bravo", "arcla-ctx-folder")
        m.js("for (const p of document.querySelectorAll('panel')) { if (p.state == 'open') p.hidePopup(); }")
        state(m, {"Alpha": (False, "New Folder", True), "Bravo": (False, "New Folder", True)})
        m.js(f"gBrowser.ungroupSplitView({TAB % 'Alpha'}.splitview)")
        time.sleep(0.5)
        m.js("gBrowser.removeTabGroup(gBrowser.tabGroups.find(g => g.label == 'New Folder'))")
        m.js(f"Arcla.setPinned({TAB % 'Alpha'}, true)")
        drawn(m, m_want := [x[0] for x in m.js(DRAWN)])
        check(m_want.index("Alpha+Bravo") < m_want.index("line"), f"the pinned split is not above the line: {m_want}")

        step("Another space does not show the split; back in its own space it is where it was")
        m.js("Arcla.addSpace(); Arcla.editor.hidePopover()")
        drawn(m, ["line", "new"], "other-space")
        m.js("Arcla.switchSpace(Arcla.spaces[0].id)")
        drawn(m, m_want)

        step("Clear closes an unpinned split, both tabs, and leaves a pinned one")
        alt_click(m, "Charlie", "Delta")
        m.js("Arcla.clearTabs()")
        m.wait(f"return !{TAB % 'Charlie'} && !{TAB % 'Delta'}", what="the unpinned split closed")
        drawn(m, after := m_want[:m_want.index("new") + 1])

        step("Restart: the split comes back pinned, in its place")
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Calendar')")
        shot(m, "before-restart")
        time.sleep(1)
    finally:
        close(proc, m)

    proc, m = start()
    try:
        m.js_async("const done = arguments[0]; SessionStore.promiseAllWindowsRestored.then(() => setTimeout(done, 500));")
        m.wait("return gBrowser.tabs.some(t => t.splitview)", what="the split restored")
        drawn(m, after, "after-restart")
        state(m, {"Alpha": (True, "", True), "Bravo": (True, "", True), "Calendar": (True, "", False)})
    finally:
        close(proc, m, profile)
        shutil.rmtree(profile, ignore_errors=True)

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"split view test passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
