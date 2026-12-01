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
        alone = m.js("""
          const c = document.getElementById(gBrowser.selectedTab.linkedPanel).querySelector(".browserContainer");
          const s = getComputedStyle(c), r = c.getBoundingClientRect(), box = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
          return [s.outlineStyle == "solid", Math.abs(r.width - box.width) <= 1];
        """)
        check(alone == [False, True], f"a single page after a split: outlined, the full width: {alone}")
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
        drawn(m, after := [x for x in m_want if x not in ("Charlie", "Delta")])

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
