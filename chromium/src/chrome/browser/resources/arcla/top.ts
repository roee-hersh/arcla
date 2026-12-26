// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The top of the sidebar: back, forward, reload, and the address pill, which
// shows the name of the site on screen (docs/firefox-design.md, "Sidebar, top
// to bottom"; the Firefox build's updatePill and fitSite).

import {PageCallbackRouter, PageHandlerFactory, PageHandlerRemote} from './arcla.mojom-webui.js';
import type {ArchivedTab, Boost, DownloadRow, ExtensionButton, GithubMarks, MiniPlayer, PageState, Space, SpaceProfile, TabHome} from './arcla.mojom-webui.js';
import {isMac} from './platform.js';

// A new tab with no page in it. Its pill holds a quiet prompt.
export const BLANK = new Set([
  'about:blank',
  'chrome://arcla/blank.html',
  'chrome://newtab/',
  'chrome://new-tab-page/',
  'chrome://new-tab-page-third-party/',
]);

// A new tab with nothing loaded in it: it is no row in the list (the command
// bar over the page stands for it).
export const NEW_TAB = new Set([
  'chrome://newtab/',
  'chrome://arcla/blank.html',
  'chrome://new-tab-page/',
]);

// An icon that is mostly dark and without colour (a black logo): drawn light
// in a dark space. (Its pixels can be read: it is a data: URL.)
export function darkIcon(img: HTMLImageElement): boolean {
  return iconTone(img) === 'dark';
}

// 'dark' for a black logo, 'light' for a white one (GitHub's icon when the
// system is dark), '' otherwise: each is drawn inverted where it would not be
// seen (a dark space; a light one).
export function iconTone(img: HTMLImageElement): 'dark'|'light'|'' {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 16;
  const context = canvas.getContext('2d', {willReadFrequently: true});
  if (!context) {
    return '';
  }
  context.drawImage(img, 0, 0, 16, 16);
  const data = context.getImageData(0, 0, 16, 16).data;
  let seen = 0;
  let light = 0;
  let colour = 0;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3]! < 128) {
      continue;
    }
    const r = data[i]!, g = data[i + 1]!, b = data[i + 2]!;
    seen++;
    light += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    colour += (Math.max(r, g, b) - Math.min(r, g, b)) / 255;
  }
  if (seen === 0 || colour / seen >= 0.15) {
    return '';
  }
  return light / seen < 0.3 ? 'dark' : light / seen > 0.9 ? 'light' : '';
}

export class Top {
  readonly handler = new PageHandlerRemote();
  // The window's pinned rows or folder holders changed (the sidebar draws
  // them); a folder's name is to be typed.
  onTabMarks:
      (pinned: string[], holders: string[], spaces: Map<string, string>,
       otherLogins: string[], parents: Map<string, string>,
       homes: Map<string, TabHome>) => void = () => {};
  // The spaces, the one this window shows, and the Profiles (Default first;
  // none in a private window).
  onSpaces: (spaces: Space[], activeId: string, profiles: SpaceProfile[]) =>
      void = () => {};
  onEditFolder: (holder: string) => void = () => {};
  // The Archive, newest first (never sent for a private window).
  onArchive: (tabs: ArchivedTab[]) => void = () => {};
  // The profile's downloads, newest first.
  onDownloads: (rows: DownloadRow[]) => void = () => {};
  // The mini player's card (null: none).
  onMiniPlayer: (player: MiniPlayer|null) => void = () => {};
  // What the feed of Arcla's releases offers (JSON) changed.
  onUpdateOffer: (offer: string) => void = () => {};
  onUpdater: (state: string, version: string) => void = () => {};
  // The tab a Peek is open over ('' for none).
  onPeek: (over: string) => void = () => {};
  // An item of the sidebar's menu for the page to do: 'newTab', 'archive'.
  onSidebarMenu: (what: string) => void = () => {};
  // Boosts: the site of the page on screen; an element picked while zapping;
  // Zap is over.
  onBoost: (boost: Boost) => void = () => {};
  onZapped: (origin: string, selector: string) => void = () => {};
  onZapEnded: (reopen: boolean) => void = () => {};
  // The keyboard went to the page on screen.
  onPageFocused: () => void = () => {};
  // GitHub folders (github.ts).
  onGithubMarks: (marks: GithubMarks) => void = () => {};
  onGithubFolderMade: (key: string, kind: string) => void = () => {};
  onGithubMenu: (key: string, what: string, arg: string) => void = () => {};
  onGithubRowClosed: (key: string, id: string) => void = () => {};
  onGithubPushed: (channel: string, open: boolean) => void = () => {};
  private readonly router_ = new PageCallbackRouter();
  private readonly back_ = document.querySelector<HTMLButtonElement>('#back')!;
  private readonly forward_ =
      document.querySelector<HTMLButtonElement>('#forward')!;
  private readonly reload_ =
      document.querySelector<HTMLButtonElement>('#reload')!;
  private readonly pill_ = document.querySelector<HTMLElement>('#pill')!;
  private readonly copy_ =
      document.querySelector<HTMLButtonElement>('#arcla-copy-btn')!;
  private readonly pillText_ =
      document.querySelector<HTMLElement>('#pill-text')!;
  private state_: PageState|null = null;
  private measure_: CanvasRenderingContext2D|null = null;
  private boosted_ = false;

  constructor() {
    PageHandlerFactory.getRemote().createPageHandler(
        this.router_.$.bindNewPipeAndPassRemote(),
        this.handler.$.bindNewPipeAndPassReceiver());
    this.router_.pageStateChanged.addListener((state: PageState) => {
      this.state_ = state;
      this.draw_();
    });
    this.router_.tabMarksChanged.addListener(
        (pinned: string[], holders: string[],
         spaces: {[key: string]: string}|Map<string, string>,
         otherLogins: string[],
         parents: {[key: string]: string}|Map<string, string>,
         homes: {[key: string]: TabHome}|Map<string, TabHome>) =>
            this.onTabMarks(
                pinned, holders,
                spaces instanceof Map ? spaces :
                                        new Map(Object.entries(spaces)),
                otherLogins,
                parents instanceof Map ? parents :
                                         new Map(Object.entries(parents)),
                homes instanceof Map ? homes : new Map(Object.entries(homes))));
    this.router_.updateOfferChanged.addListener(
        (offer: string) => this.onUpdateOffer(offer));
    this.router_.updaterChanged.addListener(
        (state: string, version: string) => this.onUpdater(state, version));
    this.router_.miniPlayerChanged.addListener(
        (player: MiniPlayer|null) => this.onMiniPlayer(player));
    this.router_.extensionsChanged.addListener(
        (buttons: ExtensionButton[]) => this.showExtensions_(buttons));
    this.router_.spacesChanged.addListener(
        (spaces: Space[], activeId: string, profiles: SpaceProfile[]) =>
            this.onSpaces(spaces, activeId, profiles));
    this.router_.editFolderName.addListener(
        (holder: string) => this.onEditFolder(holder));
    this.router_.archiveChanged.addListener(
        (tabs: ArchivedTab[]) => this.onArchive(tabs));
    this.router_.downloadsChanged.addListener(
        (rows: DownloadRow[]) => this.onDownloads(rows));
    this.router_.peekChanged.addListener(
        (over: string) => this.onPeek(over));
    this.router_.sidebarMenuChose.addListener(
        (what: string) => this.onSidebarMenu(what));
    this.router_.boostChanged.addListener(
        (boost: Boost) => this.onBoost(boost));
    this.router_.zapped.addListener(
        (origin: string, selector: string) => this.onZapped(origin, selector));
    this.router_.zapEnded.addListener(
        (reopen: boolean) => this.onZapEnded(reopen));
    this.router_.pageFocused.addListener(() => this.onPageFocused());
    this.router_.githubMarksChanged.addListener(
        (marks: GithubMarks) => this.onGithubMarks(marks));
    this.router_.githubFolderMade.addListener(
        (key: string, kind: string) => this.onGithubFolderMade(key, kind));
    this.router_.githubMenuChose.addListener(
        (key: string, what: string, arg: string) =>
            this.onGithubMenu(key, what, arg));
    this.router_.githubRowClosed.addListener(
        (key: string, id: string) => this.onGithubRowClosed(key, id));
    this.router_.githubPushed.addListener(
        (channel: string, open: boolean) => this.onGithubPushed(channel, open));
    this.back_.addEventListener('click', () => this.handler.goBack());
    this.forward_.addEventListener('click', () => this.handler.goForward());
    this.reload_.addEventListener('click', () => this.handler.reloadOrStop());
    // The AI panel's button: not in private windows, nor in a space set to
    // "No AI in this space".
    const aiButton = document.querySelector<HTMLElement>('#ai-button')!;
    if (isMac) {
      aiButton.title = 'AI panel (⌃X)';
    }
    aiButton.addEventListener('click', () => this.handler.toggleAi());
    this.router_.aiChanged.addListener(
        (available: boolean, open: boolean, off: boolean) => {
          aiButton.hidden = !available || off;
          aiButton.toggleAttribute('checked', open);
        });
    const sidebarButton = document.querySelector('#sidebar-button')!;
    sidebarButton.addEventListener('click', () => this.handler.toggleSidebar());
    // Hidden, the browser leaves this page only the button's corner.
    // (On a Mac with the window's own buttons: arcla.css.)
    document.documentElement.toggleAttribute('arcla-mac', isMac);
    const hidden = matchMedia(`(max-width: ${isMac ? 150 : 100}px)`);
    const label = () => {
      const text = hidden.matches ? 'Show sidebar' : 'Hide sidebar';
      sidebarButton.setAttribute('title', text);
      sidebarButton.setAttribute('aria-label', text);
    };
    hidden.addEventListener('change', label);
    label();
    // The bottom row's menu and extensions buttons open Chromium's own app
    // menu and extensions menu there (the Firefox build: Firefox's).
    const at = (button: Element) => {
      const r = button.getBoundingClientRect();
      return [Math.round(r.x), Math.round(r.y), Math.round(r.width),
              Math.round(r.height)] as const;
    };
    const menuButton = document.querySelector('#arcla-menu-btn');
    menuButton?.addEventListener(
        'click', () => this.handler.showAppMenu(...at(menuButton)));
    const extensionsButton = document.querySelector('#arcla-extensions-btn');
    extensionsButton?.addEventListener(
        'click',
        () => this.handler.showExtensionsMenu(...at(extensionsButton)));
    // The pill's buttons (pinned extensions, Copy link, Boosts): a press on
    // one is not a click on the pill.
    const pillButtons = document.querySelector('#pill-buttons')!;
    for (const type of ['mousedown', 'pointerdown', 'keydown']) {
      pillButtons.addEventListener(type, e => e.stopPropagation());
    }
    document.querySelector('#pill-extensions')!.addEventListener('click', e => {
      e.stopPropagation();
      const button = (e.target as Element).closest<HTMLElement>('button');
      if (button?.dataset['id']) {
        this.handler.runExtension(button.dataset['id'], ...at(button));
      }
    });
    this.copy_.addEventListener('click', e => {
      e.stopPropagation();
      this.handler.copyLink();
    });
    // The address is edited in the command bar, opened over the pill.
    this.pill_.addEventListener('click', () => this.handler.editAddress());
    this.pill_.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        this.handler.editAddress();
      }
    });
    this.watchEdge_();
    // The pill follows the sidebar's width.
    new ResizeObserver(() => this.draw_()).observe(this.pill_);
  }

  // Dragging the sidebar's edge resizes it. The pointer is held, so the drag
  // goes on over the page; positions are the screen's, since the sidebar
  // itself moves under the pointer.
  private watchEdge_() {
    const edge = document.querySelector<HTMLElement>('#edge')!;
    let from: number|null = null;
    edge.addEventListener('pointerdown', e => {
      if (e.button !== 0) {
        return;
      }
      from = e.screenX;
      edge.setPointerCapture(e.pointerId);
    });
    edge.addEventListener('pointermove', e => {
      if (from !== null) {
        this.handler.resizeSidebar(Math.round(e.screenX - from), false);
      }
    });
    const end = (e: PointerEvent) => {
      if (from !== null) {
        this.handler.resizeSidebar(Math.round(e.screenX - from), true);
        from = null;
      }
    };
    edge.addEventListener('pointerup', end);
    edge.addEventListener('pointercancel', end);
  }

  // The site of the page on screen has Boosts that are on: the ⚡ stays, and
  // the site's name is fitted around it.
  setBoosted(on: boolean) {
    if (this.boosted_ === on) {
      return;
    }
    this.boosted_ = on;
    this.pill_.toggleAttribute('arcla-boosted', on);
    this.draw_();
  }

  // The pinned extensions, at the end of the pill as in Arc.
  private showExtensions_(buttons: ExtensionButton[]) {
    const box = document.querySelector<HTMLElement>('#pill-extensions')!;
    box.replaceChildren(...buttons.map(b => {
      const button = document.createElement('button');
      button.className = 'pill-btn pill-extension';
      button.dataset['id'] = b.id;
      button.title = b.name;
      button.setAttribute('aria-label', b.name);
      const icon = document.createElement('img');
      icon.alt = '';
      // (A data: URL the browser made from the extension's icon.)
      if (b.icon.startsWith('data:image/png;base64,')) {
        icon.addEventListener(
            'load',
            () => button.toggleAttribute('arcla-dark-icon', darkIcon(icon)),
            {once: true});
        icon.src = b.icon;
      }
      button.append(icon);
      return button;
    }));
    box.hidden = buttons.length === 0;
  }

  private draw_() {
    const state = this.state_;
    if (!state) {
      return;
    }
    this.back_.disabled = !state.canGoBack;
    this.forward_.disabled = !state.canGoForward;
    this.reload_.toggleAttribute('loading', state.loading);
    const label = state.loading ? 'Stop' : 'Reload';
    this.reload_.title = label;
    this.reload_.setAttribute('aria-label', label);

    const text = this.pillTextFor_(state);
    document.documentElement.toggleAttribute('arcla-pill-empty', !text);
    const shown = text || 'Search or enter address';
    if (this.pillText_.textContent !== shown) {
      this.pillText_.textContent = shown;
    }
    this.pill_.setAttribute('arcla-pill', text);
    // Copy link, for a page with an address to share.
    this.copy_.hidden = !/^(https?|file):/.test(state.url);
  }

  // The site's name only: no scheme, www., path or icon. Never a title, since
  // a page picks its own.
  private pillTextFor_(state: PageState): string {
    const spec = state.url;
    if (!spec || BLANK.has(spec)) {
      return '';
    }
    const scheme = spec.slice(0, spec.indexOf(':'));
    const site = state.site.replace(/^www\./, '');
    if (scheme === 'https' && site) {
      return this.fitSite_(state.notSecure ? 'Not secure · ' : '', site);
    }
    if (scheme === 'http' && site) {
      return this.fitSite_('Not secure · ', site);
    }
    if (scheme === 'blob') {
      // Made by a site's script: the site is in the address after "blob:".
      return this.fitSite_('blob: ', site);
    }
    if (scheme === 'chrome' || scheme === 'about') {
      // The browser's own pages show their address.
      return spec.split(/[?#]/)[0]!.replace(/\/$/, '');
    }
    if (scheme === 'file') {
      let name = spec.split(/[?#]/)[0]!.split('/').pop()!;
      try {
        name = decodeURIComponent(name);
      } catch (e) {
      }
      return 'File · ' + name;
    }
    if (scheme === 'chrome-extension') {
      // TODO(arcla): the extension's name, from the browser.
      return 'Extension · ' + site;
    }
    return scheme + ':';
  }

  // A site's name that does not fit the pill loses its start, not its end:
  // who runs a site is at the end of its name (accounts.google.com.example.org
  // is example.org's).
  private fitSite_(prefix: string, site: string): string {
    // 12 on each side, and 2 to spare.
    const room = this.pill_.getBoundingClientRect().width - 26 -
        (this.boosted_ ? 22 : 0);
    this.measure_ ||= document.createElement('canvas').getContext('2d')!;
    this.measure_.font = `13px ${getComputedStyle(this.pill_).fontFamily}`;
    let shown = prefix + site;
    for (let cut = 1;
         room > 0 && cut < site.length &&
         this.measure_.measureText(shown).width > room;
         cut++) {
      shown = prefix + '…' + site.slice(cut);
    }
    return shown;
  }
}
