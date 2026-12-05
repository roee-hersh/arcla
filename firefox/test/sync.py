#!/usr/bin/env python3
"""Syncing spaces, pinned rows, folders and favorites between computers (docs/firefox/22-sync.png).

  sync.py BINARY [--inject] [--out DIR]

Starts two browsers on two throwaway profiles, A and B, as two computers. Nobody signs in: Firefox Sync's
server is played by this script, which takes the records A's Arcla engine would upload and hands them to
B's engine as if downloaded, through Firefox Sync's own code for deciding which side wins
(SyncEngine._reconcile) and Arcla's code that puts them on screen. What is not tested is Sync's
transport (sign-in, encryption, the server), which is Firefox's own.

Pages come from a server on 127.0.0.1 started here; nothing goes to the internet.
"""
import argparse
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

# Nothing may reach Mozilla's servers from a test profile.
NO_NETWORK = {
    "identity.fxaccounts.remote.root": "http://127.0.0.1:9/",
    "identity.fxaccounts.auth.uri": "http://127.0.0.1:9/",
    "identity.sync.tokenserver.uri": "http://127.0.0.1:9/",
    "services.sync.autoconnect": False,
}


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


SETUP = """
  const [resolve] = arguments;
  (async () => {
    // Firefox Sync loads (signed out); Arcla's engine registers itself once it has.
    const { Weave } = ChromeUtils.importESModule("resource://services-sync/main.sys.mjs");
    await Weave.Service.promiseInitialized;
    for (let i = 0; i < 100 && !Weave.Service.engineManager.get("arcla"); i++) {
      await new Promise(r => setTimeout(r, 50));
    }
    const engine = Weave.Service.engineManager.get("arcla");
    engine.startTracking();
    resolve([!!engine, engine?.enabled, engine?.name]);
  })().catch(e => resolve("error: " + e));
"""

# One sync, as Firefox Sync does it: what changed here is collected, incoming records are reconciled
# with it (the newer side wins) and applied, and what is still changed here is uploaded.
# Arguments: incoming records [{id, deleted, cleartext, modified}], the server's time now.
SYNC = """
  const [incoming, now, resolve] = arguments;
  (async () => {
    const { Weave } = ChromeUtils.importESModule("resource://services-sync/main.sys.mjs");
    const { Resource } = ChromeUtils.importESModule("resource://services-sync/resource.sys.mjs");
    const engine = Weave.Service.engineManager.get("arcla");
    const { ArclaRecord } = ChromeUtils.importESModule(Arcla.syncModule);
    Resource.serverTime = now;
    engine._modified.replace(await engine.pullChanges());
    const apply = [];
    for (const o of incoming) {
      const r = new ArclaRecord("arcla", o.id);
      r.cleartext = o.deleted ? { id: o.id, deleted: true } : o.cleartext;
      r.modified = o.modified;
      if (await engine._reconcile(r)) {
        apply.push(r);
      }
    }
    const failed = await engine._store.applyIncomingBatch(apply);
    const out = [];
    for (const id of engine._modified.ids()) {
      const r = await engine._createRecord(id);
      out.push({ id, deleted: !!r.deleted, cleartext: r.deleted ? null : r.cleartext, modified: now });
    }
    await engine._onRecordsWritten(out.map(r => r.id), []);
    await engine.setLastSync(now);
    engine._modified.clear();
    resolve({ out, failed, applied: apply.map(r => r.id) });
  })().catch(e => resolve({ error: String(e) + "\\n" + e.stack }));
"""

# What the sidebar shows, space by space: rows above the line start with ^, a split is "a+b", a
# folder is "name/[rows]" (a closed one "name/-[rows]").
STATE = """
  const path = t => { try { return new URL(t.linkedBrowser.currentURI.spec).pathname.slice(1) || "?"; } catch (e) { return "?"; } };
  const out = { spaces: Arcla.spaces.map(s => s.name + ":" + s.color), favs: gBrowser.tabs.filter(t => t.pinned && !t.closing).map(path) };
  const rowText = row => Arcla.tabsOf(row).map(path).join("+");
  for (const sp of Arcla.spaces) {
    const rows = [];
    for (const e of document.getElementById("tabbrowser-arrowscrollbox").children) {
      if (e.localName == "tab-group") {
        if (e.tabs.some(t => Arcla.spaceOf(t) == sp.id)) {
          const inner = Arcla.rowsOf(e.tabs).filter(r => !Arcla.isHolder(Arcla.tabsOf(r)[0])).map(rowText);
          rows.push(e.label + "/" + (e.collapsed ? "-" : "") + "[" + inner.join(",") + "]");
        }
      } else if (Arcla.isRow(e)) {
        const tabs = Arcla.tabsOf(e).filter(t => !t.closing);
        if (!tabs.length || tabs[0].pinned || Arcla.spaceOf(tabs[0]) != sp.id || tabs.every(t => Arcla.isHolder(t) || t.hasAttribute("arcla-placeholder"))) {
          continue;
        }
        rows.push((Arcla.isRowPinned(e) ? "^" : "") + rowText(e));
      }
    }
    out[sp.name] = rows;
  }
  return out;
"""

# Firefox's "Choose what to sync" dialog, opened on its own: Arcla's line in it.
CHOOSE = """
  const [resolve] = arguments;
  const win = window.openDialog("chrome://browser/content/preferences/dialogs/syncChooseWhatToSync.xhtml", "", "chrome,dialog=no", {});
  win.addEventListener("load", () => setTimeout(() => {
    const doc = win.document;
    const box = doc.getElementById("syncEngineArcla");
    const labels = [...doc.querySelectorAll(".sync-engines-list checkbox")].map(c => c.getAttribute("label") || c.id);
    const before = box?.checked;
    if (box) {
      box.checked = false;
    }
    doc.getElementById("syncChooseOptions").acceptDialog();
    resolve({ found: !!box, before, last: labels.at(-1), after: Services.prefs.getBoolPref("services.sync.engine.arcla") });
  }, 300), { once: true });
"""

MENU = """
  const [resolve] = arguments;
  const popup = document.getElementById("arcla-sidebar-menu");
  popup.addEventListener("popupshown", () => {
    const state = document.getElementById("arcla-sidebar-sync-state");
    const item = document.getElementById("arcla-sidebar-sync");
    const got = [state.getAttribute("label"), state.disabled, item.getAttribute("label")];
    popup.hidePopup();
    resolve(got);
  }, { once: true });
  popup.openPopupAtScreen(window.screenX + 100, window.screenY + 600, true);
"""


class Computer:
    def __init__(self, name, binary, inject_files):
        self.name = name
        prefs = dict(ARCLA_PREFS) if inject_files else {}
        prefs.update(NO_NETWORK)
        self.proc, self.m, self.profile = launch(binary, prefs=prefs)
        self.m.chrome()
        self.m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if inject_files:
            inject(self.m)
        self.m.wait("return window.Arcla?._ready && Arcla.sync?.ready()", what="Arcla and its sync")
        setup = self.m.js_async(SETUP)
        if setup != [True, True, "arcla"]:
            raise SystemExit(f"{name}: Sync engine not set up: {setup}")

    def js(self, script, *args):
        return self.m.js(script, *args)

    def sync(self, incoming):
        result = self.m.js_async(SYNC, incoming, time.time())
        if "error" in result:
            raise SystemExit(f"{self.name}: sync failed: {result['error']}")
        if result["failed"]:
            raise SystemExit(f"{self.name}: records not applied: {result['failed']}")
        time.sleep(0.5)
        return result["out"]

    def state(self):
        return self.m.js(STATE)

    def close(self):
        close(self.proc, self.m, self.profile)


def settle(a, b, to_a):
    """Syncs A and B in turn, each getting what the other sent, until neither sends anything."""
    for _ in range(3):
        to_b = a.sync(to_a)
        to_a = b.sync(to_b)
        if not to_a and not to_b:
            print("ok   A and B have nothing more to send")
            return
    raise SystemExit(f"FAIL A and B keep sending: {to_a}")


def check(label, got, want):
    if got != want:
        raise SystemExit(f"FAIL {label}:\n  got  {json.dumps(got)}\n  want {json.dumps(want)}")
    print(f"ok   {label}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"

    a = b = None
    try:
        a = Computer("A", args.binary, args.inject)
        b = Computer("B", args.binary, args.inject)

        # A: two favorites, a pinned row, a folder, a split above the line, a tab below it, and a second
        # space with a pinned row.
        a.js("""
          const [base] = arguments;
          const sp = Services.scriptSecurityManager.getSystemPrincipal();
          const first = gBrowser.tabs.find(t => !t.pinned);  // the blank tab the window starts with
          const open = p => gBrowser.addTab(base + p, { triggeringPrincipal: sp, skipAnimation: true });
          for (const t of ["mail", "cal"].map(open)) gBrowser.pinTab(t);
          const docs = open("docs");
          Arcla.setPinned(docs, true);
          const road = open("road"), spec = open("spec");
          gBrowser.addTabGroup([road, spec], { label: "Product", color: "blue", insertBefore: road });
          const left = open("left"), right = open("right");
          Arcla.setPinned(left, true);
          Arcla.setPinned(right, true);
          gBrowser.addTabSplitView([left, right], { insertBefore: left });
          open("news");
          const work = Arcla.newSpace("Work", "sky");
          Arcla.spaces.push(work);
          Arcla.saveState();
          const w = open("plan");
          Arcla.setSpace(w, work.id);
          Arcla.setPinned(w, true);
          gBrowser.removeTab(first, { animate: false });
          Arcla.applySpace();
        """, base)
        # B: a computer of its own: a pinned row in its Personal space, and a space A does not have.
        b.js("""
          const [base] = arguments;
          const sp = Services.scriptSecurityManager.getSystemPrincipal();
          const first = gBrowser.tabs.find(t => !t.pinned);  // the blank tab the window starts with
          const note = gBrowser.addTab(base + "note", { triggeringPrincipal: sp, skipAnimation: true });
          Arcla.setPinned(note, true);
          const home = Arcla.newSpace("Home", "mint");
          Arcla.spaces.push(home);
          Arcla.saveState();
          const g = gBrowser.addTab(base + "garden", { triggeringPrincipal: sp, skipAnimation: true });
          Arcla.setSpace(g, home.id);
          Arcla.setPinned(g, true);
          gBrowser.removeTab(first, { animate: false });
          Arcla.applySpace();
        """, base)
        # Each page has to have loaded before the rows are read or synced: a fresh profile's ad blocker
        # holds the first requests until its lists are ready, which on a slow machine takes a moment.
        for c in (a, b):
            c.m.wait("""
              const [base] = arguments;
              return gBrowser.tabs.filter(t => !t.closing && !Arcla.isHolder(t) && !t.hasAttribute("arcla-placeholder"))
                .every(t => t.linkedBrowser.currentURI.spec.startsWith(base) && !t.hasAttribute("busy"));
            """, base, timeout=60, what=f"{c.name}'s pages to load")
        time.sleep(1.5)
        a_before = a.state()
        check("A as set up", a_before, {
            "spaces": ["Personal:lavender", "Work:sky"], "favs": ["mail", "cal"],
            "Personal": ["^docs", "Product/[road,spec]", "^left+right", "news"], "Work": ["^plan"]})

        # 1. A syncs first: everything it has goes up. B then syncs: it gets A's spaces, and keeps its own.
        up_a = a.sync([])
        check("A uploads its 2 spaces, 2 favorites, folder and 6 pinned rows",
              sorted(r["cleartext"]["kind"] for r in up_a),
              sorted(["space"] * 2 + ["fav"] * 2 + ["folder"] + ["pin"] * 6))
        check("A does not upload the tab below the line", [r for r in up_a if r["cleartext"].get("url", "").endswith("/news")], [])
        up_b = b.sync(up_a)
        state_b = b.state()
        check("B: Personal is one space; Work comes from A; Home stays", state_b["spaces"],
              ["Personal:lavender", "Work:sky", "Home:mint"])
        check("B: A's favorites", state_b["favs"], ["mail", "cal"])
        check("B: A's pinned rows, folder and split, and its own pinned row", state_b["Personal"],
              ["^docs", "^note", "Product/[road,spec]", "^left+right"])
        check("B: Work's pinned row", state_b["Work"], ["^plan"])
        check("B: Home untouched", state_b["Home"], ["^garden"])
        check("B: the space from A has Firefox's own logins, so the favorites show on it",
              # (Asked as if Work were on screen, without showing it: that would load its pinned row.)
              b.js("const w = Arcla.spaces.find(s => s.name == 'Work'); const was = Arcla.activeId; Arcla.activeId = w.id; "
                   "const n = Arcla.favsHere().length; Arcla.activeId = was; return [w.container, w.own, n]"),
              [0, None, 2])
        check("B: tabs from A wait to load until shown",
              b.js("return gBrowser.tabs.filter(t => t._arclaSyncId && ['docs','road','mail'].some(p => t.label == p)).map(t => !t.linkedPanel)"),
              [True, True, True])
        check("B uploads only what A does not have (Home, its pinned rows)",
              sorted((r["cleartext"]["kind"], r["cleartext"].get("name") or r["cleartext"].get("url", "").rsplit("/", 1)[-1]) for r in up_b),
              sorted([("space", "Home"), ("pin", "note"), ("pin", "garden")] + [("pin", p) for p in []]))
        b.js("Arcla.switchSpace(Arcla.spaces[0].id)")
        time.sleep(0.5)
        b.m.screenshot(os.path.join(args.out, "sync-1-b-after-first-sync.png"))

        # 2. A gets B's part. Nothing else changes on A.
        up_a = a.sync(up_b)
        state_a = a.state()
        check("A: B's space joins", state_a["spaces"], ["Personal:lavender", "Work:sky", "Home:mint"])
        check("A: B's pinned row joins Personal", state_a["Personal"],
              ["^docs", "^note", "Product/[road,spec]", "^left+right", "news"])
        check("A: Home's pinned row", state_a["Home"], ["^garden"])
        check("A has nothing more to upload", up_a, [])
        check("B has nothing more to upload", b.sync([]), [])

        # 3. The same space renamed on both: the change synced later wins, on both computers.
        a.js("Arcla.spaces.find(s => s.name == 'Work').name = 'Work (A)'; Arcla.saveState(); Arcla.render();")
        up_a = a.sync([])
        time.sleep(1.1)
        b.js("Arcla.spaces.find(s => s.name == 'Work').name = 'Work (B)'; Arcla.saveState(); Arcla.render();")
        up_b = b.sync(up_a)
        check("B renamed later: B keeps its name", b.state()["spaces"][1], "Work (B):sky")
        a.sync(up_b)
        check("...and A takes it", a.state()["spaces"][1], "Work (B):sky")
        # Renamed on B while offline, before A's rename was synced: A's is the later one.
        b.js("Arcla.spaces[1].name = 'Old name'; Arcla.saveState(); Arcla.render();")
        time.sleep(2.5)  # B notes when it changed
        a.js("Arcla.spaces[1].name = 'Projects'; Arcla.saveState(); Arcla.render();")
        up_a = a.sync([])
        up_b = b.sync(up_a)
        check("B's older change loses to A's", b.state()["spaces"][1], "Projects:sky")
        check("B has nothing to send back", up_b, [])

        # 4. Changed on one computer while the other has it open.
        b.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'docs');")
        b.m.wait("return gBrowser.selectedTab.linkedPanel && gBrowser.selectedBrowser.currentURI.spec.endsWith('/docs') && !gBrowser.selectedTab.hasAttribute('busy')", what="docs loaded on B")
        a.js("""
          const t = n => gBrowser.tabs.find(x => x.label == n);
          Arcla.setPinned(t('docs'), false);           // unpinned (B has it open)
          gBrowser.removeTab(t('plan'));                // closed (B never opened it)
          Arcla.setFavorite([t('cal')], false);         // no longer a favorite
          gBrowser.tabGroups.find(g => g.label == 'Product').collapsed = true;
          gBrowser.moveTabBefore(Arcla.rowOf(t('left')), gBrowser.tabGroups.find(g => g.label == 'Product'));
          Arcla.applySpace();
        """)
        time.sleep(0.5)
        state_a = a.state()
        check("A after the changes", [state_a["favs"], state_a["Personal"], state_a["Projects"]],
              [["mail"], ["^note", "^left+right", "Product/-[road,spec]", "cal", "docs", "news"], []])
        up_a = a.sync([])
        b.sync(up_a)
        state_b = b.state()
        check("B: cal is no longer a favorite (it was never opened there, so it closes)", state_b["favs"], ["mail"])
        check("B: docs, open there, moves below the line; order and closed folder follow A",
              state_b["Personal"], ["^note", "^left+right", "Product/-[road,spec]", "docs"])
        check("B: plan, never opened there, is gone", state_b["Projects"], [])
        check("B: docs is still the tab on screen", b.js("return gBrowser.selectedTab.label"), "docs")
        b.m.screenshot(os.path.join(args.out, "sync-2-b-after-changes.png"))

        # 5. A pinned tab goes to another page on A. On B, where it was never opened, it takes the new
        # address and still waits to load; where it is open (docs, step 4 - now below the line) nothing changes.
        a.js("const [base] = arguments; gBrowser.tabs.find(t => t.label == 'road').linkedBrowser.fixupAndLoadURIString(base + 'road2', { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });", base)
        a.m.wait("return gBrowser.tabs.some(t => t.label == 'road2')", what="road2 loaded on A")
        b.sync(a.sync([]))
        check("B: the sleeping tab has A's new address and still waits to load",
              b.js("const t = gBrowser.tabs.find(t => t._arclaSyncId && t.linkedBrowser.currentURI.spec.endsWith('/road2')); return t ? [!t.linkedPanel || t.hasAttribute('pending'), t.group?.label] : null"),
              [True, "Product"])
        check("B: Product holds it in the same place", b.state()["Personal"][2], "Product/-[road2,spec]")

        # 6. A space deleted on A: on B what was in it joins the space next to it.
        a.js("Arcla.deleteSpace(Arcla.spaces.find(s => s.name == 'Home').id);")
        b.sync(a.sync([]))
        state_b = b.state()
        check("B: Home is gone, garden joined the space next to it", [state_b["spaces"], state_b["Projects"]],
              [["Personal:lavender", "Projects:sky"], ["^garden"]])

        # 7. Records that are not Arcla's own make no tab: other kinds of address, odd ids, wrong types.
        before = b.state()
        space_id = b.js("return Arcla.spaces[0].id")
        bad = [
            {"id": "evil1", "cleartext": {"id": "evil1", "kind": "pin", "space": space_id, "url": "javascript:alert(1)", "order": 0}},
            {"id": "evil2", "cleartext": {"id": "evil2", "kind": "fav", "url": "file:///C:/Windows/win.ini", "order": 0}},
            {"id": "evil3", "cleartext": {"id": "evil3", "kind": "pin", "space": space_id, "url": "about:config", "order": 0}},
            {"id": "../x", "cleartext": {"id": "../x", "kind": "space", "name": "X", "order": 0}},
            {"id": "evil4", "cleartext": {"id": "other", "kind": "space", "name": "X", "order": 0}},
            {"id": "evil5", "cleartext": {"id": "evil5", "kind": "space", "name": ["X"], "theme": "x", "order": -1}},
            {"id": "evil6", "cleartext": {"id": "evil6", "kind": "pin", "space": space_id, "url": "chrome://browser/content/browser.xhtml", "order": 0}},
            {"id": "evil7", "cleartext": {"id": "evil7", "kind": "folder", "space": "nowhere/..", "name": "F", "order": 0}},
        ]
        for r in bad:
            r.update(deleted=False, modified=time.time())
        up_b = b.sync(bad)
        after = b.state()
        check("B: records that are not web pages or Arcla's own change nothing but a space named 'Space'",
              [after["favs"], after["Personal"], after["Projects"]], [before["favs"], before["Personal"], before["Projects"]])
        check("B: the odd space record got a plain name, and no theme",
              b.js("return Arcla.spaces.filter(s => s.id == 'evil5').map(s => [s.name, s.theme])"), [["Space", None]])
        # The server keeps the records: A gets them too. A record that comes in ahead of others moves them
        # one place down; the ones moved go up on the next sync. Within a few rounds nothing is left to send.
        settle(a, b, bad + up_b)

        # 8. Logins per space. Both computers give Projects its own logins (a container each: they are not
        # the same number on the two). On A, a new favorite made with Projects' logins, the favorite mail
        # opened again with them, and the pinned row note moved to Projects. On B each one gets B's
        # Projects logins, and nothing goes back and forth after.
        for c in (a, b):
            c.js("Arcla.setLogins(Arcla.spaces.find(s => s.name == 'Projects'), null)")
        a.js("""
          const [base] = arguments;
          const pr = Arcla.spaces.find(s => s.name == 'Projects');
          const t = n => gBrowser.tabs.find(x => x.label == n);
          const wiki = gBrowser.addTab(base + "wiki", { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal(), userContextId: pr.container, skipAnimation: true });
          gBrowser.pinTab(wiki);
          Arcla.reopen([[t('mail'), pr.container]]);
          Arcla.setSpace(t('note'), pr.id);
          Arcla.applySpace();
        """, base)
        a.m.wait("return gBrowser.tabs.some(t => t.label == 'wiki') && gBrowser.tabs.some(t => t.pinned && t.label == 'mail')", what="wiki and mail on A")
        up_a = a.sync([])
        projects_a = a.js("return Arcla.spaces.find(s => s.name == 'Projects').id")
        check("A: its favorites name the space whose logins they have",
              sorted((r["cleartext"]["url"].rsplit("/", 1)[-1], r["cleartext"]["space"] == projects_a) for r in up_a if r["cleartext"]["kind"] == "fav"),
              [("mail", True), ("wiki", True)])
        up_b = b.sync(up_a)
        check("B: wiki and mail have B's Projects logins, note too, in Projects; Projects' logins are not Firefox's own",
              b.js("""
                const pr = Arcla.spaces.find(s => s.name == 'Projects');
                const t = n => gBrowser.tabs.find(x => x.label == n && !x.closing);
                return [pr.container > 0, ['wiki', 'mail', 'note'].map(n => [t(n)?.pinned, (t(n)?.userContextId || 0) == pr.container])];
              """),
              [True, [[True, True], [True, True], [False, True]]])
        check("B: note is a pinned row of Projects", b.state()["Projects"], ["^note", "^garden"])
        check("B: mail kept its id when it opened again", b.js("return Arcla.syncTab(arguments[0])?.label", next(r["id"] for r in up_a if r["cleartext"].get("url", "").endswith("/mail"))), "mail")
        check("B sends nothing back", up_b, [])
        check("A has nothing more to send", a.sync(up_b), [])
        check("B, once more, has nothing to send", b.sync([]), [])
        # Projects shares Personal's logins on A for a while: its favorites wait with its own logins. They
        # are not sent as anything else, and stay as they are.
        a.js("Arcla.setLogins(Arcla.spaces.find(s => s.name == 'Projects'), Arcla.spaces.find(s => s.name == 'Personal'))")
        waiting = "const pr = Arcla.spaces.find(s => s.name == 'Projects'); return ['wiki', 'mail'].map(n => (gBrowser.tabs.find(t => t.label == n && !t.closing)?.userContextId || 0) == pr.own)"
        check("A: wiki and mail wait with Projects' own logins", a.js(waiting), [True, True])
        check("A: nothing to send for them", a.sync([]), [])
        a.js("Arcla.setLogins(Arcla.spaces.find(s => s.name == 'Projects'), null)")
        check("A: back to Own, they are Projects' again, and nothing is sent", [a.js(waiting), a.sync([])], [[True, True], []])
        # The folder Product moved to Projects on A: on B its tabs open again with B's Projects logins.
        a.js("const pr = Arcla.spaces.find(s => s.name == 'Projects'); for (const t of gBrowser.tabGroups.find(g => g.label == 'Product').tabs) Arcla.setSpace(t, pr.id); Arcla.applySpace();")
        b.sync(a.sync([]))
        check("B: Product is in Projects, its tabs with Projects' logins",
              b.js("const pr = Arcla.spaces.find(s => s.name == 'Projects'); const g = gBrowser.tabGroups.find(g => g.label == 'Product'); "
                   "return g.tabs.filter(t => !Arcla.isHolder(t)).map(t => [Arcla.spaceOf(t) == pr.id, (t.userContextId || 0) == pr.container])"),
              [[True, True], [True, True]])

        # 9. A second window is not synced: the first one stays the owner and carries the mark (in its
        # session, so after a restart it is still the one whose rows are synced).
        a.js("window.openDialog(AppConstants.BROWSER_CHROME_URL, '_blank', 'chrome,all,dialog=no', 'about:blank')")
        a.m.wait("return BrowserWindowTracker.orderedWindows.length == 2 && BrowserWindowTracker.orderedWindows.every(w => w.Arcla?._ready)", what="second window")
        check("A: the first window stays the owner, marked in its session",
              a.js("const w = BrowserWindowTracker.orderedWindows; const first = w.find(x => x == window); const second = w.find(x => x != window); "
                   "return [Arcla.sync.ownerWindow() == window, SessionStore.getCustomWindowValue(first, 'arcla-sync-owner'), SessionStore.getCustomWindowValue(second, 'arcla-sync-owner')]"),
              [True, "1", ""])
        check("A: nothing to upload because of the second window", a.sync([]), [])
        a.js("BrowserWindowTracker.orderedWindows.find(w => w != window).close()")

        # 10. The sidebar's menu says where Sync is (signed out here), and Settings has Arcla's line.
        check("sidebar menu, signed out", a.m.js_async(MENU), ["Spaces are not synced", True, "Turn On Sync…"])
        choose = a.m.js_async(CHOOSE)
        check("Choose what to sync: Arcla's line, last, on by default; unticking it turns the engine off",
              choose, {"found": True, "before": True, "last": "Spaces and pinned tabs", "after": False})
        check("sidebar menu, engine off", a.m.js_async(MENU)[0], "Spaces are not synced")
        a.m.screenshot(os.path.join(args.out, "sync-3-a.png"))
        print("sync.py: all checks passed")
    finally:
        for c in (a, b):
            if c:
                try:
                    c.close()
                except Exception as e:  # noqa: BLE001
                    print("close:", e)
        server.shutdown()


if __name__ == "__main__":
    main()
