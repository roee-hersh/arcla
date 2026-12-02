#!/usr/bin/env python3
"""The AI panel (docs/firefox-design.md, "AI panel"), against stand-in provider pages served here.

  ai.py BINARY [--inject] [--out DIR]

No real AI site is ever opened: the arcla.ai.urls preference points every provider at a page this
script serves on 127.0.0.1. The Claude and ChatGPT stand-ins have a text box and a Send button, as the
real ones do, and report what was sent to them; the Gemini stand-in reports the X-Firefox-Gemini
header, Copilot and Le Chat the ?q= of their address. The page asked about is served from localhost,
another origin. Clicks are synthesized inside the browser and text is selected with Marionette's
actions; the real mouse and keyboard are not used. Screenshots go to DIR (default test/out) as
ai-NN-*.png.
"""
import argparse
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402
from e2e import CLICK  # noqa: E402

MARK = "Bernoulli-7731"  # only in the article: shows that its text reached the provider
ARTICLE = f"""<!doctype html><meta charset="utf-8"><title>Ada Lovelace</title>
<body style="font:16px system-ui;margin:40px;max-width:640px">
<h1>Ada Lovelace</h1>
<p id="lead">Ada Lovelace was an English mathematician who worked on Charles Babbage's Analytical Engine.</p>
<p id="note">Her Note G describes an algorithm to compute {MARK} numbers, often called the first computer program.</p>
<p>She saw that such a machine could act on things other than numbers, such as music and letters.</p>
<p><a id="link" href="/other">Another page</a></p>
</body>"""

CHAT = """<!doctype html><meta charset="utf-8"><title>%(name)s stand-in</title>
<body style="font:14px system-ui;margin:20px">
<h3>%(name)s (stand-in)</h3>
<div id="prompt-textarea" contenteditable="true" style="border:1px solid #888;min-height:60px;padding:6px"></div>
<button aria-label="Send message" onclick="send()">Send</button>
<pre id="log"></pre>
<script>
function send() {
  const box = document.getElementById("prompt-textarea");
  const text = box.textContent;
  document.getElementById("log").textContent = text;
  fetch("/sent", { method: "POST", body: JSON.stringify({ provider: "%(id)s", text }) });
}
</script></body>"""

SIGNIN = """<!doctype html><meta charset="utf-8"><title>Sign in</title>
<body style="font:14px system-ui;margin:20px"><h3>Welcome back (stand-in)</h3><input placeholder="email"></body>"""


class Fake:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []  # (path, query, gemini header)
        self.sent = []  # {provider, text} from a Send button

    def count(self, path):
        with self.lock:
            return sum(1 for r in self.requests if r[0] == path)


def make_handler(fake):
    class Handler(http.server.BaseHTTPRequestHandler):
        def send(self, body, status=200):
            body = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(url.query).get("q", [""])[0]
            gem = urllib.parse.unquote(self.headers.get("X-Firefox-Gemini") or "")
            with fake.lock:
                fake.requests.append((url.path, q, gem))
            if url.path == "/article":
                self.send(ARTICLE)
            elif url.path in ("/claude/new", "/chatgpt"):
                name, pid = ("Claude", "claude") if "claude" in url.path else ("ChatGPT", "chatgpt")
                self.send(CHAT % {"name": name, "id": pid})
            elif url.path == "/claude/login":
                self.send(SIGNIN)
            else:
                self.send(f"<!doctype html><title>{url.path}</title><body>{url.path}</body>")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                data = json.loads(body)
            except ValueError:
                data = {}
            with fake.lock:
                fake.sent.append(data)
            self.send("ok")

        def log_message(self, *a):
            pass

    return Handler


# The middle of an element in the window, by selector (chrome).
CENTER_OF = """
  const e = document.querySelector(arguments[0]);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return r.width && r.height ? [r.x + r.width / 2, r.y + r.height / 2] : null;
"""
RECT = """
  const e = typeof arguments[0] == "string" ? document.querySelector(arguments[0]) : null;
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return [r.x, r.y, r.width, r.height].map(v => Math.round(v));
"""
PANEL = """
  const b = Arcla.aiCurrent();
  return {
    open: Arcla.aiIsOpen(),
    picking: !Arcla.aiPick.hidden,
    welcome: !Arcla.aiWelcome.hidden,
    title: Arcla.aiTitle.textContent,
    who: Arcla.aiWho.textContent,
    url: b ? b.currentURI.spec : "",
    where: Arcla.aiWhere.hidden ? "" : Arcla.aiWhere.textContent,
    button: !!document.getElementById("arcla-ai-button")?.getBoundingClientRect().width,
    space: Arcla.activeSpace.name,
    provider: Arcla.activeSpace.ai,
  };
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    fake = Fake()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(fake))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_port
    prov = f"http://127.0.0.1:{port}"
    article = f"http://localhost:{port}/article"
    profile = tempfile.mkdtemp(prefix="arcla-ai-")
    prefs = dict(ARCLA_PREFS) if args.inject else {}
    prefs["arcla.ai.urls"] = json.dumps({
        "claude": f"{prov}/claude/new",
        "chatgpt": f"{prov}/chatgpt",
        "gemini": f"{prov}/gemini",
        "copilot": f"{prov}/copilot",
        "lechat": f"{prov}/lechat",
    })
    prefs["browser.sessionstore.resume_from_crash"] = True
    prefs["browser.startup.page"] = 3
    problems = []
    n = {"step": 0, "name": ""}

    def start():
        proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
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
        time.sleep(0.6)
        m.screenshot(os.path.join(args.out, f"ai-{n['step']:02d}-{tag}.png"))

    def click(m, selector):
        p = m.wait(CENTER_OF, selector, what=f"{selector} on screen")
        m.js(CLICK, p[0], p[1], 0)
        time.sleep(0.4)

    def shortcut(m):
        m.js("""
          const mac = AppConstants.platform == "macosx";
          window.dispatchEvent(new KeyboardEvent("keydown", { code: "KeyX", key: "x", ctrlKey: true, altKey: !mac, bubbles: true }));
        """)
        time.sleep(0.4)

    def panel(m):
        return m.js(PANEL)

    def wait_sent(before, what, timeout=20):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with fake.lock:
                if len(fake.sent) > before:
                    return fake.sent[-1]
            time.sleep(0.2)
        check(False, f"nothing was sent to the provider for {what}")
        return {}

    def open_article(m):
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0]);", article)
        m.wait("return gBrowser.selectedTab.label == 'Ada Lovelace'", what="article")
        time.sleep(0.5)

    def select_text(m, selector, button=0):
        """Select a paragraph's text with a drag (Marionette's actions: trusted events in the page)."""
        m.content()
        try:
            # Marionette names tabs by handles of its own: find the article's.
            for handle in m.send("WebDriver:GetWindowHandles"):
                m.send("WebDriver:SwitchToWindow", {"handle": handle, "focus": False})
                if m.js("return location.href") == article:
                    break
            el = m.send("WebDriver:FindElement", {"using": "css selector", "value": selector})
            m.js("window.getSelection().removeAllRanges()")
            # From the paragraph's first character to its last, whatever the fonts make its width.
            x0, y0, x1, y1 = m.js("""const r = document.createRange(); r.selectNodeContents(arguments[0]);
                const rects = [...r.getClientRects()].filter(q => q.width > 0);
                const a = rects[0], z = rects[rects.length - 1];
                return [a.left + 1, a.top + a.height / 2, z.right - 1, z.top + z.height / 2].map(Math.round);""", el)
            ptr = [
                {"type": "pointerMove", "origin": "viewport", "x": x0, "y": y0},
                {"type": "pointerDown", "button": 0},
                {"type": "pointerMove", "origin": "viewport", "x": x1, "y": y1, "duration": 150},
                {"type": "pointerUp", "button": 0},
            ]
            if button == 2:
                # Right-click where the selection starts. Under xvfb there is no window manager, so X's
                # focus follows its own pointer, which stays in the middle of the screen: a menu opened
                # over that point takes the focus and Firefox closes it at once. With the panel open,
                # the end of the selection put the menu right there.
                ptr += [
                    {"type": "pointerMove", "origin": "viewport", "x": x0 + 4, "y": y0},
                ]
                ptr += [
                    {"type": "pointerDown", "button": 2},
                    {"type": "pointerUp", "button": 2},
                ]
            m.send("WebDriver:PerformActions", {"actions": [
                {"type": "pointer", "id": "mouse", "parameters": {"pointerType": "mouse"}, "actions": ptr}]})
            return m.js("return window.getSelection().toString()")
        finally:
            m.chrome()

    proc, m = start()
    try:
        step("Closed: one button in the sidebar's top row, no panel")
        p = panel(m)
        check(p["button"], "no AI button")
        check(not p["open"], "the panel is open on a fresh profile")
        btn = m.js(RECT, "#arcla-ai-button")
        side = m.js(RECT, "#sidebar-button")
        check(btn and side and side[0] - 6 <= btn[0] + btn[2] <= side[0] + 1 and abs(btn[1] - side[1]) <= 1,
              f"button {btn} is not just before the sidebar button {side}")
        shot(m, "closed")

        step("Ctrl+Alt+X opens it: first run lists the providers")
        shortcut(m)
        p = panel(m)
        check(p["open"] and p["picking"], f"not open on the provider list: {p}")
        names = m.js("return [...document.querySelectorAll('.arcla-ai-prov .name')].map(e => e.textContent)")
        check(names == ["Claude", "ChatGPT", "Gemini", "Copilot", "Le Chat"], f"providers {names}")
        check("never sees your password" in m.js("return Arcla.aiPick.textContent"), "no sign-in line")
        box = m.js(RECT, "#arcla-ai")
        page = m.js(RECT, "#tabbrowser-tabbox")
        w, h = m.js("return [window.innerWidth, window.innerHeight]")
        check(box[2] == 400, f"panel width {box[2]}, expected 400")
        check(box[0] + box[2] == w - 8, f"panel ends at {box[0] + box[2]}, expected {w - 8}")
        check(box[1] == page[1], f"panel top {box[1]} != page top {page[1]}")
        check(box[1] + box[3] == h - 8, f"panel bottom {box[1] + box[3]}, expected {h - 8}")
        check(page[0] + page[2] + 8 == box[0], f"page ends at {page[0] + page[2]}, panel starts at {box[0]}")
        shot(m, "first-run")

        step("Choosing Claude loads its page in the panel")
        click(m, ".arcla-ai-prov[data-provider='claude']")
        m.wait("return Arcla.aiCurrent()?.currentURI.spec.endsWith('/claude/new')", what="Claude stand-in")
        p = panel(m)
        check("Claude" in p["who"] and "Personal" in p["who"], f"head says {p['who']!r}")
        check(p["provider"] == "claude", f"space provider {p['provider']}")
        check(m.js("return Arcla.activeSpace.ai") == "claude" and
              '"ai":"claude"' in m.js("return Services.prefs.getStringPref('arcla.spaces')"), "choice not saved")
        check(not p["where"], f"address strip shown on the provider's own chat: {p['where']!r}")
        check(p["welcome"] and p["title"] == "Ask Claude", f"start screen on a new tab: {p}")
        check(m.js("return Arcla.aiSuggest.hidden && Arcla.aiWithPage.disabled"), "page suggestions offered on a new tab")
        check(m.js("return Arcla.aiInput.placeholder") == "Ask Claude anything…", "placeholder")
        check("Arcla never sees your password" in m.js("return Arcla.aiNote.textContent"), "no account line")
        shot(m, "claude")

        step("Its sign-in page shows its address above it")
        m.js("""Arcla.aiCurrent().fixupAndLoadURIString(arguments[0], {
                  triggeringPrincipal: Services.scriptSecurityManager.createNullPrincipal({}) });""",
             f"{prov}/claude/login")
        m.wait("return !Arcla.aiWhere.hidden", what="address strip")
        check("/claude/login" in panel(m)["where"], f"strip says {panel(m)['where']!r}")
        check(not panel(m)["welcome"], "the start screen hides the provider's sign-in page")
        shot(m, "sign-in")
        click(m, ".arcla-ai-btn.new")
        m.wait("return Arcla.aiCurrent()?.currentURI.spec.endsWith('/claude/new') && Arcla.aiWhere.hidden",
               what="new chat")
        check(panel(m)["welcome"], "New chat does not bring the start screen back")

        step("Summarize sends the page's text to the provider")
        open_article(m)
        p = panel(m)
        check(p["welcome"] and p["title"] == "Ada Lovelace", f"start screen does not name the page: {p}")
        check(m.js("return !Arcla.aiSuggest.hidden && !Arcla.aiWithPage.disabled"), "no page suggestions on a web page")
        shot(m, "welcome")
        before = len(fake.sent)
        click(m, "#arcla-ai-summarize")
        s = wait_sent(before, "Summarize")
        check(s.get("provider") == "claude", f"sent to {s.get('provider')}")
        text = s.get("text", "")
        check(text.startswith("Summarize this page"), f"prompt starts {text[:60]!r}")
        check(MARK in text and "Page: Ada Lovelace" in text and article in text, "page text, title or address missing")
        check(not panel(m)["welcome"], "the start screen stays after the first question")
        shot(m, "summarize")

        step("Arcla's box: a question about this page, a suggestion, and a question on its own")
        def ask_typed(q):
            m.js("Arcla.aiInput.value = arguments[0]; Arcla.aiInput.dispatchEvent(new Event('input'));", q)
            click(m, "#arcla-ai-send")
        click(m, ".arcla-ai-btn.new")
        m.wait("return !Arcla.aiWelcome.hidden", what="start screen")
        check(m.js("return Arcla.aiSendBtn.disabled"), "Send is on with nothing typed")
        before = len(fake.sent)
        ask_typed("Who was Babbage?")
        text = wait_sent(before, "a question about this page").get("text", "")
        check(text.startswith("Who was Babbage?") and MARK in text and "Page: Ada Lovelace" in text, f"prompt {text[:80]!r}")
        click(m, ".arcla-ai-btn.new")
        m.wait("return !Arcla.aiWelcome.hidden", what="start screen")
        before = len(fake.sent)
        click(m, "#arcla-ai-facts")
        text = wait_sent(before, "The key facts").get("text", "")
        check(text.startswith("What are the key facts") and MARK in text, f"prompt {text[:80]!r}")
        click(m, ".arcla-ai-btn.new")
        m.wait("return !Arcla.aiWelcome.hidden", what="start screen")
        click(m, "#arcla-ai-with-page")
        check(m.js("return Arcla.aiWithPage.getAttribute('aria-pressed')") == "false", "This page did not turn off")
        before = len(fake.sent)
        ask_typed("Just a question")
        text = wait_sent(before, "a question on its own").get("text", "")
        check(text == "Just a question", f"prompt {text[:80]!r}")
        m.js("Arcla.aiWithPage.setAttribute('aria-pressed', 'true')")

        step("The panel takes the space's accent, readable in light, dark and Firefox-theme spaces")
        click(m, ".arcla-ai-btn.new")
        m.wait("return !Arcla.aiWelcome.hidden && Arcla.installedThemes", what="start screen and the installed themes")
        saved = m.js("const sp = Arcla.activeSpace; return [sp.color, sp.mode || null, sp.theme || null]")
        looks = [
            ("rose, light", "rose", "light", None),
            ("sky, light", "sky", "light", None),
            ("mint, dark", "mint", "dark", None),
            ("Firefox Light", None, None, "firefox-compact-light@mozilla.org"),
            ("Firefox Dark", None, None, "firefox-compact-dark@mozilla.org"),
            ("Alpenglow", None, None, "firefox-alpenglow@mozilla.org"),
        ]
        fills = {}
        for label, colour, mode, theme in looks:
            got = m.js("""const [colour, mode, id] = arguments, sp = Arcla.activeSpace;
              if (colour) { sp.color = colour; sp.mode = mode; }
              const t = id && Arcla.installedThemes.find(x => x.id == id);
              if (id && !t) return "missing";
              Arcla.setSpaceTheme(sp, t || null);
              const rgb = v => v.match(/[\\d.]+/g).slice(0, 3).map(Number);
              const lum = c => { const ch = v => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
                return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2]); };
              const ratio = (a, b) => { const [x, y] = [lum(rgb(a)), lum(rgb(b))].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
              const cs = (e, p) => getComputedStyle(e, p);
              const card = cs(document.getElementById("arcla-ai")).backgroundColor;
              const chip = cs(Arcla.aiWithPage), send = cs(Arcla.aiSendBtn).backgroundColor;
              return { mode: document.documentElement.getAttribute("arcla-mode"), send, card,
                chip: ratio(chip.color, chip.backgroundColor), icon: ratio(cs(Arcla.aiSendBtn, "::after").backgroundColor, send),
                fill: ratio(send, card), pressed: Arcla.aiWithPage.getAttribute("aria-pressed") };""", colour, mode, theme)
            if not check(got != "missing", f"{label}: theme not installed"):
                continue
            fills[label] = got["send"]
            check(got["pressed"] == "true", f"{label}: This page is not selected")
            check(got["mode"] == ("dark" if mode == "dark" or theme == "firefox-compact-dark@mozilla.org" else "light"),
                  f"{label}: the space is {got['mode']}")
            check(got["chip"] >= 4.5, f"{label}: This page's text is {got['chip']:.2f}:1 on its tint")
            check(got["icon"] >= 3, f"{label}: the send arrow is {got['icon']:.2f}:1 on its fill")
            check(got["fill"] >= 3, f"{label}: the send button is {got['fill']:.2f}:1 on the card {got['card']}")
            print(f"   {label}: chip {got['chip']:.1f}:1, arrow {got['icon']:.1f}:1, button {got['fill']:.1f}:1, fill {got['send']}", flush=True)
            if label in ("rose, light", "Firefox Dark", "Alpenglow"):
                shot(m, "accent-" + label.split(",")[0].replace(" ", "-").lower())
        check(fills.get("rose, light") != fills.get("sky, light"), f"the accent did not change with the space's colour: {fills}")
        check(len(set(fills.values())) == len(fills), f"two looks share one accent: {fills}")
        m.js("""const [color, mode, theme] = arguments, sp = Arcla.activeSpace;
          sp.color = color; sp.mode = mode || undefined; Arcla.setSpaceTheme(sp, theme);""", *saved)

        step("Selecting text shows the popup; Explain sends the selection")
        chosen = select_text(m, "#note")
        check(MARK in chosen, f"selected {chosen!r}")
        try:
            m.wait("return Arcla.aiSel.matches(':popover-open')", what="selection popup", timeout=8)
        except AssertionError as e:
            check(False, str(e))
        sel = m.js(RECT, "#arcla-ai-sel")
        page = m.js(RECT, "#tabbrowser-tabbox")
        check(sel and page[0] <= sel[0] and sel[0] + sel[2] <= page[0] + page[2], f"popup {sel} outside the page {page}")
        shot(m, "selection-popup")
        if sel:
            before = len(fake.sent)
            click(m, "#arcla-ai-sel .explain")
            text = wait_sent(before, "Explain").get("text", "")
            check(text.startswith("Explain this in plain words:") and MARK in text and "Page: Ada Lovelace" in text,
                  f"prompt {text[:80]!r}")
            check(not m.js("return Arcla.aiSel.matches(':popover-open')"), "popup still open after Explain")
        # The Selection chip in Arcla's box asks about the text still selected.
        click(m, ".arcla-ai-btn.new")
        m.wait("return !Arcla.aiWelcome.hidden", what="start screen")
        check(not m.js("return Arcla.aiWithSel.disabled"), "Selection is off with text selected")
        click(m, "#arcla-ai-with-sel")
        before = len(fake.sent)
        m.js("Arcla.aiInput.value = 'Why Bernoulli?'; Arcla.aiInput.dispatchEvent(new Event('input'));")
        click(m, "#arcla-ai-send")
        text = wait_sent(before, "a question about the selection").get("text", "")
        check(text.startswith("Why Bernoulli?") and MARK in text and "Babbage" not in text, f"prompt {text[:80]!r}")

        step("Right-click menu: Explain Selection, Ask About Selection, Ask About This Page, Summarize Page")
        # What the menu and the popup did, in order, for when the menu does not come up.
        m.js("""const t0 = Date.now(), log = window._ctxLog = [];
                const note = what => log.push((Date.now() - t0) + 'ms ' + what);
                const menu = document.getElementById('contentAreaContextMenu');
                for (const type of ['popupshowing', 'popupshown', 'popuphiding', 'popuphidden']) {
                  menu.addEventListener(type, e => e.target == menu && note(type + ' ' + menu.state), true);
                }
                Arcla.aiSel.addEventListener('toggle', e => note('selection popup ' + e.newState));
                window.addEventListener('contextmenu', e => note('contextmenu in chrome on ' + e.target.localName), true);
                window.addEventListener('mousedown', e => note('mousedown ' + e.button + ' on ' + e.target.localName + ' at ' + e.clientX + ',' + e.clientY), true);
                window.addEventListener('focus', e => note('focus ' + (e.target.localName || 'window') + (e.target.id ? '#' + e.target.id : '') + (e.target.classList?.contains('arcla-ai-browser') ? ' (AI panel)' : '')), true);""")
        # The last step left the focus in the AI panel's page; a real mouse-down on the article moves it
        # there first, Marionette's clicks inside the page do not.
        m.js("gBrowser.selectedBrowser.focus()")
        m.wait("return Services.focus.focusedElement == gBrowser.selectedBrowser", what="the article focused")
        chosen = select_text(m, "#lead", button=2)
        try:
            try:
                m.wait("return document.getElementById('contentAreaContextMenu').state == 'open'", what="context menu")
            except AssertionError:
                print("   what happened:", m.js("return window._ctxLog"), "selected:", repr(chosen))
                shot(m, "no-context-menu")
                raise
            shown = m.js("""return ['explain', 'ask-sel', 'ask-page', 'summarize']
                .filter(k => !document.getElementById('arcla-ai-ctx-' + k).hidden)""")
            check(shown == ["explain", "ask-sel", "ask-page", "summarize"], f"items shown {shown}")
            shot(m, "context-menu")
            # On Linux the menu opens on mouse-down, before the page reports the selection: the popup
            # must not come up then, or it closes the menu.
            m.js("""const b = gBrowser.selectedBrowser, r = b.getBoundingClientRect(), d = window.devicePixelRatio;
                    Arcla.aiOnSelection('GenAI:ShowShortcuts', { selection: 'late report',
                      screenXDevPx: (window.mozInnerScreenX + r.left + 200) * d,
                      screenYDevPx: (window.mozInnerScreenY + r.top + 200) * d }, b);""")
            time.sleep(0.3)
            check(m.js("return document.getElementById('contentAreaContextMenu').state") == "open",
                  "a late selection report closed the right-click menu")
            check(not m.js("return Arcla.aiSel.matches(':popover-open')"), "the selection popup shows over the menu")
            check(m.js("return getComputedStyle(document.getElementById('context-ask-chat')).display") == "none",
                  "Firefox's own Ask an AI chatbot is still in the menu")
            before = len(fake.sent)
            m.js("""const menu = document.getElementById('contentAreaContextMenu');
                    menu.activateItem(document.getElementById('arcla-ai-ctx-ask-sel'));""")
            text = wait_sent(before, "Ask About Selection").get("text", "")
            check("passage I selected" in text and chosen.strip() in text, f"prompt {text[:80]!r}, selected {chosen!r}")
        except AssertionError as e:
            check(False, str(e))
            m.js("document.getElementById('contentAreaContextMenu').hidePopup()")

        step("Command bar: \"ask …\" sends the question; \"summ\" offers Summarize this page")
        m.js("gURLBar.focus(); gURLBar.search('ask what year was Note G published');")
        try:
            m.wait("""return [...gURLBar.view.panel.querySelectorAll('.urlbarView-row')]
                        .some(r => r.textContent.includes('Ask Claude: what year was Note G published'))""",
                   what="Ask Claude result")
            shot(m, "command-bar")
            p = m.js("""const row = [...gURLBar.view.panel.querySelectorAll('.urlbarView-row')]
                          .find(r => r.textContent.includes('Ask Claude:'));
                        const r = row.getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2];""")
            before = len(fake.sent)
            m.js(CLICK, p[0], p[1], 0)
            text = wait_sent(before, "ask from the command bar").get("text", "")
            check(text == "what year was Note G published", f"sent {text!r}")
        except AssertionError as e:
            check(False, str(e))
        m.js("gURLBar.focus(); gURLBar.search('summ');")
        try:
            m.wait("""return [...gURLBar.view.panel.querySelectorAll('.urlbarView-row')]
                        .some(r => r.textContent.includes('Summarize this page'))""", what="Summarize result")
        except AssertionError as e:
            check(False, str(e))
        m.js("gURLBar.handleRevert(); gURLBar.view.close(); gBrowser.selectedBrowser.focus();")

        step("Close and open: the same conversation, not reloaded")
        loads = fake.count("/claude/new")
        click(m, ".arcla-ai-btn.close")
        check(not panel(m)["open"], "still open after Close")
        click(m, "#arcla-ai-button")
        check(panel(m)["open"], "not open after the button")
        time.sleep(1)
        check(fake.count("/claude/new") == loads, "the provider's page loaded again")

        step("Dragging the left edge resizes it (320 to 640), kept")
        e = m.js(RECT, "#arcla-ai-edge")
        x, y = e[0] + 3, e[1] + 200
        m.js("""const [x, y] = arguments;
                window.synthesizeMouseEvent('mousedown', x, y, { button: 0, buttons: 1, clickCount: 1 }, {});
                window.synthesizeMouseEvent('mousemove', x - 100, y, { buttons: 1 }, {});
                window.synthesizeMouseEvent('mouseup', x - 100, y, { button: 0, buttons: 0, clickCount: 1 }, {});""",
             x, y)
        time.sleep(0.4)
        w2 = m.js(RECT, "#arcla-ai")[2]
        check(w2 == 500, f"width after dragging 100 px left: {w2}")
        check(m.js("return Services.prefs.getIntPref('arcla.ai.width', 0)") == w2, "width not kept")
        m.js("Arcla.aiSetWidth(9999)")
        check(m.js(RECT, "#arcla-ai")[2] == 640, "wider than 640")
        m.js("Services.prefs.setIntPref('arcla.ai.width', Arcla.aiSetWidth(400))")
        m.js("Arcla.aiSetWidth(320); window.dispatchEvent(new Event('resize'))")
        check(m.js(RECT, "#arcla-ai")[2] == 400, "a window resize did not bring back the kept width")

        step("A second space with its own provider and container; the panel follows the space")
        m.js("""Arcla.userContextIdOf = sp => sp.name == 'Work' ? 2 : 0;
                Arcla.addSpace(); Arcla.editor.hidePopover();
                const sp = Arcla.activeSpace; sp.name = 'Work'; sp.mode = 'dark'; Arcla.saveState(); Arcla.render();""")
        time.sleep(0.5)
        check(not panel(m)["open"], "the new space's panel is open before it was opened")
        m.js("""Arcla.openEditor(document.getElementById('arcla-space-more'));
                const s = document.getElementById('arcla-sp-ai'); s.value = 'chatgpt';
                s.dispatchEvent(new Event('change'));""")
        check(m.js("return Arcla.activeSpace.ai") == "chatgpt", "space menu did not set the provider")
        m.js("Arcla.editor.hidePopover()")
        open_article(m)
        shortcut(m)
        m.wait("return Arcla.aiCurrent()?.currentURI.spec.endsWith('/chatgpt')", what="ChatGPT stand-in")
        ctx = m.js("return Arcla.aiCurrent().browsingContext.originAttributes.userContextId")
        check(ctx == 2, f"Work's panel is in container {ctx}, expected 2")
        check("ChatGPT" in panel(m)["who"] and "Work" in panel(m)["who"], f"head {panel(m)['who']!r}")
        before = len(fake.sent)
        click(m, "#arcla-ai-summarize")
        check(wait_sent(before, "Summarize in Work").get("provider") == "chatgpt", "Work did not ask ChatGPT")
        shot(m, "dark-space")
        loads = fake.count("/claude/new")
        m.js("Arcla.switchSpace(Arcla.spaces[0].id)")
        time.sleep(0.6)
        p = panel(m)
        check(p["open"] and "Claude" in p["who"] and p["url"].endswith("/claude/new"), f"back in Personal: {p}")
        check(fake.count("/claude/new") == loads, "Personal's conversation was reloaded")
        check(m.js("return Arcla.aiCurrent().browsingContext.originAttributes.userContextId") == 0,
              "Personal's panel is not in the default container")
        shot(m, "back-to-personal")

        step("Gemini gets the question in its header, Copilot and Le Chat in the address")
        for pid, how in (("gemini", "header"), ("copilot", "q"), ("lechat", "q")):
            m.js("Arcla.aiChoose(arguments[0])", pid)
            m.js("Arcla.aiAsk('question', { text: 'hello from ' + arguments[0] })", pid)
            path = f"/{pid}"
            deadline = time.time() + 15
            got = None
            while time.time() < deadline and not got:
                with fake.lock:
                    got = [r for r in fake.requests if r[0] == path and (r[2] if how == "header" else r[1])]
                time.sleep(0.2)
            value = got[-1][2 if how == "header" else 1] if got else None
            check(value == f"hello from {pid}", f"{pid} got {value!r}")
        m.js("Arcla.aiChoose('claude')")

        step("A question asked before choosing waits for this space's panel only")
        m.js("""Arcla.openEditor(document.getElementById('arcla-space-more'));
                const s = document.getElementById('arcla-sp-ai'); s.value = '';
                s.dispatchEvent(new Event('change')); Arcla.editor.hidePopover();""")
        check(m.js("return Arcla.activeSpace.ai") == "", "Choose when first opened did not clear the provider")
        check(panel(m)["picking"], "the panel does not show the provider list again")
        before = len(fake.sent)
        m.js("Arcla.aiAsk('question', { text: 'dropped question' })")
        m.js("Arcla.aiToggle(false); Arcla.aiToggle(true); Arcla.aiChoose('claude')")
        time.sleep(3)
        with fake.lock:
            late = [x for x in fake.sent[before:] if "dropped question" in x.get("text", "")]
        check(not late, "a question from a closed panel was sent later")
        m.js("Arcla.aiChoose(''); Arcla.aiAsk('question', { text: 'waiting question' })")
        before = len(fake.sent)
        m.js("Arcla.aiChoose('claude')")
        check(wait_sent(before, "the waiting question").get("text") == "waiting question", "the waiting question was not sent")

        step("No AI in a space: no button, no panel, no menu items")
        m.js("Arcla.aiChoose('none')")
        p = panel(m)
        check(not p["button"] and not p["open"], f"with None: {p}")
        select_text(m, "#lead", button=2)
        try:
            m.wait("return document.getElementById('contentAreaContextMenu').state == 'open'", what="context menu")
            shown = m.js("""return ['explain', 'ask-sel', 'ask-page', 'summarize']
                .filter(k => !document.getElementById('arcla-ai-ctx-' + k).hidden)""")
            check(shown == [], f"items shown with None: {shown}")
        except AssertionError as e:
            check(False, str(e))
        m.js("document.getElementById('contentAreaContextMenu').hidePopup()")
        m.js("Arcla.aiChoose('claude')")
        m.js("Arcla.aiToggle(true)")

        step("A private window has no AI")
        m.js("window._priv = OpenBrowserWindow({ private: true });")
        m.wait("return window._priv.Arcla?._ready", what="private window")
        check(not m.js("return !!window._priv.document.getElementById('arcla-ai-button')"), "AI button in a private window")
        m.js("window._priv.close()")

        step("After a restart: providers kept, the panel open where it was")
        close(proc, m)
        proc, m = start()
        m.wait("return Arcla.spaces.length == 2", what="two spaces")
        check(m.js("return Arcla.spaces.map(s => s.ai)") == ["claude", "chatgpt"],
              f"providers after restart: {m.js('return Arcla.spaces.map(s => s.ai)')}")
        try:
            m.wait("return Arcla.aiIsOpen() && Arcla.aiCurrent()?.currentURI.spec.endsWith('/claude/new')",
                   what="panel open again on Claude")
        except AssertionError as e:
            check(False, str(e))
        shot(m, "after-restart")
    finally:
        close(proc, m, profile)
        server.shutdown()

    print()
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("all AI panel checks passed")


if __name__ == "__main__":
    main()
