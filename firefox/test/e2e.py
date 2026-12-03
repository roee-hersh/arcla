#!/usr/bin/env python3
"""Use Arcla the way a person does: clicks, drags and the right-click menu, never a direct call.

  e2e.py BINARY [--inject] [--out DIR]

smoke.py checks that each feature exists by calling it. This checks that it can be reached and
feels right: every step is a click or a drag at a point on screen, and during every drag the
dragged row has to stay under the pointer and the other rows may only move by one row at a time.
The input is synthesized inside the browser (see drag.py), so the real mouse is not used and the
window does not have to be in front. A screenshot of every step is written to DIR (default
test/out), named e2e-NN-*.png.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402
from drag import Drag, START, SEND  # noqa: E402

ROW = 34  # height of a tab row

# What is drawn in the sidebar, top to bottom: [kind, label, top, height].
LAYOUT = """
  const out = [];
  const add = (kind, label, e) => { const r = e.getBoundingClientRect(); if (r.height > 0) out.push([kind, label, Math.round(r.y), Math.round(r.height)]); };
  for (const t of gBrowser.tabs) {
    if (!t.hidden) add(t.pinned ? "favorite" : t.group ? "in-folder" : Arcla.isRowPinned(t) ? "pinned" : "tab", t.label, t);
  }
  for (const g of gBrowser.tabGroups) add("folder", g.label, g.querySelector(".tab-group-label-container"));
  add("head", Arcla.activeSpace.name, Arcla.spaceHead);
  add("divider", "", Arcla.divider);
  add("newtab", "", document.getElementById("tabs-newtab-button"));
  return out.sort((a, b) => a[2] - b[2] || (a[0] > b[0] ? 1 : -1));
"""
CENTER = """
  const [kind, label] = arguments;
  const e = kind == "folder" ? gBrowser.tabGroups.find(g => g.label == label)?.querySelector(".tab-group-label-container")
          : kind == "sel" ? document.querySelector(label)
          : gBrowser.tabs.find(t => t.label == label && !t.hidden);
  if (!e) return null;
  // A row is grabbed by its title, where people grab it (a favorite tile has only its icon).
  if (arguments[2] && !e.pinned) {
    const range = document.createRange();
    range.selectNodeContents(e.querySelector(".tab-label, .tab-group-label"));
    const t = range.getBoundingClientRect();
    return [t.x + Math.min(t.width / 2, 40), t.y + t.height / 2];
  }
  const r = e.getBoundingClientRect();
  return r.height > 0 ? [r.x + r.width / 2, r.y + r.height / 2] : null;
"""
CLICK = """
  const [x, y, button] = arguments;
  const target = document.elementFromPoint(x, y);
  for (const type of button == 2 ? ["mousedown", "mouseup", "contextmenu"] : ["mousemove", "mousedown", "mouseup"]) {
    window.synthesizeMouseEvent(type, x, y, { button, clickCount: 1, buttons: type == "mousedown" ? (button == 2 ? 2 : 1) : 0 }, {});
  }
  return target?.id || target?.className || target?.localName;
"""
# While a tab is dragged over a folder: what shows that it will go in (see setFolderDrop in arcla.js).
CUE = """
  const [label, folder] = arguments;
  const tab = gBrowser.tabs.find(t => t.label == label && !t.hidden);
  const group = gBrowser.tabGroups.find(g => g.label == folder);
  const name = group.querySelector('.tab-group-label-container').getBoundingClientRect();
  const row = tab.getBoundingClientRect();
  const lit = getComputedStyle(group.querySelector('.tab-group-label-hover-highlight')).backgroundColor;
  return { lit: group.hasAttribute('arcla-drop-into') && lit != 'rgba(0, 0, 0, 0)',
           indent: parseFloat(getComputedStyle(tab.querySelector('.tab-content')).paddingInlineStart),
           under: Math.round(row.top - name.bottom) };
"""
# What a tab drag puts on screen (see setUpTabDrops and endTabDrag in arcla.js): "clean" once none
# of it is left. pinDrop and divider are [top, middle (of the line), height].
DRAG_MARKS = """
  const box = e => { const r = e.getBoundingClientRect(); return r; };
  const line = box(Arcla.divider.querySelector('.line'));
  const d = box(Arcla.divider), p = box(Arcla.pinDrop), n = box(document.getElementById('tabs-newtab-button'));
  const tabs = gBrowser.tabs;
  const left = {
    pinDrop: !Arcla.pinDrop.hidden, favDrop: !Arcla.favDrop.hidden,
    dragTabs: !!Arcla._dragTabs, midFrozen: Arcla._midFrozen != null,
    marked: tabs.filter(t => ['arcla-gap-next', 'arcla-into-folder', 'dragtarget'].some(a => t.hasAttribute(a))).map(t => t.label),
    moved: tabs.filter(t => t.style.translate || t.style.transform).map(t => t.label),
    notes: tabs.filter(t => t.currentIndex !== undefined).length,
    folders: gBrowser.tabGroups.filter(g => g.hasAttribute('arcla-drop-into')).length,
    overFav: document.getElementById('tabbrowser-tabs').hasAttribute('arcla-over-fav'),
    headMoved: !!Arcla.spaceHead.style.marginTop,
    moving: gNavToolbox.hasAttribute('movingtab'),
  };
  return {
    clean: !Object.values(left).some(v => Array.isArray(v) ? v.length : v), left,
    pinDrop: Arcla.pinDrop.hidden ? null : [Math.round(p.top), Math.round(p.top + p.height / 2)],
    divider: [Math.round(d.top), Math.round(line.top + line.height / 2), Math.round(d.height)],
    newtab: [Math.round(n.top)],
  };
"""
# Lets go of the button away from everything, as drag.py does.
CLICK_AWAY = "window.synthesizeMouseEvent('mouseup', window.innerWidth - 2, window.innerHeight - 2, { button: 0, clickCount: 1, buttons: 0 }, {});"
PAGE = "data:text/html,<title>%s</title><body style='font:16px system-ui;margin:60px'><h1>%s</h1>"
# Where everything in the sidebar is drawn, as {key: [x, y, width, height]}; the tile that shows
# the place a tab from the list will take among the favorites is "fav-place".
RECTS = """
  const out = {};
  const add = (key, e) => { const r = e?.getBoundingClientRect(); if (r?.height > 0 && r.width > 0) out[key] = [r.x, r.y, r.width, r.height].map(v => Math.round(v * 10) / 10); };
  for (const t of gBrowser.tabs) if (!t.hidden) add((t.pinned ? "favorite " : "row ") + t.label, t);
  for (const g of gBrowser.tabGroups) add("folder " + g.label, g.querySelector(".tab-group-label-container"));
  add("head", Arcla.spaceHead);
  add("divider", Arcla.divider);
  add("newtab", document.getElementById("tabs-newtab-button"));
  if (Arcla.favDrop.hasAttribute("over") && !Arcla.favTile.hidden) add("fav-place", Arcla.favTile);
  return out;
"""


def overlapping(rects):
    """Pairs of [label, x, y, w, h] that cover each other by more than a pixel each way."""
    out = []
    for i, (a, ax, ay, aw, ah) in enumerate(rects):
        for b, bx, by, bw, bh in rects[i + 1:]:
            if min(ax + aw, bx + bw) - max(ax, bx) > 1 and min(ay + ah, by + bh) - max(ay, by) > 1:
                out.append((a, b))
    return out


class Session:
    def __init__(self, m, out):
        self.m, self.out, self.n, self.problems = m, out, 0, []

    def step(self, name):
        self.n += 1
        self.name = name
        print(f"step {self.n}. {name}", flush=True)

    def shot(self, tag):
        self.m.screenshot(os.path.join(self.out, f"e2e-{self.n:02d}-{tag}.png"))

    def problem(self, text):
        print("   PROBLEM:", text, flush=True)
        self.problems.append(f"step {self.n} ({self.name}): {text}")

    def check(self, ok, text):
        if not ok:
            self.problem(text)
        return ok

    def layout(self):
        return self.m.js(LAYOUT)

    def kinds(self):
        """{label: kind} for the rows on screen."""
        return {label: kind for kind, label, *_ in self.layout() if kind not in ("head", "divider", "newtab")}

    def order(self, *kinds):
        return [label for kind, label, *_ in self.layout() if kind in kinds]

    def center(self, kind, label):
        p = self.m.js(CENTER, kind, label)
        assert p, f"nothing on screen for {kind} {label!r}"
        return p

    def click(self, kind, label, button=0, dx=0, dy=0):
        x, y = self.center(kind, label)
        hit = self.m.js(CLICK, x + dx, y + dy, button)
        time.sleep(0.5)
        return hit

    def open(self, title):
        """New Tab row, type an address, Enter: the way a tab is opened by hand."""
        self.click("sel", "#tabs-newtab-button")
        self.m.js("""
          gURLBar.focus();
          gURLBar.value = arguments[0];
          gURLBar.handleCommand();
        """, PAGE % (title, title))
        self.m.wait("return gBrowser.selectedTab.label == arguments[0]", title, what=f"page {title}")

    def drag(self, kind, label, target, tag, during=None, landed=True):
        """Drag a row or tile to a target: ("above"|"below", kind, label), ("zone", "#id"),
        ("zone", "#id", fx, fy) (that point of the zone, as fractions of its size), ("onto", kind,
        label), ("tile", "favorite", label) (the middle of that favorite tile, as it is drawn once
        the drag has started) or ("point", script returning [x, y], measured again as rows move).

        Goes in small steps and watches the whole way: the dragged item stays under the pointer,
        nothing is drawn over anything else (rows, favorite tiles and the place a tab will take among
        them), and the drag image Firefox was handed is empty. during() runs just before the drop.
        With `landed`, everything has to be where it was drawn just before the drop once the drop is
        done. Returns after the drop."""
        x, y = self.m.js(CENTER, kind, label, True)
        before = {(k, l): top for k, l, top, _ in self.layout()}
        with Drag(self.m, x, y) as d:
            time.sleep(0.2)
            if target[0] == "zone":
                goal = self.m.js(CENTER, "sel", target[1])
                if not self.check(goal, f"no drop zone {target[1]} appeared while dragging {label!r}"):
                    return
                if len(target) > 2:
                    goal = self.m.js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.x + r.width * arguments[1], r.y + r.height * arguments[2]];", *target[1:])
            elif target[0] == "point":
                goal = self.m.js(target[1])
            else:
                tx, ty = self.center(target[1], target[2])
                goal = [tx, ty + {"above": -ROW * 0.45, "below": ROW * 0.45, "onto": 0, "tile": 0}[target[0]]]
            free = target[0] == "tile"  # the pointer goes across as well as up or down
            x0, y0 = d.x, d.y
            steps = max(2, round(max(abs(goal[1] - y0), abs(goal[0] - x0) if free else 0) / 12))
            last = dict(before)
            for i in range(1, steps + 1):
                d.to(x0 + (goal[0] - x0) * i / steps if free else d.x, y0 + (goal[1] - y0) * i / steps, steps=1, pause=0.02)
                time.sleep(0.12)
                rects = self.m.js(RECTS)
                tiles = [[k, *r] for k, r in rects.items() if (k.startswith("favorite ") and k != "favorite " + label) or k == "fav-place"]
                for a, b in overlapping(tiles):
                    self.problem(f"dragging {label!r}: {a!r} and {b!r} are drawn over each other")
                    self.shot(tag + "-tiles-overlap")
                    break
                now = self.m.js(LAYOUT)
                # Over a full row of favorites the list moves down on purpose, to make room for one more row.
                grown = self.m.js("return !!Arcla._favGrow")
                if grown != getattr(self, "_grown", False):
                    self._grown = grown
                    last = {(k, l): top for k, l, top, _ in now}
                for k, l, top, height in now:
                    if l == label and k != "head":
                        # The dragged row is where the pointer is (Firefox keeps it inside the list, so
                        # allow for the ends), not somewhere else on screen. Over the favorites it is
                        # not drawn: its tile is, in the place it would take.
                        if abs(top + height / 2 - d.y) > ROW * 1.6 and target[0] != "zone" and not grown:
                            self.problem(f"dragging {label!r}: pointer at y={round(d.y)} but the row is drawn at y={top}")
                            self.shot(tag + "-jump")
                            break
                    elif (k, l) in last and abs(top - last[(k, l)]) > ROW + 4 and k in ("divider", "newtab", "head"):
                        self.problem(f"dragging {label!r}: the {k} jumped from y={last[(k, l)]} to y={top}")
                last = {(k, l): top for k, l, top, _ in now}
                # Two rows drawn on top of each other (the dragged one aside) read as a glitch.
                rows = sorted((top, l) for k, l, top, height in now if k in ("tab", "pinned", "in-folder") and l != label)
                for (a, la), (b, lb) in zip(rows, rows[1:]):
                    if b - a < ROW - 6:
                        self.problem(f"dragging {label!r}: {la!r} (y={a}) and {lb!r} (y={b}) are drawn over each other")
                        self.shot(tag + "-overlap")
                        if os.environ.get("ARCLA_E2E_DEBUG"):
                            print("   DOM", self.m.js("""return [...document.getElementById('tabbrowser-arrowscrollbox').children].map(e => e.localName == 'tab-group' ? '[' + e.label + ': ' + e.tabs.map(t => t.label) + ']' : (e.label || e.id) + (e.hidden ? '(hidden)' : '') + ':' + (e.elementIndex ?? ''))"""), self.m.js("return gBrowser.tabContainer.dragAndDropElements.map(e => (e.label || e.localName) + ':' + e.elementIndex)"))
                            print("   ", round(d.y), self.m.js("""return gBrowser.tabs.filter(t => !t.hidden && !t.pinned).map(t => [t.label, Math.round(t.getBoundingClientRect().y), t.style.top, t.style.transform, getComputedStyle(t).marginTop, getComputedStyle(t).position, [...t.attributes].map(a => a.name).filter(n => /gap|drag/.test(n)).join()])"""))
                        break
                if i == steps // 2:
                    self.shot(tag + "-mid")
            if target[0] in ("onto", "point"):
                # Rows part for the dragged one: follow the target to where it is drawn now.
                for _ in range(3):
                    tx, ty = self.center(target[1], target[2]) if target[0] == "onto" else self.m.js(target[1])
                    d.to(d.x if target[0] == "point" else tx, ty, steps=2)
            elif target[0] not in ("zone", "tile"):
                d.to(d.x, goal[1], steps=2)
            else:
                d.to(goal[0], goal[1], steps=3)
            time.sleep(0.5 if target[0] != "onto" else 1.2)
            self.shot(tag + "-drop")
            shown = self.m.js(RECTS)
            images = self.m.js("return Arcla._dragImages || []")
            given = {how for _, _, how in images}
            print("   drag image calls:", images, flush=True)
            self.check(images and given <= {"empty", "ignored"},
                       f"dragging {label!r}: Firefox's drag image was not replaced by an empty one: {images}")
            if during:
                during(d)
            d.drop()
        for p in self.m.js("return [...document.querySelectorAll('panel')].filter(p => p.state == 'open').map(p => { p.hidePopup(); return p.id; })"):
            print("   closed panel", p)
        time.sleep(0.4)
        self.shot(tag + "-after")
        if landed:
            self.compare(label, shown, self.m.js(RECTS))

    def compare(self, label, shown, after):
        """Everything is where it was drawn just before the drop: the dragged tab in the place that
        was open for it (as a favorite, the tile that showed it), the rest where they had moved to."""
        moved = []
        for key, r in after.items():
            name = key.split(" ", 1)[-1]
            if name == label and key != "head":
                if key.startswith("favorite ") and "fav-place" in shown:
                    want = shown["fav-place"]
                elif key in shown and key.startswith("favorite "):
                    want = None  # it slides from under the pointer into the place left open for it
                else:
                    continue
            else:
                want = shown.get(key)
            if want and max(abs(a - b) for a, b in zip(r, want)) > 1:
                moved.append(f"{key} {want} -> {r}")
        if label in [k.split(" ", 1)[-1] for k in after if k.startswith("favorite ")] and "fav-place" not in shown:
            # A favorite moved within the grid lands in the one place no other tile took.
            others = [r for k, r in shown.items() if k.startswith("favorite ") and k != "favorite " + label]
            mine = after.get("favorite " + label)
            if mine and any(abs(mine[0] - o[0]) < 2 and abs(mine[1] - o[1]) < 2 for o in others):
                moved.append(f"favorite {label} landed on a place another tile was shown in: {mine}")
        self.check(not moved, f"dropping {label!r} moved things from where they were shown: {moved}")

    def favorites(self):
        return self.m.js("return gBrowser.tabs.filter(t => t.pinned && !t.hidden).map(t => t.label)")

    def move_favorite(self, label, onto, tag):
        """Drag a favorite tile onto another one's place: it takes that place, the others close up."""
        favs = self.favorites()
        rest = [f for f in favs if f != label]
        at = favs.index(onto)
        self.drag("favorite", label, ("tile", "favorite", onto), tag)
        want = rest[:at] + [label] + rest[at:]
        self.check(self.favorites() == want, f"after dragging {label} onto {onto}'s place the favorites are {self.favorites()}, expected {want}")

    def menu(self, kind, label, item):
        """Right-click a row and choose an entry by its label."""
        self.click(kind, label, button=2)
        self.m.wait("return document.getElementById('tabContextMenu').state == 'open'", what="tab menu")
        labels = self.m.js("""
          const menu = document.getElementById('tabContextMenu');
          return [...menu.children].filter(i => i.localName == 'menuitem' && i.getBoundingClientRect().height > 0).map(i => i.label);
        """)
        self.shot("menu-" + item.lower().replace(" ", "-"))
        if not self.check(item in labels, f"right-click on {label!r}: no {item!r} in the menu, only {labels[:6]}"):
            self.m.js("document.getElementById('tabContextMenu').hidePopup()")
            return labels
        self.m.js("""
          const menu = document.getElementById('tabContextMenu');
          const item = [...menu.children].find(i => i.label == arguments[0]);
          menu.activateItem(item);
        """, item)
        time.sleep(0.6)
        for p in self.m.js("return [...document.querySelectorAll('panel')].filter(p => p.state == 'open').map(p => { p.hidePopup(); return p.id; })"):
            print("   closed panel", p)
        return labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--width", type=int, default=1440, help="window width (the maintainer's is about 1457)")
    ap.add_argument("--sidebar", type=int, help="sidebar width, as if its edge had been dragged (the maintainer's is about 348)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, m, profile = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None, width=args.width)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        if args.sidebar:
            m.js("document.getElementById('sidebar-container').style.width = arguments[0] + 'px'", args.sidebar)
            time.sleep(0.3)
        sidebar = round(m.js("return document.getElementById('sidebar-container').getBoundingClientRect().width"))
        s = Session(m, args.out)
        # These drags stop at every step to look at everything on screen, long enough to mean "make a split
        # view" when that is over the middle of a row. split.py tests that, with the real times.
        m.js("Arcla.SPLIT_LIT_MS = Arcla.SPLIT_READY_MS = 1e6")

        s.step("Open six pages from the New Tab row")
        for title in ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]:
            s.open(title)
        tabs = s.order("tab")
        # As in Arc, each new tab is the first row under New Tab: the newest is on top.
        s.check(tabs[:6] == ["Foxtrot", "Echo", "Delta", "Charlie", "Bravo", "Alpha"], f"new tabs are not listed newest first: {tabs}")
        s.check("New Tab" not in tabs, f"an empty New Tab row was left behind: {tabs}")
        lay = s.layout()
        kinds = [k for k, *_ in lay]
        s.check(kinds.index("divider") < kinds.index("newtab") < kinds.index("tab"), f"divider, New Tab, tabs out of order: {lay}")
        s.shot("opened")

        s.step("Click a tab to select it")
        s.click("tab", "Charlie")
        s.check(m.js("return gBrowser.selectedTab.label") == "Charlie", "clicking Charlie did not select it")

        s.step("Drag a tab up two rows to reorder")
        tabs = s.order("tab")
        i = tabs.index("Bravo")
        s.check(i >= 2, f"Bravo has no two rows above it: {tabs}")
        s.drag("tab", "Bravo", ("above", "tab", tabs[i - 2]), "reorder-up")
        want = tabs[:i - 2] + ["Bravo"] + tabs[i - 2:i] + tabs[i + 1:]
        s.check(s.order("tab") == want, f"after dragging Bravo up two rows: {s.order('tab')}, expected {want}")

        s.step("Drag the first tab below the divider down one row")
        tabs = s.order("tab")
        s.drag("tab", tabs[0], ("below", "tab", tabs[1]), "reorder-first")
        s.check(s.order("tab") == [tabs[1], tabs[0]] + tabs[2:], f"after dragging {tabs[0]} down one: {s.order('tab')}")

        def marks():
            return m.js(DRAG_MARKS)

        s.step("Carry the second row up to the first place (nothing pinned): the divider, New Tab and the Pin slot stay")
        # They used to follow the first row down as it made way, and were drawn under the dragged row.
        tabs = s.order("tab")
        rest = {(k, l): top for k, l, top, _ in s.layout()}
        x, y = s.center("tab", tabs[1])
        with Drag(m, x, y) as d:
            time.sleep(0.2)
            _, goal = s.center("sel", "#tabs-newtab-button")
            d.to(d.x, goal, steps=10)
            time.sleep(0.5)
            now = marks()
            lay = {(k, l): top for k, l, top, _ in s.layout()}
            for key in (("divider", ""), ("newtab", "")):
                s.check(abs(lay.get(key, -99) - rest[key]) <= 1,
                        f"{key[0]} moved from {rest[key]} to {lay.get(key)} as {tabs[1]!r} was carried to the first place")
            s.check(now["pinDrop"] and abs(now["pinDrop"][1] - now["divider"][1]) <= 1, f"the Pin slot is not on the divider line: {now}")
            s.check(abs(lay[("tab", tabs[0])] - rest[("tab", tabs[1])]) <= 1,
                    f"{tabs[0]!r} did not move down a place for {tabs[1]!r}: {lay} (at rest {rest})")
            rects = m.js(RECTS)
            pin = m.js("const r = Arcla.pinDrop.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]")
            boxes = [["the dragged row", *rects["row " + tabs[1]]], ["New Tab", *rects["newtab"]], ["the Pin slot", *pin], [tabs[0], *rects["row " + tabs[0]]]]
            over = [pair for pair in overlapping(boxes) if "the dragged row" in pair]
            s.check(not over, f"drawn over each other: {over} ({boxes})")
            s.shot("carried-to-first")
            d.drop()
        s.check(s.order("tab") == [tabs[1], tabs[0]] + tabs[2:], f"after dropping {tabs[1]!r} in the first place: {s.order('tab')}")
        s.check(s.kinds().get(tabs[1]) == "tab", f"{tabs[1]} is {s.kinds().get(tabs[1])}, expected an ordinary tab")
        left = marks()
        s.check(left["clean"], f"the drag left this behind: {left}")
        s.check({(k, l): top for k, l, top, _ in s.layout() if k in ("divider", "newtab")} == {k: v for k, v in rest.items() if k[0] in ("divider", "newtab")},
                "the divider or New Tab is not where it was after the drop")

        s.step("Lift the first row (nothing pinned): the divider stays and the Pin slot is on it")
        rest = {(k, l): top for k, l, top, _ in s.layout()}
        first = s.order("tab")[0]
        x, y = s.center("tab", first)
        s.check(m.js(START, x, y), f"no drag started on {first!r}")
        m.js(SEND, "dragover", x + 4, y + 4)
        time.sleep(0.5)
        now = marks()
        s.check(now["pinDrop"] and now["divider"] and abs(now["pinDrop"][1] - now["divider"][1]) <= 1,
                f"the Pin slot is not on the divider line while {first!r} is dragged: {now}")
        lay = {(k, l): top for k, l, top, _ in s.layout()}
        for key in (("divider", ""), ("newtab", "")):
            s.check(abs(lay.get(key, -99) - rest[key]) <= 1, f"{key[0]} moved from {rest[key]} to {lay.get(key)} as {first!r} was lifted")
        s.shot("lifted-first")

        s.step("A drag that ends with no dragend (Firefox's stale-drag check, a closed tab) leaves nothing")
        # Firefox's own recovery from a stale drag ends the session this way, which skips dragend.
        m.js("window.windowUtils.dragSession.endDragSession(false, 0); delete window._drag;")
        m.js(CLICK_AWAY)
        time.sleep(1.6)  # Firefox's own check runs once a second
        left = marks()
        s.check(left["clean"], f"the drag left this behind: {left}")
        lay = {(k, l): top for k, l, top, _ in s.layout()}
        s.check(lay == rest, f"the sidebar did not go back to how it was: {lay} vs {rest}")
        s.check(left["newtab"][0] == left["divider"][0] + left["divider"][2], f"New Tab is not right under the divider: {left}")
        s.shot("no-dragend")

        s.step("A dragstart that never becomes a drag shows nothing and leaves nothing")
        m.js("""
          const tab = gBrowser.tabs.find(t => t.label == arguments[0]);
          tab.dispatchEvent(new DragEvent("dragstart", { bubbles: true, cancelable: true, dataTransfer: new DataTransfer() }));
        """, first)
        time.sleep(1.6)  # Firefox's own tab strip leaves its drag state on its next once-a-second check
        left = marks()
        s.check(left["clean"], f"a dragstart with no drag left this behind: {left}")
        s.check({(k, l): top for k, l, top, _ in s.layout()} == rest, "the sidebar moved after a dragstart with no drag")

        s.step("Drag a tab onto the Pin zone (nothing pinned yet)")
        def over_slot(_drag):
            # Over the slot the row is shown where a drop puts it: above the line, which with New Tab is a row lower.
            r = m.js(RECTS)
            row, line, new = r["row Delta"], r["divider"], r["newtab"]
            s.check(row[1] + row[3] <= line[1] + 1 and line[1] + line[3] <= new[1] + 1,
                    f"over the Pin slot: the dragged row {row}, the divider {line} and New Tab {new} are not one under the other")
            rows = [[k, *v] for k, v in r.items() if k.startswith("row ") or k == "newtab"]
            s.check(not overlapping(rows), f"over the Pin slot these are drawn over each other: {overlapping(rows)}")
        s.drag("tab", "Delta", ("zone", "#arcla-pin-drop"), "pin-zone", during=over_slot)
        s.check(s.kinds().get("Delta") == "pinned", f"Delta is {s.kinds().get('Delta')}, expected pinned")

        s.step("Drag a tab up among the pinned rows")
        s.drag("tab", "Bravo", ("above", "pinned", "Delta"), "pin-by-row")
        s.check(s.kinds().get("Bravo") == "pinned", f"Bravo is {s.kinds().get('Bravo')}, expected pinned")
        s.check(s.order("pinned") == ["Bravo", "Delta"], f"pinned rows are {s.order('pinned')}")

        s.step("Drag a pinned row below the divider to unpin it")
        first = s.order("tab")[0]
        s.drag("pinned", "Bravo", ("below", "tab", first), "unpin-by-row")
        s.check(s.kinds().get("Bravo") == "tab", f"Bravo is {s.kinds().get('Bravo')}, expected an ordinary tab")

        s.step("Drag a tab onto the Favorites zone (no favorites yet)")
        s.drag("tab", "Alpha", ("zone", "#arcla-fav-drop"), "fav-zone")
        s.check(s.kinds().get("Alpha") == "favorite", f"Alpha is {s.kinds().get('Alpha')}, expected favorite")

        s.step("Drag a second tab onto the Favorites zone, after the first tile")
        s.drag("tab", "Foxtrot", ("zone", "#arcla-fav-drop", 0.85, 0.5), "fav-zone-2")
        s.check(s.kinds().get("Foxtrot") == "favorite", f"Foxtrot is {s.kinds().get('Foxtrot')}, expected favorite")
        s.check(s.favorites() == ["Alpha", "Foxtrot"], f"favorites are {s.favorites()}, expected Foxtrot after Alpha")
        # Favorites fill their row, as in Arc: two are two halves of the sidebar's width, 8 apart.
        tiles = m.js("return gBrowser.tabs.filter(t => t.pinned && !t.hidden).map(t => { const r = t.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.width)]; })")
        half = round((sidebar - 16 - 8) / 2)
        s.check(tiles == [[8, half], [16 + half, half]], f"two favorites do not fill the row: {tiles}")

        s.step("Two favorites: drag the second onto the first's place")
        s.move_favorite("Foxtrot", "Alpha", "fav-swap-2")

        s.step("Three favorites: drag the first to the end")
        for title in ["Golf", "Hotel", "India"]:
            s.open(title)
        s.menu("tab", "Golf", "Add to Favorites")
        s.move_favorite("Foxtrot", "Golf", "fav-move-3")

        s.step("Four favorites: drag the last onto the second's place")
        s.menu("tab", "Hotel", "Add to Favorites")
        s.check(len(s.order("favorite")) == 4, f"favorites are {s.order('favorite')}")
        s.move_favorite("Hotel", s.favorites()[1], "fav-move-4")

        s.step("Drag a fifth tab onto the favorites, below them: a second row opens")
        s.drag("tab", "India", ("zone", "#arcla-fav-drop", 0.1, 0.9), "fav-fifth")
        lay = {l: (top, h) for k, l, top, h in s.layout() if k in ("favorite", "head")}
        s.check(s.kinds().get("India") == "favorite", f"India is {s.kinds().get('India')}, expected favorite")
        if "India" in lay:
            s.check(lay["India"][0] >= lay["Alpha"][0] + 44, f"the fifth favorite is not on a second row: {lay}")
            s.check(lay["Personal"][0] >= lay["India"][0] + lay["India"][1], f"the space name is drawn over the second row of favorites: {lay}")

        s.step("Five favorites: drag the first tile across rows to the end, and back")
        favs = s.favorites()
        s.move_favorite(favs[0], favs[-1], "fav-move-5")
        favs = s.favorites()
        s.move_favorite(favs[-1], favs[0], "fav-move-5-back")

        s.step("Drop a tab from the list among the favorites, onto the second tile's place")
        favs = s.favorites()
        s.drag("tab", "Bravo", ("tile", "favorite", favs[1]), "fav-among")
        s.check(s.favorites() == favs[:1] + ["Bravo"] + favs[1:], f"favorites are {s.favorites()}, expected Bravo second")

        s.step("Eight favorites: drag a tile from the second row to the first, and one down again")
        for title in ["Juliet", "Kilo"]:
            s.open(title)
            s.menu("tab", title, "Add to Favorites")
        favs = s.favorites()
        s.check(len(favs) == 8, f"favorites are {favs}")
        s.move_favorite(favs[6], favs[1], "fav-move-8-up")
        favs = s.favorites()
        s.move_favorite(favs[2], favs[5], "fav-move-8-down")
        s.shot("eight-favorites")

        s.step("Click a favorite tile")
        s.click("favorite", "Alpha")
        s.check(m.js("return gBrowser.selectedTab.label") == "Alpha", "clicking the Alpha tile did not select it")
        s.shot("favorite-selected")

        s.step("Right-click a favorite: Remove from Favorites")
        s.menu("favorite", "Foxtrot", "Remove from Favorites")
        s.check(s.kinds().get("Foxtrot") == "tab", f"Foxtrot is {s.kinds().get('Foxtrot')}, expected an ordinary tab")

        s.step("Right-click a tab: Pin, then Unpin")
        s.menu("tab", "Foxtrot", "Pin")
        s.check(s.kinds().get("Foxtrot") == "pinned", f"Foxtrot is {s.kinds().get('Foxtrot')}, expected pinned")
        s.menu("pinned", "Foxtrot", "Unpin")
        s.check(s.kinds().get("Foxtrot") == "tab", f"Foxtrot is {s.kinds().get('Foxtrot')}, expected an ordinary tab")

        s.step("Right-click a tab: Move to New Folder")
        s.menu("tab", "Charlie", "Move to New Folder")
        s.check(s.kinds().get("Charlie") == "in-folder", f"Charlie is {s.kinds().get('Charlie')}, expected in a folder")
        folders = s.order("folder")
        s.check(folders == ["New Folder"], f"folders are {folders}")
        s.shot("folder")

        s.step("Click the folder to close it, click again to open it")
        s.click("folder", "New Folder")
        s.check("Charlie" not in s.kinds(), "the closed folder still shows Charlie")
        s.shot("folder-closed")
        s.click("folder", "New Folder")
        s.check(s.kinds().get("Charlie") == "in-folder", "the reopened folder does not show Charlie")

        # While the folder still holds one row, as this step was written for: Firefox closes it while it
        # is lifted, and the divider moves up by the folder's rows.
        s.step("Lift the folder by its name and put it back where it was")
        # Firefox closes a folder while it is dragged and opens it again on the drop, so its rows come
        # back then: the before/after comparison does not apply.
        s.drag("folder", "New Folder", ("onto", "folder", "New Folder"), "folder-lift", landed=False)
        s.check(s.order("folder") == ["New Folder"] and s.kinds().get("Charlie") == "in-folder",
                f"after lifting the folder: folders {s.order('folder')}, Charlie is {s.kinds().get('Charlie')}")

        def cue(label, folder="New Folder"):
            def look(d):
                c = m.js(CUE, label, folder)
                s.check(c["lit"], f"dragging {label!r} over the folder: its name row is not lit ({c})")
                s.check(c["indent"] >= 30, f"dragging {label!r} over the folder: the row does not take the folder's indent ({c})")
                s.check(0 <= c["under"] <= 4, f"dragging {label!r} over the folder's name: the row is not drawn right under the name ({c})")
            return look

        # Tabs in the list to put in the folder (most of the earlier ones are favorites by now).
        for title in ["Lima", "Mike"]:
            s.open(title)

        s.step("Drag a tab onto the name of the new folder: it shows it will go in, and goes in first")
        s.drag("tab", "Echo", ("onto", "folder", "New Folder"), "onto-new-folder", during=cue("Echo"))
        s.check(s.kinds().get("Echo") == "in-folder", f"Echo is {s.kinds().get('Echo')}, expected in the folder")
        s.check(s.order("in-folder")[:2] == ["Echo", "Charlie"], f"the folder holds {s.order('in-folder')}, expected Echo first")

        s.step("Drag a tab into the folder")
        s.drag("tab", "Lima", ("below", "in-folder", "Charlie"), "into-folder")
        s.check(s.kinds().get("Lima") == "in-folder", f"Lima is {s.kinds().get('Lima')}, expected in the folder")
        s.check(s.order("in-folder") == ["Echo", "Charlie", "Lima"], f"the folder holds {s.order('in-folder')}, expected Lima last")

        s.step("Drag a tab out of the folder, below the divider")
        first = s.order("tab")[0]
        s.drag("in-folder", "Lima", ("below", "tab", first), "out-of-folder")
        s.check(s.kinds().get("Lima") == "tab", f"Lima is {s.kinds().get('Lima')}, expected an ordinary tab")

        s.step("Drag a tab onto a closed folder: it goes in, and the folder opens")
        s.click("folder", "New Folder")
        s.check("Charlie" not in s.kinds(), "the folder did not close")
        # landed=False: a closed folder opens when a tab is dropped on it (see dropIntoFolder), so its
        # rows appear and everything under it moves down; nothing can stay where it was drawn.
        s.drag("tab", "Lima", ("onto", "folder", "New Folder"), "onto-closed-folder", during=cue("Lima"), landed=False)
        s.check(s.kinds().get("Lima") == "in-folder", f"Lima is {s.kinds().get('Lima')}, expected in the folder")
        s.check(s.order("in-folder") == ["Lima", "Echo", "Charlie"], f"the folder holds {s.order('in-folder')}, expected Lima first and the folder open")

        s.step("Pin a tab by dropping it above a folder that is the only pinned item")
        s.menu("pinned", "Delta", "Unpin")
        s.check(s.kinds().get("Delta") == "tab" and not s.order("pinned"), f"the folder is not the only pinned item: {s.kinds()}")
        # Right under the space name, above the folder's name row (rows part to make the place).
        above_folder = """
          // Where the folder's name row is laid out: when the pointer leaves it upwards the folder
          // makes way (moves down a row), and a person keeps aiming at the same spot, not at it.
          const box = gBrowser.tabGroups.find(g => g.label == 'New Folder').querySelector('.tab-group-label-container');
          const name = box.getBoundingClientRect();
          const t = getComputedStyle(box).transform;
          const lift = new DOMMatrixReadOnly(t == 'none' ? undefined : t).m42;
          return [name.x + 60, name.top - lift - 6];
        """
        s.drag("tab", "Delta", ("point", above_folder), "pin-above-folder")
        time.sleep(0.5)
        lay = {(k, l): top for k, l, top, _ in s.layout()}
        s.check(s.kinds().get("Delta") == "pinned", f"Delta is {s.kinds().get('Delta')}, expected pinned above the folder")
        s.check(lay.get(("pinned", "Delta"), 9999) < lay.get(("folder", "New Folder"), 0),
                f"Delta is not drawn above the folder: {lay}")

        s.step("Close a tab with its close button")
        s.click("tab", "Foxtrot")
        x, y = s.center("sel", ".tabbrowser-tab[selected] .tab-close-button")
        m.js(CLICK, x, y, 0)
        time.sleep(0.6)
        s.check("Foxtrot" not in s.kinds(), "Foxtrot is still there after clicking its close button")

        s.step("With a folder above the divider and full rows of favorites, drag the first unpinned row onto them")
        # The first row below the divider holds the gap the divider and New Tab are drawn in, and a
        # full row of favorites means the place is the first of a new row, which opens under the pointer.
        while len(s.favorites()) % 4:
            s.menu("favorite", s.favorites()[-1], "Remove from Favorites")
        s.check(s.order("folder"), "no folder above the divider")
        first = s.order("tab")[0]
        s.click("tab", first)
        s.check(m.js("return gBrowser.selectedTab.label") == first and
                m.js("return gBrowser.tabs.find(t => t.label == arguments[0]).hasAttribute('arcla-gap')", first),
                f"{first} is not the selected first unpinned row")
        favs = s.favorites()
        s.drag("tab", first, ("zone", "#arcla-fav-drop", 0.1, 0.9), "fav-gap-row")
        s.check(s.favorites() == favs + [first], f"favorites are {s.favorites()}, expected {first} at the end, on a new row")

        s.step("Drop a tab on a page that takes it, level with the space name: the list stays as it was")
        loose = s.order("tab")[-1]
        before = [s.order("tab"), s.kinds()]
        x, y = s.center("tab", loose)
        px, py = m.js("const p = document.getElementById('tabbrowser-tabbox').getBoundingClientRect(); const h = document.getElementById('arcla-space-head').getBoundingClientRect(); return [p.x + p.width / 2, h.y + h.height / 2 + 2];")
        # Stands in for a page that accepts drops.
        m.js("""
          window._takeDrop = e => { if (!e.target.closest('#sidebar-container')) { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = 'move'; } };
          const box = document.getElementById('tabbrowser-tabbox');
          for (const type of ['dragover', 'drop']) box.addEventListener(type, window._takeDrop);
        """)
        with Drag(m, x, y) as d:
            d.to(px, py)
            taken = d.drop()
        m.js("""
          const box = document.getElementById('tabbrowser-tabbox');
          for (const type of ['dragover', 'drop']) box.removeEventListener(type, window._takeDrop);
        """)
        s.check(taken["accepted"], f"the page did not take the drop: {taken}")
        s.check([s.order("tab"), s.kinds()] == before, f"a drop on the page changed the list: {before} -> {[s.order('tab'), s.kinds()]}")

        s.step("Hide the sidebar with its button, and bring it back with the same button")
        s.click("sel", "#sidebar-button")
        m.wait("return document.documentElement.getAttribute('arcla-sidebar') == 'hidden'", what="sidebar hidden")
        s.shot("sidebar-hidden")
        button = m.js("const b = document.getElementById('sidebar-button').getBoundingClientRect(); return [b.x, b.y, b.width, b.height]")
        s.check(button[2] > 20 and button[3] > 20 and 0 <= button[0] < 100 and 0 <= button[1] < 40,
                f"with the sidebar hidden its button is not at the top left of the window: {button}")
        hit = m.js("const b = document.getElementById('sidebar-button').getBoundingClientRect(); return document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)?.closest('#sidebar-button') != null")
        s.check(hit, "something covers the sidebar button while the sidebar is hidden")
        floating = m.js("return ['PanelUI-button', 'unified-extensions-button'].filter(id => document.getElementById(id).getBoundingClientRect().width > 0)")
        s.check(not floating, f"buttons of the hidden sidebar are still drawn over the page: {floating}")
        s.click("sel", "#sidebar-button")
        m.wait("return document.documentElement.getAttribute('arcla-sidebar') == 'shown'", what="sidebar shown")
        s.check(m.js("return document.getElementById('sidebar-container').getBoundingClientRect().width") > 200, "the sidebar did not come back")

        s.step("Add a space with the + at the bottom, then go back with the dots")
        s.click("sel", "#arcla-add-space")
        m.js("for (const p of document.querySelectorAll('[popover]')) { try { p.hidePopover(); } catch (e) {} }")
        s.check(len(m.js("return Arcla.spaces")) == 2, "the + at the bottom did not add a space")
        s.check(not any(k == "tab" for k in s.kinds().values() if k) or all(l in ("New Tab",) for l, k in s.kinds().items() if k == "tab"),
                f"the new space shows the first space's tabs: {s.kinds()}")
        # A new space has logins of its own, and favorites go with the logins (docs/firefox-design.md, "Logins per
        # space"): the first space's favorites are not in it.
        s.check(s.kinds().get("Alpha") != "favorite", "the first space's favorites are shown in a new space with its own logins")
        lay = {k: top for k, _, top, _ in s.layout()}
        s.check("newtab" in lay and "divider" in lay and lay["head"] < lay["divider"] < lay["newtab"] < lay["head"] + 120,
                f"the empty space does not show the divider and New Tab under its name: {lay}")
        s.shot("second-space")
        s.click("sel", "#arcla-space-dots .arcla-space-dot:first-child")
        s.check(m.js("return Arcla.activeSpace.name") == "Personal", "clicking the first dot did not go back")
        s.check(s.kinds().get("Alpha") == "favorite", "the first space's favorites are not back in the first space")
        s.check(s.kinds().get("Delta") == "pinned", "the first space lost its pinned row")
        s.shot("final")

        errors = m.js("return window._arclaErrors || []")
        if errors:
            s.problem(f"script errors: {errors}")
    finally:
        close(proc, m, profile)

    if s.problems:
        print(f"\n{len(s.problems)} problem(s):")
        for p in s.problems:
            print(" -", p)
        sys.exit(1)
    print(f"e2e passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
