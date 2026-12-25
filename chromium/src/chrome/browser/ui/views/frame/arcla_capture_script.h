// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_CAPTURE_SCRIPT_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_CAPTURE_SCRIPT_H_

// Capture (arcla_capture.h), in the page while it is on, in Arcla's own
// script world (the page's scripts do not see it), in a closed shadow root
// over the whole page: the page dims, the pointer is a cross with Arc's tip
// beside it, the part of the page under the pointer is outlined; a drag
// marks out a part, a click takes the part outlined. Every press is kept from
// the page. When a part is chosen, Arcla's marks go, and once the page is
// drawn without them the part waits for the browser to take it.
inline constexpr char16_t kArclaCaptureStart[] = uR"js((() => {
  if (globalThis.__arclaCapture) {
    return true;
  }
  const doc = document;
  const host = doc.createElement('div');
  const fixed = 'all: initial !important; position: fixed !important;' +
      ' inset: 0 !important; z-index: 2147483647 !important;' +
      ' cursor: crosshair !important;';
  host.style.cssText = fixed + ' pointer-events: auto !important;';
  const root = host.attachShadow({mode: 'closed'});
  const shade = doc.createElement('div');
  shade.style.cssText = 'position: fixed; inset: 0;' +
      ' background: rgba(0, 0, 0, 0.3);';
  const box = doc.createElement('div');
  box.style.cssText = 'position: fixed; display: none;' +
      ' box-sizing: border-box; border: 1px solid rgba(255, 255, 255, 0.95);' +
      ' border-radius: 2px; box-shadow: 0 0 0 99999px rgba(0, 0, 0, 0.3);';
  const tip = doc.createElement('div');
  tip.textContent = 'Click or drag to capture a portion of this page';
  tip.style.cssText = 'position: fixed; display: none; padding: 5px 9px;' +
      ' border-radius: 7px; background: rgba(28, 28, 32, 0.92); color: #fff;' +
      ' font: 12px system-ui, "Segoe UI", sans-serif; white-space: nowrap;' +
      ' box-shadow: 0 6px 20px rgba(0, 0, 0, 0.3); pointer-events: none;';
  root.append(shade, box, tip);
  doc.documentElement.append(host);

  let on = true;
  let state = 'on';
  let part = null;
  let start = null;
  let dragging = false;
  let target = null;

  const swallow = e => {
    e.preventDefault();
    e.stopPropagation();
    e.stopImmediatePropagation();
  };
  // A part of the viewport, in its own pixels; null when nothing is left.
  const clip = (x, y, width, height) => {
    const left = Math.max(0, x);
    const top = Math.max(0, y);
    const right = Math.min(innerWidth, x + width);
    const bottom = Math.min(innerHeight, y + height);
    return right - left >= 4 && bottom - top >= 4 ?
        {x: left, y: top, width: right - left, height: bottom - top} :
        null;
  };
  const show = r => {
    if (!r) {
      box.style.display = 'none';
      shade.style.display = '';
      return;
    }
    shade.style.display = 'none';
    Object.assign(box.style, {
      display: 'block',
      left: r.x + 'px',
      top: r.y + 'px',
      width: r.width + 'px',
      height: r.height + 'px',
    });
  };
  // The part of the page under the pointer: not the page as a whole.
  const under = (x, y) => {
    host.style.cssText = fixed + ' pointer-events: none !important;';
    const el = doc.elementFromPoint(x, y);
    host.style.cssText = fixed + ' pointer-events: auto !important;';
    if (!el || el == doc.documentElement || el == doc.body || el == host) {
      return null;
    }
    const r = el.getBoundingClientRect();
    return clip(r.left, r.top, r.width, r.height);
  };
  const placeTip = (x, y) => {
    tip.style.display = dragging ? 'none' : 'block';
    const width = tip.offsetWidth;
    const height = tip.offsetHeight;
    tip.style.left = Math.max(4, Math.min(x + 14, innerWidth - width - 4)) + 'px';
    tip.style.top = Math.max(4, Math.min(y + 18, innerHeight - height - 4)) + 'px';
  };
  const stop = () => {
    if (!on) {
      return;
    }
    on = false;
    for (const [type, fn] of Object.entries(handlers)) {
      removeEventListener(type, fn, {capture: true});
    }
    host.remove();
  };
  const choose = r => {
    stop();
    // Taken once the page has been drawn without the marks.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      part = r;
      state = 'chosen';
    }));
  };
  const handlers = {
    pointermove: e => {
      swallow(e);
      if (!e.isTrusted) {
        return;
      }
      if (start && !(e.buttons & 1)) {
        // Let go where the page did not hear it.
        start = null;
        dragging = false;
      }
      if (start && !dragging &&
          Math.hypot(e.clientX - start.x, e.clientY - start.y) > 4) {
        dragging = true;
      }
      if (dragging) {
        const r = clip(Math.min(start.x, e.clientX), Math.min(start.y, e.clientY),
                       Math.abs(e.clientX - start.x), Math.abs(e.clientY - start.y));
        show(r || {x: start.x, y: start.y, width: 0, height: 0});
      } else {
        target = under(e.clientX, e.clientY);
        show(target);
      }
      placeTip(e.clientX, e.clientY);
    },
    pointerdown: e => {
      swallow(e);
      if (e.isTrusted && e.button == 0 && e.isPrimary) {
        start = {x: e.clientX, y: e.clientY};
        dragging = false;
        // Its release comes here even off the page.
        try {
          host.setPointerCapture(e.pointerId);
        } catch (error) {
        }
      }
    },
    pointerup: e => {
      swallow(e);
      if (!e.isTrusted || e.button != 0 || !start) {
        return;
      }
      const r = dragging ?
          clip(Math.min(start.x, e.clientX), Math.min(start.y, e.clientY),
               Math.abs(e.clientX - start.x), Math.abs(e.clientY - start.y)) :
          under(e.clientX, e.clientY);
      start = null;
      dragging = false;
      if (r) {
        choose(r);
      } else {
        target = under(e.clientX, e.clientY);
        show(target);
      }
    },
    keydown: e => {
      // Kept from the page, but the browser's own keys still work.
      e.stopPropagation();
      e.stopImmediatePropagation();
      if (e.isTrusted && e.key == 'Escape') {
        e.preventDefault();
        stop();
        state = 'ended';
      }
    },
  };
  // (The choosing is done with pointer events: held back, they hold back
  // the mouse events that would follow them too.)
  for (const type of ['mousemove', 'mousedown', 'mouseup', 'click',
                      'dblclick', 'auxclick', 'contextmenu', 'wheel']) {
    handlers[type] = swallow;
  }
  for (const type of ['keyup', 'keypress']) {
    handlers[type] = e => {
      e.stopPropagation();
      e.stopImmediatePropagation();
    };
  }
  for (const [type, fn] of Object.entries(handlers)) {
    addEventListener(type, fn, {capture: true, passive: false});
  }

  globalThis.__arclaCapture = {
    // 'on', 'ended' (Esc) or 'chosen' with the part, in the viewport's own
    // pixels, and how many of the screen's pixels one of them is.
    take() {
      return state == 'chosen' ?
          {state, ...part, ratio: devicePixelRatio} : {state};
    },
    end() {
      stop();
    },
  };
  return true;
})())js";

// {state, ...}, or null when Capture is not in this document (the page went
// elsewhere).
inline constexpr char16_t kArclaCaptureTake[] =
    u"globalThis.__arclaCapture ? globalThis.__arclaCapture.take() : null";

inline constexpr char16_t kArclaCaptureEnd[] =
    u"(() => { if (globalThis.__arclaCapture) {"
    u" globalThis.__arclaCapture.end(); delete globalThis.__arclaCapture; }"
    u" return true; })()";

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_CAPTURE_SCRIPT_H_
