"""Capture in the Chromium build (README, "Capture").

    python3 capture.py out/Arcla/Arcla.app/Contents/MacOS/Arcla --out DIR

As in Arc, Cmd+Shift+2 (Ctrl+Shift+2 elsewhere) or Capture in the command bar dims the page on screen
with a cross for a pointer; a drag over it, or a click on a part of it, copies that part of the page to
the clipboard as a picture and says "Screenshot Copied to Clipboard". Esc, or another tab, ends it.

The clipboard is a test one, a file (--arcla-test-clipboard): the picture is written there as a PNG,
which this script reads. The mouse and keys are the test's own (CDP), not the real ones. No real sites:
the page comes from a server on this computer (127.0.0.1).

It checks: the marks are in the page while choosing; a drag copies that part, at the screen's own pixels,
of the page as drawn (red, without Arcla's marks), and the toast says so; a click copies the part under it
and the page never sees the click; the browser's keys still work while it is on; a release the page never
heard drops the drag; Esc copies nothing; Capture is in the command bar; another tab ends it; and a key a
person gave another shortcut before Capture came stays theirs.
"""
import argparse
import http.server
import json
import os
import struct
import sys
import tempfile
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402

CTRL, SHIFT = 2, 8

PAGE = b"""<!doctype html><title>Paint</title>
<style>
  html, body { margin: 0; height: 100%; background: rgb(20, 40, 200); }
  #red { position: absolute; left: 100px; top: 80px; width: 240px; height: 160px; background: rgb(220, 30, 30); }
  #go { position: absolute; left: 420px; top: 300px; width: 120px; height: 40px; border: 0;
        background: rgb(30, 180, 60); }
</style>
<div id=red></div>
<button id=go onclick="document.title = 'clicked'"></button>
"""


def step(text):
    print(f"step {text}", flush=True)


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


def read_png(path):
    """(width, height, pixel) of an 8-bit RGB or RGBA PNG, pixel(x, y) = (r, g, b)."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    at, idat, width, height, kind = 8, b"", 0, 0, 0
    while at < len(data):
        size, name = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        if name == b"IHDR":
            width, height, depth, kind = struct.unpack(">IIBB", body[:10])
            assert depth == 8 and kind in (2, 6), (depth, kind)
        elif name == b"IDAT":
            idat += body
        at += 12 + size
    channels = 4 if kind == 6 else 3
    raw = zlib.decompress(idat)
    stride = width * channels
    rows, previous = [], bytearray(stride)
    for y in range(height):
        kind_of_filter = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            left = line[i - channels] if i >= channels else 0
            up = previous[i]
            corner = previous[i - channels] if i >= channels else 0
            if kind_of_filter == 1:
                line[i] = (line[i] + left) & 255
            elif kind_of_filter == 2:
                line[i] = (line[i] + up) & 255
            elif kind_of_filter == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif kind_of_filter == 4:
                p = left + up - corner
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
                line[i] = (line[i] + (left if pa <= pb and pa <= pc else up if pb <= pc else corner)) & 255
        rows.append(line)
        previous = line

    def pixel(x, y):
        return tuple(rows[y][x * channels:x * channels + 3])

    return width, height, pixel


def near(colour, want):
    """The same colour as drawn: the picture is in the display's colours (a Mac's is not sRGB, so green
    30, 180, 60 comes out as 85, 177, 77), so it is the strongest channel that is checked, far ahead of the
    others and as bright as the page's; a part still dimmed by Arcla's marks would be a third darker."""
    strongest = max(range(3), key=lambda i: want[i])
    others = [colour[i] for i in range(3) if i != strongest]
    return (max(range(3), key=lambda i: colour[i]) == strongest and colour[strongest] >= want[strongest] - 25
            and all(colour[strongest] - c >= 80 for c in others))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    clip = os.path.join(tempfile.mkdtemp(prefix="arcla-capture-"), "clipboard")

    proc, browser, profile = cdp.launch(args.binary, args=[f"{site}/paint", f"--arcla-test-clipboard={clip}"])
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        page = browser.page(f"{site}/paint")
        page.wait("document.readyState == 'complete'", what="the page")
        ratio = page.js("devicePixelRatio")

        # Arcla's marks: a box over the page, in a closed shadow root at the end of <html>.
        marks = ("[...document.documentElement.children].some(e => e.localName == 'div' && "
                 "e.style.zIndex == '2147483647')")

        def press(name, code, vk, mods):
            if not page.js("document.hasFocus()"):
                page.send("Page.bringToFront")
            page.wait("document.visibilityState == 'visible' && document.hasFocus()", what="the page focused")
            for kind in ("rawKeyDown", "keyUp"):
                page.key_event(type=kind, key=name, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk,
                               modifiers=mods)

        def capture():
            press("2", "Digit2", 0x32, CTRL | SHIFT)
            page.wait(marks, what="the page marked for Capture")

        def mouse(kind, x, y, buttons=0):
            page.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left" if kind != "mouseMoved" or
                      buttons else "none", buttons=buttons, clickCount=1 if kind != "mouseMoved" else 0)

        def taken(what):
            end = time.time() + cdp.TIMEOUT
            while time.time() < end:
                if os.path.exists(clip) and os.path.getsize(clip) > 0:
                    time.sleep(0.3)  # (written all at once, but read it whole)
                    return read_png(clip)
                time.sleep(0.1)
            raise AssertionError(f"timed out waiting for: {what}")

        def toast_shown():
            """The toast's dark pill, looked for near the page's top corner at the window's end."""
            width, height, pixel = browser.pixels()
            for y in range(30, 110, 4):
                for x in range(width - 260, width - 20, 4):
                    if pixel(x, y) == (0x2A, 0x27, 0x30):
                        return (x, y)
            return None

        step("1. Cmd+Shift+2 marks the page: dimmed, a cross for a pointer, Arc's tip by it")
        capture()
        mouse("mouseMoved", 60, 400)
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "capture-start.png"))

        step("2. A drag copies that part of the page, at the screen's pixels, as drawn; the toast says so")
        assert not os.path.exists(clip)
        mouse("mousePressed", 120, 100, 1)
        for i in range(1, 9):
            mouse("mouseMoved", 120 + i * 20, 100 + i * 12.5, 1)
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "capture-drag.png"))
        mouse("mouseReleased", 280, 200)
        width, height, pixel = taken("the part dragged over, copied")
        want = (round(160 * ratio), round(100 * ratio))
        assert abs(width - want[0]) <= 2 and abs(height - want[1]) <= 2, ((width, height), want)
        for x, y in ((0, 0), (width - 1, 0), (width // 2, height // 2), (0, height - 1), (width - 1, height - 1)):
            assert near(pixel(x, y), (220, 30, 30)), ((x, y), pixel(x, y))
        page.wait(f"!{marks}", what="the marks gone")
        end = time.time() + 5
        while not toast_shown():
            assert time.time() < end, "the toast"
            time.sleep(0.1)
        browser.screenshot(os.path.join(args.out, "capture-copied.png"))

        step("3. A click copies the part under it, and the page never sees the click")
        os.remove(clip)
        capture()
        mouse("mouseMoved", 470, 320)
        mouse("mousePressed", 470, 320, 1)
        mouse("mouseReleased", 470, 320)
        width, height, pixel = taken("the button copied")
        want = (round(120 * ratio), round(40 * ratio))
        assert abs(width - want[0]) <= 2 and abs(height - want[1]) <= 2, ((width, height), want)
        assert near(pixel(width // 2, height // 2), (30, 180, 60)), pixel(width // 2, height // 2)
        page.wait(f"!{marks}", what="the marks gone")
        time.sleep(0.5)
        assert page.js("document.title") == "Paint", page.js("document.title")

        step("4. While it is on the browser's keys still work, a release the page never heard drops the drag,"
             " and Esc ends it, copying nothing")
        os.remove(clip)
        capture()
        bar = browser.page("chrome://arcla/command.html")
        press("l", "KeyL", 0x4C, CTRL)
        bar.wait("document.visibilityState == 'visible'", what="Cmd+L's bar over the page")
        for kind in ("rawKeyDown", "keyUp"):
            bar.key_event(type=kind, key="Escape", code="Escape", windowsVirtualKeyCode=27, nativeVirtualKeyCode=27)
        bar.wait("document.visibilityState == 'hidden'", what="the bar closed")
        assert page.js(marks), "Capture still on"
        # Pressed, then moved with no button held (let go off the page): no drag, and a release copies nothing.
        mouse("mousePressed", 120, 100, 1)
        mouse("mouseMoved", 200, 160, 0)
        mouse("mouseMoved", 260, 200, 0)
        mouse("mouseReleased", 260, 200)
        time.sleep(1)
        assert not os.path.exists(clip) and page.js(marks), "nothing taken"
        press("Escape", "Escape", 0x1B, 0)
        page.wait(f"!{marks}", what="the marks gone")
        time.sleep(1)
        assert not os.path.exists(clip)
        mouse("mousePressed", 470, 320, 1)
        mouse("mouseReleased", 470, 320)
        page.wait("document.title == 'clicked'", what="the page's own clicks back")
        page.js("document.title = 'Paint'")

        step("5. Capture is in the command bar; another tab ends it")
        sidebar.click("#pill")
        bar.wait("document.visibilityState == 'visible'", what="the bar shown")
        bar.wait("document.querySelector('#input').value.startsWith('http')", what="the address in the bar")
        bar.js("(() => { const i = document.querySelector('#input'); i.value = 'captu';"
               " i.dispatchEvent(new Event('input')); })()")
        bar.wait("(() => { const r = document.querySelector('.result'); return r && r.dataset.kind == 'action'"
                 " && r.querySelector('.title').textContent == 'Capture'; })()", what="Capture first")
        for kind in ("rawKeyDown", "keyUp"):
            bar.key_event(type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        page.wait(marks, what="the page marked for Capture")
        other = cdp.Page(browser.new_tab(f"{site}/other"))
        other.wait("document.visibilityState == 'visible'", what="the other tab on screen")
        page.wait(f"!{marks}", what="Capture ended by another tab")
        assert not os.path.exists(clip)

        step("5b. Closing a tab while Capture is on in it closes it, and the browser goes on")
        other.wait("document.readyState == 'complete' && document.hasFocus()", what="the other tab focused")
        for kind in ("rawKeyDown", "keyUp"):
            other.key_event(type=kind, key="2", code="Digit2", windowsVirtualKeyCode=0x32, nativeVirtualKeyCode=0x32,
                            modifiers=CTRL | SHIFT)
        other.wait(marks, what="the other tab marked for Capture")
        # (The tab goes on the press, and its connection with it: no release is sent.)
        try:
            other.key_event(type="rawKeyDown", key="w", code="KeyW", windowsVirtualKeyCode=0x57,
                            nativeVirtualKeyCode=0x57, modifiers=CTRL)
        except ConnectionError:
            pass
        end = time.time() + cdp.TIMEOUT
        while any(t.get("url", "").endswith("/other") for t in browser.targets()):
            assert time.time() < end, "the tab closed"
            time.sleep(0.1)
        time.sleep(0.5)
        assert sidebar.js("1 + 1") == 2, "the browser goes on"

    finally:
        cdp.quit(proc, browser, profile)

    step("6. A key someone gave another shortcut before Capture came keeps doing that")
    profile = tempfile.mkdtemp(prefix="arcla-cr-")
    os.makedirs(os.path.join(profile, "Default"))
    with open(os.path.join(profile, "Default", "Preferences"), "w", encoding="utf-8") as f:
        json.dump({"arcla": {"shortcuts": {"pin": {"modifiers": "accel,shift", "key": "2"}}}}, f)
    proc, browser, profile = cdp.launch(args.binary, args=[f"{site}/paint"], profile=profile)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        page = browser.page(f"{site}/paint")
        page.wait("document.readyState == 'complete'", what="the page")
        page.send("Page.bringToFront")
        page.wait("document.visibilityState == 'visible' && document.hasFocus()", what="the page focused")
        for kind in ("rawKeyDown", "keyUp"):
            page.key_event(type=kind, key="2", code="Digit2", windowsVirtualKeyCode=0x32, nativeVirtualKeyCode=0x32,
                           modifiers=CTRL | SHIFT)
        sidebar.wait("!!document.querySelector('#rows .row.tab[pinned]')", what="the tab pinned by its own key")
        time.sleep(0.5)
        assert not page.js("[...document.documentElement.children].some(e => e.localName == 'div' && "
                           "e.style.zIndex == '2147483647')"), "no Capture"
        print("capture test passed; screenshots in", args.out, flush=True)
    finally:
        cdp.quit(proc, browser, profile)
        server.shutdown()


if __name__ == "__main__":
    main()
