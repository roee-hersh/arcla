// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_ZAP_SCRIPT_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_ZAP_SCRIPT_H_

// Zap (docs/firefox-design.md, "Boosts"), in the page while it is on, in
// Arcla's own script world (the page's scripts do not see it): the outline
// of what is under the pointer and the bar that says what to do, both in a
// closed shadow root so the page's styles cannot hide or move them; every
// press is kept from the page; a click picks an element and its selector
// waits for the browser to take it. The Firefox build's
// arcla-boosts-child.sys.mjs, with the bar (there a part of the window).
// Styles are set through the style object, not attributes, so a page's
// Content-Security-Policy does not stop them.
inline constexpr char16_t kArclaZapStart[] = uR"js((() => {
  if (globalThis.__arclaZap) {
    return true;
  }
  const doc = document;
  const ID = 'arcla-zap-outline';
  const host = doc.createElement('div');
  host.id = ID;
  host.style.cssText = 'all: initial !important; position: fixed !important;' +
      ' inset: 0 !important; pointer-events: none !important;' +
      ' z-index: 2147483647 !important;';
  const root = host.attachShadow({mode: 'closed'});
  const box = doc.createElement('div');
  box.style.cssText = 'position: fixed; display: none; box-sizing: border-box;' +
      ' pointer-events: none; border: 2px solid #ff3b6b; border-radius: 3px;' +
      ' background: rgba(255, 59, 107, 0.18);' +
      ' box-shadow: 0 0 0 99999px rgba(0, 0, 0, 0.08);' +
      ' transition: all 60ms linear;';
  const bar = doc.createElement('div');
  bar.style.cssText = 'position: fixed; top: 12px; left: 50%;' +
      ' transform: translateX(-50%); display: flex; align-items: center;' +
      ' gap: 10px; padding: 6px 6px 6px 12px; border-radius: 10px;' +
      ' background: rgba(28, 28, 32, 0.92); color: #fff;' +
      ' font: 13px system-ui, "Segoe UI", sans-serif; white-space: nowrap;' +
      ' box-shadow: 0 8px 28px rgba(0, 0, 0, 0.3); pointer-events: auto;' +
      ' cursor: default; user-select: none;';
  const NS = 'http://www.w3.org/2000/svg';
  const bolt = doc.createElementNS(NS, 'svg');
  bolt.setAttribute('viewBox', '0 0 16 16');
  bolt.style.cssText = 'flex: none; width: 14px; height: 14px; fill: #ff3b6b;';
  const path = doc.createElementNS(NS, 'path');
  path.setAttribute('d', 'M9.2 1 3 9.1h4.3L6.4 15l6.6-8.6H8.6z');
  bolt.append(path);
  const text = doc.createElement('span');
  text.textContent = 'Click anything on the page to remove it.';
  const count = doc.createElement('span');
  count.style.cssText = 'color: rgba(255, 255, 255, 0.6); display: none;';
  const done = doc.createElement('span');
  done.textContent = 'Done';
  done.setAttribute('role', 'button');
  done.style.cssText = 'display: inline-flex; align-items: center;' +
      ' height: 26px; padding: 0 12px; border-radius: 7px; background: #fff;' +
      ' color: #1d1d1f; font-weight: 600;';
  bar.append(bolt, text, count, done);
  root.append(box, bar);
  doc.documentElement.append(host);

  let target = null;
  let picks = [];
  let picked = 0;
  let ended = false;
  let on = true;

  const swallow = e => {
    e.preventDefault();
    e.stopPropagation();
    e.stopImmediatePropagation();
  };
  // The element under the pointer that a zap would remove: not the page
  // itself, not the outline or the bar.
  const candidate = e => {
    let el = e.target;
    if (!el || el.nodeType != 1) {
      el = el && el.parentElement;
    }
    if (!el || el == doc.documentElement || el == doc.body || el == host) {
      return null;
    }
    return el;
  };
  const place = () => {
    const r = target && target.isConnected ? target.getBoundingClientRect() :
                                             null;
    if (!r || (!r.width && !r.height)) {
      box.style.display = 'none';
      return;
    }
    Object.assign(box.style, {
      display: 'block',
      left: r.left + 'px',
      top: r.top + 'px',
      width: r.width + 'px',
      height: r.height + 'px',
    });
  };
  const hover = e => {
    if (!e.isTrusted) {
      return;
    }
    target = candidate(e);
    place();
  };
  // A selector for one element that is likely to find it again on the next
  // visit: its id when that looks stable, else a short path of tags, classes
  // and positions up from it until the path is unique.
  const selectorFor = el => {
    const esc = s => CSS.escape(s);
    const stable = s =>
        /^[A-Za-z_][\w-]*$/.test(s) && !/\d{4,}/.test(s) && s.length <= 48;
    const unique = sel => {
      try {
        return doc.querySelectorAll(sel).length == 1 &&
            doc.querySelector(sel) == el;
      } catch (e) {
        return false;
      }
    };
    const idOf = node =>
        typeof node.id == 'string' && node.id && stable(node.id) ?
        '#' + esc(node.id) :
        '';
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
      part += classes.map(c => '.' + esc(c)).join('');
      const parent = node.parentElement;
      if (parent) {
        const same =
            [...parent.children].filter(c => c.localName == node.localName);
        if (same.length > 1 &&
            parent.querySelectorAll(':scope > ' + part).length > 1) {
          part += `:nth-of-type(${same.indexOf(node) + 1})`;
        }
      }
      parts.unshift(part);
      const sel = parts.join(' > ');
      if (parts.length >= 2 && unique(sel)) {
        return sel;
      }
      if (parts.length > 12) {
        return null;
      }
    }
    const sel = parts.join(' > ');
    return unique(sel) ? sel : null;
  };
  const end = () => {
    if (!on) {
      return;
    }
    on = false;
    ended = true;
    for (const [type, fn] of Object.entries(handlers)) {
      removeEventListener(type, fn, {capture: true});
    }
    removeEventListener('scroll', place, {capture: true});
    host.remove();
  };
  const pick = e => {
    swallow(e);
    if (!e.isTrusted || e.button != 0) {
      return;
    }
    if (e.target == host) {
      // On the bar: only Done does something.
      const at = root.elementFromPoint(e.clientX, e.clientY);
      if (at == done) {
        end();
      }
      return;
    }
    const el = candidate(e) || target;
    const selector = el && selectorFor(el);
    if (!selector || picks.length >= 50) {
      return;
    }
    target = null;
    place();
    picks.push(selector);
    picked++;
    count.textContent = `${picked} zapped`;
    count.style.display = '';
  };
  const handlers = {
    mousemove: hover,
    mouseover: hover,
    click: pick,
    keydown: e => {
      if (e.isTrusted && e.key == 'Escape') {
        swallow(e);
        end();
      }
    },
  };
  // Every press is kept from the page while zapping, so a click never
  // follows a link or a button.
  for (const type of ['mousedown', 'mouseup', 'pointerdown', 'pointerup',
                      'auxclick', 'dblclick', 'contextmenu']) {
    handlers[type] = swallow;
  }
  for (const [type, fn] of Object.entries(handlers)) {
    addEventListener(type, fn, {capture: true});
  }
  addEventListener('scroll', place, {capture: true, passive: true});

  globalThis.__arclaZap = {
    // What was picked since the last time, and whether Zap was ended here.
    take() {
      const taken = picks;
      picks = [];
      return {ended, picks: taken};
    },
    end,
  };
  return true;
})())js";

// What was picked since the last time: {ended, picks}, or null when Zap is
// not in this document (the page went elsewhere).
inline constexpr char16_t kArclaZapTake[] =
    u"globalThis.__arclaZap ? globalThis.__arclaZap.take() : null";

inline constexpr char16_t kArclaZapEnd[] =
    u"(() => { if (globalThis.__arclaZap) { globalThis.__arclaZap.end();"
    u" delete globalThis.__arclaZap; } return true; })()";

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_ZAP_SCRIPT_H_
