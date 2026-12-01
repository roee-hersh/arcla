#!/usr/bin/env python3
"""Window controls and window dragging, with real mouse input. Windows only.

  window.py BINARY [--inject] [--out DIR]

Moves and clicks the real mouse pointer, so leave the mouse alone while it runs (about 30 s).
Checks that the browser's own minimise / maximise / restore / close buttons work, that the
toolbar strip drags the window and that double-clicking it maximises, the way a title bar
does on Windows. Writes full-screen screenshots (window frame, taskbar and all) to DIR, and
for a built Arcla also the icon embedded in the executable.
"""
import argparse
import ctypes
import ctypes.wintypes
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import capture_screen, launch, close, powershell  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

MAXIMIZED, MINIMIZED, NORMAL = 1, 2, 3  # window.windowState
# Physical screen position of a point inside an element; fx/fy are fractions of its box.
POINT = """
  const [sel, fx, fy] = arguments;
  const e = document.querySelector(sel);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  if (!r.width || !r.height) return null;
  const x = r.x + r.width * fx, y = r.y + r.height * fy;
  const hit = document.elementFromPoint(x, y);
  return { x: (mozInnerScreenX + x) * devicePixelRatio, y: (mozInnerScreenY + y) * devicePixelRatio,
           hit: hit?.id || hit?.localName };
"""
ICON = r"""
Add-Type -AssemblyName System.Drawing
[System.Drawing.Icon]::ExtractAssociatedIcon($args[0]).ToBitmap().Save($args[1], [System.Drawing.Imaging.ImageFormat]::Png)
"""


class Mouse:
    DOWN, UP = 0x0002, 0x0004

    def __init__(self):
        self.u32 = ctypes.windll.user32
        self.u32.SetProcessDPIAware()  # so positions are physical pixels, like the ones POINT returns

    def move(self, x, y):
        self.u32.SetCursorPos(int(x), int(y))

    def watch(self, pid):
        """Only press while the pointer is over a window of this process: never click into the user's own windows."""
        self.pid = pid

    def over_ours(self):
        pt = ctypes.wintypes.POINT()
        self.u32.GetCursorPos(ctypes.byref(pt))
        hwnd = self.u32.GetAncestor(self.u32.WindowFromPoint(pt), 2)  # GA_ROOT
        pid = ctypes.wintypes.DWORD()
        self.u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value == self.pid, hwnd

    def raise_ours(self):
        """Bring the browser window to the front (Alt tap first: Windows only lets the foreground change after input)."""
        found = []
        proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)

        def each(hwnd, _):
            pid = ctypes.wintypes.DWORD()
            self.u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == self.pid and self.u32.IsWindowVisible(hwnd) and self.u32.GetWindowTextLengthW(hwnd):
                found.append(hwnd)
            return True

        self.u32.EnumWindows(proto(each), 0)
        for hwnd in found[:1]:
            self.u32.keybd_event(0x12, 0, 0, 0)
            self.u32.keybd_event(0x12, 0, 2, 0)
            self.u32.SetForegroundWindow(hwnd)
        time.sleep(0.4)

    def button(self, flag):
        if flag == self.DOWN and getattr(self, "pid", None):
            if not self.over_ours()[0]:
                self.raise_ours()
            if not self.over_ours()[0]:
                raise RuntimeError("another window is in front of the test browser: not clicking into it")
        self.u32.mouse_event(flag, 0, 0, 0, 0)

    def click(self, p, double=False):
        self.move(p["x"], p["y"])
        time.sleep(0.15)
        for _ in range(2 if double else 1):
            self.button(self.DOWN)
            self.button(self.UP)
            time.sleep(0.05)
        time.sleep(0.8)

    def drag(self, p, dx, dy):
        self.move(p["x"], p["y"])
        time.sleep(0.15)
        self.button(self.DOWN)
        try:
            time.sleep(0.15)
            for i in range(1, 11):
                self.move(p["x"] + dx * i / 10, p["y"] + dy * i / 10)
                time.sleep(0.03)
            time.sleep(0.15)
        finally:
            self.button(self.UP)  # never leave the user's mouse button held down
        time.sleep(0.6)

    def drag_to(self, p, q):
        """Press at p, carry to q slowly enough for a drag-and-drop to start and follow, release."""
        self.move(p["x"], p["y"])
        time.sleep(0.2)
        self.button(self.DOWN)
        try:
            time.sleep(0.2)
            for i in range(1, 9):  # past the drag threshold, a little at a time
                self.move(p["x"] + i * 2, p["y"] + i * 2)
                time.sleep(0.04)
            time.sleep(0.5)
            if callable(q):  # a target that only exists, or only settles, once the drag is under way
                q = q()
            for i in range(1, 21):
                self.move(p["x"] + 16 + (q["x"] - p["x"] - 16) * i / 20, p["y"] + 16 + (q["y"] - p["y"] - 16) * i / 20)
                time.sleep(0.04)
            for d in (2, -2, 0):  # a drop target needs to see movement over it
                self.move(q["x"] + d, q["y"])
                time.sleep(0.15)
        finally:
            self.button(self.UP)
        time.sleep(1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    if sys.platform != "win32":
        sys.exit("window.py drives the Windows mouse; on other systems check window controls by hand")
    os.makedirs(args.out, exist_ok=True)
    mouse = Mouse()

    def step(name):
        print(f"step {name}", flush=True)

    if not args.inject:
        icon = os.path.join(args.out, "window-icon.png")
        powershell(ICON, os.path.abspath(args.binary), icon, check=True)

    profile = tempfile.mkdtemp(prefix="arcla-window-")
    proc, m, _ = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else {}, profile=profile)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        mouse.watch(m.js("return Services.appinfo.processID"))  # not proc.pid: Firefox starts through a launcher process
        m.js("document.documentElement.removeAttribute('remotecontrol'); window.moveTo(100, 100); window.focus()")
        time.sleep(0.8)
        state = lambda: m.js("return { x: screenX, y: screenY, state: windowState }")
        point = lambda sel, fx=0.5, fy=0.5: m.js(POINT, sel, fx, fy)

        def wait_state(want, what):
            deadline = time.time() + 5
            while state()["state"] != want:
                if time.time() > deadline:
                    raise AssertionError(f"{what}: window state {state()}, expected {want}")
                time.sleep(0.2)

        step("1. The window draws its own minimise, maximise and close buttons at the top of the sidebar")
        assert m.js("return document.documentElement.getAttribute('customtitlebar')") == "true"
        buttons = {name: point(f"#nav-bar .titlebar-{name}") for name in ("min", "max", "close")}
        assert all(buttons.values()), buttons
        back = point("#back-button")
        assert buttons["close"]["x"] < buttons["min"]["x"] < buttons["max"]["x"] < back["x"], (buttons, back)  # close first, as in Arc
        assert abs(buttons["min"]["y"] - back["y"]) < 12, (buttons, back)  # same row as back / forward
        capture_screen(os.path.join(args.out, "window-desktop.png"))

        step("2. Dragging the toolbar strip, and the sidebar's empty parts moves the window")
        places = [
            ("toolbar row 2", lambda: point("#nav-bar", 0.55, 0.45), "nav-bar"),  # between the buttons
            ("toolbar row 1", lambda: point("#nav-bar", 0.93, 0.12), "nav-bar"),  # past forward
            ("space name row", lambda: point("#arcla-space-head", 0.62, 0.5), "arcla-space-name"),
            ("sidebar bottom", lambda: point("#arcla-bottom", 0.5, 0.92), "arcla-bottom"),
        ]
        for name, where, want in places:
            m.js("window.moveTo(100, 100)")
            time.sleep(0.4)
            p = where()
            assert p and p["hit"] == want, (name, p)  # empty space, not a button
            mouse.click(p)  # bring the window to the front; the screenshot tool may have taken it
            before = state()
            mouse.drag(p, 150, 60)  # physical pixels
            after = state()
            # screenX is in CSS pixels; Windows' drag threshold can swallow a few pixels of the movement.
            dpr = m.js("return devicePixelRatio")
            moved = (after["x"] - before["x"], after["y"] - before["y"])
            assert abs(moved[0] - 150 / dpr) <= 8 and abs(moved[1] - 60 / dpr) <= 8, (name, dpr, before, after)

        step("2b. Dragging a tab onto the divider pins it; onto the favorites zone makes it a favorite")
        m.js("""
          const sp = Services.scriptSecurityManager.getSystemPrincipal();
          for (const t of ['Alpha', 'Bravo', 'Charlie'])
            gBrowser.addTab('data:text/html,<title>' + t + '</title>' + t, { triggeringPrincipal: sp });
          window.moveTo(100, 100);
        """)
        time.sleep(2.5)
        row = lambda label: m.js("""
          const t = gBrowser.tabs.find(t => t.label == arguments[0]);
          const r = t.getBoundingClientRect();
          return { x: (mozInnerScreenX + r.x + r.width / 2) * devicePixelRatio, y: (mozInnerScreenY + r.y + r.height / 2) * devicePixelRatio };
        """, label)
        tab_state = lambda label: m.js("""
          const t = gBrowser.tabs.find(t => t.label == arguments[0]);
          return { favorite: t.pinned, pinned: Arcla.isRowPinned(t), windows: [...Services.wm.getEnumerator('navigator:browser')].length,
                   zones: [Arcla.favDrop.hidden, Arcla.pinDrop.hidden] };
        """, label)
        def drag_tab(label, target, want):
            mouse.click(row(label))  # selecting a tab can show the URL pill and shift the rows: settle first
            mouse.drag_to(row(label), lambda: point(target))
            got = tab_state(label)
            assert got == dict(want, windows=1, zones=[True, True]), (label, target, got)

        drag_tab("Bravo", "#arcla-pin-drop", {"favorite": False, "pinned": True})
        # No favorites yet: the zone lies over the space name. With some, over the grid.
        drag_tab("Charlie", "#arcla-fav-drop", {"favorite": True, "pinned": False})
        drag_tab("Alpha", "#arcla-fav-drop", {"favorite": True, "pinned": False})
        # A favorite dropped on the divider becomes a pinned row.
        drag_tab("Alpha", "#arcla-pin-drop", {"favorite": False, "pinned": True})
        capture_screen(os.path.join(args.out, "window-dragged-tabs.png"))

        step("3. Double-clicking the toolbar strip maximises and restores, like a title bar")
        m.js("window.moveTo(100, 100)")
        time.sleep(0.4)
        mouse.click(point("#nav-bar", 0.55, 0.45), double=True)
        wait_state(MAXIMIZED, "double-click")
        mouse.click(point("#nav-bar", 0.55, 0.45), double=True)
        wait_state(NORMAL, "second double-click")

        step("4. Maximise, restore and minimise buttons")
        mouse.click(point("#nav-bar .titlebar-max"))
        wait_state(MAXIMIZED, "maximise button")
        capture_screen(os.path.join(args.out, "window-maximized.png"))
        restore = point("#nav-bar .titlebar-restore")
        assert restore and not point("#nav-bar .titlebar-max"), "restore button should replace maximise"
        mouse.click(restore)
        wait_state(NORMAL, "restore button")
        mouse.click(point("#nav-bar .titlebar-min"))
        wait_state(MINIMIZED, "minimise button")
        m.js("window.restore()")
        wait_state(NORMAL, "restore after minimise")

        step("5. The close button closes the window")
        m.js("window.focus()")
        time.sleep(0.5)
        mouse.click(point("#nav-bar .titlebar-close"))
        proc.wait(timeout=20)
    finally:
        close(proc, m, profile)
    print(f"window test passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
