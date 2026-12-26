"""The update card in the Chromium build (docs/updates.md, "What people see"; chromium/README.md, "Updates").

    py -3 update.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

Arcla reads a small feed beside its latest release (update-chromium-win64.xml) shortly after each start and
then about every hour, and shows a card above the bottom row when the feed offers a newer Arcla. Download
opens the release's page; Later hides the card in that window until the next start.

The feed here is served by this script on 127.0.0.1 (--arcla-update-feed), so nothing asks GitHub. The
release page the card opens is mapped to nowhere (--host-resolver-rules), so that tab never reaches GitHub
either: only its address is checked.

It checks: a newer version shows the card ("New Arcla version", "Arcla 9.9.9"), with Chromium's version
only when that changes too; Later hides it; Download opens the release page in a tab; one read per start,
none on the next ticks; the offer is kept, so after a restart the card is back at once even when the feed
cannot be read; a second window has the card too; a private window
neither reads nor shows it; an offer that is not newer, a page that is not one of
Arcla's releases, or a feed that is not one shows nothing.

On a Mac it also checks Arcla updating itself, as Arc does, with a small fake app in a disk image served
beside the feed and a fake installed app in a folder of this script's (--arcla-update-target; the fake
apps' bundle id is a test's, never Arcla's): the image is downloaded and checked in the background, the
card then says the version is ready and offers Relaunch, which puts the new app in place and opens it;
a quit puts it in place without opening it; an image whose SHA-256 does not match the release's list is
refused, and the card offers Download.
Screenshots go to DIR: update-card.png, update-ready.png.
"""
import argparse
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402

PAGE = "https://github.com/roee-hersh/arcla/releases/tag/arcla-{v}"
FEED = {"body": "", "status": 200}
READS = []
# Other files beside the feed, by path: the release's disk image and its SHA-256 list.
FILES = {}


def feed(version, engine, url=None):
    return (f'<?xml version="1.0"?><updates><update type="minor" displayVersion="{version}" '
            f'appVersion="{engine}" buildID="20261213000000" detailsURL="{url or PAGE.format(v=version)}">'
            f'</update></updates>')


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        READS.append((self.path, self.headers.get("Cookie")))
        if self.path in FILES:
            body = FILES[self.path]
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = FEED["body"].encode()
        self.send_response(FEED["status"])
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Set-Cookie", "seen=1")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


LSREGISTER = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/"
              "lsregister")


def fake_app(folder, label, marker):
    """An app with a test's bundle id that, opened, writes `label` to `marker`; signed for this computer."""
    app = os.path.join(folder, "Arcla.app")
    shutil.rmtree(app, ignore_errors=True)
    os.makedirs(os.path.join(app, "Contents", "MacOS"))
    with open(os.path.join(app, "Contents", "Info.plist"), "w") as f:
        f.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>app.arcla.test-update</string>
<key>CFBundleName</key><string>Arcla test {label}</string>
<key>CFBundleExecutable</key><string>Arcla</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.0.1</string>
<key>LSBackgroundOnly</key><true/>
</dict></plist>""")
    exe = os.path.join(app, "Contents", "MacOS", "Arcla")
    with open(exe, "w") as f:
        f.write(f"#!/bin/sh\necho {label} > '{marker}'\n")
    os.chmod(exe, 0o755)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", app], check=True, capture_output=True)
    return app


def label_of(app):
    return subprocess.run(["/usr/bin/plutil", "-extract", "CFBundleName", "raw", "-o", "-",
                           os.path.join(app, "Contents", "Info.plist")], capture_output=True, text=True).stdout.strip()


def step(text):
    print(f"step {text}", flush=True)


CARD = """(() => {
  const c = document.querySelector('#arcla-update');
  const r = c.getBoundingClientRect();
  const bottom = document.querySelector('#arcla-bottom').getBoundingClientRect();
  return {shown: !c.hidden && r.height > 0, title: c.querySelector('.title').textContent,
          detail: c.querySelector('.detail').textContent, go: c.querySelector('.go').textContent,
          left: r.left, right: innerWidth - r.right, gap: bottom.top - r.bottom};
})()"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/update-chromium-win64.xml"
    s = {}

    def start(profile=None, more=()):
        proc, browser, profile = cdp.launch(
            args.binary, args=[f"--arcla-update-feed={url}", "--host-resolver-rules=MAP github.com ~NOTFOUND",
                               *more],
            profile=profile)
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        s.update(proc=proc, browser=browser, profile=profile, sidebar=sidebar)
        return sidebar

    def stop(keep=False):
        if s.get("proc"):
            cdp.quit(s["proc"], s["browser"], s["profile"], keep_profile=keep)
            s["proc"] = None

    def card(page=None):
        return (page or s["sidebar"]).js(CARD)

    def wait(test, what, page=None, timeout=20):
        end = time.time() + timeout
        while True:
            v = card(page)
            if test(v):
                return v
            assert time.time() < end, f"timed out waiting for: {what} (last: {v})"
            time.sleep(0.2)

    def reads():
        return [r for r in READS if r[0].endswith(".xml")]

    try:
        engine = None
        step("1. A newer Arcla in the feed: the card, about a second after the start (a test's feed)")
        FEED.update(body=feed("9.9.9", "0"), status=200)
        sidebar = start()
        engine = sidebar.js("arcla.top.handler.updateState().then(r => r.engine)")
        # The Chromium release it is built on (upstream.conf), not the program's version with Arcla's two digits.
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream.conf")) as f:
            upstream = re.search(r"^CHROMIUM_VERSION=(\S+)", f.read(), re.M).group(1)
        assert engine == upstream, (engine, upstream)
        stop()
        READS.clear()
        FEED.update(body=feed("9.9.9", engine))
        sidebar = start()
        v = wait(lambda v: v["shown"], "the update card")
        assert v["title"] == "New Arcla version" and v["detail"] == "Arcla 9.9.9" and v["go"] == "Download", v
        assert v["left"] == 8 and v["gap"] == 8, f"8 in from the side, 8 above the bottom row: {v}"
        assert len(reads()) == 1 and reads()[0][1] is None, f"one read, without cookies: {READS}"
        time.sleep(0.4)
        s["browser"].screenshot(os.path.join(args.out, "update-card.png"))

        step("2. Later hides it in this window")
        sidebar.js("document.querySelector('#arcla-update .later').click()")
        wait(lambda v: not v["shown"], "the card hidden")

        step("3. A second window has it; Download opens the release's page in a tab")
        before = {t["id"] for t in s["browser"].targets()}
        sidebar.send("Target.createTarget", url="about:blank", newWindow=True)
        end = time.time() + 20
        while True:
            other = [t for t in s["browser"].targets() if t["id"] not in before and t["url"] == "chrome://arcla/"
                     and "webSocketDebuggerUrl" in t]
            if other:
                break
            assert time.time() < end, "no sidebar in the second window"
            time.sleep(0.2)
        second = cdp.Page(other[0])
        second.wait("document.documentElement.hasAttribute('arcla-ready')", what="the second window's sidebar")
        wait(lambda v: v["shown"] and v["detail"] == "Arcla 9.9.9", "the card in the second window", page=second)
        assert not card()["shown"], "Later came back in the first window"
        second.js("document.querySelector('#arcla-update .go').click()")
        page = PAGE.format(v="9.9.9")
        end = time.time() + 20
        while not [t for t in s["browser"].targets() if t.get("url") == page]:
            assert time.time() < end, f"no tab at {page}: {[t.get('url') for t in s['browser'].targets()]}"
            time.sleep(0.2)
        # Only one of Arcla's release pages opens, whatever the page asks for.
        second.js("arcla.top.handler.updateOpen('https://example.com/arcla-9.9.9')")
        second.js("arcla.top.handler.updateOpen('https://github.com/roee-hersh/arcla/releases/tag/arcla-9.9.9/../x')")
        time.sleep(1)
        assert not [t for t in s["browser"].targets() if "example.com" in t.get("url", "") or t.get("url", "").endswith("/x")]

        step("4. One read a start: the hourly tick and other windows do not read again within the hour")
        sidebar.js("arcla.top.handler.updateCheck()")
        second.js("arcla.top.handler.updateCheck()")
        time.sleep(1)
        assert len(reads()) == 1, READS

        step("5. After a restart: the offer kept, the card back at once while the feed cannot be read")
        stop(keep=True)
        FEED.update(body="", status=404)
        READS.clear()
        sidebar = start(profile=s["profile"])
        wait(lambda v: v["shown"] and v["detail"] == "Arcla 9.9.9", "the kept offer's card", timeout=5)
        end = time.time() + 10
        while not reads():
            assert time.time() < end, "no read after the restart"
            time.sleep(0.2)
        time.sleep(1)
        assert card()["shown"], "a failed read took the card away"

        step("6. Chromium's version is named when it changes too")
        stop(keep=True)
        FEED.update(body=feed("9.9.10", "999.0.0.1"), status=200)
        sidebar = start(profile=s["profile"])
        wait(lambda v: v["shown"] and v["detail"] == "Arcla 9.9.10, based on Chromium 999.0.0.1", "the new offer")

        step("7. A private window (--incognito) does not read the feed, and shows no card")
        stop(keep=True)
        READS.clear()
        sidebar = start(profile=s["profile"], more=["--incognito"])
        assert sidebar.js("arcla.top.handler.githubInit().then(r => r.privateWindow)"), "not a private window"
        sidebar.js("arcla.top.handler.updateCheck()")
        time.sleep(3)
        assert not card()["shown"] and not reads(), (card(), READS)

        step("8. Not newer, not a release page of Arcla's, not a feed: no card")
        stop()
        for body, what in ((feed("0.0.1", engine), "an older version"),
                           (feed("9.9.9", engine, "https://example.com/arcla-9.9.9"), "a page elsewhere"),
                           (feed("9.9.9", engine, "https://github.com/someone/arcla/releases/tag/arcla-9.9.9"),
                            "another repository's release"),
                           ("<html>not a feed</html>", "not a feed")):
            READS.clear()
            FEED.update(body=body, status=200)
            sidebar = start()
            end = time.time() + 10
            while not reads():
                assert time.time() < end, f"no read ({what})"
                time.sleep(0.2)
            time.sleep(1.5)
            assert not card()["shown"], f"a card for {what}: {card()}"
            stop()

        if sys.platform != "darwin":
            print("update test passed: all 8 steps", flush=True)
            return 0
        work = tempfile.mkdtemp(prefix="arcla-update-test-")
        s["work"] = work
        marker = os.path.join(work, "opened")
        installed = os.path.join(work, "installed")
        os.makedirs(installed)
        source = os.path.join(work, "image")
        os.makedirs(source)
        fake_app(source, "new", marker)
        image = os.path.join(work, "new.dmg")
        subprocess.run(["hdiutil", "create", "-quiet", "-srcfolder", source, "-volname", "Arcla", "-format", "UDZO",
                        "-ov", image], check=True)
        with open(image, "rb") as f:
            data = f.read()
        name = "Arcla-9.9.9-mac-arm64.dmg"
        FILES["/" + name] = data
        right = f"{hashlib.sha256(data).hexdigest()}  {name}\n".encode()
        target = os.path.join(installed, "Arcla.app")
        mine = [f"--arcla-update-target={target}"]

        def ready(v):
            return v["shown"] and v["title"] == "Arcla 9.9.9 is ready"

        step("9. An Arcla that can replace itself gets the new version in the background and offers Relaunch, "
             "which puts it in place and opens it")
        fake_app(installed, "old", marker)
        FILES["/SHA256SUMS-mac.txt"] = right
        FEED.update(body=feed("9.9.9", engine), status=200)
        READS.clear()
        sidebar = start(more=mine)
        v = wait(ready, "the update ready", timeout=60)
        assert v["detail"] == "Relaunch to update now, or it updates when you quit." and v["go"] == "Relaunch", v
        assert v["left"] == 8 and v["gap"] == 8, v
        got = [r for r in READS if r[0] in ("/SHA256SUMS-mac.txt", "/" + name)]
        assert [r[0] for r in got] == ["/SHA256SUMS-mac.txt", "/" + name], READS
        assert all(r[1] is None for r in got), f"without cookies: {READS}"
        assert label_of(target) == "Arcla test old", "put in place before Relaunch"
        time.sleep(0.4)
        s["browser"].screenshot(os.path.join(args.out, "update-ready.png"))
        sidebar.js("document.querySelector('#arcla-update .go').click()")
        s["proc"].wait(timeout=30)
        end = time.time() + 30
        while not (os.path.exists(marker) and open(marker).read().strip() == "new"):
            assert time.time() < end, f"the new app did not open (installed: {label_of(target)})"
            time.sleep(0.2)
        assert label_of(target) == "Arcla test new", label_of(target)
        assert not os.path.exists(target + ".arcla-old"), "the old app left behind"
        qtn = subprocess.run(["xattr", "-r", target], capture_output=True, text=True).stdout
        assert "com.apple.quarantine" not in qtn, f"the new app marked as from the internet: {qtn}"
        stop()

        step("10. Without Relaunch, the new version is put in place when Arcla quits, and not opened")
        fake_app(installed, "old", marker)
        os.remove(marker)
        sidebar = start(more=mine)
        wait(ready, "the update ready", timeout=60)
        # (The profile, where the new app waits, is kept until it is put in place.)
        profile = s["profile"]
        stop(keep=True)
        end = time.time() + 15
        while label_of(target) != "Arcla test new":
            assert time.time() < end, f"not put in place after the quit: {label_of(target)}"
            time.sleep(0.2)
        time.sleep(2)
        shutil.rmtree(profile, ignore_errors=True)
        assert not os.path.exists(marker), "opened after a quit"

        step("11. An image whose SHA-256 is not the release's is refused: the card offers Download, nothing replaced")
        fake_app(installed, "old", marker)
        FILES["/SHA256SUMS-mac.txt"] = f"{'0' * 64}  {name}\n".encode()
        sidebar = start(more=mine)
        v = wait(lambda v: v["shown"], "the card", timeout=60)
        time.sleep(2)
        v = card()
        assert v["title"] == "New Arcla version" and v["go"] == "Download", v
        stop()
        time.sleep(2)
        assert label_of(target) == "Arcla test old", label_of(target)
        print("update test passed: all 11 steps", flush=True)
    finally:
        stop()
        server.shutdown()
        if s.get("work"):
            for app in (os.path.join(s["work"], "installed", "Arcla.app"), os.path.join(s["work"], "image", "Arcla.app")):
                subprocess.run([LSREGISTER, "-u", app], capture_output=True)
            shutil.rmtree(s["work"], ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
