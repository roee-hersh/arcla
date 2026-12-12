// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The mini player (docs/firefox-design.md, "Mini player"): the card at the
// bottom of the sidebar for a tab that plays sound and is not on screen. The
// browser (ArclaMiniPlayer) says which tab and what it plays; the buttons go
// back to it.

import type {MiniPlayer} from './arcla.mojom-webui.js';
import type {Top} from './top.js';

export class Mini {
  private readonly card_ =
      document.querySelector<HTMLElement>('#arcla-miniplayer')!;
  private readonly art_ = this.card_.querySelector<HTMLImageElement>('.art')!;
  private readonly title_ = this.card_.querySelector<HTMLElement>('.title')!;
  private readonly sub_ = this.card_.querySelector<HTMLElement>('.sub')!;
  private readonly prev_ = this.card_.querySelector<HTMLElement>('.prev')!;
  private readonly play_ = this.card_.querySelector<HTMLElement>('.play')!;
  private readonly next_ = this.card_.querySelector<HTMLElement>('.next')!;
  private readonly mute_ = this.card_.querySelector<HTMLElement>('.mute')!;
  private player_: MiniPlayer|null = null;

  constructor(top: Top) {
    const on = (button: HTMLElement, what: () => string) => {
      button.addEventListener('click', e => {
        e.stopPropagation();
        top.handler.miniPlayerAct(what());
      });
    };
    on(this.prev_, () => 'previous');
    on(this.play_, () => this.player_?.playing ? 'pause' : 'play');
    on(this.next_, () => 'next');
    on(this.mute_, () => 'mute');
    // A click anywhere off the buttons goes to the tab (its picture and
    // title are a button too, for the keyboard).
    this.card_.addEventListener('click', () => top.handler.miniPlayerAct('go'));
    this.art_.addEventListener('error', () => {
      this.art_.removeAttribute('artwork');
      this.art_.src = 'icons/defaultFavicon.svg';
    });
    top.onMiniPlayer = player => this.show_(player);
  }

  private show_(player: MiniPlayer|null) {
    this.player_ = player;
    this.card_.hidden = !player;
    if (!player) {
      this.art_.removeAttribute('src');
      return;
    }
    this.card_.dataset['tab'] = player.tabId;
    this.title_.textContent = player.title;
    this.sub_.textContent = player.sub;
    this.play_.toggleAttribute('playing', player.playing);
    this.play_.title = player.playing ? 'Pause' : 'Play';
    this.play_.setAttribute('aria-label', this.play_.title);
    this.prev_.hidden = !player.hasPrevious;
    this.next_.hidden = !player.hasNext;
    this.mute_.toggleAttribute('muted', player.muted);
    this.mute_.title = player.muted ? 'Unmute' : 'Mute';
    this.mute_.setAttribute('aria-label', this.mute_.title);
    this.card_.setAttribute(
        'aria-label',
        `${player.playing ? 'Playing' : 'Paused'} in another tab: ` +
            player.title);
    const src = player.art || player.icon;
    this.art_.toggleAttribute('artwork', !!player.art);
    if (this.art_.getAttribute('src') !== src) {
      this.art_.src = src;
    }
  }
}
