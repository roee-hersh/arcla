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
import {TabAlertState, TabNetworkState} from '/tab_strip_api/tabs.mojom-webui.js';
import {TabStripObservation} from '/tab_strip_api/tab_strip_observation.js';
import type {TabStripObserver} from '/tab_strip_api/tab_strip_observer.js';

import {Archive} from './archive.js';
import {followLook} from './look.js';
import {Spaces} from './spaces.js';
import {BLANK, NEW_TAB, Top} from './top.js';

// A tab's id in the tab service is "number:type"; the page handler knows tabs
// by the number (the browser's handle of the tab).
function handleOf(id: string): string {
  return id.split(':')[0]!;
}

// Where a dragged tab goes, as the browser is told (ArclaPageHandler::MoveTab).
interface Drop {
  place: 'favorite'|'pinned'|'folder'|'loose';
  folder: string;
  before: string;
}

// A tab row being dragged in the list (docs/firefox-design.md, "Dragging a
// tab"): the rows as they were when it began, and where it would land.
interface RowDrag {
  // A row of the list, or a favorite's tile.
  kind: 'row'|'tile'|'folder';
  // A folder's rows, carried with its name row.
  members: HTMLElement[];
  row: HTMLElement;
  id: string;
  pointerId: number;
  startY: number;
  started: boolean;
  grab: number;
  items: HTMLElement[];
  tops: number[];
  pitch: number;
  from: number;
  drop: Drop|null;
  slotTop: number;
  startX: number;
  tiles: HTMLElement[];
  tileRects: DOMRect[];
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
  // The window's pinned rows and folder holders, as the browser keeps them.
  private pinnedRows_ = new Set<string>();
  private holders_ = new Set<string>();
  // Each tab's space (by tab handle); the window shows one space's tabs.
  private tabSpaces_ = new Map<string, string>();
  private readonly spaces_: Spaces;
  get spaces(): Spaces {
    return this.spaces_;
  }
  private readonly archive_: Archive;
  get archive(): Archive {
    return this.archive_;
  }
  // The tab on screen, to see it change (the Archive then closes, so that
  // tab is in sight).
  private activeTab_ = '';
  private folderById_ = new Map<string, HTMLElement>();
  // A folder whose name is to be typed, once it is drawn.
  private editHolder_: string|null = null;
  private drag_: RowDrag|null = null;
  // A drop is on its way to the browser: the rows stay where they were shown
  // until it has redrawn them in their new order.
  private dropping_ = 0;
  private free_: HTMLElement|null = null;
  private swallowClick_ = false;

  constructor(rows: HTMLElement, top: Top) {
    this.rows_ = rows;
    this.top_ = top;
    top.onTabMarks = (pinned, holders, spaces) => {
      this.pinnedRows_ = new Set(pinned);
      this.holders_ = new Set(holders);
      this.tabSpaces_ = spaces;
      this.queueDraw_();
    };
    this.spaces_ = new Spaces(top);
    this.archive_ = new Archive(top, this.spaces_);
    this.spaces_.onChange = () => {
      this.archive_.spacesChanged();
      this.queueDraw_();
    };
    top.onEditFolder = holder => {
      this.editHolder_ = holder;
      this.queueDraw_();
    };
    document.querySelector('#arcla-new-folder')!.addEventListener(
        'click', () => top.handler.newFolder());
    this.divider_ = this.dividerRow_();
    new ResizeObserver(() => this.fit_()).observe(this.rows_);
    this.rows_.addEventListener('scroll', () => this.fit_(), {passive: true});
    this.newTab_ = this.newTabRow_();
    for (const area of [this.rows_, this.favs_]) {
      area.addEventListener('pointerdown', e => this.dragDown_(e));
      area.addEventListener('pointermove', e => this.dragMove_(e));
      area.addEventListener('pointerup', e => this.dragUp_(e));
      area.addEventListener('pointercancel', () => this.dragCancel_());
      area.addEventListener('lostpointercapture', () => this.dragCancel_());
      // The click that ends a drag is not a click on the row or tile.
      area.addEventListener('click', e => {
        if (this.swallowClick_) {
          this.swallowClick_ = false;
          e.stopPropagation();
          e.preventDefault();
        }
      }, true);
    }
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && this.drag_?.started) {
        e.preventDefault();
        this.dragCancel_();
      }
    });
    this.resync_();
  }

  // Dragging a row:

  private dragDown_(e: PointerEvent) {
    const target = e.target as HTMLElement;
    const tile = target.closest<HTMLElement>('#favs .fav');
    const folder = target.closest<HTMLElement>('.row.folder');
    const row = tile ?? folder ?? target.closest<HTMLElement>('.row.tab');
    if (e.button !== 0 || !row || target.closest('button, input') ||
        this.drag_ ||
        (folder && (!folder.dataset['holder'] || folder.hasAttribute('editing')))) {
      return;
    }
    this.drag_ = {
      kind: tile ? 'tile' : folder ? 'folder' : 'row',
      members: [],
      startX: e.clientX,
      tiles: [],
      tileRects: [],
      row,
      id: folder ? folder.dataset['holder']! : row.dataset['id']!,
      pointerId: e.pointerId,
      startY: e.clientY,
      started: false,
      grab: 0,
      items: [],
      tops: [],
      pitch: 0,
      from: -1,
      drop: null,
      slotTop: 0,
    };
  }

  private listY_(clientY: number): number {
    return clientY - this.rows_.getBoundingClientRect().top +
        this.rows_.scrollTop;
  }

  private dragMove_(e: PointerEvent) {
    const drag = this.drag_;
    if (!drag || e.pointerId !== drag.pointerId) {
      return;
    }
    if (!drag.started) {
      if (Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) < 4) {
        return;
      }
      drag.started = true;
      (drag.kind === 'tile' ? this.favs_ : this.rows_)
          .setPointerCapture(e.pointerId);
      drag.items = [...this.rows_.children] as HTMLElement[];
      drag.tops = drag.items.map(item => this.listY_(item.getBoundingClientRect().top));
      drag.from = drag.items.indexOf(drag.row);
      if (drag.kind === 'tile') {
        // A row's height in the list, for the place it would take there.
        const sample = this.rows_.querySelector<HTMLElement>('.row');
        drag.pitch = sample ? sample.offsetHeight + 2 : 34;
        drag.grab = drag.pitch / 2;
        drag.tiles = [...this.favs_.children] as HTMLElement[];
        drag.tileRects = drag.tiles.map(t => t.getBoundingClientRect());
        this.favs_.toggleAttribute('dragging', true);
      } else if (drag.kind === 'folder') {
        // The folder's rows go with it: one block, as tall as all of them.
        for (let i = drag.from + 1; i < drag.items.length &&
             drag.items[i]!.hasAttribute('infolder'); ++i) {
          drag.members.push(drag.items[i]!);
          drag.items[i]!.toggleAttribute('carried', true);
        }
        const after = drag.tops[drag.from + 1 + drag.members.length];
        drag.pitch = after !== undefined ? after - drag.tops[drag.from]! :
            drag.row.offsetHeight + 2 +
                drag.members.reduce((h, m) => h + m.offsetHeight + 2, 0);
        drag.grab = this.listY_(drag.startY) - drag.tops[drag.from]!;
      } else {
        const next = drag.tops[drag.from + 1];
        drag.pitch = next !== undefined ? next - drag.tops[drag.from]! :
                                           drag.row.offsetHeight + 2;
        drag.grab = this.listY_(drag.startY) - drag.tops[drag.from]!;
        drag.row.dataset['wasInFolder'] =
            String(drag.row.hasAttribute('infolder'));
      }
      drag.row.toggleAttribute('dragging', true);
      this.rows_.toggleAttribute('dragging', true);
    }
    this.dragUpdate_(e.clientX, e.clientY);
  }

  // Where the row would land with the pointer at (x, y), and the rows parted
  // to show it.
  private dragUpdate_(clientX: number, clientY: number) {
    const drag = this.drag_!;
    const others = drag.items.filter(
        (item, i) => i !== drag.from && !drag.members.includes(item));
    const origin = others.map(item => drag.items.indexOf(item));
    // Where each row is with the dragged one taken out.
    const lifted = drag.from >= 0;
    const closedTop = (j: number) => drag.tops[origin[j]!]! -
        (lifted && origin[j]! > drag.from ? drag.pitch : 0);
    const slotTop = (k: number) => k < others.length ? closedTop(k) :
        (others.length ? closedTop(others.length - 1) + drag.pitch : 0);
    const want = this.listY_(clientY) - drag.grab;
    const divider = others.indexOf(this.divider_);

    for (const folder of this.folderById_.values()) {
      folder.removeAttribute('droptarget');
    }
    this.favs_.removeAttribute('droptarget');

    let slot: number|null = null;
    let drop: Drop = drag.drop ?? {place: 'loose', folder: '', before: ''};
    // A folder stays in the list.
    const overFavorites = drag.kind !== 'folder' &&
        clientY < this.rows_.getBoundingClientRect().top;
    if (drag.kind === 'tile') {
      this.tileUpdate_(clientX, clientY, overFavorites);
    }
    if (overFavorites && drag.kind === 'tile') {
      drop = drag.drop!;  // As tileUpdate_ has just set it.
    } else if (overFavorites) {
      // Over the favorites: the free place moves to the place nearest the
      // pointer, and the favorites from there on move one place on.
      const free = this.freeTile_(true);
      // The tab from the list turns into its tile there.
      if (!free.hasAttribute('filled')) {
        free.toggleAttribute('filled', true);
        const icon = drag.row.querySelector('.icon:not(.spinner)')
                         ?.cloneNode(true) as HTMLElement | undefined;
        if (icon) {
          icon.hidden = false;
          free.replaceChildren(icon);
        }
      }
      let at: Element|null = null;
      let best = Infinity;
      for (const tile of this.favs_.children) {
        const r = tile.getBoundingClientRect();
        const d = Math.hypot(clientX - (r.left + r.width / 2),
                             clientY - (r.top + r.height / 2));
        if (d < best) {
          best = d;
          at = tile;
        }
      }
      if (at && at !== free) {
        const index = [...this.favs_.children].indexOf(at);
        const freeIndex = [...this.favs_.children].indexOf(free);
        this.favs_.insertBefore(free, freeIndex < index ? at.nextSibling : at);
      }
      const next = free.nextElementSibling as HTMLElement | null;
      drop = {
        place: 'favorite',
        folder: '',
        before: next ? handleOf(next.dataset['id']!) : '',
      };
    } else if (drag.kind === 'row') {
      // Away from the favorites the free place is after the last one; a new
      // row of favorites (none yet, or the row full) is there only while the
      // pointer is over them.
      const count = this.favs_.querySelectorAll('.fav:not(.free)').length;
      const free = this.freeTile_(count > 0 && count < 4);
      if (free) {
        free.removeAttribute('filled');
        free.replaceChildren();
        this.favs_.appendChild(free);
      }
    }
    if (!overFavorites) {
      // A folder's name row under the middle of the dragged row: into it,
      // first.
      const middle = want + drag.pitch / 2;
      const overFolder = drag.kind === 'folder' ? -1 : others.findIndex((item, j) =>
          item.classList.contains('folder') &&
          middle > closedTop(j) + 6 && middle < closedTop(j) + drag.pitch - 6);
      if (overFolder >= 0) {
        slot = overFolder + 1;
      } else {
        let best = Infinity;
        for (let k = 0; k <= others.length; ++k) {
          // Not between the divider and New Tab.
          if (divider >= 0 && k === divider + 1) {
            continue;
          }
          // A folder goes above the divider, and not into another folder.
          if (drag.kind === 'folder' &&
              ((divider >= 0 && k > divider) ||
               others[k]?.hasAttribute('infolder'))) {
            continue;
          }
          const d = Math.abs(want - slotTop(k));
          if (d < best) {
            best = d;
            slot = k;
          }
        }
      }
      drop = drag.kind === 'folder' ?
          this.folderDropAt_(others[slot!]) :
          this.dropAt_(others, slot!, divider, overFolder >= 0);
    }

    // The rows part: those after the dragged one close up, those from the
    // slot on make room.
    others.forEach((item, j) => {
      const shift = (lifted && origin[j]! > drag.from ? -drag.pitch : 0) +
          (slot !== null && j >= slot ? drag.pitch : 0);
      item.style.transform = shift ? `translateY(${shift}px)` : '';
    });
    drag.slotTop = slot !== null ? slotTop(slot) : want;
    drag.drop = drop;
    // Over the Pin slot the row is drawn in its place: the slot shows nothing.
    this.divider_.toggleAttribute(
        'pinning', drag.kind === 'row' && drop.place === 'pinned');
    if (drag.kind === 'tile') {
      // The tile follows the pointer.
      drag.row.style.transform = `translate(${clientX - drag.startX}px, ${
          clientY - drag.startY}px)`;
      return;
    }
    if (drag.kind === 'folder') {
      const shift = `translateY(${want - drag.tops[drag.from]!}px)`;
      drag.row.style.transform = shift;
      drag.members.forEach(m => m.style.transform = shift);
      return;
    }
    drag.row.toggleAttribute('infolder', drop.place === 'folder');
    // Over the favorites it is drawn as its tile there instead.
    drag.row.toggleAttribute('asfavorite', overFavorites);
    drag.row.style.transform =
        `translateY(${want - drag.tops[drag.from]!}px)`;
  }

  // A favorite dragged: over the favorites the others slide to the places
  // they will have if it is dropped at the place nearest the pointer; below
  // them they go back to their places.
  private tileUpdate_(clientX: number, clientY: number, over: boolean) {
    const drag = this.drag_!;
    const others = drag.tiles.filter(t => t !== drag.row);
    if (!over) {
      others.forEach(t => t.style.transform = '');
      return;
    }
    let at = 0;
    let best = Infinity;
    drag.tileRects.forEach((r, i) => {
      const d = Math.hypot(clientX - (r.left + r.width / 2),
                           clientY - (r.top + r.height / 2));
      if (d < best) {
        best = d;
        at = i;
      }
    });
    const order = [...others];
    order.splice(at, 0, drag.row);
    order.forEach((t, m) => {
      if (t === drag.row) {
        return;
      }
      const to = drag.tileRects[m]!;
      const was = drag.tileRects[drag.tiles.indexOf(t)]!;
      const dx = to.left - was.left;
      const dy = to.top - was.top;
      // A tile that changes rows does not slide there (over the others).
      t.style.transition = dy ? 'none' : '';
      t.style.transform = dx || dy ? `translate(${dx}px, ${dy}px)` : '';
    });
    const next = order[at + 1];
    drag.drop = {
      place: 'favorite',
      folder: '',
      before: next ? handleOf(next.dataset['id']!) : '',
    };
  }

  // The empty dashed tile that shows the free place among the favorites
  // while a row is dragged: made if `want`, else taken away. Returns it, or
  // null once taken away.
  private freeTile_(want: true): HTMLElement;
  private freeTile_(want: boolean): HTMLElement|null;
  private freeTile_(want: boolean): HTMLElement|null {
    if (!want) {
      this.free_?.remove();
      this.free_ = null;
    } else if (!this.free_) {
      this.free_ = document.createElement('div');
      this.free_.className = 'fav free';
      this.favs_.appendChild(this.free_);
    }
    this.favColumns_();
    return this.free_;
  }

  // Up to four tiles to a row, filling it; the free place counts.
  private favColumns_() {
    const count = this.favs_.querySelectorAll('.fav').length;
    this.favs_.hidden = !count;
    this.favs_.style.setProperty(
        '--arcla-fav-cols', String(Math.max(1, Math.min(4, count))));
  }

  // What a drop in slot `k` of `others` (the rows without the dragged one)
  // gives.
  // A folder dropped before `next`: above the divider, before that pinned
  // row or folder (or right above the divider).
  private folderDropAt_(next?: HTMLElement): Drop {
    const before = next?.classList.contains('folder') ?
        next.dataset['holder'] ?? '' :
        next?.classList.contains('tab') ? handleOf(next.dataset['id']!) : '';
    return {place: 'pinned', folder: '', before};
  }

  private dropAt_(others: HTMLElement[], k: number, divider: number,
                  intoFolder: boolean): Drop {
    const prev = others[k - 1];
    const next = others[k];
    const isTab = (e?: HTMLElement) => !!e?.classList.contains('tab');
    const isFolder = (e?: HTMLElement) => !!e?.classList.contains('folder');
    const folderOf = (j: number) => {
      for (let i = j; i >= 0; --i) {
        if (isFolder(others[i])) {
          return others[i]!;
        }
      }
      return null;
    };
    const tabHandle = (e?: HTMLElement) =>
        isTab(e) ? handleOf(e!.dataset['id']!) : '';
    const mark = (folder: HTMLElement|null) => {
      folder?.toggleAttribute('droptarget', true);
      return folder?.dataset['holder'] ?? '';
    };
    if (next?.hasAttribute('infolder')) {
      return {place: 'folder', folder: mark(folderOf(k)), before: tabHandle(next)};
    }
    if (isFolder(prev) && (intoFolder || prev!.hasAttribute('open'))) {
      return {place: 'folder', folder: mark(prev!), before: ''};
    }
    if (divider < 0 || k <= divider) {
      const before = isFolder(next) ? next!.dataset['holder'] ?? '' : tabHandle(next);
      return {place: 'pinned', folder: '', before};
    }
    return {place: 'loose', folder: '', before: tabHandle(next)};
  }

  private dragUp_(e: PointerEvent) {
    const drag = this.drag_;
    if (!drag || e.pointerId !== drag.pointerId) {
      return;
    }
    this.drag_ = null;
    if (!drag.started || !drag.drop) {
      return;
    }
    this.swallowClick_ = true;
    // It settles into the open place, and the browser is told.
    if (drag.kind !== 'tile' && drag.drop.place !== 'favorite') {
      const settle = `translateY(${drag.slotTop - drag.tops[drag.from]!}px)`;
      drag.row.style.transform = settle;
      drag.members.forEach(m => m.style.transform = settle);
    }
    (drag.kind === 'tile' ? this.favs_ : this.rows_)
        .releasePointerCapture(e.pointerId);
    const {place, folder, before} = drag.drop;
    this.top_.handler.moveTab(handleOf(drag.id), place, folder, before);
    const token = ++this.dropping_;
    // Nothing moved (dropped where it was): the rows are already right.
    setTimeout(() => {
      if (this.dropping_ === token) {
        this.dragClear_();
      }
    }, 1000);
  }

  private dragCancel_() {
    if (!this.drag_) {
      return;
    }
    const drag = this.drag_;
    this.drag_ = null;
    if (drag.started) {
      if (drag.kind === 'row') {
        drag.row.toggleAttribute(
            'infolder', drag.row.dataset['wasInFolder'] === 'true');
        drag.row.removeAttribute('asfavorite');
      }
      this.dragClear_();
    }
  }

  // Back to rows in their places, at once (no sliding back).
  private dragClear_() {
    this.dropping_ = 0;
    this.rows_.toggleAttribute('settling', true);
    this.rows_.removeAttribute('dragging');
    for (const item of this.rows_.children) {
      (item as HTMLElement).style.transform = '';
      item.removeAttribute('dragging');
      item.removeAttribute('droptarget');
      item.removeAttribute('asfavorite');
      item.removeAttribute('carried');
    }
    this.favs_.removeAttribute('droptarget');
    this.favs_.removeAttribute('dragging');
    this.divider_.removeAttribute('pinning');
    this.favs_.toggleAttribute('settling', true);
    this.freeTile_(false);
    for (const tile of this.favs_.children) {
      (tile as HTMLElement).style.transform = '';
      (tile as HTMLElement).style.transition = '';
      tile.removeAttribute('dragging');
    }
    requestAnimationFrame(() => {
      this.rows_.removeAttribute('settling');
      this.favs_.removeAttribute('settling');
    });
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
    if (from === this.root_ && id !== this.activeTab_) {
      this.activeTab_ = id;
      if (this.archive_.isOpen) {
        this.archive_.toggle(false);
      }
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
    const favorites: Tab[] = [];
    this.tabs_(this.root_, true, favorites);
    this.drawFavorites_(favorites);

    // Of the other tabs, the pinned rows and the folders go above the divider.
    // The window keeps them first, so the order on screen is the tab order.
    type Item = {tab: Tab}|{folder: Container};
    const above: Item[] = [];
    const below: Tab[] = [];
    const isHolder = (tab: Tab) => this.holders_.has(handleOf(tab.id));
    // Only the space on screen's tabs (a tab the browser has not given a
    // space yet is the window's).
    const here = (tab: Tab) => {
      const space = this.tabSpaces_.get(handleOf(tab.id));
      return !space || !this.spaces_.activeId ||
          space === this.spaces_.activeId;
    };
    const findUnpinned = (node: Container|null): Container|null => {
      if (!node || node.data.unpinnedTabs) {
        return node;
      }
      for (const child of node.children) {
        const found = findUnpinned(child);
        if (found) {
          return found;
        }
      }
      return null;
    };
    const unpinned = findUnpinned(this.root_);
    for (const child of unpinned?.children ?? []) {
      if (child.data.tabGroup) {
        // A folder is in the space of its tabs (its holder's).
        const tabs: Tab[] = [];
        this.tabs_(child, false, tabs);
        const holder = tabs.find(isHolder) ?? tabs[0];
        if (!holder || here(holder)) {
          above.push({folder: child});
        }
        continue;
      }
      const tabs: Tab[] = [];
      this.tabs_(child, false, tabs);
      for (const tab of tabs) {
        if (isHolder(tab) || !here(tab)) {
          continue;
        }
        if (this.pinnedRows_.has(handleOf(tab.id))) {
          above.push({tab});
        } else if (!NEW_TAB.has(tab.url)) {
          // A blank new tab becomes a row once a page starts loading in it.
          below.push(tab);
        }
      }
    }

    // Rows are kept and changed in place: a row that is redrawn from nothing
    // while the mouse is down on it never gets its click.
    const seen = new Set<string>();
    const rows: HTMLElement[] = [];
    const add = (tab: Tab, isPinned: boolean, inFolder = false) => {
      let row = this.rowById_.get(tab.id);
      if (!row) {
        row = this.row_(tab.id);
        this.rowById_.set(tab.id, row);
      }
      this.fill_(row, tab, isPinned);
      row.toggleAttribute('infolder', inFolder);
      seen.add(tab.id);
      rows.push(row);
    };
    let firstPinned: string|null = null;
    for (const item of above) {
      if ('tab' in item) {
        add(item.tab, true);
        firstPinned ??= item.tab.id;
        continue;
      }
      const tabs: Tab[] = [];
      this.tabs_(item.folder, false, tabs);
      const holder = tabs.find(isHolder) ?? tabs[0];
      const real = tabs.filter(tab => !isHolder(tab));
      const data = item.folder.data.tabGroup!;
      const open = !data.data.isCollapsed;
      rows.push(this.folderRow_(data.id, data.data.title, open, holder));
      seen.add(data.id);
      // A closed folder still shows the tab on screen, as Firefox keeps it.
      for (const tab of real) {
        if (open || tab.isActive) {
          add(tab, true, true);
        }
      }
      firstPinned ??= real[0]?.id ?? null;
    }
    // The divider and New Tab are always there, right above the first
    // unpinned row; Clear shows when there is something to clear.
    this.divider_.toggleAttribute('nothingabove', above.length === 0);
    rows.push(this.divider_);
    rows.push(this.newTab_);
    this.unpinnedIds_ = below.map(tab => tab.id);
    this.firstPinnedId_ = firstPinned;
    document.querySelector('#sidebar')!.toggleAttribute(
        'arcla-has-tabs', below.length > 0);
    // A new tab is the first row under New Tab: the browser puts it there.
    for (const tab of below) {
      add(tab, false);
    }
    for (const id of [...this.rowById_.keys()]) {
      if (!seen.has(id)) {
        this.rowById_.delete(id);
      }
    }
    for (const id of [...this.folderById_.keys()]) {
      if (!seen.has(id)) {
        this.folderById_.delete(id);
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
    if (this.dropping_ && !this.drag_) {
      this.dragClear_();
    }
    if (this.editHolder_) {
      this.editFolderName_(this.editHolder_);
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

  // A folder's name row: the folder icon (open while the folder is), its
  // name. A click opens or closes it; the right click is the folder's menu.
  private folderRow_(id: string, name: string, open: boolean, holder?: Tab):
      HTMLElement {
    let row = this.folderById_.get(id);
    if (!row) {
      row = document.createElement('div');
      row.className = 'row folder';
      row.setAttribute('role', 'button');
      const icon = document.createElement('span');
      icon.className = 'icon mask';
      row.appendChild(icon);
      const title = document.createElement('span');
      title.className = 'title';
      row.appendChild(title);
      const self = row;
      row.addEventListener('click', () => {
        if (self.dataset['holder'] && !self.hasAttribute('editing')) {
          this.top_.handler.setFolderOpen(
              self.dataset['holder'], !self.hasAttribute('open'));
        }
      });
      row.addEventListener('contextmenu', e => {
        e.preventDefault();
        if (self.dataset['holder']) {
          this.top_.handler.showFolderMenu(
              self.dataset['holder'], Math.round(e.clientX),
              Math.round(e.clientY));
        }
      });
      this.folderById_.set(id, row);
    }
    row.dataset['id'] = id;
    if (holder) {
      row.dataset['holder'] = handleOf(holder.id);
    }
    row.toggleAttribute('open', open);
    row.setAttribute('aria-expanded', String(open));
    const title = row.querySelector<HTMLElement>('.title')!;
    if (title.textContent !== name) {
      title.textContent = name;
    }
    return row;
  }

  // A folder's name, typed in place: Enter or a click elsewhere keeps it,
  // Escape the old one (the Firefox build's editFolderName).
  private editFolderName_(holder: string) {
    const row = [...this.folderById_.values()].find(
        r => r.dataset['holder'] === holder);
    if (!row) {
      return;  // not drawn yet: tried again on the next draw
    }
    this.editHolder_ = null;
    if (row.querySelector('input')) {
      return;
    }
    const old = row.querySelector('.title')!.textContent || '';
    const input = document.createElement('input');
    input.className = 'arcla-folder-name';
    input.type = 'text';
    input.maxLength = 60;
    input.value = old;
    row.toggleAttribute('editing', true);
    row.appendChild(input);
    let done = false;
    const finish = (keep: boolean) => {
      if (done) {
        return;
      }
      done = true;
      const name = input.value.trim();
      if (keep && name && name !== old) {
        row.querySelector('.title')!.textContent = name;
        this.top_.handler.renameFolder(holder, name);
      }
      input.remove();
      row.removeAttribute('editing');
    };
    for (const type of ['mousedown', 'mouseup', 'click', 'dblclick',
                        'contextmenu']) {
      input.addEventListener(type, e => e.stopPropagation());
    }
    input.addEventListener('keydown', e => {
      e.stopPropagation();
      if (e.key === 'Enter') {
        e.preventDefault();
        finish(true);
      } else if (e.key === 'Escape') {
        e.preventDefault();
        finish(false);
      }
    });
    input.addEventListener('blur', () => finish(true));
    input.focus();
    input.select();
  }

  // Favorites: up to four tiles to a row, filling it (as in Arc: one is the
  // row's width, two are halves...), 44 high, 8 apart; the site's icon, or its
  // letter, in the middle.
  private drawFavorites_(favorites: Tab[]) {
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
    if (this.free_) {
      this.favs_.appendChild(this.free_);
    }
    this.favColumns_();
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

  moveToNewFolder(id: string) {
    this.top_.handler.moveToNewFolder(handleOf(id));
  }

  removeFromFolder(id: string) {
    this.top_.handler.removeFromFolder(handleOf(id));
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
    // While the page loads, a spinner in the icon's place.
    const spinner = document.createElement('span');
    spinner.className = 'icon spinner';
    spinner.hidden = true;
    row.appendChild(spinner);

    // A tab playing sound (or muted) has a speaker after its icon; a click
    // mutes or unmutes it.
    const sound = document.createElement('button');
    sound.className = 'sound';
    sound.hidden = true;
    sound.addEventListener('click', e => {
      e.stopPropagation();
      this.top_.handler.setTabMuted(handleOf(id), !sound.hasAttribute('muted'));
    });
    row.appendChild(sound);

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

    this.fillMarks_(row, tab);
    this.fillIcon_(row, tab);
    const text = tab.title || tab.url;
    const title = row.querySelector<HTMLElement>('.title')!;
    if (title.textContent !== text) {
      title.textContent = text;
    }
  }

  // Loading and sound, as the Firefox build's rows show them.
  private fillMarks_(row: HTMLElement, tab: Tab) {
    const loading = tab.networkState === TabNetworkState.kWaiting ||
        tab.networkState === TabNetworkState.kLoading;
    row.toggleAttribute('busy', loading);
    row.querySelector<HTMLElement>('.spinner')!.hidden = !loading;
    const muted = tab.alertStates.includes(TabAlertState.kAudioMuting);
    const playing = tab.alertStates.includes(TabAlertState.kAudioPlaying);
    const sound = row.querySelector<HTMLElement>('.sound')!;
    sound.hidden = !muted && !playing;
    sound.toggleAttribute('muted', muted);
    const label = muted ? 'Unmute tab' : 'Mute tab';
    if (sound.title !== label) {
      sound.title = label;
      sound.setAttribute('aria-label', label);
    }
  }

  // The site's icon; without one, a letter tile (or a globe) in its place.
  private fillIcon_(row: HTMLElement, tab: Tab) {
    const text = tab.title || tab.url;
    const icon = row.querySelector<HTMLImageElement>('img.icon')!;
    const stand = row.querySelector<HTMLElement>('span.icon')!;
    // A blank tab has a globe, not a letter for "New Tab".
    const favicon = BLANK.has(tab.url) ? '' : tab.favicon.dataUrl;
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
      if (letter && tab.title && !BLANK.has(tab.url)) {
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
    // The spinner stands in for both while the page loads.
    const loading = row.hasAttribute('busy');
    icon.hidden = !favicon || loading;
    stand.hidden = !!favicon || loading;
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
    clear.title = 'Archive all unpinned tabs';
    clear.addEventListener('click', () => this.clear_());
    divider.appendChild(clear);
    return divider;
  }

  // Clear: the tabs below the line go to the Archive (so a Clear by mistake
  // can be undone). The window keeps a tab to show: the first pinned row, or
  // a new blank tab.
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
    this.top_.handler.clearTabs(ids.map(handleOf));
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
    // The new tab is blank; the command bar opens over it, as for Ctrl+T.
    row.addEventListener('click', async () => {
      await this.service_.createTabAt(null, null);
      this.top_.handler.editAddress();
    });
    return row;
  }
}

followLook();
const rows = document.querySelector<HTMLElement>('#rows')!;
const top = new Top();
const sidebar = new Sidebar(rows, top);
// For tests and the developer tools.
Object.assign(
    window, {arcla: {sidebar, top, spaces: sidebar.spaces, archive: sidebar.archive}});
