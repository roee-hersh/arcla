"""Loading and sound on the Chromium build's rows, where the Firefox build 0.1.6 has them.

    py -3 marks.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

While a page loads its row has a spinner in the icon's place. A tab playing sound has a speaker 20 wide
right after its icon (the title 2 further on: x 42 and 64, as Firefox draws it); a click on it mutes the
tab, and the speaker is struck through, and a click again unmutes it. The click does not change tabs.

Pages come from a server on this PC (one answers after a few seconds; one plays a tone the script makes).
Nothing is fetched from the internet.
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

import cdp

SONG = b"""<!doctype html><title>Song page</title><h1>Song page</h1>
<audio src=/tone.wav loop autoplay></audio>"""


def tone(seconds, rate=8000, pitch=440):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes(int(128 + 50 * math.sin(2 * math.pi * pitch * i / rate)) for i in range(seconds * rate)))
    return buf.getvalue()


TONE = tone(5)


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/slow":
            time.sleep(4)
            return self.answer(b"<!doctype html><title>Slow page</title><h1>Slow page</h1>", "text/html")
        if self.path == "/song":
            return self.answer(SONG, "text/html")
        if self.path == "/tone.wav":
            return self.answer(TONE, "audio/wav")
        if self.path == "/plain":
            return self.answer(b"<!doctype html><title>Plain page</title><h1>Plain page</h1>", "text/html")
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def answer(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def step(text):
    print(f"step {text}", flush=True)


def row(title):
    return ("[...document.querySelectorAll('.row.tab')].find(e => "
            f"e.querySelector('.title').textContent == '{title}')")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    # Sound may start without a click (nobody clicks while the test runs).
    proc, browser, profile = cdp.launch(args.binary, args=[f"{base}/plain", "--autoplay-policy=no-user-gesture-required"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        sidebar.wait(f"!!{row('Plain page')}", what="the first page's row")
        assert sidebar.js(f"{row('Plain page')}.querySelector('.spinner').hidden") is True

        step("1. A page loading: a spinner where the icon is, and no icon; gone when it has loaded")
        browser.new_tab(f"{base}/slow")
        sidebar.wait("[...document.querySelectorAll('.row.tab')].some(e => !e.querySelector('.spinner').hidden)",
                     what="a row with a spinner")
        loading = sidebar.js("""(() => {
          const e = [...document.querySelectorAll('.row.tab')].find(e => !e.querySelector('.spinner').hidden);
          const r = x => { const b = x.getBoundingClientRect(); return [b.x, b.y - e.getBoundingClientRect().y, b.width, b.height]; };
          // Measured standing still (it turns, and a turned box is wider).
          const spinner = e.querySelector('.spinner');
          spinner.style.animation = 'none';
          const box = r(spinner);
          spinner.style.animation = '';
          return {spinner: box,
                  icons: [...e.querySelectorAll('img.icon, span.icon:not(.spinner)')].map(x => x.hidden),
                  title: r(e.querySelector('.title'))[0]};
        })()""")
        assert loading["spinner"] == [19, (cdp.ROW - 14) / 2, 14, 14], loading
        assert loading["icons"] == [True, True], loading
        assert loading["title"] == 42, loading
        sidebar.wait(f"{row('Slow page')}?.querySelector('.spinner').hidden === true", what="the spinner gone")
        assert sidebar.js(f"{row('Slow page')}.hasAttribute('busy')") is False

        step("2. A tab playing sound: a speaker at x 42, 20 wide; the title at 64")
        browser.new_tab(f"{base}/song")
        sidebar.wait(f"{row('Song page')}?.querySelector('.sound').hidden === false", what="the speaker")
        geometry = sidebar.js(f"""(() => {{
          const e = {row('Song page')}, b = x => x.getBoundingClientRect();
          return [b(e.querySelector('.sound')).x, b(e.querySelector('.sound')).y - b(e).y,
                  b(e.querySelector('.sound')).width, b(e.querySelector('.sound')).height,
                  b(e.querySelector('.title')).x];
        }})()""")
        assert geometry == [42, (cdp.ROW - 20) / 2, 20, 20, 64], geometry
        assert sidebar.js(f"{row('Song page')}.querySelector('.sound').title") == "Mute tab"
        assert sidebar.js(f"{row('Plain page')}.querySelector('.sound').hidden") is True
        browser.screenshot(os.path.join(args.out, "marks-window.png"))

        step("3. A click on the speaker mutes the tab, without going to it; again, unmutes it")
        show = "document.querySelector('.row.tab[selected] .title')?.textContent"
        sidebar.js(f"{row('Plain page')}.click()")
        sidebar.wait(f"{show} == 'Plain page'", what="Plain page on screen")
        sidebar.click(".row.tab .sound:not([hidden])")
        sidebar.wait(f"{row('Song page')}.querySelector('.sound').hasAttribute('muted')", what="the tab muted")
        assert sidebar.js(f"{row('Song page')}.querySelector('.sound').title") == "Unmute tab"
        assert sidebar.js(show) == "Plain page", "the click went to the tab"
        browser.screenshot(os.path.join(args.out, "marks-muted.png"))
        sidebar.click(".row.tab .sound:not([hidden])")
        sidebar.wait(f"!{row('Song page')}.querySelector('.sound').hasAttribute('muted')", what="the tab unmuted")
        assert sidebar.js(show) == "Plain page"

        print(f"marks test passed; screenshots in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
