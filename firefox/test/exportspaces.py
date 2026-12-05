#!/usr/bin/env python3
"""Export Spaces and Import Spaces (issue #88; docs/firefox-design.md, "Spaces file").

  exportspaces.py BINARY [--inject] [--out DIR]

Computer A (one throwaway profile) gets three spaces with pinned rows, folders, splits, favourites and the three
kinds of logins (Firefox's own, a space's own, shared with another space), and exports them from the sidebar's
menu. Computer B (a second, empty profile) imports the file and must end up with the same spaces, in the same
order and with the same rows. A second import adds numbered copies beside them and changes nothing that was
there. Files that are not JSON, not an Arcla Spaces file, from a newer Arcla, or partly broken are refused (or
imported as far as they are sound) and leave Arcla as it was.

Firefox's own file dialog cannot be driven from here: the test answers it (Arcla.pickSpacesFile) with a path.
Pages come from a server on 127.0.0.1 started here; nothing goes to the internet.
"""
import argparse
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402
from github import shot_with_menus  # noqa: E402


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.strip("/") or "home"
        body = f"<!doctype html><title>{name}</title><h1>{name}</h1>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# A: Home (the starting space, renamed; Firefox's own logins), Work (its own logins, dark) and Reading (Work's
# logins). Home: a pinned row, a folder Mixed (open, purple) with a split and a row, and a tab below the line
# (not exported). Work: a pinned row, a folder Docs (closed, blue), a split, a row. Reading: a row. Favourites:
# inbox with Home's logins, chat with Work's.
SETUP = """
  const [base] = arguments;
  const sp = Services.scriptSecurityManager.getSystemPrincipal();
  const first = gBrowser.tabs.find(t => !t.pinned);  // the blank tab the window starts with
  const home = Arcla.spaces[0];
  Object.assign(home, { name: "Home", icon: "🏠", color: "rose" });
  const work = Arcla.newSpace("Work", "sky", Arcla.makeContainer("Work"));
  Object.assign(work, { icon: "💼", mode: "dark", archiveAfter: 24 });
  const reading = Arcla.newSpace("Reading", "mint", work.container);
  reading.own = null;
  Arcla.spaces.push(work, reading);
  Arcla.saveState();
  const open = (p, space, pinned = true) => {
    const t = gBrowser.addTab(base + p, { triggeringPrincipal: sp, skipAnimation: true, userContextId: space.container });
    Arcla.setSpace(t, space.id);
    if (pinned) Arcla.setPinned(t, true);
    return t;
  };
  const split = (a, b) => { gBrowser.addTabSplitView([a, b], { insertBefore: a }); return a; };
  const folder = (tabs, label, color, collapsed) => {
    const g = gBrowser.addTabGroup(Arcla.rowsOf(tabs), { label, color, insertBefore: Arcla.rowOf(tabs[0]) });
    g.collapsed = collapsed;
  };
  open("news", home);
  const l = open("left", home, false), r = open("right", home, false), notes = open("notes", home, false);
  split(l, r);
  folder([l, r, notes], "Mixed", "purple", false);
  open("today", home, false);
  open("plan", work);
  const spec = open("spec", work, false), road = open("road", work, false);
  folder([spec, road], "Docs", "blue", true);
  split(open("code", work), open("review", work));
  open("wiki", work);
  open("paper", reading);
  for (const [p, space] of [["inbox", home], ["chat", work]]) {
    gBrowser.pinTab(gBrowser.addTab(base + p, { triggeringPrincipal: sp, skipAnimation: true, userContextId: space.container }));
  }
  gBrowser.removeTab(first, { animate: false });
  Arcla.render();
  Arcla.applySpace();
"""

# Everything the import must bring over, by space in order: [name, icon, colour, Appearance, logins, archive
# hours], then each space's rows top to bottom ("^x" a pinned row, "Name(colour,open|closed)/[a+b,c]" a folder,
# "x" a tab below the line), then the favourites as [address, the space whose logins they have].
STATE = """
  const address = t => { try { const s = JSON.parse(SessionStore.getTabState(t)); return s.entries[s.index - 1].url; } catch (e) { return t.linkedBrowser.currentURI.spec; } };
  const name = t => address(t).replace(/^http:..[^/]+./, "");
  const logins = sp => !sp.container ? "firefox" : Arcla.spaces.find(s => s.container == sp.container) != sp
    ? "shares " + Arcla.spaces.find(s => s.container == sp.container).name : sp.own == sp.container ? "own" : "?";
  const spaces = Arcla.spaces.map(s => [s.name, s.icon, s.color, s.mode, logins(s), s.archiveAfter]);
  const rows = {};
  for (const s of Arcla.spaces) {
    const out = [];
    const mine = t => Arcla.spaceOf(t) == s.id && !Arcla.isHolder(t) && !t.pinned && !t.hasAttribute("arcla-placeholder");
    for (const e of document.getElementById("tabbrowser-arrowscrollbox").children) {
      if (e.localName == "tab-group") {
        const tabs = e.tabs.filter(mine);
        if (!tabs.length) continue;
        const inner = [...new Set(tabs.map(t => Arcla.rowOf(t)))].map(r => Arcla.tabsOf(r).map(name).join("+"));
        out.push(`${e.label}(${e.color},${e.collapsed ? "closed" : "open"})/[${inner.join(",")}]`);
        continue;
      }
      if (!Arcla.isRow(e)) continue;
      const tabs = Arcla.tabsOf(e).filter(mine);
      if (!tabs.length) continue;
      out.push((Arcla.isRowPinned(e) ? "^" : "") + tabs.map(name).join("+"));
    }
    rows[s.name] = out;
  }
  const favs = gBrowser.tabs.filter(t => t.pinned).map(t => [name(t), Arcla.spaces.find(s => s.container == (t.userContextId || 0))?.name || null]);
  return { spaces, rows, favs };
"""

SHEET = """
  const s = document.getElementById("arcla-arc");
  if (!s?.matches(":popover-open")) return null;
  return { title: s.querySelector("h2")?.textContent,
           items: [...s.querySelectorAll(".item")].map(p => [p.querySelector(".name").textContent, p.querySelector(".cnt").textContent]),
           steps: [...s.querySelectorAll(".st")].map(r => [r.className.replace("st ", ""), r.querySelector(".txt").textContent]),
           file: s.querySelector("p.file")?.textContent || "",
           text: s.textContent,
           buttons: [...s.querySelectorAll("button")].map(b => b.textContent) };
"""
CLICK = """
  const b = [...document.querySelectorAll("#arcla-arc button")].find(b => b.textContent == arguments[0]);
  if (!b) return false;
  b.click();
  return true;
"""
# Firefox's file dialog, answered by the test: the next pickSpacesFile gives this path.
ANSWER_DIALOG = """
  const [path] = arguments;
  Arcla.pickSpacesFile = save => { window._arclaPicked = save ? "save" : "open"; return Promise.resolve(path); };
"""
# The whole of what Arcla keeps: spaces, every tab with its space, row, folder and split, the containers.
SNAPSHOT = """
  // (By the address in the session: a tab of the space just shown may still be loading.)
  const address = t => { try { const s = JSON.parse(SessionStore.getTabState(t)); return s.entries[s.index - 1].url; } catch (e) { return t.linkedBrowser.currentURI.spec; } };
  return JSON.stringify({ spaces: Services.prefs.getStringPref("arcla.spaces", ""),
    tabs: gBrowser.tabs.map(t => [address(t), Arcla.spaceOf(t), t.pinned, t.group?.id || null, !!t.splitview, t.userContextId]),
    containers: ContextualIdentityService.getPublicIdentities().map(i => i.userContextId) });
"""

EXPECT = {
    "spaces": [["Home", "🏠", "rose", "auto", "firefox", 12], ["Work", "💼", "sky", "dark", "own", 24],
               ["Reading", "", "mint", "auto", "shares Work", 12]],
    "rows": {"Home": ["^news", "Mixed(purple,open)/[left+right,notes]", "today"],
             "Work": ["^plan", "Docs(blue,closed)/[spec,road]", "^code+review", "^wiki"],
             "Reading": ["^paper"]},
    "favs": [["inbox", "Home"], ["chat", "Work"]],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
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

    def same(got, want, what):
        return check(got == want, f"{what}:\n     got  {json.dumps(got, ensure_ascii=False)}\n     want {json.dumps(want, ensure_ascii=False)}")

    def shot(m, profile, tag, menus=False):
        time.sleep(0.5)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        path = os.path.join(args.out, f"exportspaces-{n['step']:02d}-{tag}.png")
        if not (menus and shot_with_menus(profile, path)):
            m.screenshot(path)

    def sheet(m, title, timeout=30):
        return m.wait("const s = (() => {" + SHEET + "})(); return s && s.title == arguments[0] && s", title,
                      timeout=timeout, what=f"sheet {title!r}")

    def click(m, text):
        check(m.js(CLICK, text), f"no button {text!r}")

    def start(profile):
        proc, m, _ = launch(args.binary, prefs=ARCLA_PREFS if args.inject else None, profile=profile)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
            time.sleep(0.5)
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def menu_command(m, profile, item_id, tag):
        """Open the sidebar's menu as a right-click would, picture it, and choose the item."""
        m.js("Arcla.sidebarMenu.openPopupAtScreen(window.screenX + 120, window.screenY + 500, true)")
        m.wait("return Arcla.sidebarMenu.state == 'open'", what="the sidebar menu")
        items = m.js("return [...Arcla.sidebarMenu.children].filter(i => i.localName == 'menuitem').map(i => i.id)")
        check(item_id in items, f"{item_id} not in the sidebar menu: {items}")
        if tag:
            shot(m, profile, tag, menus=True)
        m.js("Arcla.sidebarMenu.activateItem(document.getElementById(arguments[0]))", item_id)
        m.wait("return Arcla.sidebarMenu.state == 'closed'", what="the menu closed")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    work_dir = tempfile.mkdtemp(prefix="arcla-exportspaces-")
    export_path = os.path.join(work_dir, "Arcla Spaces.json")
    profile_a = tempfile.mkdtemp(prefix="arcla-export-a-")
    profile_b = tempfile.mkdtemp(prefix="arcla-export-b-")
    proc = m = None
    try:
        proc, m = start(profile_a)

        step("computer A: three spaces with pinned rows, folders, splits, favourites and three kinds of logins")
        m.js(SETUP, base)
        m.wait("return gBrowser.tabs.filter(t => !t.pinned).every(t => !t.hasAttribute('busy'))", what="pages loaded")
        time.sleep(1)
        same(m.js(STATE), EXPECT, "A as set up")

        step("Export Spaces… is in the sidebar's menu; its file dialog suggests a dated name")
        name = m.js("return Arcla.spacesFileModule().fileName(new Date(2026, 11, 5))")
        same(name, "Arcla Spaces 2026-12-05.json", "the suggested file name")
        m.js(ANSWER_DIALOG, export_path)
        menu_command(m, profile_a, "arcla-sidebar-export", "export-menu")
        check(m.js("return window._arclaPicked") == "save", "no save dialog was asked for")
        s = sheet(m, "Spaces exported")
        same(s["steps"], [["ok", "3 spaces, 11 pinned tabs, 2 folders, 2 split views, 2 favourites"]], "what the sheet says")
        same(s["file"], "Arcla Spaces.json", "the file named")
        shot(m, profile_a, "exported")
        click(m, "Close")

        step("the file: readable JSON, a version, the spaces in order, addresses and titles, nothing secret")
        with open(export_path, encoding="utf-8") as f:
            raw = f.read()
        data = json.loads(raw)
        same([data.get("format"), data.get("version")], ["arcla-spaces", 1], "format and version")
        same(sorted(data), ["app", "exported", "favorites", "format", "spaces", "version"], "top-level keys")
        same([[s["name"], s["icon"], s["color"], s["appearance"], s["logins"]] for s in data["spaces"]],
             [["Home", "🏠", "rose", "auto", "firefox"], ["Work", "💼", "sky", "dark", "own"],
              ["Reading", "", "mint", "auto", {"shareWith": 1}]], "spaces")
        u = lambda p: {"type": "tab", "url": base + p, "title": p}
        same(data["spaces"][1]["pinned"], [
            u("plan"),
            {"type": "folder", "name": "Docs", "color": "blue", "collapsed": True, "items": [u("spec"), u("road")]},
            {"type": "split", "tabs": [u("code"), u("review")]},
            u("wiki")], "Work's pinned rows")
        same(data["favorites"], [{"url": base + "inbox", "title": "inbox", "space": 0},
                                 {"url": base + "chat", "title": "chat", "space": 1}], "favourites")
        check(not re.search(r"cookie|password|token|history|today", raw, re.I), "the file has more than addresses and names")
        close(proc, m)
        proc = m = None

        step("computer B, a new profile: Import Spaces… shows what the file holds and asks first")
        proc, m = start(profile_b)
        before = m.js(SNAPSHOT)
        m.js(ANSWER_DIALOG, export_path)
        menu_command(m, profile_b, "arcla-sidebar-import", "import-menu")
        check(m.js("return window._arclaPicked") == "open", "no open dialog was asked for")
        s = sheet(m, "Import Spaces")
        same(s["items"], [["🏠 Home", "4 pinned · 1 folder · 1 split"], ["💼 Work", "6 pinned · 1 folder · 1 split"],
                          ["Reading", "1 pinned"], ["Favourites", "2"]], "what the file holds")
        check("start signed out" in s["text"], f"the sheet does not say own-logins spaces start signed out: {s['text']}")
        check("nothing here is replaced or deleted" in s["text"], "the sheet does not say nothing is replaced")
        same(s["buttons"], ["Cancel", "Import"], "buttons")
        same(m.js(SNAPSHOT), before, "Arcla before Import is clicked")
        shot(m, profile_b, "confirm")

        step("import: every space, row, folder, split and favourite in its place; the empty starting space gone")
        click(m, "Import")
        s = sheet(m, "Spaces imported", timeout=60)
        same(s["steps"], [["ok", "3 spaces, 11 pinned tabs, 2 folders, 2 split views, 2 favourites"]], "what came over")
        shot(m, profile_b, "imported")
        click(m, "Show my spaces")
        m.wait("return !document.getElementById('arcla-arc').matches(':popover-open')", what="the sheet closed")
        got = m.js(STATE)
        want = json.loads(json.dumps(EXPECT))
        want["rows"]["Home"].remove("today")  # tabs below the line are not exported
        same(got, want, "B after the import")
        c = m.js("return Arcla.spaces.map(s => s.container)")
        check(c[0] == 0 and c[1] > 0 and c[2] == c[1], f"containers {c}")
        lazy = m.js("return gBrowser.tabs.filter(t => Arcla.spaceOf(t) != Arcla.activeId || t.pinned).filter(t => t.linkedPanel && !Arcla.isHolder(t)).map(t => t.label)")
        same(lazy, [], "tabs loaded before being clicked")
        m.js("Arcla.switchSpace(Arcla.spaces[1].id)")
        time.sleep(1)
        shot(m, profile_b, "work")

        step("a second import: numbered copies beside the spaces, which stay as they were")
        first = m.js(STATE)
        m.js("Arcla.importSpaces(arguments[0])", export_path)
        s = sheet(m, "Import Spaces")
        same([i[0] for i in s["items"]], ["🏠 Home (2)", "💼 Work (2)", "Reading (2)", "Favourites"], "names in the sheet")
        click(m, "Import")
        s = sheet(m, "Spaces imported", timeout=60)
        same(s["steps"], [["ok", "3 spaces, 11 pinned tabs, 2 folders, 2 split views, 0 favourites"]], "what came over again")
        click(m, "Show my spaces")
        now = m.js(STATE)
        same(now["spaces"][:3], first["spaces"], "the first three spaces")
        same({k: now["rows"][k] for k in first["rows"]}, first["rows"], "their rows")
        same([s[0] for s in now["spaces"][3:]], ["Home (2)", "Work (2)", "Reading (2)"], "the copies")
        same([s[4] for s in now["spaces"][3:]], ["firefox", "own", "shares Work (2)"], "the copies' logins")
        same([now["rows"][k + " (2)"] for k in ["Home", "Work", "Reading"]], [first["rows"][k] for k in ["Home", "Work", "Reading"]], "the copies' rows")
        same(now["favs"], first["favs"], "favourites (not doubled)")
        c = m.js("return Arcla.spaces.map(s => s.container)")
        check(c[4] > 0 and c[4] not in c[:4] and c[5] == c[4], f"the copy of Work shares logins with another space: {c}")

        step("files that cannot be imported are refused and change nothing")
        before = m.js(SNAPSHOT)
        bad = {
            "not-json.json": ("{ oops", "not readable JSON"),
            "other.json": (json.dumps({"bookmarks": []}), "not an Arcla Spaces file"),
            "newer.json": (json.dumps({**data, "version": 2}), "made by a newer Arcla (format version 2"),
            "empty.json": (json.dumps({"format": "arcla-spaces", "version": 1, "spaces": [None, 3]}), "Nothing in this Arcla Spaces file could be read"),
        }
        for file, (body, says) in bad.items():
            path = os.path.join(work_dir, file)
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            m.js("Arcla.importSpaces(arguments[0])", path)
            s = sheet(m, "This file cannot be imported")
            check(says in s["text"], f"{file}: the sheet says {s['text']!r}")
            check("Nothing was changed." in s["text"], f"{file}: does not say nothing was changed")
            same(s["buttons"], ["Close"], f"{file}: buttons")
            if file == "newer.json":
                shot(m, profile_b, "newer")
            click(m, "Close")
            same(m.js(SNAPSHOT), before, f"Arcla after {file}")

        step("a partly broken file: the sound parts come over, the rest is named and left out")
        part = {"format": "arcla-spaces", "version": 1, "spaces": [
            {"name": "Mixed bag", "color": "no-such-colour", "logins": {"shareWith": 7}, "pinned": [
                {"type": "tab", "url": base + "good", "title": "Good"},
                {"type": "tab", "url": "javascript:alert(1)", "title": "Bad"},
                {"type": "tab", "url": "file:///C:/Windows/win.ini"},
                {"type": "easel"},
                {"type": "split", "tabs": [{"type": "tab", "url": base + "alone"}, {"type": "tab", "url": "about:config"}]},
                "junk"]},
            "not a space"],
            "favorites": [{"url": "chrome://browser/content/browser.xhtml"}]}
        path = os.path.join(work_dir, "partly.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(part, f)
        m.js("Arcla.importSpaces(arguments[0])", path)
        s = sheet(m, "Import Spaces")
        same(s["items"], [["Mixed bag", "2 pinned"], ["Favourites", "0"]], "what can be read")
        check("7 things in this file could not be read" in s["text"], f"the sheet says {s['text']!r}")
        shot(m, profile_b, "partly")
        click(m, "Import")
        sheet(m, "Spaces imported", timeout=60)
        click(m, "Show my spaces")
        now = m.js(STATE)
        same(now["spaces"][-1], ["Mixed bag", "", "lavender", "auto", "own", 12], "the space read")
        same(now["rows"]["Mixed bag"], ["^good", "^alone"], "its rows")
        same(len(now["spaces"]), 7, "spaces")

        step("after a restart: the imported spaces are still there")
        was = m.js(STATE)
        close(proc, m)
        proc, m = start(profile_b)
        m.wait("return gBrowser.tabs.length > 20", what="the session restored")
        time.sleep(1)
        same(m.js(STATE), was, "B after a restart")

        step("exported right after the restart, tabs not loaded since are in the file too; a copy of a copy is numbered on")
        again_path = os.path.join(work_dir, "again.json")
        m.js(ANSWER_DIALOG, again_path)
        m.js("Arcla.exportSpaces()")
        s = sheet(m, "Spaces exported")
        same(s["steps"], [["ok", "7 spaces, 24 pinned tabs, 4 folders, 4 split views, 2 favourites"]], "what the sheet says")
        click(m, "Close")
        with open(again_path, encoding="utf-8") as f:
            again = json.load(f)
        same(again["spaces"][1]["pinned"], data["spaces"][1]["pinned"], "Work's rows, exported unloaded")
        same(again["spaces"][4]["pinned"], data["spaces"][1]["pinned"], "Work (2)'s rows")
        same(m.js("return Arcla.spacesFileModule().freeName('Work (2)', new Set(['work', 'work (2)']))"), "Work (3)", "the name of a copy of a copy")
    finally:
        if m is not None:
            close(proc, m)
        server.shutdown()
        for d in (profile_a, profile_b, work_dir):
            shutil.rmtree(d, ignore_errors=True)

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nexportspaces.py: all steps passed")


if __name__ == "__main__":
    main()
