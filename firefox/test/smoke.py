#!/usr/bin/env python3
"""End-to-end check of the Arcla interface in a real browser window.

  smoke.py BINARY [--inject] [--out DIR]

Needs a display (run under `xvfb-run -a -s "-screen 0 1440x900x24"` on headless Linux).
--inject loads the interface files into a stock Firefox of the pinned version instead of
testing a built Arcla; see dev.py.
Step 10b checks that none of Firefox's own promos and onboarding messages can show (issue #64).
Step 10c checks that full screen has no fade to black, in or out (issue #76).
Screenshots of each stage are written to DIR (default: test/out).
"""
import argparse
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402


class Pages(http.server.BaseHTTPRequestHandler):
    """/Some%20Title -> a page with that title. /Opener also opens /Popup in a popup window."""

    def do_GET(self):
        title = urllib.parse.unquote(self.path.strip("/")) or "Home"
        if title == "favicon.ico":
            self.send_response(404)
            self.end_headers()
            return
        body = (
            f"<!doctype html><meta charset=utf-8><title>{title}</title>"
            f"<body style='font:16px system-ui;margin:60px'><h1>{title}</h1>"
            f"<p>Sample page for the {title} tab.</p>"
        )
        if title == "Opener":
            body += "<script>window.open('/Popup', '', 'popup,width=480,height=360')</script>"
        body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# The list is laid out in the order the pages are named: each one is given the last place. (Left to
# itself a new tab goes to the top of the list, which blank.py and step 2b here check.)
OPEN = """
  const [url] = arguments;
  const tab = gBrowser.addTrustedTab(url, { tabIndex: gBrowser.tabs.length });
  gBrowser.selectedTab = tab;
"""
LOADED = "return gBrowser.tabs.every(t => t.hidden || !t.hasAttribute('busy'))"
# What the sidebar shows, as plain data.
SIDEBAR = """
  const label = t => t.label;
  const shown = gBrowser.tabs.filter(t => !t.hidden && !t.closing);
  return {
    favorites: shown.filter(t => t.pinned).map(label),
    pinned: shown.filter(t => !t.pinned && t.hasAttribute("arcla-pinned")).map(label),
    tabs: shown.filter(t => !t.pinned && !t.hasAttribute("arcla-pinned") && !t.hasAttribute("arcla-placeholder")).map(label),
    hidden: gBrowser.tabs.filter(t => t.hidden).map(label),
    selected: gBrowser.selectedTab.label,
    space: Arcla.activeSpace.name,
    spaces: Arcla.spaces.map(s => s.name),
    mode: document.documentElement.getAttribute("arcla-mode"),
    theme: document.documentElement.getAttribute("arcla-theme"),
  };
"""
RECT = """
  const r = document.querySelector(arguments[0]).getBoundingClientRect();
  return { x: r.x, y: r.y, w: r.width, h: r.height, right: r.right, bottom: r.bottom };
"""

# Firefox's promos and onboarding (issue #64). Its messaging system (ASRouter) is asked what it has, then the
# moments it shows messages at are set off for real, and the window is searched for anything it drew: a
# feature callout (which the control at the end proves this finds), and, by the elements Firefox draws them
# in, a recommendation doorhanger, a dialog over the window or the tab (a spotlight is one) and an infobar.
PROMOS = """
  const done = arguments[arguments.length - 1];
  (async () => {
    const { ASRouter } = ChromeUtils.importESModule("resource:///modules/asrouter/ASRouter.sys.mjs");
    const { PanelTestProvider } = ChromeUtils.importESModule("resource:///modules/asrouter/PanelTestProvider.sys.mjs");
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    await ASRouter.waitForInitialized;
    await ASRouter.loadMessagesFromAllProviders();
    const shown = () =>
      [...document.querySelectorAll(
        "#feature-callout, .featureCallout, #contextual-feature-recommendation-notification, notification-message, " +
        "#window-modal-dialog[open], .dialogStack.tab-dialog-box:not([hidden]), .dialogStack.content-prompt-dialog:not([hidden])"
      )].filter(e => e.getBoundingClientRect().height > 0 || e.state == "open").map(e => e.localName + "#" + e.id);
    const browser = gBrowser.selectedBrowser;
    for (const id of ["featureCalloutCheck", "defaultBrowserCheck", "nthTabOpened", "nthTabClosed", "splitViewUsed", "tabGroupCreated", "activityAfterIdle", "messagesLoaded"]) {
      await ASRouter.sendTriggerMessage({ browser, id, context: { source: "newtab", tabsOpenedCount: 5, tabsClosedCount: 5, splitViewCreateCount: 2 } });
    }
    await sleep(1500);
    const out = {
      sources: ASRouter.state.providers.map(p => p.id),
      messages: ASRouter.state.messages.length,
      prefs: arguments[0].map(name => Services.prefs.getBoolPref(name)),
      shown: shown(),
    };
    const test = (await PanelTestProvider.getMessages()).find(x => x.id == "FEATURE_CALLOUT_ADDON_TEST");
    // (Under a trigger of its own: "featureCalloutCheck" is a callout asking for its next message, and is not drawn.)
    await ASRouter.routeCFRMessage(test, browser, { id: "nthTabClosed" }, true);
    for (let i = 0; i < 50 && !shown().length; i++) {
      await sleep(100);
    }
    out.control = shown().some(x => x.endsWith("#feature-callout"));
    const callout = document.getElementById("feature-callout");
    callout?.hidePopup?.();
    callout?.remove();
    await sleep(300);
    out.after = shown();
    done(out);
  })().catch(e => done({ error: String(e) }));
"""

# The switches besides the messaging system's sources. All false in Arcla's defaults.
PROMO_PREFS = [
    "browser.newtabpage.activity-stream.asrouter.userprefs.cfr.addons", "browser.newtabpage.activity-stream.asrouter.userprefs.cfr.features",
    "browser.vpn_promo.enabled", "browser.promo.pin.enabled", "browser.promo.relay.enabled", "browser.preferences.moreFromMozilla",
    "browser.uitour.enabled", "browser.shell.checkDefaultBrowser", "browser.aboutwelcome.enabled", "browser.startup.upgradeDialog.enabled",
    "messaging-system.askForFeedback",
]

# How long Firefox fades to black and back when a page goes full screen and when it leaves: "0 0" in Arcla's defaults.
FULLSCREEN_FADE_PREFS = ["full-screen-api.transition-duration.enter", "full-screen-api.transition-duration.leave"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://localhost:{server.server_port}"
    profile = tempfile.mkdtemp(prefix="arcla-smoke-")
    prefs = dict(ARCLA_PREFS) if args.inject else {}
    prefs["dom.disable_open_during_load"] = False  # step 10 opens a popup without a click
    state = {"n": 0}

    def start():
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
        except BaseException:
            close(proc, m)
            raise
        return proc, m

    def step(name):
        print(f"step {name}", flush=True)

    def shot(m, name):
        state["n"] += 1
        time.sleep(0.6)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, f"{state['n']:02d}-{name}.png"))

    def open_page(m, title):
        m.js(OPEN, f"{base}/{urllib.parse.quote(title)}")
        m.wait("return gBrowser.selectedTab.label == arguments[0]", title, what=f"page {title}")

    proc, m = start()
    try:
        step("1. Sidebar-first window: toolbar strip sits over the sidebar, page is inset and rounded")
        win = m.js("return { w: window.innerWidth, h: window.innerHeight }")
        sidebar = m.js(RECT, "#sidebar-container")
        toolbox = m.js(RECT, "#navigator-toolbox")
        page = m.js(RECT, "#tabbrowser-tabbox")
        assert sidebar["x"] == 0 and 180 < sidebar["w"] < 400, sidebar
        assert abs(sidebar["h"] - win["h"]) < 1, (sidebar, win)
        assert abs(toolbox["w"] - sidebar["w"]) < 2 and toolbox["y"] == 0, (toolbox, sidebar)
        # Windows and Linux leave a 32 px strip above the page for the window buttons; macOS has its lights in the sidebar.
        top = 8 if sys.platform == "darwin" else 36
        assert abs(page["y"] - top) < 1 and abs(win["h"] - page["bottom"] - 8) < 1, page
        assert abs(win["w"] - page["right"] - 8) < 1 and page["x"] >= sidebar["right"] - 1, page
        assert m.js("return getComputedStyle(document.getElementById('tabbrowser-tabbox')).borderTopLeftRadius") == "10px"
        # One colour per space, drifting gently from top to bottom, behind the sidebar and around the page.
        assert "linear-gradient" in m.js("return getComputedStyle(document.body).backgroundImage")
        assert m.js("return gBrowser.tabContainer.verticalMode"), "vertical tabs are off"
        if not args.inject:
            assert m.js("return Services.prefs.prefIsLocked('sidebar.verticalTabs')"), "vertical tabs can be turned off"
            assert m.js("return Services.prefs.getIntPref('devtools.selfxss.count')") == 0
        urlbar = m.js(RECT, "#urlbar")
        assert urlbar["right"] <= sidebar["right"] and urlbar["y"] > 20, urlbar

        step("2. Tabs, favorites and pinned rows")
        for title in ["Mail", "Calendar", "Notes", "Music", "Design System", "Roadmap", "Pull Requests",
                      "Release Notes", "Weather", "Reading List"]:
            open_page(m, title)
        # The blank tab the window started with closed itself when the first page was opened from it.
        assert m.js("return gBrowser.tabs.map(t => t.label)")[0] == "Mail", m.js("return gBrowser.tabs.map(t => t.label)")
        m.js("for (const t of gBrowser.tabs.slice(0, 4)) gBrowser.pinTab(t)")
        m.js("for (const t of gBrowser.tabs.slice(4, 7)) Arcla.setPinned(t, true)")
        m.wait(LOADED, what="pages loaded")
        s = m.js(SIDEBAR)
        assert s["favorites"] == ["Mail", "Calendar", "Notes", "Music"], s
        assert s["pinned"] == ["Design System", "Roadmap", "Pull Requests"], s
        assert s["tabs"] == ["Release Notes", "Weather", "Reading List"], s
        # Drawn order: favorites grid, space header, pinned rows, divider + New Tab, tabs.
        tops = m.js("""
          const y = sel => document.querySelector(sel).getBoundingClientRect().y;
          const tab = label => gBrowser.tabs.find(t => t.label == label).getBoundingClientRect();
          return { fav: tab("Mail").y, fav2: tab("Calendar").y, favx: tab("Mail").x, fav2x: tab("Calendar").x,
                   head: y("#arcla-space-head"), pin: tab("Pull Requests").y, divider: y("#arcla-divider"),
                   newtab: y("#tabs-newtab-button"), tab: tab("Release Notes").y, dots: y("#arcla-space-dots") };
        """)
        assert tops["fav"] == tops["fav2"] and tops["fav2x"] > tops["favx"], tops  # a grid, not a list
        assert tops["fav"] < tops["head"] < tops["pin"] < tops["divider"] < tops["newtab"] < tops["tab"] < tops["dots"], tops
        # The sample pages have no icon: each gets its first letter on a tile, not the same globe.
        letters = m.js("""
          return gBrowser.tabs.map(t => [t.label, t.getAttribute('arcla-letter'),
            getComputedStyle(t.querySelector('.tab-icon-stack'), '::after').content,
            getComputedStyle(t.querySelector('.tab-icon-image')).visibility]);
        """)
        for label, letter, content, visibility in letters:
            assert letter == label[0] and content == f'"{label[0]}"' and visibility == "hidden", (label, letter, content, visibility)
        shot(m, "main")

        step("3. Pin and unpin a row")
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Weather'); Arcla.togglePinned()")
        s = m.js(SIDEBAR)
        assert s["pinned"] == ["Design System", "Roadmap", "Pull Requests", "Weather"], s
        m.js("Arcla.togglePinned()")
        s = m.js(SIDEBAR)
        assert s["pinned"] == ["Design System", "Roadmap", "Pull Requests"] and s["tabs"][0] == "Weather", s

        step("2b. A new tab is the first row below the divider, as in Arc")
        m.js("gBrowser.addTrustedTab(arguments[0])", f"{base}/Newest")
        m.wait("return gBrowser.tabs.some(t => t.label == 'Newest')", what="page Newest")
        s = m.js(SIDEBAR)
        assert s["pinned"] == ["Design System", "Roadmap", "Pull Requests"] and s["tabs"][:2] == ["Newest", "Weather"], s
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.label == 'Newest'), { animate: false })")

        step("3b. The address pill shows the site's name only, and says so when the page is not secure")
        m.js("gURLBar.blur(); gBrowser.selectedBrowser.focus()")
        pill = m.js("""
          const bar = document.getElementById('urlbar'), box = bar.querySelector('.urlbar-input-container');
          const drawn = e => e && e.getBoundingClientRect().width > 0;
          return { text: getComputedStyle(document.getElementById('urlbar-container'), '::before').content, raw: getComputedStyle(gURLBar.inputField).opacity,
                   icons: ['identity-box', 'tracking-protection-icon-container', 'trust-icon-container'].filter(id => drawn(document.getElementById(id))),
                   title: gBrowser.selectedTab.label };
        """)
        # The sample pages come from a local http server: a host without https.
        assert pill["text"] == '"Not secure · localhost"' and pill["raw"] == "0" and pill["icons"] == [], pill
        m.js("gURLBar.focus()")
        m.wait("return getComputedStyle(gURLBar.inputField).opacity == '1' && gURLBar.value.includes('localhost')", what="the whole address while editing")
        m.js("gURLBar.handleRevert(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")

        step("3c. The address pill never shows a page's own title as a site, or hides the end of a site's name")
        pills = m.js("""
          const real = Object.getOwnPropertyDescriptor(gBrowser.selectedBrowser, 'currentURI');
          const out = {};
          for (const spec of arguments[0]) {
            const uri = Services.io.newURI(spec);
            Object.defineProperty(gBrowser.selectedBrowser, 'currentURI', { configurable: true, get: () => uri });
            Arcla.updatePill();
            out[spec] = document.getElementById('urlbar').getAttribute('arcla-pill');
          }
          if (real) {
            Object.defineProperty(gBrowser.selectedBrowser, 'currentURI', real);
          } else {
            delete gBrowser.selectedBrowser.currentURI;
          }
          Arcla.updatePill();
          return { out, title: gBrowser.selectedTab.label, after: document.getElementById('urlbar').getAttribute('arcla-pill') };
        """, ["blob:https://evil.example/0a1b", "file:///C:/tmp/My%20page.html", "about:reader?url=https%3A%2F%2Fwww.news.example%2Fa",
              "data:text/html,x", "https://www.short.example/a", "https://accounts.google.com.a-very-long-name-that-does-not-fit.evil.example/"])
        out = list(pills["out"].values())
        assert out[:5] == ["blob: evil.example", "File · My page.html", "Reader · news.example", "data:", "short.example"], pills
        assert out[5].startswith("…") and out[5].endswith(".evil.example") and "google" not in out[5], pills
        assert pills["title"] not in out and pills["after"] == "Not secure · localhost", pills

        step("4. Command bar: new tab opens it centred; a URL loads in that tab")
        before = m.js("return gBrowser.tabs.length")
        m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
        m.wait("return gURLBar.focused && document.documentElement.getAttribute('arcla-cmd') == 'center'", what="command bar")
        bar = m.js(RECT, "#urlbar")
        # The design: 640 x 52, centred on the page (not the window), 160 below the page's top.
        assert abs((bar["x"] + bar["w"] / 2) - (page["x"] + page["w"] / 2)) < 2, (bar, page)
        assert abs(bar["w"] - 640) < 1 and abs(bar["h"] - 52) < 1 and abs(bar["y"] - (page["y"] + 160)) < 2, (bar, page)
        m.js("gURLBar.value = arguments[0]; gURLBar.startQuery({ allowAutofill: false })", f"{base}/Fresh")
        m.wait("return gURLBar.view.isOpen", what="results")
        shot(m, "command-bar")
        m.js("gURLBar.handleCommand()")
        m.wait("return gBrowser.selectedTab.label == 'Fresh'", what="Fresh loaded")
        assert m.js("return gBrowser.tabs.length") == before + 1
        assert not m.js("return gURLBar.focused")
        pill = m.js(RECT, "#urlbar")
        assert pill["right"] <= sidebar["right"] + 1, pill  # back in the sidebar as the URL pill

        step("5. Editing the address of a page happens in the pill, with the whole address in it")
        m.js("document.getElementById('Browser:OpenLocation').doCommand()")
        m.wait("return gURLBar.focused && document.documentElement.getAttribute('arcla-cmd') == 'anchored'", what="bar for a page")
        bar = m.js(RECT, "#urlbar")
        spot = m.js(RECT, "#urlbar-container")
        # As in Arc: in place, at the pill's own corner and height, not a bar over the page.
        assert abs(bar["x"] - spot["x"]) < 1 and abs(bar["y"] - spot["y"]) < 1 and abs(bar["h"] - 36) < 1, (bar, spot)
        assert abs(bar["w"] - spot["w"]) < 1, (bar, spot)
        text = m.js("const r = gURLBar.inputField.getBoundingClientRect(); return { x: r.x + parseFloat(getComputedStyle(gURLBar.inputField).paddingLeft), size: getComputedStyle(gURLBar.inputField).fontSize }")
        assert abs(text["x"] - (spot["x"] + 12)) <= 2 and text["size"] == "13px", text  # the text does not jump
        assert m.js("return gURLBar.value").endswith("/Fresh")
        shot(m, "edit-url")
        m.js("gURLBar.handleRevert(); gBrowser.selectedBrowser.focus()")

        step("6. Spaces: a new space has its own tabs and theme; favorites stay")
        m.js("Arcla.addSpace()")
        m.wait("return Arcla.spaces.length == 2 && document.getElementById('arcla-editor').matches(':popover-open')", what="space editor")
        s = m.js(SIDEBAR)
        assert s["space"] == "Space 2" and s["theme"] == "rose", s
        assert s["favorites"] == ["Mail", "Calendar", "Notes", "Music"], s
        assert s["pinned"] == [] and s["tabs"] == [], s  # empty: the blank tab behind it is not listed
        assert "Roadmap" in s["hidden"] and "Fresh" in s["hidden"], s
        shot(m, "space-editor")
        m.js("""
          const set = (id, v) => { const i = document.getElementById(id); i.value = v; i.dispatchEvent(new Event("input")); };
          set("arcla-sp-name", "Work"); set("arcla-sp-icon", "\U0001F4BC");
          document.querySelector('#arcla-editor [data-color="sky"]').click();
          document.querySelector('#arcla-editor [data-mode="dark"]').click();
          document.getElementById("arcla-editor").hidePopover();
        """)
        open_page(m, "Tickets")
        s = m.js(SIDEBAR)
        assert s["space"] == "Work" and s["theme"] == "sky" and s["mode"] == "dark", s
        assert s["tabs"] == ["Tickets"], s  # the blank tab went away
        assert m.js("return getComputedStyle(gBrowser.selectedTab).color != getComputedStyle(document.body).backgroundColor")
        shot(m, "work-space")

        step("6b. A folder (Firefox tab group) holds tabs above the divider, in its own space")
        m.js("Arcla.newFolder(); for (const p of document.querySelectorAll('panel')) { if (p.state == 'open') p.hidePopup(); }")
        folder = m.js("""
          const g = gBrowser.tabGroups[0];
          const y = sel => document.querySelector(sel).getBoundingClientRect().y;
          return g && { label: g.label, tabs: g.tabs.map(t => t.label), shown: g.querySelector('.tab-group-label-container').getBoundingClientRect().height > 0,
                        above: g.querySelector('.tab-group-label-container').getBoundingClientRect().y < y('#arcla-divider'),
                        icon: getComputedStyle(g.querySelector('.tab-group-label'), '::before').maskImage };
        """)
        assert folder and folder["label"] == "New Folder" and folder["tabs"] == ["Tickets"], folder
        assert folder["shown"] and folder["above"] and "svg" in folder["icon"], folder
        m.js("Arcla.clearTabs()")  # nothing loose in this space: the tab in the folder stays
        assert m.js("return gBrowser.tabGroups[0]?.tabs.map(t => t.label)") == ["Tickets"]
        shot(m, "folder")

        step("6c. The tab's right-click menu makes favorites, pinned rows and folders")
        open_page(m, "Menu")
        menu = m.js("""
          const tab = gBrowser.tabs.find(t => t.label == 'Menu');
          TabContextMenu.contextTab = tab;
          const item = id => document.getElementById(id);
          const labels = () => { Arcla.updateTabMenu(tab);
            return ['favorite', 'pin', 'folder', 'unfolder'].map(k => item('arcla-ctx-' + k)).filter(i => !i.hidden).map(i => i.getAttribute('label')); };
          const out = { first: item('tabContextMenu').firstElementChild.id, plain: labels() };
          item('arcla-ctx-pin').doCommand();
          out.pinned = [Arcla.isRowPinned(tab), labels()];
          item('arcla-ctx-pin').doCommand();
          out.unpinned = Arcla.isRowPinned(tab);
          item('arcla-ctx-favorite').doCommand();
          out.favorite = [tab.pinned, labels()];
          item('arcla-ctx-favorite').doCommand();
          out.unfavorite = [tab.pinned, Arcla.spaceOf(tab) == Arcla.activeId];
          item('arcla-ctx-folder').doCommand();
          for (const p of document.querySelectorAll('panel')) { if (p.state == 'open') p.hidePopup(); }
          out.folder = [tab.group?.label, labels()];
          item('arcla-ctx-unfolder').doCommand();
          out.unfolder = !!tab.group;
          gBrowser.removeTab(tab, { animate: false });
          return out;
        """)
        assert menu == {
            "first": "arcla-ctx-favorite", "plain": ["Add to Favorites", "Pin", "Move to New Folder"],
            "pinned": [True, ["Add to Favorites", "Unpin", "Move to New Folder"]], "unpinned": False,
            "favorite": [True, ["Remove from Favorites"]], "unfavorite": [False, True],
            "folder": ["New Folder", ["Add to Favorites", "Remove from Folder"]], "unfolder": False,
        }, menu
        # Several selected tabs: every one of them, by the tab that was right-clicked.
        for title in ("Multi A", "Multi B", "Multi C"):
            open_page(m, title)
        multi = m.js("""
          const tabs = ['Multi A', 'Multi B', 'Multi C'].map(l => gBrowser.tabs.find(t => t.label == l));
          gBrowser.selectedTab = tabs[0];
          const choose = id => {
            gBrowser.clearMultiSelectedTabs();
            for (const t of tabs) gBrowser.addToMultiSelectedTabs(t);
            TabContextMenu.contextTab = tabs[2];
            document.getElementById(id).doCommand();
          };
          const out = {};
          choose('arcla-ctx-pin');
          out.pinned = tabs.map(t => Arcla.isRowPinned(t));
          choose('arcla-ctx-pin');
          out.unpinned = tabs.map(t => Arcla.isRowPinned(t));
          Arcla.setPinned(tabs[0], true);
          choose('arcla-ctx-pin'); // the tab right-clicked is not pinned: Pin, whatever the first one is
          out.mixed = tabs.map(t => Arcla.isRowPinned(t));
          choose('arcla-ctx-pin');
          choose('arcla-ctx-folder');
          for (const p of document.querySelectorAll('panel')) { if (p.state == 'open') p.hidePopup(); }
          out.folder = [!!tabs[0].group, tabs.every(t => t.group == tabs[0].group)];
          gBrowser.clearMultiSelectedTabs();
          tabs[0].group._arclaEnding = true;
          gBrowser.removeTabs(tabs, { animate: false });
          return out;
        """)
        assert multi == {"pinned": [True] * 3, "unpinned": [False] * 3, "mixed": [True] * 3, "folder": [True, True]}, multi
        # The emptied folder stays, as in Arc, with only its hidden holder tab; then it is deleted.
        folders = m.js("return gBrowser.tabGroups.map(g => g.tabs.filter(t => !t.hasAttribute('arcla-folder-holder')).map(t => t.label))")
        assert sorted(folders) == [[], ["Tickets"]], folders
        m.js("gBrowser.removeTabGroup(gBrowser.tabGroups.find(g => !g.tabs.some(t => t.label == 'Tickets')))")
        m.wait("return gBrowser.tabGroups.length == 1", what="the emptied folder deleted")
        assert m.js("return gBrowser.tabGroups.map(g => g.tabs.map(t => t.label))") == [["Tickets"]]
        assert not m.js("return gBrowser.tabs.some(t => t.hasAttribute('arcla-folder-holder'))"), "a holder outlived its folder"
        # Open the real menu: Arcla's entries show, Firefox's own pin and group entries do not.
        shown = m.js("""
          const menu = document.getElementById('tabContextMenu');
          const opened = new Promise(r => menu.addEventListener('popupshown', r, { once: true }));
          menu.openPopup(gBrowser.selectedTab, 'after_start', 0, 0, true, false);
          return opened.then(() => {
            const visible = [...menu.children].filter(i => i.localName == 'menuitem' && i.getBoundingClientRect().height > 0).map(i => i.id);
            menu.hidePopup();
            return visible;
          });
        """)
        assert shown[0] == "arcla-ctx-favorite" and not any(i in shown for i in ("context_pinTab", "context_moveTabToNewGroup")), shown

        step("7. Switching back restores the first space's tabs and theme")
        m.js("Arcla.stepSpace(-1)")
        s = m.js(SIDEBAR)
        assert s["space"] == "Personal" and s["theme"] == "lavender" and s["mode"] == "light", s
        assert s["pinned"] == ["Design System", "Roadmap", "Pull Requests"], s
        assert "Tickets" in s["hidden"] and "Tickets" not in s["tabs"], s
        assert s["selected"] == "Fresh", s
        assert m.js("return gBrowser.tabGroups[0].querySelector('.tab-group-label-container').getBoundingClientRect().height") == 0, "Work's folder shows in Personal"

        step("8. Clear closes the unpinned tabs of this space only")
        m.js("Arcla.clearTabs()")
        s = m.js(SIDEBAR)
        assert s["tabs"] == [] and s["pinned"] == ["Design System", "Roadmap", "Pull Requests"], s
        assert "Tickets" in s["hidden"], s
        open_page(m, "Reading List")

        step("8b. A new tab opened while editing an address still gets the centred bar")
        m.js("document.getElementById('Browser:OpenLocation').doCommand()")
        m.wait("return gURLBar.focused && document.documentElement.getAttribute('arcla-cmd') == 'anchored'", what="anchored bar")
        m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
        m.wait("return document.documentElement.getAttribute('arcla-cmd') == 'center'", what="centred bar on the new tab")
        m.js("gURLBar.handleRevert(); gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")
        m.wait("return gBrowser.selectedTab.label == 'Reading List'", what="back on Reading List")

        step("8c. Deleting an empty space leaves you on a real tab, with no hidden blank tab behind")
        m.js("Arcla.addSpace(); document.getElementById('arcla-editor').hidePopover()")
        assert m.js("return Arcla.spaces.length") == 3
        # A new space has logins of its own, so deleting it asks first (docs/firefox-design.md, "Logins per space").
        m.js("Arcla.deleteSpace(Arcla.activeId)")
        assert m.js("return Arcla.spaces.length == 3 && Arcla.confirmBox.matches(':popover-open')"), "no question before deleting"
        m.js("Arcla.confirmBox.querySelector('button.danger').click()")
        s = m.js(SIDEBAR)
        assert s["spaces"] == ["Personal", "Work"] and s["space"] == "Work" and s["selected"] == "Tickets", s
        assert m.js("return gBrowser.tabs.filter(t => t.hasAttribute('arcla-placeholder')).length") == 0
        m.js("Arcla.stepSpace(-1)")
        assert m.js(SIDEBAR)["selected"] == "Reading List"

        if args.inject:
            print("step 8d skipped with --inject: a second window does not get the injected interface")
        else:
            step("8d. Two windows share the list of spaces")
            m.js("OpenBrowserWindow()")
            m.wait("""
              const w = [...Services.wm.getEnumerator('navigator:browser')].find(x => x != window);
              return w?.Arcla?._ready;
            """, what="second window")
            m.js("""
              const w = [...Services.wm.getEnumerator('navigator:browser')].find(x => x != window);
              w.Arcla.addSpace(); w.document.getElementById('arcla-editor').hidePopover();
            """)
            m.wait("return Arcla.spaces.length == 3", what="new space reaching the first window")
            # A change in this window must not drop the space the other one added.
            m.js("Arcla.stepSpace(1); Arcla.stepSpace(-1)")
            names = m.js("return JSON.parse(Services.prefs.getStringPref('arcla.spaces')).map(s => s.name)")
            assert names == ["Personal", "Work", "Space 3"], names
            m.js("""
              const w = [...Services.wm.getEnumerator('navigator:browser')].find(x => x != window);
              w.Arcla.deleteSpace(w.Arcla.activeId, { confirmed: true }); w.close();
            """)
            m.wait("return Arcla.spaces.length == 2 && [...Services.wm.getEnumerator('navigator:browser')].length == 1", what="space deleted, window closed")
            assert m.js(SIDEBAR)["space"] == "Personal"

        step("9. Hiding the sidebar gives the page the window; the command bar still opens")
        m.js("Arcla.toggleSidebar()")
        m.wait("return document.documentElement.getAttribute('arcla-sidebar') == 'hidden'", what="sidebar hidden")
        page = m.js(RECT, "#tabbrowser-tabbox")
        assert abs(page["x"] - 8) < 1 and abs(win["w"] - page["right"] - 8) < 1, page
        assert m.js(RECT, "#sidebar-container")["w"] == 0
        m.js("document.getElementById('Browser:OpenLocation').doCommand()")
        m.wait("return gURLBar.focused", what="command bar with the sidebar hidden")
        bar = m.js(RECT, "#urlbar")
        assert bar["w"] > 300 and bar["x"] >= 0, bar
        shot(m, "sidebar-hidden")
        m.js("gURLBar.handleRevert(); gBrowser.selectedBrowser.focus(); Arcla.toggleSidebar()")
        m.wait("return document.documentElement.getAttribute('arcla-sidebar') == 'shown'", what="sidebar shown")
        assert m.js(RECT, "#sidebar-container")["w"] > 180

        step("10. A popup window opened by a page keeps Firefox's plain layout")
        # Firefox draws a gradient of its own on Windows, so compare with Arcla's, not with "none".
        arcla_background = m.js("return getComputedStyle(document.body).backgroundImage")
        open_page(m, "Opener")
        m.wait("return [...Services.wm.getEnumerator('navigator:browser')].length == 2", what="popup window")
        popup = m.js_async("""
          const done = arguments[arguments.length - 1];
          const w = [...Services.wm.getEnumerator('navigator:browser')].find(x => x != window);
          const check = () => {
            if (!w.gBrowserInit?.delayedStartupFinished) { return setTimeout(check, 100); }
            const d = w.document;
            const box = d.getElementById("navigator-toolbox");
            done({
              popup: d.documentElement.hasAttribute("popup-window"),
              arcla: !!w.Arcla?._ready,
              toolboxPosition: w.getComputedStyle(box).position,
              toolboxWidth: box.getBoundingClientRect().width,
              windowWidth: w.innerWidth,
              bodyBackground: w.getComputedStyle(d.body).backgroundImage,
            });
            w.close();
          };
          check();
        """)
        assert popup["popup"] and not popup["arcla"], popup
        assert popup["toolboxPosition"] != "absolute" and abs(popup["toolboxWidth"] - popup["windowWidth"]) < 2, popup
        # Not Arcla's gradient, not even with other colours (its angle, e.g. "linear-gradient(155deg").
        assert arcla_background.split(",")[0] not in popup["bodyBackground"], (popup, arcla_background)
        m.wait("return [...Services.wm.getEnumerator('navigator:browser')].length == 1", what="popup closed")
        # Or the restored session would open the popup again.
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.label == 'Opener'), { animate: false })")

        step("10b. None of Firefox's own promos: its messaging system has no source, and shows no callout")
        # In Arcla's own defaults, which a build and a preview copy both take: the test launcher sets two of
        # these in every test profile itself, so the running browser alone would not show them missing.
        missing = [name for name in PROMO_PREFS if ARCLA_PREFS.get(name) is not False]
        assert not missing, f"not turned off in firefox-branding.js: {missing}"
        promos = m.js_async(PROMOS, PROMO_PREFS)
        assert "error" not in promos, promos
        # (Firefox's defaults have four sources, and dozens of messages from the one inside Firefox alone.)
        assert promos["sources"] == [] and promos["messages"] == 0, promos
        assert promos["prefs"] == [False] * len(promos["prefs"]), promos
        assert promos["shown"] == [], f"a promo of Firefox's is on screen: {promos}"
        # The same look at the window does see a callout when there is one: Firefox's own test callout,
        # handed straight to the part that draws it.
        assert promos["control"] and promos["after"] == [], f"the check for a callout sees none when one is shown: {promos}"

        step("10c. Full screen switches at once: no fade to black going in or coming out")
        fade = {name: ARCLA_PREFS.get(name) for name in FULLSCREEN_FADE_PREFS}
        assert fade == dict.fromkeys(FULLSCREEN_FADE_PREFS, "0 0"), f"not \"0 0\" in firefox-branding.js: {fade}"
        # What the running browser has as its defaults (Firefox's own are "200 200"): a build and a preview
        # copy take them from that file; with --inject the test profile is given them as user values instead.
        branch = "getBranch" if args.inject else "getDefaultBranch"
        running = m.js(f"return arguments[0].map(name => Services.prefs.{branch}('').getStringPref(name))", FULLSCREEN_FADE_PREFS)
        assert running == ["0 0", "0 0"], f"the running browser fades for {running} ms (fade out, fade in)"
    finally:
        close(proc, m)

    step("11. Restart: spaces, favorites and pinned rows come back")
    proc, m = start()
    try:
        m.wait("return gBrowser.tabs.length >= 9 && Arcla.spaces.length == 2", what="session restore")
        time.sleep(1.5)
        s = m.js(SIDEBAR)
        assert s["spaces"] == ["Personal", "Work"] and s["space"] == "Personal", s
        assert s["favorites"] == ["Mail", "Calendar", "Notes", "Music"], s
        assert s["pinned"] == ["Design System", "Roadmap", "Pull Requests"], s
        assert s["tabs"] == ["Reading List"], s
        assert "Tickets" in s["hidden"], s
        m.js("Arcla.stepSpace(1)")
        s = m.js(SIDEBAR)
        assert s["space"] == "Work" and s["mode"] == "dark" and "Tickets" in s["tabs"], s
        g = m.js("const g = gBrowser.tabGroups[0]; return g && [g.label, g.tabs.map(t => t.label), g.querySelector('.tab-group-label-container').getBoundingClientRect().height > 0]")
        assert g == ["New Folder", ["Tickets"], True], g
        shot(m, "after-restart")
    finally:
        close(proc, m)
        shutil.rmtree(profile, ignore_errors=True)
        server.shutdown()

    print(f"smoke test passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
