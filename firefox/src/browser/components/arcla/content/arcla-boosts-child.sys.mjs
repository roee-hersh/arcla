/* Boosts' window actor (docs/firefox-design.md, "Boosts"). The child half runs in a web page only while
 * Zap is on: it outlines the element under the pointer and, on a real click, sends its selector to the
 * parent. Nothing else of the page is read or sent, and nothing runs when Zap is off.
 *
 * Both halves are in this file: Firefox loads it in the page's process for the child and in the
 * browser's process for the parent. */

export class ArclaBoostsParent extends JSWindowActorParent {
  receiveMessage(msg) {
    const browser = this.browsingContext.top?.embedderElement;
    if (!browser || !["zapped", "zap-ended"].includes(msg.name)) {
      return;
    }
    // The window whose card started Zap handles it (arcla.js, "Boosts").
    browser.ownerDocument?.defaultView?.Arcla?.boostsFromPage?.(browser, msg.name, msg.data, this.manager);
  }
}

const OUTLINE_ID = "arcla-zap-outline";

export class ArclaBoostsChild extends JSWindowActorChild {
  receiveMessage(msg) {
    if (msg.name == "zap-start") {
      this.start();
    } else if (msg.name == "zap-stop") {
      this.stop();
    } else if (msg.name == "zap-count") {
      // How many elements a selector matches here, for the card's list (0: gone from this page).
      try {
        return this.document.querySelectorAll(String(msg.data)).length;
      } catch (e) {
        return 0;
      }
    }
    return null;
  }

  didDestroy() {
    this.stop();
  }

  start() {
    if (this.on) {
      return;
    }
    this.on = true;
    const win = this.contentWindow;
    const doc = this.document;
    // The outline lives in a closed shadow root, so the page's own styles cannot hide or move it.
    const host = doc.createElement("div");
    host.id = OUTLINE_ID;
    host.setAttribute(
      "style",
      "all: initial !important; position: fixed !important; inset: 0 !important; pointer-events: none !important; z-index: 2147483647 !important;"
    );
    const root = host.attachShadow({ mode: "closed" });
    this.box = doc.createElement("div");
    this.box.setAttribute(
      "style",
      "position: fixed; display: none; box-sizing: border-box; pointer-events: none; border: 2px solid #ff3b6b; border-radius: 3px; background: rgba(255, 59, 107, 0.18); box-shadow: 0 0 0 99999px rgba(0, 0, 0, 0.08); transition: all 60ms linear;"
    );
    root.append(this.box);
    doc.documentElement.append(host);
    this.host = host;
    this.target = null;

    this.handlers = {
      mousemove: e => this.hover(e),
      mouseover: e => this.hover(e),
      click: e => this.pick(e),
      keydown: e => {
        if (e.isTrusted && e.key == "Escape") {
          this.swallow(e);
          this.sendAsyncMessage("zap-ended");
          this.stop();
        }
      },
    };
    // Every press is kept from the page while zapping, so a click never follows a link or a button.
    for (const t of ["mousedown", "mouseup", "pointerdown", "pointerup", "auxclick", "dblclick", "contextmenu"]) {
      this.handlers[t] = e => this.swallow(e);
    }
    for (const [type, fn] of Object.entries(this.handlers)) {
      win.addEventListener(type, fn, { capture: true });
    }
    win.addEventListener("scroll", (this.onScroll = () => this.place()), { capture: true, passive: true });
  }

  stop() {
    if (!this.on) {
      return;
    }
    this.on = false;
    try {
      const win = this.contentWindow;
      for (const [type, fn] of Object.entries(this.handlers || {})) {
        win?.removeEventListener(type, fn, { capture: true });
      }
      win?.removeEventListener("scroll", this.onScroll, { capture: true });
      this.host?.remove();
    } catch (e) {
      // The page is going away.
    }
    this.host = this.box = this.target = null;
  }

  swallow(e) {
    e.preventDefault();
    e.stopPropagation();
    e.stopImmediatePropagation();
  }

  // The element under the pointer that a zap would remove: not the page itself, not the outline.
  candidate(e) {
    let el = e.target;
    if (!el || el.nodeType != 1) {
      el = el?.parentElement;
    }
    const doc = this.document;
    if (!el || el == doc.documentElement || el == doc.body || el.id == OUTLINE_ID) {
      return null;
    }
    return el;
  }

  hover(e) {
    if (!e.isTrusted) {
      return;
    }
    this.target = this.candidate(e);
    this.place();
  }

  place() {
    if (!this.box) {
      return;
    }
    const r = this.target?.isConnected ? this.target.getBoundingClientRect() : null;
    if (!r || (!r.width && !r.height)) {
      this.box.style.display = "none";
      return;
    }
    Object.assign(this.box.style, {
      display: "block",
      left: r.left + "px",
      top: r.top + "px",
      width: r.width + "px",
      height: r.height + "px",
    });
  }

  pick(e) {
    this.swallow(e);
    if (!e.isTrusted || e.button != 0) {
      return;
    }
    const el = this.candidate(e) || this.target;
    const selector = el && this.selectorFor(el);
    if (!selector) {
      return;
    }
    this.target = null;
    this.place();
    this.sendAsyncMessage("zapped", { selector });
  }

  /* A selector for one element that is likely to find it again on the next visit: its id when that looks
   * stable, else a short path of tags, classes and positions up from it until the path is unique. */
  selectorFor(el) {
    const doc = this.document;
    const esc = s => this.contentWindow.CSS.escape(s);
    const stable = s => /^[A-Za-z_][\w-]*$/.test(s) && !/\d{4,}/.test(s) && s.length <= 48;
    const unique = sel => {
      try {
        return doc.querySelectorAll(sel).length == 1 && doc.querySelector(sel) == el;
      } catch (e) {
        return false;
      }
    };
    const idOf = node => (node.id && stable(node.id) ? "#" + esc(node.id) : "");
    if (idOf(el) && unique(idOf(el))) {
      return idOf(el);
    }
    const parts = [];
    for (let node = el; node && node.nodeType == 1; node = node.parentElement) {
      if (node == doc.body || node == doc.documentElement) {
        parts.unshift(node.localName);
        break;
      }
      const id = idOf(node);
      if (id && doc.querySelectorAll(id).length == 1) {
        parts.unshift(id);
        break;
      }
      let part = esc(node.localName);
      const classes = [...node.classList].filter(stable).slice(0, 2);
      part += classes.map(c => "." + esc(c)).join("");
      const parent = node.parentElement;
      if (parent) {
        const same = [...parent.children].filter(c => c.localName == node.localName);
        if (same.length > 1 && parent.querySelectorAll(":scope > " + part).length > 1) {
          part += `:nth-of-type(${same.indexOf(node) + 1})`;
        }
      }
      parts.unshift(part);
      const sel = parts.join(" > ");
      if (parts.length >= 2 && unique(sel)) {
        return sel;
      }
      if (parts.length > 12) {
        return null;
      }
    }
    const sel = parts.join(" > ");
    return unique(sel) ? sel : null;
  }
}
