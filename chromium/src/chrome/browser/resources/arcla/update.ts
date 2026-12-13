// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The update card above the bottom row (docs/updates.md, "What people see";
// chromium/README.md, "Updates"). Arcla reads the feed beside its latest
// release shortly after each start and then every hour; a newer version
// there shows the card, whose Download opens the release's page. Later
// hides it in this window until the next start.

import type {Top} from './top.js';

interface Offer {
  version: string;
  engine: string;
  url: string;
}

const PAGE =
    /^https:\/\/github\.com\/roee-hersh\/arcla\/releases\/tag\/arcla-\d+\.\d+\.\d+$/;
const VERSION = /^\d+\.\d+\.\d+$/;
const ENGINE = /^\d+(\.\d+){1,3}$/;

function valid(o: Offer|null): o is Offer {
  return !!o && typeof o.version === 'string' && VERSION.test(o.version) &&
      typeof o.engine === 'string' && ENGINE.test(o.engine) &&
      typeof o.url === 'string' && PAGE.test(o.url);
}

// Whether version `a` is after `b` (numbers between dots).
function after(a: string, b: string): boolean {
  const x = a.split('.').map(Number);
  const y = b.split('.').map(Number);
  for (let i = 0; i < Math.max(x.length, y.length); ++i) {
    const d = (x[i] || 0) - (y[i] || 0);
    if (d) {
      return d > 0;
    }
  }
  return false;
}

export class Update {
  private readonly card_ = document.querySelector<HTMLElement>('#arcla-update')!;
  private readonly title_ = this.card_.querySelector<HTMLElement>('.title')!;
  private readonly detail_ = this.card_.querySelector<HTMLElement>('.detail')!;
  private readonly go_ = this.card_.querySelector<HTMLElement>('.go')!;
  private version_ = '';
  private engine_ = '';
  private offer_: Offer|null = null;
  private later_ = '';

  constructor(private readonly top_: Top) {
    this.go_.addEventListener('click', () => {
      if (this.offer_) {
        this.top_.handler.updateOpen(this.offer_.url);
      }
    });
    this.card_.querySelector('.later')!.addEventListener('click', () => {
      this.later_ = this.offer_?.version || '';
      this.show_();
    });
    this.top_.onUpdateOffer = offer => this.read_(offer);
    this.start_();
  }

  private async start_() {
    const {version, engine, offer, testFeed} =
        await this.top_.handler.updateState();
    this.version_ = version;
    this.engine_ = engine;
    this.read_(offer);
    const check = () => this.check_().catch(e => console.error(e));
    setTimeout(check, testFeed ? 1000 : 15000);
    setInterval(check, 3600 * 1000);
  }

  // Asks the browser to read the feed; it does when it is time, and no
  // other window is reading.
  private async check_() {
    const {feed} = await this.top_.handler.updateCheck();
    if (!feed) {
      return;
    }
    // The first <update> inside <updates>, read by its attributes (this
    // page's Trusted Types leave DOMParser out; each value is checked).
    const tag = /<updates\b[^>]*>\s*<update\b([^>]*)>/.exec(feed);
    const attr = (name: string) =>
        tag ? (new RegExp(`\\s${name}="([^"<>]*)"`).exec(tag[1]!)?.[1] || '') :
              '';
    const offer = tag && {
      version: attr('displayVersion'),
      engine: attr('appVersion'),
      url: attr('detailsURL'),
    };
    if (valid(offer)) {
      this.top_.handler.updateOffer(JSON.stringify(offer));
    }
  }

  private read_(text: string) {
    let offer: Offer|null = null;
    try {
      offer = JSON.parse(text || 'null');
    } catch (e) {
    }
    this.offer_ = valid(offer) && VERSION.test(this.version_) &&
            after(offer.version, this.version_) ?
        offer :
        null;
    this.show_();
  }

  private show_() {
    const offer = this.offer_;
    const shown = !!offer && offer.version !== this.later_;
    this.card_.hidden = !shown;
    if (!shown) {
      return;
    }
    this.card_.setAttribute('kind', 'download');
    this.title_.textContent = 'New Arcla version';
    // Arcla's version, and Chromium's only when that changes too.
    this.detail_.textContent = `Arcla ${offer.version}` +
        (offer.engine !== this.engine_ ?
             `, based on Chromium ${offer.engine}` :
             '');
    this.go_.textContent = 'Download';
  }
}
