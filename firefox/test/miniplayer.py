"""The mini player: a tab playing sound, off screen, gets a card at the bottom of the sidebar.

  python firefox/test/miniplayer.py <browser> [--inject] [--out DIR]

Pages come from a server on this PC; the sound is a tone this script makes (a WAV file), and the page
that has a Media Session sets a title, an artist, a picture and handlers for play, pause, previous and
next that write what they were asked into the page's title. Nothing is fetched from the internet.

The test profile sets media.autoplay.default to 0 (allow), so a page's <audio autoplay> starts its sound
without a click while the browser runs headless and nobody clicks.

It checks (docs/firefox-design.md, "Mini player"): no player while the tab is on screen; after
switching away it shows the page's title, artist, site and picture (asked for without cookies; one over
1 MB is not shown), and previous/next; play/pause,
previous and next reach the page's own handlers, mute mutes the tab; the update card and the space dots
stay visible and take clicks with it shown; it stays through a switch to another space (a dark one);
a click on it goes back to the tab, in its space, and hides it; a tab whose video is in Picture-in-
Picture has none; of two tabs the one that started last is shown; a page without a Media Session gets
its title and no previous/next; and the player goes when the sound ends.
"""
import argparse
import http.server
import io
import math
import os
import sys
import threading
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402


def tone(seconds, rate=8000, pitch=440):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes(int(128 + 50 * math.sin(2 * math.pi * pitch * i / rate)) for i in range(seconds * rate)))
    return buf.getvalue()


LONG = tone(30)
SHORT = tone(6, pitch=660)
# A picture over the player's 1 MB limit: it must not be shown, and the tab's icon stays.
BIG_ART = b"<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'><!--" + b"x" * (1536 * 1024) + b"--></svg>"
ART_REQUESTS = []  # the Cookie header of each request for a picture by the player ("" when none)
ART = b"<svg xmlns='http://www.w3.org/2000/svg' width='96' height='96'><rect width='96' height='96' fill='#2a9d8f'/><circle cx='48' cy='48' r='20' fill='#e9c46a'/></svg>"

SESSION_PAGE = """<!doctype html><meta charset=utf-8><title>{title}</title>
<body><h1>{title}</h1><audio id=a src=/long.wav loop autoplay></audio>
<script>
document.cookie = "signedin=yes; SameSite=Strict";
const log = [];
navigator.mediaSession.metadata = new MediaMetadata({{ title: "{song}", artist: "Arcla Band", artwork: [{{ src: "{art}", sizes: "96x96", type: "image/svg+xml" }}] }});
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
        if path in ("/art.svg", "/big.svg"):
            # The page's own requests (Firefox fetches the picture for the page too) name it as Referer;
            # the player's name no page.
            if not self.headers.get("Referer"):
                ART_REQUESTS.append(self.headers.get("Cookie") or "")
            return self.answer(ART if path == "/art.svg" else BIG_ART, "image/svg+xml")
        if path == "/song":
            return self.answer(SESSION_PAGE.format(title="Song page", song="Test song", art="/art.svg").encode(), "text/html; charset=utf-8")
        if path == "/song2":
            return self.answer(SESSION_PAGE.format(title="Second page", song="Second song", art="/big.svg").encode(), "text/html; charset=utf-8")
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


# What the player shows, and where its parts and their neighbours are.
STATE = """
  const p = document.getElementById("arcla-miniplayer");
  const r = e => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(Math.round); };
  const art = p.querySelector(".art");
  return {
    shown: !p.hidden && p.getBoundingClientRect().height > 0,
    tab: Object.keys(window._mp || {}).find(k => _mp[k] == Arcla.miniTab) || null,
    title: p.querySelector(".title").textContent,
    sub: p.querySelector(".sub").textContent,
    artwork: art.hasAttribute("artwork") && art.complete && art.naturalWidth > 0,
    playing: p.querySelector(".play").hasAttribute("playing"),
    prev: !p.querySelector(".prev").hidden,
    next: !p.querySelector(".next").hidden,
    muted: p.querySelector(".mute").hasAttribute("muted"),
    box: r(p),
    selected: Object.keys(window._mp || {}).find(k => _mp[k] == gBrowser.selectedTab) || null,
    space: Arcla.activeId,
  };
"""

# Is the element at the centre of `el` (or inside it) `el` itself? That is what a click there reaches.
HIT = """
  const el = document.querySelector(arguments[0]);
  if (!el) return "missing";
  const b = el.getBoundingClientRect();
  if (!b.width || !b.height) return "not drawn";
  const at = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2);
  return at == el || el.contains(at) ? "ok" : "covered by " + (at?.id || at?.className || at?.localName);
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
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

    def state():
        return m.js(STATE)

    def wait_state(test, what, timeout=10):
        deadline = time.time() + timeout
        while True:
            s = state()
            if test(s):
                return s
            if time.time() > deadline:
                check(False, f"timed out waiting for {what}: {s}")
                return s
            time.sleep(0.2)

    def open_tab(name, url, title):
        """Opens a tab and keeps it under a name (Arcla puts a new tab at the top, so places change)."""
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0]); (window._mp ||= {})[arguments[1]] = gBrowser.selectedTab;",
             url, name)
        m.wait("return gBrowser.selectedTab.label == arguments[0] && !gBrowser.selectedTab.hasAttribute('busy')", title,
               what=title)
        return name

    def play_here():
        """The page's <audio> starts by itself (autoplay, allowed without a click: media.autoplay.default is 0)."""
        try:
            m.wait("return gBrowser.selectedTab.linkedBrowser.browsingContext.mediaController?.isActive", what="Firefox controls the media")
        except AssertionError:
            print("   media state:", m.js("""
              const t = gBrowser.selectedTab, mc = t.linkedBrowser.browsingContext.mediaController;
              return { label: t.label, soundplaying: t.hasAttribute("soundplaying"), blocked: t.hasAttribute("activemedia-blocked"),
                       active: mc?.isActive, playing: mc?.isPlaying, audible: mc?.isAudible };
            """), flush=True)
            raise

    def select(i):
        m.js("gBrowser.selectedTab = _mp[arguments[0]]", i)

    def click(selector):
        m.js("document.querySelector(arguments[0]).click()", selector)

    def page_title(i):
        return m.js("return _mp[arguments[0]].label", i)

    proc, m, profile = launch(args.binary, prefs={**(ARCLA_PREFS if args.inject else {}), "media.autoplay.default": 0})
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        light = m.js("return Arcla.activeId")

        step("A tab that plays sound and is on screen has no mini player")
        song = open_tab("song", base + "/song", "Song page")
        play_here()
        time.sleep(1)
        check(not state()["shown"], f"a player for the tab on screen: {state()}")

        step("Switching to another tab shows the player, with the page's title, artist, site and picture")
        other = open_tab("other", base + "/other", "Other page")
        s = wait_state(lambda s: s["shown"] and s["artwork"], "the player with its picture")
        check(s["tab"] == song, f"the player is for tab {s['tab']}, not the song's ({song})")
        check(s["title"] == "Test song", f"title: {s['title']!r}")
        check(s["sub"] == "Arcla Band · 127.0.0.1", f"second line: {s['sub']!r}")
        check(s["playing"] and s["prev"] and s["next"], f"play state and buttons: {s}")
        check(s["box"][0] == 8 and s["box"][2] == 240, f"not 8 from the sidebar's sides: {s['box']}")
        check(ART_REQUESTS and not any(ART_REQUESTS), f"the picture was asked for with the page's cookies: {ART_REQUESTS}")

        step("With the player shown, the update card and the space dots are visible and take clicks")
        m.js("""Arcla.showUpdate({ id: "test", kind: "restart", title: "Update ready", detail: "Arcla 9.9.9", go: "Restart",
                                   action: () => { window._arclaTestUpdate = (window._arclaTestUpdate || 0) + 1; } })""")
        time.sleep(0.3)
        boxes = m.js("""
          const r = id => { const b = document.getElementById(id).getBoundingClientRect(); return [b.top, b.bottom].map(Math.round); };
          return { player: r("arcla-miniplayer"), update: r("arcla-update"), bottom: r("arcla-bottom"), height: innerHeight };
        """)
        check(boxes["player"][1] <= boxes["update"][0] and boxes["update"][1] <= boxes["bottom"][0]
              and boxes["bottom"][1] <= boxes["height"], f"player, update card and bottom row overlap or are off screen: {boxes}")
        for sel in ("#arcla-update .go", "#arcla-update .later", ".arcla-space-dot.active", "#arcla-add-space",
                    "#arcla-archive-btn", "#arcla-miniplayer .play", "#arcla-miniplayer .info"):
            hit = m.js(HIT, sel)
            check(hit == "ok", f"{sel}: {hit}")
        click("#arcla-update .go")
        check(m.js("return window._arclaTestUpdate") == 1, "the update card's button did not take the click")
        m.screenshot(os.path.join(args.out, "miniplayer-light-update.png"))
        m.js("Arcla.showUpdate(null)")
        time.sleep(0.3)
        m.screenshot(os.path.join(args.out, "miniplayer-light.png"))

        step("Pause, play, next and previous reach the page's own handlers")
        click("#arcla-miniplayer .play")
        m.wait("return _mp[arguments[0]].label.endsWith('pause')", song, what="the page's pause handler")
        s = wait_state(lambda s: not s["playing"], "the player to show Play")
        check(s["shown"], "the player went away when paused")
        click("#arcla-miniplayer .play")
        m.wait("return _mp[arguments[0]].label.endsWith('pause,play')", song, what="the page's play handler")
        wait_state(lambda s: s["playing"], "the player to show Pause")
        click("#arcla-miniplayer .next")
        m.wait("return _mp[arguments[0]].label.endsWith('play,nexttrack')", song, what="the page's next handler")
        click("#arcla-miniplayer .prev")
        m.wait("return _mp[arguments[0]].label.endsWith('nexttrack,previoustrack')", song, what="the page's previous handler")
        check(m.js("return gBrowser.selectedTab == _mp[arguments[0]]", other), "a button took you to the tab")

        step("Mute mutes the tab, and unmutes it")
        click("#arcla-miniplayer .mute")
        check(m.js("return _mp[arguments[0]].muted", song), "the tab is not muted")
        wait_state(lambda s: s["muted"], "the mute button to show muted")
        click("#arcla-miniplayer .mute")
        check(not m.js("return _mp[arguments[0]].muted", song), "the tab is still muted")

        step("The player stays through a switch to another space (a dark one)")
        m.js("""Arcla.addSpace(); document.getElementById('arcla-editor').hidePopover();
                Arcla.activeSpace.mode = 'dark'; Arcla.saveState(); Arcla.render(); Arcla.applySpace();""")
        dark = m.js("return Arcla.activeId")
        check(dark != light, "no new space")
        s = wait_state(lambda s: s["shown"] and s["space"] == dark, "the player in the dark space")
        check(s["tab"] == song, f"the player in the other space is for tab {s['tab']}")
        for sel in (".arcla-space-dot.active", "#arcla-miniplayer .play"):
            hit = m.js(HIT, sel)
            check(hit == "ok", f"{sel} in the dark space: {hit}")
        m.screenshot(os.path.join(args.out, "miniplayer-dark.png"))

        step("A click on the player goes back to the tab, in its space, and the player goes")
        check(m.js("return document.querySelector('#arcla-miniplayer .info').localName") == "button",
              "the way back to the tab is not a button the keyboard can reach")
        click("#arcla-miniplayer .info")
        s = wait_state(lambda s: not s["shown"], "the player to go")
        check(s["selected"] == song and s["space"] == light, f"after the click: selected {s['selected']}, space {s['space']}")

        step("A tab whose video is in Picture-in-Picture has no mini player")
        select(other)
        wait_state(lambda s: s["shown"], "the player")
        # Picture-in-Picture of a real video needs a video file; Firefox marks the tab, which is what Arcla reads.
        m.js("const t = _mp[arguments[0]]; t.setAttribute('pictureinpicture', 'true'); gBrowser._tabAttrModified(t, ['pictureinpicture']);", song)
        wait_state(lambda s: not s["shown"], "the player to go for Picture-in-Picture")
        m.js("const t = _mp[arguments[0]]; t.removeAttribute('pictureinpicture'); gBrowser._tabAttrModified(t, ['pictureinpicture']);", song)
        wait_state(lambda s: s["shown"] and s["tab"] == song, "the player back when Picture-in-Picture closes")

        step("Of two tabs playing, the one that started last is shown (its picture is over 1 MB: the icon instead); when it closes, the other")
        second = open_tab("second", base + "/song2", "Second page")
        play_here()
        select(other)
        s = wait_state(lambda s: s["shown"] and s["tab"] == second, "the player for the second tab")
        check(s["title"] == "Second song", f"title: {s['title']!r}")
        time.sleep(1.5)  # time to fetch the picture
        s = state()
        check(not s["artwork"] and len(ART_REQUESTS) >= 2, f"a picture over 1 MB was shown, or never asked for: {s}, {len(ART_REQUESTS)} requests")
        m.js("gBrowser.removeTab(_mp[arguments[0]], { animate: false })", second)
        wait_state(lambda s: s["shown"] and s["tab"] == song, "the player for the first tab again")

        step("A page without a Media Session: its title, no previous or next; the player goes when the sound ends")
        m.js("gBrowser.removeTab(_mp[arguments[0]], { animate: false })", song)
        wait_state(lambda s: not s["shown"], "no player once the song's tab is closed")
        plain = open_tab("plain", base + "/plain", "Short sound")
        play_here()
        select(other)
        s = wait_state(lambda s: s["shown"], "the player for the short sound")
        check(s["tab"] == plain, f"the player is for tab {s['tab']}, not the short sound's ({plain})")
        check(s["title"] == "Short sound" and s["sub"] == "127.0.0.1", f"title and second line: {s['title']!r} {s['sub']!r}")
        check(not s["prev"] and not s["next"], f"previous or next for a page without them: {s}")
        wait_state(lambda s: not s["shown"], "the player to go when the sound ends", timeout=20)

        errors = m.js("return window._arclaErrors || []")
        check(not errors, f"script errors: {errors}")
    finally:
        close(proc, m, profile)
        server.shutdown()

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"mini player check passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
