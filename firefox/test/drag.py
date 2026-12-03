"""Drag and drop inside the browser window without the real mouse.

Mouse-down and moves are synthesized inside Firefox, which starts a drag session of its own
(no operating-system drag loop); dragover, drop and dragend are then sent the way Firefox's own
test suite sends them. The handlers that run are the real ones. Unlike window.py this needs
neither the pointer nor the window in front, so it can run while the PC is in use.
"""
import time

START = """
  const [x, y] = arguments;
  window._drag = { x, y };
  const mouse = (type, px, py) => window.synthesizeMouseEvent(type, px, py, { button: 0, clickCount: 1, buttons: type == "mouseup" ? 0 : 1 }, {});
  mouse("mousedown", x, y);
  mouse("mousemove", x + 6, y + 6);
  mouse("mousemove", x + 12, y + 12);
  const session = window.windowUtils.dragSession;
  if (!session) {
    mouse("mouseup", x + 12, y + 12);
    return false;
  }
  window._drag.session = session;
  return true;
"""

SEND = """
  const [type, x, y] = arguments;
  const d = window._drag;
  let target = document.elementFromPoint(x, y);
  const init = { bubbles: true, cancelable: true, view: window, clientX: x, clientY: y,
                 screenX: window.mozInnerScreenX + x, screenY: window.mozInnerScreenY + y,
                 dataTransfer: d.session.dataTransfer };
  if (d.copy) {
    // What the system says while Ctrl (Option on a Mac) is held: the browser's handlers go by it.
    d.session.dataTransfer.dropEffect = "copy";
  }
  if (target != d.over) {
    // As the browser does it: each of the two events names the other element.
    if (d.over?.isConnected) {
      window.windowUtils.dispatchDOMEventViaPresShellForTesting(d.over, new DragEvent("dragleave", { ...init, relatedTarget: target }));
    }
    // A handler may have hidden what was under the pointer; the function below crashes the browser
    // when handed an element that is not drawn, so look again.
    const old = d.over;
    target = document.elementFromPoint(x, y);
    window.windowUtils.dispatchDOMEventViaPresShellForTesting(target, new DragEvent("dragenter", { ...init, relatedTarget: old?.isConnected ? old : null }));
    d.over = target;
  }
  target = document.elementFromPoint(x, y);
  const event = new DragEvent(type, init);
  window.windowUtils.dispatchDOMEventViaPresShellForTesting(target, event);
  d.x = x; d.y = y;
  d.accepted = event.defaultPrevented;
  return { target: target.id || target.localName, accepted: event.defaultPrevented };
"""

END = """
  const d = window._drag;
  d.session.endDragSession(true, 0);
  // Releases the button the drag began with. Away from where the drag began: there it would make a
  // click, which a real drag does not (on a folder's name it closed the folder again).
  window.synthesizeMouseEvent("mouseup", window.innerWidth - 2, window.innerHeight - 2, { button: 0, clickCount: 1, buttons: 0 }, {});
  delete window._drag;
"""


class Drag:
    """with Drag(m, x, y) as d: d.to(x2, y2); ... ; d.drop() -- coordinates in CSS pixels of the browser window."""

    def __init__(self, m, x, y, copy=False):
        """copy: with the key held that makes a drag copy what it drags (Ctrl; Option on a Mac)."""
        self.m, self.x, self.y = m, x, y
        self.copy = copy
        self.dropped = False

    def __enter__(self):
        if not self.m.js(START, self.x, self.y):
            raise AssertionError(f"no drag started at {self.x}, {self.y}")
        if self.copy:
            self.m.js("window._drag.copy = true")
        self.x += 12
        self.y += 12
        self.last = self.m.js(SEND, "dragover", self.x, self.y)
        time.sleep(0.25)
        return self

    def to(self, x, y, steps=8, pause=0.03):
        x0, y0 = self.x, self.y
        for i in range(1, steps + 1):
            self.x, self.y = x0 + (x - x0) * i / steps, y0 + (y - y0) * i / steps
            self.last = self.m.js(SEND, "dragover", self.x, self.y)
            time.sleep(pause)
        time.sleep(0.3)
        return self.last

    def drop(self):
        self.last = self.m.js(SEND, "dragover", self.x, self.y)
        if self.last["accepted"]:
            self.m.js(SEND, "drop", self.x, self.y)
        self.dropped = True
        return self.last

    def __exit__(self, *exc):
        self.m.js(END)
        time.sleep(0.8)
