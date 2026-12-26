"""GitHub folders in the Chromium build (docs/firefox-design.md, "A GitHub folder"), against a fake
GitHub served from this script.

    py -3 github.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Nothing here talks to github.com: --arcla-github-base points the folders at a local server that
answers the way github.com does (see FakeGitHub): the JSON form of /pulls, the older HTML form, 404
while not signed in (no session cookie), 500 when told to fail, and the HTML list of
/issues/assigned. Signing in is visiting its /login page, which sets the session cookie, so the run
also shows that the browser's own cookies go with the folder's requests.

Clicks and drags are sent to the sidebar's page; the menus are the system's and are worked with key
messages posted to their windows. The real mouse and keyboard are not used. Screenshots of each
state go to DIR as github-NN-*.png.
"""

import argparse
import base64
import ctypes
import datetime
import hashlib
import http.server
import json
import os
import re
import shutil
import sys
import threading
import struct
import time
import urllib.parse
import urllib.request

import cdp
from drag import drag, mouse, press_and_move
from menus import new_popup, popups

user32 = cdp.user32()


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
        self.pages = []  # the pull requests' and issues' own pages that were asked for
        # Live updates, as GitHub's live socket (alive.github.com) gives them to its pages: with `live`,
        # a pull request's or issue's own page carries the socket's address and signed channels.
        self.live = False
        self.live_reads = []  # (path, cookie): pages read for their channels (Accept: text/html)
        self.sockets = []  # open sockets: (write function, closer)
        self.connections = 0
        self.opened = []  # when each socket was opened
        self.reject = False  # close each socket as soon as it opens
        self.subscribed = []  # channel names, in the order the browser asked for them
        # Organizations behind single sign-on: their pull requests are left out of the lists until the
        # browser has been through /orgs/<name>/sso, and the list says so, as `sso_form`: in JSON with a
        # link to the sign-on ("link") or with the organizations' names ("names"); in a page, its banner.
        self.sso = set()
        self.sso_form = "link"

    @staticmethod
    def signed(name):
        """A channel as GitHub signs it for a page: base64 of {"c", "t"}, "--", a signature."""
        body = base64.b64encode(json.dumps({"c": name, "t": int(time.time())}).encode()).decode()
        return body + "--" + hashlib.sha256(body.encode()).hexdigest()[:40]

    @staticmethod
    def channels(path):
        """The channels of a pull request's or issue's page: its changes and its state."""
        parts = path.strip("/").split("/")
        n = int(parts[3])
        return [f"pull_request:{100000 + n}", f"issue:{200000 + n}:state"]

    def push(self, channel):
        """News on a channel, to every open socket, as GitHub sends it."""
        message = json.dumps({"e": "msg", "ch": channel, "off": str(time.time()),
                              "data": {"reason": "updated", "timestamp": int(time.time())}})
        with self.lock:
            sockets = list(self.sockets)
        for write, _ in sockets:
            write(message)

    def drop(self):
        """GitHub closes every socket (a redeploy)."""
        with self.lock:
            sockets, self.sockets = list(self.sockets), []
        for _, close in sockets:
            close()

    def pr(self, repo, number, title, roles=("assignee",), draft=False, author="octo", updated=""):
        return {"repo": repo, "number": number, "title": title, "roles": set(roles), "draft": draft,
                "author": author, "updated": updated}

    def matches(self, item, q):
        """A small reading of GitHub's search: the parts the folder sends."""
        words = q.replace("(", " ").replace(")", " ").split()
        if "draft:false" in words and item.get("draft"):
            return False
        for w in words:
            if w.startswith("updated:>=") and item.get("updated", "")[:10] < w[10:]:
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


# The pull requests' times are written as on 2026-11-30 and moved to today, so
# that the folder's 14 days (as Arc's) keep them in whatever day the test runs.
SHIFT = datetime.date.today() - datetime.date(2026, 11, 30)


def day(when):
    """A time written as on 2026-11-30, moved by as many days as today is later."""
    t = datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ") + SHIFT
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def since():
    """The first day the folder asks for: today less 14 days (UTC), as Arc does."""
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=14)).strftime("%Y-%m-%d")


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

        def live_socket(self):
            """GitHub's live socket: the handshake, then the browser's subscribe messages are read and
            noted while the test pushes news (FakeGitHub.push)."""
            key = self.headers.get("Sec-WebSocket-Key", "")
            accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode())
                                      .digest()).decode()
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept)
            self.end_headers()
            self.wfile.flush()
            sock = self.connection
            write_lock = threading.Lock()

            def write(text):
                data = text.encode()
                head = bytes([0x81]) + (bytes([len(data)]) if len(data) < 126 else
                                        bytes([126]) + struct.pack(">H", len(data)))
                with write_lock:
                    try:
                        sock.sendall(head + data)
                    except OSError:
                        pass

            def close():
                try:
                    sock.sendall(bytes([0x88, 0x02, 0x03, 0xE8]))
                    sock.shutdown(2)
                except OSError:
                    pass

            entry = (write, close)
            with gh.lock:
                gh.connections += 1
                gh.opened.append(time.time())
                reject = gh.reject
                if not reject:
                    gh.sockets.append(entry)
            if reject:
                close()
                self.close_connection = True
                return
            try:
                while True:
                    head = self.rfile.read(2)
                    if len(head) < 2:
                        break
                    opcode, length = head[0] & 0x0F, head[1] & 0x7F
                    if length == 126:
                        length = struct.unpack(">H", self.rfile.read(2))[0]
                    elif length == 127:
                        length = struct.unpack(">Q", self.rfile.read(8))[0]
                    mask = self.rfile.read(4) if head[1] & 0x80 else b"\0\0\0\0"
                    data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(length)))
                    if opcode == 8:
                        break
                    if opcode == 1:
                        message = json.loads(data)
                        names = [json.loads(base64.b64decode(c.split("--")[0]))["c"]
                                 for c in message.get("subscribe", {})]
                        with gh.lock:
                            gh.subscribed += names
                        write(json.dumps({"e": "ack", "off": str(time.time()), "health": True}))
            except (OSError, ValueError):
                pass
            finally:
                with gh.lock:
                    if entry in gh.sockets:
                        gh.sockets.remove(entry)
            self.close_connection = True

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path.startswith("/_sockets/") and self.headers.get("Upgrade", "").lower() == "websocket":
                return self.live_socket()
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
            sso = re.fullmatch(r"/orgs/([A-Za-z0-9-]+)/sso", url.path)
            if sso:
                # Through the organization's single sign-on: its pull requests are in the lists from now.
                return self.send(200, f"<!doctype html><title>Signed in to {sso[1]}</title><h1>{sso[1]}</h1>",
                                 headers=[("Set-Cookie", f"sso_{sso[1]}=ok; Path=/; HttpOnly; SameSite=Lax")])
            if url.path in ("/pulls", "/issues/assigned"):
                with gh.lock:
                    gh.requests.append((url.path, q, cookie, self.headers.get("Accept")))
                    mode = gh.mode
                    pool = gh.merged if "is:merged" in q.split() else gh.prs if url.path == "/pulls" else gh.issues
                    hidden = sorted(o for o in gh.sso if f"sso_{o}=ok" not in cookie)
                    sso_form = gh.sso_form
                    items = [i for i in pool if gh.matches(i, q) and i["repo"].split("/")[0] not in hidden]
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
                    route = {"results": results}
                    if hidden and sso_form == "link":
                        route["notice"] = {"href": f"/orgs/{hidden[0]}/sso?return_to=%2Fpulls"}
                    elif hidden:
                        route["ssoEnforced"] = True
                        route["samlProtectedOrganizations"] = [{"login": o} for o in hidden]
                    return self.send(200, json.dumps({"payload": {"pullsDashboardSurfaceContentRoute": route}}),
                                     "application/json")
                banner = "".join(f"<div class='flash'>Single sign-on to see results in "
                                 f"<a href='/orgs/{o}/sso?return_to=%2Fpulls'>{o}</a></div>" for o in hidden)
                if url.path == "/pulls":
                    rows = "".join(
                        f"<div id='issue_{n}' class='js-issue-row'><svg class='octicon {'octicon-git-pull-request-draft' if i['draft'] else 'octicon-git-pull-request'}'></svg>"
                        f"<a class='muted' href='/{i['repo']}'>{i['repo']}</a>"
                        f"<a id='issue_{n}_link' href='/{i['repo']}/pull/{i['number']}'>{i['title']}</a>"
                        f"<span class='opened-by'>#{i['number']} opened by <a href='/{i['author']}'>{i['author']}</a></span>"
                        f"<relative-time datetime='{i['updated']}'></relative-time></div>"
                        for n, i in enumerate(items))
                    return self.send(200, f"<!doctype html><title>Pull requests</title>{banner}{rows or EMPTY}")
                rows = "".join(
                    f"<li><a data-testid='issue-listitem-title-link' href='/{i['repo']}/issues/{i['number']}'>{i['title']}</a>"
                    f"<a data-testid='author-filter-link'><img alt=''>{i['author']}</a>"
                    f"<relative-time datetime='{i['updated']}'></relative-time></li>"
                    for i in items)
                return self.send(200, f"<!doctype html><title>Issues</title><ul>{rows}</ul>{'' if rows else EMPTY}")
            parts = url.path.strip("/").split("/")
            if len(parts) == 4 and parts[2] in ("pull", "issues"):
                # Read by the folder for its live channels (Accept: text/html), or opened in a tab.
                live_read = self.headers.get("Accept") == "text/html"
                with gh.lock:
                    (gh.live_reads.append((url.path, cookie)) if live_read else gh.pages.append(url.path))
                    live = gh.live and signed_in
                extra = ""
                if live:
                    port = self.server.server_port
                    extra = (f'<link rel="shared-web-socket" href="ws://localhost:{port}/_sockets/u/42/ws?session=abc&amp;s=1"'
                             f' data-refresh-url="/_alive">'
                             f'<notification-shelf-watcher data-channel="{gh.signed("notification-changed:42")}">'
                             f'</notification-shelf-watcher>'
                             + "".join(f'<div data-channel="{gh.signed(c)}"></div>' for c in gh.channels(url.path))
                             + f'<div data-channel="{gh.signed("pull_request:" + parts[3] + ":timeline")}"></div>')
                return self.send(200, f"<!doctype html><title>{parts[0]}/{parts[1]} #{parts[3]}</title>{extra}<h1>{url.path}</h1>")
            title = urllib.parse.unquote(url.path.strip("/")) or "Home"
            return self.send(200, f"<!doctype html><title>{title}</title><h1>{title}</h1>")

        def log_message(self, *args):
            pass

    return Handler


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


def folder_js(name):
    return ("[...document.querySelectorAll('.row.folder')].find(e => e.querySelector('.title').textContent == "
            + json.dumps(name) + ")")


# The rows of a folder as drawn: [title, kind, dot drawn, on screen]; the folder's count and kind.
ROWS = """
(() => {
  const f = %s;
  if (!f) return null;
  const rows = [];
  for (let e = f.nextElementSibling; e && e.hasAttribute('infolder'); e = e.nextElementSibling) {
    rows.push([e.querySelector('.title').textContent,
               e.classList.contains('ghsso') ? 'sso' : e.classList.contains('ghsignin') ? 'signin' :
                 e.getAttribute('gh') || 'tab',
               e.hasAttribute('ghnew') && getComputedStyle(e, '::after').content != 'none',
               e.hasAttribute('selected')]);
  }
  return {rows, count: getComputedStyle(f, '::after').content, github: f.getAttribute('github'),
          key: f.dataset.ghkey || null, open: f.hasAttribute('open'), lit: f.hasAttribute('menuopen')};
})()
"""
# A row's icon: its state, colour and shape, and the four state colours as they should be drawn.
ICON = """
(() => {
  const row = [...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == %s);
  const icon = row.querySelector('span.icon');
  const style = getComputedStyle(icon);
  const probe = document.createElement('i');
  row.append(probe);
  const want = {};
  for (const k of ['open', 'draft', 'merged', 'closed']) {
    probe.style.color = 'var(--arcla-gh-' + k + ')';
    want[k] = getComputedStyle(probe).color;
  }
  probe.remove();
  return {state: row.getAttribute('gh'), color: style.backgroundColor,
          mask: decodeURIComponent(style.maskImage || style.webkitMaskImage), want, shown: !icon.hidden,
          others: [...row.querySelectorAll('img.icon, .icon.spinner')].filter(e => !e.hidden).length};
})()
"""
# Contrast of the four state colours against both ends of the sidebar's colour, for every colour of
# space in light and dark (WCAG contrast ratio): those under 3:1.
CONTRAST = """
(() => {
  const lum = c => {
    const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(Number).map(v => v / 255)
        .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const rgb = v => {
    canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = v; canvas.fillRect(0, 0, 1, 1);
    const d = canvas.getImageData(0, 0, 1, 1).data; return `rgb(${d[0]}, ${d[1]}, ${d[2]})`;
  };
  const row = document.querySelector('.row.tab[gh]');
  const root = document.documentElement;
  const was = root.getAttribute('arcla-mode');
  const out = [];
  let pairs = 0;
  for (const c of arcla.look.COLOURS) for (const dark of [false, true]) {
    root.setAttribute('arcla-mode', dark ? 'dark' : 'light');
    const look = arcla.look.lookOf(c, dark);
    for (const end of ['--arcla-bg1', '--arcla-bg2']) {
      const bg = rgb(look[end]);
      for (const k of ['open', 'draft', 'merged', 'closed']) {
        const r = ratio(rgb(getComputedStyle(row).getPropertyValue('--arcla-gh-' + k).trim()), bg);
        pairs++;
        if (r < 3) out.push([c.id, dark ? 'dark' : 'light', end, k, Math.round(r * 100) / 100]);
      }
    }
  }
  root.setAttribute('arcla-mode', was);
  return {low: out, pairs};
})()
"""

VK_UP, VK_DOWN, VK_RIGHT, VK_RETURN, VK_ESCAPE = 0x26, 0x28, 0x27, 0x0D, 0x1B


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    gh = FakeGitHub()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(gh))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_port
    base = f"http://localhost:{port}"
    s = {"n": 0}
    problems = []

    def start(*extra, profile=None):
        s["proc"], s["browser"], s["profile"] = cdp.launch(
            args.binary, args=[f"--arcla-github-base={base}", "--arcla-test-files", *extra], profile=profile)
        s["sidebar"] = s["browser"].page("chrome://arcla/")
        s["sidebar"].wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        # What the folder's menu is asked to show (the menu itself is the system's: its lines cannot be read).
        s["sidebar"].js("""(() => {
          const h = arcla.top.handler, real = h.showGithubMenu.bind(h);
          h.showGithubMenu = (key, x, y, menu) => { window._ghMenu = menu; return real(key, x, y, menu); };
        })()""")

    def stop(keep=False):
        cdp.quit(s["proc"], s["browser"], s["profile"], keep_profile=keep)

    def js(expression):
        return s["sidebar"].js(expression)

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(f"step {s['step']}: {text}")
        return ok

    def do(text):
        s["n"] += 1
        s["step"] = f"{s['n']}. {text}"
        step(s["step"])

    def shot(tag):
        time.sleep(0.5)
        s["browser"].screenshot(os.path.join(args.out, f"github-{s['n']:02d}-{tag}.png"))

    def rows(name):
        return js(ROWS % folder_js(name))

    def labels(name):
        r = rows(name)
        return [x[0] for x in r["rows"]] if r else None

    def wait_for(get, test, what, timeout=10):
        end = time.time() + timeout
        while True:
            value = get()
            if test(value):
                return value
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what}; last: {value}")
            time.sleep(0.1)

    def wait_labels(name, want, what):
        try:
            wait_for(lambda: labels(name), lambda v: v == want, what, timeout=6)
        except AssertionError:
            check(False, f"{what}: {labels(name)}, wanted {want}")

    def away():
        """The pointer off the rows: a row under it shows its close button instead of its dot."""
        s["sidebar"].send("Input.dispatchMouseEvent", type="mouseMoved", x=125, y=840, button="none", buttons=0)
        time.sleep(0.2)

    def row_center(title, selector=".row"):
        r = js("(() => { const e = [...document.querySelectorAll(%s)].find(e => "
               "e.querySelector('.title')?.textContent == %s); if (!e) return null; "
               "e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); "
               "return [r.x + r.width / 2, r.y + r.height / 2]; })()" % (json.dumps(selector), json.dumps(title)))
        assert r, f"no row {title!r} on screen"
        return r

    def click(title, selector=".row", button="left"):
        x, y = row_center(title, selector)
        for kind in ("mousePressed", "mouseReleased"):
            s["sidebar"].send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button=button, clickCount=1)
        time.sleep(0.5)
        if button == "left":
            away()

    def keys(root, *vks):
        for vk in vks:
            user32.PostMessageW(root, 0x0100, vk, 0)
            time.sleep(0.25)

    def gone(root):
        wait_for(lambda: root in popups(s["browser"].pid), lambda v: not v, "the menu to close")
        time.sleep(0.3)

    def folder_menu(name):
        """Right-click the folder's row: its menu (a window of its own). Returns it."""
        before = popups(s["browser"].pid)
        click(name, ".row.folder", button="right")
        root, _ = new_popup(s["browser"].pid, before, f"the menu of {name}")
        time.sleep(0.4)
        return root

    def sidebar_menu():
        before = popups(s["browser"].pid)
        js("arcla.top.handler.showSidebarMenu(120, 600)")
        root, _ = new_popup(s["browser"].pid, before, "the sidebar's menu")
        time.sleep(0.4)
        return root

    def grab(root, tag):
        width, height, data = cdp._grab_window(root)
        cdp._write_png(os.path.join(args.out, f"github-{s['n']:02d}-{tag}.png"), width, height, data)

    def refreshed(name, action=None):
        """Runs `action` (or asks for a refresh) and waits for the folder's next refresh to end."""
        key = rows(name)["key"]
        n = js("arcla.github.refreshes")
        if action is None:
            js(f"void arcla.github.refresh({json.dumps(key)})")
        else:
            action(key)
        s["sidebar"].wait(f"arcla.github.refreshes > {n}", what=f"refresh of {name}", timeout=20)
        time.sleep(0.6)  # the folder's tabs and rows follow
        return js("arcla.github.last.status")

    def state(name):
        return js(f"arcla.github.state[{json.dumps(rows(name)['key'])}]")

    def last_query(path="/pulls"):
        with gh.lock:
            return [q for p, q, *_ in gh.requests if p == path][-1]

    def asked():
        with gh.lock:
            return len(gh.requests)

    def pages(part):
        """How many tabs are at an address with `part` in it."""
        return len([t for t in s["browser"].targets() if t.get("type") == "page" and part in t.get("url", "")])

    def saved_folders():
        """The folders kept in the profile (read once the browser has quit)."""
        with open(os.path.join(s["profile"], "Default", "Preferences"), encoding="utf-8") as f:
            return json.load(f).get("arcla", {}).get("github", {}).get("folders", {})

    FIX = gh.pr("acme/web", 41, "Fix sidebar width when it is resized", updated=day("2026-11-29T08:00:00Z"))
    MAC = gh.pr("acme/web", 40, "Add the Mac preview script", roles=("review",), updated=day("2026-11-29T09:00:00Z"))
    LOOK = gh.pr("acme/api", 12, "Space look: colour or theme", roles=(), updated=day("2026-11-29T07:00:00Z"))
    DROP = gh.pr("acme/api", 11, "Drop tabs into folders", updated=day("2026-11-27T09:00:00Z"))
    gh.prs = [MAC, FIX, LOOK, DROP]
    gh.issues = [
        {"repo": "acme/web", "number": 7, "title": "Sidebar flickers on resize", "roles": {"assignee"},
         "author": "mona", "updated": day("2026-11-29T08:00:00Z")},
    ]

    start(page_url("Alpha"))
    kept = False
    try:
        sidebar = s["sidebar"]
        do("An ordinary, empty folder to come back to")
        js("document.querySelector('#arcla-new-folder').click()")
        sidebar.wait("document.activeElement?.matches('.arcla-folder-name')", what="the folder's name box")
        js("(() => { const i = document.activeElement; i.value = 'Reading'; "
           "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()")
        wait_for(lambda: rows("Reading"), lambda r: r and r["rows"] == [] and not r["github"], "the folder Reading")

        do("The sidebar's menu: New GitHub folder > Pull requests (not signed in)")
        root = sidebar_menu()
        keys(root, VK_DOWN, VK_DOWN, VK_DOWN, VK_RIGHT)  # New Tab, New Folder, New GitHub folder, its menu
        time.sleep(0.3)
        s["browser"].screenshot(os.path.join(args.out, f"github-{s['n']:02d}-sidebar-menu.png"))
        keys(root, VK_RETURN)  # Pull requests
        r = wait_for(lambda: rows("Pull requests"), lambda r: r and r["rows"] and r["rows"][0][1] == "signin",
                     "the sign-in row")
        check(r["github"] == "pulls" and r["rows"] == [["Sign in to GitHub", "signin", False, False]],
              f"not signed in, the folder holds {r}")
        q = last_query()
        check(q == f"is:pr is:open archived:false sort:updated-desc updated:>={since()} "
                   "(author:@me OR assignee:@me OR user-review-requested:@me)", f"first query: {q!r}")
        with gh.lock:
            check(all(a == "application/json,text/html" for *_, a in gh.requests), f"Accept: {gh.requests}")
        look = js("(() => { const e = document.querySelector('.row.ghsignin'); const p = document.createElement('i');"
                  "p.style.color = 'var(--arcla-accent)'; e.append(p); const want = getComputedStyle(p).color; p.remove();"
                  "const b = e.getBoundingClientRect();"
                  "return [getComputedStyle(e).color == want, "
                  "getComputedStyle(e.querySelector('.icon')).backgroundColor == want, "
                  "e.querySelector('.icon').getBoundingClientRect().x, b.height, !!e.querySelector('.close')]; })()")
        check(look == [True, True, 34, cdp.ROW, False], f"the sign-in row's look: {look}")
        above = js(f"{folder_js('Pull requests')}.getBoundingClientRect().bottom <= "
                   "document.querySelector('#arcla-divider').getBoundingClientRect().top")
        check(above, "the new folder is not above the divider")
        shot("signed-out")

        do("Click Sign in to GitHub: the sign-in page opens in a tab; once signed in the folder fills")
        click("Sign in to GitHub")
        wait_for(lambda: pages(base + "/login"), lambda n: n == 1, "the sign-in page in a tab")
        wait_for(lambda: js("document.querySelector('.row.tab[selected] .title')?.textContent"),
                 lambda t: t == "Sign in to GitHub", "the sign-in tab's row")
        check(js("!document.querySelector('.row.tab[selected]').hasAttribute('infolder')"),
              "the sign-in page is in the folder")
        r = wait_for(lambda: rows("Pull requests"), lambda r: len(r["rows"]) == 3 and all(x[1] == "open" for x in r["rows"]),
                     "the folder filled after signing in, each row with its state", timeout=15)
        check([x[0] for x in r["rows"]] == ["Add the Mac preview script", "Fix sidebar width when it is resized",
                                           "Drop tabs into folders"], f"rows after signing in: {r}")
        check(all(x[1] == "open" for x in r["rows"]), f"states after signing in: {r}")
        shot("signed-in")
        check(not any(x[2] for x in r["rows"]) and r["count"] == "none", f"dots on the first fill: {r}")
        with gh.lock:
            check("user_session=ok" in gh.requests[-1][2], "the browser's cookie did not go with the request")
            check(not gh.pages, f"rows are loaded before being clicked: {gh.pages}")
        icon = js(ICON % json.dumps("Add the Mac preview script"))
        check(icon["shown"] and icon["others"] == 0 and icon["color"] == icon["want"]["open"]
              and "M12 10.8V6.6" in icon["mask"], f"an open pull request's icon: {icon}")
        tip = js("[...document.querySelectorAll('.row.tab[gh]')][0].title")
        check(tip == "Add the Mac preview script\nacme/web#40 · octo", f"a row's tooltip: {tip!r}")

        do("Click a row: its page loads in that tab, and the row keeps the pull request's title")
        click("Add the Mac preview script")
        wait_for(lambda: list(gh.pages), lambda p: p == ["/acme/web/pull/40"], "the pull request's page")
        time.sleep(0.8)
        r = rows("Pull requests")
        check(r["rows"][0] == ["Add the Mac preview script", "open", False, True], f"the clicked row: {r}")
        check(pages(base + "/acme/web/pull/40") == 1, "the pull request's page is not in a tab")
        # Browsed away in its tab (Arc's pinned tabs): the row keeps the pull request, a slash before its
        # title; its icon takes the tab back.
        row40 = ("[...document.querySelectorAll('.row.tab')].find(r => r.querySelector('.title').textContent"
                 " == 'Add the Mac preview script')")
        s["browser"].page(base + "/acme/web/pull/40").js(f"location.href = {json.dumps(base + '/acme/web')}")
        wait_for(lambda: js(f"!!{row40}?.hasAttribute('away')"), bool, "the row away from its pull request")
        check(js(f"!{row40}.querySelector('.slash').hidden && {row40}.hasAttribute('gh')"),
              "the away row lost its slash or its pull request")
        js(f"{row40}.querySelector('.home').click()")
        wait_for(lambda: js(f"!{row40}?.hasAttribute('away')"), bool, "the row back on its pull request")
        wait_for(lambda: pages(base + "/acme/web/pull/40"), lambda n: n == 1, "the tab back on the pull request")

        do("A row left on a blank page opens its pull request again when it comes on screen")
        # (Its tab had no address and showed nothing, and its icon had nothing to take it back to.)
        s["browser"].page(base + "/acme/web/pull/40").js("location.href = 'about:blank'")
        wait_for(lambda: pages(base + "/acme/web/pull/40"), lambda n: n == 0, "the row's tab on a blank page")
        click("Alpha")
        click("Add the Mac preview script")
        wait_for(lambda: pages(base + "/acme/web/pull/40"), lambda n: n == 1, "the row back on its pull request")

        do("Two pull requests change: a dot on each and a count on the folder")
        # 41 changed (it moves up past 40, as the list is newest change first); 12 is new to the folder.
        FIX["updated"] = day("2026-11-29T10:00:00Z")
        LOOK["roles"] = {"assignee", "author"}
        LOOK["updated"] = day("2026-11-29T08:30:00Z")
        gh.prs = [FIX, MAC, LOOK, DROP]
        status = refreshed("Pull requests")
        check(status == "ok", f"refresh: {status}")
        wait_labels("Pull requests", ["Fix sidebar width when it is resized", "Add the Mac preview script",
                                      "Space look: colour or theme", "Drop tabs into folders"], "rows after the change")
        away()
        r = rows("Pull requests")
        dots = {x[0]: x[2] for x in r["rows"]}
        check(dots == {"Fix sidebar width when it is resized": True, "Add the Mac preview script": False,
                       "Space look: colour or theme": True, "Drop tabs into folders": False}, f"dots drawn: {dots}")
        check(r["count"] == '"2"', f"folder count: {r['count']}")
        badge = js(f"(() => {{ const s = getComputedStyle({folder_js('Pull requests')}, '::after'); "
                   "return [s.height, s.borderRadius, s.color, s.fontSize, s.fontWeight]; })()")
        check(badge == ["16px", "8px", "rgb(255, 255, 255)", "10px", "600"], f"the count's look: {badge}")
        shot("changed")

        do("Opening a changed pull request clears its dot")
        click("Space look: colour or theme")
        r = wait_for(lambda: rows("Pull requests"), lambda r: r["count"] == '"1"', "the count after opening one")
        check([i["changed"] for i in state("Pull requests")["items"] if i["number"] == 12] == [False],
              "the opened row is still marked changed")

        do("A merged pull request leaves at the next refresh, but not while it is on screen")
        gh.prs = [MAC, DROP]
        gh.merged = [LOOK]  # 12 was merged; 41 was closed
        refreshed("Pull requests")
        wait_for(lambda: rows("Pull requests"), lambda r: any(x[1] == "merged" and x[3] for x in r["rows"]),
                 "the merged row's state")
        st = js(ICON % json.dumps("Space look: colour or theme"))
        check(st["state"] == "merged" and st["color"] == st["want"]["merged"] and "M4 5.2c0" in st["mask"],
              f"the merged row on screen does not show the merged icon: {st}")
        shot("merged")
        got = labels("Pull requests")
        check("Fix sidebar width when it is resized" not in got, f"the closed row stayed: {got}")
        check(got == ["Add the Mac preview script", "Drop tabs into folders", "Space look: colour or theme"],
              f"with the merged row on screen: {got}")
        click("Add the Mac preview script")
        wait_labels("Pull requests", ["Add the Mac preview script", "Drop tabs into folders"], "after moving away")

        do("A failed refresh keeps the rows")
        gh.mode = "fail"
        status = refreshed("Pull requests")
        check(status == "failed", f"status {status}")
        check(labels("Pull requests") == ["Add the Mac preview script", "Drop tabs into folders"],
              f"after a failed refresh: {labels('Pull requests')}")
        gh.mode = "json"
        gh.prs += [gh.pr("acme/api", 10, "Your own pull request", roles=("author",), updated=day("2026-11-26T09:00:00Z")),
                   gh.pr("acme/api", 9, "Try a new sidebar", draft=True, updated=day("2026-11-25T09:00:00Z")),
                   # Open, yours, untouched for 20 days: out of the folder, as in Arc.
                   gh.pr("acme/api", 8, "Left open for weeks", roles=("author",), updated=day("2026-11-10T09:00:00Z"))]

        do("Right-click the folder: its options; each one changes the search")
        root = folder_menu("Pull requests")
        menu = js("window._ghMenu")
        check([menu[k] for k in ("pulls", "assigned", "review", "created", "drafts")] == [True] * 5
              and menu["interval"] == 30 and menu["repos"] == ["acme/api", "acme/web"] and menu["hidden"] == [],
              f"the menu asked for: {menu}")
        check(menu["last"].startswith("Could not refresh"), f"last refreshed after a failure: {menu['last']!r}")
        check(rows("Pull requests")["lit"], "the folder row is not lit while its menu is open")
        grab(root, "menu")
        # Created by me is on from the start: untick it (the third line), then tick it again.
        refreshed("Pull requests", lambda key: keys(root, VK_DOWN, VK_DOWN, VK_DOWN, VK_RETURN))
        gone(root)
        check(not rows("Pull requests")["lit"], "the folder row is still lit with its menu closed")
        q = last_query()
        check(q.endswith("(assignee:@me OR user-review-requested:@me)"), f"with Created by me off: {q!r}")
        check("Your own pull request" not in labels("Pull requests"), f"with Created by me off: {labels('Pull requests')}")
        root = folder_menu("Pull requests")
        check(js("window._ghMenu.created") is False, "Created by me is still ticked in the menu")
        refreshed("Pull requests", lambda key: keys(root, VK_DOWN, VK_DOWN, VK_DOWN, VK_RETURN))
        gone(root)
        q = last_query()
        check(q.endswith("(author:@me OR assignee:@me OR user-review-requested:@me)") and "draft:false" not in q
              and f"updated:>={since()}" in q.split(), f"with Created by me: {q!r}")
        wait_labels("Pull requests", ["Add the Mac preview script", "Drop tabs into folders", "Your own pull request",
                                      "Try a new sidebar"], "with Created by me")
        draft, open_ = js(ICON % json.dumps("Try a new sidebar")), js(ICON % json.dumps("Your own pull request"))
        check(draft["state"] == "draft" and open_["state"] == "open", f"states: {draft['state']} {open_['state']}")
        check(draft["color"] != open_["color"] and draft["mask"] != open_["mask"],
              f"a draft and an open pull request look the same: {draft} {open_}")
        check(open_["color"] == open_["want"]["open"] and draft["color"] == draft["want"]["draft"],
              f"colours: {open_} {draft}")
        folder_icon = js(f"(() => {{ const f = {folder_js('Pull requests')}; const p = document.createElement('i'); "
                         "p.style.color = 'var(--arcla-fg)'; f.append(p); const fg = getComputedStyle(p).color; p.remove(); "
                         "const s = getComputedStyle(f.querySelector('.icon')); "
                         "return [s.backgroundColor == fg, decodeURIComponent(s.maskImage || s.webkitMaskImage).includes('M12 10.8V6.6')]; })()")
        check(folder_icon == [True, True], f"the folder's own icon (text colour, pull-request shape): {folder_icon}")
        low = js(CONTRAST)
        check(low["pairs"] == 8 * 2 * 2 * 4 and not low["low"], f"state colours under 3:1 against the sidebar: {low}")
        shot("draft-and-open")
        root = folder_menu("Pull requests")
        refreshed("Pull requests", lambda key: keys(root, VK_DOWN, VK_DOWN, VK_DOWN, VK_DOWN, VK_RETURN))
        gone(root)
        check("draft:false" in last_query(), f"with drafts off: {last_query()!r}")
        check("Try a new sidebar" not in labels("Pull requests"), f"with drafts off: {labels('Pull requests')}")
        # Repositories (the fifth line) > acme/web (the second of its menu).
        root = folder_menu("Pull requests")
        keys(root, *[VK_DOWN] * 5, VK_RIGHT)
        time.sleep(0.3)
        s["browser"].screenshot(os.path.join(args.out, f"github-{s['n']:02d}-repositories.png"))
        refreshed("Pull requests", lambda key: keys(root, VK_DOWN, VK_RETURN))
        gone(root)
        check("-repo:acme/web" in last_query(), f"with acme/web unticked: {last_query()!r}")
        # The one on screen stays until another tab is (as a merged one does).
        wait_labels("Pull requests", ["Drop tabs into folders", "Your own pull request", "Add the Mac preview script"],
                    "with acme/web unticked")
        check(js("Object.values(arcla.github.marks_.rows).filter(r => r.gone).map(r => r.id)") == ["acme/web#40"],
              "the unticked repository's row on screen is not marked to go")
        click("Drop tabs into folders")
        wait_labels("Pull requests", ["Drop tabs into folders", "Your own pull request"], "after moving away")

        do("Refresh every: a folder refreshes when its interval is up, not before")
        root = folder_menu("Pull requests")
        check(js("[window._ghMenu.hidden, window._ghMenu.drafts]") == [["acme/web"], False],
              f"the menu after the changes: {js('window._ghMenu')}")
        keys(root, *[VK_DOWN] * 6, VK_RIGHT, VK_RETURN)  # Refresh every > 5 minutes
        gone(root)
        check(state("Pull requests")["interval"] == 5, f"interval {state('Pull requests')['interval']}")
        count = asked()
        js("for (const key of arcla.github.keys()) arcla.github.refreshIfDue(key)")
        time.sleep(1)
        check(asked() == count, "refreshed before its interval was up")
        refreshed("Pull requests", lambda key: js(
            f"(() => {{ const st = arcla.github.state[{json.dumps(key)}]; "
            "st.lastRefresh = st.lastAttempt = Date.now() - 6 * 60 * 1000; "
            "for (const key of arcla.github.keys()) arcla.github.refreshIfDue(key); })()"))
        check(asked() == count + 1, f"no refresh once the interval was up ({asked() - count})")

        do("The older HTML list: one search per kind of pull request, merged, newest first")
        gh.mode = "html"
        count = asked()
        status = refreshed("Pull requests")
        with gh.lock:
            qs = [q for p, q, *_ in gh.requests[count:]]
        check(status == "ok" and len(qs) == 4 and " OR " in qs[0] and all(" OR " not in q for q in qs[1:]),
              f"HTML searches: {status} {qs}")
        check(labels("Pull requests") == ["Drop tabs into folders", "Your own pull request"],
              f"HTML rows: {labels('Pull requests')}")
        gh.mode = "json"

        do("Dragging a tab into the GitHub folder is refused")
        s["browser"].new_tab(page_url("Notes"))
        sidebar.wait("[...document.querySelectorAll('.row.tab .title')].some(e => e.textContent == 'Notes')",
                     what="the row Notes")
        time.sleep(0.5)
        x, y = row_center("Your own pull request")
        at = press_and_move(sidebar, "Notes", y - 4)
        lit = js("[...document.querySelectorAll('.row.folder[droptarget] .title')].map(e => e.textContent)")
        check("Pull requests" not in lit, f"the GitHub folder was lit as a drop target: {lit}")
        shot("refused")
        mouse(sidebar, "mouseReleased", at[0], at[1], 0)
        time.sleep(0.8)
        check(labels("Pull requests") == ["Drop tabs into folders", "Your own pull request"],
              f"after the drop the folder holds {labels('Pull requests')}")
        check(js("[...document.querySelectorAll('.row.tab')].filter(e => e.querySelector('.title').textContent == 'Notes')"
                 ".map(e => e.hasAttribute('infolder'))") == [False], "Notes went into a folder")
        # (By the browser too, whatever asks.)
        js("(() => { const id = e => e.dataset.id.split(':')[0]; "
           "const notes = [...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == 'Notes'); "
           f"arcla.top.handler.moveTab(id(notes), 'folder', {folder_js('Pull requests')}.dataset.holder, ''); }})()")
        time.sleep(0.8)
        check(labels("Pull requests") == ["Drop tabs into folders", "Your own pull request"],
              f"asked of the browser, the folder holds {labels('Pull requests')}")

        do("Dragging a pull request out makes it an ordinary tab")
        bottom = js("(() => { const r = [...document.querySelectorAll('#rows > .row.tab')].at(-1).getBoundingClientRect(); "
                    "return r.y + r.height + 10; })()")
        drag(sidebar, "Drop tabs into folders", bottom)
        time.sleep(0.8)
        # (Out of the folder it has its page's own title, as any tab.)
        out = js("(() => { const e = [...document.querySelectorAll('.row.tab')].find(e => "
                 "e.querySelector('.title').textContent == 'acme/api #11'); "
                 "return e && [e.hasAttribute('infolder'), e.getAttribute('gh'), e.title, arcla.github.marks_.outside]; })()")
        check(out == [False, None, "", ["acme/api#11"]], f"the dragged-out row: {out}")
        refreshed("Pull requests")
        twice = js("[...document.querySelectorAll('.row.tab .title')].filter(e => "
                   "['Drop tabs into folders', 'acme/api #11'].includes(e.textContent)).length")
        check(twice == 1 and labels("Pull requests") == ["Your own pull request"],
              f"the dragged-out pull request came back into the folder ({twice} rows; {labels('Pull requests')})")

        do("Issues assigned to me")
        root = sidebar_menu()
        keys(root, VK_DOWN, VK_DOWN, VK_DOWN, VK_RIGHT, VK_DOWN, VK_RETURN)
        r = wait_for(lambda: rows("Issues"), lambda r: r and r["rows"] and r["rows"][0][1] != "signin",
                     "the issues folder")
        check(r["github"] == "issues" and [x[0] for x in r["rows"]] == ["Sidebar flickers on resize"],
              f"issues folder: {r}")
        check(last_query("/issues/assigned") == "is:issue is:open archived:false sort:updated-desc assignee:@me",
              f"issues query: {last_query('/issues/assigned')!r}")
        icons = js(f"(() => {{ const shape = e => decodeURIComponent(getComputedStyle(e).maskImage || getComputedStyle(e).webkitMaskImage); "
                   f"const f = {folder_js('Issues')}; "
                   "return [shape(f.querySelector('.icon')), shape(f.nextElementSibling.querySelector('span.icon'))]"
                   ".map(m => m.includes(\"r='6'\")); })()")
        check(icons == [True, True], f"the issue icon on the folder and its row: {icons}")
        root = folder_menu("Issues")
        check(js("window._ghMenu.pulls") is False, "the issues folder's menu has the pull request options")
        grab(root, "issues-menu")
        keys(root, VK_ESCAPE)
        gone(root)
        shot("issues")

        do("Rename, from the folder's menu: the name is typed in place")
        for name, to in (("Issues", "My issues"), ("My issues", "Issues")):
            root = folder_menu(name)
            keys(root, VK_UP, VK_UP, VK_RETURN)  # Delete folder is the last line, Rename the one above
            gone(root)
            sidebar.wait("document.activeElement?.matches('.arcla-folder-name')", what="the folder's name box")
            check(js("document.activeElement.value") == name, f"the name to change: {js('document.activeElement.value')}")
            js("(() => { const i = document.activeElement; i.value = " + json.dumps(to) + "; "
               "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()")
            r = wait_for(lambda: rows(to), lambda r: r, f"the folder named {to}")
            check(r["github"] == "issues" and [x[0] for x in r["rows"]] == ["Sidebar flickers on resize"],
                  f"the renamed folder: {r}")

        do("Export Spaces leaves the GitHub folders out")
        out = os.path.join(s["profile"], "spaces-out.json")
        js(f"arcla.top.handler.exportSpaces({json.dumps(out)})")
        wait_for(lambda: os.path.exists(out), lambda v: v, "the exported file")
        sheet = s["browser"].page("chrome://arcla/sheet.html")
        sheet.wait("[...document.querySelectorAll('#arcla-arc button')].some(b => b.textContent == 'Close')",
                   what="the sheet's Close")
        time.sleep(0.4)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        made = json.loads(text)
        names = [i.get("name") for sp in made["spaces"] for i in sp["pinned"] if i.get("type") == "folder"]
        check(names == ["Reading"] and "/pull/" not in text.replace("/pull/11", "") and "/issues/" not in text,
              f"the folders in the file: {names}; {text[:600]}")
        sheet.js("[...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == 'Close').setAttribute('data-press', '')")
        sheet.click("#arcla-arc button[data-press]")
        time.sleep(0.6)

        do("An ended session (sent to the sign-in page) shows Sign in to GitHub, not an empty folder")
        gh.mode = "expired"
        status = refreshed("Pull requests")
        r = rows("Pull requests")
        check(status == "signin" and [x[1] for x in r["rows"]] == ["signin"], f"after the session ended: {status} {r}")
        gh.mode = "json"
        refreshed("Pull requests")
        away()
        r = rows("Pull requests")
        check([x[0] for x in r["rows"]] == ["Your own pull request"] and r["count"] == '"1"',
              f"signed in again, the rows and what was seen of them come back: {r}")

        do("An organization behind single sign-on: a row to sign in to it, then its pull requests")
        SSO_PR = gh.pr("megacorp/app", 30, "Behind single sign-on", roles=("author",),
                       updated=day("2026-11-30T12:00:00Z"))
        gh.prs.insert(0, SSO_PR)
        gh.sso = {"megacorp"}
        for form, mode in (("link", "json"), ("names", "json"), ("link", "html")):
            gh.sso_form, gh.mode = form, mode
            status = refreshed("Pull requests")
            r = rows("Pull requests")
            check(status == "ok" and [x[0] for x in r["rows"]] == ["Sign in to megacorp (SSO)", "Your own pull request"]
                  and r["rows"][0][1] == "sso" and r["count"] == '"1"',
                  f"{form} {mode}: {status} {r}")
        gh.mode = "json"
        refreshed("Pull requests")
        shot("sso")
        click("Sign in to megacorp (SSO)", ".row.ghsso")
        wait_for(lambda: pages(base + "/orgs/megacorp/sso"), lambda n: n == 1, "the single sign-on page in a tab")
        # (Coming back from the sign-on, the folder asks GitHub again by itself.)
        wait_labels("Pull requests", ["Behind single sign-on", "Your own pull request"], "after the single sign-on")
        r = rows("Pull requests")
        check(r["rows"][0][1] != "sso" and state("Pull requests").get("sso") == [], f"signed in to megacorp: {r}")
        for t in s["browser"].targets():
            if "/orgs/megacorp/sso" in t.get("url", ""):
                urllib.request.urlopen(f"http://127.0.0.1:{s['browser'].port}/json/close/{t['id']}", timeout=10).close()
        gh.prs.remove(SSO_PR)
        gh.sso = set()
        refreshed("Pull requests")
        wait_labels("Pull requests", ["Your own pull request"], "the single sign-on's pull request gone again")

        do("An answer that cannot be read keeps the rows: another site, an unknown page, unknown fields")
        for mode in ("elsewhere", "unknown", "fields"):
            gh.mode = mode
            status = refreshed("Pull requests")
            check(status == "failed" and labels("Pull requests") == ["Your own pull request"],
                  f"{mode}: {status} {labels('Pull requests')}")
        count = asked()
        js(f"arcla.github.state[{json.dumps(rows('Pull requests')['key'])}].lastAttempt = 0")
        click("Your own pull request")
        click("Alpha")
        time.sleep(1)
        check(asked() == count, "after a failed refresh, leaving a row asked GitHub again at once")
        gh.mode = "html"
        saved_issues, gh.issues = gh.issues, []
        status = refreshed("Issues")
        check(status == "ok" and rows("Issues")["rows"] == [], f"a list that says it is empty: {status} {rows('Issues')}")
        gh.issues = saved_issues
        refreshed("Issues")
        gh.mode = "json"
        refreshed("Pull requests")

        do("An option changed while the folder is refreshing is used: GitHub is asked again")
        gh.delay = 1.5
        status = refreshed("Pull requests", lambda key: js(
            f"(() => {{ void arcla.github.refresh({json.dumps(key)}); "
            f"setTimeout(() => arcla.github.onMenu_({json.dumps(key)}, 'assigned', ''), 300); }})()"))
        q = last_query()
        check(status == "ok" and "assignee:@me" not in q and "author:@me" in q, f"with Assigned to me off: {status} {q!r}")
        gh.delay = 0
        refreshed("Pull requests", lambda key: js(f"arcla.github.onMenu_({json.dumps(key)}, 'assigned', '')"))
        check("assignee:@me" in last_query(), f"with Assigned to me on again: {last_query()!r}")

        do("A pull request taken out and put into an ordinary folder does not come back as a second one")
        gh.prs.append(gh.pr("acme/api", 15, "Moved to a folder", updated=day("2026-11-20T09:00:00Z")))
        refreshed("Pull requests")
        wait_for(lambda: labels("Pull requests"), lambda v: "Moved to a folder" in v, "the new row")
        js("(() => { const id = e => e.dataset.id.split(':')[0]; "
           "const row = [...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == 'Moved to a folder'); "
           f"arcla.top.handler.moveTab(id(row), 'folder', {folder_js('Reading')}.dataset.holder, ''); }})()")
        wait_for(lambda: labels("Reading"), lambda v: v == ["Moved to a folder"], "the row in Reading")
        refreshed("Pull requests")
        where = [labels("Reading"), "Moved to a folder" in labels("Pull requests"),
                 js("arcla.github.marks_.outside.includes('acme/api#15')")]
        check(where == [["Moved to a folder"], False, True], f"the moved pull request: {where}")
        gh.prs = [p for p in gh.prs if p["number"] != 15]
        js("[...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == 'Moved to a folder')"
           ".querySelector('.close').click()")
        wait_for(lambda: labels("Reading"), lambda v: v == [], "Reading empty again")
        refreshed("Pull requests")

        do("Signed out: the sign-in page opens on a click only, not when a closed tab brings another up")
        gh.mode = "expired"
        refreshed("Pull requests")
        had = pages("/login")
        s["browser"].new_tab(page_url("Robots"))
        sidebar.wait("document.querySelector('.row.tab[selected] .title')?.textContent == 'Robots'", what="the row Robots")
        js("document.querySelector('.row.tab[selected] .close').click()")
        time.sleep(1.2)
        check(pages("/login") == had, f"closing a tab opened the sign-in page: {had} -> {pages('/login')}")
        click("Sign in to GitHub")
        wait_for(lambda: pages("/login"), lambda n: n == had + 1, "one sign-in page for one click")
        time.sleep(2)  # a tab of the site asks again, once
        check(pages("/login") == had + 1, f"sign-in pages after the click: {had} -> {pages('/login')}")
        js("document.querySelector('.row.tab[selected] .close').click()")
        time.sleep(0.5)
        click("Alpha")
        gh.mode = "json"
        refreshed("Pull requests")

        # A change to come back to after the restart.
        gh.prs.insert(0, gh.pr("acme/api", 14, "Restart keeps the folder", updated=day("2026-11-29T12:00:00Z")))
        refreshed("Pull requests")
        wait_for(lambda: labels("Pull requests"), lambda v: v == ["Restart keeps the folder", "Your own pull request"],
                 "the rows before the restart")
        away()
        # On screen when the browser quits, left on a blank page: it loads its pull request after the restart.
        click("Restart keeps the folder")
        wait_for(lambda: pages("/acme/api/pull/14"), lambda n: n == 1, "the row's pull request")
        s["browser"].page(base + "/acme/api/pull/14").js("location.href = 'about:blank'")
        wait_for(lambda: pages("/acme/api/pull/14"), lambda n: n == 0, "the row on a blank page")
        before = rows("Pull requests")
        shot("before-restart")
        time.sleep(3)  # the session is written every few seconds

        do("Restart: the empty folder, the GitHub folders, their options and which rows were seen come back")
        stop(keep=True)
        kept = True
        start("--restore-last-session", profile=s["profile"])
        kept = False
        sidebar = s["sidebar"]
        wait_for(lambda: js("[...document.querySelectorAll('.row.folder .title')].map(e => e.textContent)"),
                 lambda v: v == ["Reading", "Pull requests", "Issues"], "the folders restored", timeout=30)
        wait_for(lambda: pages("/acme/api/pull/14"), lambda n: n == 1,
                 "the blank row on screen at the restart back on its pull request")
        time.sleep(2)
        away()
        r = rows("Reading")
        check(r and r["rows"] == [] and not r["github"], f"the empty folder after restart: {r}")
        after = rows("Pull requests")
        check(after["github"] == "pulls" and [x[:3] for x in after["rows"]] == [x[:3] for x in before["rows"]]
              and after["count"] == before["count"], f"the GitHub folder after restart: {after} (before: {before})")
        st = state("Pull requests")
        check(st["options"] == {"assigned": True, "review": True, "created": True, "drafts": False}
              and st["hiddenRepos"] == ["acme/web"] and st["interval"] == 5,
              f"options after restart: {st['options']} {st['hiddenRepos']} {st['interval']}")
        check(rows("Issues")["github"] == "issues" and labels("Issues") == ["Sidebar flickers on resize"],
              f"the issues folder after restart: {rows('Issues')}")
        shot("after-restart")

        do("Close a pull request on its page, then leave its row: the folder asks again and the row goes")
        click("Your own pull request")
        time.sleep(11)  # past the 10 seconds between two of these refreshes
        with gh.lock:
            count = len(gh.requests)
            gh.prs = [p for p in gh.prs if p["number"] != 10]  # closed on the site: the page stays where it is
        click("Restart keeps the folder")
        wait_labels("Pull requests", ["Restart keeps the folder"], "after leaving the closed one")
        check(asked() > count, "leaving the row did not ask GitHub again")

        do("A row closed by hand stays away until its pull request changes")
        # (The older list says when each one last changed; the newer one only their order.)
        gh.mode = "html"
        NEW = gh.pr("acme/api", 16, "Closed by hand", updated=day("2026-11-29T13:00:00Z"))
        gh.prs.insert(0, NEW)
        refreshed("Pull requests")
        wait_labels("Pull requests", ["Closed by hand", "Restart keeps the folder"], "the new row")
        js("[...document.querySelectorAll('.row.tab')].find(e => e.querySelector('.title').textContent == 'Closed by hand')"
           ".querySelector('.close').click()")
        wait_labels("Pull requests", ["Restart keeps the folder"], "the row closed")
        refreshed("Pull requests")
        check(labels("Pull requests") == ["Restart keeps the folder"],
              f"the closed row came back at the next refresh: {labels('Pull requests')}")
        NEW["updated"] = day("2026-11-29T14:00:00Z")
        refreshed("Pull requests")
        wait_labels("Pull requests", ["Closed by hand", "Restart keeps the folder"], "back once it changed")
        gh.mode = "json"
        refreshed("Pull requests")
        check(labels("Pull requests") == ["Closed by hand", "Restart keeps the folder"],
              f"with the newer list again: {labels('Pull requests')}")

        do("Live: a push on a row's channel or on the notifications asks GitHub again at once")
        gh.live = True
        key = rows("Pull requests")["key"]
        # The rows' pages were read without channels so far (live was off): read again now.
        js(f"(() => {{ arcla.github.live_.clear(); arcla.github.listen_({json.dumps(key)}); }})()")
        wait_for(lambda: js("arcla.github.liveOpen"), bool, "the live socket open")
        rows_now = [p for p in gh.prs if p["title"] in labels("Pull requests")]
        wanted = {c for p in rows_now for c in gh.channels(f"/{p['repo']}/pull/{p['number']}")}
        wanted.add("notification-changed:42")
        heard = wait_for(lambda: set(gh.subscribed), lambda v: wanted <= v, "the subscriptions")
        check(not any(c.endswith(":timeline") for c in heard), f"a comment-level channel was asked for: {heard}")
        with gh.lock:
            reads = list(gh.live_reads)
        check(reads and all("user_session=ok" in c for _, c in reads),
              f"the rows' pages were not read with the site's cookie: {reads}")
        shot("live")
        # Closed on the site: GitHub pushes on the pull request's channel, the row goes in seconds.
        with gh.lock:
            count = len(gh.requests)
            gh.prs = [p for p in gh.prs if p is not NEW]
        began = time.time()
        gh.push(f"pull_request:{100000 + NEW['number']}")
        wait_labels("Pull requests", ["Restart keeps the folder"], "the pushed row gone")
        took = time.time() - began
        check(took < 3, f"the row took {took:.1f} s to go after the push")
        check(asked() > count, "the push did not ask GitHub again")
        # Reopened: the row left the folder but its channels are still heard, so it comes back in seconds.
        NEW["updated"] = day("2026-11-29T15:00:00Z")
        gh.prs.insert(0, NEW)
        began = time.time()
        gh.push(f"pull_request:{100000 + NEW['number']}")
        wait_labels("Pull requests", ["Closed by hand", "Restart keeps the folder"], "the reopened row")
        took = time.time() - began
        check(took < 5, f"the reopened row took {took:.1f} s after the push")
        with gh.lock:
            gh.prs = [p for p in gh.prs if p is not NEW]
        gh.push(f"pull_request:{100000 + NEW['number']}")
        wait_labels("Pull requests", ["Restart keeps the folder"], "the row closed again")
        # A review asked of you: GitHub pushes on your notifications; the new row comes in seconds.
        ASKED = gh.pr("acme/api", 17, "Review asked of you", roles=("review",), updated=day("2026-11-30T09:00:00Z"))
        gh.prs.insert(0, ASKED)
        began = time.time()
        gh.push("notification-changed:42")
        wait_labels("Pull requests", ["Review asked of you", "Restart keeps the folder"], "the new row pushed")
        took = time.time() - began
        check(took < 4, f"the new row took {took:.1f} s after the push")
        # GitHub's list lags its push (a reopened pull request is in it seconds later): asked again, it comes.
        LATE = gh.pr("acme/api", 18, "In the list late", roles=("review",), updated=day("2026-11-30T10:00:00Z"))
        began = time.time()
        gh.push("notification-changed:42")
        time.sleep(3)
        gh.prs.insert(0, LATE)
        wait_labels("Pull requests", ["In the list late", "Review asked of you", "Restart keeps the folder"],
                    "the late row")
        took = time.time() - began
        # The first ask may wait up to 3 s (PUSH_GAP after the push above), the next is 5 s after it.
        check(took < 10, f"the late row took {took:.1f} s after the push")
        # News on a channel no folder hears asks nothing (after the push's own asking again is over).
        time.sleep(16)
        count = asked()
        gh.push("pull_request:999999")
        time.sleep(2.5)
        check(asked() == count, "news on another channel asked GitHub again")
        # GitHub closes the socket: it connects again, asks for the same channels and refreshes.
        with gh.lock:
            before, gh.subscribed = gh.connections, []
            count = len(gh.requests)
        with gh.lock:
            read_before = len(gh.live_reads)
        gh.drop()
        wait_for(lambda: gh.connections, lambda n: n > before, "the socket made again", timeout=12)
        wait_for(lambda: set(gh.subscribed), lambda v: "notification-changed:42" in v, "subscribed again")
        wait_for(lambda: asked(), lambda n: n > count, "a refresh after the socket came back", timeout=8)
        # (A row's page was read again for a fresh socket address: the old one may have run out.)
        with gh.lock:
            check(len(gh.live_reads) > read_before, "no row's page was read again after the drop")
        # A socket closed as soon as it opens is retried ever later, not every 2 s.
        with gh.lock:
            gh.reject = True
            first = len(gh.opened)
        gh.drop()
        wait_for(lambda: len(gh.opened), lambda n: n >= first + 3, "three tries", timeout=30)
        with gh.lock:
            times = gh.opened[first:first + 3]
            gh.reject = False
        gaps = [b - a for a, b in zip(times, times[1:])]
        check(gaps[1] > gaps[0] * 1.5, f"the wait between tries did not grow: {gaps}")
        wait_for(lambda: js("arcla.github.liveOpen"), bool, "the live socket open again", timeout=80)
        gh.live = False

        do("Delete folder, from the folder's menu")
        root = folder_menu("Pull requests")
        keys(root, VK_UP, VK_RETURN)  # the last line
        gone(root)
        left = wait_for(lambda: js("[[...document.querySelectorAll('.row.folder .title')].map(e => e.textContent), "
                                   "Object.values(arcla.github.state).map(s => s.kind)]"),
                        lambda v: v[0] == ["Reading", "Issues"], "the folder deleted")
        check(left == [["Reading", "Issues"], ["issues"]], f"after deleting: {left}")
        # (The one dragged out earlier is an ordinary tab and stays.)
        check(pages("/pull/") == pages("/pull/11") == 1, f"the deleted folder's tabs are still open: {pages('/pull/')}")
        time.sleep(1)
        issues_key = rows("Issues")["key"]
        stop(keep=True)
        kept = True
        saved = saved_folders()
        check(list(saved) == [issues_key], f"the folders kept in the profile: {list(saved)}, wanted {[issues_key]}")

        do("An ordinary folder made a GitHub folder (as Arc's live folder imported): its pull request's tab is its row")
        start(profile=s["profile"])
        kept = False
        sidebar = s["sidebar"]
        gh.prs.insert(0, gh.pr("acme/api", 16, "Kept as it was", updated=day("2026-11-30T12:00:00Z")))
        gh.prs.insert(1, gh.pr("acme/api", 17, "Browsed away from", updated=day("2026-11-30T11:00:00Z")))
        for path in (base + "/acme/api/pull/16", base + "/acme/api/pull/17", page_url("Robots")):
            was = js("document.querySelector('.row.tab[selected]')?.dataset.id || ''")
            s["browser"].new_tab(path)
            sidebar.wait(f"(document.querySelector('.row.tab[selected]')?.dataset.id || '') != {json.dumps(was)}",
                         what=f"the tab {path}")
            time.sleep(0.8)
            if path.endswith("/17"):
                # Away to its organization's page before it was a row: its pull request is in its history.
                page = s["browser"].page(path)
                page.js(f"location.href = {json.dumps(base + '/orgs/acme')}")
                page.wait("location.pathname == '/orgs/acme'", what="the organization's page")
                time.sleep(0.5)
            js("(() => { const row = document.querySelector('.row.tab[selected]'); "
               f"arcla.top.handler.moveTab(row.dataset.id.split(':')[0], 'folder', {folder_js('Reading')}.dataset.holder, ''); }})()")
            time.sleep(0.6)
        wait_for(lambda: len(labels("Reading")), lambda n: n == 3, "three tabs in Reading")
        tabs16 = pages("/acme/api/pull/16")
        root = folder_menu("Reading")
        keys(root, VK_DOWN, VK_DOWN, VK_DOWN, VK_RETURN)  # Make a GitHub Folder: Pull Requests
        gone(root)
        r = wait_for(lambda: rows("Reading"), lambda r: r and r["github"] and "Kept as it was" in labels("Reading"),
                     "Reading a GitHub folder with the pull request's tab as its row")
        check(pages("/acme/api/pull/16") == tabs16 == 1, f"the pull request's tab was not kept: {tabs16} -> {pages('/acme/api/pull/16')}")
        r = wait_for(lambda: js("(() => { const row = [...document.querySelectorAll('.row.tab')].find(e => "
                                "e.querySelector('.title').textContent == 'Browsed away from'); "
                                "return row && [row.hasAttribute('away'), !row.querySelector('.home').hidden]; })()"),
                     lambda v: v == [True, True], "the row away from its pull request, with its way back")
        check(pages("/orgs/acme") == 1 and pages("/acme/api/pull/17") == 0, "the browsed-away tab was not kept as it was")
        check("Robots" not in labels("Reading") and js("[...document.querySelectorAll('.row.tab .title')].some(e => e.textContent == 'Robots')"),
              f"the other tab went under the folder: {labels('Reading')}")
        time.sleep(1)
        stop(keep=True)
        kept = True
        saved = saved_folders()
        check(len(saved) == 2, f"the folders kept in the profile: {list(saved)}")

        do("A private window's GitHub folder leaves nothing in the profile")
        start("--incognito", profile=s["profile"])
        kept = False
        sidebar = s["sidebar"]
        check(js("Object.keys(arcla.github.state).length") == 0, "a private window has the profile's folders' state")
        js("arcla.top.handler.newGithubFolder('pulls')")
        r = wait_for(lambda: rows("Pull requests"), lambda r: r and r["key"] and
                     js(f"!!arcla.github.state[{json.dumps(r['key'])}]?.lastRefresh"),
                     "the private window's folder refreshed", timeout=15)
        # (Its private session is not signed in.)
        check([x[1] for x in r["rows"]] == ["signin"], f"the private window's folder: {r}")
        with gh.lock:
            check("user_session" not in gh.requests[-1][2], "the profile's cookie went with a private window's request")
        private_key = r["key"]
        time.sleep(1)
        stop(keep=True)
        kept = True
        again = saved_folders()
        check(again == saved and private_key not in again, f"after the private window: {list(again)}")
    finally:
        if kept:
            shutil.rmtree(s["profile"], ignore_errors=True)
        else:
            stop()
        server.shutdown()

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        return 1
    print(f"github test passed: all {s['n']} steps; screenshots in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
