// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// GitHub folders (docs/firefox-design.md, "A GitHub folder"; the Firefox
// build's "GitHub folders" in arcla.js, which this follows). A folder above
// the divider that fills itself from github.com with the login already in
// the browser: no token. The way of asking github.com follows Zen Browser's
// live folders (src/zen/live-folders/ZenLiveFolder.sys.mjs and
// providers/GithubLiveFolder.sys.mjs, MPL-2.0): the request is made as the
// site itself, so its cookies go with it; /pulls answers JSON to
// "Accept: application/json", the older HTML list otherwise; 404 means not
// signed in; any other failure leaves the folder as it was.
//
// Here: what to ask, reading the answer, and what was last seen of each row.
// The browser makes the request (only to the site itself), keeps each
// folder's state in arcla.github.folders under the folder's key, and makes
// the folder's tabs match the rows it is given. A folder's key is on its
// holder, a row's pull request on its tab; both are kept by the session.

import type {GithubMarks, GithubMenu} from './arcla.mojom-webui.js';
import type {Top} from './top.js';

export type GhPrState = 'open'|'draft'|'merged'|'closed';

export interface GhItem {
  id: string;
  repo: string;
  number: number;
  title: string;
  author: string;
  url: string;
  updated: string;
  state: GhPrState;
  // What it was when the folder last looked, and when it was last opened.
  mark?: string;
  seen?: string|null;
  changed?: boolean;
  dismissed?: boolean;
}

export interface GhOptions {
  assigned: boolean;
  review: boolean;
  created: boolean;
  drafts: boolean;
}

export interface GhState {
  kind: 'pulls'|'issues';
  options: GhOptions;
  hiddenRepos: string[];
  repos: string[];
  interval: number;
  lastRefresh: number;
  lastAttempt: number;
  items: GhItem[];
  dismissed: Record<string, string>;
  filled?: boolean;
  signedOut?: boolean;
  lastError?: string;
  failures?: number;
  lastAnswer?: unknown;
  // Organizations whose pull requests GitHub left out until you sign in to
  // them with their single sign-on.
  sso?: string[];
}

export interface GhRow {
  key: string;
  id: string;
  state: GhPrState;
  changed: boolean;
  gone: boolean;
  tip: string;
  item: GhItem|null;
}

interface Answer {
  status: number;
  type: string;
  final: string;
  text: string;
  url: string;
}

type Loaded = {status: 'ok', items: GhItem[], sso: string[]}|
    {status: 'signin'}|{status: 'failed', why: string};

const INTERVALS = [5, 15, 30, 60];
const ACCEPT = 'application/json,text/html';
// A pull-request folder lists those updated within this many days, as Arc's.
const PULLS_DAYS = 14;
// An organization's name on GitHub, and at most this many of those whose
// single sign-on a folder asks for.
const LOGIN = /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/;
const SSO_MAX = 5;
const NOT_NAMES =
    new Set(['true', 'false', 'null', 'none', 'enabled', 'disabled',
             'required', 'enforced', 'active', 'inactive']);

// Live updates. A row's page is read again for its channels after this long
// (GitHub signs them with the time; when that runs out is not said), and at
// most this many rows of a folder are heard.
const LIVE_FRESH = 45 * 60 * 1000;
const LIVE_MAX = 40;
// A push asks for the folder's list again after this (several pushes come
// together), and not more often than every few seconds.
const PUSH_WAIT = 800;
const PUSH_GAP = 3000;
// GitHub's lists lag its pushes by a few seconds (a reopened pull request
// is in them 3-6 s later): after a push the folder asks again at these
// times too.
const PUSH_AGAIN = [5000, 15000];
// A row that leaves the folder (closed, merged, no longer asking for you) is
// still heard for a day, the latest ones first, so that its coming back
// (reopened, asking again) is heard too.
const LIVE_GONE = 24 * 60 * 60 * 1000;
const LIVE_GONE_MAX = 20;

function unescapeAttr(text: string): string {
  return text.replace(/&(amp|quot|#39|#x3D|#61);/g, (_, e: string) => ({
    'amp': '&',
    'quot': '"',
    '#39': "'",
    '#x3D': '=',
    '#61': '=',
  } as Record<string, string>)[e]!);
}

// The name inside a signed channel ("pull_request:123"), or ''.
// The organizations GitHub says it left out of an answer until you sign in
// to them with their single sign-on: in a page, its banner's link to
// /orgs/<name>/sso; in JSON, that link or names under a key about single
// sign-on (SSO, SAML).
export function ssoOrgs(text: string, json: Loose): string[] {
  const found = new Set<string>();
  const add = (name: unknown) => {
    if (typeof name === 'string' && found.size < SSO_MAX &&
        LOGIN.test(name) && !NOT_NAMES.has(name.toLowerCase())) {
      found.add(name);
    }
  };
  for (const m of text.matchAll(
           /\\?\/orgs\\?\/([A-Za-z0-9-]{1,39})\\?\/sso(?![A-Za-z0-9_-])/g)) {
    add(m[1]);
  }
  const names = (v: unknown, depth: number) => {
    if (depth > 3 || !v) {
      return;
    }
    if (typeof v === 'string') {
      add(v);
    } else if (Array.isArray(v)) {
      v.slice(0, 50).forEach(x => names(x, depth + 1));
    } else if (typeof v === 'object') {
      const o = v as Record<string, unknown>;
      for (const k of ['login', 'name', 'organization', 'org',
                       'organizationLogin', 'orgLogin']) {
        if (k in o) {
          names(o[k], depth + 1);
        }
      }
    }
  };
  let seen = 0;
  const walk = (v: unknown, depth: number) => {
    if (depth > 8 || ++seen > 5000 || !v || typeof v !== 'object') {
      return;
    }
    for (const [k, x] of Object.entries(v)) {
      if (/sso|saml/i.test(k)) {
        names(x, 0);
      } else {
        walk(x, depth + 1);
      }
    }
  };
  walk(json, 0);
  return [...found];
}

export function channelName(signed: string): string {
  try {
    const c = JSON.parse(atob(signed.split('--')[0]!)).c;
    return typeof c === 'string' ? c : '';
  } catch (e) {
    return '';
  }
}

// What a pull request's or issue's own page gives for live updates: GitHub's
// live socket, the signed channels of the item (its changes, its state) and
// of the user's notifications. Nothing else of the page is read.
export function readLive(text: string):
    {socket: string, notify: string, channels: string[], names: string[]} {
  const out = {socket: '', notify: '', channels: [] as string[],
               names: [] as string[]};
  for (const m of text.matchAll(/data-channel="([^"]{1,600})"/g)) {
    const signed = unescapeAttr(m[1]!);
    const name = channelName(signed);
    if (/^(pull_request:\d+|issue:\d+:state)$/.test(name)) {
      if (!out.channels.includes(signed)) {
        out.channels.push(signed);
        out.names.push(name);
      }
    } else if (/^notification-changed:\d+$/.test(name)) {
      out.notify = signed;
    }
  }
  const link = text.match(/<link\b[^>]*\brel="shared-web-socket"[^>]*>/);
  const href = link?.[0].match(/\bhref="([^"]{1,2000})"/);
  if (href) {
    out.socket = unescapeAttr(href[1]!);
  }
  return out;
}

interface Live {
  socket: string;
  notify: string;
  // By item id: its signed channels, their names, when they were read, its
  // page, and when it left the folder (0 while it is in it).
  items: Map<string, {
    channels: string[],
    names: string[],
    at: number,
    url: string,
    gone: number,
  }>;
}

// The page's policy lets text become a document only through this (the
// document is never shown and runs nothing).
interface HtmlPolicy {
  createHTML: (text: string) => string;
}
const html: HtmlPolicy =
    (window as unknown as {
      trustedTypes: {
        createPolicy: (name: string, rules: HtmlPolicy) => HtmlPolicy,
      },
    }).trustedTypes.createPolicy(
        'arcla-github', {createHTML: (text: string) => text});

// What GitHub answers, read field by field: each is checked where it is
// used.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Loose = any;

// A map from the browser, as an object (the bindings give either).
function plain<T>(map: unknown): Record<string, T> {
  return map instanceof Map ? Object.fromEntries(map) :
                              (map ?? {}) as Record<string, T>;
}

export class Github {
  // The folder whose menu is open (its row is lit meanwhile).
  menuOpen = '';
  base = 'https://github.com';
  // By folder key.
  state: Record<string, GhState> = {};
  // For tests: how many refreshes have ended, and how the last one did.
  refreshes = 0;
  last: {key: string, status: string, why?: string}|null = null;

  // Live updates: whether GitHub's live socket is open, and how many pushes
  // came (for tests).
  liveOpen = false;
  pushes = 0;

  private marks_: GithubMarks = {folders: {}, rows: {}, outside: []};
  private readonly live_ = new Map<string, Live>();
  private liveOpened_ = false;
  private readonly liveBusy_ = new Set<string>();
  private readonly pushTimers_ = new Map<string, number>();
  private readonly lastPush_ = new Map<string, number>();
  private readonly pushAgain_ = new Map<string, number[]>();
  private private_ = false;
  private ready_ = false;
  private readonly busy_ = new Set<string>();
  private readonly again_ = new Set<string>();
  // A row that left the list while on screen: merged or closed, by tab.
  private readonly gone_ = new Map<string, GhPrState|''>();
  // What was last known of each row's pull request, by tab.
  private readonly known_ = new Map<string, GhItem>();
  private readonly urls_ = new Set<string>();
  private active_: string|null = null;
  private signInTimer_ = 0;
  // Tabs on an organization's single sign-on (or its SAML pages).
  private ssoTabs_ = new Set<string>();
  private ssoPending_ = false;
  private readonly top_: Top;
  private readonly changed_: () => void;

  constructor(top: Top, changed: () => void) {
    this.top_ = top;
    this.changed_ = changed;
    top.onGithubMarks = marks => this.onMarks_(marks);
    top.onGithubFolderMade = (key, kind) => this.onFolderMade_(key, kind);
    top.onGithubMenu = (key, what, arg) => this.onMenu_(key, what, arg);
    top.onGithubRowClosed = (key, id) => this.onRowClosed_(key, id);
    top.onGithubPushed = (channel, open) => this.onPushed_(channel, open);
    this.init_();
  }

  private async init_() {
    const {base, privateWindow, folders} =
        await this.top_.handler.githubInit();
    this.base = base;
    // A private window's folders live and go with it: nothing of them is
    // written to the profile.
    this.private_ = privateWindow;
    for (const [key, text] of Object.entries(plain<string>(folders))) {
      if (this.state[key]) {
        continue;
      }
      try {
        const saved = JSON.parse(text);
        if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
          this.state[key] = saved;
        }
      } catch (e) {
        console.error('Arcla: a saved GitHub folder was unreadable', e);
      }
    }
    this.ready_ = true;
    this.changed_();
    // Each folder refreshes on its own interval; a minute's tick is enough
    // to keep to it.
    setInterval(() => this.tick_(), 60 * 1000);
    setTimeout(() => this.tick_(), 3000);
  }

  private tick_() {
    for (const key of this.keys()) {
      this.refreshIfDue(key);
      // Heard from the first tick on, with the rows already known; and the
      // channels read again when they are old.
      this.listen_(key);
    }
  }

  // This window's folders.
  keys(): string[] {
    return Object.values(this.marks_.folders).filter(key => this.state[key]);
  }

  private save_(key: string) {
    if (this.private_) {
      return;
    }
    const st = this.state[key];
    this.top_.handler.githubSave(key, st ? JSON.stringify(st) : '');
  }

  private fresh_(kind: string): GhState {
    return {
      kind: kind === 'issues' ? 'issues' : 'pulls',
      options: {assigned: true, review: true, created: true, drafts: true},
      hiddenRepos: [],
      repos: [],
      interval: 30,
      lastRefresh: 0,
      lastAttempt: 0,
      items: [],
      dismissed: {},
    };
  }

  private onFolderMade_(key: string, kind: string) {
    this.state[key] = this.fresh_(kind);
    this.save_(key);
    this.changed_();
    this.refresh(key);
  }

  private onMarks_(given: GithubMarks) {
    const marks: GithubMarks = {
      folders: plain(given.folders),
      rows: plain(given.rows),
      outside: given.outside,
    };
    this.marks_ = marks;
    for (const handle of [...this.known_.keys()]) {
      if (!marks.rows[handle]) {
        this.known_.delete(handle);
      }
    }
    for (const handle of [...this.gone_.keys()]) {
      if (!marks.rows[handle]?.gone) {
        this.gone_.delete(handle);
      }
    }
    for (const [handle, row] of Object.entries(marks.rows)) {
      // Merged or closed while it is on screen: which of the two shows in
      // its icon.
      if (row.gone && !this.gone_.has(handle)) {
        this.gone_.set(handle, '');
        this.whyGone_(handle, row.key, row.id);
      }
    }
    this.changed_();
  }

  // ---- What the sidebar draws ----

  // The folder whose holder this is: its key and kind; null for an ordinary
  // folder.
  folder(holder: string):
      {key: string, kind: string, signedOut: boolean, sso: string[]}|null {
    const key = this.marks_.folders[holder];
    if (!key) {
      return null;
    }
    const st = this.state[key];
    return {
      key,
      kind: st?.kind ?? 'pulls',
      signedOut: !!st?.signedOut,
      sso: st?.signedOut || !Array.isArray(st?.sso) ?
          [] :
          st.sso.filter(o => typeof o === 'string' && LOGIN.test(o))
              .slice(0, SSO_MAX),
    };
  }

  // A row of a folder, by its tab: its pull request as last seen.
  row(handle: string): GhRow|null {
    const row = this.marks_.rows[handle];
    if (!row) {
      return null;
    }
    // (A row on its way out keeps what was last known of it.)
    const found = this.state[row.key]?.items?.find(i => i.id === row.id);
    if (found) {
      this.known_.set(handle, found);
    }
    const item = found ?? (row.gone ? this.known_.get(handle) : null) ?? null;
    return {
      key: row.key,
      id: row.id,
      state: (row.gone && this.gone_.get(handle)) || item?.state || 'open',
      changed: !!item?.changed && !row.gone,
      gone: row.gone,
      tip: item ?
          `${item.title}\n${item.id}${item.author ? ' · ' + item.author : ''}` :
          '',
      item,
    };
  }

  // A row keeps its pull request's title once its page is loaded (the page's
  // own title repeats the repository, the number and "GitHub"): on the pull
  // request's page or one under it (/files, ?w=1, #…), not /pull/401 for
  // /pull/40.
  title(handle: string, url: string): string|null {
    const item = this.row(handle)?.item;
    if (!item) {
      return null;
    }
    const onIt = !url || url === 'about:blank' ||
        (url.startsWith(item.url) &&
         /^($|[/?#])/.test(url.slice(item.url.length)));
    return onIt && item.title ? item.title : null;
  }

  // The window's tabs as the sidebar has them now: which is on screen, and
  // their addresses.
  tabs(tabs: Array<{handle: string, url: string, active: boolean}>) {
    if (!this.ready_) {
      return;
    }
    const active = tabs.find(tab => tab.active)?.handle ?? null;
    if (active !== this.active_) {
      const before = this.active_;
      this.active_ = active;
      this.selected_(before, active);
    }
    // Signing in on the site fills a signed-out folder; a tab that opens an
    // organization's single sign-on, or comes back to the site from it,
    // fills a folder waiting for that.
    let news = false;
    let ssoNews = false;
    const now = new Set<string>();
    const open = new Set<string>();
    for (const tab of tabs) {
      open.add(tab.handle);
      let url: URL|null = null;
      try {
        url = new URL(tab.url);
      } catch (e) {
      }
      if (url?.origin !== this.base) {
        continue;
      }
      const entry = tab.handle + ' ' + tab.url;
      now.add(entry);
      const fresh = !this.urls_.has(entry);
      news ||= fresh;
      if (/^\/orgs\/[^/]+\/(sso|saml)(\/|$)/.test(url.pathname)) {
        ssoNews ||= fresh && !this.ssoTabs_.has(tab.handle);
        this.ssoTabs_.add(tab.handle);
      } else if (this.ssoTabs_.delete(tab.handle)) {
        ssoNews = true;
      }
    }
    for (const handle of [...this.ssoTabs_]) {
      if (!open.has(handle)) {
        this.ssoTabs_.delete(handle);
      }
    }
    this.urls_.clear();
    for (const entry of now) {
      this.urls_.add(entry);
    }
    // (Kept until the refresh runs: a later change of tabs that puts the
    // timer off does not drop it.)
    this.ssoPending_ ||= ssoNews;
    const waiting = (key: string) => !!this.state[key]?.signedOut ||
        (this.ssoPending_ && !!this.state[key]?.sso?.length);
    if (news && this.keys().some(waiting)) {
      clearTimeout(this.signInTimer_);
      this.signInTimer_ = setTimeout(() => {
        for (const key of this.keys()) {
          if (waiting(key)) {
            this.refresh(key);
          }
        }
        this.ssoPending_ = false;
      }, 1500);
    }
  }

  private selected_(before: string|null, now: string|null) {
    // Opening a row clears its dot.
    const row = now ? this.marks_.rows[now] : null;
    if (row) {
      const item = this.state[row.key]?.items?.find(i => i.id === row.id);
      if (item?.changed) {
        item.changed = false;
        item.seen = item.mark;
        this.save_(row.key);
        this.changed_();
      }
    }
    // Leaving a pull request's row asks again: you may have merged, closed
    // or changed it on its page, which does not move the page (as Arc
    // does). Not more than once every 10 seconds. After a failed try the
    // longer waits of refreshIfDue hold.
    const left = before ? this.marks_.rows[before] : null;
    const st = left ? this.state[left.key] : null;
    if (left && st && !st.failures &&
        Date.now() - (st.lastAttempt || 0) > 10 * 1000) {
      this.refresh(left.key);
    }
  }

  // How many of the folder's rows changed since they were last opened.
  count(key: string): number {
    const st = this.state[key];
    if (!st) {
      return 0;
    }
    let n = 0;
    for (const row of Object.values(this.marks_.rows)) {
      if (row.key === key && !row.gone &&
          st.items?.find(i => i.id === row.id)?.changed) {
        n++;
      }
    }
    return n;
  }

  // GitHub's sign-in page, or with `org` that organization's single
  // sign-on.
  signIn(key: string, org = '') {
    this.top_.handler.githubSignIn(key, org);
  }

  // ---- Asking GitHub ----

  // ---- Live updates ----

  // Reads the channels of the folder's rows whose channels are missing or
  // old (each row's own page, one after another) and has the browser hear
  // them on GitHub's live socket. A signed-out or private folder hears
  // nothing.
  private async listen_(key: string, force = false) {
    const st = this.state[key];
    if (!st || this.liveBusy_.has(key)) {
      return;
    }
    if (st.signedOut || this.private_) {
      if (this.live_.delete(key)) {
        this.top_.handler.githubListen(key, '', []);
      }
      return;
    }
    let live = this.live_.get(key);
    if (!live) {
      live = {socket: '', notify: '', items: new Map()};
      this.live_.set(key, live);
    }
    const items = (st.items || []).slice(0, LIVE_MAX);
    const ids = new Set(items.map(i => i.id));
    let changed = false;
    const now = Date.now();
    for (const [id, v] of [...live.items]) {
      if (ids.has(id)) {
        v.gone = 0;
        continue;
      }
      v.gone ||= now;
      if (now - v.gone > LIVE_GONE) {
        live.items.delete(id);
        changed = true;
      }
    }
    const gone = [...live.items].filter(([, v]) => v.gone)
                     .sort(([, a], [, b]) => b.gone - a.gone);
    for (const [id] of gone.slice(LIVE_GONE_MAX)) {
      live.items.delete(id);
      changed = true;
    }
    const stale = items.filter(i => {
      const had = live.items.get(i.id);
      return !had || now - had.at > LIVE_FRESH;
    }).map(i => ({id: i.id, url: i.url}));
    for (const [id, v] of live.items) {
      if (v.gone && now - v.at > LIVE_FRESH) {
        stale.push({id, url: v.url});
      }
    }
    // (After a refresh the browser is told again even with nothing new: the
    // folder may be in a space with other logins now.)
    if (!stale.length && !changed && !force) {
      return;
    }
    this.liveBusy_.add(key);
    try {
      for (const it of stale) {
        // A row that left is read again or no longer heard: a page that
        // cannot be read any more (its repository gone) is not tried again.
        const was = live.items.get(it.id);
        if (was?.gone) {
          live.items.delete(it.id);
        }
        let url: URL;
        try {
          url = new URL(it.url, this.base);
        } catch (e) {
          continue;
        }
        if (url.origin !== new URL(this.base).origin) {
          continue;
        }
        let r: Answer;
        try {
          r = await this.fetch_(key, url.href, 'text/html');
        } catch (e) {
          continue;
        }
        if (this.state[key] !== st) {
          return;
        }
        if (r.status !== 200 || this.fromElsewhere_(r)) {
          continue;
        }
        const read = readLive(r.text);
        live.socket = read.socket || live.socket;
        live.notify = read.notify || live.notify;
        live.items.set(it.id, {
          channels: read.channels,
          names: read.names,
          at: Date.now(),
          url: it.url,
          gone: was?.gone || 0,
        });
      }
    } finally {
      this.liveBusy_.delete(key);
    }
    const channels = new Set<string>();
    if (live.notify) {
      channels.add(live.notify);
    }
    for (const v of live.items.values()) {
      v.channels.forEach(c => channels.add(c));
    }
    this.top_.handler.githubListen(key, live.socket, [...channels]);
  }

  // GitHub pushed news on a channel: the folders that hear it ask for their
  // list again, at once. The socket opening again asks too, for what changed
  // while it was closed.
  private onPushed_(channel: string, open: boolean) {
    if (!channel) {
      const was = this.liveOpen;
      this.liveOpen = open;
      this.changed_();
      // Opened again after a drop: what changed meanwhile was not heard. (The
      // first opening follows a refresh.)
      if (open && !was && this.liveOpened_) {
        for (const key of this.live_.keys()) {
          this.push_(key);
        }
      }
      this.liveOpened_ ||= open;
      // Dropped: the socket's address may have run out. One row's page is
      // read again for a fresh one (and fresh channels) before it reconnects.
      if (!open && was) {
        for (const [key, live] of this.live_) {
          const first = live.items.values().next().value;
          if (first) {
            first.at = 0;
          }
          this.listen_(key);
        }
      }
      return;
    }
    this.pushes++;
    const notification = /^notification-changed:\d+$/.test(channel);
    for (const [key, live] of this.live_) {
      const hears = notification ?
          !!live.notify && channelName(live.notify) === channel :
          [...live.items.values()].some(v => v.names.includes(channel));
      if (hears) {
        this.push_(key);
      }
    }
  }

  private push_(key: string) {
    if (this.pushTimers_.has(key)) {
      return;
    }
    const wait = Math.max(
        PUSH_WAIT, (this.lastPush_.get(key) || 0) + PUSH_GAP - Date.now());
    this.pushTimers_.set(key, setTimeout(() => {
      this.pushTimers_.delete(key);
      this.lastPush_.set(key, Date.now());
      this.refresh(key, true);
      (this.pushAgain_.get(key) || []).forEach(t => clearTimeout(t));
      this.pushAgain_.set(key, PUSH_AGAIN.map(after => setTimeout(() => {
        this.lastPush_.set(key, Date.now());
        this.refresh(key, true);
      }, after)));
    }, wait));
  }

  refreshIfDue(key: string) {
    const st = this.state[key];
    if (!st || this.busy_.has(key)) {
      return;
    }
    const due = (st.interval || 30) * 60 * 1000;
    // After a failed try, the next waits 1, 2, 4 … minutes, never longer
    // than the interval.
    const retry = st.failures ?
        Math.min(due, 60 * 1000 * 2 ** Math.min(st.failures - 1, 10)) :
        0;
    if (Date.now() - (st.lastRefresh || 0) >= due &&
        Date.now() - (st.lastAttempt || 0) >=
            Math.max(55 * 1000, retry - 5000)) {
      this.refresh(key);
    }
  }

  private async fetch_(key: string, url: string, accept = ACCEPT):
      Promise<Answer> {
    const {answer} = await this.top_.handler.githubFetch(key, url, accept);
    if (!answer.ok) {
      throw new Error('GitHub request failed');
    }
    return {
      status: answer.status,
      type: answer.type,
      final: answer.finalUrl,
      text: answer.text,
      url,
    };
  }

  // The search for a folder: open, not archived, newest change first, with
  // its options.
  query(st: GhState, which?: string): string {
    const q = [
      st.kind === 'issues' ? 'is:issue' : 'is:pr',
      'is:open',
      'archived:false',
      'sort:updated-desc',
    ];
    if (st.kind !== 'issues') {
      // As Arc's: only pull requests updated in the last 14 days (Arc asks
      // for `is:pr is:open updated:>=` today less 14 days), so pull requests
      // left open and untouched for long do not fill the folder.
      const since = new Date(Date.now() - PULLS_DAYS * 24 * 60 * 60 * 1000);
      q.push('updated:>=' + since.toISOString().slice(0, 10));
      if (!st.options.drafts) {
        q.push('draft:false');
      }
    }
    for (const repo of st.hiddenRepos || []) {
      q.push('-repo:' + repo);
    }
    if (st.kind === 'issues') {
      q.push('assignee:@me');
      return q.join(' ');
    }
    const parts = this.which_(st);
    return q.join(' ') + ' ' +
        (which ? which :
                 parts.length > 1 ? '(' + parts.join(' OR ') + ')' : parts[0]);
  }

  private which_(st: GhState): string[] {
    const o = st.options;
    const parts: string[] = [];
    if (o.created) {
      parts.push('author:@me');
    }
    if (o.assigned) {
      parts.push('assignee:@me');
    }
    if (o.review) {
      parts.push('user-review-requested:@me');
    }
    return parts;
  }

  // What github.com answered, as rows.
  parse(text: string, kind: string, url: string):
      {json: boolean, items: GhItem[], sso: string[]} {
    const base = new URL(url);
    const item =
        (repo: unknown, number: unknown, title: unknown, author: unknown,
         href: unknown, updated: unknown, state = 'open'): GhItem|null => {
          let link;
          try {
            link = new URL(String(href), base);
          } catch (e) {
            return null;
          }
          // Only pages of the site itself become tabs.
          if (link.origin !== base.origin || !repo || !number ||
              !Number.isFinite(Number(number))) {
            return null;
          }
          return {
            id: `${repo}#${number}`,
            repo: String(repo),
            number: Number(number),
            title: String(title || '').trim() || `${repo}#${number}`,
            author: String(author || '').trim(),
            url: link.href,
            updated: updated ? String(updated) : '',
            state: (['open', 'draft', 'merged', 'closed'].includes(state) ?
                        state :
                        'open') as GhPrState,
          };
        };
    // A pull request's state as GitHub shows it (open, draft, merged,
    // closed), from whichever of the usual fields the answer has.
    const jsonState = (pr: Loose) => {
      const st = String(pr.state || pr.status || '').toLowerCase();
      if (pr.isMerged || pr.merged || st === 'merged') {
        return 'merged';
      }
      if (st === 'closed') {
        return 'closed';
      }
      return pr.isDraft || pr.draft || st === 'draft' ? 'draft' : 'open';
    };
    // In the HTML list the state is the row's octicon (or its label).
    const htmlState = (row: Element) => {
      const icon = row.querySelector(
          'svg[class*=\'octicon-git-\'], [aria-label$=\'ull request\' i], ' +
          '[aria-label$=\'ull Request\' i]');
      const c = ((icon?.getAttribute('class') || '') + ' ' +
                 (icon?.getAttribute('aria-label') || ''))
                    .toLowerCase();
      return /merge/.test(c) ? 'merged' :
          /closed/.test(c) ? 'closed' :
          /draft/.test(c) ? 'draft' :
                            'open';
    };
    let json: Loose = null;
    try {
      json = JSON.parse(text);
    } catch (e) {
    }
    if (json) {
      const results = json?.payload?.pullsDashboardSurfaceContentRoute?.results;
      if (!Array.isArray(results)) {
        throw new Error('GitHub answered JSON of an unknown shape');
      }
      const read: GhItem[] = [];
      for (const pr of results) {
        const one = pr && typeof pr === 'object' ?
            item(
                pr.repoNameWithOwner, pr.number, pr.title,
                pr.author?.displayLogin, pr.permalink,
                pr.updatedAt || pr.updated_at || pr.lastUpdatedAt || '',
                jsonState(pr)) :
            null;
        if (one) {
          read.push(one);
        }
      }
      if (results.length && !read.length) {
        throw new Error('GitHub answered JSON whose rows could not be read');
      }
      return {json: true, items: read, sso: ssoOrgs(text, json)};
    }
    const doc = new DOMParser().parseFromString(
        html.createHTML(text), 'text/html');
    const items: Array<GhItem|null> = [];
    if (kind === 'issues') {
      for (const a of doc.querySelectorAll(
               'a[data-testid="issue-listitem-title-link"]')) {
        const m = new URL(a.getAttribute('href') || '', base)
                      .pathname.match(
                          /^\/([^/]+\/[^/]+)\/(?:issues|pull)\/(\d+)/);
        if (!m) {
          continue;
        }
        const li = a.closest('li');
        const author = li?.querySelector('[data-testid="author-filter-link"]')
                           ?.lastChild?.textContent;
        const updated =
            li?.querySelector('relative-time[datetime], time[datetime]')
                ?.getAttribute('datetime');
        items.push(item(
            m[1], m[2], a.textContent, author, a.getAttribute('href'),
            updated));
      }
    } else {
      for (const row of doc.querySelectorAll('div[id^=issue_]')) {
        const a = row.querySelector('a[id^=issue_]');
        if (!a) {
          continue;
        }
        const m = new URL(a.getAttribute('href') || '', base)
                      .pathname.match(/^\/([^/]+\/[^/]+)\/pull\/(\d+)/);
        const repo = a.previousElementSibling?.textContent?.trim() || m?.[1];
        const number = m?.[2] ||
            row.querySelector('.opened-by')?.textContent?.match(/#(\d+)/)?.[1];
        const author = row.querySelector('.opened-by a')?.textContent;
        const updated =
            row.querySelector('relative-time[datetime], time[datetime]')
                ?.getAttribute('datetime');
        items.push(item(
            repo, number, a.textContent, author, a.getAttribute('href'),
            updated, htmlState(row)));
      }
    }
    const read: GhItem[] = [];
    for (const one of items) {
      if (one) {
        read.push(one);
      }
    }
    // A page with no rows is an empty list only when it says so (GitHub's
    // "blankslate"). Any other is a page this does not know (a notice, a
    // single sign-on step, a new design): taken as an empty list it would
    // close every row.
    if (!read.length &&
        (items.length || !doc.querySelector('[class*="blankslate" i]'))) {
      throw new Error('GitHub answered a page that could not be read as a list');
    }
    return {json: false, items: read, sso: ssoOrgs(text, null)};
  }

  // Sent on to another site (a company's sign-on page): what came back is
  // not GitHub's answer.
  private fromElsewhere_(r: Answer): boolean {
    try {
      return new URL(r.final).origin !== new URL(this.base).origin;
    } catch (e) {
      return true;
    }
  }

  private async load_(key: string, st: GhState): Promise<Loaded> {
    if (st.kind !== 'issues' && !this.which_(st).length) {
      return {status: 'ok', items: [], sso: []};
    }
    const ask = async (query: string) => {
      const url = new URL(
          st.kind === 'issues' ? '/issues/assigned' : '/pulls', this.base);
      url.searchParams.set('q', query);
      const r = await this.fetch_(key, url.href);
      if (this.fromElsewhere_(r)) {
        throw new Error('GitHub sent the request on to another site');
      }
      // Sent to the sign-in page (an ended session) is not signed in either,
      // not an empty list.
      let path = '';
      try {
        path = new URL(r.final).pathname;
      } catch (e) {
      }
      if (r.status === 200 && /^\/(login|session|sessions)(\/|$)/.test(path)) {
        return {...r, status: 404};
      }
      return r;
    };
    let r = await ask(this.query(st));
    // The shape of the answer (never its content), so an empty folder can be
    // told from an unread page.
    try {
      let json: Loose = null;
      try {
        json = JSON.parse(r.text);
      } catch (e) {
      }
      const route = json?.payload?.pullsDashboardSurfaceContentRoute;
      const results = route?.results;
      st.lastAnswer = {
        status: r.status,
        type: (r.type || '').slice(0, 60),
        path: new URL(r.final).pathname,
        length: r.text.length,
        keys: json ? Object.keys(json).slice(0, 20) : null,
        payload: json?.payload ? Object.keys(json.payload).slice(0, 20) : null,
        route: route && typeof route === 'object' ?
            Object.keys(route).slice(0, 30) :
            null,
        sso: ssoOrgs(r.text, json).length,
        results: Array.isArray(results) ? results.length : null,
        htmlRows: json ? null : (r.text.match(/id="issue_\d+"/g) || []).length,
        embedded: json ? null :
            (r.text.match(/data-target="react-app\.embeddedData"/g) || [])
                .length,
      };
    } catch (e) {
    }
    if (r.status === 404) {
      return {status: 'signin'};
    }
    if (r.status !== 200) {
      return {status: 'failed', why: 'HTTP ' + r.status};
    }
    const parsed = this.parse(r.text, st.kind, r.url);
    if (parsed.json || st.kind === 'issues') {
      return {status: 'ok', items: parsed.items, sso: parsed.sso};
    }
    // The older HTML list does not take OR: one search for each kind of
    // pull request.
    const which = this.which_(st);
    if (which.length < 2) {
      return {status: 'ok', items: parsed.items, sso: parsed.sso};
    }
    const all = new Map<string, GhItem>();
    const sso = new Set<string>(parsed.sso);
    for (const w of which) {
      r = await ask(this.query(st, w));
      if (r.status === 404) {
        return {status: 'signin'};
      }
      if (r.status !== 200) {
        return {status: 'failed', why: 'HTTP ' + r.status};
      }
      const one = this.parse(r.text, st.kind, r.url);
      for (const it of one.items) {
        if (!all.has(it.id)) {
          all.set(it.id, it);
        }
      }
      one.sso.forEach(org => sso.add(org));
    }
    // Newest first across the searches, when the list says when; otherwise
    // in the order found.
    const items = [...all.values()];
    if (items.every(i => i.updated)) {
      items.sort(
          (a, b) => (a.updated < b.updated ? 1 : a.updated > b.updated ? -1 : 0));
    }
    return {status: 'ok', items, sso: [...sso].slice(0, SSO_MAX)};
  }

  // With `changed` (the folder's options are not those a refresh under way
  // asked with) that refresh's answer is dropped and GitHub is asked again.
  async refresh(key: string, changed = false) {
    const st = this.state[key];
    if (!st || this.busy_.has(key)) {
      if (st && changed) {
        this.again_.add(key);
      }
      return;
    }
    this.busy_.add(key);
    this.again_.delete(key);
    st.lastAttempt = Date.now();
    let result: Loaded;
    try {
      result = await this.load_(key, st);
    } catch (e) {
      console.error('Arcla: could not refresh a GitHub folder', e);
      result = {status: 'failed', why: String((e as Error).message || e)};
    } finally {
      this.busy_.delete(key);
    }
    if (this.state[key] !== st) {
      return;
    }
    if (this.again_.has(key)) {
      this.refresh(key);
      return;
    }
    if (result.status === 'failed') {
      // The rows stay as they were.
      st.lastError = result.why;
      st.failures = (st.failures || 0) + 1;
      this.save_(key);
      this.done_(key, result.status, result.why);
      return;
    }
    st.lastError = '';
    st.failures = 0;
    st.lastRefresh = Date.now();
    st.signedOut = result.status === 'signin';
    st.sso = result.status === 'ok' ? result.sso : [];
    if (result.status === 'ok') {
      this.fill_(key, st, result.items);
      this.listen_(key, true);
    } else {
      // What was seen of each row is kept for when you are signed in again.
      this.rows_(key, st, true);
    }
    this.save_(key);
    this.done_(key, result.status);
  }

  private done_(key: string, status: string, why?: string) {
    this.refreshes++;
    this.last = {key, status, why};
    this.changed_();
  }

  // What a row was when last looked at, to tell whether it changed: its time
  // of last change when GitHub gives one, otherwise its place in the list
  // (newest change first: a row that moved up past one it was below has
  // changed since).
  private fill_(key: string, st: GhState, items: GhItem[]) {
    const before = new Map((st.items || []).map(i => [i.id, i]));
    const firstFill = !st.filled;
    const oldOrder = (st.items || []).map(i => i.id);
    const outside = new Set(this.marks_.outside);
    const next: GhItem[] = [];
    const dismissed = (st.dismissed ||= {});
    items.forEach((it, index) => {
      const old = before.get(it.id);
      let mark = it.updated;
      let changed = false;
      if (!old) {
        // New since the folder last looked (not on its first fill).
        changed = !firstFill;
        mark = it.updated || 'n' + Date.now();
      } else if (it.updated) {
        // Times of change compare with times of change only: a row last
        // seen through an answer without them (its mark is a place in the
        // list) takes this time as seen.
        const timed = (v: unknown) =>
            typeof v === 'string' && /^\d{4}-/.test(v);
        changed = !!old.changed || (timed(old.seen) && old.seen !== it.updated);
        mark = it.updated;
      } else {
        // Moved up past a row that it was below: changed since.
        const was = oldOrder.indexOf(it.id);
        const passed = items.slice(index + 1).some(
            o => oldOrder.indexOf(o.id) >= 0 && oldOrder.indexOf(o.id) < was);
        changed = !!old.changed || passed;
        mark = passed ? 'r' + Date.now() : (old.mark ?? '');
      }
      const seen = old ? old.seen : firstFill ? mark : null;
      if (outside.has(it.id)) {
        return;  // taken out of the folder: an ordinary tab now
      }
      // Closed by hand: kept out of the folder (but remembered) until it
      // changes again.
      let away = false;
      if (dismissed[it.id] != null) {
        if (dismissed[it.id] === mark) {
          away = true;
        } else {
          delete dismissed[it.id];
          changed = true;
        }
      }
      next.push({
        ...it,
        mark,
        seen: changed ? seen : mark,
        changed,
        dismissed: away,
      });
    });
    // Rows that are not in the answer any more (merged, closed) are gone
    // too, from the list of those closed by hand.
    for (const id of Object.keys(dismissed)) {
      if (!items.some(i => i.id === id)) {
        delete dismissed[id];
      }
    }
    st.items = next;
    st.filled = true;
    const repos = new Set([...(st.repos || []), ...items.map(i => i.repo)]);
    st.repos = [...repos].sort((a, b) => a.localeCompare(b));
    this.rows_(key, st, false);
  }

  // The folder's tabs are made to match, newest first. Not signed in, it has
  // none (the sidebar draws its one row).
  private rows_(key: string, st: GhState, signin: boolean) {
    const want = signin ? [] : st.items.filter(i => !i.dismissed);
    this.top_.handler.githubSetRows(
        key, want.map(i => ({id: i.id, url: i.url, title: i.title})));
  }

  // A pull request on screen left the list: ask GitHub (one search of that
  // repository's merged pull requests) whether it was merged; otherwise it
  // was closed (or its repository unticked: then it keeps its icon).
  private async whyGone_(handle: string, key: string, id: string) {
    const st = this.state[key];
    const repo = id.split('#')[0];
    if (!st || !repo || st.kind === 'issues' ||
        (st.hiddenRepos || []).includes(repo)) {
      return;
    }
    try {
      const url = new URL('/pulls', this.base);
      url.searchParams.set(
          'q', `is:pr is:merged archived:false sort:updated-desc repo:${repo}`);
      const r = await this.fetch_(key, url.href);
      if (r.status !== 200 || this.fromElsewhere_(r) ||
          !this.gone_.has(handle)) {
        return;
      }
      const merged =
          this.parse(r.text, 'pulls', url.href).items.some(i => i.id === id);
      this.gone_.set(handle, merged ? 'merged' : 'closed');
      this.changed_();
    } catch (e) {
      console.error(
          'Arcla: could not tell whether a pull request was merged', e);
    }
  }

  // A row closed by hand stays away until its pull request changes again.
  private onRowClosed_(key: string, id: string) {
    const st = this.state[key];
    if (!st) {
      return;
    }
    const item = st.items?.find(i => i.id === id);
    (st.dismissed ||= {})[id] = item?.mark ?? '';
    if (item) {
      item.dismissed = true;
    }
    this.save_(key);
    this.changed_();
  }

  // ---- The folder's right-click menu ----

  showMenu(key: string, x: number, y: number) {
    const st = this.state[key];
    if (!st) {
      return;
    }
    const ago = (ms: number) => {
      const min = Math.floor(ms / 60000);
      return min < 1 ? 'just now' :
          min === 1 ? '1 min ago' :
          min < 60 ? `${min} min ago` :
                     `${Math.floor(min / 60)} h ago`;
    };
    const hidden = new Set(st.hiddenRepos || []);
    const menu: GithubMenu = {
      pulls: st.kind !== 'issues',
      assigned: st.options.assigned,
      review: st.options.review,
      created: st.options.created,
      drafts: st.options.drafts,
      // Every repository seen in the folder; unticked ones are left out of
      // the search.
      repos: [...new Set([...(st.repos || []), ...hidden])].sort(
          (a, b) => a.localeCompare(b)),
      hidden: [...hidden],
      interval: st.interval || 30,
      last: st.lastError ?
          'Could not refresh' +
              (st.lastRefresh ?
                   ' · last refreshed ' + ago(Date.now() - st.lastRefresh) :
                   '') :
          (this.liveOpen && this.live_.has(key) ? 'Live · ' : '') +
              (st.lastRefresh ?
                   `Last refreshed ${ago(Date.now() - st.lastRefresh)}` :
                   'Not refreshed yet'),
    };
    this.menuOpen = key;
    this.changed_();
    this.top_.handler.showGithubMenu(key, x, y, menu);
  }

  private onMenu_(key: string, what: string, arg: string) {
    if (what === 'closed') {
      if (this.menuOpen === key) {
        this.menuOpen = '';
        this.changed_();
      }
      return;
    }
    if (what === 'deleted') {
      delete this.state[key];
      this.changed_();
      return;
    }
    const st = this.state[key];
    if (!st) {
      return;
    }
    if (what === 'refresh') {
      this.refresh(key);
      return;
    }
    if (what === 'assigned' || what === 'review' || what === 'created' ||
        what === 'drafts') {
      st.options[what] = !st.options[what];
    } else if (what === 'repo') {
      const hidden = new Set(st.hiddenRepos || []);
      if (!hidden.delete(arg)) {
        hidden.add(arg);
      }
      st.hiddenRepos = [...hidden];
    } else if (what === 'every' && INTERVALS.includes(Number(arg))) {
      st.interval = Number(arg);
      this.save_(key);
      return;
    } else {
      return;
    }
    this.save_(key);
    this.refresh(key, true);
  }
}
