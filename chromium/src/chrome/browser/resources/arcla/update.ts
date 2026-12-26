// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The update card above the bottom row (docs/updates.md, "What people see";
// chromium/README.md, "Updates"). Arcla reads the feed beside its latest
// release shortly after each start and then every hour. A newer version
// there is downloaded and set aside by the browser (arcla_updater.cc), as
// Arc does: then the card offers Relaunch, and otherwise the new version is
// put in place when Arcla quits. An Arcla that cannot replace itself (run
// from a disk image, a folder it cannot write to) or a download that failed
// shows the card with Download, which opens the release's page. Later hides
// the card in this window until the next start.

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
  // Where the browser's updating stands, and the version it is getting.
  private updater_ = 'unsupported';
  private updaterVersion_ = '';

  constructor(private readonly top_: Top) {
    this.go_.addEventListener('click', () => {
      if (this.card_.getAttribute('kind') === 'ready') {
        this.top_.handler.updateRelaunch();
      } else if (this.offer_) {
        this.top_.handler.updateOpen(this.offer_.url);
      }
    });
    this.card_.querySelector('.later')!.addEventListener('click', () => {
      this.later_ = this.offer_?.version || '';
      this.show_();
    });
    this.top_.onUpdateOffer = offer => this.read_(offer);
    this.top_.onUpdater = (state, version) => {
      this.updater_ = state;
      this.updaterVersion_ = version;
      // A newer offer that came while another version was being got.
      if (this.offer_ && version !== this.offer_.version &&
          (state === 'ready' || state === 'failed')) {
        this.top_.handler.updateFetch(this.offer_.version);
      }
      this.show_();
    };
    this.start_();
  }

  private async start_() {
    const {version, engine, offer, testFeed} =
        await this.top_.handler.updateState();
    this.version_ = version;
    this.engine_ = engine;
    const updater = await this.top_.handler.updaterState();
    this.updater_ = updater.state;
    this.updaterVersion_ = updater.version;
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
    if (this.offer_) {
      // The browser gets it if it can, once.
      this.top_.handler.updateFetch(this.offer_.version);
    }
    this.show_();
  }

  private show_() {
    const offer = this.offer_;
    const mine = !!offer && this.updaterVersion_ === offer.version;
    const ready = mine && this.updater_ === 'ready';
    // While the browser gets it, nothing shows, as in Arc.
    const getting = !!offer &&
        (this.updater_ === 'idle' ||
         (mine && this.updater_ === 'downloading'));
    const shown = !!offer && offer.version !== this.later_ && !getting;
    this.card_.hidden = !shown;
    if (!shown) {
      return;
    }
    if (ready) {
      this.card_.setAttribute('kind', 'ready');
      this.title_.textContent = `Arcla ${offer.version} is ready`;
      this.detail_.textContent =
          'Relaunch to update now, or it updates when you quit.';
      this.go_.textContent = 'Relaunch';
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
