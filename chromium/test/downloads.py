"""The Downloads in the sidebar, in the Chromium build (README, "Downloads").

    python3 downloads.py out/Arcla/Arcla.app/Contents/MacOS/Arcla --out DIR

As in Arc, a button in the sidebar's bottom row, there once there is a download, opens the list of
downloads in the place of the space's name and rows; a ring round the button fills while files come in.
The list is newest first, with "Filter Downloads"; a row has the file's icon, its name, and a line under
it: its speed while it comes in, "Failed to Download", or the kind of file and the site it came from. A
click on one coming in opens it when it is done (again: no longer); a finished one can be dragged out of
the window as the file.

Files go to a folder of this test's own (the profile's download folder is set before the start), never
to ~/Downloads; the script checks where each one landed before anything else. No real sites: the files
come from a server on this computer (127.0.0.1). A finished file is never opened and Finder is never
shown (both would act on this computer outside the browser), and the drag out is the browser's test one
(--arcla-test-drag: it writes the file's path instead of starting the system's drag, which would follow
the real mouse).

It checks: no button before a download; a download's row and its line; the ring and the speed while a
file comes in, and its bar; a click on one coming in, twice, on a row that stays the same element; a failed
one; the filter; the drag out of a finished one and none of a failed one; a file removed from its folder;
the Archive and the Downloads take turns; "View Downloads" in the command bar shows a hidden sidebar; and
the list after a restart.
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402

PAGE = b"<!doctype html><title>Files</title><p>Files"
NOTES = b"PK\x05\x06" + b"\x00" * 18  # an empty zip archive
FILM_SIZE = 400_000
# The film waits here, after its first part, until the test lets it go on.
film_go = threading.Event()


def step(text):
    print(f"step {text}", flush=True)


class Files(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def head(self, kind, size, name=None):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()

    def do_GET(self):
        if self.path == "/notes.zip":
            self.head("application/zip", len(NOTES), "notes.zip")
            self.wfile.write(NOTES)
        elif self.path == "/film.mp4":
            self.head("application/octet-stream", FILM_SIZE, "film.mp4")
            self.wfile.write(b"\x00" * 50_000)
            self.wfile.flush()
            film_go.wait(60)
            self.wfile.write(b"\x00" * (FILM_SIZE - 50_000))
        elif self.path == "/broken.pdf":
            # Half of it, then the line goes: it fails (no validators, so it cannot resume).
            self.head("application/pdf", 100_000, "broken.pdf")
            self.wfile.write(b"%PDF" + b"\x00" * 1000)
            self.wfile.flush()
            self.close_connection = True
            self.connection.shutdown(2)
        else:
            self.head("text/html", len(PAGE))
            self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


ROWS = "[...document.querySelectorAll('#arcla-downloads-list .row')]"


def rows(sidebar):
    return sidebar.js(f"{ROWS}.map(r => ({{id: +r.dataset.id, state: r.dataset.state, "
                      "name: r.querySelector('.label').textContent, sub: r.querySelector('.sub').textContent, "
                      "draggable: r.draggable, bar: !!r.querySelector('.bar:not([hidden])'), "
                      "show: !!r.querySelector('.show:not([hidden])'), "
                      "icon: r.querySelector('.icon').src}))")


def row(sidebar, name):
    return next((r for r in rows(sidebar) if r["name"] == name), None)


def wait_row(sidebar, name, state, what):
    sidebar.wait(f"{ROWS}.some(r => r.querySelector('.label').textContent == {json.dumps(name)} && "
                 f"r.dataset.state == {json.dumps(state)})", what=what, timeout=30)
    return row(sidebar, name)


def download(page, site, path):
    # Browser-initiated (as typed in the address bar), so the page's limit on downloads it starts does
    # not come in.
    page.send("Page.navigate", url=f"{site}{path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    work = tempfile.mkdtemp(prefix="arcla-downloads-")
    folder = os.path.realpath(os.path.join(work, "files"))
    os.makedirs(folder)
    drag = os.path.join(work, "drag")

    profile = tempfile.mkdtemp(prefix="arcla-cr-")
    os.makedirs(os.path.join(profile, "Default"))
    with open(os.path.join(profile, "Default", "Preferences"), "w", encoding="utf-8") as f:
        json.dump({"download": {"default_directory": folder, "prompt_for_download": False,
                                "directory_upgrade": True},
                   "savefile": {"default_directory": folder}}, f)

    proc, browser, profile = cdp.launch(args.binary, args=[f"{site}/", f"--arcla-test-drag={drag}"],
                                        profile=profile)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        page = browser.page(f"{site}/")
        page.wait("document.readyState == 'complete'", what="the page")

        step("1. No button before a download")
        time.sleep(0.5)
        assert sidebar.js("document.querySelector('#arcla-downloads-btn').hidden"), "no Downloads button yet"

        step("2. A download: the button, its row, and the file in the test's folder")
        download(page, site, "/notes.zip")
        sidebar.wait("!document.querySelector('#arcla-downloads-btn').hidden", what="the Downloads button")
        sidebar.click("#arcla-downloads-btn")
        sidebar.wait("document.querySelector('#sidebar').hasAttribute('arcla-downloads') && "
                     "!document.querySelector('#arcla-downloads').hidden", what="the Downloads open")
        assert sidebar.js("getComputedStyle(document.querySelector('#rows')).display") == "none", "rows hidden"
        assert sidebar.js("document.activeElement.id") == "arcla-downloads-search", "the filter has the focus"
        assert sidebar.js("document.querySelector('#arcla-downloads-search').placeholder") == "Filter Downloads"
        notes = wait_row(sidebar, "notes.zip", "complete", "notes.zip done")
        path = os.path.join(folder, "notes.zip")
        assert os.path.exists(path), f"the file is in the test's folder: {os.listdir(folder)}"
        with open(path, "rb") as f:
            assert f.read() == NOTES, "all of it"
        assert notes["sub"] == "Zip Archive from 127.0.0.1", notes
        assert notes["draggable"] and notes["show"] and not notes["bar"], notes
        assert notes["icon"].startswith("chrome://fileicon/?path=") and "notes.zip" in notes["icon"], notes
        sidebar.wait(f"{ROWS}[0].querySelector('.icon').naturalWidth > 0", what="the file's icon")
        browser.screenshot(os.path.join(args.out, "downloads-1-list.png"))

        step("3. A file coming in: the ring, its speed and bar; a click, twice")
        download(page, site, "/film.mp4")
        film = wait_row(sidebar, "film.mp4", "in_progress", "film.mp4 coming in")
        assert film["name"] == rows(sidebar)[0]["name"], "newest first"
        assert not film["draggable"] and not film["show"], film
        sidebar.wait("document.querySelector('#arcla-downloads-btn').hasAttribute('busy')", what="the ring")
        # (Its first part is in: the ring is filled that far, and no further.)
        ring = "+document.querySelector('#arcla-downloads-btn').style.getPropertyValue('--arcla-progress')"
        sidebar.wait(f"{ring} > 0", what="the ring filling")
        progress = sidebar.js(ring)
        assert 0 < progress < 1, progress
        sidebar.wait(f"!!{ROWS}[0].querySelector('.bar:not([hidden])')", what="a bar under it")
        film = row(sidebar, "film.mp4")
        assert film["sub"].endswith("/s") or film["sub"] == "Starting\u2026", film
        browser.screenshot(os.path.join(args.out, "downloads-2-coming.png"))
        # The row stays the same element as it is brought up to date (a press on it is not lost).
        sidebar.js(f"{ROWS}.find(r => r.dataset.id == '{film['id']}').arclaMark = 1")
        sidebar.click(f"#arcla-downloads-list .row[data-id='{film['id']}']")
        sidebar.wait(f"{ROWS}.find(r => r.dataset.id == '{film['id']}').querySelector('.sub').textContent == "
                     "'Opens when done'", what="Opens when done")
        assert sidebar.js(f"{ROWS}.find(r => r.dataset.id == '{film['id']}').arclaMark") == 1, "the same row"
        # Again: it no longer opens (nothing is opened on this computer by the test).
        sidebar.click(f"#arcla-downloads-list .row[data-id='{film['id']}']")
        sidebar.wait(f"{ROWS}.find(r => r.dataset.id == '{film['id']}').querySelector('.sub').textContent != "
                     "'Opens when done'", what="no longer Opens when done")
        film_go.set()
        film = wait_row(sidebar, "film.mp4", "complete", "film.mp4 done")
        assert film["sub"] == "Movie from 127.0.0.1", film
        assert os.path.getsize(os.path.join(folder, "film.mp4")) == FILM_SIZE
        sidebar.wait("!document.querySelector('#arcla-downloads-btn').hasAttribute('busy')", what="no ring")

        step("4. A failed one")
        download(page, site, "/broken.pdf")
        broken = wait_row(sidebar, "broken.pdf", "failed", "broken.pdf failed")
        assert broken["sub"] == "Failed to Download", broken
        assert not broken["draggable"] and not broken["show"], broken

        step("5. The filter")
        sidebar.js("(() => { const s = document.querySelector('#arcla-downloads-search'); s.value = 'NOTES'; "
                   "s.dispatchEvent(new Event('input')); })()")
        assert [r["name"] for r in rows(sidebar)] == ["notes.zip"], rows(sidebar)
        sidebar.js("(() => { const s = document.querySelector('#arcla-downloads-search'); s.value = '127.0 film'; "
                   "s.dispatchEvent(new Event('input')); })()")
        assert [r["name"] for r in rows(sidebar)] == ["film.mp4"], rows(sidebar)
        sidebar.js("(() => { const s = document.querySelector('#arcla-downloads-search'); s.value = 'zzz'; "
                   "s.dispatchEvent(new Event('input')); })()")
        assert rows(sidebar) == [], rows(sidebar)
        assert sidebar.js("document.querySelector('#arcla-downloads-list .empty').textContent") == \
            "No downloads match"
        sidebar.js("(() => { const s = document.querySelector('#arcla-downloads-search'); s.value = ''; "
                   "s.dispatchEvent(new Event('input')); })()")
        assert [r["name"] for r in rows(sidebar)] == ["broken.pdf", "film.mp4", "notes.zip"], rows(sidebar)

        step("6. A finished one is dragged out as the file; a failed one is not")
        prevented = sidebar.js(f"(() => {{ const e = new DragEvent('dragstart', {{bubbles: true, cancelable: true}}); "
                               f"document.querySelector(\"#arcla-downloads-list .row[data-id='{notes['id']}']\")"
                               ".dispatchEvent(e); return e.defaultPrevented; })()")
        assert prevented, "the page's own drag gives way to the file's"
        end = time.time() + 10
        while not os.path.exists(drag) and time.time() < end:
            time.sleep(0.1)
        with open(drag, encoding="utf-8") as f:
            assert os.path.realpath(f.read()) == path, "the file dragged"
        os.remove(drag)
        # The browser itself refuses one that is not finished, whatever the page asks.
        sidebar.js(f"window.arcla.top.handler.dragDownload({broken['id']})")
        time.sleep(1)
        assert not os.path.exists(drag), "no drag of a failed download"

        step("6b. A file gone from where it was shows so the next time the list opens")
        os.remove(path)
        sidebar.click("#arcla-downloads-btn")
        sidebar.wait("document.querySelector('#arcla-downloads').hidden", what="the Downloads closed")
        sidebar.click("#arcla-downloads-btn")
        sidebar.wait(f"{ROWS}.some(r => r.dataset.id == '{notes['id']}' && r.hasAttribute('gone'))",
                     what="notes.zip gone")
        notes = row(sidebar, "notes.zip")
        assert notes["sub"] == "Deleted" and not notes["draggable"] and not notes["show"], notes

        step("7. The Archive and the Downloads take turns; Esc closes")
        sidebar.click("#arcla-archive-btn")
        sidebar.wait("!document.querySelector('#arcla-archive').hidden", what="the Archive")
        assert sidebar.js("document.querySelector('#arcla-downloads').hidden"), "the Downloads closed"
        sidebar.click("#arcla-downloads-btn")
        sidebar.wait("!document.querySelector('#arcla-downloads').hidden", what="the Downloads")
        assert sidebar.js("document.querySelector('#arcla-archive').hidden"), "the Archive closed"
        sidebar.key_event(type="rawKeyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27,
                          nativeVirtualKeyCode=27)
        sidebar.key_event(type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27,
                          nativeVirtualKeyCode=27)
        sidebar.wait("document.querySelector('#arcla-downloads').hidden", what="Esc closes")
        assert sidebar.js("getComputedStyle(document.querySelector('#rows')).display") != "none", "rows back"

        step("8. View Downloads in the command bar, with the sidebar hidden: it shows")
        page.send("Page.bringToFront")
        page.wait("document.hasFocus()", what="the page focused")
        wide = page.js("innerWidth")
        for kind in ("rawKeyDown", "keyUp"):
            page.key_event(type=kind, key="s", code="KeyS", windowsVirtualKeyCode=83, nativeVirtualKeyCode=83,
                           modifiers=2)
        page.wait(f"innerWidth > {wide}", what="the sidebar hidden")
        for kind in ("rawKeyDown", "keyUp"):
            page.key_event(type=kind, key="l", code="KeyL", windowsVirtualKeyCode=76, nativeVirtualKeyCode=76,
                           modifiers=2)
        bar = browser.page("chrome://arcla/command.html")
        bar.wait("document.visibilityState == 'visible'", what="the bar")
        bar.wait("document.querySelector('#input').value.startsWith('http')", what="the address in the bar")
        bar.js("(() => { const i = document.querySelector('#input'); i.value = 'view downloads'; "
               "i.dispatchEvent(new Event('input')); })()")
        bar.wait("(() => { const r = document.querySelector('.result'); return r?.dataset.kind == 'action' && "
                 "r.querySelector('.title').textContent == 'View Downloads'; })()", what="View Downloads first")
        for kind in ("rawKeyDown", "keyUp"):
            bar.key_event(type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
        sidebar.wait("!document.querySelector('#arcla-downloads').hidden", what="the Downloads from the bar")
        page.wait(f"innerWidth == {wide}", what="the sidebar shown")

        step("8b. A second window, opened once the downloads have been read, has the list too")
        # (Its list starts on a download manager that is already up: that once crashed the browser.)
        before = {t["id"] for t in browser.targets()}
        sidebar.send("Target.createTarget", url="about:blank", newWindow=True)
        end = time.time() + 20
        while True:
            other = [t for t in browser.targets() if t["id"] not in before and t["url"] == "chrome://arcla/"
                     and "webSocketDebuggerUrl" in t]
            if other:
                break
            assert proc.poll() is None, "the browser quit when the second window opened"
            assert time.time() < end, "no sidebar in the second window"
            time.sleep(0.2)
        second = cdp.Page(other[0])
        second.wait("document.documentElement.hasAttribute('arcla-ready')", what="the second window's sidebar")
        second.wait("!document.querySelector('#arcla-downloads-btn').hidden", what="the button in the second window")
        second.click("#arcla-downloads-btn")
        second.wait(f"{ROWS}.length == 3", what="the three downloads in the second window")
    finally:
        film_go.set()
        cdp.quit(proc, browser, profile, keep_profile=True)

    step("9. The list after a restart")
    proc, browser, profile = cdp.launch(args.binary, args=[f"{site}/"], profile=profile)
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar")
        sidebar.wait("!document.querySelector('#arcla-downloads-btn').hidden", what="the button after a restart")
        sidebar.click("#arcla-downloads-btn")
        sidebar.wait(f"{ROWS}.length == 3", what="the three downloads")
        names = [(r["name"], r["state"]) for r in rows(sidebar)]
        assert ("notes.zip", "complete") in names and ("film.mp4", "complete") in names, names
    finally:
        cdp.quit(proc, browser, profile)
        shutil.rmtree(work, ignore_errors=True)
    print("downloads: all steps passed")


if __name__ == "__main__":
    main()
