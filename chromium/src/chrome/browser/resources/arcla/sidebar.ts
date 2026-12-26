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

import {AddMenu} from './add_menu.js';
import {Archive} from './archive.js';
import {Downloads} from './downloads.js';
import {COLOURS, followLook, lookOf} from './look.js';
import {Boosts} from './boosts.js';
import {Github} from './github.js';
import {Mini} from './mini.js';
import {Spaces} from './spaces.js';
import {BLANK, iconTone, NEW_TAB, Top} from './top.js';
import {Update} from './update.js';
import type {TabHome} from './arcla.mojom-webui.js';

// A tab's id in the tab service is "number:type"; the page handler knows tabs
// by the number (the browser's handle of the tab).
function handleOf(id: string): string {
  return id.split(':')[0]!;
}

// How many folders a row of the list is in (0 for one in none).
function depthOf(row: HTMLElement): number {
  return Number(row.dataset['depth'] ?? 0) || 0;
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
  // The slot last shown, kept while the pointer rests on a row's middle.
  slot: number|null;
  // Held over the middle of a tab's row: a split view with it, in the making
  // (docs/firefox-design.md, "Split view").
  split: SplitHold|null;
  // Out over the page (a single tab): the browser shows the split it would
  // make there. The pointer's place on the screen, for the browser.
  overPage: boolean;
  screenX: number;
  screenY: number;
}

interface SplitHold {
  target: HTMLElement;
  // Where the target row is shown, in the list's coordinates.
  top: number;
  // The pointer's heights over the last moments, to average out a hand.
  samples: Array<{t: number, y: number}>;
  // Where the average settled and since when (3 px for lighting it, 8 px for
  // making it ready).
  stillY: number;
  stillSince: number;
  readyY: number;
  readySince: number;
  lit: boolean;
  ready: boolean;
  frame: number;
}

// The split's timing and distances, the Firefox build's
// (docs/firefox-design.md, "Making one by dragging").
const kSplitEdge = 4;
const kSplitAverageMs = 80;
const kSplitStillPx = 3;
const kSplitLightMs = 100;
const kSplitReadyPx = 8;
const kSplitReadyMs = 300;
const kSplitOffPx = 6;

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
  // The tab a Peek is open over: outlined, dashed.
  private peekOver_ = '';
  private unpinnedIds_: string[] = [];
  private firstPinnedId_: string|null = null;
  private shown_: Element|null = null;
  private readonly top_: Top;
  private readonly favs_ = document.querySelector<HTMLElement>('#favs')!;
  private tileById_ = new Map<string, HTMLElement>();
  // The window's pinned rows and folder holders, as the browser keeps them.
  private pinnedRows_ = new Set<string>();
  private holders_ = new Set<string>();
  // Folders inside folders: a folder's holder to its folder's holder.
  private parents_ = new Map<string, string>();
  // Each tab's space (by tab handle); the window shows one space's tabs.
  private tabSpaces_ = new Map<string, string>();
  // Favorites follow the logins: those made with other logins than the
  // space's on screen are not in it.
  private otherLogins_ = new Set<string>();
  private readonly spaces_: Spaces;
  get spaces(): Spaces {
    return this.spaces_;
  }
  private readonly archive_: Archive;
  private readonly downloads_: Downloads;
  private readonly boosts_: Boosts;
  // GitHub folders: what their rows show (github.ts).
  private readonly github_: Github;
  get github(): Github {
    return this.github_;
  }
  // A signed-out GitHub folder's one row, by the folder's key.
  private signInByKey_ = new Map<string, HTMLElement>();
  private ssoByKey_ = new Map<string, HTMLElement>();
  get archive(): Archive {
    return this.archive_;
  }

  get downloads(): Downloads {
    return this.downloads_;
  }
  // The tab on screen, to see it change (the Archive then closes, so that
  // tab is in sight).
  private activeTab_ = '';
  private folderById_ = new Map<string, HTMLElement>();
  // A split view's row (docs/firefox-design.md, "Split view"): one row that
  // holds its two tabs' rows, by the split's id.
  private splitById_ = new Map<string, HTMLElement>();
  // A folder whose name is to be typed, once it is drawn.
  private editHolder_: string|null = null;
  private drag_: RowDrag|null = null;
  // A drop is on its way to the browser: the rows stay where they were shown
  // until it has redrawn them in their new order.
  private dropping_ = 0;
  private free_: HTMLElement|null = null;
  private swallowClick_ = false;

  // Each pinned row's and favorite's own page, by tab handle (Arc's pinned
  // URL), and the titles of them already sent to be kept.
  private homes_ = new Map<string, TabHome>();
  private readonly homeTitles_ = new Map<string, string>();

  constructor(rows: HTMLElement, top: Top) {
    this.rows_ = rows;
    this.top_ = top;
    top.onTabMarks = (pinned, holders, spaces, otherLogins, parents, homes) => {
      this.pinnedRows_ = new Set(pinned);
      this.homes_ = homes;
      this.holders_ = new Set(holders);
      this.parents_ = parents;
      this.tabSpaces_ = spaces;
      this.otherLogins_ = new Set(otherLogins);
      this.queueDraw_();
    };
    this.spaces_ = new Spaces(top);
    new Mini(top);
    new Update(top);
    this.boosts_ = new Boosts(top);
    new AddMenu(top, this.spaces_, this.boosts_);
    this.github_ = new Github(top, () => this.queueDraw_());
    this.archive_ = new Archive(top, this.spaces_);
    this.downloads_ = new Downloads(top);
    // One list at a time in the place of the rows.
    this.downloads_.onOpen = () => this.archive_.toggle(false);
    this.archive_.onOpen = () => this.downloads_.toggle(false);
    this.spaces_.onChange = () => {
      this.archive_.spacesChanged();
      this.queueDraw_();
    };
    top.onPeek = over => {
      this.peekOver_ = over;
      this.queueDraw_();
    };
    top.onSidebarMenu = what => {
      if (what === 'newTab') {
        this.openNewTab_();
      } else if (what === 'archive') {
        this.archive_.toggle(true);
      } else if (what === 'downloads') {
        this.downloads_.toggle(true);
      } else if (what === 'addSite') {
        this.spaces_.openAddSite();
      } else if (what === 'boost') {
        this.boosts_.open();
      } else if (what === 'newSpace') {
        this.spaces_.newSpace();
      } else if (what === 'editSpace') {
        this.spaces_.openEditor();
      } else if (what === 'newProfile' || what === 'changeProfile') {
        // Profiles, as in Arc's New Profile and Change Profile.
        this.spaces_.openPicker(what === 'newProfile');
      } else if (what === 'profiles') {
        this.spaces_.openProfiles();
      } else if (what === 'clear') {
        this.clear_();
      } else if (what === 'collapseFolders' || what === 'expandFolders') {
        // The command bar's Collapse All Folders and Expand All Folders: the
        // folders of this space, nested ones too.
        const open = what === 'expandFolders';
        for (const row of this.rows_.querySelectorAll<HTMLElement>(
                 '.row.folder[data-holder]')) {
          if (row.hasAttribute('open') !== open) {
            this.top_.handler.setFolderOpen(row.dataset['holder']!, open);
          }
        }
      } else if (what.startsWith('mode:')) {
        // Switch to Dark Mode, Light Mode, Automatic Appearance: the space's
        // Appearance, as its menu sets it.
        const space = this.spaces_.active;
        const mode = what.slice(5);
        if (space && ['auto', 'light', 'dark'].includes(mode)) {
          this.top_.handler.updateSpace({...space, mode});
        }
      }
    };
    // The sidebar's own menu, where there is no row or tile.
    document.addEventListener('contextmenu', e => {
      const target = e.target as Element;
      if (e.defaultPrevented || target.closest('input, textarea')) {
        return;
      }
      e.preventDefault();
      if (!target.closest('.row.tab, .row.split, .fav, button, #pill')) {
        top.handler.showSidebarMenu(e.clientX, e.clientY);
      }
    });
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
    // Either half of a split drags the whole split.
    const row = tile ?? folder ?? target.closest<HTMLElement>('.row.split') ??
        target.closest<HTMLElement>('.row.tab');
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
      slot: null,
      split: null,
      overPage: false,
      screenX: e.screenX,
      screenY: e.screenY,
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
        // The folder's rows go with it (and the folders in it): one block,
        // as tall as all of them.
        const depth = depthOf(drag.row);
        for (let i = drag.from + 1; i < drag.items.length &&
             depthOf(drag.items[i]!) > depth; ++i) {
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
    drag.screenX = e.screenX;
    drag.screenY = e.screenY;
    this.dragUpdate_(e.clientX, e.clientY);
  }

  // Where the row would land with the pointer at (x, y), and the rows parted
  // to show it.
  private dragUpdate_(clientX: number, clientY: number) {
    const drag = this.drag_!;
    // A tab taken out over the page (docs/firefox-design.md, "Split view",
    // "On the page"): its row stays in the list, fainter, and the browser
    // shows the split it would make with the page there.
    if (drag.kind === 'row' && drag.row.classList.contains('tab') &&
        clientX >= document.documentElement.clientWidth) {
      this.pageOver_();
      return;
    }
    if (drag.overPage) {
      this.pageLeave_();
    }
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
      // first. A folder goes into another one so too, by its name row (not
      // a GitHub folder, either way).
      const isFolderDrag = drag.kind === 'folder';
      const middle = want +
          (isFolderDrag ? drag.row.offsetHeight : drag.pitch) / 2;
      const overFolder =
          (isFolderDrag && drag.row.dataset['ghkey']) ? -1 :
          others.findIndex((item, j) =>
              item.classList.contains('folder') && !item.dataset['ghkey'] &&
              middle > closedTop(j) + 6 &&
              middle < closedTop(j) +
                      (isFolderDrag ? item.offsetHeight : drag.pitch) - 6);
      if (overFolder >= 0) {
        slot = overFolder + 1;
      } else {
        let best = Infinity;
        for (let k = 0; k <= others.length; ++k) {
          // Not between the divider and New Tab.
          if (divider >= 0 && k === divider + 1) {
            continue;
          }
          // A GitHub folder holds only what GitHub puts in it: no place
          // among its rows.
          if (others[k]?.hasAttribute('gh') ||
              others[k]?.classList.contains('ghsignin')) {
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
        // A row moves aside only once the pointer is past its middle part
        // (docs/firefox-design.md, "Split view"): over it, the place shown
        // stays, and held there a tab makes a split with it.
        const was = drag.slot;
        if (drag.kind === 'row' && was !== null && slot !== null &&
            Math.abs(slot - was) === 1) {
          const j = slot > was ? was : was - 1;
          const item = others[j];
          const y = this.listY_(clientY);
          const top = closedTop(j) + (j >= was ? drag.pitch : 0);
          if (item && (item.classList.contains('tab') ||
                       item.classList.contains('split')) &&
              (slot > was ? y < top + item.offsetHeight - kSplitEdge :
                            y > top + kSplitEdge)) {
            slot = was;
          }
        }
      }
      if (drag.kind === 'folder' && overFolder >= 0) {
        const target = others[overFolder]!;
        target.toggleAttribute('droptarget', true);
        drop = {place: 'folder', folder: target.dataset['holder'] ?? '',
                before: ''};
      } else {
        drop = drag.kind === 'folder' ?
            this.folderDropAt_(others[slot!]) :
            this.dropAt_(others, slot!, divider, overFolder >= 0);
      }
    }

    // The rows part: those after the dragged one close up, those from the
    // slot on make room.
    others.forEach((item, j) => {
      const shift = (lifted && origin[j]! > drag.from ? -drag.pitch : 0) +
          (slot !== null && j >= slot ? drag.pitch : 0);
      item.style.transform = shift ? `translateY(${shift}px)` : '';
    });
    drag.slotTop = slot !== null ? slotTop(slot) : want;
    drag.slot = slot;
    drag.drop = drop;
    // Over the middle of the row next to the place shown, held still, a
    // single tab makes a split view with that row.
    this.splitHold_(
        !overFavorites ? this.splitTarget_(others, closedTop, clientY) : null,
        clientY);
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
    if (drag.split?.lit) {
      this.splitLook_();
      return;
    }
    drag.row.toggleAttribute('infolder', drop.place === 'folder');
    // As deep as it would be there.
    const into = drop.place === 'folder' ?
        [...this.folderById_.values()].find(
            folder => folder.dataset['holder'] === drop.folder) :
        undefined;
    drag.row.style.setProperty(
        '--arcla-depth', String(into ? depthOf(into) + 1 : 0));
    // Over the favorites it is drawn as its tile there instead.
    drag.row.toggleAttribute('asfavorite', overFavorites);
    drag.row.style.transform =
        `translateY(${want - drag.tops[drag.from]!}px)`;
  }

  // The tab's row the pointer is over the middle of, if a split can be made
  // with it: a single tab (not a split, a favorite or a folder), next to the
  // place shown, so that a drag travelling past rows makes none. Once held,
  // the pointer may be up to kSplitOffPx off it.
  private splitTarget_(others: HTMLElement[], closedTop: (j: number) => number,
                       clientY: number): {target: HTMLElement, top: number}|
      null {
    const drag = this.drag_!;
    // (Not with a GitHub folder's row, dragged or under the pointer.)
    if (drag.kind !== 'row' || !drag.row.classList.contains('tab') ||
        drag.row.hasAttribute('gh') || drag.slot === null) {
      return null;
    }
    const y = this.listY_(clientY);
    const shownTop = (j: number) => closedTop(j) +
        (drag.slot !== null && j >= drag.slot ? drag.pitch : 0);
    for (let j = 0; j < others.length; ++j) {
      const item = others[j]!;
      if (!item.classList.contains('tab') || item.hasAttribute('gh')) {
        continue;
      }
      const top = shownTop(j);
      const height = item.offsetHeight;
      const holding = drag.split?.target === item;
      const edge = holding ? -kSplitOffPx : kSplitEdge;
      if (y <= top + edge || y >= top + height - edge) {
        continue;
      }
      const next = j === drag.slot - 1 || j === drag.slot;
      if (holding || next) {
        return {target: item, top};
      }
    }
    return null;
  }

  // Keeps the hold over `held` (or ends it): its time runs in animation
  // frames, since a still pointer sends no events.
  private splitHold_(held: {target: HTMLElement, top: number}|null,
                     clientY: number) {
    const drag = this.drag_!;
    if (!held) {
      this.splitEnd_();
      return;
    }
    const now = performance.now();
    if (drag.split?.target !== held.target) {
      this.splitEnd_();
      drag.split = {
        target: held.target,
        top: held.top,
        samples: [],
        stillY: clientY,
        stillSince: now,
        readyY: clientY,
        readySince: now,
        lit: false,
        ready: false,
        frame: 0,
      };
    }
    drag.split.samples.push({t: now, y: clientY});
    if (!drag.split.frame) {
      this.splitTick_();
    }
  }

  private splitTick_() {
    const hold = this.drag_?.split;
    if (!hold) {
      return;
    }
    const now = performance.now();
    hold.samples = hold.samples.filter(
        (s, i, all) => now - s.t <= kSplitAverageMs || i === all.length - 1);
    const y = hold.samples.reduce((sum, s) => sum + s.y, 0) /
        hold.samples.length;
    if (Math.abs(y - hold.stillY) > kSplitStillPx) {
      hold.stillY = y;
      hold.stillSince = now;
    }
    if (Math.abs(y - hold.readyY) > kSplitReadyPx) {
      hold.readyY = y;
      hold.readySince = now;
    }
    const lit = hold.lit || now - hold.stillSince >= kSplitLightMs;
    const ready = lit && now - hold.readySince >= kSplitReadyMs;
    if (lit !== hold.lit || ready !== hold.ready) {
      hold.lit = lit;
      hold.ready = ready;
      this.splitLook_();
    }
    hold.frame = ready ? 0 : requestAnimationFrame(() => {
      hold.frame = 0;
      this.splitTick_();
    });
  }

  // Lit: the row held over is the split's box, and the dragged row its right
  // half, 2 in from the box's edges. Ready: a drop makes it.
  private splitLook_() {
    const drag = this.drag_!;
    const hold = drag.split!;
    const target = hold.target;
    target.toggleAttribute('splitting', hold.lit);
    drag.row.toggleAttribute('halved', hold.lit);
    drag.row.toggleAttribute('splitready', hold.ready);
    if (!hold.lit) {
      return;
    }
    const half = (target.offsetWidth - 6) / 2;
    const x = target.offsetLeft - drag.row.offsetLeft + 4 + half;
    drag.row.style.width = `${half}px`;
    drag.row.style.transform = `translate(${x}px, ${
        hold.top + 2 - drag.tops[drag.from]!}px)`;
  }

  private pageOver_() {
    const drag = this.drag_!;
    this.splitEnd_();
    if (!drag.overPage) {
      drag.overPage = true;
      drag.row.toggleAttribute('overpage', true);
      for (const item of drag.items) {
        item.style.transform = '';
      }
      drag.row.toggleAttribute(
          'infolder', drag.row.dataset['wasInFolder'] === 'true');
      drag.row.style.setProperty('--arcla-depth', String(depthOf(drag.row)));
      drag.row.removeAttribute('asfavorite');
      this.divider_.removeAttribute('pinning');
      for (const folder of this.folderById_.values()) {
        folder.removeAttribute('droptarget');
      }
    }
    this.top_.handler
        .dragOverPage(handleOf(drag.id), Math.round(drag.screenX),
                      Math.round(drag.screenY))
        .then(({offered}) => {
          if (this.drag_ === drag && drag.overPage) {
            drag.row.toggleAttribute('pageoffered', offered);
          }
        });
  }

  private pageLeave_() {
    const drag = this.drag_!;
    drag.overPage = false;
    drag.row.removeAttribute('overpage');
    drag.row.removeAttribute('pageoffered');
    this.top_.handler.endDragOverPage();
  }

  private splitEnd_() {
    const drag = this.drag_;
    const hold = drag?.split;
    if (!drag || !hold) {
      return;
    }
    cancelAnimationFrame(hold.frame);
    hold.target.removeAttribute('splitting');
    drag.row.removeAttribute('halved');
    drag.row.removeAttribute('splitready');
    drag.row.style.width = '';
    drag.split = null;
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
        (next?.classList.contains('tab') || next?.classList.contains('split')) ? handleOf(next.dataset['id']!) : '';
    return {place: 'pinned', folder: '', before};
  }

  private dropAt_(others: HTMLElement[], k: number, divider: number,
                  intoFolder: boolean): Drop {
    const prev = others[k - 1];
    const next = others[k];
    // (A split's row goes by its left tab.)
    const isTab = (e?: HTMLElement) =>
        !!e?.classList.contains('tab') || !!e?.classList.contains('split');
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
    // Right before a folder inside a folder: last in the folder that one is
    // in (its own rows come before the folders in it).
    if (isFolder(next) && next!.hasAttribute('infolder')) {
      const parent = [...this.folderById_.values()].find(
          folder => folder.dataset['holder'] === next!.dataset['parent']);
      return {place: 'folder', folder: mark(parent ?? null), before: ''};
    }
    if (next?.hasAttribute('infolder')) {
      return {place: 'folder', folder: mark(folderOf(k)), before: tabHandle(next)};
    }
    if (isFolder(prev) && !prev!.dataset['ghkey'] &&
        (intoFolder || prev!.hasAttribute('open'))) {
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
    if (drag.started && drag.overPage) {
      // Let go over the page: the browser makes the split if it offered one.
      this.swallowClick_ = true;
      this.rows_.releasePointerCapture(e.pointerId);
      this.top_.handler.dropOnPage(handleOf(drag.id), Math.round(e.screenX),
                                   Math.round(e.screenY));
      this.drag_ = null;
      this.dragClear_();
      return;
    }
    if (drag.started && drag.split?.ready) {
      // The split is made where it was shown: the tab held over on the left,
      // the dragged one on the right, on screen.
      this.swallowClick_ = true;
      cancelAnimationFrame(drag.split.frame);
      this.rows_.releasePointerCapture(e.pointerId);
      this.top_.handler.makeSplit(handleOf(drag.split.target.dataset['id']!),
                                  handleOf(drag.id));
      const token = ++this.dropping_;
      setTimeout(() => {
        if (this.dropping_ === token) {
          this.dragClear_();
        }
      }, 1000);
      this.drag_ = null;
      return;
    }
    this.splitEnd_();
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
    this.splitEnd_();
    if (this.drag_.overPage) {
      this.top_.handler.endDragOverPage();
    }
    const drag = this.drag_;
    this.drag_ = null;
    if (drag.started) {
      if (drag.kind === 'row') {
        drag.row.toggleAttribute(
            'infolder', drag.row.dataset['wasInFolder'] === 'true');
        drag.row.style.setProperty(
            '--arcla-depth', String(depthOf(drag.row)));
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
    // (With the rows in a split's box: a split just made holds the rows that
    // were dragged and held over.)
    for (const item of this.rows_.querySelectorAll('#rows > *, .row.split > *')) {
      (item as HTMLElement).style.transform = '';
      item.removeAttribute('dragging');
      item.removeAttribute('droptarget');
      item.removeAttribute('asfavorite');
      item.removeAttribute('carried');
      item.removeAttribute('splitting');
      item.removeAttribute('halved');
      item.removeAttribute('splitready');
      item.removeAttribute('overpage');
      item.removeAttribute('pageoffered');
      (item as HTMLElement).style.width = '';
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
      if (this.downloads_.isOpen) {
        this.downloads_.toggle(false);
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
    this.drawFavorites_(
        favorites.filter(tab => !this.otherLogins_.has(handleOf(tab.id))));
    // GitHub folders follow the tab on screen and the pages of the site.
    const all: Tab[] = [];
    this.tabs_(this.root_, false, all);
    this.github_.tabs([...favorites, ...all].map(tab => ({
      handle: handleOf(tab.id),
      url: tab.url,
      active: tab.isActive,
    })));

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

    // The splits: which split each tab is in.
    const splitOf = new Map<string, string>();
    const findSplits = (node: Container|null) => {
      for (const child of node?.children ?? []) {
        if (child.data.splitTab) {
          for (const half of child.children) {
            if (half.data.tab) {
              splitOf.set(half.data.tab.id, child.data.splitTab.id);
            }
          }
        }
        findSplits(child);
      }
    };
    findSplits(this.root_);

    // Rows are kept and changed in place: a row that is redrawn from nothing
    // while the mouse is down on it never gets its click.
    const seen = new Set<string>();
    const setDepth = (row: HTMLElement, depth: number) => {
      row.dataset['depth'] = String(depth);
      row.style.setProperty('--arcla-depth', String(depth));
    };
    const rows: HTMLElement[] = [];
    const halves = new Map<HTMLElement, number>();
    // `depth`: how many folders the row is in.
    const add = (tab: Tab, isPinned: boolean, depth = 0) => {
      const inFolder = depth > 0;
      let row = this.rowById_.get(tab.id);
      if (!row) {
        row = this.row_(tab.id);
        this.rowById_.set(tab.id, row);
      }
      this.fill_(row, tab, isPinned);
      seen.add(tab.id);
      const split = splitOf.get(tab.id);
      row.toggleAttribute('half', !!split);
      if (!split) {
        row.toggleAttribute('infolder', inFolder);
        setDepth(row, depth);
        rows.push(row);
        return;
      }
      // A half: in its split's row, which is the row in the list (and goes
      // by its left tab's id there).
      row.toggleAttribute('infolder', false);
      let box = this.splitById_.get(split);
      if (!box) {
        box = document.createElement('div');
        box.className = 'row split';
        box.dataset['split'] = split;
        this.splitById_.set(split, box);
      }
      seen.add(split);
      const place = halves.get(box) ?? 0;
      if (place === 0) {
        box.dataset['id'] = tab.id;
        box.toggleAttribute('infolder', inFolder);
        setDepth(box, depth);
        box.toggleAttribute('pinned', isPinned);
        rows.push(box);
      }
      if (box.children[place] !== row) {
        box.insertBefore(row, box.children[place] ?? null);
      }
      halves.set(box, place + 1);
      box.toggleAttribute('selected', [...box.children].some(
          half => half.hasAttribute('selected')));
    };
    let firstPinned: string|null = null;
    // Folders inside folders (as in Arc): each folder's holder, and the
    // folders right in each one, by its holder. One whose folder is not shown
    // (or that is in a loop of them) is shown on its own.
    const holderOf = new Map<Container, string>();
    const byHolder = new Map<string, Container>();
    for (const item of above) {
      if ('folder' in item) {
        const tabs: Tab[] = [];
        this.tabs_(item.folder, false, tabs);
        const holder = tabs.find(isHolder);
        if (holder) {
          holderOf.set(item.folder, handleOf(holder.id));
          byHolder.set(handleOf(holder.id), item.folder);
        }
      }
    }
    const parentOf = (folder: Container): string|null => {
      const holder = holderOf.get(folder);
      const parent = holder ? this.parents_.get(holder) : undefined;
      if (!parent || !byHolder.has(parent)) {
        return null;
      }
      // Not in a loop.
      const met = new Set([holder!]);
      for (let at: string|undefined = parent; at;
           at = this.parents_.get(at)) {
        if (met.has(at) || met.size > 32) {
          return null;
        }
        met.add(at);
      }
      return parent;
    };
    const childrenOf = new Map<string, Container[]>();
    for (const item of above) {
      if ('folder' in item) {
        const parent = parentOf(item.folder);
        if (parent) {
          childrenOf.set(
              parent, [...(childrenOf.get(parent) ?? []), item.folder]);
        }
      }
    }
    const hasActive = (folder: Container, depth = 0): boolean => {
      const tabs: Tab[] = [];
      this.tabs_(folder, false, tabs);
      return tabs.some(tab => tab.isActive && !isHolder(tab)) ||
          (depth < 32 &&
           (childrenOf.get(holderOf.get(folder) ?? '') ?? [])
               .some(child => hasActive(child, depth + 1)));
    };
    // `shown`: the folders it is in are open. A closed folder still shows the
    // tab on screen, as Firefox keeps it (and the folders it is in).
    const drawFolder = (folder: Container, depth: number, shown: boolean) => {
      if (depth > 32 || (!shown && !hasActive(folder))) {
        return;
      }
      const tabs: Tab[] = [];
      this.tabs_(folder, false, tabs);
      const holder = tabs.find(isHolder) ?? tabs[0];
      const real = tabs.filter(tab => !isHolder(tab));
      const data = folder.data.tabGroup!;
      const open = !data.data.isCollapsed;
      const row = this.folderRow_(data.id, data.data.title, open, holder);
      row.toggleAttribute('infolder', depth > 0);
      const parent = parentOf(folder);
      if (parent) {
        row.dataset['parent'] = parent;
      } else {
        delete row.dataset['parent'];
      }
      setDepth(row, depth);
      rows.push(row);
      seen.add(data.id);
      const inside = open && shown;
      // A GitHub folder that is not signed in has one row, which opens the
      // site's sign-in page.
      const gh = holder ? this.github_.folder(handleOf(holder.id)) : null;
      if (gh?.signedOut && inside) {
        const signIn = this.signInRow_(gh.key);
        setDepth(signIn, depth + 1);
        rows.push(signIn);
        seen.add('signin ' + gh.key);
      }
      // One whose organization GitHub left out until you sign in to its
      // single sign-on has a row for that, above its pull requests.
      for (const org of inside ? gh?.sso ?? [] : []) {
        const sso = this.ssoRow_(gh!.key, org);
        setDepth(sso, depth + 1);
        rows.push(sso);
        seen.add('sso ' + gh!.key + ' ' + org);
      }
      for (const tab of real) {
        if (inside || tab.isActive) {
          add(tab, true, depth + 1);
        }
      }
      firstPinned ??= real[0]?.id ?? null;
      for (const child of childrenOf.get(holderOf.get(folder) ?? '') ?? []) {
        drawFolder(child, depth + 1, inside);
      }
    };
    for (const item of above) {
      if ('tab' in item) {
        add(item.tab, true);
        firstPinned ??= item.tab.id;
        continue;
      }
      if (!parentOf(item.folder)) {
        drawFolder(item.folder, 0, true);
      }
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
    for (const id of [...this.splitById_.keys()]) {
      if (!seen.has(id)) {
        this.splitById_.delete(id);
      }
    }
    for (const key of [...this.signInByKey_.keys()]) {
      if (!seen.has('signin ' + key)) {
        this.signInByKey_.delete(key);
      }
    }
    for (const key of [...this.ssoByKey_.keys()]) {
      if (!seen.has('sso ' + key)) {
        this.ssoByKey_.delete(key);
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
    // A split's row holds its two halves and nothing else.
    for (const [box, count] of halves) {
      while (box.children.length > count) {
        box.lastElementChild!.remove();
      }
    }
    if (this.dropping_ && !this.drag_) {
      this.dragClear_();
    }
    if (this.editHolder_) {
      this.editFolderName_(this.editHolder_);
    }
    this.fit_();
    // The row on screen is kept in sight.
    const selected = this.rows_.querySelector('.row.tab[selected]')
                         ?.closest('#rows > *') ?? null;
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
          // A GitHub folder opened after longer than its interval asks
          // again.
          if (self.dataset['ghkey'] && !self.hasAttribute('open')) {
            this.github_.refreshIfDue(self.dataset['ghkey']);
          }
          this.top_.handler.setFolderOpen(
              self.dataset['holder'], !self.hasAttribute('open'));
        }
      });
      row.addEventListener('contextmenu', e => {
        e.preventDefault();
        if (self.dataset['ghkey']) {
          this.github_.showMenu(
              self.dataset['ghkey'], Math.round(e.clientX),
              Math.round(e.clientY));
        } else if (self.dataset['holder']) {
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
    // A GitHub folder: its own icon, how many of its rows changed, and lit
    // while its menu is open.
    const gh = holder ? this.github_.folder(handleOf(holder.id)) : null;
    const count = gh ? this.github_.count(gh.key) : 0;
    if (gh) {
      row.dataset['ghkey'] = gh.key;
      row.setAttribute('github', gh.kind);
    } else {
      delete row.dataset['ghkey'];
      row.removeAttribute('github');
    }
    if (count) {
      row.setAttribute('count', String(count));
    } else {
      row.removeAttribute('count');
    }
    row.toggleAttribute('menuopen', !!gh && this.github_.menuOpen === gh.key);
    return row;
  }

  // "Sign in to GitHub": the one row of a folder that is not signed in.
  private signInRow_(key: string): HTMLElement {
    let row = this.signInByKey_.get(key);
    if (!row) {
      row = document.createElement('div');
      row.className = 'row ghsignin';
      row.setAttribute('role', 'button');
      row.toggleAttribute('infolder', true);
      const icon = document.createElement('span');
      icon.className = 'icon mask';
      row.appendChild(icon);
      const title = document.createElement('span');
      title.className = 'title';
      title.textContent = 'Sign in to GitHub';
      row.appendChild(title);
      row.addEventListener('click', () => this.github_.signIn(key));
      row.addEventListener('contextmenu', e => {
        e.preventDefault();
        e.stopPropagation();
      });
      this.signInByKey_.set(key, row);
    }
    return row;
  }

  // "Sign in to <organization> (SSO)": its single sign-on, for a folder
  // whose list GitHub gave without that organization's pull requests.
  private ssoRow_(key: string, org: string): HTMLElement {
    let row = this.ssoByKey_.get(key + ' ' + org);
    if (!row) {
      row = document.createElement('div');
      row.className = 'row ghsignin ghsso';
      row.setAttribute('role', 'button');
      row.toggleAttribute('infolder', true);
      const icon = document.createElement('span');
      icon.className = 'icon mask';
      row.appendChild(icon);
      const title = document.createElement('span');
      title.className = 'title';
      title.textContent = `Sign in to ${org} (SSO)`;
      row.appendChild(title);
      row.title = `GitHub shows ${org}'s pull requests once you sign in ` +
          'with its single sign-on';
      row.addEventListener('click', () => this.github_.signIn(key, org));
      row.addEventListener('contextmenu', e => {
        e.preventDefault();
        e.stopPropagation();
      });
      this.ssoByKey_.set(key + ' ' + org, row);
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
      const away = this.away_(handleOf(tab.id), tab);
      tile.title = (away && away.title) || tab.title || tab.url;
      tile.setAttribute('aria-label', tile.title);
      tile.toggleAttribute('selected', tab.isActive);
      tile.toggleAttribute('peekover', handleOf(tab.id) === this.peekOver_);
      this.fillIcon_(tile, away ? this.homeTab_(tab, away) : tab);
      this.fillHome_(tile, handleOf(tab.id), tab, away);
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
    this.homeOn_(tile, id);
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

  // Folders inside folders, by their holders (a folder row's data-holder);
  // as the folder menu's New Folder Inside and Move Out of Folder do.
  nestFolder(holder: string, parent: string) {
    this.top_.handler.nestFolder(holder, parent);
  }

  newFolderIn(holder: string) {
    this.top_.handler.newFolderIn(holder);
  }

  moveTab(id: string, place: string, folder: string, before: string) {
    this.top_.handler.moveTab(handleOf(id), place, folder, before);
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
    this.homeOn_(row, id);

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
    row.toggleAttribute('peekover', handleOf(tab.id) === this.peekOver_);
    row.toggleAttribute('pinned', pinned);

    this.fillMarks_(row, tab);
    const handle = handleOf(tab.id);
    const away = this.away_(handle, tab);
    this.fillIcon_(row, away ? this.homeTab_(tab, away) : tab);
    this.fillHome_(row, handle, tab, away);
    // A row of a GitHub folder: its pull request's state in its icon, a dot
    // when it changed since it was last opened, and the pull request's title
    // (the page's own repeats the repository and the number).
    const gh = this.github_.row(handle);
    if (gh) {
      row.setAttribute('gh', gh.state);
      row.dataset['ghkind'] = this.github_.state[gh.key]?.kind ?? 'pulls';
      if (row.title !== gh.tip) {
        row.title = gh.tip;
      }
      row.querySelector<HTMLElement>('img.icon')!.hidden = true;
      row.querySelector<HTMLElement>('.icon.spinner')!.hidden = true;
      const stand = row.querySelector<HTMLElement>('span.icon')!;
      stand.className = 'icon mask';
      stand.textContent = '';
      stand.style.removeProperty('--icon');
      stand.hidden = false;
    } else if (row.hasAttribute('gh')) {
      row.removeAttribute('gh');
      delete row.dataset['ghkind'];
      row.removeAttribute('title');
    }
    row.toggleAttribute('ghnew', !!gh?.changed);
    // On another page than its own, the row keeps its own page's title, as
    // Arc's pinned tabs do; the page it is on is in its tip.
    if (!gh) {
      const tip = away ? `${tab.title || tab.url}\n${tab.url}` : '';
      if ((row.getAttribute('title') ?? '') !== tip) {
        if (tip) {
          row.title = tip;
        } else {
          row.removeAttribute('title');
        }
      }
    }
    const text = (gh && (away ? gh.item?.title : this.github_.title(handle, tab.url))) ||
        (away && away.title) || tab.title || tab.url;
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
  // Pages' icons as the browser keeps them, for tabs not loaded yet.
  private historyIcons_ = new Map<string, string>();

  private fillIcon_(row: HTMLElement, tab: Tab) {
    const text = tab.title || tab.url;
    const icon = row.querySelector<HTMLImageElement>('img.icon')!;
    const stand = row.querySelector<HTMLElement>('span.icon')!;
    // A blank tab has a globe, not a letter for "New Tab".
    let favicon = BLANK.has(tab.url) ? '' : tab.favicon.dataUrl;
    // A tab restored but not loaded yet has no icon of its own: the one the
    // browser keeps for its page, as Arc shows it (asked once a page).
    if (!favicon && tab.networkState === TabNetworkState.kNone &&
        /^https?:/.test(tab.url)) {
      const known = this.historyIcons_.get(tab.url);
      if (known === undefined) {
        this.historyIcons_.set(tab.url, '');
        const url = tab.url;
        this.top_.handler.historyIcon(url).then(({dataUrl}) => {
          if (dataUrl) {
            this.historyIcons_.set(url, dataUrl);
            if (row.isConnected && !icon.getAttribute('src')) {
              this.fillIcon_(row, tab);
            }
          }
        });
      }
      favicon = known || '';
    }
    if (favicon) {
      if (icon.getAttribute('src') !== favicon) {
        // A black (or white) logo is drawn inverted where it would not be
        // seen, as Arc does: GitHub's pages have both.
        icon.removeAttribute('arcla-icon-tone');
        icon.addEventListener('load', () => {
          if (icon.getAttribute('src') === favicon) {
            const tone = iconTone(icon);
            if (tone) {
              icon.setAttribute('arcla-icon-tone', tone);
            }
          }
        }, {once: true});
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

  // Arc's pinned URL: a pinned row or a favorite whose tab went to another
  // page keeps its own page's icon (and a row its title), with a slash
  // before the title; a click on the icon takes the tab back.
  private homeOn_(element: HTMLElement, id: string) {
    const slash = document.createElement('span');
    slash.className = 'slash';
    slash.textContent = '/';
    slash.hidden = true;
    element.appendChild(slash);
    const back = document.createElement('button');
    back.className = 'home';
    back.title = 'Back to Pinned URL';
    back.setAttribute('aria-label', 'Back to Pinned URL');
    back.hidden = true;
    back.addEventListener('click', e => {
      e.stopPropagation();
      this.service_.activateTab(id);
      this.top_.handler.goHome(handleOf(id));
    });
    element.appendChild(back);
  }

  // The tab's own page, when the tab is on another one; null otherwise (and
  // for a tab that is neither a pinned row nor a favorite).
  private away_(handle: string, tab: Tab): TabHome|null {
    const home = this.homes_.get(handle);
    if (!home || !tab.url || BLANK.has(tab.url)) {
      return null;
    }
    // A GitHub folder's row is on its pull request on any of its pages. (A
    // row made before rows kept their page is given its pull request's.)
    const gh = this.github_.row(handle);
    if (gh?.item && gh.item.url && home.url !== gh.item.url &&
        this.homeTitles_.get(`gh:${handle}`) !== gh.item.url) {
      this.homeTitles_.set(`gh:${handle}`, gh.item.url);
      this.top_.handler.setGithubHome(handle, gh.item.url, gh.item.title);
    }
    if (gh) {
      const rest = tab.url.startsWith(home.url) ?
          tab.url.slice(home.url.length) : null;
      return rest !== null && /^($|[/?#])/.test(rest) ? null : home;
    }
    let now: URL;
    let own: URL;
    try {
      now = new URL(tab.url);
      own = new URL(home.url);
    } catch (e) {
      return null;
    }
    // A page under its own is on it too (a pull request's commits under the
    // pull request), unless its own is the site's front page.
    const path = (u: URL) => u.pathname.replace(/(.)\/+$/, '$1');
    const at = path(now);
    const mine = path(own);
    const under = at === mine || (mine !== '/' && at.startsWith(mine + '/'));
    return now.origin !== own.origin || !under ? home : null;
  }

  // The row's own page, drawn as a tab not loaded: its icon is the one the
  // browser keeps for that page.
  private homeTab_(tab: Tab, home: TabHome): Tab {
    return {
      ...tab,
      url: home.url,
      title: home.title || tab.title,
      favicon: {...tab.favicon, dataUrl: ''},
      networkState: TabNetworkState.kNone,
    };
  }

  private fillHome_(
      element: HTMLElement, handle: string, tab: Tab, away: TabHome|null) {
    element.toggleAttribute('away', !!away);
    element.querySelector<HTMLElement>('.slash')!.hidden = !away;
    element.querySelector<HTMLElement>('.home')!.hidden = !away;
    // Its own page's title as the page last had it, kept with the tab.
    const home = this.homes_.get(handle);
    const loading = tab.networkState === TabNetworkState.kWaiting ||
        tab.networkState === TabNetworkState.kLoading;
    if (home && !away && !loading && tab.title && tab.title !== tab.url &&
        tab.title !== home.title && this.homeTitles_.get(handle) !== tab.title) {
      this.homeTitles_.set(handle, tab.title);
      this.top_.handler.setHomeTitle(handle, tab.title);
    }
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
    row.addEventListener('click', () => this.openNewTab_());
    return row;
  }

  // As Ctrl+T: the command bar over the page on screen (a blank tab only
  // when there is none).
  private openNewTab_() {
    this.top_.handler.newTabBar();
  }
}

followLook();
const rows = document.querySelector<HTMLElement>('#rows')!;
const top = new Top();
const sidebar = new Sidebar(rows, top);
// For tests and the developer tools.
Object.assign(
    window, {
      arcla: {
        sidebar,
        top,
        spaces: sidebar.spaces,
        archive: sidebar.archive,
        downloads: sidebar.downloads,
        github: sidebar.github,
        look: {COLOURS, lookOf},
      },
    });
