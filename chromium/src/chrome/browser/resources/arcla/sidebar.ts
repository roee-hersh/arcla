// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Arcla's sidebar: the window's tabs as rows, live, with pinned tabs above a
// divider, a New Tab row, and click to switch or close. The top of the sidebar
// (buttons, address pill) is top.ts.
//
// The browser sends one snapshot of the tab tree and then events. The tree is
// kept here as it was sent and each event is applied to it, so the rows are
// always drawn from one place. An event that does not fit the tree (a parent
// this page has not heard of) makes the page ask for a fresh snapshot.

import {TabStripService} from '/tab_strip_api/tab_strip_api.mojom-webui.js';
import type {TabStripServiceRemote} from '/tab_strip_api/tab_strip_api.mojom-webui.js';
import type {Container, Tab} from '/tab_strip_api/tab_strip_api_data_model.mojom-webui.js';
import type {OnCollectionCreatedEvent, OnDataChangedEvent, OnNodeMovedEvent, OnNodesClosedEvent, OnTabsCreatedEvent} from '/tab_strip_api/tab_strip_api_events.mojom-webui.js';
import type {Position} from '/tab_strip_api/tab_strip_api_types.mojom-webui.js';
import {TabStripObservation} from '/tab_strip_api/tab_strip_observation.js';
import type {TabStripObserver} from '/tab_strip_api/tab_strip_observer.js';

import {Top} from './top.js';

// A tab's id in the tab service is "number:type"; the page handler knows tabs
// by the number (the browser's handle of the tab).
function handleOf(id: string): string {
  return id.split(':')[0]!;
}

function nodeId(node: Container): string {
  const d = node.data;
  return (d.tab || d.tabStrip || d.pinnedTabs || d.unpinnedTabs ||
          d.tabGroup || d.splitTab || d.window)!.id;
}

class Sidebar implements TabStripObserver {
  private readonly service_: TabStripServiceRemote =
      TabStripService.getRemote();
  private readonly rows_: HTMLElement;
  private root_: Container|null = null;
  // Kept so that an observation that is still delivering is not collected.
  private observations_: TabStripObservation[] = [];
  // Counts snapshots, so an event from an older stream is dropped.
  private generation_ = 0;
  private drawQueued_ = false;
  private rowById_ = new Map<string, HTMLElement>();
  private divider_: HTMLElement;
  private newTab_: HTMLElement;
  private unpinnedIds_: string[] = [];
  private firstPinnedId_: string|null = null;
  private shown_: Element|null = null;
  private readonly top_: Top;
  private readonly favs_ = document.querySelector<HTMLElement>('#favs')!;
  private tileById_ = new Map<string, HTMLElement>();
  // The window's pinned rows, as the browser keeps them.
  private pinnedRows_ = new Set<string>();

  constructor(rows: HTMLElement, top: Top) {
    this.rows_ = rows;
    this.top_ = top;
    top.onPinnedRows = ids => {
      this.pinnedRows_ = new Set(ids);
      this.queueDraw_();
    };
    this.divider_ = this.dividerRow_();
    new ResizeObserver(() => this.fit_()).observe(this.rows_);
    this.rows_.addEventListener('scroll', () => this.fit_(), {passive: true});
    this.newTab_ = this.newTabRow_();
    this.resync_();
  }

  private async resync_() {
    const generation = ++this.generation_;
    const snapshot = await this.service_.getTabs();
    if (generation !== this.generation_) {
      return;
    }
    this.root_ = snapshot.tabStrip;
    const observation = new TabStripObservation(this.guard_(generation));
    this.observations_.push(observation);
    observation.bind(snapshot.stream.handle);
    this.queueDraw_();
  }

  // An observer that only passes events of the current snapshot on.
  private guard_(generation: number): TabStripObserver {
    const current = () => generation === this.generation_;
    return {
      onTabsCreated: e => current() && this.onTabsCreated(e),
      onNodesClosed: e => current() && this.onNodesClosed(e),
      onDataChanged: e => current() && this.onDataChanged(e),
      onCollectionCreated: e => current() && this.onCollectionCreated(e),
      onNodeMoved: e => current() && this.onNodeMoved(e),
    };
  }

  // TabStripObserver:

  onTabsCreated(event: OnTabsCreatedEvent) {
    for (const created of event.tabs) {
      const node = {data: {tab: created.tab}, children: []} as Container;
      if (!this.insert_(node, created.position)) {
        return;
      }
      if (created.tab.isActive) {
        this.setActive_(created.tab.id);
      }
    }
    this.queueDraw_();
  }

  onNodesClosed(event: OnNodesClosedEvent) {
    for (const id of event.nodeIds) {
      this.remove_(id);
    }
    this.queueDraw_();
  }

  onDataChanged(event: OnDataChangedEvent) {
    if (event.tab) {
      const node = this.find_(event.tab.data.id);
      if (!node) {
        this.resync_();
        return;
      }
      node.data.tab = event.tab.data;
      if (event.tab.data.isActive) {
        this.setActive_(event.tab.data.id);
      }
    } else if (event.tabGroup) {
      const node = this.find_(event.tabGroup.data.id);
      if (node) {
        node.data.tabGroup = event.tabGroup.data;
      }
    } else if (event.splitTab) {
      const node = this.find_(event.splitTab.data.id);
      if (node) {
        node.data.splitTab = event.splitTab.data;
      }
    }
    this.queueDraw_();
  }

  onCollectionCreated(event: OnCollectionCreatedEvent) {
    if (this.insert_(event.collection, event.position)) {
      this.queueDraw_();
    }
  }

  onNodeMoved(event: OnNodeMovedEvent) {
    const node = this.remove_(event.id);
    if (!node) {
      this.resync_();
      return;
    }
    if (this.insert_(node, event.to)) {
      this.queueDraw_();
    }
  }

  // The tree:

  private find_(id: string, from: Container|null = this.root_): Container|null {
    if (!from) {
      return null;
    }
    if (nodeId(from) === id) {
      return from;
    }
    for (const child of from.children) {
      const found = this.find_(id, child);
      if (found) {
        return found;
      }
    }
    return null;
  }

  private remove_(id: string, from: Container|null = this.root_): Container|
      null {
    if (!from) {
      return null;
    }
    const index = from.children.findIndex(child => nodeId(child) === id);
    if (index >= 0) {
      return from.children.splice(index, 1)[0]!;
    }
    for (const child of from.children) {
      const removed = this.remove_(id, child);
      if (removed) {
        return removed;
      }
    }
    return null;
  }

  // Puts `node` at `position`: among the children of the last collection on
  // its path, or of the root for an empty path. False, after asking for a
  // fresh snapshot, when that collection is not in the tree.
  private insert_(node: Container, position: Position): boolean {
    const path = position.path.components;
    const parent =
        path.length ? this.find_(path[path.length - 1]!) : this.root_;
    if (!parent) {
      this.resync_();
      return false;
    }
    const index = Math.min(position.index, parent.children.length);
    parent.children.splice(index, 0, node);
    return true;
  }

  private setActive_(id: string, from: Container|null = this.root_) {
    if (!from) {
      return;
    }
    if (from.data.tab) {
      from.data.tab.isActive = from.data.tab.id === id;
    }
    for (const child of from.children) {
      this.setActive_(id, child);
    }
  }

  private tabs_(from: Container|null, pinned: boolean, out: Tab[]) {
    if (!from) {
      return;
    }
    if (from.data.tab) {
      out.push(from.data.tab);
    }
    for (const child of from.children) {
      if (!!child.data.pinnedTabs === pinned || !from.data.tabStrip) {
        this.tabs_(child, pinned, out);
      }
    }
  }

  // Drawing:

  private queueDraw_() {
    if (this.drawQueued_) {
      return;
    }
    this.drawQueued_ = true;
    requestAnimationFrame(() => {
      this.drawQueued_ = false;
      this.draw_();
    });
  }

  private draw_() {
    // The browser's pinned tabs are the favorites; of the others, the pinned
    // rows go above the divider. The window keeps them first, so the order on
    // screen is the tab order.
    const favorites: Tab[] = [];
    const others: Tab[] = [];
    this.tabs_(this.root_, true, favorites);
    this.tabs_(this.root_, false, others);
    const isPinned = (tab: Tab) => this.pinnedRows_.has(handleOf(tab.id));
    const pinned = others.filter(isPinned);
    const unpinned = others.filter(tab => !isPinned(tab));
    this.drawFavorites_(favorites);

    // Rows are kept and changed in place: a row that is redrawn from nothing
    // while the mouse is down on it never gets its click.
    const seen = new Set<string>();
    const rows: HTMLElement[] = [];
    const add = (tab: Tab, isPinned: boolean) => {
      let row = this.rowById_.get(tab.id);
      if (!row) {
        row = this.row_(tab.id);
        this.rowById_.set(tab.id, row);
      }
      this.fill_(row, tab, isPinned);
      seen.add(tab.id);
      rows.push(row);
    };
    pinned.forEach(tab => add(tab, true));
    // The divider and New Tab are always there, right above the first
    // unpinned row; Clear shows when there is something to clear.
    rows.push(this.divider_);
    rows.push(this.newTab_);
    this.unpinnedIds_ = unpinned.map(tab => tab.id);
    this.firstPinnedId_ = pinned.length ? pinned[0]!.id : null;
    document.querySelector('#sidebar')!.toggleAttribute(
        'arcla-has-tabs', unpinned.length > 0);
    // A new tab is the first row under New Tab: the browser puts it there.
    for (const tab of unpinned) {
      add(tab, false);
    }
    for (const id of [...this.rowById_.keys()]) {
      if (!seen.has(id)) {
        this.rowById_.delete(id);
      }
    }

    // Put the rows in order, touching only those out of place.
    rows.forEach((row, index) => {
      if (this.rows_.children[index] !== row) {
        this.rows_.insertBefore(row, this.rows_.children[index] ?? null);
      }
    });
    while (this.rows_.children.length > rows.length) {
      this.rows_.lastElementChild!.remove();
    }
    this.fit_();
    // The row on screen is kept in sight.
    const selected = this.rows_.querySelector('.row.tab[selected]');
    if (selected && selected !== this.shown_) {
      selected.scrollIntoView({block: 'nearest'});
    }
    this.shown_ = selected;
    document.documentElement.toggleAttribute('arcla-ready', true);
  }

  // Favorites: up to four tiles to a row, filling it (as in Arc: one is the
  // row's width, two are halves...), 44 high, 8 apart; the site's icon, or its
  // letter, in the middle.
  private drawFavorites_(favorites: Tab[]) {
    this.favs_.hidden = !favorites.length;
    this.favs_.style.setProperty(
        '--arcla-fav-cols', String(Math.max(1, Math.min(4, favorites.length))));
    const seen = new Set<string>();
    favorites.forEach((tab, index) => {
      let tile = this.tileById_.get(tab.id);
      if (!tile) {
        tile = this.tile_(tab.id);
        this.tileById_.set(tab.id, tile);
      }
      seen.add(tab.id);
      tile.title = tab.title || tab.url;
      tile.setAttribute('aria-label', tile.title);
      tile.toggleAttribute('selected', tab.isActive);
      this.fillIcon_(tile, tab);
      if (this.favs_.children[index] !== tile) {
        this.favs_.insertBefore(tile, this.favs_.children[index] ?? null);
      }
    });
    for (const [id, tile] of this.tileById_) {
      if (!seen.has(id)) {
        tile.remove();
        this.tileById_.delete(id);
      }
    }
  }

  private tile_(id: string): HTMLElement {
    const tile = document.createElement('div');
    tile.className = 'fav';
    tile.dataset['id'] = id;
    tile.setAttribute('role', 'tab');
    const icon = document.createElement('img');
    icon.className = 'icon';
    icon.alt = '';
    icon.draggable = false;
    tile.appendChild(icon);
    const stand = document.createElement('span');
    stand.className = 'icon';
    stand.hidden = true;
    tile.appendChild(stand);
    tile.addEventListener('click', () => this.service_.activateTab(id));
    this.menuOn_(tile, id);
    return tile;
  }

  // Right click: the tab's menu (the browser's own, with Arcla's items).
  private menuOn_(element: HTMLElement, id: string) {
    element.addEventListener('contextmenu', e => {
      e.preventDefault();
      this.top_.handler.showTabMenu(
          handleOf(id), Math.round(e.clientX), Math.round(e.clientY));
    });
  }

  // What the browser can be asked to do with a tab: for the menu's items and
  // for tests.
  setPinnedRow(id: string, pinned: boolean) {
    this.top_.handler.setPinnedRow(handleOf(id), pinned);
  }

  setFavorite(id: string, favorite: boolean) {
    this.top_.handler.setFavorite(handleOf(id), favorite);
  }

  // What depends on sizes: titles that do not fit fade out, and a list longer
  // than its room fades at the end that has more.
  private fit_() {
    const list = this.rows_;
    list.toggleAttribute('overflowing', list.scrollHeight > list.clientHeight);
    list.toggleAttribute('scrolledtostart', list.scrollTop <= 0);
    list.toggleAttribute(
        'scrolledtoend',
        list.scrollTop + list.clientHeight >= list.scrollHeight - 1);
    for (const title of list.querySelectorAll<HTMLElement>('.row .title')) {
      title.toggleAttribute(
          'textoverflow', title.scrollWidth > title.clientWidth);
    }
  }

  private row_(id: string): HTMLElement {
    const row = document.createElement('div');
    row.className = 'row tab';
    row.dataset['id'] = id;
    row.setAttribute('role', 'tab');

    // The site's icon; without one, a letter tile (or a globe) in its place.
    const icon = document.createElement('img');
    icon.className = 'icon';
    icon.alt = '';
    icon.draggable = false;
    row.appendChild(icon);
    const stand = document.createElement('span');
    stand.className = 'icon';
    stand.hidden = true;
    row.appendChild(stand);

    const title = document.createElement('span');
    title.className = 'title';
    row.appendChild(title);

    const close = document.createElement('button');
    close.className = 'close';
    close.title = 'Close';
    close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', e => {
      e.stopPropagation();
      this.service_.closeNodes([id]);
    });
    row.appendChild(close);

    row.addEventListener('click', () => this.service_.activateTab(id));
    this.menuOn_(row, id);
    row.addEventListener('auxclick', e => {
      if (e.button === 1) {
        this.service_.closeNodes([id]);
      }
    });
    return row;
  }

  // Sets what a row shows; writes only what changed.
  private fill_(row: HTMLElement, tab: Tab, pinned: boolean) {
    row.setAttribute('aria-selected', String(tab.isActive));
    row.toggleAttribute('selected', tab.isActive);
    row.toggleAttribute('pinned', pinned);

    this.fillIcon_(row, tab);
    const text = tab.title || tab.url;
    const title = row.querySelector<HTMLElement>('.title')!;
    if (title.textContent !== text) {
      title.textContent = text;
    }
  }

  // The site's icon; without one, a letter tile (or a globe) in its place.
  private fillIcon_(row: HTMLElement, tab: Tab) {
    const text = tab.title || tab.url;
    const icon = row.querySelector<HTMLImageElement>('img.icon')!;
    const stand = row.querySelector<HTMLElement>('span.icon')!;
    const favicon = tab.favicon.dataUrl;
    if (favicon) {
      if (icon.getAttribute('src') !== favicon) {
        icon.src = favicon;
      }
    } else {
      icon.removeAttribute('src');
      // As the Firefox build: the first letter or digit of the title on a
      // tile whose colour comes from the title; a globe when there is none.
      const letter =
          (text.trim().match(/[\p{L}\p{N}]/u)?.[0] || '').toLocaleUpperCase();
      if (letter && tab.title) {
        let hash = 0;
        for (const ch of text.trim()) {
          hash = (hash * 31 + ch.codePointAt(0)!) >>> 0;
        }
        stand.className = 'icon letter';
        stand.style.setProperty('--arcla-letter-hue', String(hash % 360));
        if (stand.textContent !== letter) {
          stand.textContent = letter;
        }
        stand.style.removeProperty('--icon');
      } else {
        stand.className = 'icon mask';
        stand.textContent = '';
        stand.style.setProperty('--icon', 'url(icons/defaultFavicon.svg)');
      }
    }
    icon.hidden = !favicon;
    stand.hidden = !!favicon;
  }

  private dividerRow_(): HTMLElement {
    const divider = document.createElement('div');
    divider.id = 'arcla-divider';
    const line = document.createElement('span');
    line.className = 'line';
    divider.appendChild(line);
    const clear = document.createElement('button');
    clear.id = 'arcla-clear';
    clear.textContent = 'Clear';
    clear.addEventListener('click', () => this.clear_());
    divider.appendChild(clear);
    return divider;
  }

  // Clear: the tabs below the line go. The window keeps a tab to show: the
  // first pinned row, or a new blank tab.
  // TODO(arcla): they go to the Archive (milestone 3); for now they close.
  private async clear_() {
    const ids = this.unpinnedIds_.slice();
    if (!ids.length) {
      return;
    }
    if (this.firstPinnedId_) {
      this.service_.activateTab(this.firstPinnedId_);
    } else {
      await this.service_.createTabAt(null, null);
    }
    this.service_.closeNodes(ids);
  }

  private newTabRow_(): HTMLElement {
    const row = document.createElement('div');
    row.className = 'row newtab';
    row.setAttribute('role', 'button');
    const plus = document.createElement('span');
    plus.className = 'icon mask';
    row.appendChild(plus);
    const title = document.createElement('span');
    title.className = 'title';
    title.textContent = 'New Tab';
    row.appendChild(title);
    row.addEventListener('click', () => this.service_.createTabAt(null, null));
    return row;
  }
}

// One space until spaces come over (milestone 3): its dot.
const dot = document.createElement('button');
dot.className = 'arcla-space-dot active';
dot.title = 'Personal';
dot.appendChild(Object.assign(document.createElement('span'), {className: 'dot'}));
document.querySelector('#arcla-space-dots')!.appendChild(dot);

const rows = document.querySelector<HTMLElement>('#rows')!;
const top = new Top();
const sidebar = new Sidebar(rows, top);
// For tests and the developer tools.
Object.assign(window, {arcla: {sidebar, top}});
