// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The popup over selected text (chrome://arcla/sel.html). The browser
// (ArclaAiSelection) shows it and does what is clicked.

import {PageHandlerFactory, SelHandlerRemote, SelPageCallbackRouter} from './arcla.mojom-webui.js';
import {followLook, setLookColour} from './look.js';

class SelectionPopup {
  readonly handler = new SelHandlerRemote();
  private readonly router_ = new SelPageCallbackRouter();
  private readonly box_ = document.querySelector<HTMLElement>('#arcla-ai-sel')!;

  constructor() {
    PageHandlerFactory.getRemote().createSelHandler(
        this.router_.$.bindNewPipeAndPassRemote(),
        this.handler.$.bindNewPipeAndPassReceiver());
    this.router_.open.addListener((color: string) => {
      setLookColour(color);
      this.box_.removeAttribute('more');
      this.size_();
    });
    this.router_.place.addListener((x: number, y: number) => {
      const style = document.documentElement.style;
      style.setProperty('--box-x', `${x}px`);
      style.setProperty('--box-y', `${y}px`);
    });
    const on = (name: string, run: () => void) => {
      const button = this.box_.querySelector<HTMLElement>(`.${name}`)!;
      // The keyboard stays where it is.
      button.addEventListener('mousedown', e => e.preventDefault());
      button.addEventListener('click', run);
    };
    on('explain', () => this.handler.explain());
    on('ask', () => this.handler.ask());
    on('copy', () => this.handler.copy());
    on('more', () => {
      this.box_.toggleAttribute('more');
      this.size_();
    });
    on('hide', () => this.handler.dontShow());
    // A click round the box closes it.
    document.addEventListener('mousedown', e => {
      if (!this.box_.contains(e.target as Node)) {
        e.preventDefault();
        this.handler.dismiss();
      }
    });
    this.size_();
  }

  private size_() {
    this.handler.setBoxSize(this.box_.offsetWidth, this.box_.offsetHeight);
  }
}

followLook();
const popup = new SelectionPopup();
Object.assign(window, {selPopup: popup});
