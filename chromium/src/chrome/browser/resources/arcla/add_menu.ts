// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The bottom row's "+" (docs/firefox-design.md, "Bottom row"), as in Arc: a
// menu over it of what can be made. New Space and New Folder; New Boost;
// New Split and New Tab. (Arc's New Easel is left out: Arcla has no Easels.)

import type {Boosts} from './boosts.js';
import type {Spaces} from './spaces.js';
import type {Top} from './top.js';

interface Item {
  id: string;
  label: string;
  keys?: string;
  // Greyed while it cannot be done.
  can?: () => boolean;
  run: () => void;
}

export class AddMenu {
  private readonly button_ =
      document.querySelector<HTMLButtonElement>('#arcla-add-space')!;
  private readonly menu_ = document.createElement('div');
  private readonly groups_: Item[][];

  constructor(top: Top, spaces: Spaces, boosts: Boosts) {
    this.groups_ = [
      [
        {id: 'space', label: 'New Space', run: () => spaces.newSpace()},
        {id: 'folder', label: 'New Folder', run: () => top.handler.newFolder()},
      ],
      [
        {
          id: 'boost',
          label: 'New Boost',
          can: () => boosts.canOpen,
          run: () => boosts.open(),
        },
      ],
      [
        {
          id: 'split',
          label: 'New Split',
          // Not a favorite, nor a tab already in a split.
          can: () => !document.querySelector('.fav[selected], .row[half][selected]'),
          run: () => top.handler.newSplit(),
        },
        {
          id: 'tab',
          label: 'New Tab',
          keys: 'Ctrl+T',
          run: () => top.handler.newTabBar(),
        },
      ],
    ];
    this.menu_.id = 'arcla-add-menu';
    this.menu_.popover = 'auto';
    this.menu_.setAttribute('role', 'menu');
    this.menu_.addEventListener('keydown', e => this.onKey_(e));
    document.body.append(this.menu_);
    this.button_.title = 'New';
    this.button_.setAttribute('aria-label', 'New');
    this.button_.setAttribute('aria-haspopup', 'menu');
    // (A press while it is open closes it, as the popover does by itself;
    // the click after must not open it again.)
    let wasOpen = false;
    this.button_.addEventListener('pointerdown', () => {
      wasOpen = this.menu_.matches(':popover-open');
    });
    this.button_.addEventListener('click', () => {
      if (!wasOpen) {
        this.open();
      }
      wasOpen = false;
    });
  }

  open() {
    const rows: HTMLElement[] = [];
    this.groups_.forEach((group, index) => {
      if (index) {
        const line = document.createElement('div');
        line.className = 'sep';
        line.setAttribute('role', 'separator');
        rows.push(line);
      }
      for (const item of group) {
        rows.push(this.row_(item));
      }
    });
    this.menu_.replaceChildren(...rows);
    // Over the button, its right edge at the button's.
    const r = this.button_.getBoundingClientRect();
    this.menu_.style.right = `${Math.round(innerWidth - r.right)}px`;
    this.menu_.style.bottom = `${Math.round(innerHeight - r.top + 6)}px`;
    this.menu_.showPopover();
    this.menu_.querySelector<HTMLElement>('.item:not([aria-disabled])')?.focus();
  }

  close() {
    if (this.menu_.matches(':popover-open')) {
      this.menu_.hidePopover();
    }
  }

  private row_(item: Item): HTMLElement {
    const row = document.createElement('div');
    row.className = 'item';
    row.dataset['item'] = item.id;
    row.setAttribute('role', 'menuitem');
    row.tabIndex = -1;
    const icon = document.createElement('span');
    icon.className = 'icon';
    const label = document.createElement('span');
    label.className = 'label';
    label.textContent = item.label;
    row.append(icon, label);
    if (item.keys) {
      const keys = document.createElement('span');
      keys.className = 'keys';
      keys.textContent = item.keys;
      row.append(keys);
    }
    const enabled = !item.can || item.can();
    if (!enabled) {
      row.setAttribute('aria-disabled', 'true');
    }
    row.addEventListener('mouseenter', () => {
      if (enabled) {
        row.focus();
      }
    });
    row.addEventListener('click', () => {
      if (enabled) {
        this.close();
        item.run();
      }
    });
    return row;
  }

  // Up and Down between the lines that can be chosen, Enter or Space to
  // choose (Esc closes it: the popover's own).
  private onKey_(e: KeyboardEvent) {
    const items = [...this.menu_.querySelectorAll<HTMLElement>(
        '.item:not([aria-disabled])')];
    const at = items.indexOf(document.activeElement as HTMLElement);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const step = e.key === 'ArrowDown' ? 1 : -1;
      const next = at < 0 ? (step > 0 ? 0 : items.length - 1) :
                            (at + step + items.length) % items.length;
      items[next]?.focus();
    } else if ((e.key === 'Enter' || e.key === ' ') && at >= 0) {
      e.preventDefault();
      items[at]!.click();
    }
  }
}
