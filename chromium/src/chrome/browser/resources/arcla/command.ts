// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The command bar's page (chrome://arcla/command.html): what is typed, the
// list of suggestions under it, and the keys that pick one. The browser
// (ArclaCommandHandler) makes the suggestions and opens what is chosen.

import {CommandHandlerRemote, CommandPageCallbackRouter, PageHandlerFactory} from './arcla.mojom-webui.js';
import type {Suggestion} from './arcla.mojom-webui.js';
import {followLook, setLookColour} from './look.js';

class CommandBar {
  readonly handler = new CommandHandlerRemote();
  private readonly router_ = new CommandPageCallbackRouter();
  private readonly box_ = document.querySelector<HTMLElement>('#box')!;
  private readonly input_ =
      document.querySelector<HTMLInputElement>('#input')!;
  private readonly go_ = document.querySelector<HTMLButtonElement>('#go')!;
  private readonly results_ = document.querySelector<HTMLElement>('#results')!;
  private list_: Suggestion[] = [];
  private selected_ = -1;
  private open_ = false;

  constructor() {
    PageHandlerFactory.getRemote().createCommandHandler(
        this.router_.$.bindNewPipeAndPassRemote(),
        this.handler.$.bindNewPipeAndPassReceiver());
    // In the space's colour; light or dark comes with the window's colour
    // mode, which the space's Appearance sets (so `mode` needs nothing here).
    this.router_.open.addListener(
        (centered: boolean, text: string, color: string, _mode: string) => {
          setLookColour(color);
          this.openBar(centered, text);
        });
    this.router_.place.addListener((x: number, y: number, width: number) => {
      const style = document.documentElement.style;
      style.setProperty('--box-x', `${x}px`);
      style.setProperty('--box-y', `${y}px`);
      style.setProperty('--box-width', `${width}px`);
    });
    this.router_.suggestionsChanged.addListener(
        (input: string, list: Suggestion[]) => {
          if (input === this.input_.value) {
            this.show_(list);
          }
        });

    this.input_.addEventListener('input', () => this.query_());
    this.input_.addEventListener('keydown', e => this.onKey_(e));
    this.go_.addEventListener('click', () => this.choose_(-1, false));
    // A click anywhere round the box closes the bar.
    document.addEventListener('mousedown', e => {
      if (!this.box_.contains(e.target as Node)) {
        e.preventDefault();
        this.dismiss_(true);
      }
    });
    // So does the keyboard going to the page or the sidebar (the browser
    // sees that: ArclaCommandBar::OnDidChangeFocus).
    new ResizeObserver(() => this.handler.setBoxHeight(
                           Math.ceil(this.box_.getBoundingClientRect().height)))
        .observe(this.box_);
    document.documentElement.setAttribute('mode', 'centered');
  }

  // Opens with `text`, all of it selected, and nothing listed yet.
  openBar(centered: boolean, text: string) {
    document.documentElement.setAttribute(
        'mode', centered ? 'centered' : 'anchored');
    this.open_ = true;
    this.input_.value = text;
    this.show_([]);
    this.go_.hidden = !text;
    this.input_.focus();
    this.input_.select();
  }

  private query_() {
    this.go_.hidden = !this.input_.value;
    this.handler.query(this.input_.value);
  }

  private show_(list: Suggestion[]) {
    this.list_ = list;
    this.selected_ = list.length ? 0 : -1;
    this.results_.replaceChildren(...list.map((s, i) => this.row_(s, i)));
    this.box_.setAttribute('aria-expanded', String(list.length > 0));
    this.markSelected_();
  }

  private row_(s: Suggestion, index: number): HTMLElement {
    const row = document.createElement('div');
    row.className = 'result';
    row.setAttribute('role', 'option');
    row.dataset['kind'] = s.kind;
    const inner = document.createElement('div');
    inner.className = 'inner';
    row.append(inner);

    if (s.kind === 'search' || s.kind === 'ai' || s.kind === 'action') {
      const icon = document.createElement('span');
      icon.className = 'icon mask';
      // One of Arc's menu actions: its own icon, in the text's colour.
      if (s.kind === 'action' && s.icon) {
        icon.style.maskImage = `url(${s.icon})`;
      }
      inner.append(icon);
    } else {
      const icon = document.createElement('img');
      icon.className = 'icon';
      icon.alt = '';
      icon.src = s.icon || 'icons/defaultFavicon.svg';
      icon.addEventListener('error', () => {
        icon.src = 'icons/defaultFavicon.svg';
      }, {once: true});
      inner.append(icon);
    }

    const title = document.createElement('span');
    title.className = 'title';
    for (const piece of s.title) {
      if (piece.bold) {
        const b = document.createElement('b');
        b.textContent = piece.text;
        title.append(b);
      } else {
        title.append(piece.text);
      }
    }
    inner.append(title);

    if (s.detail) {
      // A search and a page's address are after a dot; "Switch to Tab" is
      // right after the title.
      const afterSep = s.kind === 'search' || s.detailIsUrl;
      if (afterSep) {
        const sep = document.createElement('span');
        sep.className = 'sep';
        sep.textContent = '•';
        sep.setAttribute('aria-hidden', 'true');
        inner.append(sep);
      }
      const detail = document.createElement('span');
      detail.className = 'detail' + (afterSep ? ' after-sep' : '') +
          (s.detailIsUrl ? ' url' : '');
      detail.textContent = s.detail;
      inner.append(detail);
    }

    row.addEventListener('mousedown', e => e.preventDefault());
    row.addEventListener('click', e => this.choose_(index, e.altKey));
    row.addEventListener('mousemove', () => {
      if (this.selected_ !== index) {
        this.selected_ = index;
        this.markSelected_();
      }
    });
    return row;
  }

  private markSelected_() {
    [...this.results_.children].forEach(
        (row, i) => row.toggleAttribute('selected', i === this.selected_));
  }

  private onKey_(e: KeyboardEvent) {
    if (e.isComposing) {
      return;
    }
    switch (e.key) {
      case 'Escape':
        e.preventDefault();
        this.dismiss_(true);
        return;
      case 'Enter':
        e.preventDefault();
        this.choose_(this.selected_, e.altKey);
        return;
      case 'ArrowDown':
      case 'ArrowUp': {
        if (!this.list_.length) {
          return;
        }
        e.preventDefault();
        const n = this.list_.length;
        this.selected_ =
            (this.selected_ + (e.key === 'ArrowDown' ? 1 : n - 1)) % n;
        this.markSelected_();
        return;
      }
    }
  }

  private choose_(index: number, inNewTab: boolean) {
    const text = this.input_.value.trim();
    if (!text) {
      return;
    }
    this.open_ = false;
    this.handler.choose(this.input_.value, index, inNewTab);
  }

  private dismiss_(refocusPage: boolean) {
    if (!this.open_) {
      return;
    }
    this.open_ = false;
    this.handler.dismiss(refocusPage);
  }
}

followLook();
const bar = new CommandBar();
// For tests (chromium/test/command.py).
Object.assign(window, {arcla: {command: bar}});
