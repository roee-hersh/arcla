"""The mini player in the Chromium build (docs/firefox-design.md, "Mini player").

    py -3 miniplayer.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Pages come from a server on this PC; the sound is a tone this script makes (a WAV file), and the page
that has a Media Session sets a title, an artist, a picture and handlers for play, pause, previous and
next that write what they were asked into the page's title. Nothing is fetched from the internet, and
the browser's sound is off (--mute-audio): nothing is heard.

It checks: no player while the tab is on screen; after switching away the card shows the page's title,
artist, site and picture, and previous/next, 8 from the sidebar's sides right above the bottom row;
play/pause, previous and next reach the page's own handlers; mute mutes the tab; it stays through a
switch to another space; a click on it goes back to the tab, in its space, and hides it; of two tabs
the one that started last is shown, and the other when that one closes; a page without a Media Session
gets its title and no previous/next; and the player goes when the sound ends.

Not checked here: a tab whose video is in Picture-in-Picture has no player (that needs a real video).
"""
import argparse
import http.server
import io
import json
import math
import os
import struct
import sys
import threading
import time
import wave
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402


def step(text):
    print(f"step {text}", flush=True)


def tone(seconds, rate=8000, pitch=440):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes(int(128 + 50 * math.sin(2 * math.pi * pitch * i / rate)) for i in range(seconds * rate)))
    return buf.getvalue()


def png(size, rgb):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = (b"\x00" + bytes(rgb) * size) * size
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


LONG = tone(30)
SHORT = tone(7, pitch=660)
ART = png(96, (42, 157, 143))

SESSION_PAGE = """<!doctype html><meta charset=utf-8><title>{title}</title>
<body><h1>{title}</h1><audio id=a src=/long.wav loop autoplay></audio>
<script>
const log = [];
navigator.mediaSession.metadata = new MediaMetadata({{ title: "{song}", artist: "Arcla Band",
    artwork: [{{ src: "/art.png", sizes: "96x96", type: "image/png" }}] }});
for (const k of ["play", "pause", "previoustrack", "nexttrack"]) {{
  navigator.mediaSession.setActionHandler(k, () => {{
    log.push(k);
    if (k == "play") a.play();
    if (k == "pause") a.pause();
    document.title = "{title} " + log.join(",");
  }});
}}
</script>"""

PLAIN_PAGE = """<!doctype html><meta charset=utf-8><title>Short sound</title>
<body><h1>Short sound</h1><audio id=a src=/short.wav autoplay></audio>"""


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/long.wav":
            return self.answer(LONG, "audio/wav")
        if path == "/short.wav":
            return self.answer(SHORT, "audio/wav")
        if path == "/art.png":
            return self.answer(ART, "image/png")
        if path == "/song":
            return self.answer(SESSION_PAGE.format(title="Song page", song="Test song").encode(), "text/html; charset=utf-8")
        if path == "/song2":
            return self.answer(SESSION_PAGE.format(title="Second page", song="Second song").encode(),
                               "text/html; charset=utf-8")
        if path == "/plain":
            return self.answer(PLAIN_PAGE.encode(), "text/html; charset=utf-8")
        if path == "/other":
            return self.answer(b"<!doctype html><title>Other page</title><h1>Other page</h1>", "text/html; charset=utf-8")
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def answer(self, body, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# What the card shows, and where it and its neighbours are.
STATE = """
(() => {
  const p = document.getElementById('arcla-miniplayer');
  const r = e => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(Math.round); };
  const art = p.querySelector('.art');
  return {
    shown: !p.hidden && p.getBoundingClientRect().height > 0,
    title: p.querySelector('.title').textContent,
    sub: p.querySelector('.sub').textContent,
    artwork: art.hasAttribute('artwork') && art.complete && art.naturalWidth > 0,
    playing: p.querySelector('.play').hasAttribute('playing'),
    prev: !p.querySelector('.prev').hidden,
    next: !p.querySelector('.next').hidden,
    muted: p.querySelector('.mute').hasAttribute('muted'),
    box: r(p),
    bottom: r(document.getElementById('arcla-bottom')),
    rows: r(document.getElementById('rows')),
    selected: document.querySelector('.row.tab[selected] .title')?.textContent ?? '',
    space: document.querySelector('#arcla-space-name').textContent,
  };
})()
"""

# Is the element at the centre of the one asked for that element, or inside it?
HIT = """
(sel => {
  const el = document.querySelector(sel);
  if (!el) return 'missing';
  const b = el.getBoundingClientRect();
  if (!b.width || !b.height) return 'not drawn';
  const at = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2);
  return at == el || el.contains(at) ? 'ok' : 'covered by ' + (at?.id || at?.className || at?.localName);
})
"""


def tab_row(title):
    return ("[...document.querySelectorAll('.row.tab')].find(e => "
            f"e.querySelector('.title').textContent.startsWith({json.dumps(title)}))")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    proc, browser, profile = cdp.launch(
        args.binary, args=[base + "/other", "--autoplay-policy=no-user-gesture-required", "--mute-audio"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")

        def state():
            return sidebar.js(STATE)

        def wait_state(test, what, timeout=10):
            end = time.time() + timeout
            while True:
                s = state()
                if test(s):
                    return s
                assert time.time() < end, f"timed out waiting for {what}: {s}"
                time.sleep(0.2)

        def select(title):
            sidebar.wait(f"!!{tab_row(title)}", what=f"the row {title}")
            sidebar.js(f"{tab_row(title)}.click()")
            wait_state(lambda s: s["selected"].startswith(title), f"{title} selected")

        def click(selector):
            sidebar.js(f"document.querySelector({json.dumps(selector)}).click()")

        def title_of(page):
            return page.js("document.title")

        step("1. A tab that plays sound and is on screen has no mini player")
        browser.new_tab(base + "/song")
        song = browser.page(base + "/song")
        song.wait("!document.querySelector('#a').paused && document.querySelector('#a').currentTime > 0.3",
                  what="the song playing")
        time.sleep(1)
        assert not state()["shown"], state()

        step("2. Going to another tab shows the card: the page's title, artist, site and picture")
        left = time.time()
        select("Other page")
        s = wait_state(lambda s: s["shown"] and s["artwork"], "the card with its picture")
        assert time.time() - left >= 0.35, "it waits 400 ms after the tab is left"
        assert s["title"] == "Test song" and s["sub"] == "Arcla Band \u00b7 127.0.0.1", s
        assert s["playing"] and s["prev"] and s["next"] and not s["muted"], s
        assert s["box"][0] == 8 and s["box"][2] == 240, s["box"]
        assert s["box"][1] + s["box"][3] + 8 == s["bottom"][1], ("8 above the bottom row", s)
        assert s["rows"][1] + s["rows"][3] <= s["box"][1], ("the tab list ends above the card", s)
        look = sidebar.js("""(() => { const p = document.getElementById('arcla-miniplayer');
            const c = getComputedStyle(p), a = getComputedStyle(p.querySelector('.art')),
                  b = p.querySelector('.play').getBoundingClientRect(), t = getComputedStyle(p.querySelector('.title')),
                  u = getComputedStyle(p.querySelector('.sub'));
            return [c.borderRadius, c.padding, a.width, a.height, a.borderRadius, b.width, b.height,
                    t.fontSize, t.fontWeight, u.fontSize]; })()""")
        assert look == ["10px", "8px", "32px", "32px", "6px", 28, 28, "12px", "600", "11px"], look
        for sel in (".arcla-space-dot", "#arcla-add-space", "#arcla-archive-btn", "#arcla-miniplayer .play",
                    "#arcla-miniplayer .info"):
            assert sidebar.js(f"{HIT}({json.dumps(sel)})") == "ok", (sel, sidebar.js(f"{HIT}({json.dumps(sel)})"))
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "miniplayer.png"))

        step("3. Pause, play, next and previous reach the page's own handlers")
        click("#arcla-miniplayer .play")
        song.wait("document.title.endsWith('pause')", what="the page's pause handler")
        s = wait_state(lambda s: not s["playing"], "the card shows Play")
        assert s["shown"], "the card stays while paused"
        click("#arcla-miniplayer .play")
        song.wait("document.title.endsWith('pause,play')", what="the page's play handler")
        wait_state(lambda s: s["playing"], "the card shows Pause")
        click("#arcla-miniplayer .next")
        song.wait("document.title.endsWith('play,nexttrack')", what="the page's next handler")
        click("#arcla-miniplayer .prev")
        song.wait("document.title.endsWith('nexttrack,previoustrack')", what="the page's previous handler")
        assert state()["selected"].startswith("Other page"), "a button does not go to the tab"

        step("4. Mute mutes the tab, and unmutes it")
        click("#arcla-miniplayer .mute")
        wait_state(lambda s: s["muted"], "the mute button shows muted")
        # (The card's state is the tab's own muted state. The row's speaker is not checked: with the
        # browser's sound off for the test, no tab counts as heard, so rows show no speaker.)
        click("#arcla-miniplayer .mute")
        wait_state(lambda s: not s["muted"], "unmuted")

        step("5. The card stays through a switch to another space")
        click("#arcla-add-space")
        sidebar.wait("document.querySelector('#arcla-add-menu').matches(':popover-open')", what="the + menu")
        click("#arcla-add-menu [data-item=space]")
        s = wait_state(lambda s: s["space"] == "Space 2" and s["shown"], "the card in Space 2")
        sidebar.js("document.querySelector('#arcla-editor').hidePopover()")
        assert s["title"] == "Test song", s
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "miniplayer-space.png"))

        step("6. A click on the card goes back to the tab, in its space, and the card goes")
        assert sidebar.js("document.querySelector('#arcla-miniplayer .info').localName") == "button"
        click("#arcla-miniplayer .info")
        s = wait_state(lambda s: not s["shown"], "the card gone")
        s = wait_state(lambda s: s["selected"].startswith("Song page") and s["space"] == "Personal", "back at the song")

        step("7. Of two tabs playing, the one that started last is shown; when it closes, the other")
        browser.new_tab(base + "/song2")
        second = browser.page(base + "/song2")
        second.wait("!document.querySelector('#a').paused && document.querySelector('#a').currentTime > 0.3",
                    what="the second song playing")
        select("Other page")
        s = wait_state(lambda s: s["shown"] and s["title"] == "Second song", "the card for the second tab")
        second.send("Page.close")
        s = wait_state(lambda s: s["shown"] and s["title"] == "Test song", "the card for the first tab again")

        step("8. A page without a Media Session: its title, no previous or next; the card goes when the sound ends")
        song.send("Page.close")
        wait_state(lambda s: not s["shown"], "no card once the song's tab is closed")
        browser.new_tab(base + "/plain")
        plain = browser.page(base + "/plain")
        plain.wait("!document.querySelector('#a').paused && document.querySelector('#a').currentTime > 0.2",
                   what="the short sound playing")
        select("Other page")
        s = wait_state(lambda s: s["shown"], "the card for the short sound")
        assert s["title"] == "Short sound" and s["sub"] == "127.0.0.1", s
        assert not s["prev"] and not s["next"] and not s["artwork"], s
        wait_state(lambda s: not s["shown"], "the card goes when the sound ends", timeout=20)

        print(f"mini player test passed; screenshots in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
