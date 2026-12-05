#!/usr/bin/env python3
"""Empty folders and GitHub folders, against a fake GitHub served from this script.

  github.py BINARY [--inject] [--out DIR] [--width W] [--sidebar S]

Nothing here talks to github.com: the browser's arcla.github.base preference points the folders at
a local server that answers the way github.com does (see FakeGitHub): the JSON form of /pulls, the
older HTML form, 404 while not signed in (no session cookie), 500 when told to fail, and the HTML
list of /issues/assigned. Signing in is visiting its /login page, which sets the session cookie, so
the run also shows that the browser's own cookies go with the folder's requests.

Clicks, drags and menus are synthesized inside the browser (see drag.py); the real mouse and
keyboard are not used. Screenshots of each state go to DIR (default test/out) as github-NN-*.png.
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
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close, powershell  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402
from drag import Drag  # noqa: E402
from e2e import CENTER, CLICK, PAGE  # noqa: E402


class FakeGitHub:
    """What the fake site holds: pull requests (newest change first), issues, and how it answers."""

    def __init__(self):
        self.lock = threading.Lock()
        self.mode = "json"  # "json" answers JSON when asked for it; "html" never does; "fail" is a 500
        self.requests = []  # (path, q, cookie, accept)
        self.prs = []
        self.issues = []
        self.merged = []  # pull requests merged lately, for an is:merged search
        self.delay = 0  # seconds each list takes to answer

    def pr(self, repo, number, title, roles=("assignee",), draft=False, author="octo", updated=""):
        return {"repo": repo, "number": number, "title": title, "roles": set(roles), "draft": draft,
                "author": author, "updated": updated}

    def matches(self, item, q):
        """A small reading of GitHub's search: the parts the folder sends."""
        words = q.replace("(", " ").replace(")", " ").split()
        if "draft:false" in words and item.get("draft"):
            return False
        for w in words:
            if w.startswith("-repo:") and item["repo"] == w[6:]:
                return False
        roles = {"author:@me": "author", "assignee:@me": "assignee", "user-review-requested:@me": "review"}
        wanted = {roles[w] for w in words if w in roles}
        for w in words:
            if w.startswith("repo:") and item["repo"] != w[5:]:
                return False
        return not wanted or bool(wanted & item["roles"])


# How GitHub's lists say that they are empty.
EMPTY = "<div class='blankslate'><h3>No results matched your search.</h3></div>"


def make_handler(gh):
    class Handler(http.server.BaseHTTPRequestHandler):
        def send(self, status, body, ctype="text/html; charset=utf-8", headers=()):
            body = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(url.query).get("q", [""])[0]
            cookie = self.headers.get("Cookie") or ""
            signed_in = "user_session=ok" in cookie
            if url.path == "/ask":
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="Sign in"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if url.path == "/favicon.ico":
                return self.send(404, "")
            if url.path == "/login" and gh.mode == "expired":
                return self.send(200, "<!doctype html><title>Sign in to GitHub</title><form>Sign in</form>")
            if url.path == "/login":
                # Signing in: the session cookie, as github.com sets it (not readable by scripts).
                return self.send(200, "<!doctype html><title>Sign in to GitHub</title><h1>Signed in</h1>",
                                 headers=[("Set-Cookie", "user_session=ok; Path=/; HttpOnly; SameSite=Lax")])
            if url.path in ("/pulls", "/issues/assigned"):
                with gh.lock:
                    gh.requests.append((url.path, q, cookie, self.headers.get("Accept")))
                    mode = gh.mode
                    pool = gh.merged if "is:merged" in q.split() else gh.prs if url.path == "/pulls" else gh.issues
                    items = [i for i in pool if gh.matches(i, q)]
                if gh.delay:
                    time.sleep(gh.delay)
                if mode == "elsewhere":
                    # A company's sign-on page on another site (127.0.0.1 is not localhost), answering 200.
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/login")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if mode == "unknown":
                    return self.send(200, "<!doctype html><title>Notice</title><h1>Something new</h1>")
                if mode == "fields":
                    return self.send(200, json.dumps({"payload": {"pullsDashboardSurfaceContentRoute": {"results": [{"other": 1}]}}}),
                                     "application/json")
                if mode == "expired":
                    # An ended session: github.com sends the request to its sign-in page.
                    self.send_response(302)
                    self.send_header("Location", "/login?return_to=" + urllib.parse.quote(self.path))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if not signed_in:
                    return self.send(404, "<title>Page not found</title>")
                if mode == "fail":
                    return self.send(500, "<title>Server error</title>")
                if url.path == "/pulls" and mode == "json" and "application/json" in (self.headers.get("Accept") or ""):
                    results = [{"repoNameWithOwner": i["repo"], "number": i["number"], "title": i["title"],
                                "author": {"displayLogin": i["author"]},
                                "permalink": f"/{i['repo']}/pull/{i['number']}",
                                "isDraft": i["draft"], "state": "MERGED" if i in gh.merged else "OPEN"} for i in items]
                    return self.send(200, json.dumps({"payload": {"pullsDashboardSurfaceContentRoute": {"results": results}}}),
                                     "application/json")
                if url.path == "/pulls":
                    rows = "".join(
                        f"<div id='issue_{n}' class='js-issue-row'><svg class='octicon {'octicon-git-pull-request-draft' if i['draft'] else 'octicon-git-pull-request'}'></svg>"
                        f"<a class='muted' href='/{i['repo']}'>{i['repo']}</a>"
                        f"<a id='issue_{n}_link' href='/{i['repo']}/pull/{i['number']}'>{i['title']}</a>"
                        f"<span class='opened-by'>#{i['number']} opened by <a href='/{i['author']}'>{i['author']}</a></span>"
                        f"<relative-time datetime='{i['updated']}'></relative-time></div>"
                        for n, i in enumerate(items))
                    return self.send(200, f"<!doctype html><title>Pull requests</title>{rows or EMPTY}")
                rows = "".join(
                    f"<li><a data-testid='issue-listitem-title-link' href='/{i['repo']}/issues/{i['number']}'>{i['title']}</a>"
                    f"<a data-testid='author-filter-link'><img alt=''>{i['author']}</a>"
                    f"<relative-time datetime='{i['updated']}'></relative-time></li>"
                    for i in items)
                return self.send(200, f"<!doctype html><title>Issues</title><ul>{rows}</ul>{'' if rows else EMPTY}")
            parts = url.path.strip("/").split("/")
            if len(parts) == 4 and parts[2] in ("pull", "issues"):
                return self.send(200, f"<!doctype html><title>{parts[0]}/{parts[1]} #{parts[3]}</title><h1>{url.path}</h1>")
            title = urllib.parse.unquote(url.path.strip("/")) or "Home"
            return self.send(200, f"<!doctype html><title>{title}</title><h1>{title}</h1>")

        def log_message(self, *args):
            pass

    return Handler


# Firefox draws its menus in windows of their own, which a Marionette screenshot (the page of the
# browser window) leaves out. On Windows this asks each window of the browser started on the profile
# for its own pixels (PrintWindow, which works while other windows cover it, without bringing it
# forward) and puts the menus over the main window where they are on screen.
_WINDOWS_WITH_MENUS = r"""
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Collections.Generic; using System.Runtime.InteropServices;
public class ArclaShot {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public struct RECT { public int L, T, R, B; }
  public static List<IntPtr> Of(uint[] pids) {
    var list = new List<IntPtr>();
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (Array.IndexOf(pids, p) >= 0 && IsWindowVisible(h)) list.Add(h); return true; }, IntPtr.Zero);
    return list;
  }
  public static IntPtr Largest(List<IntPtr> list) {
    IntPtr best = IntPtr.Zero; long area = 0;
    foreach (var h in list) { RECT r; GetWindowRect(h, out r); long a = (long)(r.R - r.L) * (r.B - r.T); if (a > area) { area = a; best = h; } }
    return best;
  }
}
"@
[void][ArclaShot]::SetProcessDPIAware()
$leaf = $args[0]
# (On Windows Firefox starts through a launcher process: both have the profile on their command line.)
$ids = [uint32[]]@(Get-CimInstance Win32_Process -Filter "Name='firefox.exe'" | Where-Object { $_.CommandLine -like "*$leaf*" -and $_.CommandLine -notlike "*-contentproc*" } | ForEach-Object { $_.ProcessId })
$wins = [ArclaShot]::Of($ids)
# The browser window is the largest of them.
$main = [ArclaShot]::Largest($wins)
if ($main -eq [IntPtr]::Zero) { exit 1 }
$m = New-Object ArclaShot+RECT; [void][ArclaShot]::GetWindowRect($main, [ref]$m)
$canvas = New-Object System.Drawing.Bitmap ($m.R - $m.L), ($m.B - $m.T)
$g = [System.Drawing.Graphics]::FromImage($canvas)
$draw = {
  param($h)
  $r = New-Object ArclaShot+RECT; [void][ArclaShot]::GetWindowRect($h, [ref]$r)
  if ($r.R - $r.L -le 0 -or $r.B - $r.T -le 0) { return }
  $b = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
  $bg = [System.Drawing.Graphics]::FromImage($b); $dc = $bg.GetHdc()
  [void][ArclaShot]::PrintWindow($h, $dc, 2); $bg.ReleaseHdc($dc); $bg.Dispose()
  $g.DrawImage($b, $r.L - $m.L, $r.T - $m.T)
  $b.Dispose()
}
& $draw $main
# Bottom of the stack first: EnumWindows lists the topmost first.
for ($i = $wins.Count - 1; $i -ge 0; $i--) { if ($wins[$i] -ne $main) { & $draw $wins[$i] } }
$canvas.Save($args[1], [System.Drawing.Imaging.ImageFormat]::Png)
"""


def shot_with_menus(profile, path):
    """A picture of the browser window with its open menus. False where that cannot be done."""
    if sys.platform != "win32":
        return False
    if os.path.exists(path):
        os.remove(path)
    ok = powershell(_WINDOWS_WITH_MENUS, os.path.basename(profile.rstrip("\\/")), path).returncode == 0
    return ok and os.path.exists(path)


HOVERED = "return gBrowser.tabs.filter(t => t.matches(':hover')).map(t => t.label)"
ROWS = """
  // The rows of a folder as drawn: [label, kind, dot, selected, pending], and the folder's count.
  const g = gBrowser.tabGroups.find(g => g.label == arguments[0]);
  if (!g) return null;
  const drawn = e => e.getBoundingClientRect().height > 0;
  const label = g.querySelector('.tab-group-label');
  return {
    rows: g.tabs.filter(drawn).map(t => [t.label, t.hasAttribute('arcla-gh-signin') ? 'signin' : t.getAttribute('arcla-gh') || 'tab',
      t.hasAttribute('arcla-gh-new') && getComputedStyle(t.querySelector('.tab-content'), '::after').content != 'none', t.selected, t.hasAttribute('pending')]),
    count: getComputedStyle(label, '::after').content,
    holders: g.tabs.filter(t => t.hasAttribute('arcla-folder-holder')).length,
    hiddenHolders: g.tabs.filter(t => t.hasAttribute('arcla-folder-holder') && t.hidden && !drawn(t)).length,
    github: g.getAttribute('arcla-github'),
    shown: drawn(g.querySelector('.tab-group-label-container')),
  };
"""
# A row's icon: its state, colour and shape, and the four state colours as drawn.
ICON = """
  const tab = gBrowser.tabs.find(t => t.label == arguments[0] && !t.hidden);
  const after = getComputedStyle(tab.querySelector('.tab-icon-stack'), '::after');
  const probe = document.createElement('div');
  document.documentElement.append(probe);
  const want = {};
  for (const k of ['open', 'draft', 'merged', 'closed']) { probe.style.color = 'var(--arcla-gh-' + k + ')'; want[k] = getComputedStyle(probe).color; }
  probe.remove();
  return { state: tab.getAttribute('arcla-gh-state'), color: after.backgroundColor, mask: decodeURIComponent(after.maskImage), want };
"""
# Contrast of the four state colours against both ends of the sidebar's colour, for every colour of
# space in light and dark (WCAG contrast ratio).
CONTRAST = """
  const lum = c => {
    const [r, g, b] = c.match(/[\d.]+/g).slice(0, 3).map(Number).map(v => v / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const probe = document.createElement('div');
  document.documentElement.append(probe);
  const color = v => { probe.style.color = v; return getComputedStyle(probe).color; };
  const sp = Arcla.activeSpace;
  const saved = [sp.color, sp.mode, sp.theme];
  const out = [];
  for (const t of Arcla.THEMES) for (const mode of ['light', 'dark']) {
    sp.color = t.id; sp.mode = mode; sp.theme = null; Arcla.applyTheme();
    for (const end of ['--arcla-bg1', '--arcla-bg2']) {
      const bg = color('var(' + end + ')');
      for (const k of ['open', 'draft', 'merged', 'closed']) {
        const r = ratio(color('var(--arcla-gh-' + k + ')'), bg);
        if (r < 3) out.push([t.id, mode, end, k, Math.round(r * 100) / 100]);
      }
    }
  }
  [sp.color, sp.mode, sp.theme] = saved; Arcla.applyTheme();
  probe.remove();
  return out;
"""
STATE = "const g = gBrowser.tabGroups.find(g => g.label == arguments[0]); return g && Arcla.ghState[g.id];"
MENU_ITEMS = """
  const menu = document.getElementById(arguments[0]);
  return [...menu.children].filter(i => i.localName != 'menuseparator' && !i.hidden).map(i => [i.id, i.getAttribute('label'), i.getAttribute('checked') == 'true', i.getAttribute('disabled') == 'true']);
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--width", type=int, default=1457)
    ap.add_argument("--sidebar", type=int, default=348)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    gh = FakeGitHub()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(gh))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://localhost:{server.server_port}"
    profile = tempfile.mkdtemp(prefix="arcla-github-")
    prefs = dict(ARCLA_PREFS) if args.inject else {}
    prefs["arcla.github.base"] = base
    problems = []
    n = {"step": 0}

    def start():
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile, width=args.width)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready", what="Arcla interface")
            m.js("document.documentElement.removeAttribute('remotecontrol')")
            m.js("document.getElementById('sidebar-container').style.width = arguments[0] + 'px'", args.sidebar)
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

    def shot(m, tag, menus=False):
        time.sleep(0.5)
        path = os.path.join(args.out, f"github-{n['step']:02d}-{tag}.png")
        if not (menus and shot_with_menus(profile, path)):
            m.screenshot(path)

    def click(m, kind, label, button=0):
        p = m.js(CENTER, kind, label)
        assert p, f"nothing on screen for {kind} {label!r}"
        m.js(CLICK, p[0], p[1], button)
        time.sleep(0.5)
        if button == 0:
            # Off the sidebar again: a row under the pointer shows its close button instead of its dot.
            m.js("window.synthesizeMouseEvent('mousemove', window.innerWidth - 200, window.innerHeight - 200, {}, {})")
            time.sleep(0.2)

    def open_page(m, title):
        m.js("""
          gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0]);
        """, PAGE % (title, title))
        m.wait("return gBrowser.selectedTab.label == arguments[0]", title, what=f"page {title}")

    def menu_open(m, popup_id, how):
        """Open a menu by a right-click (how = (kind, label)) and wait for it."""
        click(m, how[0], how[1], button=2)
        m.wait("return document.getElementById(arguments[0]).state == 'open'", popup_id, what=f"menu {popup_id}")
        time.sleep(0.3)

    def activate(m, popup_id, item_id):
        """Choose a menu item; one in a submenu is chosen from the submenu, opened first."""
        m.js("""
          const item = document.getElementById(arguments[1]);
          const popup = item.parentNode;
          if (popup.id != arguments[0]) {
            popup.parentNode.open = true;
          }
        """, popup_id, item_id)
        m.wait("return document.getElementById(arguments[0]).parentNode.state == 'open'", item_id, what=f"menu of {item_id}")
        m.js("document.getElementById(arguments[0]).parentNode.activateItem(document.getElementById(arguments[0]))", item_id)
        time.sleep(0.4)
        m.js("for (const p of document.querySelectorAll('menupopup')) if (p.state == 'open') p.hidePopup();")
        time.sleep(0.3)

    def refreshed(m, folder, action):
        """Run `action` (a script) and wait for the folder's next refresh to finish."""
        m.js("""
          const g = gBrowser.tabGroups.find(g => g.label == arguments[0]);
          window._ghDone = null;
          g.addEventListener('ArclaGitHubRefreshed', e => { window._ghDone = e.detail.status; }, { once: true });
        """, folder)
        m.js(action, folder)
        return m.wait("return window._ghDone", what=f"refresh of {folder}")

    def rows(m, folder):
        return m.js(ROWS, folder)

    def last_query(path="/pulls"):
        with gh.lock:
            return [q for p, q, *_ in gh.requests if p == path][-1]

    def drag(m, kind, label, goal_script):
        x, y = m.js(CENTER, kind, label, True)
        with Drag(m, x, y) as d:
            time.sleep(0.2)
            gx, gy = m.js(goal_script)
            d.to(x, gy, steps=10)
            time.sleep(0.6)
            seen = m.js("return { lit: [...gBrowser.tabGroups].filter(g => g.hasAttribute('arcla-drop-into')).map(g => g.label) }")
            d.drop()
        time.sleep(0.6)
        return seen

    FIX = gh.pr("acme/web", 41, "Fix sidebar width when it is resized", updated="2026-11-29T08:00:00Z")
    MAC = gh.pr("acme/web", 40, "Add the Mac preview script", roles=("review",), updated="2026-11-29T09:00:00Z")
    LOOK = gh.pr("acme/api", 12, "Space look: colour or theme", roles=(), updated="2026-11-29T07:00:00Z")
    DROP = gh.pr("acme/api", 11, "Drop tabs into folders", updated="2026-11-27T09:00:00Z")
    gh.prs = [MAC, FIX, LOOK, DROP]
    gh.issues = [
        {"repo": "acme/web", "number": 7, "title": "Sidebar flickers on resize", "roles": {"assignee"}, "author": "mona", "updated": "2026-11-29T08:00:00Z"},
    ]

    proc, m = start()
    try:
        # ------------------------------------------------------------------ empty folders
        step("The folder button makes an empty folder, its name ready to type")
        open_page(m, "Alpha")
        open_page(m, "Bravo")
        click(m, "sel", "#arcla-new-folder")
        r = rows(m, "New Folder")
        check(r and r["shown"] and r["rows"] == [] and r["holders"] == 1 and r["hiddenHolders"] == 1,
              f"the new folder is not empty with one hidden holder: {r}")
        edit = m.js("""
          const i = document.activeElement;
          const name = gBrowser.tabGroups[0].querySelector('.tab-group-label-container').getBoundingClientRect();
          const div = document.getElementById('arcla-divider').getBoundingClientRect();
          return { focused: i?.classList.contains('arcla-folder-name'), value: i?.value,
                   selected: i ? i.selectionEnd - i.selectionStart : 0, above: name.bottom <= div.top,
                   selectedTab: gBrowser.selectedTab.label, alphaGroup: !!gBrowser.tabs.find(t => t.label == 'Alpha').group,
                   bravoGroup: !!gBrowser.tabs.find(t => t.label == 'Bravo').group };
        """)
        check(edit["focused"] and edit["value"] == "New Folder" and edit["selected"] == len("New Folder"),
              f"the folder's name is not ready to type: {edit}")
        check(edit["above"], f"the new folder is not above the divider: {edit}")
        check(not edit["alphaGroup"] and not edit["bravoGroup"] and edit["selectedTab"] == "Bravo",
              f"a tab moved into the new folder or the selection changed: {edit}")
        check(not m.js("return gBrowser.tabs.some(t => !t.hidden && t.hasAttribute('arcla-folder-holder'))"),
              "the new folder's holder is counted among the tabs")
        shot(m, "empty-folder-name")
        m.js("""
          const i = document.activeElement;
          i.value = 'Reading';
          i.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        """)
        time.sleep(0.3)
        check(m.js("return gBrowser.tabGroups.map(g => g.label)") == ["Reading"], "the typed name was not kept")
        shot(m, "empty-folder")

        step("The holder is never selected or shown, also when tabs close around it")
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.label == 'Bravo'), { animate: false })")
        time.sleep(0.5)
        sel = m.js("return [gBrowser.selectedTab.label, gBrowser.selectedTab.hasAttribute('arcla-folder-holder')]")
        check(not sel[1], f"the holder was selected: {sel}")
        check(m.js("return gBrowser.visibleTabs.some(t => t.hasAttribute('arcla-folder-holder'))") is False,
              "the holder is among Firefox's visible tabs")

        step("Drag a tab into the empty folder: it goes in and the holder goes")
        seen = drag(m, "tab", "Alpha", "const r = gBrowser.tabGroups[0].querySelector('.tab-group-label-container').getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2];")
        check("Reading" in seen["lit"], f"the empty folder was not lit while the tab was over it: {seen}")
        r = rows(m, "Reading")
        check(r["rows"] and r["rows"][0][0] == "Alpha" and r["holders"] == 0, f"after the drop the folder holds {r}")
        shot(m, "into-empty-folder")

        step("Remove the last tab from the folder: the folder stays, empty")
        m.js("gBrowser.ungroupTab(gBrowser.tabs.find(t => t.label == 'Alpha'))")
        time.sleep(0.5)
        r = rows(m, "Reading")
        check(r and r["rows"] == [] and r["holders"] == 1 and r["shown"], f"after its last tab left the folder is {r}")
        m.js("gBrowser.tabGroups[0].addTabs([gBrowser.tabs.find(t => t.label == 'Alpha')])")
        time.sleep(0.3)
        check(rows(m, "Reading")["holders"] == 0, "the holder stayed with a tab in the folder")
        # Alpha is the only tab on screen: closing it leaves nothing but the holder to show.
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.label == 'Alpha'), { animate: false })")
        time.sleep(0.8)
        r = rows(m, "Reading")
        check(r and r["rows"] == [] and r["holders"] == 1 and r["hiddenHolders"] == 1, f"after its last tab was closed the folder is {r}")
        sel = m.js("return [gBrowser.selectedTab.hasAttribute('arcla-folder-holder'), gBrowser.selectedTab.hidden]")
        check(sel == [False, False], f"after closing the last tab on screen the selected tab is a holder or hidden: {sel}")

        # ------------------------------------------------------------------ GitHub folder
        step("Right-click an empty part of the sidebar: New GitHub folder > Pull requests (not signed in)")
        open_page(m, "Hacker News")
        empty = m.js("""
          const list = document.getElementById('tabbrowser-arrowscrollbox').getBoundingClientRect();
          const side = document.getElementById('sidebar-container').getBoundingClientRect();
          return [side.x + side.width / 2, side.y + side.height * 0.5];
        """)
        m.js(CLICK, empty[0], empty[1], 2)
        m.wait("return document.getElementById('arcla-sidebar-menu').state == 'open'", what="sidebar menu")
        items = m.js(MENU_ITEMS, "arcla-sidebar-menu")
        # (Boosts for the page on screen: boosts.py checks it. Then Sync's two items, signed out here: sync.py checks
        # them. Then Import from Arc, Export Spaces and Import Spaces, the ad blocker's switch, which adblock.py
        # checks, and Keyboard Shortcuts.)
        check([i[1] for i in items][:8] == ["New Tab", "New Folder", "New GitHub folder", "New Space", "Archived Tabs",
                                            "Boost This Site…", "Spaces are not synced", "Turn On Sync…"]
              and [i[0] for i in items][5:] == ["arcla-sidebar-boosts", "arcla-sidebar-sync-state", "arcla-sidebar-sync",
                                                "arcla-sidebar-peek", "arcla-sidebar-links", "arcla-sidebar-arc",
                                                "arcla-sidebar-export", "arcla-sidebar-import",
                                                "arcla-sidebar-adblock", "arcla-sidebar-shortcuts"],
              f"sidebar menu: {items}")
        m.js("document.getElementById('arcla-sidebar-github').open = true")
        m.wait("return document.getElementById('arcla-sidebar-github').menupopup.state == 'open'", what="GitHub submenu")
        shot(m, "sidebar-menu", menus=True)
        activate(m, "arcla-sidebar-menu", "arcla-sidebar-github-pulls")
        m.wait("return gBrowser.tabGroups.some(g => g.label == 'Pull requests' && g.querySelector('[arcla-gh-signin]'))", what="sign-in row")
        r = rows(m, "Pull requests")
        check(r["github"] == "pulls" and r["rows"] == [["Sign in to GitHub", "signin", False, False, True]],
              f"not signed in, the folder holds {r}")
        q = last_query()
        check(q == "is:pr is:open archived:false sort:updated-desc (author:@me OR assignee:@me OR user-review-requested:@me)", f"first query: {q!r}")
        with gh.lock:
            check(all(a == "application/json,text/html" for *_, a in gh.requests), "Accept header")
        shot(m, "signed-out")

        step("Click Sign in to GitHub: the sign-in page opens in a tab; once signed in the folder fills")
        click(m, "tab", "Sign in to GitHub")
        m.wait("return gBrowser.selectedTab.label == 'Sign in to GitHub' && !gBrowser.selectedTab.group", what="sign-in page in a tab")
        url = m.js("return gBrowser.selectedBrowser.currentURI.spec")
        check(url == base + "/login", f"the sign-in tab is at {url}")
        m.wait("return gBrowser.tabGroups.find(g => g.label == 'Pull requests')?.tabs.filter(t => t.hasAttribute('arcla-gh')).length == 3",
               what="folder filled after signing in", timeout=15)
        r = rows(m, "Pull requests")
        check([x[0] for x in r["rows"]] == ["Add the Mac preview script", "Fix sidebar width when it is resized", "Drop tabs into folders"],
              f"rows after signing in: {r}")
        shot(m, "signed-in")
        check(all(x[4] for x in r["rows"]), f"rows are loaded before being clicked: {r}")
        check(not any(x[2] for x in r["rows"]) and r["count"] == "none", f"dots on the first fill: {r}")
        with gh.lock:
            check("user_session=ok" in gh.requests[-1][2], "the browser's cookie did not go with the request")

        step("Click a row: its page loads in that tab")
        click(m, "tab", "Add the Mac preview script")
        m.wait("return gBrowser.selectedBrowser.currentURI.spec.endsWith('/acme/web/pull/40')", what="pull request page")
        sel = m.js("return [gBrowser.selectedTab.group?.label, gBrowser.selectedTab.hasAttribute('pending')]")
        check(sel == ["Pull requests", False], f"the clicked row: {sel}")

        step("Another site's sign-in prompt over a row: the row has the name Firefox gives it, not the pull request's")
        # All in one script: the driver closes a prompt it finds open between two of them.
        seen = m.js_async("""
          const [target, done] = arguments;
          const tab = gBrowser.selectedTab, browser = tab.linkedBrowser;
          const wait = async test => {
            for (const end = Date.now() + 8000; Date.now() < end; await new Promise(r => setTimeout(r, 50))) if (test()) return true;
            return false;
          };
          (async () => {
            const out = { before: tab.label };
            browser.fixupAndLoadURIString(target, { triggeringPrincipal: browser.contentPrincipal });
            out.prompted = await wait(() => browser.currentAuthPromptURI);
            await new Promise(r => setTimeout(r, 500));
            out.during = tab.label;
            Arcla.ghKeepTitle(tab); // as a refresh of the folder does
            out.kept = tab.label;
            gBrowser.getTabDialogBox(browser).abortAllDialogs();
            out.closed = await wait(() => !browser.currentAuthPromptURI);
            return out;
          })().then(done, e => done({ error: String(e) }));
        """, f"http://127.0.0.1:{server.server_port}/ask")
        asking = f"127.0.0.1:{server.server_port}"
        check(seen.get("prompted") and seen.get("closed") and seen["before"] == "Add the Mac preview script"
              and asking in seen["during"] and asking in seen["kept"], f"the row's name with the prompt: {seen}")
        m.js("""
          gBrowser.selectedBrowser.fixupAndLoadURIString(arguments[0], { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
        """, base + "/acme/web/pull/40")
        m.wait("return gBrowser.currentURI.spec.endsWith('/acme/web/pull/40') && gBrowser.selectedTab.label == 'Add the Mac preview script'",
               what="the pull request's page and name again")

        step("Two pull requests change: a dot on each and a count on the folder")
        # 41 changed (it moves up past 40, as the list is newest change first); 12 is new to the folder.
        FIX["updated"] = "2026-11-29T10:00:00Z"
        LOOK["roles"] = {"assignee", "author"}
        LOOK["updated"] = "2026-11-29T08:30:00Z"
        gh.prs = [FIX, MAC, LOOK, DROP]
        status = refreshed(m, "Pull requests", "const g = gBrowser.tabGroups.find(g => g.label == arguments[0]); Arcla.ghRefresh(g);")
        check(status == "ok", f"refresh: {status}")
        r = rows(m, "Pull requests")
        labels = [x[0] for x in r["rows"]]
        check(labels == ["Fix sidebar width when it is resized", "Add the Mac preview script", "Space look: colour or theme",
                         "Drop tabs into folders"], f"rows after the change: {labels}")
        dots = {x[0]: x[2] for x in r["rows"]}
        # The selected row shows its close button, not its dot; its mark is still there.
        new = m.js("return Object.fromEntries(gBrowser.tabs.filter(t => t.hasAttribute('arcla-gh')).map(t => [t.label, t.hasAttribute('arcla-gh-new')]))")
        check(new == {"Fix sidebar width when it is resized": True, "Add the Mac preview script": False,
                      "Space look: colour or theme": True, "Drop tabs into folders": False}, f"changed rows: {new}")
        check(r["count"] == '"2"', f"folder count: {r['count']}")
        check(dots["Fix sidebar width when it is resized"] and dots["Space look: colour or theme"] and not dots["Drop tabs into folders"],
              f"dots drawn: {dots}; under the pointer: {m.js(HOVERED)}")
        shot(m, "changed")

        step("Opening a changed pull request clears its dot")
        click(m, "tab", "Space look: colour or theme")
        r = rows(m, "Pull requests")
        check(r["count"] == '"1"', f"count after opening one: {r['count']}")
        check([i["changed"] for i in m.js(STATE, "Pull requests")["items"] if i["number"] == 12] == [False], "the opened row is still marked changed")

        step("A merged pull request leaves at the next refresh, but not while it is on screen")
        gh.prs = [MAC, DROP]
        gh.merged = [LOOK]  # 12 was merged; 41 was closed
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        m.wait("return gBrowser.selectedTab.getAttribute('arcla-gh-state') == 'merged'", what="the merged row's state")
        st = m.js(ICON, "Space look: colour or theme")
        check(st["state"] == "merged" and st["color"] == st["want"]["merged"] and "M4 5.2c0" in st["mask"],
              f"the merged row on screen does not show the merged icon: {st}")
        shot(m, "merged")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check("Fix sidebar width when it is resized" not in labels, f"the merged row stayed: {labels}")
        check("Space look: colour or theme" in labels and m.js("return gBrowser.selectedTab.label") == "Space look: colour or theme",
              f"the merged row on screen left: {labels}")
        click(m, "tab", "Add the Mac preview script")
        time.sleep(0.5)
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check(labels == ["Add the Mac preview script", "Drop tabs into folders"], f"after moving away: {labels}")

        step("A failed refresh keeps the rows")
        gh.mode = "fail"
        status = refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        check(status == "failed", f"status {status}")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check(labels == ["Add the Mac preview script", "Drop tabs into folders"], f"after a failed refresh: {labels}")
        gh.mode = "json"
        gh.prs += [gh.pr("acme/api", 10, "Your own pull request", roles=("author",), updated="2026-11-26T09:00:00Z"),
                   gh.pr("acme/api", 9, "Try a new sidebar", draft=True, updated="2026-11-25T09:00:00Z")]

        step("Right-click the folder: its options; each one changes the search")
        menu_open(m, "arcla-github-menu", ("folder", "Pull requests"))
        items = m.js(MENU_ITEMS, "arcla-github-menu")
        got = [(i[1], i[2]) for i in items]
        check(got[:4] == [("Assigned to me", True), ("My review requests", True), ("Created by me", True), ("Include drafts", True)], f"options: {got}")
        check([i[1] for i in items[4:]][:3] == ["Repositories", "Refresh every 30 minutes", "Refresh now"], f"menu: {got}")
        check(items[7][1].startswith("Could not refresh"), f"last refreshed after a failure: {items[7]}")
        check([i[1] for i in items[-2:]] == ["Rename", "Delete folder"], f"menu end: {got}")
        lit = m.js("return gBrowser.tabGroups.find(g => g.label == 'Pull requests').hasAttribute('arcla-menu-open')")
        check(lit, "the folder row is not lit while its menu is open")
        shot(m, "menu", menus=True)
        # Created by me is on from the start: untick it, then tick it again.
        refreshed(m, "Pull requests", "document.getElementById('arcla-github-menu').activateItem(document.getElementById('arcla-gh-created'));")
        q = last_query()
        check(q.endswith("(assignee:@me OR user-review-requested:@me)"), f"with Created by me off: {q!r}")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check("Your own pull request" not in labels, f"with Created by me off: {labels}")
        menu_open(m, "arcla-github-menu", ("folder", "Pull requests"))
        refreshed(m, "Pull requests", "document.getElementById('arcla-github-menu').activateItem(document.getElementById('arcla-gh-created'));")
        q = last_query()
        check(q.endswith("(author:@me OR assignee:@me OR user-review-requested:@me)") and "draft:false" not in q, f"with Created by me: {q!r}")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check("Your own pull request" in labels and "Try a new sidebar" in labels, f"with Created by me: {labels}")
        draft, open_ = m.js(ICON, "Try a new sidebar"), m.js(ICON, "Your own pull request")
        check(draft["state"] == "draft" and open_["state"] == "open", f"states: {draft['state']} {open_['state']}")
        check(draft["color"] != open_["color"] and draft["mask"] != open_["mask"], f"a draft and an open pull request look the same: {draft} {open_}")
        check(open_["color"] == open_["want"]["open"] and draft["color"] == draft["want"]["draft"], f"colours: {open_} {draft}")
        folder_icon = m.js("""
          const g = gBrowser.tabGroups.find(g => g.label == 'Pull requests');
          const probe = document.createElement('div'); document.documentElement.append(probe);
          probe.style.color = 'var(--arcla-fg)'; const fg = getComputedStyle(probe).color; probe.remove();
          return [getComputedStyle(g.querySelector('.tab-group-label'), '::before').backgroundColor, fg];
        """)
        check(folder_icon[0] == folder_icon[1], f"the folder's own icon is not in the text colour: {folder_icon}")
        low = m.js(CONTRAST)
        check(not low, f"state colours under 3:1 against the sidebar: {low}")
        shot(m, "draft-and-open")
        menu_open(m, "arcla-github-menu", ("folder", "Pull requests"))
        refreshed(m, "Pull requests", "document.getElementById('arcla-github-menu').activateItem(document.getElementById('arcla-gh-drafts'));")
        q = last_query()
        check("draft:false" in q, f"with drafts off: {q!r}")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check("Try a new sidebar" not in labels, f"with drafts off: {labels}")
        menu_open(m, "arcla-github-menu", ("folder", "Pull requests"))
        m.js("document.getElementById('arcla-gh-repos').open = true")
        m.wait("return document.getElementById('arcla-gh-repos').menupopup.state == 'open'", what="repositories submenu")
        repos = m.js("return [...document.getElementById('arcla-gh-repos').menupopup.children].map(i => [i.getAttribute('label'), i.getAttribute('checked') == 'true'])")
        check(repos == [["acme/api", True], ["acme/web", True]], f"repositories: {repos}")
        shot(m, "repositories", menus=True)
        refreshed(m, "Pull requests", """
          const item = [...document.getElementById('arcla-gh-repos').menupopup.children].find(i => i.getAttribute('label') == 'acme/web');
          item.doCommand();
        """)
        m.js("for (const p of document.querySelectorAll('menupopup')) if (p.state == 'open') p.hidePopup();")
        q = last_query()
        check("-repo:acme/web" in q, f"with acme/web unticked: {q!r}")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        # The one on screen stays until another tab is (as a merged one does).
        check(labels == ["Drop tabs into folders", "Your own pull request", "Add the Mac preview script"], f"with acme/web unticked: {labels}")
        check(m.js("return gBrowser.selectedTab.hasAttribute('arcla-gh-gone')"), "the unticked repository's row on screen is not marked to go")
        click(m, "tab", "Drop tabs into folders")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check(labels == ["Drop tabs into folders", "Your own pull request"], f"after moving away: {labels}")

        step("Refresh every: a folder refreshes when its interval is up, not before")
        menu_open(m, "arcla-github-menu", ("folder", "Pull requests"))
        activate(m, "arcla-github-menu", "arcla-gh-every-5")
        st = m.js(STATE, "Pull requests")
        check(st["interval"] == 5, f"interval {st['interval']}")
        with gh.lock:
            count = len(gh.requests)
        m.js("for (const g of Arcla.ghFolders()) Arcla.ghRefreshIfDue(g);")
        time.sleep(1)
        with gh.lock:
            check(len(gh.requests) == count, "refreshed before its interval was up")
        refreshed(m, "Pull requests", """
          const g = gBrowser.tabGroups.find(g => g.label == arguments[0]);
          const st = Arcla.ghState[g.id];
          st.lastRefresh = st.lastAttempt = Date.now() - 6 * 60 * 1000;
          for (const f of Arcla.ghFolders()) Arcla.ghRefreshIfDue(f);
        """)
        with gh.lock:
            check(len(gh.requests) == count + 1, f"no refresh once the interval was up ({len(gh.requests) - count})")

        step("The older HTML list: one search per kind of pull request, merged, newest first")
        gh.mode = "html"
        with gh.lock:
            count = len(gh.requests)
        status = refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        with gh.lock:
            qs = [q for p, q, *_ in gh.requests[count:]]
        check(status == "ok" and len(qs) == 4 and " OR " in qs[0] and all(" OR " not in q for q in qs[1:]), f"HTML searches: {status} {qs}")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check(labels == ["Drop tabs into folders", "Your own pull request"], f"HTML rows: {labels}")
        gh.mode = "json"

        step("Dragging a tab into the GitHub folder is refused")
        open_page(m, "Notes")
        seen = drag(m, "tab", "Notes", "const g = gBrowser.tabGroups.find(g => g.label == 'Pull requests'); const r = g.tabs.filter(t => !t.hidden).at(-1).getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2 - 4];")
        check("Pull requests" not in seen["lit"], f"the GitHub folder was lit as a drop target: {seen}")
        time.sleep(0.5)
        notes = m.js("return gBrowser.tabs.find(t => t.label == 'Notes').group?.label || null")
        check(notes is None, f"Notes went into {notes}")
        shot(m, "refused")

        step("Dragging a pull request out makes it an ordinary tab")
        seen = drag(m, "tab", "Drop tabs into folders", "const r = gBrowser.tabs.find(t => t.label == 'Notes').getBoundingClientRect(); return [r.x + 40, r.y + r.height + 10];")
        out = m.js("const t = gBrowser.tabs.find(t => t.label == 'Drop tabs into folders'); return [t.group?.label || null, t.getAttribute('arcla-gh'), t.getAttribute('arcla-gh-was')]")
        check(out[0] is None and not out[1] and out[2] == "acme/api#11", f"the dragged-out row: {out}")
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        twice = m.js("return gBrowser.tabs.filter(t => t.label == 'Drop tabs into folders').length")
        check(twice == 1, f"the dragged-out pull request came back into the folder ({twice} tabs)")

        step("Issues assigned to me")
        m.js(CLICK, empty[0], empty[1], 2)
        m.wait("return document.getElementById('arcla-sidebar-menu').state == 'open'", what="sidebar menu")
        activate(m, "arcla-sidebar-menu", "arcla-sidebar-github-issues")
        m.wait("return gBrowser.tabGroups.find(g => g.label == 'Issues')?.tabs.some(t => t.hasAttribute('arcla-gh'))", what="issues folder")
        r = rows(m, "Issues")
        check(r["github"] == "issues" and [x[0] for x in r["rows"]] == ["Sidebar flickers on resize"], f"issues folder: {r}")
        check(last_query("/issues/assigned") == "is:issue is:open archived:false sort:updated-desc assignee:@me",
              f"issues query: {last_query('/issues/assigned')!r}")
        step("An ended session (sent to the sign-in page) shows Sign in to GitHub, not an empty folder")
        gh.mode = "expired"
        status = refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        r = rows(m, "Pull requests")
        check(status == "signin" and [x[1] for x in r["rows"]] == ["signin"], f"after the session ended: {status} {r}")
        gh.mode = "json"
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        r = rows(m, "Pull requests")
        check([x[0] for x in r["rows"]] == ["Your own pull request"] and r["count"] == '"1"',
              f"signed in again, the rows and what was seen of them come back: {r}")

        step("An answer that cannot be read keeps the rows: another site, an unknown page, unknown fields")
        for mode in ("elsewhere", "unknown", "fields"):
            gh.mode = mode
            status = refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
            labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
            check(status == "failed" and labels == ["Your own pull request"], f"{mode}: {status} {labels}")
        with gh.lock:
            asked = len(gh.requests)
        m.js("Arcla.ghState[gBrowser.tabGroups.find(g => g.label == 'Pull requests').id].lastAttempt = 0")
        click(m, "tab", "Your own pull request")
        click(m, "tab", "Hacker News")
        time.sleep(1)
        with gh.lock:
            check(len(gh.requests) == asked, "after a failed refresh, leaving a row asked GitHub again at once")
        gh.mode = "html"
        saved_issues, gh.issues = gh.issues, []
        status = refreshed(m, "Issues", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        r = rows(m, "Issues")
        check(status == "ok" and r["rows"] == [], f"a list that says it is empty: {status} {r}")
        gh.issues = saved_issues
        refreshed(m, "Issues", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        gh.mode = "json"
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")

        step("An option changed while the folder is refreshing is used: GitHub is asked again")
        gh.delay = 1.5
        status = refreshed(m, "Pull requests", """
          const g = gBrowser.tabGroups.find(g => g.label == arguments[0]);
          Arcla.openGitHubMenu(g);
          Arcla.ghRefresh(g);
          setTimeout(() => {
            document.getElementById('arcla-gh-assigned').doCommand();
            Arcla.ghMenu.hidePopup();
          }, 300);
        """)
        q = last_query()
        check(status == "ok" and "assignee:@me" not in q and "author:@me" in q, f"with Assigned to me off: {status} {q!r}")
        gh.delay = 0
        refreshed(m, "Pull requests", """
          Arcla._ghMenuGroup = gBrowser.tabGroups.find(g => g.label == arguments[0]);
          document.getElementById('arcla-gh-assigned').doCommand();
        """)
        check("assignee:@me" in last_query(), f"with Assigned to me on again: {last_query()!r}")

        step("A pull request taken out and put into an ordinary folder does not come back as a second one")
        gh.prs.append(gh.pr("acme/api", 15, "Moved to a folder", updated="2026-11-20T09:00:00Z"))
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        m.js("""
          const tab = gBrowser.tabs.find(t => t.label == 'Moved to a folder');
          gBrowser.ungroupTab(tab);
          gBrowser.tabGroups.find(g => g.label == 'Reading').addTabs([tab]);
        """)
        time.sleep(0.5)
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        where = m.js("return gBrowser.tabs.filter(t => t.label == 'Moved to a folder' || t.getAttribute('arcla-gh') == 'acme/api#15' || t.getAttribute('arcla-gh-was') == 'acme/api#15').map(t => t.group?.label)")
        check(where == ["Reading"], f"the moved pull request is in {where}")
        gh.prs = [p for p in gh.prs if p["number"] != 15]
        m.js("gBrowser.removeTab(gBrowser.tabs.find(t => t.getAttribute('arcla-gh-was') == 'acme/api#15'), { animate: false })")
        time.sleep(0.5)
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")

        step("Signed out: the sign-in page opens on a click only, not when Clear or a closed tab brings its row up")
        gh.mode = "expired"
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        logins = "return gBrowser.tabs.filter(t => !t.closing && t.linkedBrowser.currentURI.spec.includes('/login')).length"
        had = m.js(logins)
        keep = m.js("""
          const row = gBrowser.tabs.find(t => t.hasAttribute('arcla-gh-signin'));
          const tab = gBrowser.addTrustedTab('about:robots', { skipAnimation: true });
          gBrowser.selectedTab = tab;
          tab.owner = row; // Firefox shows this one when the tab is closed
          gBrowser.removeTab(tab, { animate: false });
          return row.selected;
        """)
        time.sleep(1.2)
        check(keep and m.js(logins) == had, f"closing a tab: the sign-in row came up {keep}, sign-in pages {had} -> {m.js(logins)}")
        # (By its mark: an earlier sign-in page in a tab has the same name.)
        m.js("""
          window._signinClicks = [];
          window._logSignin = e => window._signinClicks.push([e.type, e.target.localName, e.target.className, !!e.target.closest?.('[arcla-gh-signin]'),
            gBrowser.selectedTab.hasAttribute('arcla-gh-signin')]);
          for (const type of ['mousedown', 'mouseup', 'click']) window.addEventListener(type, window._logSignin, true);
        """)
        click(m, "sel", ".tabbrowser-tab[arcla-gh-signin]")
        time.sleep(1.5)
        seen = m.js("""
          for (const type of ['mousedown', 'mouseup', 'click']) window.removeEventListener(type, window._logSignin, true);
          return window._signinClicks;
        """)
        check(m.js(logins) == had + 1, f"a click on the sign-in row on screen: sign-in pages {had} -> {m.js(logins)}; events {seen}")
        m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")
        chosen = m.js("""
          gBrowser.selectedTab = gBrowser.addTrustedTab('about:robots', { skipAnimation: true });
          const only = gBrowser.tabs.filter(t => Arcla.isRowPinned(t) && !t.hasAttribute('arcla-gh-signin') && !Arcla.isHolder(t));
          const real = Arcla.isRowPinned;
          Arcla.isRowPinned = t => !only.includes(t) && real.call(Arcla, t); // only the sign-in row is above the divider
          const tabs = Arcla.tabsIn;
          Arcla.tabsIn = id => tabs.call(Arcla, id).filter(t => !only.includes(t));
          const remove = gBrowser.removeTabs;
          gBrowser.removeTabs = () => {};
          try {
            Arcla.clearTabs();
          } finally {
            Arcla.isRowPinned = real;
            Arcla.tabsIn = tabs;
            gBrowser.removeTabs = remove;
          }
          return gBrowser.selectedTab.hasAttribute('arcla-gh-signin');
        """)
        time.sleep(1)
        check(not chosen and m.js(logins) == had, f"Clear chose the sign-in row ({chosen}) or opened the sign-in page")
        m.js("for (const t of gBrowser.tabs.filter(t => t.linkedBrowser.currentURI.spec == 'about:robots')) gBrowser.removeTab(t, { animate: false });")
        m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Hacker News')")
        gh.mode = "json"
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")

        step("A private window's GitHub folder leaves nothing in the profile")
        pref = "return Services.prefs.getStringPref('arcla.github.folders', '{}')"
        result = m.js_async("""
          const done = arguments[arguments.length - 1];
          (async () => {
            const win = OpenBrowserWindow({ private: true });
            for (let i = 0; i < 100 && !win.Arcla?._ready; i++) await new Promise(r => setTimeout(r, 100));
            const before = Services.prefs.getStringPref('arcla.github.folders', '{}');
            const others = Object.keys(win.Arcla.ghState).length;
            const g = win.Arcla.newGitHubFolder('pulls');
            for (let i = 0; i < 100 && !win.Arcla.ghState[g.id].lastRefresh; i++) await new Promise(r => setTimeout(r, 100));
            const st = win.Arcla.ghState[g.id];
            const out = { refreshed: !!st.lastRefresh, others, same: Services.prefs.getStringPref('arcla.github.folders', '{}') == before,
                          inPref: Services.prefs.getStringPref('arcla.github.folders', '{}').includes(g.id) };
            win.close();
            done(out);
          })().catch(e => done({ error: String(e) }));
        """)
        check(result == {"refreshed": True, "others": 0, "same": True, "inPref": False}, f"private window: {result}; {m.js(pref)[:200]}")

        # A change to come back to after the restart.
        gh.prs.insert(0, gh.pr("acme/api", 14, "Restart keeps the folder", updated="2026-11-29T12:00:00Z"))
        refreshed(m, "Pull requests", "Arcla.ghRefresh(gBrowser.tabGroups.find(g => g.label == arguments[0]));")
        before = rows(m, "Pull requests")
        shot(m, "before-restart")
    finally:
        close(proc, m)

    step("Restart: the empty folder, the GitHub folders, their options and which rows were seen come back")
    proc, m = start()
    try:
        m.wait("return gBrowser.tabGroups.length == 3", what="folders restored", timeout=30)
        time.sleep(2)
        r = rows(m, "Reading")
        check(r and r["rows"] == [] and r["holders"] == 1 and r["hiddenHolders"] == 1 and r["shown"], f"the empty folder after restart: {r}")
        check(not m.js("return gBrowser.selectedTab.hasAttribute('arcla-folder-holder')"), "a holder was selected after restart")
        after = rows(m, "Pull requests")
        check(after["github"] == "pulls" and [x[:3] for x in after["rows"]] == [x[:3] for x in before["rows"]] and after["count"] == before["count"],
              f"the GitHub folder after restart: {after} (before: {before})")
        st = m.js(STATE, "Pull requests")
        check(st["options"] == {"assigned": True, "review": True, "created": True, "drafts": False} and st["hiddenRepos"] == ["acme/web"] and st["interval"] == 5,
              f"options after restart: {st['options']} {st['hiddenRepos']} {st['interval']}")
        check(rows(m, "Issues")["github"] == "issues", "the issues folder lost its kind")
        shot(m, "after-restart")

        step("Close a pull request on its page, then leave its row: the folder asks again and the row goes")
        click(m, "tab", "Your own pull request")
        time.sleep(11)  # past the 10 seconds between two of these refreshes
        with gh.lock:
            asked = len(gh.requests)
            gh.prs = [p for p in gh.prs if p["number"] != 10]  # closed on github.com: the page stays where it is
        click(m, "tab", "Restart keeps the folder")
        m.wait("return !gBrowser.tabs.some(t => t.label == 'Your own pull request' && !t.closing)",
               what="the closed pull request's row to go after leaving it", timeout=10)
        with gh.lock:
            check(len(gh.requests) > asked, "leaving the row did not ask GitHub again")
        labels = [x[0] for x in rows(m, "Pull requests")["rows"]]
        check(labels == ["Restart keeps the folder"], f"after leaving the closed one: {labels}")

        step("Delete the GitHub folder from its menu; delete the empty folder")
        menu_open(m, "arcla-github-menu", ("folder", "Pull requests"))
        activate(m, "arcla-github-menu", "arcla-gh-delete")
        time.sleep(0.5)
        left = m.js("return [gBrowser.tabGroups.map(g => g.label), Object.values(Arcla.ghState).map(s => s.kind)]")
        check(left == [["Reading", "Issues"], ["issues"]], f"after deleting: {left}")
        m.js("gBrowser.removeTabGroup(gBrowser.tabGroups.find(g => g.label == 'Reading'))")
        time.sleep(0.8)
        left = m.js("return [gBrowser.tabGroups.map(g => g.label), gBrowser.tabs.filter(t => t.hasAttribute('arcla-folder-holder')).length]")
        check(left == [["Issues"], 0], f"after deleting the empty folder: {left}")
    finally:
        close(proc, m)
        shutil.rmtree(profile, ignore_errors=True)
        server.shutdown()

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"github test passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
