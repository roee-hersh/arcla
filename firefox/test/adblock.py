#!/usr/bin/env python3
"""The ad blocker (issue #79; docs/firefox-design.md, "Ad blocker"): uBlock Origin, shipped with Arcla.

  adblock.py BINARY [--out DIR]

BINARY is a built Arcla or a preview copy (firefox/test/preview.py), which have uBlock Origin in
distribution/extensions/; stock Firefox with --inject has not, so this script does not take --inject.

On a new profile: uBlock Origin is installed and on without anything being done, as an ordinary add-on
(in the profile, can be turned off, removed and updated), no tab opened for it; its button is in the
sidebar's top row beside the AI button, and opens its panel. A test page whose script comes from an ad
server (ad-balancer.net, in the filter lists inside the add-on) gets no script, and the request never
reaches the server. uBlock Origin's own switch for the site (its panel, opened in a tab for the test page's
tab, as on a phone) lets the same request through on that site and nowhere else. "Block Ads and
Trackers" in the sidebar's right-click menu turns it off everywhere and on again. After a restart it is
still there, with the site's exception. Removed, it stays removed after a restart, and the menu says so.

The filter lists are the ones inside the add-on: nothing is downloaded. Every name, ad-balancer.net
included, is this computer (network.dns.localDomains), served by a server of its own on 127.0.0.1;
launch() points uBlock Origin's list servers there too. The real mouse and keyboard are not used.
Screenshots go to DIR (default: test/out): adblock-*.png.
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

with open(os.path.join(os.path.dirname(HERE), "ublock.conf"), encoding="utf-8") as _f:
    UBLOCK = dict(re.findall(r"^(UBLOCK_\w+)=(\S+)", _f.read(), re.M))
ID = UBLOCK["UBLOCK_ID"]
BUTTON = "ublock0_raymondhill_net-browser-action"
AD_HOST = "ad-balancer.net"  # in Peter Lowe's list, one of the lists uBlock Origin starts with
SITE = "news.arcla-test.example"  # the site whose ads are let through
OTHER = "blog.arcla-test.example"  # another site, where they stay blocked
PORT = [0]
HITS = []  # (host, path) of every request the server got
HITS_LOCK = threading.Lock()

PAGE = """<!doctype html><meta charset=utf-8><title>Ad test</title>
<body style="font:16px system-ui;margin:48px;max-width:640px;color:#222">
<h1 style="font-size:26px">Autumn on the coast</h1>
<p>A made-up article on a made-up site. The box below is an ad slot: the ad's script comes from
ad-balancer.net, an ad server in uBlock Origin's lists.</p>
<div id=slot style="margin:24px 0;padding:28px;border-radius:12px;font:600 20px system-ui;text-align:center;
 background:#e7f6ea;color:#17622d;border:2px solid #9bd3a8">No ad: the request to ad-balancer.net was blocked</div>
<p>The article goes on here.</p>
<script src="http://%(ad)s:%(port)d/ads/banner.js" onerror="document.body.dataset.ad = 'blocked'"></script>
</body>"""

AD_SCRIPT = """document.body.dataset.ad = "loaded";
const slot = document.getElementById("slot");
slot.textContent = "AD: this banner came from ad-balancer.net";
slot.style.cssText += ";background:#fde7e4;color:#9a1c10;border-color:#f2a59b";
"""


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with HITS_LOCK:
            HITS.append(((self.headers.get("Host") or "").split(":")[0], self.path))
        if self.path.startswith("/ads/"):
            body, kind = AD_SCRIPT.encode(), "text/javascript"
        elif self.path.split("?")[0] in ("/", "/article"):
            body, kind = (PAGE % {"ad": AD_HOST, "port": PORT[0]}).encode(), "text/html; charset=utf-8"
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


ADDON = """
const done = arguments[arguments.length - 1];
const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
AddonManager.getAddonByID(arguments[0]).then(a => done(a && {
  version: a.version, active: a.isActive, disabled: a.userDisabled, scope: a.scope,
  location: a.location?.name ?? null, installedBy: a.installTelemetryInfo?.source ?? null,
  canDisable: !!(a.permissions & AddonManager.PERM_CAN_DISABLE),
  canUninstall: !!(a.permissions & AddonManager.PERM_CAN_UNINSTALL),
  canUpgrade: !!(a.permissions & AddonManager.PERM_CAN_UPGRADE),
  appProfile: a.scope == AddonManager.SCOPE_PROFILE,
  backgroundUpdates: a.applyBackgroundUpdates,
  signed: a.signedState,
}), e => done({ error: String(e) }));
"""

# Where the button is, against the sidebar's top row and the buttons beside it.
BUTTON_STATE = """
const id = arguments[0];
const b = document.getElementById(id);
const rect = e => { const r = e?.getBoundingClientRect(); return r && r.width ? [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)] : null; };
const side = document.getElementById("sidebar-main") || document.getElementById("sidebar-container");
return {
  exists: !!b,
  parent: b?.parentNode?.id ?? null,
  overflowed: b?.getAttribute("overflowedItem") ?? null,
  visible: !!b && b.checkVisibility() && getComputedStyle(b).visibility != "hidden",
  button: rect(b), ai: rect(document.getElementById("arcla-ai-button")),
  sidebarButton: rect(document.getElementById("sidebar-button")),
  sidebar: rect(side), urlbar: rect(document.getElementById("urlbar-container")),
  back: rect(document.getElementById("back-button")), forward: rect(document.getElementById("forward-button")),
  reload: rect(document.getElementById("stop-reload-button")),
  placement: CustomizableUI.getPlacementOfWidget(id)?.area ?? null,
};
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    PORT[0] = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site, other = f"http://{SITE}:{PORT[0]}/article", f"http://{OTHER}:{PORT[0]}/article"
    prefs = {"network.dns.localDomains": ",".join([AD_HOST, SITE, OTHER])}
    profile = tempfile.mkdtemp(prefix="arcla-adblock-")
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

    def shot(m, tag):
        m.chrome()
        m.screenshot(os.path.join(args.out, f"adblock-{n['step']:02d}-{tag}.png"))

    def addon(m):
        m.chrome()
        return m.js_async(ADDON, ID)

    def ad_hits():
        with HITS_LOCK:
            return sum(1 for host, path in HITS if host == AD_HOST)

    def to_selected_tab(m):
        """Marionette's content context on the selected tab (Marionette names tabs by handles of its own)."""
        m.chrome()
        url = m.js("return gBrowser.selectedBrowser.currentURI.spec")
        bid = m.js("return String(gBrowser.selectedBrowser.browserId)")
        m.content()
        handles = m.send("WebDriver:GetWindowHandles")
        for handle in ([bid] if bid in handles else []) + handles:
            m.send("WebDriver:SwitchToWindow", {"handle": handle, "focus": False})
            if m.js("return location.href") == url:
                return
        raise AssertionError(f"no handle for the selected tab, {url}")

    loads = [0]

    def load(m, url):
        """Load the test page in the selected tab; return (what the page says, requests to the ad server)."""
        before = ad_hits()
        loads[0] += 1
        url = f"{url}?load={loads[0]}"  # an address no other tab has, restored ones included
        m.chrome()
        m.js("""const [url] = arguments;
          gBrowser.selectedBrowser.fixupAndLoadURIString(url, {
            triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });""", url)
        m.wait("""const b = gBrowser.selectedBrowser;
          return b.currentURI.spec == arguments[0] && !b.webProgress.isLoadingDocument;""", url, what=f"{url} loaded")
        to_selected_tab(m)
        try:
            # The ad's script either runs ("loaded") or fails to load ("blocked", its onerror).
            state = m.wait("return document.readyState == 'complete' && document.body.dataset.ad", what=f"the ad slot on {url}")
        except AssertionError as e:
            state = str(e)
        m.chrome()
        return state, ad_hits() - before

    def load_until_blocked(m, url, seconds=30):
        """Once turned on again it reads its filter lists first: the page is loaded until it is blocked."""
        deadline = time.time() + seconds
        while True:
            state, hits = load(m, url)
            if state == "blocked" or time.time() > deadline:
                return state, hits
            time.sleep(1)

    def started(m):
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished && !!window.Arcla?._ready", what="startup")

    def wait_addon(m, active, what):
        deadline = time.time() + 30
        while True:
            a = addon(m)
            if a and a.get("active") == active:
                return a
            if time.time() > deadline:
                check(False, f"{what}: {a}")
                return a
            time.sleep(0.3)

    def wait_button(m):
        try:
            m.wait("""const s = (() => {""" + BUTTON_STATE + """})();
              return s.visible && s.parent == 'nav-bar-customization-target' && s.button;""", BUTTON,
                   timeout=20, what="uBlock Origin's button in the top row")
        except AssertionError as e:
            check(False, str(e))
        return m.js(BUTTON_STATE, BUTTON)

    def menu_item(m):
        """Open the sidebar's right-click menu and read the ad blocker's item, then close the menu."""
        m.chrome()
        m.js("""const menu = document.getElementById("arcla-sidebar-menu");
          menu.openPopup(document.getElementById("sidebar-main") || document.getElementById("sidebar-container"),
                         "overlap", 20, 300, true);""")
        try:
            m.wait('return document.getElementById("arcla-sidebar-menu").state == "open"', what="the sidebar menu")
        except AssertionError as e:
            check(False, str(e))
        time.sleep(0.6)  # the item asks the add-on manager, which answers a moment later
        item = m.js("""const i = document.getElementById("arcla-sidebar-adblock");
          return i && { label: i.getAttribute("label"), checked: i.hasAttribute("checked"), disabled: i.disabled,
                        type: i.getAttribute("type") };""")
        return item

    def close_menu(m):
        m.js('document.getElementById("arcla-sidebar-menu").hidePopup()')

    def command_menu_item(m):
        m.js('document.getElementById("arcla-sidebar-adblock").doCommand()')
        close_menu(m)

    proc = m = None
    try:
        step("A new profile: uBlock Origin is there and on, without anything installed by hand")
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        started(m)
        a = wait_addon(m, True, "uBlock Origin is not on in a new profile")
        print("   ", json.dumps(a), flush=True)
        if not check(a and not a.get("error"), f"uBlock Origin is not installed in a new profile: {a}"):
            raise SystemExit("\nuBlock Origin is not installed: is there distribution/extensions/"
                             f"{ID}.xpi beside the program? (a preview copy or a build, not --inject)")
        check(a["version"] == UBLOCK["UBLOCK_VERSION"], f"version {a['version']}, pinned {UBLOCK['UBLOCK_VERSION']}")
        check(a["appProfile"] and a["installedBy"] == "distribution",
              f"installed into the profile from distribution/: scope {a['scope']}, from {a['installedBy']}")
        check(a["canDisable"] and a["canUninstall"], f"can be turned off and removed like any add-on: {a}")
        check(a["canUpgrade"] and a["backgroundUpdates"] != 0, f"updates itself from addons.mozilla.org: {a}")
        check(a["signed"] >= 2, f"signed by Mozilla (signedState {a['signed']})")
        tabs = m.js("return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec)")
        check(not any(t.startswith("moz-extension:") for t in tabs), f"no tab opened for it: {tabs}")

        step("Its button is in the sidebar's top row, before the AI and sidebar buttons, not in the extensions panel")
        s = wait_button(m)
        print("   ", json.dumps(s), flush=True)
        # Before the leftmost of the AI and sidebar buttons: the AI button on Windows and Linux; on macOS the
        # AI button comes after the sidebar button, so there it is the sidebar button.
        first = "ai" if s["ai"] and s["sidebarButton"] and s["ai"][0] < s["sidebarButton"][0] else "sidebarButton"
        if s["button"] and s["sidebar"] and s["urlbar"]:
            check(s["button"][3] <= s["urlbar"][1] and s["button"][0] >= s["sidebar"][0] and s["button"][2] <= s["sidebar"][2],
                  f"the button is in the sidebar above the address: {s}")
            for name in ("ai", "sidebarButton", "back", "forward", "reload"):
                r = s[name]
                if r:
                    b = s["button"]
                    check(r[2] <= b[0] or b[2] <= r[0] or r[3] <= b[1] or b[3] <= r[1], f"the button overlaps {name}: {s}")
            check(abs(s["button"][1] - s[first][1]) <= 1 and 0 <= s[first][0] - s["button"][2] <= 4,
                  f"the button is right before the {first} button: {s}")
        check(s["placement"] == "nav-bar" and s["overflowed"] is None, f"still the toolbar's, not moved to the extensions panel: {s}")
        shot(m, "button")

        def beside(s, other, what):
            b, o = s["button"], s[other]
            check(b and o and abs(b[1] - o[1]) <= 1 and min(abs(b[2] - o[0]), abs(o[2] - b[0])) <= 4
                  and (o[2] <= b[0] or b[2] <= o[0]), f"{what}: {s}")

        # With the sidebar hidden the row's buttons float over the page, the AI button after the sidebar button.
        m.js("Arcla.toggleSidebar()")
        m.wait("return document.documentElement.getAttribute('arcla-sidebar') == 'hidden'", what="sidebar hidden")
        time.sleep(0.5)
        beside(m.js(BUTTON_STATE, BUTTON), "ai", "with the sidebar hidden the button is beside the AI button")
        shot(m, "sidebar-hidden")
        m.js("Arcla.toggleSidebar()")
        m.wait("return document.documentElement.getAttribute('arcla-sidebar') != 'hidden'", what="sidebar shown")
        # A space without AI has no AI button: the ad blocker's takes its place, beside the sidebar button.
        m.js("document.documentElement.setAttribute('arcla-ai-off', '')")
        time.sleep(0.5)
        beside(m.js(BUTTON_STATE, BUTTON), "sidebarButton", "with no AI button the button is beside the sidebar button")
        m.js("document.documentElement.removeAttribute('arcla-ai-off')")
        time.sleep(0.3)
        beside(m.js(BUTTON_STATE, BUTTON), first, "back beside the same button")
        # Firefox's overflow check runs again when the window changes size: the button must stay.
        m.js("window.resizeTo(1100, 800)")
        time.sleep(1)
        m.js("window.resizeTo(1440, 900)")
        time.sleep(1)
        s = m.js(BUTTON_STATE, BUTTON)
        check(s["parent"] == "nav-bar-customization-target" and s["visible"], f"the button after the window was resized: {s}")

        step("A page with an ad: the ad server's script is blocked and never requested")
        state, hits = load(m, site)
        check(state == "blocked" and hits == 0, f"on {SITE}: the page says {state}, {hits} request(s) to {AD_HOST}")
        shot(m, "blocked")

        step("Its button opens uBlock Origin's panel")
        m.chrome()
        # A click as from the mouse, on the middle of the button.
        m.js("""const r = document.getElementById(arguments[0]).getBoundingClientRect();
          const x = r.left + r.width / 2, y = r.top + r.height / 2;
          window.synthesizeMouseEvent("mousedown", x, y, { button: 0, clickCount: 1, buttons: 1 }, {});
          window.synthesizeMouseEvent("mouseup", x, y, { button: 0, clickCount: 1, buttons: 0 }, {});""", BUTTON)
        try:
            m.wait("""const p = document.querySelector(".webextension-popup-browser");
              const panel = p?.closest("panel");
              return panel?.state == "open" && p.getBoundingClientRect().height > 100
                && p.currentURI.spec.endsWith("/popup-fenix.html");""", what="uBlock Origin's panel")
        except AssertionError as e:
            check(False, str(e))
        time.sleep(1.5)
        shot(m, "panel")
        m.js("""for (const p of document.querySelectorAll("panel")) { if (p.state == "open") p.hidePopup(); }""")

        step("uBlock Origin's switch for this site: the same request goes through here, and only here")
        tab_id = m.js("""const { ExtensionParent } = ChromeUtils.importESModule("resource://gre/modules/ExtensionParent.sys.mjs");
          return ExtensionParent.apiManager.global.tabTracker.getId(gBrowser.selectedTab);""")
        host = m.js("return WebExtensionPolicy.getByID(arguments[0]).mozExtensionHostname", ID)
        page_tab = m.js("return gBrowser.tabs.indexOf(gBrowser.selectedTab)")
        m.js("""const [url] = arguments;
          gBrowser.selectedTab = gBrowser.addTab(url, { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });""",
             f"moz-extension://{host}/popup-fenix.html?tabId={tab_id}")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec.startsWith('moz-extension:') && !gBrowser.selectedBrowser.webProgress.isLoadingDocument",
               what="uBlock Origin's panel in a tab")
        to_selected_tab(m)
        try:
            m.wait("const s = document.getElementById('switch'); return s && !!s.offsetWidth", what="the panel's switch")
            time.sleep(1)  # it reads the tab's state from uBlock Origin first
            before = m.js("return document.body.classList.contains('off')")
            m.js("document.getElementById('switch').click()")
            m.wait("return document.body.classList.contains('off')", what="the switch turned off for the site")
            check(not before, "the switch was already off before it was clicked")
        except AssertionError as e:
            check(False, str(e))
        m.chrome()
        m.js("gBrowser.removeTab(gBrowser.selectedTab); gBrowser.selectedTab = gBrowser.tabs[arguments[0]];", page_tab)
        state, hits = load(m, site)
        check(state == "loaded" and hits == 1, f"on {SITE} with the switch off: the page says {state}, {hits} request(s) to {AD_HOST}")
        shot(m, "allowed-on-site")
        state, hits = load(m, other)
        check(state == "blocked" and hits == 0, f"on {OTHER}, another site: the page says {state}, {hits} request(s) to {AD_HOST}")

        step("The sidebar's right-click menu: \"Block Ads and Trackers\" is ticked; unticked, nothing is blocked")
        item = menu_item(m)
        check(item and item["checked"] and not item["disabled"] and item["type"] == "checkbox",
              f"the menu item: {item}")
        shot(m, "menu")
        command_menu_item(m)
        wait_addon(m, False, "uBlock Origin is still on after the menu turned it off")
        state, hits = load(m, other)
        check(state == "loaded" and hits == 1, f"on {OTHER} with it off: the page says {state}, {hits} request(s)")
        s = m.js(BUTTON_STATE, BUTTON)
        check(not s["exists"], f"no button while it is off: {s}")
        item = menu_item(m)
        check(item and not item["checked"] and not item["disabled"], f"the menu item while it is off: {item}")

        step("Ticked again: it blocks again, and its button is back")
        command_menu_item(m)
        wait_addon(m, True, "uBlock Origin is still off after the menu turned it on")
        wait_button(m)
        m.js("window.resizeTo(1100, 800)")
        time.sleep(1)
        m.js("window.resizeTo(1440, 900)")
        time.sleep(1)
        s = m.js(BUTTON_STATE, BUTTON)
        check(s["parent"] == "nav-bar-customization-target" and s["visible"], f"the button, back from the extensions panel, after a resize: {s}")
        state, hits = load_until_blocked(m, other)
        check(state == "blocked" and hits == 0, f"on {OTHER} with it on again: the page says {state}, {hits} request(s)")
        close(proc, m)
        proc = m = None

        step("After a restart: still there and on, the button in place, the site's exception kept")
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        started(m)
        a = wait_addon(m, True, "uBlock Origin is not on after a restart")
        check(a and a.get("version") == UBLOCK["UBLOCK_VERSION"], f"after a restart: {a}")
        s = wait_button(m)
        check(s["visible"] and s["placement"] == "nav-bar", f"the button after a restart: {s}")
        state, hits = load(m, other)
        check(state == "blocked" and hits == 0, f"on {OTHER} after a restart: the page says {state}, {hits} request(s)")
        state, hits = load(m, site)
        check(state == "loaded" and hits == 1, f"on {SITE}, still let through after a restart: the page says {state}, {hits} request(s)")
        shot(m, "restart")

        step("Removed like any add-on: it stays removed after a restart, and the menu says so")
        m.js_async("""const done = arguments[arguments.length - 1];
          const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
          AddonManager.getAddonByID(arguments[0]).then(a => a.uninstall()).then(() => done(true), e => done(String(e)));""", ID)
        close(proc, m)
        proc = m = None
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
        started(m)
        time.sleep(2)
        a = addon(m)
        check(a is None, f"uBlock Origin came back after it was removed: {a}")
        item = menu_item(m)
        check(item and item["disabled"] and not item["checked"] and "removed" in item["label"], f"the menu item once it is removed: {item}")
        close_menu(m)
        state, hits = load(m, other)
        check(state == "loaded" and hits == 1, f"on {OTHER} with it removed: the page says {state}, {hits} request(s)")
    finally:
        if m:
            close(proc, m)
        server.shutdown()
        shutil.rmtree(profile, ignore_errors=True)

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nall ad blocker steps pass")


if __name__ == "__main__":
    main()
