// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Little Arcla's bar (chrome://arcla/little.html): the page's icon and
// address, and the button that moves the page into a space of the main
// window. The browser (ArclaLittleHandler) knows the page and the spaces.

import type {LittleState} from './arcla.mojom-webui.js';
import {LittleHandlerRemote, LittlePageCallbackRouter, PageHandlerFactory} from './arcla.mojom-webui.js';
import {followLook, setLookColour} from './look.js';

class LittleBar {
  readonly handler = new LittleHandlerRemote();
  private readonly router_ = new LittlePageCallbackRouter();
  private readonly icon_ =
      document.querySelector<HTMLElement>('.arcla-little-icon')!;
  private readonly address_ =
      document.querySelector<HTMLInputElement>('#arcla-little-address')!;
  private readonly open_ =
      document.querySelector<HTMLButtonElement>('#arcla-little-open')!;
  private readonly more_ =
      document.querySelector<HTMLButtonElement>('#arcla-little-more')!;
  private state_: LittleState|null = null;

  constructor() {
    PageHandlerFactory.getRemote().createLittleHandler(
        this.router_.$.bindNewPipeAndPassRemote(),
        this.handler.$.bindNewPipeAndPassReceiver());
    this.router_.stateChanged.addListener((s: LittleState) => this.fill_(s));
    this.open_.addEventListener('click', () => this.handler.openIn(''));
    this.more_.addEventListener('click', () => {
      const r = this.more_.getBoundingClientRect();
      this.handler.showSpaces(Math.round(r.right), Math.round(r.bottom));
    });
    this.address_.addEventListener('focus', () => this.address_.select());
    this.address_.addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        const text = this.address_.value.trim();
        if (text) {
          // The box shows the page's address again once it is there.
          this.address_.blur();
          this.handler.go(text);
        }
      } else if (e.key === 'Escape') {
        this.address_.blur();
        if (this.state_) {
          this.fill_(this.state_);
        }
        this.handler.focusPage();
      }
    });
    // The window's own menu is not for this bar.
    document.addEventListener('contextmenu', e => {
      if (e.target !== this.address_) {
        e.preventDefault();
      }
    });
  }

  private fill_(s: LittleState) {
    this.state_ = s;
    if (document.activeElement !== this.address_) {
      this.address_.value = s.url;
    }
    this.icon_.hidden = s.empty;
    if (!s.empty) {
      this.icon_.querySelector('img')!.src =
          'chrome://favicon2/?size=16&scaleFactor=1x&pageUrl=' +
          encodeURIComponent(s.pageUrl) + '&allowGoogleServerFallback=0';
    }
    this.open_.textContent = `Open in ${s.spaceName || 'Space'}`;
    this.open_.disabled = !s.hasMain;
    this.more_.disabled = !s.hasMain;
    setLookColour(s.color);
    if (s.focus) {
      this.address_.focus();
    }
  }
}

followLook();
Object.assign(window, {littleBar: new LittleBar()});
