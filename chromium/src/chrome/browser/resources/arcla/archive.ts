// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The Archive in the sidebar (docs/firefox-design.md, "Auto-archive"; the
// Firefox build's buildArchiveView and renderArchive). Opened from the box in
// the bottom row, it takes the place of the space's name and rows; the pill
// and the favorites stay. The list comes from the browser (ArchiveChanged).

import type {ArchivedTab} from './arcla.mojom-webui.js';
import type {Spaces} from './spaces.js';
import type {Top} from './top.js';

export class Archive {
  private tabs_: ArchivedTab[] = [];
  private scope_: 'space'|'all' = 'space';
  private query_ = '';
  private readonly top_: Top;
  private readonly spaces_: Spaces;
  private readonly sidebar_ = document.querySelector<HTMLElement>('#sidebar')!;
  private readonly button_ =
      document.querySelector<HTMLElement>('#arcla-archive-btn')!;
  private readonly view_: HTMLElement;
  private readonly search_: HTMLInputElement;
  private readonly scopes_: HTMLElement;
  private readonly list_: HTMLElement;
  // Called as the Archive opens, so that the Downloads close.
  onOpen: () => void = () => {};

  constructor(top: Top, spaces: Spaces) {
    this.top_ = top;
    this.spaces_ = spaces;
    // A private window has no Archive: the browser sends none, and the
    // button is not shown (its place stays).
    this.button_.toggleAttribute('unavailable', true);
    top.onArchive = tabs => {
      this.tabs_ = tabs;
      this.button_.toggleAttribute('unavailable', false);
      this.render_();
    };
    this.button_.addEventListener('click', () => this.toggle(!this.isOpen));

    this.view_ = document.createElement('div');
    this.view_.id = 'arcla-archive';
    this.view_.hidden = true;
    const head = document.createElement('div');
    head.className = 'head';
    const back = document.createElement('button');
    back.id = 'arcla-archive-back';
    back.className = 'arcla-icon-btn small';
    back.title = 'Back to tabs';
    back.setAttribute('aria-label', 'Back to tabs');
    back.addEventListener('click', () => this.toggle(false));
    const title = document.createElement('span');
    title.className = 'title';
    title.textContent = 'Archive';
    head.append(back, title);

    const search = document.createElement('div');
    search.className = 'search';
    this.search_ = document.createElement('input');
    this.search_.id = 'arcla-archive-search';
    this.search_.type = 'search';
    this.search_.placeholder = 'Search the Archive';
    this.search_.addEventListener('input', () => {
      this.query_ = this.search_.value;
      this.render_();
    });
    search.append(this.search_);

    this.scopes_ = document.createElement('div');
    this.scopes_.className = 'seg';
    for (const [scope, text] of [['space', ''], ['all', 'All spaces']] as
         const) {
      const b = document.createElement('button');
      b.dataset['scope'] = scope;
      b.textContent = text;
      b.addEventListener('click', () => {
        this.scope_ = scope;
        this.render_();
      });
      this.scopes_.append(b);
    }

    this.list_ = document.createElement('div');
    this.list_.id = 'arcla-archive-list';
    this.view_.append(head, search, this.scopes_, this.list_);
    this.view_.addEventListener('keydown', e => {
      if (e.key === 'Escape') {
        e.preventDefault();
        this.toggle(false);
      }
    });
    document.querySelector('#rows')!.before(this.view_);
  }

  get isOpen(): boolean {
    return !this.view_.hidden;
  }

  toggle(open: boolean) {
    if (this.button_.hasAttribute('unavailable')) {
      open = false;
    }
    if (open) {
      this.onOpen();
    }
    this.view_.hidden = !open;
    this.sidebar_.toggleAttribute('arcla-archive', open);
    this.button_.toggleAttribute('open', open);
    if (open) {
      this.query_ = this.search_.value = '';
      this.render_();
      this.search_.focus();
    }
  }

  // The space's name changed, or the window went to another space.
  spacesChanged() {
    this.render_();
  }

  // Today, Yesterday, then the weekday and the date (and the year when it is
  // not this one).
  private dayLabel_(at: number): string {
    const day = (d: Date) =>
        new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const today = day(new Date());
    const that = day(new Date(at));
    if (that === today) {
      return 'Today';
    }
    if (that === day(new Date(today - 12 * 36e5))) {
      return 'Yesterday';
    }
    const options: Intl.DateTimeFormatOptions =
        {weekday: 'long', day: 'numeric', month: 'long'};
    if (new Date(at).getFullYear() !== new Date().getFullYear()) {
      options.year = 'numeric';
    }
    return new Date(at).toLocaleDateString(undefined, options);
  }

  // What is shown now: its scope and the search (every word, in the title or
  // the address), newest first.
  private shown_(): ArchivedTab[] {
    const words =
        this.query_.toLocaleLowerCase().split(/\s+/).filter(w => w.length);
    const here = this.spaces_.activeId;
    return this.tabs_.filter(
        t => (this.scope_ === 'all' || t.space === here) &&
            words.every(
                w => t.title.toLocaleLowerCase().includes(w) ||
                    t.url.toLocaleLowerCase().includes(w)));
  }

  private render_() {
    if (!this.isOpen) {
      return;
    }
    for (const b of this.scopes_.querySelectorAll<HTMLElement>('button')) {
      if (b.dataset['scope'] === 'space') {
        b.textContent = this.spaces_.active?.name ?? '';
      }
      b.classList.toggle('sel', b.dataset['scope'] === this.scope_);
    }
    const shown = this.shown_();
    const nodes: HTMLElement[] = [];
    let day = '';
    for (const t of shown) {
      const label = this.dayLabel_(t.at);
      if (label !== day) {
        day = label;
        const heading = document.createElement('div');
        heading.className = 'day';
        heading.textContent = label;
        nodes.push(heading);
      }
      const row = document.createElement('div');
      row.className = 'row';
      row.dataset['id'] = t.id;
      row.title = `${t.title}\n${t.url}`;
      row.addEventListener('click', () => this.top_.handler.openArchived(t.id));
      const icon = document.createElement('img');
      icon.className = 'icon';
      icon.alt = '';
      icon.src = 'chrome://favicon2/?size=16&scaleFactor=1x&pageUrl=' +
          encodeURIComponent(t.url) + '&allowGoogleServerFallback=0';
      const text = document.createElement('span');
      text.className = 'label';
      text.textContent = t.title;
      const end = document.createElement('span');
      if (this.scope_ === 'all') {
        const space = this.spaces_.spaces.find(s => s.id === t.space);
        end.className = 'space';
        end.textContent = space ?
            (space.icon ? `${space.icon} ${space.name}` : space.name) :
            t.spaceName;
      } else {
        end.className = 'when';
        end.textContent = new Date(t.at).toLocaleTimeString(
            [], {hour: '2-digit', minute: '2-digit'});
      }
      const remove = document.createElement('button');
      remove.className = 'remove';
      remove.title = 'Remove from the Archive';
      remove.setAttribute('aria-label', 'Remove from the Archive');
      remove.addEventListener('click', e => {
        e.stopPropagation();
        this.top_.handler.removeArchived(t.id);
      });
      row.append(icon, text, end, remove);
      nodes.push(row);
    }
    if (!shown.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent =
          this.query_ ? 'Nothing archived matches' : 'Nothing archived yet';
      nodes.push(empty);
    }
    this.list_.replaceChildren(...nodes);
  }
}
