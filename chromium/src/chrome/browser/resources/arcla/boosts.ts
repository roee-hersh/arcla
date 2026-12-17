// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Boosts (docs/firefox-design.md, "Boosts"): the ⚡ at the end of the pill
// and the card under it, for the site of the page on screen: Zap, a font, a
// tint and CSS of your own. The browser keeps each site's Boosts and hands
// them to its pages as a user stylesheet; this page makes that stylesheet,
// since it has a CSS parser: every piece is parsed first and kept only as
// the rules it turned into (the Firefox build's arcla-boosts.sys.mjs).

import type {Boost} from './arcla.mojom-webui.js';
import {COLOURS, swatchOf} from './look.js';
import type {Top} from './top.js';

const MAX_ZAPS = 300;
const MAX_CSS = 64 * 1024;
const MAX_SELECTOR = 1000;

// The fonts the card offers, by name; '' is the page's own.
const FONTS: Record<string, string> = {
  sans: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  serif: 'Georgia, "Times New Roman", serif',
  mono: 'ui-monospace, "Cascadia Mono", Menlo, Consolas, monospace',
  rounded:
      'ui-rounded, "Arial Rounded MT Bold", "Nunito", system-ui, sans-serif',
};
const FONT_NAMES: Array<[string, string]> = [
  ['', 'Page'],
  ['sans', 'Sans'],
  ['serif', 'Serif'],
  ['mono', 'Mono'],
  ['rounded', 'Rounded'],
];

// The tints are Arcla's own colours (not graphite), light enough to tint a
// page and keep it readable.
const TINTS = COLOURS.filter(c => c.id !== 'graphite');

// Rules a Boost may hold. Anything else (@import, @namespace, @page, ...) is
// dropped.
const KEEP = new Set([
  'CSSStyleRule',
  'CSSNestedDeclarations',
  'CSSMediaRule',
  'CSSSupportsRule',
  'CSSLayerBlockRule',
  'CSSLayerStatementRule',
  'CSSContainerRule',
  'CSSScopeRule',
  'CSSStartingStyleRule',
  'CSSKeyframesRule',
  'CSSFontFaceRule',
]);

interface Site {
  on: boolean;
  zaps: string[];
  css: string;
  font: string;
  tint: string;
}

interface RuleGroup {
  readonly cssRules: CSSRuleList;
  deleteRule(index: number): void;
}

// A zap's selector as the parser reads it, or '' if it is not exactly one
// selector list.
export function cleanSelector(selector: string): string {
  if (!selector.trim() || selector.length > MAX_SELECTOR) {
    return '';
  }
  const sheet = new CSSStyleSheet();
  try {
    sheet.replaceSync(`${selector} { display: none !important; }`);
  } catch (e) {
    return '';
  }
  const rule = sheet.cssRules[0];
  if (sheet.cssRules.length !== 1 || !rule ||
      rule.constructor.name !== 'CSSStyleRule' ||
      (rule as CSSStyleRule).cssRules.length) {
    return '';
  }
  return (rule as CSSStyleRule).selectorText;
}

// In a sheet, a group or a style rule with nested rules: drop what is not
// kept, make the rest !important.
function cleanGroup(group: RuleGroup) {
  const list = group.cssRules;
  for (let i = list.length - 1; i >= 0; i--) {
    const rule = list[i]!;
    const kind = rule.constructor.name;
    if (!KEEP.has(kind)) {
      group.deleteRule(i);
      continue;
    }
    const style = (rule as CSSStyleRule).style;
    if (style && kind !== 'CSSFontFaceRule') {
      for (const prop of Array.from(style)) {
        const value = style.getPropertyValue(prop);
        if (value) {
          style.setProperty(prop, value, 'important');
        }
      }
    }
    if ((rule as CSSGroupingRule).cssRules && kind !== 'CSSKeyframesRule') {
      cleanGroup(rule as CSSGroupingRule);
    }
  }
}

// CSS someone wrote, as the rules it turns into: only the kinds in KEEP,
// every declaration !important (so it wins over the site's own, as in Arc).
export function cleanCss(text: string): string {
  if (!text.trim()) {
    return '';
  }
  const sheet = new CSSStyleSheet();
  try {
    sheet.replaceSync(text.slice(0, MAX_CSS));
  } catch (e) {
    return '';
  }
  cleanGroup(sheet);
  return Array.from(sheet.cssRules).map(r => r.cssText).join('\n');
}

// One site's Boosts as a stylesheet.
export function sheetOf(site: Site): string {
  const parts: string[] = [];
  const zaps = site.zaps.map(cleanSelector).filter(Boolean);
  if (zaps.length) {
    parts.push(`${zaps.join(',\n')} { display: none !important; }`);
  }
  const font = FONTS[site.font];
  if (font) {
    parts.push(
        'body, body :not(i, i *, code, code *, pre, pre *, kbd, kbd *, ' +
        'samp, samp *, tt, tt *, svg, svg *, math, math *, ' +
        '[class*="icon" i], [class*="icon" i] *, [class*="symbol" i], ' +
        '[class*="symbol" i] *, [class*="fa-"], [class*="fa-"] *) ' +
        `{ font-family: ${font} !important; }`);
  }
  const tint = TINTS.find(c => c.id === site.tint);
  if (tint) {
    parts.push(
        'html::after { content: "" !important; display: block !important; ' +
        'position: fixed !important; inset: 0 !important; ' +
        'z-index: 2147483647 !important; pointer-events: none !important; ' +
        `background: hsl(${tint.h} ${tint.s}% 80%) !important; ` +
        'mix-blend-mode: multiply !important; opacity: 0.5 !important; }');
  }
  const css = cleanCss(site.css);
  if (css) {
    parts.push(css);
  }
  return parts.join('\n');
}

function make<K extends keyof HTMLElementTagNameMap>(
    tag: K, props: {[key: string]: string} = {},
    ...children: Node[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name === 'text') {
      node.textContent = value;
    } else {
      node.setAttribute(name, value);
    }
  }
  node.append(...children);
  return node;
}

export class Boosts {
  private readonly button_ =
      document.querySelector<HTMLButtonElement>('#arcla-boost-btn')!;
  private readonly card_ = make('div', {id: 'arcla-boosts', popover: 'auto'});
  private css_: HTMLTextAreaElement|null = null;
  private zaps_: HTMLElement|null = null;
  private note_: HTMLElement|null = null;
  // The site of the page on screen.
  private boost_: Boost|null = null;
  // The site the card is for ('' while it is closed), and its Boosts as the
  // card has them.
  private cardOrigin_ = '';
  private cardSite_: Site = {on: true, zaps: [], css: '', font: '', tint: ''};
  private cssTimer_ = 0;
  private zapping_ = false;

  constructor(private readonly top_: Top) {
    document.body.append(this.card_);
    this.button_.addEventListener('click', e => {
      e.stopPropagation();
      this.open();
    });
    // A press on it is not a click on the pill (which would open the address
    // to edit).
    for (const type of ['mousedown', 'pointerdown', 'keydown']) {
      this.button_.addEventListener(type, e => e.stopPropagation());
    }
    this.card_.addEventListener('toggle', e => {
      if (e.newState === 'closed') {
        // CSS typed just before the card closed is saved now, for the site
        // it was typed for.
        if (this.cssTimer_ && this.css_ && this.cardOrigin_) {
          clearTimeout(this.cssTimer_);
          const text = this.css_.value;
          this.change_(this.cardOrigin_, s => s.css = text);
        }
        this.cssTimer_ = 0;
        this.cardOrigin_ = '';
      }
    });
    // A press on the page closes the card, as one in the sidebar does.
    top_.onPageFocused = () => {
      if (this.card_.matches(':popover-open')) {
        this.card_.hidePopover();
      }
    };
    // Esc ends Zap also while the keyboard is in the sidebar (the page's own
    // Esc is Zap's).
    window.addEventListener('keydown', e => {
      if (this.zapping_ && e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        this.endZap_(true);
      }
    }, true);
    top_.onBoost = boost => this.onBoost_(boost);
    top_.onZapped = (origin, selector) => this.onZapped_(origin, selector);
    top_.onZapEnded = reopen => {
      this.zapping_ = false;
      if (reopen) {
        this.open();
      }
    };
  }

  private siteOf_(boost: Boost): Site {
    return {
      on: boost.on,
      zaps: [...boost.zaps],
      css: boost.css,
      font: boost.font,
      tint: boost.tint,
    };
  }

  private onBoost_(boost: Boost) {
    this.boost_ = boost;
    // The ⚡: there for a web page, lit when its site has Boosts that are on.
    // A private window shows a site's Boosts as lit too, but cannot open the
    // card.
    this.button_.hidden = !boost.canOpen && !boost.active;
    this.button_.disabled = !boost.canOpen;
    const title =
        boost.active ? 'Boosts are on for this site' : 'Boost this site';
    this.button_.title = title;
    this.button_.setAttribute('aria-label', title);
    this.top_.setBoosted(boost.active);
    if (!this.card_.matches(':popover-open')) {
      return;
    }
    if (boost.origin !== this.cardOrigin_) {
      // The card is for the page on screen: another tab or another page
      // closes it.
      this.card_.hidePopover();
      return;
    }
    this.cardSite_ = this.siteOf_(boost);
    this.render_(false);
  }

  // Change a site's Boosts with fn(site), then save them (the browser applies
  // them). A site left with nothing is forgotten there.
  private async change_(origin: string, fn: (site: Site) => void) {
    let site: Site;
    if (origin === this.cardOrigin_) {
      site = this.cardSite_;
    } else if (this.boost_ && origin === this.boost_.origin) {
      site = this.siteOf_(this.boost_);
    } else {
      return;
    }
    fn(site);
    site.zaps = [...new Set(site.zaps)].slice(0, MAX_ZAPS);
    site.css = site.css.slice(0, MAX_CSS);
    const {ok} = await this.top_.handler.saveBoost(
        origin, site.on, site.zaps, site.css, site.font, site.tint,
        sheetOf(site));
    if (this.note_ && origin === this.cardOrigin_) {
      this.note_.hidden = ok;
    }
  }

  private onZapped_(origin: string, raw: string) {
    const selector = cleanSelector(raw);
    if (!selector || !this.zapping_ || !this.boost_ ||
        this.boost_.origin !== origin) {
      return;
    }
    // (The browser's answer to each save comes back as the site's Boosts,
    // in order; until then this is the newest.)
    const site = this.siteOf_(this.boost_);
    if (!site.zaps.includes(selector)) {
      site.zaps.push(selector);
    }
    this.boost_ = {...this.boost_, zaps: site.zaps, on: true};
    this.change_(origin, s => {
      s.zaps = site.zaps;
      s.on = true;
    });
  }

  // The page on screen can have Boosts (a web site, not a private window).
  get canOpen(): boolean {
    return !!this.boost_?.canOpen;
  }

  open() {
    const boost = this.boost_;
    if (!boost || !boost.canOpen) {
      return;
    }
    this.endZap_(false);
    this.cardOrigin_ = boost.origin;
    this.cardSite_ = this.siteOf_(boost);
    this.render_(true);
    const r = document.querySelector('#pill')!.getBoundingClientRect();
    this.card_.style.left = '2px';
    this.card_.style.top = `${Math.round(r.bottom + 6)}px`;
    if (!this.card_.matches(':popover-open')) {
      this.card_.showPopover();
    }
  }

  private async startZap_() {
    // (On from now, not from the answer: the page can be in Zap before the
    // answer is here, and Esc must end it then too.)
    this.zapping_ = true;
    const {ok} = await this.top_.handler.startZap();
    if (!ok) {
      this.zapping_ = false;
      return;
    }
    if (!this.zapping_) {
      // Ended while it was starting.
      this.top_.handler.endZap();
      return;
    }
    if (this.card_.matches(':popover-open')) {
      this.card_.hidePopover();
    }
  }

  private endZap_(reopen: boolean) {
    if (!this.zapping_) {
      return;
    }
    this.zapping_ = false;
    this.top_.handler.endZap();
    if (reopen) {
      this.open();
    }
  }

  // The card for the site in cardOrigin_. `full` builds it again; otherwise
  // it only shows the state, and the CSS box keeps what is being typed.
  private render_(full: boolean) {
    const origin = this.cardOrigin_;
    const site = this.cardSite_;
    const change = (fn: (site: Site) => void) => {
      this.change_(origin, fn);
      this.render_(false);
    };
    const card = this.card_;
    if (full) {
      const host = origin.replace(/^https?:\/\//, '');
      const css = make('textarea', {
        id: 'arcla-boosts-css',
        spellcheck: 'false',
        placeholder: 'h1 { color: tomato }',
        rows: '5',
        'aria-label': 'CSS',
      });
      css.value = site.css;
      css.addEventListener('input', () => {
        clearTimeout(this.cssTimer_);
        const text = css.value;
        this.cssTimer_ = setTimeout(() => {
          this.cssTimer_ = 0;
          this.change_(origin, s => s.css = text);
        }, 250);
      });
      this.css_ = css;
      this.zaps_ = make('div', {class: 'zaps'});
      this.note_ = make('div', {
        class: 'note',
        text: 'Boosts are kept for at most 2000 sites; this one was not saved.',
      });
      this.note_.hidden = true;
      const toggle = make('button', {
        id: 'arcla-boosts-on',
        class: 'switch',
        role: 'switch',
        title: 'All of this site\'s Boosts',
      });
      toggle.addEventListener('click', () => change(s => s.on = !s.on));
      const zap = make('button', {
        id: 'arcla-boosts-zap',
        class: 'zap',
        text: 'Zap something',
        title: 'Click an element of the page to remove it, on every visit',
      });
      zap.addEventListener('click', () => this.startZap_());
      const fonts = make('div', {class: 'seg fonts'});
      for (const [id, name] of FONT_NAMES) {
        const button = make('button', {'data-font': id, text: name});
        button.addEventListener('click', () => change(s => s.font = id));
        fonts.append(button);
      }
      const swatches = make('div', {class: 'swatches'});
      const none =
          make('button', {class: 'swatch none', 'data-tint': '', title: 'No tint'});
      none.addEventListener('click', () => change(s => s.tint = ''));
      swatches.append(none);
      for (const colour of TINTS) {
        const button = make(
            'button',
            {class: 'swatch', 'data-tint': colour.id, title: colour.id});
        button.style.background = swatchOf(colour);
        button.addEventListener('click', () => change(s => s.tint = colour.id));
        swatches.append(button);
      }
      const remove = make('button', {
        id: 'arcla-boosts-remove',
        class: 'pop-danger',
        text: 'Remove all Boosts',
      });
      remove.addEventListener('click', () => {
        // A save still waiting would bring the CSS back.
        clearTimeout(this.cssTimer_);
        this.cssTimer_ = 0;
        css.value = '';
        this.cardSite_ = {on: true, zaps: [], css: '', font: '', tint: ''};
        this.top_.handler.removeBoost(origin);
        this.render_(false);
      });
      card.replaceChildren(
          make(
              'div', {class: 'head'}, make('span', {class: 'bolt'}),
              make('span', {class: 'title', text: 'Boosts'}),
              make('span', {class: 'site', text: host, title: origin}), toggle),
          zap, this.zaps_, make('label', {text: 'Font'}), fonts,
          make('label', {text: 'Tint'}), swatches, make('label', {text: 'CSS'}),
          css, this.note_, remove);
    }
    const toggle = card.querySelector<HTMLElement>('#arcla-boosts-on')!;
    toggle.setAttribute('aria-checked', String(site.on));
    toggle.textContent = site.on ? 'On' : 'Off';
    card.toggleAttribute('off', !site.on);
    for (const b of card.querySelectorAll<HTMLElement>('[data-font]')) {
      b.classList.toggle('sel', b.dataset['font'] === site.font);
    }
    for (const b of card.querySelectorAll<HTMLElement>('[data-tint]')) {
      b.classList.toggle('sel', b.dataset['tint'] === site.tint);
    }
    const css = this.css_!;
    if (document.activeElement !== css && css.value !== site.css) {
      css.value = site.css;
    }
    const empty = !site.zaps.length && !site.css.trim() && !site.font &&
        !site.tint;
    card.querySelector<HTMLElement>('#arcla-boosts-remove')!.hidden = empty;
    const zaps = this.zaps_!;
    zaps.replaceChildren();
    if (site.zaps.length) {
      zaps.append(make('label', {text: `Zapped (${site.zaps.length})`}));
      for (const selector of site.zaps) {
        const back = make(
            'button',
            {class: 'back', title: 'Bring it back', 'aria-label': 'Bring it back'});
        back.addEventListener(
            'click',
            () => change(s => s.zaps = s.zaps.filter(z => z !== selector)));
        zaps.append(make(
            'div', {class: 'zap-row'},
            make('span', {class: 'sel', text: selector, title: selector}),
            back));
      }
    }
  }
}
