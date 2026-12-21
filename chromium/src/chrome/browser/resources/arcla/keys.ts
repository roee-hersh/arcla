// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The shortcut editor (docs/firefox-design.md, "Keyboard shortcuts"; the
// Firefox build's renderShortcuts and shortcutProblem): two lists, Arcla's
// shortcuts and the browser's that people use most. Change waits for keys.
// The rows and their keys come from the browser, which also checks and keeps
// what is chosen here.

import type {SheetHandlerRemote, SheetPageCallbackRouter, ShortcutKeys, ShortcutRow, TakenKey} from './arcla.mojom-webui.js';
import {isMac} from './platform.js';

type Keys = ShortcutKeys;

interface Note {
  text: string;
  // The row being changed and the keys pressed, when they were refused.
  row?: ShortcutRow;
  keys?: Keys;
  // The other row that has those keys: a swap may be offered.
  clash?: ShortcutRow;
}

const KEYCODES: Record<string, string> = {
  ArrowDown: 'VK_DOWN',
  ArrowLeft: 'VK_LEFT',
  ArrowRight: 'VK_RIGHT',
  ArrowUp: 'VK_UP',
  Enter: 'VK_RETURN',
  ' ': 'VK_SPACE',
  Escape: 'VK_ESCAPE',
  Tab: 'VK_TAB',
  Home: 'VK_HOME',
  End: 'VK_END',
  PageUp: 'VK_PAGE_UP',
  PageDown: 'VK_PAGE_DOWN',
  Insert: 'VK_INSERT',
  Delete: 'VK_DELETE',
};
const KEY_NAMES: Record<string, string> = {
  VK_LEFT: '←',
  VK_RIGHT: '→',
  VK_UP: '↑',
  VK_DOWN: '↓',
  VK_RETURN: 'Enter',
  VK_ESCAPE: 'Esc',
  VK_TAB: 'Tab',
  VK_SPACE: 'Space',
  VK_HOME: 'Home',
  VK_END: 'End',
  VK_PAGE_UP: 'Page Up',
  VK_PAGE_DOWN: 'Page Down',
  VK_INSERT: 'Insert',
  VK_DELETE: 'Delete',
};
// Signs a shortcut may use (the key that types each on a US keyboard).
const SIGNS = ',./;\'[]\\-=`';
// Keys the system or the browser keep, whatever the editor says.
const RESERVED = new Set(isMac ? [
  'accel|C:VK_TAB', 'accel,shift|C:VK_TAB', 'accel|C:VK_PAGE_UP',
  'accel|C:VK_PAGE_DOWN', 'accel,shift|C:VK_PAGE_UP',
  'accel,shift|C:VK_PAGE_DOWN', 'control|C:VK_TAB', 'control,shift|C:VK_TAB',
  'accel|K:Q', 'accel|C:VK_SPACE', 'control|C:VK_SPACE', 'accel|K:H',
  'accel,alt|K:H', 'accel|K:M', 'accel|K:`', 'accel,alt|C:VK_ESCAPE',
] : [
  'accel|C:VK_TAB', 'accel,shift|C:VK_TAB', 'accel|C:VK_PAGE_UP',
  'accel|C:VK_PAGE_DOWN', 'accel,shift|C:VK_PAGE_UP',
  'accel,shift|C:VK_PAGE_DOWN', 'alt|C:VK_F4', 'alt|C:VK_TAB',
  'alt,shift|C:VK_TAB', 'alt|C:VK_SPACE', 'alt|C:VK_ESCAPE',
  'accel|C:VK_ESCAPE', 'accel,shift|C:VK_ESCAPE', 'accel,alt|C:VK_DELETE',
  'accel|C:VK_F4',
]);

function make(tag: string, cls: string, text = ''): HTMLElement {
  const node = document.createElement(tag);
  if (cls) {
    node.className = cls;
  }
  if (text) {
    node.textContent = text;
  }
  return node;
}

function mods(k: Keys): string[] {
  return k.modifiers.split(',').filter(Boolean);
}

function isFunctionKey(keycode: string): boolean {
  return /^VK_F([1-9]|1[0-9]|2[0-4])$/.test(keycode);
}

/** Keys as text, as the menus write them: Ctrl+Shift+C, on a Mac ⇧⌘C. */
export function prettyKeys(k: Keys|null): string {
  if (!k || (!k.key && !k.keycode && !k.digits)) {
    return 'None';
  }
  const m = mods(k);
  let text = '';
  const names = isMac ?
      [['control', '⌃'], ['alt', '⌥'], ['shift', '⇧'], ['accel', '⌘']] :
      [['accel', 'Ctrl+'], ['shift', 'Shift+'], ['alt', 'Alt+']];
  for (const [id, name] of names) {
    if (m.includes(id!)) {
      text += name;
    }
  }
  const key = k.digits ? '1 … 9' :
      k.key || KEY_NAMES[k.keycode] || k.keycode.replace(/^VK_/, '');
  return text + key;
}

/** What keys mean, for comparing: one string per key (nine for digits). */
function keysIds(k: Keys|null): string[] {
  if (!k) {
    return [];
  }
  const m = mods(k).sort().join(',');
  if (k.digits) {
    return [1, 2, 3, 4, 5, 6, 7, 8, 9].map(d => `${m}|K:${d}`);
  }
  if (!k.key && !k.keycode) {
    return [];
  }
  return [k.key ? `${m}|K:${k.key.toUpperCase()}` : `${m}|C:${k.keycode}`];
}

function same(a: Keys, b: Keys): boolean {
  return keysIds(a).join() === keysIds(b).join();
}

/** The letter or digit on the key, also on a Hebrew or Russian layout. */
function eventChar(e: KeyboardEvent): string {
  if (/^[a-z0-9]$/i.test(e.key)) {
    return e.key.toUpperCase();
  }
  const m = /^(?:Key([A-Z])|Digit([0-9]))$/.exec(e.code);
  if (m) {
    return (m[1] || m[2])!;
  }
  return e.key.length === 1 ? e.key.toUpperCase() : '';
}

export class ShortcutEditor {
  private readonly card_ = document.querySelector<HTMLElement>('#arcla-keys')!;
  private rows_: ShortcutRow[] = [];
  private taken_: TakenKey[] = [];
  private recording_: string|null = null;
  private note_: Note|null = null;

  constructor(
      private readonly handler_: SheetHandlerRemote,
      router: SheetPageCallbackRouter) {
    router.showShortcuts.addListener(() => this.open_());
    router.shortcutsChanged.addListener(() => {
      if (this.isOpen()) {
        this.load_().then(() => this.render_());
      }
    });
    // While a row waits for its keys, every key goes to the editor.
    document.addEventListener('keydown', e => this.onKey_(e), true);
    document.addEventListener('keyup', e => {
      if (this.recording_) {
        e.preventDefault();
        e.stopPropagation();
      }
    }, true);
  }

  isOpen(): boolean {
    return !this.card_.hidden;
  }

  /** Another sheet takes the page, or the editor was closed. */
  hide() {
    this.recording_ = null;
    this.note_ = null;
    this.card_.hidden = true;
    this.card_.replaceChildren();
  }

  private async load_() {
    const {rows, taken} = await this.handler_.getShortcuts();
    this.rows_ = rows;
    this.taken_ = taken;
  }

  private async open_() {
    this.recording_ = null;
    this.note_ = null;
    await this.load_();
    this.card_.hidden = false;
    this.render_();
    this.card_.querySelector<HTMLElement>('button.change')?.focus();
    document.documentElement.toggleAttribute('arcla-keys-ready', true);
  }

  private close_() {
    this.hide();
    this.handler_.closeShortcuts();
  }

  private onKey_(e: KeyboardEvent) {
    if (!this.isOpen()) {
      return;
    }
    const id = this.recording_;
    if (!id) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        this.close_();
      }
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    if (['Shift', 'Control', 'Alt', 'Meta', 'AltGraph', 'OS', 'CapsLock']
            .includes(e.key) ||
        e.isComposing) {
      return;
    }
    const row = this.rows_.find(r => r.id === id)!;
    if (e.key === 'Escape' && !e.shiftKey && !e.ctrlKey && !e.altKey &&
        !e.metaKey) {
      // Esc gives up (Peek's own Esc comes back with its reset button).
      this.recording_ = null;
      this.note_ = null;
      this.render_();
      return;
    }
    const keys = this.keysOfEvent_(e, row);
    if (!keys) {
      this.note_ = {
        text: 'That key cannot be used for a shortcut. Try another.',
      };
      this.render_();
      return;
    }
    const problem = this.problem_(row, keys, this.rows_);
    if (problem) {
      this.note_ = {...problem, row, keys};
      this.render_();
      return;
    }
    this.recording_ = null;
    this.set_(row, keys).then(ok => {
      this.note_ = {
        text: ok ? `“${row.label}” is now ${prettyKeys(keys)}.` :
                   'That key cannot be used for a shortcut. Try another.',
      };
      this.render_();
    });
  }

  /** Keys from a key press, as they are kept. */
  private keysOfEvent_(e: KeyboardEvent, row: ShortcutRow): Keys|null {
    // Not the Windows key, and not AltGr: that is typing.
    if (!isMac && (e.metaKey || e.getModifierState('AltGraph'))) {
      return null;
    }
    const m: string[] = [];
    if (e.altKey) {
      m.push('alt');
    }
    if (e.ctrlKey) {
      m.push(isMac ? 'control' : 'accel');
    }
    if (e.metaKey) {
      m.push('accel');
    }
    if (e.shiftKey) {
      m.push('shift');
    }
    const keys: Keys =
        {modifiers: m.sort().join(','), key: '', keycode: '', digits: false};
    if (row.defaults.digits) {
      if (/^(Digit|Numpad)[1-9]$/.test(e.code)) {
        return {...keys, digits: true};
      }
      return keys.modifiers ? keys : null;
    }
    if (['Backspace', 'Unidentified', 'Dead', 'Process'].includes(e.key)) {
      return null;
    }
    const named = KEYCODES[e.key] ??
        (/^F([1-9]|1[0-9]|2[0-4])$/.test(e.key) ? 'VK_' + e.key : '');
    if (named) {
      return {...keys, keycode: named};
    }
    const ch = eventChar(e);
    if (/^[A-Z0-9]$/.test(ch) || (ch && SIGNS.includes(ch))) {
      return {...keys, key: ch};
    }
    return null;
  }

  /** Why these keys cannot be this row's; with `clash`, a swap may do. */
  private problem_(row: ShortcutRow, keys: Keys, rows: ShortcutRow[]):
      Note|null {
    const pretty = prettyKeys(keys);
    const ids = keysIds(keys);
    const hasCommand = mods(keys).some(m => m !== 'shift');
    if (ids.some(id => RESERVED.has(id))) {
      return {
        text: `${pretty} belongs to the system or the browser and cannot ` +
            'be changed. Try another.',
      };
    }
    if (!hasCommand && !isFunctionKey(keys.keycode) &&
        !(row.peek && keys.keycode === 'VK_ESCAPE')) {
      return {
        text: `${pretty} is needed for typing and moving around. Add ` +
            (isMac ? '⌘, ⌥ or ⌃.' : 'Ctrl or Alt.'),
      };
    }
    if (row.defaults.digits && !keys.digits) {
      return {
        text: 'Press a number key with the keys to use, for example ' +
            (isMac ? '⌥1.' : 'Alt+1.'),
      };
    }
    // Other shortcuts in this editor.
    for (const other of rows) {
      if (other.id === row.id ||
          !keysIds(other.keys).some(id => ids.includes(id))) {
        continue;
      }
      // Peek's keys clash too: a shortcut for every page would take the key
      // before Peek sees it.
      if (other.fixed) {
        return {
          text: `${pretty} is already “${other.label}”, which cannot be ` +
              'changed.',
        };
      }
      return {text: `${pretty} is already “${other.label}”.`, clash: other};
    }
    // The browser's other shortcuts: Arcla may take the ones it takes by
    // default (Ctrl+D, Ctrl+S, ...).
    const arclaDefaults = new Set(
        this.rows_.filter(r => !r.browser).flatMap(r => keysIds(r.defaults)));
    if (!row.browser && ids.every(id => arclaDefaults.has(id))) {
      return null;
    }
    for (const taken of this.taken_) {
      if (!keysIds(taken.keys).some(id => ids.includes(id))) {
        continue;
      }
      // A listed row's own first key is that row.
      if (this.rows_.some(
              r => r.browser && r.command === taken.command &&
                  same(r.defaults, taken.keys))) {
        continue;
      }
      if (row.browser && taken.command === row.command) {
        return {
          text: `${pretty} already does this (a second key the browser ` +
              'has for it). Try another.',
        };
      }
      return {text: `The browser already uses ${pretty}. Try another.`};
    }
    return null;
  }

  private async set_(row: ShortcutRow, keys: Keys|null): Promise<boolean> {
    const {ok} = await this.handler_.setShortcut(row.id, keys);
    await this.load_();
    return ok;
  }

  private line_(row: ShortcutRow): HTMLElement {
    const now = this.recording_ === row.id;
    const keys = now ?
        make('span', 'rec', 'Press the new keys… (Esc: cancel)') :
        make('kbd', '', prettyKeys(row.keys));
    const line = make(
        'div', 'row' + (row.custom ? ' custom' : '') + (now ? ' now' : ''));
    line.dataset['id'] = row.id;
    line.append(make('span', 'what', row.label), keys);
    if (row.fixed) {
      line.append(make('span', 'fixed', 'Can\'t be changed'));
      return line;
    }
    const change = make('button', 'change', now ? 'Cancel' : 'Change');
    change.setAttribute(
        'aria-label', `${now ? 'Cancel changing' : 'Change'} ${row.label}`);
    change.addEventListener('click', () => {
      this.recording_ = now ? null : row.id;
      this.note_ = null;
      this.render_();
      this.card_
          .querySelector<HTMLElement>(
              `[data-id="${CSS.escape(row.id)}"] button.change`)
          ?.focus();
    });
    const reset = make('button', 'reset') as HTMLButtonElement;
    reset.title = `Back to ${prettyKeys(row.defaults)}`;
    reset.setAttribute(
        'aria-label', `Reset ${row.label} to ${prettyKeys(row.defaults)}`);
    reset.disabled = !row.custom;
    reset.addEventListener('click', () => {
      this.recording_ = null;
      this.set_(row, null).then(() => {
        this.note_ = {
          text: `“${row.label}” is back to ${prettyKeys(row.defaults)}.`,
        };
        this.render_();
      });
    });
    line.append(change, reset);
    return line;
  }

  private render_() {
    const note = this.note_;
    const noteBox =
        make('div', 'note' + (note?.clash || note?.row ? ' bad' : ''));
    noteBox.setAttribute('role', 'status');
    if (note) {
      noteBox.append(make('span', '', note.text));
      const other = note.clash;
      const mine = note.row;
      // A swap: the other shortcut takes this one's keys, when they fit it.
      if (other && mine && note.keys && !other.defaults.digits &&
          !mine.defaults.digits &&
          !this.problem_(
              other, mine.keys, this.rows_.filter(r => r.id !== mine.id))) {
        const theirs = mine.keys;
        const wanted = note.keys;
        const swap = make(
            'button', 'swap',
            `Swap: “${other.label}” gets ${prettyKeys(theirs)}`);
        swap.addEventListener('click', async () => {
          this.recording_ = null;
          // (This row lets go of its keys first, so the two never clash.)
          await this.handler_.swapShortcuts(mine.id, wanted, other.id, theirs);
          await this.load_();
          this.note_ = {
            text: `Swapped: “${mine.label}” is ${prettyKeys(wanted)}, “${
                other.label}” is ${prettyKeys(theirs)}.`,
          };
          this.render_();
        });
        noteBox.append(swap);
      }
    }
    const old = this.card_.querySelector('.list');
    const scrolled = old?.scrollTop ?? 0;
    const list = make('div', 'list');
    list.append(
        make('div', 'sec', 'Arcla'),
        ...this.rows_.filter(r => !r.browser).map(r => this.line_(r)),
        make('div', 'sec', 'Browser'),
        ...this.rows_.filter(r => r.browser).map(r => this.line_(r)));
    const buttons = make('div', 'btns');
    const resetAll = make('button', 'reset-all', 'Reset all');
    resetAll.addEventListener('click', async () => {
      this.recording_ = null;
      await this.handler_.resetShortcuts();
      await this.load_();
      this.note_ = {text: 'All of these shortcuts are back to their defaults.'};
      this.render_();
    });
    const done = make('button', 'pri done', 'Done');
    done.addEventListener('click', () => this.close_());
    buttons.append(resetAll, done);
    const title = make('h2', '', 'Keyboard shortcuts');
    this.card_.replaceChildren(
        title,
        make(
            'p', '',
            'Click Change, then press the new keys. They work in every ' +
                'window at once.'),
        list, noteBox, buttons);
    // The list keeps its place while rows change under the pointer.
    list.scrollTop = scrolled;
    // The focus stays on the row being recorded (its button was redrawn).
    if (this.recording_) {
      this.card_
          .querySelector<HTMLElement>(
              `[data-id="${CSS.escape(this.recording_)}"] button.change`)
          ?.focus();
    } else if (!this.card_.contains(document.activeElement)) {
      done.focus();
    }
  }
}
