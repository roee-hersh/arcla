#!/usr/bin/env python3
"""Arc's small touches: Ctrl+Tab in the order tabs were used, Ctrl+Shift+C copies the page's link,
picture-in-picture when you leave a playing video, and switching spaces by swipe and by Ctrl+1..9.

  touches.py BINARY [--inject] [--out DIR]

Keys are pressed through Marionette (real key events inside the browser, not the system keyboard).
The swipe is sent as the wheel events a touchpad sends. All pages come from a local server.
"""
import argparse
import http.server
import io
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402


def tone_wav(seconds=60, rate=8000):
    """A quiet tone long enough for Firefox to offer picture-in-picture (45 s or more)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        period = bytes(128 + (4 if (i // 10) % 2 else -4) for i in range(20))
        w.writeframes(period * (seconds * rate // len(period)))
    return buf.getvalue()


TONE = tone_wav()


class Pages(http.server.BaseHTTPRequestHandler):
    """/Title -> a page with that title; /Video -> a page playing a long (muted) clip; /tone.wav."""

    def do_GET(self):
        # The title is the path without its query: /Clean?id=7&utm_source=x is titled "Clean".
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path.strip("/"))
        if path == "tone.wav":
            # Media is fetched in ranges; the whole file is fine for a 480 KB clip.
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(TONE)))
            self.end_headers()
            self.wfile.write(TONE)
            return
        if path == "favicon.ico":
            self.send_response(404)
            self.end_headers()
            return
        title = path or "Home"
        body = f"<!doctype html><meta charset=utf-8><title>{title}</title><body style='font:16px system-ui;margin:60px'><h1>{title}</h1>"
        if title == "Video":
            body += ("<video src='/tone.wav' muted autoplay loop style='width:480px;height:270px;background:#222'></video>"
                     "<script>const v = document.querySelector('video'); v.ontimeupdate = () => {"
                     " if (!v.paused && v.readyState > 2 && v.duration >= 45) document.title = 'Video playing'; };</script>")
        body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


CTRL, SHIFT, TAB, NUMPAD2 = "", "", "", ""


def keys(m, *chord):
    """Press the keys in order, then let them go in reverse."""
    down = [{"type": "keyDown", "value": k} for k in chord]
    up = [{"type": "keyUp", "value": k} for k in reversed(chord)]
    m.send("WebDriver:PerformActions", {"actions": [{"type": "key", "id": "kbd", "actions": down + up}]})
    m.send("WebDriver:ReleaseActions")


SWIPE = """
  // A touchpad's sideways swipe: wheel events in pixels, about 16 ms apart.
  const [total, steps] = arguments;
  const done = arguments[arguments.length - 1];
  const area = document.getElementById("sidebar-container");
  const r = area.getBoundingClientRect();
  let i = 0;
  const send = () => {
    if (i++ == steps) {
      return setTimeout(done, Arcla.SWIPE_END_MS + 400);
    }
    area.dispatchEvent(new WheelEvent("wheel", { deltaX: total / steps, deltaY: 0, deltaMode: 0, bubbles: true,
      cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 }));
    setTimeout(send, 16);
  };
  send();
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
    base = f"http://localhost:{server.server_port}"
    profile = tempfile.mkdtemp(prefix="arcla-touches-")
    prefs = dict(ARCLA_PREFS) if args.inject else {}

    def step(name):
        print(f"step {name}", flush=True)

    def shot(name):
        time.sleep(0.4)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, f"touches-{name}.png"))

    def open_page(title):
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", f"{base}/{urllib.parse.quote(title)}")
        m.wait("return gBrowser.selectedTab.label == arguments[0]", title, what=f"page {title}")

    selected = "return gBrowser.selectedTab.label"
    space = "return Arcla.activeSpace.name"
    select = "gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == arguments[0])"

    proc, m, _ = launch(args.binary, prefs=prefs, profile=profile)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")

        step("1. Firefox's own settings for Ctrl+Tab and picture-in-picture are on; the link cleaner is ready")
        assert m.js("return Services.prefs.getBoolPref('browser.ctrlTab.sortByRecentlyUsed')")
        assert m.js("return Services.prefs.getBoolPref('media.videocontrols.picture-in-picture.enable-when-switching-tabs.enabled')")

        # Firefox loads its lists of tracking parameters only when its stripper is first asked for. Arcla
        # asks when the window is first idle, so a moment after that the first question already gets a clean
        # answer. One question only: asking again and again would load the lists by itself.
        m.wait("return Arcla._cleanCopyAsked", what="Arcla asked for the link cleaner")
        time.sleep(2)
        first = m.js("""
          const u = Services.io.newURI('http://localhost:1/a?id=7&utm_source=x&fbclid=y');
          const r = Cc['@mozilla.org/url-query-string-stripper;1'].getService(Ci.nsIURLQueryStringStripper).stripForCopyOrShare(u);
          return r && r.spec;
        """)
        assert first == "http://localhost:1/a?id=7", f"the link cleaner was not ready after start: {first}"

        step("2. Ctrl+Tab goes to the tab used last, and stays in the space")
        for title in ["Alpha", "Bravo", "Charlie", "Delta"]:
            open_page(title)
        m.js("Arcla.addSpace(); document.getElementById('arcla-editor').hidePopover?.()")
        m.wait("return Arcla.spaces.length == 2", what="second space")
        m.js("Arcla.activeSpace.name = 'Work'; Arcla.saveState(); Arcla.render()")
        open_page("Tickets")
        m.js("Arcla.switchSpace(Arcla.spaces[0].id)")
        m.wait(selected + " == 'Delta'", what="back in the first space")
        m.js(select, "Bravo")
        m.js(select, "Delta")
        time.sleep(0.3)
        keys(m, CTRL, TAB)
        # In tab-strip order it would be Alpha (after Delta, from the start); Tickets, used more
        # recently than Bravo, is in the other space.
        m.wait(selected + " == 'Bravo'", what="Ctrl+Tab to the tab used last")
        keys(m, CTRL, TAB)
        m.wait(selected + " == 'Delta'", what="Ctrl+Tab back")
        assert m.js(space) != "Work"

        step("3. Ctrl+Shift+C copies the page's link and shows Copied link")
        m.js("""
          const t = Cc['@mozilla.org/widget/transferable;1'].createInstance(Ci.nsITransferable);
          t.init(null); t.addDataFlavor('text/plain');
          const s = Cc['@mozilla.org/supports-string;1'].createInstance(Ci.nsISupportsString); s.data = 'before';
          t.setTransferData('text/plain', s);
          Services.clipboard.setData(t, null, Ci.nsIClipboard.kGlobalClipboard);
        """)
        m.js("gBrowser.selectedBrowser.focus()")
        keys(m, CTRL, SHIFT, "c")
        clip = m.js("""
          const t = Cc['@mozilla.org/widget/transferable;1'].createInstance(Ci.nsITransferable);
          t.init(null); t.addDataFlavor('text/plain');
          Services.clipboard.getData(t, Ci.nsIClipboard.kGlobalClipboard, window.browsingContext.currentWindowContext);
          const out = {}; t.getTransferData('text/plain', out);
          return out.value.QueryInterface(Ci.nsISupportsString).data;
        """)
        assert clip == f"{base}/Delta", clip
        toast = m.wait("""
          const t = document.getElementById('arcla-toast');
          if (!t || !t.hasAttribute('shown') || getComputedStyle(t).opacity != '1') return null;
          const r = t.getBoundingClientRect(), page = document.getElementById('tabbrowser-tabpanels').getBoundingClientRect();
          return { text: t.textContent, top: r.top - page.top, right: page.right - r.right, pointer: getComputedStyle(t).pointerEvents };
        """, what="toast")
        assert toast["text"] == "Copied link" and 6 < toast["top"] < 16 and 6 < toast["right"] < 16, toast
        assert toast["pointer"] == "none", toast
        time.sleep(1)
        assert not m.js("return document.querySelector('.devtools-toolbox-bottom-iframe, .devtools-toolbox-side-iframe') || [...Services.wm.getEnumerator('devtools:toolbox')].length"), "Ctrl+Shift+C opened the Inspector"
        shot("copied-link")
        m.wait("return !document.getElementById('arcla-toast').hasAttribute('shown')", timeout=4, what="toast goes away")
        # A blank page has no link to copy: nothing happens.
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab('about:blank')")
        time.sleep(0.5)
        keys(m, CTRL, SHIFT, "c")
        time.sleep(0.3)
        assert not m.js("return document.getElementById('arcla-toast').hasAttribute('shown')")
        m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")

        step("3b. The copied link is clean: tracking parameters go, the page's own stay")
        read_clip = """
          const t = Cc['@mozilla.org/widget/transferable;1'].createInstance(Ci.nsITransferable);
          t.init(null); t.addDataFlavor('text/plain');
          Services.clipboard.getData(t, Ci.nsIClipboard.kGlobalClipboard, window.browsingContext.currentWindowContext);
          const out = {}; t.getTransferData('text/plain', out);
          return out.value.QueryInterface(Ci.nsISupportsString).data;
        """
        write_clip = """
          const t = Cc['@mozilla.org/widget/transferable;1'].createInstance(Ci.nsITransferable);
          t.init(null); t.addDataFlavor('text/plain');
          const s = Cc['@mozilla.org/supports-string;1'].createInstance(Ci.nsISupportsString); s.data = arguments[0];
          t.setTransferData('text/plain', s);
          Services.clipboard.setData(t, null, Ci.nsIClipboard.kGlobalClipboard);
        """
        cases = [
            # Firefox's lists: utm_* and fbclid (strip-on-share and query stripping), gclid, msclkid.
            ("Clean?id=7&utm_source=news&fbclid=abc123&utm_medium=email&gclid=x9&lang=en&msclkid=m1#top",
             "Clean?id=7&lang=en#top"),
            # Nothing to strip: copied as it is.
            ("Plain?q=arc+browser&page=2", "Plain?q=arc+browser&page=2"),
            # Only tracking: no "?" left behind.
            ("Only?utm_campaign=winter&utm_source=x", "Only"),
        ]
        for path, want in cases:
            m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", f"{base}/{path}")
            m.wait("return gBrowser.selectedBrowser.contentTitle == arguments[0]", path.split("?")[0], what=f"page {path}")
            m.js(write_clip, "before")
            m.js("gBrowser.selectedBrowser.focus()")
            keys(m, CTRL, SHIFT, "c")
            clip = m.wait(f"const c = (() => {{ {read_clip} }})(); return c != 'before' && c", what=f"copy of {path}")
            assert m.js("return document.getElementById('arcla-toast').textContent") == "Copied link"
            assert clip == f"{base}/{want}", (path, clip)
            m.js("gBrowser.removeTab(gBrowser.selectedTab, { animate: false })")

        step("4. Ctrl+1..9 picks a space by its place")
        keys(m, CTRL, "2")
        m.wait(space + " == 'Work'", what="Ctrl+2")
        assert m.js(selected) == "Tickets"
        keys(m, CTRL, "1")
        m.wait(space + " != 'Work'", what="Ctrl+1")
        keys(m, CTRL, NUMPAD2)
        m.wait(space + " == 'Work'", what="Ctrl+2 on the number pad")
        keys(m, CTRL, "1")
        m.wait(space + " != 'Work'", what="Ctrl+1 again")
        tabs_before = m.js(selected)
        keys(m, CTRL, "5")  # no fifth space: nothing happens, and not Firefox's "fifth tab" either
        time.sleep(0.3)
        assert m.js(selected) == tabs_before and m.js(space) != "Work"

        step("5. A swipe on the sidebar switches space; a short one springs back")
        m.js_async(SWIPE, 30, 6)  # fingers left a little: not far enough
        assert m.js(space) != "Work"
        m.js_async(SWIPE, 8, 2)  # a quick nudge sideways, as when scrolling a little askew: not a flick
        assert m.js(space) != "Work"
        assert not m.js("return document.getElementById('tabbrowser-tabs').getAttribute('arcla-swiping') == 'true'")
        # Half way: the list follows the fingers and Work's name comes in from the right.
        # The fingers stay on the touchpad for the picture (a longer pause before it counts as let go).
        end_ms = m.js("return Arcla.SWIPE_END_MS")
        m.js("Arcla.SWIPE_END_MS = 3000")
        mid = m.js_async("""
          const done = arguments[arguments.length - 1];
          const area = document.getElementById("sidebar-container");
          let i = 0;
          const send = () => {
            if (i++ == 12) {
              const head = document.getElementById("arcla-space-head");
              return done({ x: new DOMMatrix(getComputedStyle(head).transform).m41,
                            ghost: document.getElementById("arcla-swipe-ghost").textContent,
                            shown: document.getElementById("arcla-swipe-clip").hasAttribute("shown") });
            }
            area.dispatchEvent(new WheelEvent("wheel", { deltaX: 5, deltaMode: 0, bubbles: true, cancelable: true }));
            setTimeout(send, 16);
          };
          send();
        """)
        assert mid["x"] < -40 and mid["ghost"] == "Work" and mid["shown"], mid
        shot("swipe-part-way")
        # Let go short of a third of the sidebar, slowly: it springs back.
        m.wait("return !document.getElementById('tabbrowser-tabs').hasAttribute('arcla-swiping')", timeout=8,
               what="sprang back")
        m.js("Arcla.SWIPE_END_MS = arguments[0]", end_ms)
        assert m.js(space) != "Work"
        m.js_async(SWIPE, 160, 10)  # fingers left, past a third of the sidebar
        m.wait(space + " == 'Work'", what="swipe to the next space")
        shot("swiped-to-work")
        m.js_async(SWIPE, 160, 10)  # no space after the last one: it only gives a little
        assert m.js(space) == "Work"
        m.js_async(SWIPE, -160, 10)  # fingers right: back to the first space
        m.wait(space + " != 'Work'", what="swipe to the previous space")
        # Up and down still scroll the list: a vertical wheel is not taken.
        taken = m.js("""
          const e = new WheelEvent("wheel", { deltaY: 40, deltaMode: 0, bubbles: true, cancelable: true });
          document.getElementById("sidebar-container").dispatchEvent(e);
          return e.defaultPrevented;
        """)
        assert not taken

        step("6. Leaving a tab that plays a video opens it in picture-in-picture")
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", f"{base}/Video")
        m.wait("return gBrowser.selectedTab.label == 'Video playing'", what="video playing")
        m.js(select, "Alpha")
        m.wait("return [...Services.wm.getEnumerator('Toolkit:PictureInPicture')].length == 1", timeout=10,
               what="picture-in-picture window")
        shot("picture-in-picture")
        m.js(select, "Video playing")
        m.wait("return [...Services.wm.getEnumerator('Toolkit:PictureInPicture')].length == 0", timeout=10,
               what="picture-in-picture closes on return")
    finally:
        close(proc, m)
        shutil.rmtree(profile, ignore_errors=True)
        server.shutdown()

    print(f"touches test passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
