// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The AI panel's own page (chrome://arcla/ai.html): its header, the list of
// providers the first time, and the start of a chat (aiMakeWelcome,
// aiUpdateWelcome, aiFillPick, aiUpdateHead and aiColors in the Firefox
// build's arcla.js). The browser (ArclaAiPanel) keeps what each space has
// and talks to the provider's page; nothing is sent unless something here
// is clicked.

import {AiHandlerRemote, AiPageCallbackRouter, PageHandlerFactory} from './arcla.mojom-webui.js';
import type {AiState} from './arcla.mojom-webui.js';
import {COLOURS, followLook, setLookColour} from './look.js';

interface Rgb {
  r: number;
  g: number;
  b: number;
}

const WHITE: Rgb = {r: 255, g: 255, b: 255};
const BLACK: Rgb = {r: 0, g: 0, b: 0};
// --ai-card in ai.css.
const CARD = {light: WHITE, dark: {r: 31, g: 29, b: 39}};

function hsl(h: number, s: number, l: number): Rgb {
  s /= 100;
  l /= 100;
  const a = s * Math.min(l, 1 - l);
  const channel = (n: number) => {
    const k = (n + h / 30) % 12;
    return 255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)));
  };
  return {r: channel(0), g: channel(8), b: channel(4)};
}

function mix(x: Rgb, y: Rgb, t: number): Rgb {
  return {
    r: x.r + (y.r - x.r) * t,
    g: x.g + (y.g - x.g) * t,
    b: x.b + (y.b - x.b) * t,
  };
}

function luminance(x: Rgb): number {
  const ch = (v: number) => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * ch(x.r) + 0.7152 * ch(x.g) + 0.0722 * ch(x.b);
}

function contrast(x: Rgb, y: Rgb): number {
  const [a, b] = [luminance(x), luminance(y)].sort((p, q) => q - p);
  return (a! + 0.05) / (b! + 0.05);
}

function css(x: Rgb): string {
  const n = (v: number) => Math.max(0, Math.min(255, Math.round(v)));
  return `rgb(${n(x.r)}, ${n(x.g)}, ${n(x.b)})`;
}

// The smallest move of x toward `to` that reads at `min` on `on`; null if
// even `to` does not.
function toward(x: Rgb, to: Rgb, on: Rgb, min: number): Rgb|null {
  for (let t = 0; t <= 1.001; t += 0.05) {
    const y = mix(x, to, t);
    if (contrast(y, on) >= min) {
      return y;
    }
  }
  return null;
}

class AiPanel {
  readonly handler = new AiHandlerRemote();
  private readonly router_ = new AiPageCallbackRouter();
  private state_: AiState|null = null;
  private colour_ = 'lavender';
  private readonly box_ = this.$('#arcla-ai');
  private readonly head_ = this.$('#arcla-ai-head');
  private readonly who_ = this.$<HTMLButtonElement>('#arcla-ai-who');
  private readonly where_ = this.$('#arcla-ai-where');
  private readonly stack_ = this.$('#arcla-ai-stack');
  private readonly pick_ = this.$('#arcla-ai-pick');
  private readonly welcome_ = this.$('#arcla-ai-welcome');
  private readonly about_ = this.$('#arcla-ai-about');
  private readonly title_ = this.$('#arcla-ai-title');
  private readonly suggest_ = this.$('#arcla-ai-suggestions');
  private readonly input_ = this.$<HTMLInputElement>('#arcla-ai-input');
  private readonly withPage_ =
      this.$<HTMLButtonElement>('#arcla-ai-with-page');
  private readonly withSel_ = this.$<HTMLButtonElement>('#arcla-ai-with-sel');
  private readonly send_ = this.$<HTMLButtonElement>('#arcla-ai-send');
  private readonly note_ = this.$('#arcla-ai-note');
  private headHeight_ = 0;

  constructor() {
    PageHandlerFactory.getRemote().createAiHandler(
        this.router_.$.bindNewPipeAndPassRemote(),
        this.handler.$.bindNewPipeAndPassReceiver());
    this.router_.stateChanged.addListener((state: AiState) => {
      this.state_ = state;
      this.draw_();
    });
    this.router_.focusInput.addListener(() => this.input_.focus());

    this.who_.addEventListener('click', () => {
      const r = this.who_.getBoundingClientRect();
      this.handler.showProviderMenu(Math.round(r.x), Math.round(r.bottom + 4));
    });
    this.$('.arcla-ai-btn.new')
        .addEventListener('click', () => this.handler.newChat());
    this.$('.arcla-ai-btn.tab')
        .addEventListener('click', () => this.handler.openInTab());
    this.$('.arcla-ai-btn.close')
        .addEventListener('click', () => this.handler.close());

    this.$('#arcla-ai-summarize')
        .addEventListener('click', () => this.handler.ask('summarize', ''));
    this.$('#arcla-ai-facts')
        .addEventListener(
            'click',
            () => this.handler.ask(
                'page',
                'What are the key facts of this page? Three short bullets.'));
    this.$('#arcla-ai-know')
        .addEventListener(
            'click',
            () => this.handler.ask(
                'page',
                'What should I know about this page? Anything surprising, ' +
                    'missing or worth checking?'));
    this.input_.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.isComposing) {
        e.preventDefault();
        this.sendTyped_();
      }
    });
    this.input_.addEventListener('input', () => this.drawWelcome_());
    // Is text selected in the page now?
    this.input_.addEventListener('focus', () => this.handler.refresh());
    for (const chip of [this.withPage_, this.withSel_]) {
      chip.addEventListener('click', () => {
        const on = chip.getAttribute('aria-pressed') !== 'true';
        for (const c of [this.withPage_, this.withSel_]) {
          c.setAttribute('aria-pressed', String(on && c === chip));
        }
        this.input_.focus();
      });
    }
    this.send_.addEventListener('click', () => this.sendTyped_());

    // The browser puts the provider's page right under the header.
    new ResizeObserver(() => this.sayHeadHeight_()).observe(this.head_);
    new ResizeObserver(() => this.sayHeadHeight_()).observe(this.where_);
    matchMedia('(prefers-color-scheme: dark)')
        .addEventListener('change', () => this.colours_());
    followLook();
    this.colours_();
  }

  private $<T extends HTMLElement = HTMLElement>(selector: string): T {
    return document.querySelector<T>(selector)!;
  }

  private sayHeadHeight_() {
    // The header, the address strip, and the line under them.
    const height = Math.round(this.stack_.getBoundingClientRect().top) + 1;
    if (height !== this.headHeight_) {
      this.headHeight_ = height;
      this.handler.setHeadHeight(height);
    }
  }

  private el_(tag: string, cls: string, text?: string): HTMLElement {
    const e = document.createElement(tag);
    if (cls) {
      e.className = cls;
    }
    if (text !== undefined) {
      e.textContent = text;
    }
    return e;
  }

  private logo_(name: string): HTMLElement {
    return this.el_('span', name ? 'logo' : 'logo none', name ? name[0] : '✦');
  }

  private draw_() {
    const state = this.state_!;
    if (state.color !== this.colour_) {
      this.colour_ = state.color;
      setLookColour(state.color);
      this.colours_();
    }
    const chosen = !!state.provider;
    // The header's chip.
    this.who_.replaceChildren(
        this.logo_(chosen ? state.providerName : ''),
        this.el_('span', 'name', chosen ? state.providerName : 'AI panel'),
        ...(chosen ? [this.el_('span', 'acc', state.spaceName)] : []),
        this.el_('span', 'caret'));
    this.who_.title = chosen ?
        `${state.providerName} in ${state.spaceName}: change the provider` :
        'Choose a provider';
    // The address strip.
    this.where_.hidden = !chosen || !state.where;
    this.where_.textContent = state.where;
    this.where_.classList.toggle('secure', state.whereSecure);
    // First run in a space: the providers, and one line on how signing in
    // works.
    this.pick_.hidden = chosen;
    this.box_.toggleAttribute('picking', !chosen);
    if (!chosen) {
      this.pick_.replaceChildren(
          this.el_('h3', '', 'Chat beside your pages'),
          this.el_(
              'p', '',
              'Use your own Claude, ChatGPT or Gemini account. You sign in ' +
                  'on their page; Arcla never sees your password.'),
          ...state.providers.map(p => {
            const b = this.el_('button', 'arcla-ai-prov');
            b.dataset['provider'] = p.id;
            b.append(
                this.logo_(p.name), this.el_('span', 'name', p.name),
                this.el_('span', 'host', p.host));
            b.addEventListener('click', () => this.handler.choose(p.id));
            return b;
          }));
    }
    this.drawWelcome_();
    this.sayHeadHeight_();
  }

  // The start shows while the space's chat has had no question yet; it names
  // the page on screen.
  private drawWelcome_() {
    const state = this.state_;
    if (!state) {
      return;
    }
    const show = !!state.provider && state.welcome;
    this.welcome_.hidden = !show;
    this.box_.toggleAttribute('welcome', show);
    if (!show) {
      return;
    }
    const can = state.canAsk;
    this.about_.hidden = !can;
    this.title_.textContent = can ? state.title : `Ask ${state.providerName}`;
    this.suggest_.hidden = !can;
    this.input_.placeholder = `Ask ${state.providerName} anything…`;
    this.withPage_.disabled = !can;
    this.withSel_.disabled = !(can && state.hasSelection);
    this.send_.disabled = !this.input_.value.trim();
    this.note_.textContent = `Your own ${
        state.providerName} account · Arcla never sees your password`;
  }

  // The question typed in the box, with the page or the selection if their
  // chip is on.
  private sendTyped_() {
    const question = this.input_.value.trim();
    if (!question) {
      return;
    }
    const on = (chip: HTMLButtonElement) =>
        chip.getAttribute('aria-pressed') === 'true' && !chip.disabled;
    this.input_.value = '';
    if (on(this.withSel_)) {
      this.handler.ask('selection', question);
    } else if (on(this.withPage_)) {
      this.handler.ask('page', question);
    } else {
      this.handler.ask('question', question);
    }
  }

  // The panel's colours from the space's accent (aiColors in arcla.js). The
  // send button is filled with it, the sparkle tile and the selected chip
  // sit on a pale tint of it, the suggestions' icons are drawn in it. Text on
  // the tint keeps 4.5:1 and icons 3:1 (aimed a little higher, for
  // rounding), whatever the accent; a part the accent cannot make readable
  // stays neutral grey (the fallbacks in ai.css).
  private colours_() {
    const dark = matchMedia('(prefers-color-scheme: dark)').matches;
    const c = COLOURS.find(x => x.id === this.colour_) ?? COLOURS[0]!;
    const accent = hsl(c.h, Math.max(c.s * 0.8, 8), dark ? 56 : 52);
    const card = dark ? CARD.dark : CARD.light;
    const out: {[key: string]: Rgb|undefined} = {};
    // Fill and icons: the accent, deepened (light card) or lightened (dark
    // card) just enough to show.
    let ink = toward(accent, dark ? WHITE : BLACK, card, 3.1);
    // On a light card a white arrow on a deeper fill (the design's), as long
    // as the colour stays its own.
    const deep = ink && !dark ? toward(ink, BLACK, WHITE, 4.6) : null;
    if (deep && ink && contrast(deep, ink) < 2) {
      ink = deep;
    }
    if (ink) {
      out['accent'] = ink;
      const shade = ink;
      const onDark = mix(shade, BLACK, 0.8);
      const on = [WHITE, onDark].reduce(
          (p, q) => (contrast(q, shade) > contrast(p, shade) ? q : p));
      if (contrast(on, ink) >= 3.1) {
        out['onAccent'] = on;
      }
    }
    const tint = mix(card, accent, dark ? 0.22 : 0.14);
    const tintFg = toward(accent, dark ? WHITE : BLACK, tint, 4.6);
    if (tintFg) {
      out['tint'] = tint;
      out['tintFg'] = tintFg;
    }
    const root = document.documentElement;
    const set = (name: string, value: Rgb|undefined|false) => {
      if (value) {
        root.style.setProperty(name, css(value));
      } else {
        root.style.removeProperty(name);
      }
    };
    // Send button and icons go neutral together, so the arrow never sits on
    // a fill it was not chosen for.
    const fill = !!out['accent'] && !!out['onAccent'];
    set('--arcla-ai-accent', fill && out['accent']);
    set('--arcla-ai-on-accent', fill && out['onAccent']);
    set('--arcla-ai-tint', out['tint']);
    set('--arcla-ai-tint-fg', out['tintFg']);
  }
}

const panel = new AiPanel();
// For the tests.
Object.assign(window, {aiPanel: panel});
