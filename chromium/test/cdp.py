"""Drive a Chromium build of Arcla from a test, with the standard library only.

Chromium's counterpart of firefox/test/marionette.py: starts the browser on a throwaway profile with
its remote debugging port open, and talks the Chrome DevTools Protocol to any of its pages, Arcla's
sidebar (chrome://arcla/) included.

    proc, browser, profile = cdp.launch(binary)
    sidebar = browser.page("chrome://arcla/")
    sidebar.js("document.querySelectorAll('.row.tab').length")
    browser.screenshot(path)            # the whole window, Arcla's own parts included (Windows)
    cdp.quit(proc, browser, profile)

Tests make no requests to real sites: launch() turns the browser's own background requests off, and
pages are data: URLs or a local server.
"""

import base64
import ctypes
import json
import os
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib

TIMEOUT = 30


class WebSocket:
    """A minimal RFC 6455 client: text frames, masking, fragments, ping."""

    def __init__(self, url):
        assert url.startswith("ws://"), url
        hostport, _, path = url[5:].partition("/")
        host, _, port = hostport.partition(":")
        self.sock = socket.create_connection((host, int(port)), timeout=TIMEOUT)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            (
                f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
                f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            ).encode()
        )
        self.buf = b""
        while b"\r\n\r\n" not in self.buf:
            self.buf += self._read()
        head, _, self.buf = self.buf.partition(b"\r\n\r\n")
        assert b" 101 " in head.split(b"\r\n")[0], head

    def _read(self):
        data = self.sock.recv(65536)
        if not data:
            raise ConnectionError("the browser closed the connection")
        return data

    def _take(self, n):
        while len(self.buf) < n:
            self.buf += self._read()
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text):
        data = text.encode()
        head = bytes([0x81])
        if len(data) < 126:
            head += bytes([0x80 | len(data)])
        elif len(data) < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", len(data))
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", len(data))
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(head + mask + masked)

    def recv(self):
        message = b""
        while True:
            b0, b1 = self._take(2)
            length = b1 & 0x7F
            if length == 126:
                (length,) = struct.unpack(">H", self._take(2))
            elif length == 127:
                (length,) = struct.unpack(">Q", self._take(8))
            payload = self._take(length)
            opcode = b0 & 0x0F
            if opcode == 0x8:
                raise ConnectionError("the browser closed the connection")
            if opcode == 0x9:  # ping: answer with a pong
                self.sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            if opcode == 0xA:
                continue
            message += payload
            if b0 & 0x80:
                return message.decode()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


MAC = sys.platform == "darwin"

# Where the page card starts under the window's top. Windows has a strip with the window's buttons above
# it; on a Mac those are in the sidebar's top row, and the card is 8 from every edge but the sidebar's.
TOP = 8 if MAC else 36
# A row of the window above the page card, for its colour and for dragging the window.
STRIP_Y = 4 if MAC else 18
# A point of the sidebar's top row with no button under it (on a Mac, between the window's buttons and
# Back).
SIDEBAR_GRIP = (150, 18) if MAC else (128, 18)
# A sidebar row's height, and how far apart rows are (a Mac has Arc's sizes there: docs/chromium-mac.md).
ROW = 39 if MAC else 32
ROW_STEP = ROW + 2


def outside(inside):
    """The size to launch() with for a window this size inside. Windows counts a border nobody sees, and
    launch() takes that off on a Mac."""
    return inside[0] + 16, inside[1] + 8


# The tests name keys as Windows has them. On a Mac Arcla's shortcuts use Command where Windows uses
# Ctrl (chrome/browser/arcla/shortcuts.cc), with these exceptions: (modifiers, key) as the tests send
# them -> as a Mac has them. Modifiers: 1 Alt, 2 Ctrl, 4 Command, 8 Shift.
_MAC_KEYS = {
    (2, 9): (2, 9), (2 | 8, 9): (2 | 8, 9),  # Ctrl+Tab: the tabs in the order they were used
    (2 | 1, 88): (2, 88),  # the AI panel: Control+X
    (1, 37): (4, 219), (1, 39): (4, 221),  # Back and Forward: Command+[ and Command+]
    (2, 72): (4, 89),  # History: Command+Y
    (2, 74): (4 | 8, 74),  # Downloads: Shift+Command+J
    (2 | 8, 79): (4 | 1, 66),  # Bookmarks: Option+Command+B
    # Split view, as in Arc: Control+Shift+= and Control+Shift+- (the Control key on a Mac too).
    (2 | 8, 187): (2 | 8, 187), (2 | 8, 189): (2 | 8, 189),
}
_MAC_NAMES = {219: ("[", "BracketLeft"), 221: ("]", "BracketRight"), 89: ("y", "KeyY"), 66: ("b", "KeyB")}


def _mac_key(params):
    """A key event as a Mac's keyboard would send it for the same shortcut. A key alone, and one with
    Command already, are left as they are."""
    modifiers, vk = params.get("modifiers", 0), params.get("windowsVirtualKeyCode")
    if not modifiers & 2 and (modifiers, vk) not in _MAC_KEYS:
        return params
    params = dict(params)
    if vk == 17:  # Control itself, held or let go for Ctrl+Tab
        return params
    to_modifiers, to_vk = _MAC_KEYS.get((modifiers, vk), ((modifiers & ~2) | 4, vk))
    params["modifiers"] = to_modifiers
    if to_vk != vk:
        params["windowsVirtualKeyCode"] = params["nativeVirtualKeyCode"] = to_vk
        params["key"], params["code"] = _MAC_NAMES[to_vk]
    return params


class Page:
    """One debugging target: a tab, or one of Arcla's own pages."""

    def __init__(self, info):
        self.info = info
        self.ws = WebSocket(info["webSocketDebuggerUrl"])
        self.next_id = 0
        self.events = []

    def send(self, method, **params):
        self.next_id += 1
        self.ws.send(json.dumps({"id": self.next_id, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == self.next_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})
            if "id" not in message:
                self.events.append(message)

    def key_event(self, **params):
        """Input.dispatchKeyEvent. A key the browser takes as its own shortcut before the page sees it
        (Ctrl+T opening a tab) may never be answered, though the browser acted on it: so this waits for
        the answer only a short while, and a late one is set aside like an event."""
        if MAC:
            params = _mac_key(params)
        self.next_id += 1
        wanted = self.next_id
        self.ws.send(json.dumps({"id": wanted, "method": "Input.dispatchKeyEvent", "params": params}))
        end = time.time() + 2
        while True:
            if not self.ws.buf:
                left = end - time.time()
                if left <= 0 or not select.select([self.ws.sock], [], [], left)[0]:
                    return {}
            message = json.loads(self.ws.recv())
            if message.get("id") == wanted:
                if "error" in message:
                    raise RuntimeError(f"Input.dispatchKeyEvent: {message['error']}")
                return message.get("result", {})
            if "id" not in message:
                self.events.append(message)

    def js(self, expression, await_promise=True):
        """The value of a JavaScript expression in the page (JSON-serializable)."""
        result = self.send(
            "Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=await_promise
        )
        if "exceptionDetails" in result:
            details = result["exceptionDetails"]
            raise RuntimeError(details.get("exception", {}).get("description") or details.get("text"))
        return result["result"].get("value")

    def wait(self, expression, what=None, timeout=TIMEOUT):
        """Waits until the expression is truthy and returns its value. An expression that throws (what
        it reads is not drawn yet) counts as not yet; its last error is in the failure."""
        end = time.time() + timeout
        error = None
        while True:
            try:
                value = self.js(expression)
                error = None
            except RuntimeError as e:
                value, error = None, e
            if value:
                return value
            if time.time() > end:
                raise AssertionError(f"timed out waiting for: {what or expression}" +
                                     (f" (last: {error})" if error else ""))
            time.sleep(0.05)

    def rect(self, selector):
        """[x, y, width, height] of the first element matching the selector, or None."""
        return self.js(
            "(() => { const e = document.querySelector(%s); if (!e) return null;"
            " const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()"
            % json.dumps(selector)
        )

    def click(self, selector):
        """A real mouse click (pressed and released) in the middle of the element, inside the page."""
        x, y, w, h = self.rect(selector)
        for kind in ("mousePressed", "mouseReleased"):
            self.send(
                "Input.dispatchMouseEvent", type=kind, x=x + w / 2, y=y + h / 2, button="left", clickCount=1
            )

    def close(self):
        self.ws.close()


class Browser:
    def __init__(self, port, pid):
        self.port = port
        self.pid = pid
        self.pages = []

    def targets(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=TIMEOUT) as r:
            return json.load(r)

    def page(self, url_prefix, timeout=TIMEOUT):
        """Attaches to the target whose URL is url_prefix, or else the first whose URL starts with it,
        waiting for one to exist. (The sidebar is chrome://arcla/ exactly; the command bar and blank
        tabs are under it.)"""
        end = time.time() + timeout
        while True:
            targets = [t for t in self.targets() if "webSocketDebuggerUrl" in t]
            found = [t for t in targets if t.get("url", "") == url_prefix] or [
                t for t in targets if t.get("url", "").startswith(url_prefix)
            ]
            if found:
                page = Page(found[0])
                self.pages.append(page)
                return page
            if time.time() > end:
                urls = [t.get("url") for t in self.targets()]
                raise AssertionError(f"no page at {url_prefix}; there are: {urls}")
            time.sleep(0.1)

    def new_tab(self, url):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/json/new?{urllib.request.quote(url, safe='')}", method="PUT"
        )
        with urllib.request.urlopen(request, timeout=TIMEOUT) as r:
            return json.load(r)

    def window(self):
        """The handle of the browser's main window (Windows), or its number (Mac)."""
        if MAC:
            end = time.time() + TIMEOUT
            while True:
                windows = self._mac_windows()
                if windows:
                    return windows[0]["id"]
                if time.time() > end:
                    raise AssertionError("the browser has no visible window")
                time.sleep(0.1)
        return _find_window(self.pid)

    # --- Mac: the browser answers for its own windows (arcla_test_hooks_mac.mm). Nothing outside it
    # can, without the person's mouse and keyboard or their permission to record the screen. ---

    def _mac_ask(self, what, binary=False):
        """What chrome://arcla/test/<what> answers, asked from one of Arcla's own pages."""
        if not getattr(self, "_asker", None):
            self._asker = self.page("chrome://arcla/")
        # (XMLHttpRequest: fetch() does not load chrome: addresses.)
        take = (
            "(() => { const u = new Uint8Array(x.response); let s = '';"
            " for (let i = 0; i < u.length; i += 32768)"
            " s += String.fromCharCode.apply(null, u.subarray(i, i + 32768)); return btoa(s); })()"
            if binary else "x.responseText"
        )
        try:
            answer = self._asker.js(
                "new Promise((done, failed) => { const x = new XMLHttpRequest();"
                f" x.responseType = '{'arraybuffer' if binary else 'text'}';"
                f" x.open('GET', 'chrome://arcla/test/{what}');"
                f" x.onload = () => done({take}); x.onerror = () => failed(new Error('no answer'));"
                " x.send(); })")
        except (RuntimeError, OSError):
            # (That page went with its window: ask another.)
            self._asker = None
            raise
        return base64.b64decode(answer) if binary else answer

    def _mac_windows(self, bubbles=False):
        return json.loads(self._mac_ask("windows?bubbles=1" if bubbles else "windows"))

    def mac_popups(self):
        """Every window of the browser on the screen, its bubbles and menus too: {number: (left, top,
        right, bottom)}. A menu inside the open menu has a number below zero and no place: it is gone
        into with keys, not drawn."""
        # (Number 0 is not a window of the browser's own making: the system's, for the menu bar.)
        return {w["id"]: tuple(w["rect"]) for w in json.loads(self._mac_ask("popups")) if w["id"]}

    def mac_menu(self):
        """The open menu's items, [{title, enabled, checked, separator, items}], or None."""
        return json.loads(self._mac_ask("menu"))

    def mac_main_menu(self, choose=None):
        """The menu bar's items, [[menu, item, enabled], ...]; with choose=(menu, item), that item is chosen
        for the first window, as a click on it would (no real mouse). Returns "ok" or "disabled" then."""
        items = json.loads(self._mac_ask("mainmenu"))
        if choose is None:
            return [entry[:3] for entry in items]
        m, i = next((entry[3], entry[4]) for entry in items if tuple(entry[:2]) == tuple(choose))
        return self._mac_ask(f"mainmenu?menu={m}&item={i}")

    def mac_message(self, window, message, key):
        """What the tests send a window on Windows with PostMessage: a key (0x0100), or its close
        button (0x0010). A key for a menu does what it would do there (arcla_test_hooks_mac.mm)."""
        if message == 0x0010:
            self._mac_ask(f"close?id={window}")
            return
        assert message == 0x0100, message
        kinds = {w["id"]: w["kind"] for w in json.loads(self._mac_ask("popups"))}
        if kinds.get(window) in ("NSPopupMenuWindow", "menu"):
            # (The menu's window can be on the screen a moment before the menu takes keys.)
            end = time.time() + 3
            while self._mac_ask("menu") == "null" and time.time() < end:
                time.sleep(0.05)
            self._mac_ask(f"menu?vk={key}")
        else:
            self._mac_ask(f"key?id={window}&vk={key}")

    def _mac_grab(self, window=None):
        # (A window that has just opened may not have been drawn yet.)
        end = time.time() + 5
        while True:
            data = self._mac_ask(f"shot?id={window or self.window()}", binary=True)
            if len(data) >= 8:
                break
            if time.time() > end:
                raise AssertionError("the window could not be copied")
            time.sleep(0.25)
        width, height = struct.unpack("<II", data[:8])
        return width, height, data[8:]

    def hit(self, x, y):
        """What the window says is at (x, y) of its client area: "caption" (moves the window),
        "client", or the number Windows uses for anything else. Asks the window; moves no mouse."""
        if MAC:
            answer = self._mac_ask(f"hit?id={self.window()}&x={int(x)}&y={int(y)}")
            return answer if answer in ("caption", "client") else int(answer)
        user32 = ctypes.windll.user32
        point = ctypes.wintypes.POINT(x, y)
        user32.ClientToScreen(self.window(), ctypes.byref(point))
        WM_NCHITTEST = 0x0084
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM,
        ]
        code = user32.SendMessageW(self.window(), WM_NCHITTEST, 0, (point.y << 16) | (point.x & 0xFFFF))
        return {1: "client", 2: "caption"}.get(code, code)

    def window_drag(self, x, y, to_x, steps=10, window=None):
        """A drag from (x, y) of the window's client area along the row to to_x, sent to the window as
        messages. Moves no mouse."""
        window = window or self.window()
        if MAC:
            self._mac_ask(f"drag?id={window}&x={int(x)}&y={int(y)}&tox={int(to_x)}&toy={int(y)}")
            return
        user32 = ctypes.windll.user32
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM,
        ]
        at = lambda px: (y << 16) | (px & 0xFFFF)
        user32.SendMessageW(window, 0x0200, 0, at(x))
        user32.SendMessageW(window, 0x0201, 0x0001, at(x))
        for i in range(1, steps + 1):
            user32.SendMessageW(window, 0x0200, 0x0001, at(x + (to_x - x) * i // steps))
        user32.SendMessageW(window, 0x0202, 0, at(to_x))

    def popup_click(self, window, x, y):
        """A left click at (x, y) of one of the browser's pop-up windows, sent to it as messages."""
        if MAC:
            self._mac_ask(f"click?id={window}&x={int(x)}&y={int(y)}")
            return
        user32 = ctypes.windll.user32
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM,
        ]
        at = (y << 16) | (x & 0xFFFF)
        for message, held in ((0x0200, 0), (0x0201, 0x0001), (0x0202, 0)):
            user32.SendMessageW(window, message, held, at)

    def window_click(self, x, y):
        """A left click at (x, y) of the window's client area, sent to the window as messages: it goes
        through the browser's own window code (focus moves between its parts) as a person's would.
        Moves no mouse."""
        if MAC:
            self._mac_ask(f"click?id={self.window()}&x={int(x)}&y={int(y)}")
            return
        user32 = ctypes.windll.user32
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM,
        ]
        WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON = 0x0200, 0x0201, 0x0202, 0x0001
        at = (y << 16) | (x & 0xFFFF)
        for message, keys in ((WM_MOUSEMOVE, 0), (WM_LBUTTONDOWN, MK_LBUTTON), (WM_LBUTTONUP, 0)):
            user32.SendMessageW(self.window(), message, keys, at)

    def window_key_up(self, vk):
        """A key let go of, sent to the window as a message: the browser's own window code sees it before
        the page does, as a person's would. Moves no real keyboard."""
        if MAC:
            self._mac_ask(f"keyup?id={self.window()}&vk={vk}")
            return
        user32 = ctypes.windll.user32
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM,
        ]
        WM_KEYUP = 0x0101
        scan = user32.MapVirtualKeyW(vk, 0)
        user32.SendMessageW(self.window(), WM_KEYUP, vk, 0xC0000001 | (scan << 16))

    def windows(self):
        """Titles of all the browser's visible top-level windows."""
        if MAC:
            return [w["title"] for w in self._mac_windows(bubbles=True)]
        return _window_titles(self.pid)

    def window_rects(self):
        """(title, (left, top, right, bottom)) of each visible top-level window, on the screen."""
        if MAC:
            return [(w["title"], tuple(w["rect"])) for w in self._mac_windows(bubbles=True)]
        return _window_titles(self.pid, with_rects=True)

    def window_size(self):
        """(width, height) of the window's client area, in physical pixels."""
        if MAC:
            # (A Mac's window is all client area, and the tests run it at one pixel a point.)
            left, top, right, bottom = next(
                w["rect"] for w in self._mac_windows() if w["id"] == self.window())
            return right - left, bottom - top
        rect = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetClientRect(self.window(), ctypes.byref(rect))
        return rect.right, rect.bottom

    def screenshot(self, path):
        """Saves the whole window as a PNG: the frame, Arcla's parts and the page. No focus needed."""
        width, height, data = self._mac_grab() if MAC else _grab_window(self.window())
        _write_png(path, width, height, data)
        return path

    def pixels(self):
        """The whole window as drawn: (width, height, pixel), where pixel(x, y) is (r, g, b).

        x and y count from the window's own corner, which on Windows is a few pixels outside what
        is seen: `frame()` says where the visible window starts.
        """
        width, height, data = self._mac_grab() if MAC else _grab_window(self.window())

        def pixel(x, y):
            at = (y * width + x) * 4
            return data[at + 2], data[at + 1], data[at]

        return width, height, pixel

    def frame(self):
        """(left, top) of the client area inside the window rectangle `pixels` covers."""
        if MAC:
            return 0, 0
        user32 = ctypes.windll.user32
        window, corner = ctypes.wintypes.RECT(), ctypes.wintypes.POINT(0, 0)
        user32.GetWindowRect(self.window(), ctypes.byref(window))
        user32.ClientToScreen(self.window(), ctypes.byref(corner))
        return corner.x - window.left, corner.y - window.top

    def close(self):
        for page in self.pages:
            page.close()


def launch(binary, args=(), size=(1440, 900), profile=None, as_a_person=False, route_links=False):
    """Starts the browser on a throwaway profile. Returns (process, Browser, profile directory).

    as_a_person: without the switches that tell the browser it is under test, so it shows whatever
    a person would see at a first start (welcome screens, bars over the page).
    route_links: an address on the command line is a link from another app and goes to Little Arcla
    or its space (littlearc.py). Without it, it is a tab, as the other tests start on a page.
    """
    profile = profile or tempfile.mkdtemp(prefix="arcla-cr-")
    if MAC and size:
        # The tests give the size Windows is asked for, which counts 16 across and 8 down of border
        # nobody sees. A Mac's window has none: this is the same size inside.
        size = (size[0] - 16, size[1] - 8)
    port_file = os.path.join(profile, "DevToolsActivePort")
    if os.path.exists(port_file):
        os.remove(port_file)
    # Crash reports go to the test's own profile: Chromium keeps them by the default profile (the real
    # browser's) whatever --user-data-dir says. (In the environment too: a second process a test starts on
    # the same profile, such as a link from another app, has no such switch.)
    crashes = os.path.join(profile, "Crashpad")
    os.environ["BREAKPAD_DUMP_LOCATION"] = crashes
    command = [
        binary,
        f"--user-data-dir={profile}",
        f"--breakpad-dump-location={crashes}",
        "--remote-debugging-port=0",
        "--remote-allow-origins=*",
        *(
            ()
            if as_a_person
            else (
                "--no-first-run",
                "--test-type",  # no "unsupported command-line flag" bar over the page
                "--no-default-browser-check",
            )
        ),
        # Nothing of the browser's own goes to the network during a test.
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--disable-domain-reliability",
        "--no-pings",
        "--metrics-recording-only",
        "--disable-features=OptimizationHints,MediaRouter,Translate",
        # No real site can be reached. As a person, by a proxy nobody listens on: the resolver
        # switch would put the browser's "unsupported command-line flag" bar over the page.
        (
            "--proxy-server=http://127.0.0.1:9"
            if as_a_person
            # (*.example.com is this computer: sites under one domain, as mail. and accounts.google.com.)
            else "--host-resolver-rules=MAP *.example.com 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE 127.0.0.1,"
            " EXCLUDE localhost"
        ),
        # (size None: the windows open at the sizes the browser gives them.)
        *((f"--window-size={size[0]},{size[1]}", "--window-position=40,40") if size else ()),
        "--force-device-scale-factor=1",
        # A test window under another one (the user's own browser, say) still draws: Windows would
        # have its pages hidden, and a hidden page draws nothing.
        "--disable-backgrounding-occluded-windows",
        # A Mac: the browser answers the tests for its own windows (arcla_test_hooks_mac.mm), and its
        # key for saved passwords is not the Keychain's.
        *(("--arcla-test-hooks", "--use-mock-keychain") if MAC else ()),
        *(() if route_links else ("--arcla-links-as-tabs",)),
        # No Arc to import from, whatever is on this computer, unless a test names a folder.
        *(
            ()
            if any(str(a).startswith("--arcla-arc-folder") for a in args)
            else (f"--arcla-arc-folder={os.path.join(profile, 'no-arc')}",)
        ),
        # Nor Chrome's (Import from Chrome), unless a test names a folder.
        *(
            ()
            if any(str(a).startswith("--arcla-chrome-folder") for a in args)
            else (f"--arcla-chrome-folder={os.path.join(profile, 'no-chrome')}",)
        ),
        *args,
    ]
    proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 60
    while not os.path.exists(port_file):
        if proc.poll() is not None:
            raise RuntimeError(f"the browser exited at once with code {proc.returncode}")
        if time.time() > end:
            proc.kill()
            raise RuntimeError("the browser did not open its debugging port within 60 seconds")
        time.sleep(0.1)
    time.sleep(0.2)
    with open(port_file) as f:
        port = int(f.readline())
    browser = Browser(port, proc.pid)
    _BROWSERS[proc.pid] = browser
    return proc, browser, profile


# The browsers started, by process: the tests' helpers for menus know a browser by that number.
_BROWSERS = {}


class _MacUser32:
    """The two things the tests ask of Windows' user32 that a Mac's browser can be asked instead."""

    def PostMessageW(self, window, message, key, _):
        for browser in _BROWSERS.values():
            try:
                if window in browser.mac_popups():
                    browser.mac_message(window, message, key)
                    return
            except (RuntimeError, OSError, AssertionError):
                pass


def user32():
    """Windows' user32, or on a Mac what stands for it."""
    return _MacUser32() if MAC else ctypes.windll.user32


def popups(pid):
    """A Mac's popups() of menus.py: the browser's windows on the screen."""
    return _BROWSERS[pid].mac_popups()


def quit(proc, browser, profile, keep_profile=False):
    browser.close()
    _BROWSERS.pop(browser.pid, None)
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{browser.port}/json/version")
        with urllib.request.urlopen(request, timeout=5) as r:
            ws = WebSocket(json.load(r)["webSocketDebuggerUrl"])
            ws.send(json.dumps({"id": 1, "method": "Browser.close"}))
            ws.close()
    except Exception:
        pass
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
    if not keep_profile:
        for _ in range(20):
            try:
                shutil.rmtree(profile)
                break
            except OSError:
                time.sleep(0.25)


# --- Windows: find the window and copy its pixels -------------------------------------------------

if sys.platform == "win32":
    import ctypes.wintypes


def _find_window(pid):
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def each(hwnd, _):
        owner = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            if name.value.startswith("Chrome_WidgetWin_1"):
                found.append(hwnd)
        return True

    end = time.time() + TIMEOUT
    while not found:
        user32.EnumWindows(each, 0)
        if found:
            break
        if time.time() > end:
            raise AssertionError("the browser has no visible window")
        time.sleep(0.1)
    return found[0]


def _window_titles(pid, with_rects=False):
    user32 = ctypes.windll.user32
    titles = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def each(hwnd, _):
        owner = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            if name.value.startswith("Chrome_WidgetWin_1"):
                title = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title, 512)
                rect = ctypes.wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                titles.append((title.value, (rect.left, rect.top, rect.right, rect.bottom)) if with_rects else title.value)
        return True

    user32.EnumWindows(each, 0)
    return titles


def _grab_window(hwnd):
    """(width, height, BGRA bytes) of the window as the compositor drew it."""
    if MAC:
        for browser in list(_BROWSERS.values()):
            if hwnd in browser.mac_popups():
                kinds = {w["id"]: w["kind"] for w in json.loads(browser._mac_ask("popups"))}
                if kinds[hwnd] in ("NSPopupMenuWindow", "menu"):
                    # The system draws its menus itself, and the browser cannot copy them: one black
                    # dot stands for the picture. What is in the menu is asked of it (mac_menu()).
                    return 1, 1, b"\x00\x00\x00\xff"
                if hwnd != browser.window():
                    try:
                        return browser._mac_grab(hwnd)
                    except AssertionError:
                        # A bubble that stands out of the window it belongs to cannot be copied
                        # either (arcla_test_hooks_mac.mm): the same black dot.
                        return 1, 1, b"\x00\x00\x00\xff"
                return browser._mac_grab(hwnd)
        raise AssertionError("no such window")
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    rect = ctypes.wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    window_dc = user32.GetWindowDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(memory_dc, bitmap)
    PW_RENDERFULLCONTENT = 2  # what the compositor drew, also for a window that is covered
    user32.PrintWindow(hwnd, memory_dc, PW_RENDERFULLCONTENT)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32),
        ]

    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memory_dc, bitmap, 0, height, pixels, ctypes.byref(header), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(hwnd, window_dc)

    return width, height, pixels.raw


def _write_png(path, width, height, data):
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        row = data[y * stride:(y + 1) * stride]
        raw.append(0)
        rgb = bytearray(width * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]  # BGRA to RGB
        raw += rgb

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(chunk(b"IEND", b""))
