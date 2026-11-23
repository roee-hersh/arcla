'use strict';

const api = window.arcla;
const isMac = api.platform === 'darwin';
const MOD = isMac ? '⌘' : 'Ctrl+';
const $ = (sel) => document.querySelector(sel);
const uid = () => Math.random().toString(36).slice(2, 10);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ---------- Icons ---------- */

const svg = (body, size = 16) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`;
const ICONS = {
  sidebar: svg('<rect x="1.75" y="2.75" width="12.5" height="10.5" rx="2.5"/><path d="M6 2.75v10.5"/>'),
  back: svg('<path d="M13 8H3.5M7.5 3.5 3 8l4.5 4.5"/>'),
  forward: svg('<path d="M3 8h9.5M8.5 3.5 13 8l-4.5 4.5"/>'),
  reload: svg('<path d="M13 8a5 5 0 1 1-1.6-3.7M13 2.5v2.6h-2.6"/>'),
  close: svg('<path d="m4 4 8 8M12 4l-8 8"/>'),
  minus: svg('<path d="M4 8h8"/>'),
  plus: svg('<path d="M8 3v10M3 8h10"/>'),
  link: svg('<path d="M6.8 9.2a2.6 2.6 0 0 0 3.7 0l2-2a2.6 2.6 0 0 0-3.7-3.7l-.6.6M9.2 6.8a2.6 2.6 0 0 0-3.7 0l-2 2a2.6 2.6 0 0 0 3.7 3.7l.6-.6"/>', 14),
  more: svg('<circle cx="3.5" cy="8" r=".9" fill="currentColor"/><circle cx="8" cy="8" r=".9" fill="currentColor"/><circle cx="12.5" cy="8" r=".9" fill="currentColor"/>', 14),
  up: svg('<path d="M8 13V3.5M3.5 7.5 8 3l4.5 4.5"/>', 14),
  down: svg('<path d="M8 3v9.5M3.5 8.5 8 13l4.5-4.5"/>', 14),
  search: svg('<circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3 3"/>'),
  globe: svg('<circle cx="8" cy="8" r="6"/><path d="M2 8h12M8 2c2 2.2 2 9.8 0 12M8 2c-2 2.2-2 9.8 0 12"/>'),
  bolt: svg('<path d="M9 1.5 3.5 9H8l-1 5.5L12.5 7H8l1-5.5Z"/>'),
  sound: svg('<path d="M2.5 6.2v3.6h2.3L8 12.5v-9L4.8 6.2H2.5ZM10.5 6a3 3 0 0 1 0 4M12.3 4.2a5.5 5.5 0 0 1 0 7.6"/>', 14),
  muted: svg('<path d="M2.5 6.2v3.6h2.3L8 12.5v-9L4.8 6.2H2.5ZM10.8 6.3l3 3.4M13.8 6.3l-3 3.4"/>', 14),
  enter: svg('<path d="M13 3.5v4a2 2 0 0 1-2 2H3.5M6 7 3.5 9.5 6 12"/>'),
};
document.querySelectorAll('[data-icon]').forEach((el) => { el.innerHTML = ICONS[el.dataset.icon]; });

/* ---------- State ---------- */

const THEMES = [
  { id: 'lavender', h: 258, s: 72 },
  { id: 'rose', h: 336, s: 78 },
  { id: 'peach', h: 16, s: 88 },
  { id: 'sand', h: 42, s: 72 },
  { id: 'mint', h: 152, s: 46 },
  { id: 'sky', h: 204, s: 78 },
  { id: 'ocean', h: 228, s: 74 },
  { id: 'graphite', h: 230, s: 7 },
];

function newSpace(name, color) {
  return { id: uid(), name, icon: '', theme: { color, mode: 'auto' }, pinned: [], tabs: [], activeTabId: null };
}

function defaultState() {
  const space = newSpace('Personal', 'lavender');
  return {
    version: 1, spaces: [space], activeSpaceId: space.id, favorites: [], tabs: {},
    sidebarWidth: 240, sidebarCollapsed: false, history: [],
  };
}

const WEB_URL = /^https?:\/\//i;

/** Favicon URLs come from pages and are loaded by the browser UI itself: web and small data: images only. */
function safeFavicon(url) {
  if (typeof url !== 'string') return null;
  if (WEB_URL.test(url)) return url;
  if (/^data:image\//i.test(url) && url.length <= 65536) return url;
  return null;
}

function loadState() {
  try {
    const s = api.loadState();
    const isObj = (x) => !!x && typeof x === 'object' && !Array.isArray(x);
    if (!isObj(s) || !Array.isArray(s.spaces) || !isObj(s.tabs)) return defaultState();
    const d = defaultState();
    for (const [id, t] of Object.entries(s.tabs)) {
      if (!isObj(t) || typeof t.url !== 'string') { delete s.tabs[id]; continue; }
      t.id = id;
      t.title = typeof t.title === 'string' ? t.title : '';
      t.favicon = safeFavicon(t.favicon);
    }
    // Drop dangling ids so a hand-edited or half-written file can't break rendering.
    const ids = (list) => (Array.isArray(list) ? list.filter((id) => typeof id === 'string' && s.tabs[id]) : []);
    s.spaces = s.spaces.filter((sp) => isObj(sp) && typeof sp.id === 'string');
    if (!s.spaces.length) return d;
    s.favorites = ids(s.favorites);
    for (const sp of s.spaces) {
      sp.name = typeof sp.name === 'string' && sp.name ? sp.name : 'Space';
      sp.icon = typeof sp.icon === 'string' ? sp.icon : '';
      sp.pinned = ids(sp.pinned);
      sp.tabs = ids(sp.tabs);
      sp.theme = isObj(sp.theme) ? sp.theme : { color: 'lavender', mode: 'auto' };
    }
    s.history = Array.isArray(s.history) ? s.history.filter((h) => isObj(h) && typeof h.url === 'string') : [];
    s.sidebarWidth = Number(s.sidebarWidth) || d.sidebarWidth;
    if (!s.spaces.some((sp) => sp.id === s.activeSpaceId)) s.activeSpaceId = s.spaces[0].id;
    return s;
  } catch (err) {
    console.warn('Saved state is unreadable; starting fresh.', err);
    return defaultState();
  }
}

const state = loadState();
const rt = {};               // per-tab runtime info: loading, audible, muted, back, fwd, error, ready, zoom
const views = new Map();     // tabId -> <webview>
const closedTabs = [];       // for Reopen Closed Tab
let fsTab = null;            // tab currently in page-initiated fullscreen
const R = (id) => (rt[id] ||= {});

let saveTimer = null;
function save() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => api.saveState(state), 400);
}
window.addEventListener('beforeunload', () => { clearTimeout(saveTimer); api.saveStateSync(state); });

const activeSpace = () => state.spaces.find((s) => s.id === state.activeSpaceId);
const activeTab = () => state.tabs[activeSpace().activeTabId] || null;
const activeView = () => { const t = activeTab(); return t ? views.get(t.id) : null; };
const visibleOrder = (sp = activeSpace()) => [...state.favorites, ...sp.pinned, ...sp.tabs];

function locate(id) {
  let index = state.favorites.indexOf(id);
  if (index >= 0) return { zone: 'favorites', list: state.favorites, index, space: null };
  for (const space of state.spaces) {
    index = space.pinned.indexOf(id);
    if (index >= 0) return { zone: 'pinned', list: space.pinned, index, space };
    index = space.tabs.indexOf(id);
    if (index >= 0) return { zone: 'tabs', list: space.tabs, index, space };
  }
  return null;
}

/** Every space's active tab must be something that space can actually show. */
function sanitize() {
  for (const sp of state.spaces) {
    if (sp.activeTabId && !visibleOrder(sp).includes(sp.activeTabId)) sp.activeTabId = null;
  }
}

/* ---------- URLs ---------- */

const SEARCH = 'https://www.google.com/search?q=';

function toUrl(input) {
  const s = input.trim();
  if (!s) return null;
  if (/^(https?|file|about|data|view-source|chrome):/i.test(s)) return s;
  if (/\s/.test(s)) return null;
  if (/^(localhost|\d{1,3}(\.\d{1,3}){3}|\[[0-9a-f:]+\])(:\d+)?(\/.*)?$/i.test(s)) return `http://${s}`;
  if (/^[^\s/?#@]+\.[a-z]{2,}(:\d+)?([/?#].*)?$/i.test(s)) return `https://${s}`;
  return null;
}
const resolveInput = (input) => toUrl(input) || SEARCH + encodeURIComponent(input.trim());

function hostOf(url) {
  try {
    const u = new URL(url);
    return u.host ? u.host.replace(/^www\./, '') : url;
  } catch { return url || ''; }
}
const titleOf = (tab) => tab.title || hostOf(tab.url) || 'New Tab';

function faviconHtml(tab, loading) {
  if (loading) return '<span class="spinner"></span>';
  if (tab.favicon) return `<img src="${esc(tab.favicon)}" alt="" draggable="false">`;
  return letterHtml(tab);
}
function letterHtml(tab) {
  const ch = (hostOf(tab.url)[0] || '').trim();
  return ch ? `<span class="letter">${esc(ch)}</span>` : ICONS.globe;
}

/* ---------- Theme ---------- */

const darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
darkQuery.addEventListener('change', () => applyTheme());

function applyTheme() {
  const sp = activeSpace();
  const t = THEMES.find((x) => x.id === sp.theme.color) || THEMES[0];
  const dark = sp.theme.mode === 'dark' || (sp.theme.mode !== 'light' && darkQuery.matches);
  const root = document.documentElement;
  const set = (k, v) => root.style.setProperty(k, v);
  root.dataset.mode = dark ? 'dark' : 'light';
  if (dark) {
    set('--bg1', `hsl(${t.h} ${t.s * 0.42}% 19%)`);
    set('--bg2', `hsl(${t.h + 26} ${t.s * 0.46}% 13%)`);
    set('--fg', `hsl(${t.h} 35% 96%)`);
    set('--active-bg', `hsl(${t.h} 30% 96% / 0.2)`);
    set('--accent', `hsl(${t.h} ${Math.max(t.s * 0.8, 8)}% 56%)`);
  } else {
    set('--bg1', `hsl(${t.h} ${t.s}% 90%)`);
    set('--bg2', `hsl(${t.h + 26} ${t.s}% 86%)`);
    set('--fg', `hsl(${t.h} 32% 15%)`);
    set('--active-bg', '#fff');
    set('--accent', `hsl(${t.h} ${Math.max(t.s * 0.8, 8)}% 52%)`);
  }
}
const swatchColor = (t) => `linear-gradient(140deg, hsl(${t.h} ${t.s}% 78%), hsl(${t.h + 26} ${t.s}% 66%))`;

/* ---------- Webviews ---------- */

function ensureView(tab) {
  let wv = views.get(tab.id);
  if (wv) return wv;
  const id = tab.id;
  const r = R(id);
  wv = document.createElement('webview');
  wv.setAttribute('partition', 'persist:arcla');
  wv.setAttribute('allowpopups', '');
  wv.src = tab.url;
  views.set(id, wv);

  const alive = () => views.get(id) === wv && state.tabs[id];
  const on = (name, fn) => wv.addEventListener(name, (e) => { if (alive()) fn(e); });
  const syncNav = () => {
    if (!r.ready) return;
    try { r.back = wv.canGoBack(); r.fwd = wv.canGoForward(); } catch { /* not attached yet */ }
  };

  on('dom-ready', () => { r.ready = true; r.wcId = wv.getWebContentsId(); syncNav(); if (r.muted) wv.setAudioMuted(true); render(); });
  on('did-start-loading', () => { r.loading = true; render(); });
  on('did-stop-loading', () => {
    r.loading = false;
    syncNav();
    // A tab whose only navigation became a download never shows a page; don't keep it around.
    if (!r.committed && !r.error && locate(id)?.zone === 'tabs') {
      let shown = '';
      try { shown = wv.getURL(); } catch { /* not attached */ }
      if (!shown) { closeTab(id); closedTabs.pop(); return; }
    }
    render();
  });
  on('did-start-navigation', (e) => { if (e.isMainFrame && !e.isSameDocument && r.error) { r.error = null; render(); } });
  on('page-title-updated', (e) => {
    tab.title = e.title;
    const h = state.history.find((x) => x.url === tab.url);
    if (h) h.title = e.title;
    render(); save();
  });
  on('page-favicon-updated', (e) => { tab.favicon = (e.favicons || []).map(safeFavicon).find(Boolean) || null; render(); save(); });
  on('did-navigate', (e) => {
    if (e.url.startsWith('chrome-error:')) return;
    r.committed = true;
    if (hostOf(e.url) !== hostOf(tab.url)) { tab.favicon = null; tab.title = ''; }
    tab.url = e.url;
    addHistory(tab);
    syncNav(); render(); save();
  });
  on('did-navigate-in-page', (e) => {
    if (!e.isMainFrame) return;
    tab.url = e.url;
    syncNav(); render(); save();
  });
  on('did-fail-load', (e) => {
    if (!e.isMainFrame || e.errorCode === -3) return; // -3: aborted (e.g. superseded navigation)
    r.error = { url: e.validatedURL, title: 'This page couldn’t be loaded', desc: `${hostOf(e.validatedURL)} — ${e.errorDescription || `error ${e.errorCode}`}` };
    r.loading = false;
    render();
  });
  on('render-process-gone', () => { r.error = { title: 'This page crashed', desc: 'Reload to try again.' }; r.loading = false; render(); });
  on('media-started-playing', () => { r.audible = true; render(); });
  on('media-paused', () => { r.audible = false; render(); });
  on('enter-html-full-screen', () => { fsTab = id; render(); });
  on('leave-html-full-screen', () => { if (fsTab === id) fsTab = null; render(); });
  on('update-target-url', (e) => { if (activeTab()?.id === id) setStatus(e.url); });
  on('found-in-page', (e) => {
    const res = e.result;
    $('#find-count').textContent = res.matches ? `${res.activeMatchOrdinal}/${res.matches}` : '0/0';
  });
  on('close', () => closeTab(id));
  on('focus', () => { closePopover(); document.body.classList.remove('sb-peek'); });

  $('#views').appendChild(wv);
  return wv;
}

function destroyView(id) {
  const wv = views.get(id);
  if (wv) { views.delete(id); wv.remove(); }
  if (fsTab === id) fsTab = null; // its leave-fullscreen event will never arrive
  delete rt[id];
}

function addHistory(tab) {
  const url = tab.url;
  if (!/^https?:/i.test(url) || url.length > 2000) return;
  let h = state.history.find((x) => x.url === url);
  if (!h) { h = { url, title: tab.title || '', n: 0, ts: 0 }; state.history.push(h); }
  h.n += 1;
  h.ts = Date.now();
  if (state.history.length > 1500) {
    state.history.sort((a, b) => b.ts - a.ts);
    state.history.length = 1200;
  }
}

/* ---------- Tab operations ---------- */

function createTab(url, { background = false, space = activeSpace(), title = '' } = {}) {
  const tab = { id: uid(), url, title, favicon: null };
  state.tabs[tab.id] = tab;
  space.tabs.unshift(tab.id); // new tabs go to the top of the list
  if (background || space !== activeSpace()) ensureView(tab);
  else activateTab(tab.id);
  render(); save();
  return tab;
}

function activateTab(id, { focus = true } = {}) {
  const tab = state.tabs[id];
  if (!tab) return;
  const loc = locate(id);
  if (loc.space && loc.space !== activeSpace()) switchSpace(loc.space.id);
  activeSpace().activeTabId = id;
  const wv = ensureView(tab);
  closeFind();
  render(); save();
  if (focus && $('#cmd-backdrop').hidden) wv.focus();
}

function neighborOf(id, sp) {
  const order = visibleOrder(sp).filter((x) => x === id || views.has(x) || sp.tabs.includes(x));
  const i = order.indexOf(id);
  return order[i + 1] || order[i - 1] || null;
}

/** Closes an unpinned tab; for pinned tabs and favorites it unloads the page and keeps the entry. */
function closeTab(id = activeSpace().activeTabId) {
  const tab = state.tabs[id];
  const loc = tab && locate(id);
  if (!loc) return;
  const next = {};
  for (const sp of state.spaces) if (sp.activeTabId === id) next[sp.id] = loc.zone === 'tabs' ? neighborOf(id, sp) : (sp.tabs[0] || null);

  if (loc.zone === 'tabs') {
    closedTabs.push({ url: tab.url, title: tab.title, spaceId: loc.space.id });
    if (closedTabs.length > 30) closedTabs.shift();
    loc.list.splice(loc.index, 1);
    delete state.tabs[id];
  } else if (tab.home) {
    tab.url = tab.home; // back to where it was pinned
  }
  destroyView(id);
  for (const sp of state.spaces) if (sp.id in next) sp.activeTabId = next[sp.id];
  const now = activeTab();
  if (now) ensureView(now);
  render(); save();
}

/** Removes a pinned tab / favorite entirely. */
function removeTab(id) {
  const loc = locate(id);
  if (!loc) return;
  loc.list.splice(loc.index, 1);
  delete state.tabs[id];
  destroyView(id);
  sanitize();
  render(); save();
}

function moveTab(id, zone, index, space = activeSpace()) {
  const tab = state.tabs[id];
  const from = locate(id);
  if (!tab || !from) return;
  const target = zone === 'favorites' ? state.favorites : space[zone];
  if (from.list === target && from.index < index) index -= 1;
  from.list.splice(from.index, 1);
  target.splice(Math.max(0, Math.min(index, target.length)), 0, id);
  if (zone === 'tabs') delete tab.home;
  else if (from.zone === 'tabs' || !tab.home) tab.home = tab.url;
  sanitize();
  render(); save();
}

function togglePin(id = activeSpace().activeTabId) {
  const loc = id && locate(id);
  if (!loc) return;
  const sp = loc.space || activeSpace();
  if (loc.zone === 'tabs') moveTab(id, 'pinned', sp.pinned.length, sp);
  else moveTab(id, 'tabs', 0, sp);
}

function duplicateTab(id = activeSpace().activeTabId) {
  const tab = state.tabs[id];
  if (tab) createTab(tab.url, { title: tab.title });
}

function reopenTab() {
  const c = closedTabs.pop();
  if (!c) return;
  const space = state.spaces.find((s) => s.id === c.spaceId) || activeSpace();
  if (space !== activeSpace()) switchSpace(space.id);
  createTab(c.url, { title: c.title });
}

function clearTabs() {
  const sp = activeSpace();
  for (const id of [...sp.tabs]) {
    const tab = state.tabs[id];
    closedTabs.push({ url: tab.url, title: tab.title, spaceId: sp.id });
    delete state.tabs[id];
    destroyView(id);
  }
  sp.tabs = [];
  sanitize();
  render(); save();
}

function cycleTab(dir) {
  const order = visibleOrder();
  if (!order.length) return;
  const i = order.indexOf(activeSpace().activeTabId);
  activateTab(order[(i + dir + order.length) % order.length]);
}

function navigate(input) {
  const url = resolveInput(input);
  const tab = activeTab();
  if (!tab) return createTab(url);
  const wv = ensureView(tab);
  if (R(tab.id).ready) {
    // tab.url only changes when the navigation commits (did-navigate), so the URL pill can
    // never name a site other than the page on screen if the load is cancelled or blocked.
    wv.loadURL(url).catch(() => {});
  } else {
    tab.url = url; // nothing has been shown yet
    wv.src = url;
  }
  wv.focus();
  render(); save();
}

function copyUrl() {
  const tab = activeTab();
  if (!tab) return;
  api.copy(tab.url);
  toast('Copied URL');
}

function zoom(dir) {
  const wv = activeView();
  const tab = activeTab();
  if (!wv || !R(tab.id).ready) return;
  const r = R(tab.id);
  r.zoom = dir === 0 ? 0 : Math.max(-3, Math.min(4, (r.zoom || 0) + dir * 0.5));
  wv.setZoomLevel(r.zoom);
  toast(`${Math.round(1.2 ** r.zoom * 100)}%`);
}

/* ---------- Spaces ---------- */

function switchSpace(id, dir) {
  if (id === state.activeSpaceId) return;
  const from = state.spaces.findIndex((s) => s.id === state.activeSpaceId);
  const to = state.spaces.findIndex((s) => s.id === id);
  if (to < 0) return;
  state.activeSpaceId = id;
  closePopover();
  closeFind();
  applyTheme();
  const t = activeTab();
  if (t) ensureView(t);
  const view = $('#space-view');
  view.classList.remove('slide-next', 'slide-prev');
  void view.offsetWidth; // restart the animation
  view.classList.add((dir ?? to - from) > 0 ? 'slide-next' : 'slide-prev');
  render(); save();
}

function cycleSpace(dir) {
  const i = state.spaces.findIndex((s) => s.id === state.activeSpaceId);
  const next = state.spaces[i + dir];
  if (next) switchSpace(next.id, dir);
}

function addSpace() {
  const used = new Set(state.spaces.map((s) => s.theme.color));
  const color = (THEMES.find((t) => !used.has(t.id)) || THEMES[state.spaces.length % THEMES.length]).id;
  const sp = newSpace('New Space', color);
  state.spaces.push(sp);
  switchSpace(sp.id, 1);
  openSpaceEditor(true);
}

function deleteSpace(id) {
  if (state.spaces.length < 2) return;
  const i = state.spaces.findIndex((s) => s.id === id);
  const sp = state.spaces[i];
  for (const tid of [...sp.pinned, ...sp.tabs]) { delete state.tabs[tid]; destroyView(tid); }
  state.spaces.splice(i, 1);
  if (state.activeSpaceId === id) {
    state.activeSpaceId = state.spaces[Math.max(0, i - 1)].id;
    applyTheme();
    const t = activeTab();
    if (t) ensureView(t);
  }
  closePopover();
  render(); save();
}

/* ---------- Rendering ---------- */

// Redrawing replaces the sidebar rows, so a redraw that lands while the mouse is held on one
// (a page finishing loading, say) would swallow the click or cancel the drag. Hold redraws
// from mouse-down until the click or drag is over.
let pressing = false;
const releasePress = () => { if (pressing) { pressing = false; render(); } };
$('#sidebar').addEventListener('mousedown', (e) => { if (e.button === 0) pressing = true; }, true);
// The click event follows mouseup in the same task, so release on the next one.
window.addEventListener('mouseup', () => setTimeout(releasePress, 0), true);
window.addEventListener('blur', releasePress);
window.addEventListener('contextmenu', releasePress, true); // a native menu swallows the mouseup

let renderQueued = false;
function render() {
  if (renderQueued) return;
  renderQueued = true;
  queueMicrotask(() => { renderQueued = false; if (!drag && !pressing) renderNow(); });
}

function rowHtml(id, sp) {
  const tab = state.tabs[id];
  const r = R(id);
  const pinned = !sp.tabs.includes(id);
  const cls = ['row', 'tab', sp.activeTabId === id && 'active', r.audible && 'audible', r.muted && 'muted'].filter(Boolean).join(' ');
  const closeTitle = pinned ? 'Unload tab' : 'Close tab';
  const showX = !pinned || views.has(id);
  return `<div class="${cls}" draggable="true" data-tab="${id}" title="${esc(titleOf(tab))}">
    <span class="fav">${faviconHtml(tab, r.loading)}</span>
    <span class="title">${esc(titleOf(tab))}</span>
    <button class="icon-btn small audio" data-act="mute" title="${r.muted ? 'Unmute' : 'Mute'}">${r.muted ? ICONS.muted : ICONS.sound}</button>
    ${showX ? `<button class="icon-btn small x" data-act="close" title="${closeTitle}">${pinned ? ICONS.minus : ICONS.close}</button>` : ''}
  </div>`;
}

function renderNow() {
  const sp = activeSpace();
  const tab = activeTab();
  const r = tab ? R(tab.id) : {};

  $('#favorites').innerHTML = state.favorites.map((id) => {
    const t = state.tabs[id];
    const cls = ['tile', 'tab', sp.activeTabId === id && 'active', views.has(id) && 'loaded'].filter(Boolean).join(' ');
    return `<div class="${cls}" draggable="true" data-tab="${id}" title="${esc(titleOf(t))}"><span class="fav">${faviconHtml(t, R(id).loading)}</span></div>`;
  }).join('');
  $('#pinned').innerHTML = sp.pinned.map((id) => rowHtml(id, sp)).join('');
  $('#tabs').innerHTML = sp.tabs.map((id) => rowHtml(id, sp)).join('');
  $('#sidebar').classList.toggle('has-tabs', sp.tabs.length > 0);

  $('#space-icon').innerHTML = sp.icon ? esc(sp.icon) : '<span class="dot"></span>';
  $('#space-name').textContent = sp.name;
  $('#space-dots').innerHTML = state.spaces.map((s) =>
    `<button class="space-dot${s.id === sp.id ? ' active' : ''}" data-space="${s.id}" title="${esc(s.name)}">${s.icon ? esc(s.icon) : '<span class="dot"></span>'}</button>`).join('');

  const urlText = $('#url-text');
  urlText.textContent = tab ? hostOf(r.error?.url || tab.url) : 'Search or Enter URL…';
  urlText.classList.toggle('placeholder', !tab);
  $('#btn-copy-url').hidden = !tab;

  $('#btn-back').disabled = !r.back;
  $('#btn-forward').disabled = !r.fwd;
  const reload = $('#btn-reload');
  reload.disabled = !tab;
  reload.innerHTML = r.loading ? ICONS.close : ICONS.reload;
  reload.title = r.loading ? 'Stop' : 'Reload';

  for (const [id, wv] of views) wv.classList.toggle('active', !!tab && id === tab.id);
  $('#content').classList.toggle('is-empty', !tab);
  document.body.classList.toggle('html-fs', !!tab && fsTab === tab.id);
  $('#progress').classList.toggle('on', !!r.loading);
  const err = $('#error');
  err.hidden = !r.error;
  if (r.error) { $('#error-title').textContent = r.error.title; $('#error-desc').textContent = r.error.desc; }

  document.title = tab ? `${titleOf(tab)} — Arcla` : 'Arcla';
}

// Broken favicons fall back to a letter tile.
document.addEventListener('error', (e) => {
  const img = e.target;
  if (!(img instanceof HTMLImageElement) || !img.parentElement?.classList.contains('fav')) return;
  const id = img.closest('[data-tab]')?.dataset.tab;
  const tab = state.tabs[id];
  if (tab && tab.favicon === img.getAttribute('src')) tab.favicon = null;
  img.outerHTML = tab ? letterHtml(tab) : ICONS.globe;
}, true);

let statusTimer = null;
function setStatus(url) {
  const el = $('#status');
  clearTimeout(statusTimer);
  if (url) { el.textContent = url; el.classList.add('on'); }
  else statusTimer = setTimeout(() => el.classList.remove('on'), 120);
}

let toastTimer = null;
function toast(text) {
  const el = $('#toast');
  el.textContent = text;
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 1600);
}

/* ---------- Sidebar chrome ---------- */

function setCollapsed(collapsed) {
  state.sidebarCollapsed = collapsed;
  document.body.classList.toggle('sb-collapsed', collapsed);
  document.body.classList.remove('sb-peek');
  api.setWindowButtons(!collapsed);
  save();
}
const overlayOpen = () => !$('#popover').hidden || !$('#cmd-backdrop').hidden || !!drag;

$('#edge-hover').addEventListener('mouseenter', () => document.body.classList.add('sb-peek'));
$('#sidebar').addEventListener('mouseleave', () => { if (!overlayOpen()) document.body.classList.remove('sb-peek'); });

$('#sidebar').addEventListener('click', (e) => {
  const win = e.target.closest('[data-win]');
  if (win) return api.windowControl(win.dataset.win);

  const spaceDot = e.target.closest('[data-space]');
  if (spaceDot) return switchSpace(spaceDot.dataset.space);

  const tabEl = e.target.closest('[data-tab]');
  if (tabEl) {
    const id = tabEl.dataset.tab;
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (act === 'close') return closeTab(id);
    if (act === 'mute') {
      const r = R(id);
      r.muted = !r.muted;
      views.get(id)?.setAudioMuted(r.muted);
      return render();
    }
    return activateTab(id);
  }
});

// Middle-click closes a tab.
$('#sidebar').addEventListener('auxclick', (e) => {
  const tabEl = e.target.closest('[data-tab]');
  if (e.button === 1 && tabEl) closeTab(tabEl.dataset.tab);
});

$('#btn-sidebar').addEventListener('click', () => setCollapsed(!state.sidebarCollapsed));
$('#btn-back').addEventListener('click', () => activeView()?.goBack());
$('#btn-forward').addEventListener('click', () => activeView()?.goForward());
$('#btn-reload').addEventListener('click', () => {
  const tab = activeTab();
  if (!tab) return;
  if (R(tab.id).loading) activeView().stop(); else reloadActive();
});
$('#urlbar').addEventListener('click', (e) => {
  if (e.target.closest('#btn-copy-url')) return copyUrl();
  openCmd(activeTab() ? 'edit' : 'new');
});
$('#btn-newtab').addEventListener('click', () => openCmd('new'));
$('#btn-clear').addEventListener('click', clearTabs);
$('#btn-add-space').addEventListener('click', addSpace);
$('#btn-space-more').addEventListener('click', () => spaceMenu());
$('#space-head').addEventListener('dblclick', () => openSpaceEditor(true));
$('#error-retry').addEventListener('click', reloadActive);

function reloadActive(hard = false) {
  const tab = activeTab();
  const wv = activeView();
  if (!tab || !wv) return;
  const r = R(tab.id);
  if (r.error) {
    const target = r.error.url || tab.url; // the page that failed, not the one before it
    r.error = null;
    wv.loadURL(target).catch(() => {});
    render();
    return;
  }
  if (!r.ready) return;
  if (hard) wv.reloadIgnoringCache(); else wv.reload();
}

/* Context menus (native) */

$('#sidebar').addEventListener('contextmenu', async (e) => {
  e.preventDefault();
  const tabEl = e.target.closest('[data-tab]');
  if (tabEl) return tabMenu(tabEl.dataset.tab);
  if (e.target.closest('#space-head, #space-dots')) {
    const dot = e.target.closest('[data-space]');
    if (dot) switchSpace(dot.dataset.space);
    return spaceMenu();
  }
});

async function tabMenu(id) {
  const tab = state.tabs[id];
  const loc = locate(id);
  if (!loc) return;
  const others = state.spaces.filter((s) => s !== (loc.space || activeSpace()));
  const template = [
    { id: 'copy', label: 'Copy Link' },
    { id: 'duplicate', label: 'Duplicate' },
    { type: 'separator' },
    loc.zone !== 'favorites' && { id: 'pin', label: loc.zone === 'pinned' ? 'Unpin Tab' : 'Pin Tab' },
    { id: 'fav', label: loc.zone === 'favorites' ? 'Remove from Favorites' : 'Add to Favorites' },
    loc.zone !== 'favorites' && others.length > 0 && {
      label: 'Move to Space', submenu: others.map((s) => ({ id: `space:${s.id}`, label: `${s.icon ? `${s.icon} ` : ''}${s.name}` })),
    },
    { type: 'separator' },
    loc.zone !== 'tabs' && views.has(id) && { id: 'close', label: 'Unload Tab' },
    loc.zone === 'pinned' && { id: 'remove', label: 'Remove Pinned Tab' },
    loc.zone === 'tabs' && { id: 'close', label: 'Close Tab' },
  ].filter(Boolean);
  const choice = await api.popupMenu(template);
  if (!choice || !state.tabs[id]) return;
  if (choice === 'copy') { api.copy(tab.url); toast('Copied URL'); }
  else if (choice === 'duplicate') duplicateTab(id);
  else if (choice === 'pin') togglePin(id);
  else if (choice === 'fav') {
    if (loc.zone === 'favorites') moveTab(id, 'tabs', 0);
    else moveTab(id, 'favorites', state.favorites.length);
  } else if (choice === 'close') closeTab(id);
  else if (choice === 'remove') removeTab(id);
  else if (choice.startsWith('space:')) {
    const target = state.spaces.find((s) => s.id === choice.slice(6));
    if (!target) return;
    const wasActive = loc.space.activeTabId === id;
    if (wasActive) loc.space.activeTabId = neighborOf(id, loc.space);
    moveTab(id, loc.zone, 0, target);
    const now = activeTab();
    if (now) ensureView(now);
    render();
  }
}

async function spaceMenu() {
  const sp = activeSpace();
  const choice = await api.popupMenu([
    { id: 'edit', label: 'Edit Space…' },
    { id: 'new', label: 'New Space' },
    { type: 'separator' },
    { id: 'delete', label: 'Delete Space', enabled: state.spaces.length > 1 },
  ]);
  if (choice === 'edit') openSpaceEditor();
  else if (choice === 'new') addSpace();
  else if (choice === 'delete') deleteSpace(sp.id);
}

/* Sidebar resize */

document.documentElement.style.setProperty('--sb-w', `${state.sidebarWidth}px`);
$('#sb-resizer').addEventListener('mousedown', (e) => {
  e.preventDefault();
  document.body.classList.add('no-pointer');
  const move = (ev) => {
    state.sidebarWidth = Math.max(200, Math.min(440, ev.clientX));
    document.documentElement.style.setProperty('--sb-w', `${state.sidebarWidth}px`);
  };
  const up = () => {
    window.removeEventListener('mousemove', move);
    window.removeEventListener('mouseup', up);
    document.body.classList.remove('no-pointer');
    save();
  };
  window.addEventListener('mousemove', move);
  window.addEventListener('mouseup', up);
});

/* Two-finger swipe between spaces */

let swipeAcc = 0;
let swipeLocked = false;
let swipeIdle = null;
$('#sidebar').addEventListener('wheel', (e) => {
  if (Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
  clearTimeout(swipeIdle);
  swipeIdle = setTimeout(() => { swipeAcc = 0; swipeLocked = false; }, 220);
  if (swipeLocked) return;
  swipeAcc += e.deltaX;
  if (Math.abs(swipeAcc) > 70) {
    swipeLocked = true;
    cycleSpace(swipeAcc > 0 ? 1 : -1);
  }
}, { passive: true });

/* ---------- Drag and drop ---------- */

let drag = null; // { id, zone, index }

function clearDropMarks() {
  $('#drop-line').style.display = 'none';
  $('#favorites').classList.remove('drop-target');
  document.querySelectorAll('.drop-before, .drop-after').forEach((el) => el.classList.remove('drop-before', 'drop-after'));
}

$('#sidebar').addEventListener('dragstart', (e) => {
  const el = e.target.closest?.('[data-tab]');
  if (!el) return e.preventDefault();
  const tab = state.tabs[el.dataset.tab];
  drag = { id: tab.id, zone: null, index: 0 };
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', tab.url);
  e.dataTransfer.setData('text/uri-list', tab.url);
  // Class changes must wait a frame or the drag image picks them up.
  requestAnimationFrame(() => {
    el.classList.add('dragged');
    document.body.classList.add('dragging', 'no-pointer');
  });
});

$('#sidebar').addEventListener('dragover', (e) => {
  if (!drag) return;
  clearDropMarks();
  drag.zone = null;
  const sidebarBox = $('#sidebar').getBoundingClientRect();

  const favs = $('#favorites');
  const fb = favs.getBoundingClientRect();
  if (e.clientY >= fb.top - 4 && e.clientY <= fb.bottom + 4 && fb.height > 0) {
    const tiles = [...favs.children];
    const over = e.target.closest?.('.tile');
    drag.zone = 'favorites';
    if (over) {
      const b = over.getBoundingClientRect();
      const after = e.clientX > b.left + b.width / 2;
      drag.index = tiles.indexOf(over) + (after ? 1 : 0);
      over.classList.add(after ? 'drop-after' : 'drop-before');
    } else {
      drag.index = tiles.length;
      favs.classList.add('drop-target');
    }
  } else {
    const pinned = $('#pinned');
    const divider = $('#divider').getBoundingClientRect();
    const zoneEl = e.clientY < divider.top + divider.height / 2 ? pinned : $('#tabs');
    if (zoneEl === pinned && e.clientY < pinned.getBoundingClientRect().top - 40) return;
    const rows = [...zoneEl.children];
    let index = rows.length;
    for (let i = 0; i < rows.length; i++) {
      const b = rows[i].getBoundingClientRect();
      if (e.clientY < b.top + b.height / 2) { index = i; break; }
    }
    drag.zone = zoneEl.dataset.zone;
    drag.index = index;
    let y;
    if (rows.length === 0) y = zoneEl.getBoundingClientRect().top + (zoneEl === pinned ? 16 : 0);
    else if (index < rows.length) y = rows[index].getBoundingClientRect().top - 1;
    else y = rows[rows.length - 1].getBoundingClientRect().bottom + 1;
    const line = $('#drop-line');
    line.style.top = `${y - sidebarBox.top - 1.5}px`;
    line.style.display = 'block';
  }
  e.preventDefault();
  e.dataTransfer.dropEffect = 'move';
});

$('#sidebar').addEventListener('drop', (e) => {
  if (!drag) return;
  e.preventDefault();
  const { id, zone, index } = drag;
  endDrag();
  if (zone) moveTab(id, zone, index);
});
$('#sidebar').addEventListener('dragend', endDrag);

function endDrag() {
  if (!drag) return;
  drag = null;
  pressing = false; // a drag ends with dragend, not mouseup
  clearDropMarks();
  document.body.classList.remove('dragging', 'no-pointer');
  renderNow();
}

/* ---------- Command bar ---------- */

const cmd = { mode: 'new', items: [], sel: 0, seq: 0, suggestTimer: null };

const ACTIONS = [
  { label: 'New Space', run: addSpace },
  { label: 'Edit Space Theme', run: () => openSpaceEditor() },
  { label: 'Toggle Sidebar', run: () => setCollapsed(!state.sidebarCollapsed) },
  { label: 'Copy URL', run: copyUrl },
  { label: 'Pin or Unpin Tab', run: () => togglePin() },
  { label: 'Duplicate Tab', run: () => duplicateTab() },
  { label: 'Reopen Closed Tab', run: reopenTab },
  { label: 'Clear Unpinned Tabs', run: clearTabs },
  { label: 'Find in Page', run: openFind },
];

function openCmd(mode) {
  closePopover();
  cmd.mode = mode;
  const backdrop = $('#cmd-backdrop');
  backdrop.classList.toggle('anchored', mode === 'edit' && !state.sidebarCollapsed);
  backdrop.hidden = false;
  const input = $('#cmd-input');
  input.value = mode === 'edit' && activeTab() ? activeTab().url : '';
  input.focus();
  input.select();
  updateCmd(false);
}

function closeCmd() {
  if ($('#cmd-backdrop').hidden) return;
  $('#cmd-backdrop').hidden = true;
  cmd.seq += 1;
  clearTimeout(cmd.suggestTimer);
  document.body.classList.remove('sb-peek');
  activeView()?.focus();
}

function cmdOpen(url) {
  if (cmd.mode === 'edit' && activeTab()) navigate(url);
  else createTab(url);
}

function buildItems(q, suggestions = []) {
  const items = [];
  const ql = q.toLowerCase();
  const matches = (t) => (t.title || '').toLowerCase().includes(ql) || t.url.toLowerCase().includes(ql);
  const current = activeTab()?.id;
  const seen = new Set();

  const openTabs = [];
  for (const sp of state.spaces) {
    for (const id of sp === activeSpace() ? visibleOrder(sp) : [...sp.pinned, ...sp.tabs]) {
      const t = state.tabs[id];
      if (id !== current && !openTabs.includes(t)) openTabs.push(t);
    }
  }
  const tabItem = (t) => ({ icon: faviconHtml(t), label: titleOf(t), sub: hostOf(t.url), hint: 'Switch to Tab', run: () => activateTab(t.id) });

  if (!q) {
    for (const t of openTabs.slice(0, 6)) items.push(tabItem(t));
    return items;
  }

  const url = toUrl(q);
  if (url) { items.push({ icon: ICONS.globe, label: q.trim(), sub: 'Open', run: () => cmdOpen(url) }); seen.add(url); }
  else items.push({ icon: ICONS.search, label: q.trim(), sub: 'Search Google', run: () => cmdOpen(resolveInput(q)) });

  for (const t of openTabs.filter(matches).slice(0, 3)) { items.push(tabItem(t)); seen.add(t.url); }

  const hist = state.history
    .filter((h) => !seen.has(h.url) && matches(h))
    .sort((a, b) => (b.n - a.n) || (b.ts - a.ts))
    .slice(0, 3);
  for (const h of hist) {
    items.push({ icon: letterHtml(h), label: h.title || hostOf(h.url), sub: h.url.replace(/^https?:\/\/(www\.)?/, ''), run: () => cmdOpen(h.url) });
  }

  for (const s of suggestions) {
    if (s.toLowerCase() === ql) continue;
    items.push({ icon: ICONS.search, label: s, sub: '', run: () => cmdOpen(resolveInput(s)) });
  }

  if (ql.length >= 2) {
    for (const a of ACTIONS.filter((x) => x.label.toLowerCase().includes(ql)).slice(0, 3)) {
      items.push({ icon: ICONS.bolt, label: a.label, sub: 'Command', run: a.run });
    }
  }
  if (url) items.push({ icon: ICONS.search, label: q.trim(), sub: 'Search Google', run: () => cmdOpen(SEARCH + encodeURIComponent(q.trim())) });
  return items.slice(0, 9);
}

function updateCmd(fetchSuggestions = true) {
  const q = $('#cmd-input').value;
  const seq = ++cmd.seq;
  cmd.items = buildItems(q);
  cmd.sel = 0;
  renderCmd();
  clearTimeout(cmd.suggestTimer);
  if (!fetchSuggestions || q.trim().length < 2 || toUrl(q)) return;
  cmd.suggestTimer = setTimeout(async () => {
    const suggestions = await api.suggest(q.trim());
    if (seq !== cmd.seq || !suggestions.length) return;
    const keep = cmd.items[cmd.sel];
    cmd.items = buildItems(q, suggestions);
    cmd.sel = Math.max(0, cmd.items.findIndex((it) => keep && it.label === keep.label && it.sub === keep.sub));
    renderCmd();
  }, 140);
}

function renderCmd() {
  $('#cmd-list').innerHTML = cmd.items.map((it, i) => `
    <div class="cmd-item${i === cmd.sel ? ' sel' : ''}" data-i="${i}">
      <span class="fav">${it.icon}</span>
      <span class="label">${esc(it.label)}</span>
      <span class="sub">${it.sub ? `— ${esc(it.sub)}` : ''}</span>
      <span class="hint">${it.hint ? esc(it.hint) : ''}${ICONS.enter}</span>
    </div>`).join('');
  $('#cmd-list').querySelector('.sel')?.scrollIntoView({ block: 'nearest' });
}

function runCmd(i = cmd.sel) {
  const item = cmd.items[i];
  const typed = $('#cmd-input').value.trim();
  closeCmd();
  if (item) item.run();
  else if (typed) cmdOpen(resolveInput(typed));
}

$('#cmd-input').addEventListener('input', () => updateCmd());
$('#cmd-input').addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!cmd.items.length) return;
    cmd.sel = (cmd.sel + (e.key === 'ArrowDown' ? 1 : -1) + cmd.items.length) % cmd.items.length;
    renderCmd();
  } else if (e.key === 'Enter') {
    e.preventDefault();
    runCmd();
  }
});
$('#cmd-list').addEventListener('mousemove', (e) => {
  const el = e.target.closest('.cmd-item');
  if (el && +el.dataset.i !== cmd.sel) { cmd.sel = +el.dataset.i; renderCmd(); }
});
$('#cmd-list').addEventListener('click', (e) => {
  const el = e.target.closest('.cmd-item');
  if (el) runCmd(+el.dataset.i);
});
$('#cmd-backdrop').addEventListener('mousedown', (e) => { if (e.target === e.currentTarget) closeCmd(); });

/* ---------- Space editor popover ---------- */

function closePopover() {
  const pop = $('#popover');
  if (pop.hidden) return;
  pop.hidden = true;
  pop.innerHTML = '';
}

function openSpaceEditor(focusName = false) {
  const sp = activeSpace();
  const pop = $('#popover');
  const modes = [['auto', 'Auto'], ['light', 'Light'], ['dark', 'Dark']];
  pop.innerHTML = `
    <label>Space</label>
    <div class="pop-row">
      <input type="text" id="sp-icon" maxlength="4" placeholder="●" value="${esc(sp.icon)}" title="Emoji icon">
      <input type="text" id="sp-name" maxlength="40" placeholder="Name" value="${esc(sp.name)}">
    </div>
    <label>Theme</label>
    <div class="swatches">${THEMES.map((t) => `<button class="swatch${t.id === sp.theme.color ? ' sel' : ''}" data-color="${t.id}" title="${t.id}" style="background:${swatchColor(t)}"></button>`).join('')}</div>
    <label>Appearance</label>
    <div class="seg">${modes.map(([m, label]) => `<button data-mode="${m}" class="${m === sp.theme.mode ? 'sel' : ''}">${label}</button>`).join('')}</div>
    ${state.spaces.length > 1 ? '<button class="pop-danger" id="sp-delete">Delete Space</button>' : ''}`;
  pop.hidden = false;
  const head = $('#space-head').getBoundingClientRect();
  pop.style.left = `${Math.max(8, head.left + 4)}px`;
  pop.style.top = `${Math.min(head.bottom + 4, window.innerHeight - pop.offsetHeight - 12)}px`;
  if (focusName) { const n = $('#sp-name'); n.focus(); n.select(); }
}

$('#popover').addEventListener('input', (e) => {
  const sp = activeSpace();
  if (e.target.id === 'sp-name') sp.name = e.target.value.trim() || 'Space';
  else if (e.target.id === 'sp-icon') sp.icon = e.target.value.trim();
  else return;
  render(); save();
});
$('#popover').addEventListener('click', (e) => {
  const sp = activeSpace();
  const sw = e.target.closest('[data-color]');
  const mode = e.target.closest('[data-mode]');
  if (sw) sp.theme.color = sw.dataset.color;
  else if (mode) sp.theme.mode = mode.dataset.mode;
  else if (e.target.id === 'sp-delete') return deleteSpace(sp.id);
  else return;
  $('#popover').querySelectorAll('.sel').forEach((el) => el.classList.remove('sel'));
  $('#popover').querySelector(`[data-color="${sp.theme.color}"]`).classList.add('sel');
  $('#popover').querySelector(`[data-mode="${sp.theme.mode}"]`).classList.add('sel');
  applyTheme(); save();
});
$('#popover').addEventListener('keydown', (e) => { if (e.key === 'Enter') closePopover(); });
document.addEventListener('mousedown', (e) => {
  if (!$('#popover').hidden && !e.target.closest('#popover, #btn-space-more')) closePopover();
});

/* ---------- Find in page ---------- */

function openFind() {
  if (!activeView()) return;
  $('#findbar').hidden = false;
  const input = $('#find-input');
  input.focus();
  input.select();
  if (input.value) find(true);
}
function closeFind() {
  if ($('#findbar').hidden) return;
  $('#findbar').hidden = true;
  $('#find-count').textContent = '';
  for (const [id, wv] of views) if (R(id).ready) wv.stopFindInPage('clearSelection');
}
function find(forward = true, next = false) {
  const wv = activeView();
  const text = $('#find-input').value;
  if (!wv || !R(activeTab().id).ready) return;
  if (!text) { wv.stopFindInPage('clearSelection'); $('#find-count').textContent = ''; return; }
  wv.findInPage(text, { forward, findNext: next });
}
$('#find-input').addEventListener('input', () => find(true, false));
$('#find-input').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') { e.preventDefault(); find(!e.shiftKey, true); }
});
$('#find-next').addEventListener('click', () => find(true, true));
$('#find-prev').addEventListener('click', () => find(false, true));
$('#find-close').addEventListener('click', () => { closeFind(); activeView()?.focus(); });

/* ---------- Keyboard & commands from the app menu ---------- */

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  if (!$('#cmd-backdrop').hidden) closeCmd();
  else if (!$('#popover').hidden) closePopover();
  else if (!$('#findbar').hidden) { closeFind(); activeView()?.focus(); }
});

const COMMANDS = {
  'new-tab': () => ($('#cmd-backdrop').hidden || cmd.mode !== 'new' ? openCmd('new') : closeCmd()),
  'open-location': () => openCmd(activeTab() ? 'edit' : 'new'),
  'new-space': addSpace,
  'close-tab': () => { if (!$('#cmd-backdrop').hidden) closeCmd(); else closeTab(); },
  'reopen-tab': reopenTab,
  'copy-url': copyUrl,
  find: openFind,
  'toggle-sidebar': () => setCollapsed(!state.sidebarCollapsed),
  reload: () => reloadActive(false),
  'hard-reload': () => reloadActive(true),
  zoom,
  devtools: () => { const wv = activeView(); if (wv && R(activeTab().id).ready) wv.isDevToolsOpened() ? wv.closeDevTools() : wv.openDevTools(); },
  'toggle-pin': () => togglePin(),
  'duplicate-tab': () => duplicateTab(),
  'next-tab': () => cycleTab(1),
  'prev-tab': () => cycleTab(-1),
  'goto-tab': (n) => { const id = visibleOrder()[n]; if (id) activateTab(id); },
  'next-space': () => cycleSpace(1),
  'prev-space': () => cycleSpace(-1),
  'goto-space': (n) => { const sp = state.spaces[n]; if (sp) switchSpace(sp.id); },
  back: () => { if (activeTab() && R(activeTab().id).back) activeView().goBack(); },
  forward: () => { if (activeTab() && R(activeTab().id).fwd) activeView().goForward(); },
};

api.onCommand(({ name, arg }) => COMMANDS[name]?.(arg));
api.onOpenUrl(({ url, background, openerId }) => {
  if (!WEB_URL.test(url)) return;
  let space = activeSpace();
  const opener = openerId != null && Object.keys(rt).find((id) => rt[id].wcId === openerId && state.tabs[id]);
  if (opener) {
    space = locate(opener)?.space || space;                           // stay in the opener's space
    if (opener !== activeSpace().activeTabId) background = true;      // hidden tabs can't steal focus
  }
  createTab(url, { background, space });
});
api.onSearchText(({ text }) => createTab(SEARCH + encodeURIComponent(text)));
api.onToast(({ text }) => toast(text));
api.onWindowState((s) => { if ('fullscreen' in s) document.body.classList.toggle('fullscreen', s.fullscreen); });

/* ---------- Boot ---------- */

document.body.classList.add(`platform-${api.platform}`);
$('#kbd-newtab').textContent = `${MOD}T`;
sanitize();
applyTheme();
setCollapsed(!!state.sidebarCollapsed);
if (activeTab()) ensureView(activeTab());
renderNow();
