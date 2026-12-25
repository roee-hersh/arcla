// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The Downloads in the sidebar, as in Arc (its "View Downloads" pane and its
// sidebar download cells): a button in the bottom row once there is a
// download, with a ring that fills while files come in; it opens the list in
// the place of the space's name and rows, as the Archive does. Newest first,
// "Filter Downloads"; a row shows the file's own icon, its name, and what kind
// of file it is and where it came from (its speed while it comes in). A click
// opens the file (on one coming in: it opens when it is done), the magnifier
// shows it in Finder, and the file can be dragged out of the window, to
// Finder or another app. The list comes from the browser (DownloadsChanged).

import type {DownloadRow} from './arcla.mojom-webui.js';
import {isMac} from './platform.js';
import type {Top} from './top.js';

// Arc's words for a kind of file (its "sidebar download cell file type
// copy"), by the end of the name; others: the end itself, in capitals.
const KINDS: Array<[RegExp, string]> = [
  [/\.zip$/i, 'Zip Archive'],
  [/\.(tar|gz|tgz|bz2|xz|7z|rar)$/i, 'Archive'],
  [/\.(mp3|m4a|wav|aac|flac|ogg|opus)$/i, 'Audio'],
  [/\.(mp4|mov|m4v|webm|mkv|avi)$/i, 'Movie'],
  [/\.pdf$/i, 'PDF'],
  [/\.(dmg|iso|img)$/i, 'Disk Image'],
  [/\.(png|jpe?g|gif|webp|heic|svg|bmp|tiff?|avif)$/i, 'Image'],
];

export function kindOf(name: string): string {
  for (const [test, kind] of KINDS) {
    if (test.test(name)) {
      return kind;
    }
  }
  const dot = name.lastIndexOf('.');
  return dot > 0 && dot < name.length - 1 ?
      `${name.slice(dot + 1).toUpperCase()} File` :
      'File';
}

// 1.2 MB, 340 KB: as Finder counts (1,000 to a kilobyte).
export function bytesText(n: number): string {
  const units = ['bytes', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  while (n >= 1000 && i < units.length - 1) {
    n /= 1000;
    i++;
  }
  return i === 0 ? `${n} bytes` :
                   `${n >= 100 ? Math.round(n) : n.toFixed(1)} ${units[i]}`;
}

// The line under the name.
export function subtitleOf(d: DownloadRow): string {
  switch (d.state) {
    case 'in_progress':
      if (d.openWhenDone) {
        return 'Opens when done';
      }
      // Arc's speed: "3 MB/s".
      return d.speed > 0 ? `${bytesText(Number(d.speed))}/s` : 'Starting\u2026';
    case 'paused':
      return 'Paused';
    case 'cancelled':
      return 'Cancelled';
    case 'failed':
      return 'Failed to Download';
    case 'blocked':
      // Held until it is kept or discarded, on chrome://downloads.
      return 'Blocked \u2013 Click to Review';
  }
  if (!d.there) {
    return 'Deleted';
  }
  return d.site ? `${kindOf(d.name)} from ${d.site}` : kindOf(d.name);
}

export class Downloads {
  private rows_: DownloadRow[] = [];
  private query_ = '';
  private readonly top_: Top;
  private readonly sidebar_ = document.querySelector<HTMLElement>('#sidebar')!;
  private readonly button_ =
      document.querySelector<HTMLElement>('#arcla-downloads-btn')!;
  private readonly view_: HTMLElement;
  private readonly search_: HTMLInputElement;
  private readonly list_: HTMLElement;
  // A row stays the same element while its download is listed (an update
  // comes every 300 ms while files come in: a press on a row is not lost).
  private readonly nodes_ = new Map<number, HTMLElement>();
  private empty_: HTMLElement|null = null;
  // Called as the list opens, so that the Archive closes.
  onOpen: () => void = () => {};

  constructor(top: Top) {
    this.top_ = top;
    this.button_.hidden = true;
    top.onDownloads = rows => {
      this.rows_ = rows;
      this.update_();
    };
    this.button_.addEventListener('click', () => this.toggle(!this.isOpen));

    this.view_ = document.createElement('div');
    this.view_.id = 'arcla-downloads';
    this.view_.className = 'arcla-pane';
    this.view_.hidden = true;
    const head = document.createElement('div');
    head.className = 'head';
    const back = document.createElement('button');
    back.className = 'arcla-icon-btn small back';
    back.title = 'Back to tabs';
    back.setAttribute('aria-label', 'Back to tabs');
    back.addEventListener('click', () => this.toggle(false));
    const title = document.createElement('span');
    title.className = 'title';
    title.textContent = 'Downloads';
    head.append(back, title);

    const search = document.createElement('div');
    search.className = 'search';
    this.search_ = document.createElement('input');
    this.search_.id = 'arcla-downloads-search';
    this.search_.type = 'search';
    // Arc's words.
    this.search_.placeholder = 'Filter Downloads';
    this.search_.addEventListener('input', () => {
      this.query_ = this.search_.value;
      this.render_();
    });
    search.append(this.search_);

    this.list_ = document.createElement('div');
    this.list_.id = 'arcla-downloads-list';
    this.view_.append(head, search, this.list_);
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
    if (open) {
      this.onOpen();
    }
    this.view_.hidden = !open;
    this.sidebar_.toggleAttribute('arcla-downloads', open);
    this.button_.toggleAttribute('open', open);
    if (open) {
      this.query_ = this.search_.value = '';
      this.render_();
      this.search_.focus();
      // Files gone from where they were show so.
      this.top_.handler.downloadsShown();
    }
  }

  // The button: there once there is a download; its ring, while files come
  // in, filled as far as all of them together are (turning when their size
  // is not known).
  private update_() {
    this.button_.hidden = !this.rows_.length;
    const coming = this.rows_.filter(d => d.state === 'in_progress');
    this.button_.toggleAttribute('busy', coming.length > 0);
    const total = coming.reduce((n, d) => n + Number(d.total), 0);
    const known = coming.every(d => Number(d.total) > 0);
    const received = coming.reduce((n, d) => n + Number(d.received), 0);
    this.button_.toggleAttribute('unknown', coming.length > 0 && !known);
    this.button_.style.setProperty(
        '--arcla-progress',
        String(known && total > 0 ? Math.min(1, received / total) : 0));
    this.render_();
  }

  private shown_(): DownloadRow[] {
    const words =
        this.query_.toLocaleLowerCase().split(/\s+/).filter(w => w.length);
    return this.rows_.filter(
        d => words.every(
            w => d.name.toLocaleLowerCase().includes(w) ||
                d.site.toLocaleLowerCase().includes(w)));
  }

  private render_() {
    if (!this.isOpen) {
      return;
    }
    const shown = this.shown_();
    const nodes = shown.map(d => this.rowFor_(d));
    for (const id of [...this.nodes_.keys()]) {
      if (!this.rows_.some(d => d.id === id)) {
        this.nodes_.delete(id);
      }
    }
    if (!shown.length) {
      this.empty_ ??= document.createElement('div');
      this.empty_.className = 'empty';
      this.empty_.textContent =
          this.query_ ? 'No downloads match' : 'No downloads yet';
      nodes.push(this.empty_);
    }
    // Moved only when the order changes (a row is never taken out while
    // it stays).
    const now = [...this.list_.children];
    if (now.length !== nodes.length || now.some((n, i) => n !== nodes[i])) {
      for (const n of now) {
        if (!nodes.includes(n as HTMLElement)) {
          n.remove();
        }
      }
      nodes.forEach((n, i) => {
        if (this.list_.children[i] !== n) {
          this.list_.insertBefore(n, this.list_.children[i] ?? null);
        }
      });
    }
  }

  // The row of a download: made once, then brought up to date.
  private rowFor_(d: DownloadRow): HTMLElement {
    let row = this.nodes_.get(d.id);
    if (!row) {
      row = document.createElement('div');
      row.className = 'row download';
      row.dataset['id'] = String(d.id);
      const id = d.id;
      row.addEventListener('click', () => this.top_.handler.openDownload(id));
      row.addEventListener('dragstart', e => {
        // Dragged out as the file itself, by the browser (the page's own
        // drag is not one a Finder window takes).
        e.preventDefault();
        this.top_.handler.dragDownload(id);
      });
      const icon = document.createElement('img');
      icon.className = 'icon';
      icon.alt = '';
      icon.draggable = false;
      const text = document.createElement('span');
      text.className = 'text';
      const name = document.createElement('span');
      name.className = 'label';
      const sub = document.createElement('span');
      sub.className = 'sub';
      const bar = document.createElement('span');
      bar.className = 'bar';
      text.append(name, sub, bar);
      const show = document.createElement('button');
      show.className = 'show';
      const where = isMac ? 'Show in Finder' : 'Show in folder';
      show.title = where;
      show.setAttribute('aria-label', where);
      show.addEventListener('click', e => {
        e.stopPropagation();
        this.top_.handler.showDownload(id);
      });
      row.append(icon, text, show);
      this.nodes_.set(d.id, row);
    }
    row.dataset['state'] = d.state;
    row.toggleAttribute('gone', d.state === 'complete' && !d.there);
    row.title = d.name;
    row.draggable = d.there;
    const icon = row.querySelector<HTMLImageElement>('.icon')!;
    const src = d.path ?
        `chrome://fileicon/?path=${encodeURIComponent(d.path)}&scale=${
            Math.max(1, Math.round(devicePixelRatio))}x` :
        'icons/downloads.svg';
    if (icon.getAttribute('src') !== src) {
      icon.src = src;
    }
    row.querySelector('.label')!.textContent = d.name;
    row.querySelector('.sub')!.textContent = subtitleOf(d);
    const bar = row.querySelector<HTMLElement>('.bar')!;
    const sized = d.state === 'in_progress' && Number(d.total) > 0;
    bar.hidden = !sized;
    if (sized) {
      bar.style.setProperty(
          '--arcla-progress',
          String(Math.min(1, Number(d.received) / Number(d.total))));
    }
    row.querySelector<HTMLElement>('.show')!.hidden = !d.there;
    return row;
  }
}
