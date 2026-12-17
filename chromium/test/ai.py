"""The AI panel in the Chromium build (docs/firefox-design.md, "AI panel"; docs/firefox/themes/ai-panel.png).

    py -3 ai.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A card at the right of the page (400 wide, 320 to 640 by dragging the gap at its left; 8 from the page and
from the window's edges): Arcla's header with the space's provider, and before the first question Arcla's
start (what to ask about the page on screen, a box to ask anything), then the provider's own chat page.
Each space has its own provider, chat and open or closed. The button is in the sidebar's top row;
Ctrl+Alt+X does the same.

No real AI site is ever opened: the arcla.ai.urls preference points every provider at a page this script
serves on 127.0.0.1. The Claude and ChatGPT stand-ins have a text box and a Send button, as the real ones
do, and report what was sent to them; the Gemini stand-in reports its request header, Copilot and Le Chat
the ?q= of their address. The page asked about is served from localhost, another site.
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

import cdp
import threading
from command import type_in, ROWS, SHOWN, HIDDEN
from menus import popups, new_popup, user32

MARK = "Bernoulli-7731"  # only in the article: shows that its text reached the provider
ARTICLE = f"""<!doctype html><meta charset="utf-8"><title>Ada Lovelace</title>
<body style="font:16px system-ui;margin:40px;max-width:640px;background:#fff">
<h1>Ada Lovelace</h1>
<p id="lead">Ada Lovelace was an English mathematician who worked on Charles Babbage's Analytical Engine.</p>
<p id="note">Her Note G describes an algorithm to compute {MARK} numbers, often called the first computer program.</p>
<p>She saw that such a machine could act on things other than numbers, such as music and letters.</p>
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
  const text = box.innerText;
  document.getElementById("log").textContent = text;
  fetch("/sent", { method: "POST", body: JSON.stringify({ provider: "%(id)s", text }) });
}
</script></body>"""

SIGNIN = """<!doctype html><meta charset="utf-8"><title>Sign in</title>
<body style="font:14px system-ui;margin:20px"><h3>Welcome back (stand-in)</h3><input placeholder="email"></body>"""


def step(text):
    print(f"step {text}", flush=True)


class Fake:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []  # (path, ?q=, the Gemini header)
        self.sent = []  # {provider, text} from a Send button

    def count(self, path):
        with self.lock:
            return sum(1 for r in self.requests if r[0] == path)

    def last(self, path):
        with self.lock:
            return [r for r in self.requests if r[0] == path][-1]

    def wait_sent(self, n, what):
        end = time.time() + 15
        while True:
            with self.lock:
                if len(self.sent) >= n:
                    return self.sent[n - 1]
            assert time.time() < end, f"{what}: nothing was sent ({len(self.sent)} so far)"
            time.sleep(0.05)

    def wait_count(self, path, n, what):
        end = time.time() + 15
        while self.count(path) < n:
            assert time.time() < end, f"{what}: {self.count(path)} requests for {path}, want {n}"
            time.sleep(0.05)


def make_handler(fake):
    class Handler(http.server.BaseHTTPRequestHandler):
        def reply(self, body, status=200):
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
                self.reply(ARTICLE)
            elif url.path in ("/claude/new", "/chatgpt"):
                name, pid = ("Claude", "claude") if "claude" in url.path else ("ChatGPT", "chatgpt")
                self.reply(CHAT % {"name": name, "id": pid})
            elif url.path == "/claude/login":
                self.reply(SIGNIN)
            elif url.path == "/favicon.ico":
                self.reply("", 404)
            else:
                self.reply(f"<!doctype html><title>{url.path}</title><body>{url.path}</body>")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                data = json.loads(body)
            except ValueError:
                data = {}
            with fake.lock:
                fake.sent.append(data)
            self.reply("ok")

        def log_message(self, *a):
            pass

    return Handler


def key(page, name, code, vk, ctrl=False, alt=False):
    modifiers = (2 if ctrl else 0) | (1 if alt else 0)
    for kind in ("rawKeyDown", "keyUp"):
        page.key_event(type=kind, key=name, code=code, windowsVirtualKeyCode=vk,
                  nativeVirtualKeyCode=vk, modifiers=modifiers)


def click(page, selector):
    page.wait(f"!!document.querySelector({json.dumps(selector)})?.getBoundingClientRect().width",
              what=f"{selector} on screen")
    x, y, w, h = page.rect(selector)
    for kind in ("mousePressed", "mouseReleased"):
        page.send("Input.dispatchMouseEvent", type=kind, x=x + w / 2, y=y + h / 2, button="left", clickCount=1)


def page_menu(pid, page, x, y):
    """Right-click at (x, y) of a page: the menu's window and its box on the screen. Moves no mouse."""
    before = popups(pid)

    def press():
        for kind in ("mousePressed", "mouseReleased"):
            page.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="right", clickCount=1)

    thread = threading.Thread(target=press, daemon=True)
    thread.start()
    menu, box = new_popup(pid, before, "the page's menu")
    time.sleep(0.3)
    return menu, popups(pid)[menu], thread


def menu_keys(pid, menu, thread, *keys):
    """Keys sent to an open menu as messages; then the menu is gone."""
    for vk in keys:
        user32.PostMessageW(menu, 0x0100, vk, 0)
        time.sleep(0.15)
    end = time.time() + 5
    while menu in popups(pid) and time.time() < end:
        time.sleep(0.1)
    assert menu not in popups(pid), "the menu closed"
    thread.join(5)


def grab(menu, path):
    width, height, data = cdp._grab_window(menu)
    cdp._write_png(path, width, height, data)


def drag_select(page, x1, y, x2):
    """Text selected by dragging the mouse over it, as CDP sends it. Moves no mouse."""
    page.send("Input.dispatchMouseEvent", type="mousePressed", x=x1, y=y, button="left", clickCount=1)
    for x in (x1 + (x2 - x1) / 3, x1 + 2 * (x2 - x1) / 3, x2):
        page.send("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left", buttons=1)
    page.send("Input.dispatchMouseEvent", type="mouseReleased", x=x2, y=y, button="left", clickCount=1)


# What the panel's own page shows.
PANEL = """
(() => {
  const shown = q => { const e = document.querySelector(q); return !!e && !e.hidden; };
  return {
    picking: shown('#arcla-ai-pick'),
    welcome: shown('#arcla-ai-welcome'),
    title: document.querySelector('#arcla-ai-title').textContent,
    about: shown('#arcla-ai-about'),
    suggestions: shown('#arcla-ai-suggestions'),
    who: [...document.querySelectorAll('#arcla-ai-who .name, #arcla-ai-who .acc')].map(e => e.textContent).join(' / '),
    where: shown('#arcla-ai-where') ? document.querySelector('#arcla-ai-where').textContent : '',
    providers: [...document.querySelectorAll('.arcla-ai-prov')].map(e => e.dataset.provider),
  };
})()
"""
BUTTON = ("(() => { const b = document.querySelector('#ai-button'); "
          "return {shown: !b.hidden, checked: b.hasAttribute('checked')}; })()")


def wait_panel(ai, want, what):
    """Waits until the panel's page shows everything in `want`."""
    checks = " && ".join(f"JSON.stringify(s[{json.dumps(k)}]) == {json.dumps(json.dumps(v, separators=(',', ':')))}"
                         for k, v in want.items())
    try:
        ai.wait(f"(() => {{ const s = {PANEL}; return {checks}; }})()", what=what)
    except AssertionError:
        print("panel:", ai.js(PANEL), flush=True)
        raise


def wait_width(page, want, what):
    try:
        page.wait(f"innerWidth == {want}", what=what)
    except AssertionError:
        print("width:", page.js("innerWidth"), flush=True)
        raise


def ask_typed(ai, text):
    ai.js(f"(() => {{ const i = document.querySelector('#arcla-ai-input'); i.focus(); i.value = {json.dumps(text)}; "
          "i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    ai.wait("!document.querySelector('#arcla-ai-send').disabled", what="Send ready")
    key(ai, "Enter", "Enter", 0x0D)


def drag_gap(browser, x, y, to_x):
    """Drags the gap at the panel's left from (x, y) of the client area to to_x, as window messages."""
    import ctypes
    import ctypes.wintypes
    user32 = ctypes.windll.user32
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.SendMessageW.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM,
                                    ctypes.wintypes.LPARAM]
    WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON = 0x0200, 0x0201, 0x0202, 0x0001
    at = lambda px: (y << 16) | (px & 0xFFFF)
    hwnd = browser.window()
    user32.SendMessageW(hwnd, WM_MOUSEMOVE, 0, at(x))
    user32.SendMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, at(x))
    steps = 8
    for i in range(1, steps + 1):
        user32.SendMessageW(hwnd, WM_MOUSEMOVE, MK_LBUTTON, at(x + (to_x - x) * i // steps))
    user32.SendMessageW(hwnd, WM_LBUTTONUP, 0, at(to_x))


def start(binary, profile, args):
    proc, browser, profile = cdp.launch(binary, args=args, profile=profile)
    sidebar = browser.page("chrome://arcla/")
    sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
    return proc, browser, profile, sidebar


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    fake = Fake()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(fake))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    article_url = f"http://localhost:{port}/article"
    urls = {
        "claude": f"{base}/claude/new",
        "chatgpt": f"{base}/chatgpt",
        "gemini": f"{base}/gemini",
        "copilot": f"{base}/copilot?form=MOZCMC",
        "lechat": f"{base}/lechat/chat",
    }

    def new_profile():
        profile = tempfile.mkdtemp(prefix="arcla-cr-ai-")
        os.makedirs(os.path.join(profile, "Default"))
        with open(os.path.join(profile, "Default", "Preferences"), "w") as f:
            json.dump({"arcla": {"ai": {"urls": urls}}}, f)
        return profile

    proc, browser, profile, sidebar = start(args.binary, new_profile(), [article_url])
    kept = False
    try:
        article = browser.page(article_url)
        article.wait("document.title == 'Ada Lovelace'", what="the article")
        w, h = browser.window_size()
        page_width = w - 256 - 8

        step("1. Closed: a button in the sidebar's top row, before the sidebar button; no panel")
        sidebar.wait(f"{BUTTON}.shown", what="the AI button")
        assert sidebar.rect("#ai-button") == [190, 4, 28, 28], sidebar.rect("#ai-button")
        assert sidebar.rect("#sidebar-button") == [220, 4, 28, 28], sidebar.rect("#sidebar-button")
        assert not sidebar.js(BUTTON)["checked"]
        wait_width(article, page_width, "the page at its full width")

        step("2. Ctrl+Alt+X opens it: 400 wide, 8 from the page and the window's edge; first run lists the providers")
        key(article, "x", "KeyX", 0x58, ctrl=True, alt=True)
        ai = browser.page("chrome://arcla/ai.html")
        wait_width(article, page_width - 408, "the page makes room")
        wait_width(ai, 400, "the panel 400 wide")
        assert ai.js("innerHeight") == h - 36 - 8, ai.js("innerHeight")
        wait_panel(ai, {"picking": True, "welcome": False, "who": "AI panel",
                        "providers": ["claude", "chatgpt", "gemini", "copilot", "lechat"]}, "the providers")
        hosts = ai.js("[...document.querySelectorAll('.arcla-ai-prov .host')].map(e => e.textContent)")
        assert hosts == [f"127.0.0.1:{port}"] * 5, hosts
        sidebar.wait(f"{BUTTON}.checked", what="the button lit")
        assert fake.count("/claude/new") == 0, "nothing loads before a provider is chosen"
        browser.screenshot(os.path.join(args.out, "ai-pick.png"))

        step("3. Choosing Claude loads its page behind Arcla's start, which names the page on screen")
        click(ai, ".arcla-ai-prov[data-provider=claude]")
        fake.wait_count("/claude/new", 1, "Claude's page")
        wait_panel(ai, {"picking": False, "welcome": True, "who": "Claude / Personal", "title": "Ada Lovelace",
                        "about": True, "suggestions": True, "where": ""}, "Arcla's start")
        assert ai.js("document.querySelector('#arcla-ai-input').placeholder") == "Ask Claude anything…"
        assert ai.js("document.querySelector('#arcla-ai-note').textContent") == \
            "Your own Claude account · Arcla never sees your password"
        assert ai.js("innerHeight") == h - 36 - 8, "the start covers the card"
        # In the space's colours: the send button filled with the accent, the tile on its tint.
        assert ai.js("getComputedStyle(document.documentElement).getPropertyValue('--arcla-ai-accent')") != ""
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "ai-panel.png"))
        pixel_of = browser.pixels()[2]
        fx, fy = browser.frame()
        # The card is white, 8 from the window's right edge; the gap shows the window.
        assert pixel_of(fx + w - 8 - 200, fy + 36 + 100) == (255, 255, 255), pixel_of(fx + w - 8 - 200, fy + 36 + 100)
        assert pixel_of(fx + w - 4, fy + 300) != (255, 255, 255)
        assert pixel_of(fx + w - 8 - 400 - 4, fy + 300) != (255, 255, 255)

        step("4. Its sign-in page shows its address above it, and the page itself")
        chat = browser.page(urls["claude"])
        chat.js(f"location.href = {json.dumps(base + '/claude/login')}; 0")
        wait_panel(ai, {"welcome": False, "where": f"127.0.0.1:{port}/claude/login"}, "the address strip")
        chat = browser.page(f"{base}/claude/login")
        wait_width(chat, 400, "the sign-in page in the panel")
        head = ai.js("innerHeight")
        assert 80 <= head <= 100, head  # the header, the strip and the line
        assert chat.js("innerHeight") == h - 36 - 8 - head, (chat.js("innerHeight"), head)
        browser.screenshot(os.path.join(args.out, "ai-signin.png"))

        step("5. New chat: the provider's start page again, under Arcla's start")
        click(ai, ".arcla-ai-btn.new")
        fake.wait_count("/claude/new", 2, "a new chat")
        wait_panel(ai, {"welcome": True, "where": ""}, "Arcla's start again")

        step("6. Summarize sends the page's title, address and text to the provider, typed into its box")
        click(ai, "#arcla-ai-summarize")
        sent = fake.wait_sent(1, "Summarize")
        assert sent["provider"] == "claude", sent
        text = sent["text"]
        assert text.startswith("Summarize this page in short, scannable bullet points. Keep the facts exact."), text
        assert "Page: Ada Lovelace" in text and article_url in text and MARK in text, text
        wait_panel(ai, {"welcome": False, "where": ""}, "the chat shows")
        assert ai.js("innerHeight") == 59, ai.js("innerHeight")  # the header: 58 and the line
        chat = browser.page(urls["claude"])
        wait_width(chat, 400, "the chat in the panel")
        assert chat.js("innerHeight") == h - 36 - 8 - 59, chat.js("innerHeight")
        chat.wait(f"document.querySelector('#log').textContent.includes({json.dumps(MARK)})", what="the chat's log")
        browser.screenshot(os.path.join(args.out, "ai-chat.png"))

        step("7. Arcla's box: a question about this page, a suggestion, a selection, and a question on its own")
        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        ask_typed(ai, "Who was she?")
        text = fake.wait_sent(2, "a question about the page")["text"]
        assert text.startswith("Who was she?") and "Page: Ada Lovelace" in text and MARK in text, text

        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        click(ai, "#arcla-ai-facts")
        text = fake.wait_sent(3, "a suggestion")["text"]
        assert text.startswith("What are the key facts of this page? Three short bullets.") and MARK in text, text

        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        assert ai.js("document.querySelector('#arcla-ai-with-sel').disabled"), "no selection yet"
        article.js("getSelection().selectAllChildren(document.querySelector('#note')); 0")
        ai.js("aiPanel.handler.refresh()")  # as the box does when it gets the keyboard
        ai.wait("!document.querySelector('#arcla-ai-with-sel').disabled", what="the Selection chip")
        ai.js("document.querySelector('#arcla-ai-with-sel').click(); 0")
        assert ai.js("[...document.querySelectorAll('.arcla-ai-with')].map(c => c.getAttribute('aria-pressed'))") == \
            ["false", "true"]
        ask_typed(ai, "What is Note G?")
        text = fake.wait_sent(4, "a question about the selection")["text"]
        assert text.startswith("What is Note G?") and MARK in text and "Page: Ada Lovelace" in text, text
        assert "English mathematician" not in text, "only the selection, not the page"
        article.js("getSelection().removeAllRanges(); 0")

        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        ai.js("document.querySelector('#arcla-ai-with-sel').click(); 0")  # no chip on
        ai.js("document.querySelector('#arcla-ai-with-page').click(); document.querySelector('#arcla-ai-with-page').click(); 0")
        pressed = ai.js("[...document.querySelectorAll('.arcla-ai-with')].map(c => c.getAttribute('aria-pressed'))")
        if pressed[0] == "true":
            ai.js("document.querySelector('#arcla-ai-with-page').click(); 0")
        ask_typed(ai, "What is two plus two?")
        text = fake.wait_sent(5, "a question on its own")["text"]
        assert text.strip() == "What is two plus two?", text

        step("8. Close and open: the same conversation, not loaded again")
        chat = browser.page(urls["claude"])
        chat.js("window.kept = 42")
        loads = fake.count("/claude/new")
        click(ai, ".arcla-ai-btn.close")
        wait_width(article, page_width, "the page at its full width again")
        sidebar.wait(f"!{BUTTON}.checked", what="the button unlit")
        sidebar.js("document.querySelector('#ai-button').click()")
        wait_width(article, page_width - 408, "room for the panel again")
        wait_panel(ai, {"welcome": False, "who": "Claude / Personal"}, "the chat again")
        assert chat.js("window.kept") == 42 and fake.count("/claude/new") == loads

        step("9. Dragging the gap at its left resizes it (320 to 640), kept")
        gap_x = w - 8 - 400 - 4
        drag_gap(browser, gap_x, 400, gap_x - 100)
        wait_width(chat, 500, "100 wider")
        wait_width(article, page_width - 508, "the page narrower")
        drag_gap(browser, gap_x - 100, 400, gap_x - 100 - 400)
        wait_width(chat, 640, "no wider than 640")
        drag_gap(browser, w - 8 - 640 - 4, 400, w - 100)
        wait_width(chat, 320, "no narrower than 320")
        drag_gap(browser, w - 8 - 320 - 4, 400, w - 8 - 400 - 4)
        wait_width(chat, 400, "400 again")

        step("10. The page's right-click menu starts with Arcla's items: the page's, or the selection's")
        DOWN, ENTER, ESCAPE = 0x28, 0x0D, 0x1B
        more = 5  # questions asked in steps 10 to 12
        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        menu, box, thread = page_menu(proc.pid, article, 500, 600)
        grab(menu, os.path.join(args.out, "ai-menu-page.png"))
        menu_height = box[3] - box[1]
        menu_keys(proc.pid, menu, thread, DOWN, DOWN, ENTER)  # Ask About This Page, Summarize Page
        text = fake.wait_sent(6, "Summarize Page from the menu")["text"]
        assert text.startswith("Summarize this page") and MARK in text, text

        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        article.js("getSelection().selectAllChildren(document.querySelector('#note')); 0")
        nx, ny, nw, nh = article.rect("#note")
        menu, box, thread = page_menu(proc.pid, article, nx + 40, ny + nh / 2)
        grab(menu, os.path.join(args.out, "ai-menu-selection.png"))
        menu_keys(proc.pid, menu, thread, DOWN, ENTER)  # Explain Selection
        text = fake.wait_sent(7, "Explain Selection from the menu")["text"]
        assert text.startswith("Explain this in plain words:") and MARK in text, text
        assert "English mathematician" not in text, "only the selection"
        article.js("getSelection().removeAllRanges(); 0")

        step("11. The command bar: \"ask ...\" sends the question; \"summ\" offers Summarize this page")
        bar = browser.page("chrome://arcla/command.html")
        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        key(article, "l", "KeyL", 76, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        type_in(bar, "ask what year was Note G published")
        bar.wait(f"({ROWS}).some(r => r[0] == 'ai')", what="the ask row")
        rows = bar.js(ROWS)
        assert rows[1][:2] == ["ai", "Ask Claude: what year was Note G published"], rows
        bar.js("document.querySelectorAll('.result')[1].click()")
        bar.wait(HIDDEN, what="the bar closed")
        text = fake.wait_sent(8, "ask from the command bar")["text"]
        assert text.strip() == "what year was Note G published", text

        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        key(article, "l", "KeyL", 76, ctrl=True)
        bar.wait(SHOWN, what="the bar shown")
        type_in(bar, "ask about")
        bar.wait(f"({ROWS}).some(r => r[1] == 'Ask about this page')", what="Ask about this page")
        assert ["ai", "Ask Claude: about"] == bar.js(ROWS)[1][:2], bar.js(ROWS)
        type_in(bar, "summ")
        bar.wait(f"({ROWS}).some(r => r[1] == 'Summarize this page')", what="Summarize this page")
        rows = bar.js(ROWS)
        assert rows[1][:2] == ["ai", "Summarize this page"], rows
        time.sleep(0.4)
        browser.screenshot(os.path.join(args.out, "ai-command.png"))
        bar.js("document.querySelectorAll('.result')[1].click()")
        bar.wait(HIDDEN, what="the bar closed")
        text = fake.wait_sent(9, "Summarize from the command bar")["text"]
        assert text.startswith("Summarize this page") and MARK in text, text

        step("12. Text selected with the mouse: a popup over it (Explain, Ask, Copy, and Don't show this popup)")
        click(ai, ".arcla-ai-btn.new")
        wait_panel(ai, {"welcome": True}, "the start")
        nx, ny, nw, nh = article.rect("#note")
        drag_select(article, nx + 2, ny + 10, nx + 260)
        sel = browser.page("chrome://arcla/sel.html")
        sel.wait(SHOWN, what="the popup shown")
        sel.wait("document.querySelector('#arcla-ai-sel').offsetWidth + 64 == innerWidth", what="the popup sized")
        shown = sel.js("[...document.querySelectorAll('#arcla-ai-sel button')]"
                       ".filter(b => b.offsetWidth).map(b => b.className + ':' + b.textContent)")
        assert shown == ["explain:Explain", "ask:Ask\u2026", "copy:Copy", "more:"], shown
        bx, by, bw, bh = (int(v) for v in sel.rect("#arcla-ai-sel"))
        assert (bx, by, bh) == (32, 32, 32), (bx, by, bw, bh)
        assert sel.js("innerHeight") == 32 + 64, sel.js("innerHeight")
        look = sel.js("(() => { const c = getComputedStyle(document.querySelector('#arcla-ai-sel'));"
                      " const b = getComputedStyle(document.querySelector('.explain'));"
                      " return [c.borderRadius, c.padding, c.gap, b.height, b.padding, b.borderRadius, b.fontSize]; })()")
        assert look == ["9px", "3px", "2px", "26px", "0px 9px", "6px", "12px"], look
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "ai-selection-popup.png"))
        # Above the place the mouse was let go of, in the middle of it.
        fx, fy = browser.frame()
        pixel_of = browser.pixels()[2]
        left = int(256 + nx + 260 - bw // 2)
        top = int(36 + ny + 10 - bh - 24)
        under = pixel_of(fx + left + bw // 2, fy + top + bh + 5)  # its shadow on the white page
        assert 3 * 255 - sum(under[:3]) >= 9, ("the popup's shadow under it", left, top, under)
        assert sum(pixel_of(fx + left + bw // 2, fy + top + bh + 60)[:3]) == 3 * 255, "the page beyond the shadow"
        assert article.js("String(getSelection()).length") > 5, "the text is still selected"
        click(sel, ".explain")
        text = fake.wait_sent(10, "Explain from the popup")["text"]
        assert text.startswith("Explain this in plain words:") and "Page: Ada Lovelace" in text, text
        sel.wait(HIDDEN, what="the popup closed")

        # (Pressing the mouse on text already selected would drag it.)
        article.js("getSelection().removeAllRanges(); 0")
        drag_select(article, nx + 2, ny + 10, nx + 260)
        sel.wait(SHOWN, what="the popup again")
        click(article, "h1")  # a click in the page closes it
        sel.wait(HIDDEN, what="closed by a click in the page")
        drag_select(article, nx + 2, ny + 10, nx + 260)
        sel.wait(SHOWN, what="the popup again")
        click(sel, ".more")
        sel.wait("document.querySelector('#arcla-ai-sel').offsetWidth + 64 == innerWidth", what="the popup sized")
        shown = sel.js("[...document.querySelectorAll('#arcla-ai-sel button')]"
                       ".filter(b => b.offsetWidth).map(b => b.textContent)")
        assert shown == ["", "Don't show this popup"], shown
        click(sel, ".hide")
        sel.wait(HIDDEN, what="the popup closed")
        article.js("getSelection().removeAllRanges(); 0")
        drag_select(article, nx + 2, ny + 10, nx + 260)
        article.wait("String(getSelection()).length > 5", what="text selected again")
        time.sleep(1)
        assert sel.js("document.visibilityState") == "hidden", "it is not shown again"
        article.js("getSelection().removeAllRanges(); 0")

        chat.wait("document.readyState == 'complete'", what="the chat loaded")
        chat.js("window.kept = 42")  # the chat was started again in steps 10 and 11

        step("13. A second space has its own provider and chat; the panel follows the space")
        sidebar.js("document.querySelector('#arcla-add-space').click(); document.querySelector('#arcla-add-menu [data-item=space]').click()")
        sidebar.wait("document.querySelector('#arcla-space-name').textContent == 'Space 2'", what="Space 2")
        sidebar.wait(f"!{BUTTON}.checked", what="closed in the new space")
        sidebar.js("arcla.top.handler.toggleAi()")
        wait_panel(ai, {"picking": True, "who": "AI panel"}, "the new space chooses its own")
        ai.js("aiPanel.handler.choose('chatgpt')")
        fake.wait_count("/chatgpt", 1, "ChatGPT's page")
        wait_panel(ai, {"picking": False, "welcome": True, "who": "ChatGPT / Space 2"}, "ChatGPT here")
        ai.js("aiPanel.handler.ask('question', 'Hello from space two')")
        sent = fake.wait_sent(more + 6, "a question to ChatGPT")
        assert sent == {"provider": "chatgpt", "text": "Hello from space two"} or \
            (sent["provider"] == "chatgpt" and sent["text"].strip() == "Hello from space two"), sent
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        wait_panel(ai, {"who": "Claude / Personal", "welcome": False}, "Claude in Personal")
        assert chat.js("window.kept") == 42, "Personal's chat is as it was"
        sidebar.js("document.querySelector('.arcla-space-dot[title=\"Space 2\"]').click()")
        wait_panel(ai, {"who": "ChatGPT / Space 2"}, "ChatGPT in Space 2")

        step("14. Gemini gets the question in a request header, Copilot and Le Chat in the address")
        ai.js("aiPanel.handler.choose('gemini')")
        fake.wait_count("/gemini", 1, "Gemini's page")
        wait_panel(ai, {"who": "Gemini / Space 2", "welcome": True}, "Gemini")
        ai.js("aiPanel.handler.ask('question', 'Header: question & more')")
        fake.wait_count("/gemini", 2, "Gemini asked")
        assert fake.last("/gemini")[2] == "Header: question & more", fake.last("/gemini")
        for provider, path in (("copilot", "/copilot"), ("lechat", "/lechat/chat")):
            ai.js(f"aiPanel.handler.choose('{provider}')")
            fake.wait_count(path, 1, provider)
            ai.js("aiPanel.handler.ask('question', 'In the address: a + b?')")
            fake.wait_count(path, 2, f"{provider} asked")
            assert fake.last(path)[1] == "In the address: a + b?", fake.last(path)
        assert len(fake.sent) == more + 6, "nothing typed into those"

        step("15. No AI in this space: no button, no panel; the other space keeps its own")
        ai.js("aiPanel.handler.choose('none')")
        sidebar.wait(f"!{BUTTON}.shown", what="no button")
        # The space's menu has the same choice.
        sidebar.js("document.querySelector('#arcla-space-more').click()")
        sidebar.wait("document.querySelector('#arcla-editor').matches(':popover-open')", what="the space's menu")
        choice = "document.querySelector('#arcla-sp-ai')"
        assert sidebar.js(f"[{choice}.value, [...{choice}.options].map(o => o.value + ':' + o.text)]") == \
            ["none", [":Choose when first opened", "claude:Claude", "chatgpt:ChatGPT", "gemini:Gemini",
                      "copilot:Copilot", "lechat:Le Chat", "none:None"]]
        assert sidebar.js(f"(() => {{ const c = getComputedStyle({choice});"
                          " return [c.height, c.borderRadius, c.paddingLeft, c.paddingRight]; })()") == \
            ["30px", "7px", "9px", "26px"]
        browser.screenshot(os.path.join(args.out, "ai-space-menu.png"))
        sidebar.js(f"{choice}.value = 'gemini'; {choice}.dispatchEvent(new Event('change')); 0")
        sidebar.wait(f"{BUTTON}.shown", what="the button back, with Gemini chosen in the menu")
        sidebar.js(f"{choice}.value = 'none'; {choice}.dispatchEvent(new Event('change')); 0")
        sidebar.wait(f"!{BUTTON}.shown", what="no button again")
        sidebar.js("document.querySelector('#arcla-editor').hidePopover()")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        sidebar.wait(f"{BUTTON}.shown && {BUTTON}.checked", what="Personal has its button, lit")
        wait_panel(ai, {"who": "Claude / Personal"}, "Claude in Personal")
        wait_width(article, page_width - 408, "Personal's panel open")

        step("16. A question asked before a provider is chosen waits for this space's panel only")
        sidebar.js("document.querySelector('.arcla-space-dot[title=\"Space 2\"]').click()")
        sidebar.wait(f"!{BUTTON}.shown", what="no button in Space 2")
        ai.js("aiPanel.handler.ask('question', 'Asked too early')")  # opens the panel: which provider?
        wait_panel(ai, {"picking": True}, "asks which provider")
        sidebar.wait(f"{BUTTON}.shown && {BUTTON}.checked", what="the button is back")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        wait_panel(ai, {"who": "Claude / Personal"}, "away")
        sidebar.js("document.querySelector('.arcla-space-dot[title=\"Space 2\"]').click()")
        wait_panel(ai, {"picking": True}, "back")
        ai.js("aiPanel.handler.choose('chatgpt')")
        fake.wait_count("/chatgpt", 2, "ChatGPT's page")
        time.sleep(1.5)
        assert len(fake.sent) == more + 6, "the question was dropped when the space changed"
        ai.js("aiPanel.handler.choose('')")
        wait_panel(ai, {"picking": True}, "choosing again")
        ai.js("aiPanel.handler.ask('question', 'Asked before choosing')")
        time.sleep(0.5)
        ai.js("aiPanel.handler.choose('chatgpt')")
        sent = fake.wait_sent(more + 7, "the waiting question")
        assert sent["provider"] == "chatgpt" and sent["text"].strip() == "Asked before choosing", sent

        step("17. The sidebar hidden: the button stands after the sidebar button")
        sidebar.js("arcla.top.handler.toggleSidebar()")
        sidebar.wait("innerWidth <= 100", what="the sidebar hidden")
        assert sidebar.rect("#sidebar-button") == [8, 4, 28, 28], sidebar.rect("#sidebar-button")
        assert sidebar.rect("#ai-button") == [38, 4, 28, 28], sidebar.rect("#ai-button")
        sidebar.js("arcla.top.handler.toggleSidebar()")
        sidebar.wait("innerWidth > 100", what="the sidebar back")

        step("18. After a restart: providers kept, the panel open where it was")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        wait_panel(ai, {"who": "Claude / Personal"}, "Personal")
        time.sleep(3)  # the session is written every few seconds
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        loads = fake.count("/claude/new")
        proc, browser, profile, sidebar = start(args.binary, profile, ["--restore-last-session"])
        kept = False
        ai = browser.page("chrome://arcla/ai.html")
        wait_panel(ai, {"who": "Claude / Personal", "welcome": True, "picking": False}, "Claude, open, after a restart")
        sidebar.wait(f"{BUTTON}.checked", what="the button lit")
        fake.wait_count("/claude/new", loads + 1, "Claude's page loads again")
        wait_width(ai, 400, "400 wide")
        sidebar.js("document.querySelector('.arcla-space-dot[title=\"Space 2\"]').click()")
        wait_panel(ai, {"who": "ChatGPT / Space 2"}, "ChatGPT kept in Space 2")
        cdp.quit(proc, browser, profile)
        kept = True

        step("19. A private window has no AI panel")
        proc, browser, profile, sidebar = start(args.binary, new_profile(), ["--incognito", article_url])
        kept = False
        article = browser.page(article_url)
        time.sleep(0.5)
        assert not sidebar.js(BUTTON)["shown"], "no button in a private window"
        key(article, "x", "KeyX", 0x58, ctrl=True, alt=True)
        time.sleep(0.5)
        assert article.js("innerWidth") == page_width, "no panel in a private window"
        menu, box, thread = page_menu(proc.pid, article, 500, 600)
        assert menu_height - (box[3] - box[1]) >= 40, ("Arcla's items are not in a private window's menu",
                                                       menu_height, box)
        menu_keys(proc.pid, menu, thread, 0x1B)
        cdp.quit(proc, browser, profile)
        kept = True

        step("20. In a dark space: a dark card with an edge line")
        proc, browser, profile, sidebar = start(args.binary, new_profile(), [article_url, "--force-dark-mode"])
        kept = False
        sidebar.wait(f"{BUTTON}.shown", what="the AI button")
        sidebar.js("arcla.top.handler.toggleAi()")
        ai = browser.page("chrome://arcla/ai.html")
        wait_panel(ai, {"picking": True}, "the providers")
        ai.js("aiPanel.handler.choose('claude')")
        wait_panel(ai, {"welcome": True, "title": "Ada Lovelace"}, "Arcla's start")
        # The dark card can take a moment to be painted on a busy computer: look again until it is.
        fx, fy = browser.frame()
        end = time.time() + 5
        while True:
            time.sleep(0.4)
            got = browser.pixels()[2](fx + w - 8 - 200, fy + 36 + 100)
            if all(abs(a - b) <= 3 for a, b in zip(got, (31, 29, 39))) or time.time() > end:
                break
        browser.screenshot(os.path.join(args.out, "ai-panel-dark.png"))
        assert all(abs(a - b) <= 3 for a, b in zip(got, (31, 29, 39))), got

        print(f"ai test passed; screenshots in {args.out}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
