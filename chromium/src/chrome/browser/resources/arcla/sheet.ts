// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// A sheet over the window (docs/firefox-design.md, "Spaces file" and "Import
// from Arc"; the Firefox build's openArcSheet): the browser says what it
// shows, and gets the button chosen. Everything from the browser is shown as
// text.

import {PageHandlerFactory, SheetHandlerRemote, SheetPageCallbackRouter} from './arcla.mojom-webui.js';
import type {SheetContent} from './arcla.mojom-webui.js';
import {ShortcutEditor} from './keys.js';
import {COLOURS, followLook, setLookColour, swatchOf} from './look.js';

function make(tag: string, cls: string, text = ''): HTMLElement {
  const node = document.createElement(tag);
  if (cls) {
    node.className = cls;
  }
  if (text) {
    node.textContent = text;
  }
  return node;
}

class Sheet {
  private readonly handler_ = new SheetHandlerRemote();
  private readonly router_ = new SheetPageCallbackRouter();
  private readonly card_ = document.querySelector<HTMLElement>('#arcla-arc')!;
  private readonly keys_: ShortcutEditor;

  constructor() {
    PageHandlerFactory.getRemote().createSheetHandler(
        this.router_.$.bindNewPipeAndPassRemote(),
        this.handler_.$.bindNewPipeAndPassReceiver());
    this.keys_ = new ShortcutEditor(this.handler_, this.router_);
    this.router_.show.addListener((sheet: SheetContent) => this.show_(sheet));
    document.addEventListener('keydown', e => {
      // (The shortcut editor has its own Esc.)
      if (e.key === 'Escape' && !this.card_.hidden) {
        e.preventDefault();
        this.handler_.choose('');
      }
    });
  }

  private show_(sheet: SheetContent) {
    // Closed: nothing is left for the next sheet to open on.
    this.keys_.hide();
    this.card_.hidden = !sheet.title;
    if (!sheet.title) {
      this.card_.replaceChildren();
      return;
    }
    setLookColour(sheet.color);
    const title = make('h2', '', sheet.title);
    title.id = 'arcla-sheet-title';
    const children: HTMLElement[] = [title];
    if (sheet.statusKind) {
      const status = make('div', `st ${sheet.statusKind}`);
      status.append(make('span', 'mark'), make('span', 'txt', sheet.statusText));
      children.push(status);
    }
    if (sheet.file) {
      children.push(make('p', 'file', sheet.file));
    }
    if (sheet.section) {
      children.push(make('div', 'sec', sheet.section));
    }
    for (const item of sheet.items) {
      const row = make('div', 'item');
      const colour = COLOURS.find(c => c.id === item.swatch);
      if (colour) {
        const swatch = make('span', 'sw');
        swatch.style.background = swatchOf(colour);
        row.append(swatch);
      }
      row.append(make('span', 'name', item.name), make('span', 'cnt', item.count));
      children.push(row);
    }
    for (const text of sheet.paragraphs) {
      children.push(make('p', '', text));
    }
    for (const text of sheet.notes) {
      children.push(make('p', 'note', text));
    }
    if (sheet.busy) {
      const bar = make('div', 'prog');
      bar.append(make('i', ''));
      children.push(bar);
    }
    if (sheet.buttons.length) {
      const buttons = make('div', 'btns');
      for (const b of sheet.buttons) {
        const button = make('button', b.primary ? 'pri' : '', b.label);
        button.dataset['id'] = b.id;
        button.addEventListener('click', () => this.handler_.choose(b.id));
        buttons.append(button);
      }
      children.push(buttons);
    }
    this.card_.replaceChildren(...children);
    const first = this.card_.querySelector<HTMLElement>('button.pri') ??
        this.card_.querySelector<HTMLElement>('button') ?? this.card_;
    first.focus();
    document.documentElement.toggleAttribute('arcla-sheet-ready', true);
  }
}

followLook();
new Sheet();
