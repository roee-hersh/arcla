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
        this.handler_.choose('', this.picked_());
      }
    });
  }

  // The tick boxes that are ticked.
  private picked_(): string[] {
    return [...this.card_.querySelectorAll<HTMLInputElement>('.pick input')]
        .filter(box => box.checked && !box.disabled)
        .map(box => box.dataset['pick']!);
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
    const children: HTMLElement[] = [];
    if (sheet.logo) {
      children.push(make('div', 'logo'));
    }
    children.push(title);
    if (sheet.percent >= 0) {
      // (Kept from the sheet before, so the bar moves rather than jumps.)
      const bar = this.card_.querySelector<HTMLElement>('.prog.far') ??
          make('div', 'prog far');
      if (!bar.firstElementChild) {
        bar.append(make('i', ''));
      }
      (bar.firstElementChild as HTMLElement).style.width = `${sheet.percent}%`;
      children.push(bar);
    }
    for (const step of sheet.steps) {
      const row = make('div', `st ${step.kind}`);
      row.append(make('span', 'mark'), make('span', 'txt', step.text));
      children.push(row);
      if (step.note) {
        children.push(make('p', 'note', step.note));
      }
    }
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
    const boxes: HTMLInputElement[] = [];
    for (const item of sheet.items) {
      if (item.section) {
        children.push(make('div', 'sec', item.section));
      }
      const row = make(item.pick ? 'label' : 'div', item.pick ? 'pick' : 'item');
      if (item.pick) {
        const box = document.createElement('input');
        box.type = 'checkbox';
        box.checked = item.checked;
        box.disabled = item.disabled;
        box.dataset['pick'] = item.pick;
        boxes.push(box);
        row.append(box);
      }
      const colour = COLOURS.find(c => c.id === item.swatch);
      const rgb = /^\d{1,3},\d{1,3},\d{1,3}$/.test(item.rgb) ? item.rgb : '';
      if (colour || rgb || item.swatch === 'none') {
        const swatch = make('span', 'sw');
        if (colour) {
          swatch.style.background = swatchOf(colour);
        } else if (rgb) {
          swatch.style.background = `rgb(${rgb})`;
        }
        row.append(swatch);
      }
      row.append(make('span', 'name', item.name), make('span', 'cnt', item.count));
      children.push(row);
    }
    sheet.paragraphs.forEach((text, i) => {
      children.push(make('p', '', text));
      if (i === 0 && sheet.bullets.length) {
        const list = make('ul', '');
        for (const bullet of sheet.bullets) {
          list.append(make('li', bullet.minus ? 'minus' : '', bullet.text));
        }
        children.push(list);
      }
    });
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
        button.addEventListener(
            'click', () => this.handler_.choose(b.id, this.picked_()));
        buttons.append(button);
      }
      children.push(buttons);
      if (sheet.needsPick) {
        const main = buttons.querySelector<HTMLButtonElement>('button.pri');
        const update = () => {
          if (main) {
            main.disabled = !boxes.some(box => box.checked && !box.disabled);
          }
        };
        boxes.forEach(box => box.addEventListener('change', update));
        update();
      }
    }
    this.card_.replaceChildren(...children);
    const first =
        this.card_.querySelector<HTMLElement>('button.pri:not(:disabled)') ??
        this.card_.querySelector<HTMLElement>('button') ?? this.card_;
    first.focus();
    document.documentElement.toggleAttribute('arcla-sheet-ready', true);
  }
}

followLook();
new Sheet();
