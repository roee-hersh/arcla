// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The sidebar's spaces (docs/firefox-design.md): the space's name row, the
// dots in the bottom row that switch spaces, the new space button and the
// space's menu, as the Firefox build's render() and openEditor() make them.
// The list and the window's space come from the browser (SpacesChanged).

import type {Space} from './arcla.mojom-webui.js';
import {COLOURS, setLookColour, swatchOf} from './look.js';
import type {Top} from './top.js';

export class Spaces {
  spaces: Space[] = [];
  activeId = '';
  // The window went to another space (the sidebar redraws its rows).
  onChange: () => void = () => {};

  private readonly top_: Top;
  private readonly icon_ =
      document.querySelector<HTMLElement>('#arcla-space-icon')!;
  private readonly name_ =
      document.querySelector<HTMLElement>('#arcla-space-name')!;
  private readonly dots_ =
      document.querySelector<HTMLElement>('#arcla-space-dots')!;
  private readonly editor_: HTMLElement;
  // The space menu's Logins switch, and the tabs reloaded since it opened.
  private loginsChoice_: 'own'|'shared' = 'own';
  private reopened_ = 0;
  // A space just added: its menu opens once it is on screen.
  private editNew_ = false;

  constructor(top: Top) {
    this.top_ = top;
    this.editor_ = document.createElement('div');
    this.editor_.id = 'arcla-editor';
    this.editor_.popover = 'auto';
    document.body.append(this.editor_);
    top.onSpaces = (spaces, activeId) => {
      const moved = activeId !== this.activeId;
      const from = this.spaces.findIndex(s => s.id === this.activeId);
      const to = spaces.findIndex(s => s.id === activeId);
      this.spaces = spaces;
      this.activeId = activeId;
      this.render_();
      if (moved) {
        this.onChange();
        // Not on the first draw, nor when the space it was on is gone.
        if (from >= 0 && to >= 0) {
          const sidebar = document.querySelector<HTMLElement>('#sidebar')!;
          sidebar.removeAttribute('arcla-slide');
          sidebar.getBoundingClientRect();  // (so the animation starts again)
          sidebar.setAttribute('arcla-slide', to > from ? 'next' : 'prev');
        }
      }
      if (this.editNew_) {
        this.editNew_ = false;
        this.openEditor();
      } else if (this.editor_.matches(':popover-open')) {
        this.fillEditor_(false);
      }
    };
    document.querySelector('#arcla-space-more')!.addEventListener(
        'click', () => this.openEditor());
    this.setUpSwipe_();
  }

  // Swipe between spaces, as in Arc and the Firefox build: two fingers
  // sideways on the sidebar's touchpad move the space's name row and tabs
  // with them, and the name of the space they lead to slides in beside. Let
  // go past a third of the sidebar, or with a flick, and that space opens;
  // otherwise it springs back. There is no space before the first or after
  // the last: the list only gives a little there. The favorites and the pill
  // stay put. Only sideways scrolling is read (wheel events, as a touchpad
  // sends them): up and down still scroll the list.
  private setUpSwipe_() {
    const END_MS = 140;   // no event for this long: the fingers have left
    const FLICK = 0.6;    // pixels per millisecond
    const FLICK_MIN = 24; // pixels: a flick shorter than this is a nudge
    const sidebar = document.querySelector<HTMLElement>('#sidebar')!;
    const head = document.querySelector<HTMLElement>('#arcla-space-head')!;
    const clip = document.createElement('div');
    clip.id = 'arcla-swipe-clip';
    const ghost = document.createElement('div');
    ghost.id = 'arcla-swipe-ghost';
    clip.append(ghost);
    sidebar.append(clip);
    let swipe: {dx: number, target: Space|undefined, width: number,
                velocity: number, at: number|null}|null = null;
    let endTimer = 0;
    // The rest of a gesture that has already switched (a touchpad coasting).
    let quietUntil = 0;

    const show = () => {
      const {dx, target, width} = swipe!;
      // With a space that way the list follows the fingers; without one it
      // only gives a little.
      const x = target ? Math.max(-width, Math.min(width, dx)) :
                         dx / (1 + Math.abs(dx) / 60);
      sidebar.setAttribute('arcla-swiping', 'true');
      sidebar.style.setProperty('--arcla-swipe-x', `${x}px`);
      sidebar.style.setProperty(
          '--arcla-swipe-fade', String(1 - 0.7 * Math.min(1, Math.abs(x) / width)));
      clip.toggleAttribute('shown', !!target);
      if (target) {
        clip.style.top = `${head.offsetTop}px`;
        clip.style.height = `${head.offsetHeight}px`;
        ghost.textContent = (target.icon ? target.icon + ' ' : '') + target.name;
        ghost.style.paddingInlineStart = `${head.offsetLeft + 10}px`;
        ghost.style.transform = `translateX(${(x < 0 ? width : -width) + x}px)`;
        ghost.style.opacity = String(Math.min(1, 1.5 * Math.abs(x) / width));
      }
    };
    const finish = () => {
      clearTimeout(endTimer);
      if (!swipe) {
        return;
      }
      const {dx, target, width, velocity} = swipe;
      swipe = null;
      clip.removeAttribute('shown');
      const flick = Math.abs(dx) > FLICK_MIN && Math.abs(velocity) > FLICK &&
          Math.sign(velocity) === Math.sign(dx);
      if (target && (Math.abs(dx) > width / 3 || flick)) {
        quietUntil = Date.now() + 300;
        sidebar.removeAttribute('arcla-swiping');
        sidebar.style.removeProperty('--arcla-swipe-x');
        sidebar.style.removeProperty('--arcla-swipe-fade');
        // The new space slides in from the side the fingers went.
        this.top_.handler.switchSpace(target.id);
        return;
      }
      // Spring back.
      sidebar.setAttribute('arcla-swiping', 'back');
      sidebar.style.setProperty('--arcla-swipe-x', '0px');
      sidebar.style.setProperty('--arcla-swipe-fade', '1');
      setTimeout(() => {
        if (!swipe) {
          sidebar.removeAttribute('arcla-swiping');
        }
      }, 240);
    };

    sidebar.addEventListener('wheel', e => {
      if (e.ctrlKey || e.metaKey) {
        return;  // zoom
      }
      const scale = e.deltaMode === WheelEvent.DOM_DELTA_LINE ? 30 :
          e.deltaMode === WheelEvent.DOM_DELTA_PAGE ? 300 : 1;
      const deltaX = e.deltaX * scale;
      if (!swipe) {
        if (!deltaX || Math.abs(deltaX) <= Math.abs(e.deltaY * scale)) {
          return;  // up and down: the list scrolls as usual
        }
        if (Date.now() < quietUntil) {
          quietUntil = Date.now() + 300;
          e.preventDefault();
          return;
        }
        swipe = {dx: 0, target: undefined,
                 width: sidebar.getBoundingClientRect().width || 240,
                 velocity: 0, at: null};
      }
      e.preventDefault();
      e.stopPropagation();
      // The speed is measured between events: the first has none before it.
      if (swipe.at !== null) {
        const dt = Math.max(1, e.timeStamp - swipe.at);
        swipe.velocity = 0.7 * swipe.velocity + 0.3 * (-deltaX / dt);
      }
      swipe.at = e.timeStamp;
      // Natural scrolling: fingers moving left send a positive deltaX, and
      // the list moves left with them.
      swipe.dx -= deltaX;
      const i = this.spaces.findIndex(s => s.id === this.activeId);
      swipe.target = swipe.dx < 0 ? this.spaces[i + 1] :
          swipe.dx > 0 ? this.spaces[i - 1] : undefined;
      show();
      clearTimeout(endTimer);
      endTimer = setTimeout(finish, END_MS);
    }, {capture: true, passive: false});
  }

  // New Space (the "+" menu): a space is added, and its menu opens once it is
  // on screen.
  newSpace() {
    this.editNew_ = true;
    this.top_.handler.addSpace();
  }

  get active(): Space|undefined {
    return this.spaces.find(s => s.id === this.activeId);
  }

  // Ctrl+Alt+Arrow and the like: the next space, round the end.
  step(delta: number) {
    const i = this.spaces.findIndex(s => s.id === this.activeId);
    const next =
        this.spaces[(i + delta + this.spaces.length) % this.spaces.length];
    if (next) {
      this.top_.handler.switchSpace(next.id);
    }
  }

  // The tab menu's "Move to Space" (the menu is the browser's own).
  // `tabId` is a row's id or the tab's handle alone.
  moveTab(tabId: string, spaceId: string) {
    this.top_.handler.moveTabToSpace(tabId.split(':')[0]!, spaceId);
  }

  private render_() {
    const space = this.active;
    if (!space) {
      return;
    }
    // No dot before the name, as in Arc: only an icon the person chose.
    this.icon_.textContent = space.icon;
    this.name_.textContent = space.name;
    document.querySelector('#arcla-space-head')!.toggleAttribute(
        'has-icon', !!space.icon);
    this.dots_.replaceChildren(...this.spaces.map(s => {
      const dot = document.createElement('button');
      dot.className = 'arcla-space-dot' + (s.id === space.id ? ' active' : '');
      dot.title = s.name;
      dot.setAttribute('aria-label', s.name);
      dot.dataset['space'] = s.id;
      if (s.icon) {
        dot.textContent = s.icon;
      } else {
        dot.appendChild(
            Object.assign(document.createElement('span'), {className: 'dot'}));
      }
      dot.addEventListener('click', () => this.top_.handler.switchSpace(s.id));
      return dot;
    }));
    setLookColour(space.color);
  }

  // "Add a Site…" (the sidebar's menu, Links from other apps): asks for a
  // site; links to it from other apps then open in the space on screen.
  openAddSite() {
    let box = document.querySelector<HTMLElement>('#arcla-link-editor');
    if (!box) {
      box = document.createElement('div');
      box.id = 'arcla-link-editor';
      box.popover = 'auto';
      document.body.append(box);
    }
    const label =
        Object.assign(document.createElement('label'), {textContent: 'Add a Site'});
    const site = Object.assign(document.createElement('input'), {
      id: 'arcla-link-site',
      type: 'text',
      spellcheck: false,
      placeholder: 'github.com or github.com/mozilla',
    });
    site.setAttribute('aria-label', 'Site');
    const row = document.createElement('div');
    row.className = 'pop-row';
    row.append(site);
    const hint = document.createElement('div');
    hint.className = 'hint';
    const says = `Links to this site from other apps will open in ${
        this.active?.name || 'this space'}.`;
    hint.textContent = says;
    site.addEventListener('input', () => {
      hint.textContent = says;
      hint.removeAttribute('error');
    });
    site.addEventListener('keydown', async e => {
      if (e.key !== 'Enter') {
        return;
      }
      const text = site.value.trim();
      const {ok} = await this.top_.handler.addLinkSite(text);
      if (ok) {
        box.hidePopover();
      } else {
        hint.textContent = `\u201c${text}\u201d is not a web site.`;
        hint.setAttribute('error', '');
      }
    });
    box.replaceChildren(label, row, hint);
    const anchor = document.querySelector('#arcla-space-head')!;
    const r = anchor.getBoundingClientRect();
    box.style.left = '2px';
    box.style.top = `${Math.round(r.bottom + 4)}px`;
    box.showPopover();
    site.focus();
  }

  openEditor() {
    this.fillEditor_(true);
    const anchor = document.querySelector('#arcla-space-head')!;
    const r = anchor.getBoundingClientRect();
    this.editor_.style.left = '2px';
    this.editor_.style.top = `${Math.round(r.bottom + 4)}px`;
    this.editor_.showPopover();
    this.editor_.querySelector<HTMLInputElement>('#arcla-sp-name')?.focus();
  }

  // The space's menu: its icon and name, its colour, its Appearance, and
  // Delete Space when there is another space to take its tabs.
  private fillEditor_(fresh: boolean) {
    const space = this.active;
    if (!space) {
      return;
    }
    // The space as it is now: the editor stays open across changes.
    const update = (changes: Partial<Space>) => {
      const now = this.spaces.find(s => s.id === space.id);
      if (now) {
        this.top_.handler.updateSpace({...now, ...changes});
      }
    };
    if (fresh || this.editor_.dataset['space'] !== space.id) {
      this.editor_.dataset['space'] = space.id;
      const label = (text: string) =>
          Object.assign(document.createElement('label'), {textContent: text});
      const icon = Object.assign(document.createElement('input'), {
        id: 'arcla-sp-icon',
        type: 'text',
        maxLength: 8,
        placeholder: '●',
        value: space.icon,
      });
      icon.setAttribute('aria-label', 'Icon');
      const name = Object.assign(document.createElement('input'), {
        id: 'arcla-sp-name',
        type: 'text',
        maxLength: 40,
        value: space.name,
      });
      name.setAttribute('aria-label', 'Name');
      icon.addEventListener('input', () => update({icon: icon.value.trim()}));
      name.addEventListener(
          'input', () => update({name: name.value.trim() || 'Space'}));
      name.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          this.editor_.hidePopover();
        }
      });
      const row = document.createElement('div');
      row.className = 'pop-row';
      row.append(icon, name);
      const swatches = document.createElement('div');
      swatches.className = 'swatches';
      for (const c of COLOURS) {
        const b = document.createElement('button');
        b.className = 'swatch';
        b.dataset['color'] = c.id;
        b.title = c.id;
        b.setAttribute('aria-label', c.id);
        b.style.background = swatchOf(c);
        b.addEventListener('click', () => update({color: c.id}));
        swatches.append(b);
      }
      const modes = document.createElement('div');
      modes.className = 'seg';
      for (const [m, text] of [['auto', 'Auto'], ['light', 'Light'],
                               ['dark', 'Dark']] as const) {
        const b = document.createElement('button');
        b.dataset['mode'] = m;
        b.textContent = text;
        b.addEventListener('click', () => update({mode: m}));
        modes.append(b);
      }
      const archive = document.createElement('div');
      archive.className = 'seg archive';
      for (const [hours, text] of [[12, '12 hours'], [24, '24 hours'],
                                   [168, '7 days'], [720, '30 days']] as const) {
        const b = document.createElement('button');
        b.dataset['archive'] = String(hours);
        b.textContent = text;
        b.addEventListener('click', () => update({archiveAfter: hours}));
        archive.append(b);
      }
      const hint = document.createElement('div');
      hint.className = 'hint';
      hint.textContent =
          'Tabs below the line you have not used for this long go to the ' +
          'Archive.';
      // The AI panel's provider in this space (aiChoose in the Firefox
      // build).
      const ai = document.createElement('select');
      ai.id = 'arcla-sp-ai';
      ai.setAttribute('aria-label', 'AI panel');
      for (const [value, text] of
               [['', 'Choose when first opened'], ['claude', 'Claude'],
                ['chatgpt', 'ChatGPT'], ['gemini', 'Gemini'],
                ['copilot', 'Copilot'], ['lechat', 'Le Chat'],
                ['none', 'None']] as const) {
        ai.append(Object.assign(
            document.createElement('option'), {value, textContent: text}));
      }
      ai.addEventListener('change', () => update({ai: ai.value}));
      const aiBox = document.createElement('div');
      aiBox.className = 'select';
      aiBox.append(ai);
      // History per space (as Arc's profiles keep it apart): shared, or this
      // space's own.
      const history = document.createElement('div');
      history.className = 'seg history';
      for (const [value, text] of [['', 'Shared'], ['own', 'This Space Only']] as
           const) {
        const b = document.createElement('button');
        b.dataset['history'] = value;
        b.textContent = text;
        b.addEventListener('click', () => update({history: value}));
        history.append(b);
      }
      const historyHint = document.createElement('div');
      historyHint.className = 'hint history-hint';
      this.editor_.replaceChildren(
          label('Space'), row, label('Colour'), swatches, label('Appearance'),
          modes, label('Archive tabs after'), archive, hint, label('AI panel'),
          aiBox, label('History'), history, historyHint);
      // Logins: Own, or Shared with the other spaces listed (a dot of each
      // space's colour, a tick on the ones whose logins this space uses).
      // Shared alone shows the list and changes nothing until a space is
      // picked.
      const others = this.spaces.filter(s => s.id !== space.id);
      this.loginsChoice_ =
          others.some(s => s.logins === space.logins) ? 'shared' : 'own';
      this.reopened_ = 0;
      if (others.length) {
        const change = (like: string) => {
          this.top_.handler.setSpaceLogins(space.id, like).then(result => {
            this.reopened_ += result.reopened;
            this.fillEditor_(false);
          });
        };
        const choice = document.createElement('div');
        choice.className = 'seg';
        for (const [l, text] of [['own', 'Own'], ['shared', 'Shared']] as
             const) {
          const b = document.createElement('button');
          b.dataset['logins'] = l;
          b.textContent = text;
          b.addEventListener('click', () => {
            this.loginsChoice_ = l;
            if (l === 'own') {
              change('');
            }
            this.fillEditor_(false);
          });
          choice.append(b);
        }
        const list = document.createElement('div');
        list.className = 'themes spaces';
        for (const s of others) {
          const b = document.createElement('button');
          b.className = 'theme';
          b.dataset['share'] = s.id;
          b.title = s.name;
          const dot = document.createElement('span');
          dot.className = 'dot';
          dot.style.background =
              swatchOf(COLOURS.find(c => c.id === s.color) ?? COLOURS[0]!);
          const name = document.createElement('span');
          name.className = 'name';
          name.textContent = s.icon ? `${s.icon} ${s.name}` : s.name;
          const tick = document.createElement('span');
          tick.className = 'tick';
          b.append(dot, name, tick);
          b.addEventListener('click', () => change(s.id));
          list.append(b);
        }
        const shared = document.createElement('div');
        shared.className = 'logins-shared';
        shared.append(list);
        const note = document.createElement('div');
        note.className = 'note';
        const logins = document.createElement('div');
        logins.className = 'logins';
        logins.append(label('Logins'), choice, shared, note);
        this.editor_.append(logins);
      }
      if (this.spaces.length > 1) {
        const del = document.createElement('button');
        del.className = 'pop-danger';
        del.textContent = 'Delete Space';
        del.addEventListener('click', () => {
          this.editor_.hidePopover();
          this.top_.handler.deleteSpace(space.id);
        });
        this.editor_.append(del);
      }
    }
    const ai = this.editor_.querySelector<HTMLSelectElement>('#arcla-sp-ai');
    if (ai) {
      ai.value = space.ai;
    }
    for (const b of this.editor_.querySelectorAll<HTMLElement>('[data-color]')) {
      b.classList.toggle('sel', b.dataset['color'] === space.color);
    }
    for (const b of this.editor_.querySelectorAll<HTMLElement>('[data-mode]')) {
      b.classList.toggle('sel', b.dataset['mode'] === space.mode);
    }
    for (const b of
             this.editor_.querySelectorAll<HTMLElement>('[data-archive]')) {
      b.classList.toggle(
          'sel', b.dataset['archive'] === String(space.archiveAfter));
    }
    for (const b of
             this.editor_.querySelectorAll<HTMLElement>('[data-history]')) {
      b.classList.toggle('sel', b.dataset['history'] === space.history);
    }
    const historyHint =
        this.editor_.querySelector<HTMLElement>('.history-hint');
    if (historyHint) {
      historyHint.textContent = space.history === 'own' ?
          'The address bar here suggests only pages visited in this space, ' +
              'and other spaces do not suggest them.' :
          'The address bar suggests pages visited in any space that shares ' +
              'its history.';
    }
    const sharers = this.spaces.filter(
        s => s.id !== space.id && s.logins === space.logins);
    this.editor_.setAttribute('logins', this.loginsChoice_);
    for (const b of this.editor_.querySelectorAll<HTMLElement>('[data-logins]')) {
      b.classList.toggle('sel', b.dataset['logins'] === this.loginsChoice_);
    }
    for (const b of this.editor_.querySelectorAll<HTMLElement>('[data-share]')) {
      b.classList.toggle('sel', sharers.some(s => s.id === b.dataset['share']));
    }
    const note = this.editor_.querySelector<HTMLElement>('.logins .note');
    if (note) {
      note.textContent = this.loginsChoice_ === 'own' ?
          'Sites in this space have their own cookies and sign-ins. ' +
              'Bookmarks are shared by all spaces.' :
          sharers.length ?
          `Signed in wherever ${sharers.map(s => s.name).join(', ')} ${
              sharers.length > 1 ? 'are' : 'is'}.` :
          'Choose the space whose logins this one uses.';
      if (this.reopened_) {
        note.textContent += ` ${this.reopened_} open ${
            this.reopened_ === 1 ? 'tab' : 'tabs'} reloaded with these logins.`;
      }
    }
  }
}
