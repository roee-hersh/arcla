"""Picture-in-picture by itself in the Chromium build (README, "Picture-in-picture by itself").

    python3 pip.py out/Arcla/Arcla.app/Contents/MacOS/Arcla --out DIR

As in Arc, a video playing with sound in a tab goes to a picture-in-picture window of its own when you
go to another tab or space, and back when you return; the site does not have to ask for it.

The pages come from a server on this computer over HTTPS (Chromium does this only for https:// pages),
with a certificate this script makes for 127.0.0.1 and --ignore-certificate-errors. The video is made
in the browser by this script's page: a canvas and a tone recorded with MediaRecorder, sent back to
the server and played from there as a site's video would be. The tone is at 1/1000 of full volume,
loud enough for Chromium to count the tab as heard, too quiet to hear. Nothing is fetched from the
internet.

It checks: no picture-in-picture while the tab is on screen; going to another tab opens it; coming
back closes it; the mini player does not show a video that is in picture-in-picture; going to another
space opens it too; and a paused video stays in its tab.
"""
import argparse
import http.server
import json
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402


def step(text):
    print(f"step {text}", flush=True)


CLIP = {}

# Records 6 s of a moving canvas and a quiet tone, and sends the WebM back to the server.
MAKE_PAGE = """<!doctype html><title>Making the video</title>
<canvas id=c width=640 height=360></canvas>
<script>
(async () => {
  const c = document.getElementById('c'), g = c.getContext('2d');
  let n = 0;
  const draw = () => { g.fillStyle = `hsl(${n++ % 360} 60% 50%)`; g.fillRect(0, 0, 640, 360);
                       g.fillStyle = '#fff'; g.font = '48px sans-serif'; g.fillText('Arcla ' + n, 40, 200); };
  const timer = setInterval(draw, 33);
  const audio = new AudioContext();
  const osc = audio.createOscillator(), gain = audio.createGain(), dest = audio.createMediaStreamDestination();
  gain.gain.value = 0.3;
  osc.connect(gain).connect(dest); osc.start();
  const stream = new MediaStream([...c.captureStream(30).getVideoTracks(), ...dest.stream.getAudioTracks()]);
  const rec = new MediaRecorder(stream, {mimeType: 'video/webm;codecs=vp8,opus'});
  const parts = [];
  rec.ondataavailable = e => parts.push(e.data);
  rec.onstop = async () => {
    clearInterval(timer);
    await fetch('/clip', {method: 'POST', body: new Blob(parts, {type: 'video/webm'})});
    document.title = 'made';
  };
  rec.start(); setTimeout(() => rec.stop(), 6000);
})();
</script>"""

# The video plays with its sound at 1/1000 of the recorded volume (about -70 dB of full scale).
VIDEO_PAGE = """<!doctype html><title>{title}</title>
<h1>{title}</h1>
<video id=v src=/clip.webm width=640 height=360 loop autoplay playsinline></video>
<script>
const v = document.getElementById('v');
v.volume = 0.0033;
v.addEventListener('enterpictureinpicture', () => document.body.dataset.pip = 'in');
v.addEventListener('leavepictureinpicture', () => document.body.dataset.pip = 'out');
</script>"""


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/make":
            return self.answer(MAKE_PAGE.encode(), "text/html; charset=utf-8")
        if path == "/clip.webm" and "clip" in CLIP:
            return self.answer(CLIP["clip"], "video/webm")
        if path in ("/video", "/video2"):
            title = "Video page" if path == "/video" else "Paused video"
            return self.answer(VIDEO_PAGE.format(title=title).encode(), "text/html; charset=utf-8")
        if path == "/other":
            return self.answer(b"<!doctype html><title>Other page</title><h1>Other page</h1>", "text/html; charset=utf-8")
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        if self.path == "/clip":
            CLIP["clip"] = self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(204)
        self.end_headers()

    def answer(self, body, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def https_server(folder):
    key, cert = os.path.join(folder, "key.pem"), os.path.join(folder, "cert.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert,
                    "-days", "1", "-subj", "/CN=127.0.0.1"], check=True, capture_output=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def tab_row(title):
    return ("[...document.querySelectorAll('.row.tab')].find(e => "
            f"e.querySelector('.title').textContent.startsWith({json.dumps(title)}))")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    folder = tempfile.mkdtemp(prefix="arcla-pip-")
    server = https_server(folder)
    base = f"https://127.0.0.1:{server.server_address[1]}"

    proc, browser, profile = cdp.launch(
        args.binary, args=[base + "/make", "--autoplay-policy=no-user-gesture-required",
                           "--ignore-certificate-errors"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        make = browser.page(base + "/make")
        make.wait("document.title == 'made'", what="the video made", timeout=30)
        assert len(CLIP.get("clip", b"")) > 10000, len(CLIP.get("clip", b""))

        def selected():
            return sidebar.js("document.querySelector('.row.tab[selected] .title')?.textContent ?? ''")

        def select(title):
            sidebar.wait(f"!!{tab_row(title)}", what=f"the row {title}")
            sidebar.js(f"{tab_row(title)}.click()")
            end = time.time() + 10
            while not selected().startswith(title):
                assert time.time() < end, f"{title} not selected: {selected()}"
                time.sleep(0.2)

        def pip(page):
            return page.js("document.pictureInPictureElement?.id ?? ''")

        def player_shown():
            return sidebar.js("(() => { const p = document.getElementById('arcla-miniplayer');"
                              " return !p.hidden && p.getBoundingClientRect().height > 0; })()")

        step("1. A video playing with sound on screen stays in its page")
        browser.new_tab(base + "/other")
        browser.new_tab(base + "/video")
        video = browser.page(base + "/video")
        video.wait("!document.querySelector('#v').paused && document.querySelector('#v').currentTime > 1",
                   what="the video playing")
        time.sleep(2)  # long enough for Chromium to count the tab as heard
        assert pip(video) == "", "no picture-in-picture while the tab is on screen"

        step("2. Going to another tab moves the video to picture-in-picture")
        select("Other page")
        video.wait("document.pictureInPictureElement?.id == 'v'", what="the video in picture-in-picture", timeout=10)
        assert not video.js("document.querySelector('#v').paused"), "it keeps playing"
        time.sleep(1)
        assert not player_shown(), "the mini player does not show a video in picture-in-picture"
        browser.screenshot(os.path.join(args.out, "pip.png"))

        step("3. Coming back to the tab brings the video back into the page")
        select("Video page")
        video.wait("document.pictureInPictureElement == null", what="picture-in-picture closed")
        assert video.js("document.body.dataset.pip") == "out"

        step("4. Going to another space moves it to picture-in-picture too")
        sidebar.js("document.querySelector('#arcla-add-space').click()")
        sidebar.wait("document.querySelector('#arcla-add-menu').matches(':popover-open')", what="the + menu")
        sidebar.js("document.querySelector('#arcla-add-menu [data-item=space]').click()")
        sidebar.wait("document.querySelector('#arcla-space-name').textContent == 'Space 2'", what="Space 2")
        sidebar.js("document.querySelector('#arcla-editor')?.hidePopover()")
        video.wait("document.pictureInPictureElement?.id == 'v'", what="picture-in-picture from another space",
                   timeout=10)
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        sidebar.wait("document.querySelector('#arcla-space-name').textContent == 'Personal'", what="Personal")
        select("Video page")
        video.wait("document.pictureInPictureElement == null", what="picture-in-picture closed again")

        step("5. A paused video stays in its tab")
        browser.new_tab(base + "/video2")
        paused = browser.page(base + "/video2")
        paused.wait("!document.querySelector('#v').paused && document.querySelector('#v').currentTime > 1",
                    what="the second video playing")
        video.send("Page.close")
        paused.js("document.querySelector('#v').pause()")
        time.sleep(1)
        select("Other page")
        time.sleep(4)
        assert pip(paused) == "", "a paused video does not go to picture-in-picture"

        print(f"picture-in-picture test passed; screenshot in {args.out}")
    finally:
        cdp.quit(proc, browser, profile)
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
