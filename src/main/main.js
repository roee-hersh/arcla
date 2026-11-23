const { app, BrowserWindow, Menu, ipcMain, clipboard, session, shell, dialog, net } = require('electron');
const path = require('path');
const fs = require('fs');

const isMac = process.platform === 'darwin';
const PARTITION = 'persist:arcla';

// Tests and side-by-side installs can point the profile somewhere else.
if (process.env.ARCLA_USER_DATA) app.setPath('userData', process.env.ARCLA_USER_DATA);

const statePath = () => path.join(app.getPath('userData'), 'state.json');

let win = null;

// Sites sniff the UA and refuse "Electron" clients; present as plain Chrome.
app.userAgentFallback = app.userAgentFallback
  .replace(/\sElectron\/\S+/, '')
  .replace(new RegExp(`\\s${app.getName()}\\/\\S+`, 'i'), '');

const WEB_URL = /^https?:\/\//i;
// The only non-web schemes a page may hand to the OS, and only after the user agrees.
const EXTERNAL_SCHEMES = new Set(['mailto:', 'tel:', 'sms:']);
let externalPromptOpen = false;

async function confirmOpenExternal(url) {
  let scheme;
  try { scheme = new URL(url).protocol; } catch { return; }
  if (!EXTERNAL_SCHEMES.has(scheme) || !win || externalPromptOpen) return;
  externalPromptOpen = true;
  try {
    const { response } = await dialog.showMessageBox(win, {
      type: 'question',
      message: `Open this ${scheme.slice(0, -1)} link in another app?`,
      detail: url.length > 200 ? `${url.slice(0, 200)}…` : url,
      buttons: ['Open', 'Cancel'],
      defaultId: 1,
      cancelId: 1,
    });
    if (response === 0) await shell.openExternal(url);
  } catch { /* no handler registered */ } finally {
    externalPromptOpen = false;
  }
}

// Popup throttle: a page gets at most 20 new tabs per 10s, and rapid-fire ones never take focus.
const recentOpens = new WeakMap();
function admitOpen(contents) {
  const now = Date.now();
  const times = (recentOpens.get(contents) || []).filter((t) => now - t < 10000);
  recentOpens.set(contents, times);
  if (times.length >= 20) return null;
  const burst = times.length > 0 && now - times[times.length - 1] < 1000;
  times.push(now);
  return { burst };
}

function send(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload);
}

function createWindow() {
  win = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 520,
    minHeight: 400,
    show: false,
    frame: isMac,
    titleBarStyle: isMac ? 'hiddenInset' : undefined,
    trafficLightPosition: isMac ? { x: 14, y: 16 } : undefined,
    vibrancy: isMac ? 'under-window' : undefined,
    visualEffectState: 'active',
    backgroundColor: isMac ? '#00000000' : '#d9d4f0',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webviewTag: true,
      spellcheck: false,
    },
  });

  win.loadFile(path.join(__dirname, '..', 'renderer', 'index.html'));
  win.once('ready-to-show', () => win.show());

  win.on('enter-full-screen', () => send('window-state', { fullscreen: true }));
  win.on('leave-full-screen', () => send('window-state', { fullscreen: false }));
  win.on('maximize', () => send('window-state', { maximized: true }));
  win.on('unmaximize', () => send('window-state', { maximized: false }));
  win.on('closed', () => { win = null; });

  // Harden every <webview> the UI creates: no preload, no node.
  win.webContents.on('will-attach-webview', (_e, webPreferences, params) => {
    delete webPreferences.preload;
    delete webPreferences.preloadURL;
    webPreferences.nodeIntegration = false;
    webPreferences.nodeIntegrationInSubFrames = false;
    webPreferences.contextIsolation = true;
    webPreferences.sandbox = true;
    params.partition = PARTITION;
  });

  // The shell itself never navigates.
  win.webContents.on('will-navigate', (e) => e.preventDefault());
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
}

/* ---------- Guest pages (webviews) ---------- */

app.on('web-contents-created', (_e, contents) => {
  if (contents.getType() !== 'webview') return;

  // Pages may only open ordinary web pages in new tabs. Local files, data: documents and
  // arbitrary OS protocol handlers are never reachable from web content.
  contents.setWindowOpenHandler(({ url, disposition }) => {
    const admitted = admitOpen(contents);
    if (!admitted) return { action: 'deny' };
    if (WEB_URL.test(url)) {
      send('open-url', { url, background: disposition === 'background-tab' || admitted.burst, openerId: contents.id });
    } else {
      confirmOpenExternal(url);
    }
    return { action: 'deny' };
  });

  // Electron silently cancels navigation when a page's beforeunload handler objects; ask instead.
  contents.on('will-prevent-unload', (e) => {
    if (!win) return e.preventDefault();
    const choice = dialog.showMessageBoxSync(win, {
      type: 'question',
      message: 'Leave this page?',
      detail: 'Changes you made may not be saved.',
      buttons: ['Leave', 'Stay'],
      defaultId: 0,
      cancelId: 1,
    });
    if (choice === 0) e.preventDefault();
  });

  contents.on('context-menu', (_ev, p) => {
    const t = [];
    const newTab = (url, background = true) => send('open-url', { url, background, openerId: contents.id });
    if (WEB_URL.test(p.linkURL)) {
      t.push(
        { label: 'Open Link in New Tab', click: () => newTab(p.linkURL) },
        { label: 'Copy Link', click: () => clipboard.writeText(p.linkURL) },
        { type: 'separator' },
      );
    }
    if (p.mediaType === 'image' && WEB_URL.test(p.srcURL)) {
      t.push(
        { label: 'Open Image in New Tab', click: () => newTab(p.srcURL) },
        { label: 'Copy Image', click: () => contents.copyImageAt(p.x, p.y) },
        { label: 'Copy Image Address', click: () => clipboard.writeText(p.srcURL) },
        { label: 'Save Image As…', click: () => contents.downloadURL(p.srcURL) },
        { type: 'separator' },
      );
    }
    if (p.isEditable) {
      t.push(
        { role: 'undo' }, { role: 'redo' }, { type: 'separator' },
        { role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' },
        { type: 'separator' },
      );
    } else if (p.selectionText && p.selectionText.trim()) {
      const text = p.selectionText.trim();
      const short = text.length > 28 ? `${text.slice(0, 28)}…` : text;
      t.push(
        { role: 'copy' },
        { label: `Search for “${short}”`, click: () => send('search-text', { text }) },
        { type: 'separator' },
      );
    }
    if (!p.linkURL && !p.isEditable && p.mediaType === 'none') {
      t.push(
        { label: 'Back', enabled: contents.navigationHistory.canGoBack(), click: () => contents.navigationHistory.goBack() },
        { label: 'Forward', enabled: contents.navigationHistory.canGoForward(), click: () => contents.navigationHistory.goForward() },
        { label: 'Reload', click: () => contents.reload() },
        { type: 'separator' },
        { label: 'Copy Page URL', click: () => clipboard.writeText(contents.getURL()) },
        { type: 'separator' },
      );
    }
    t.push({ label: 'Inspect Element', click: () => contents.inspectElement(p.x, p.y) });
    Menu.buildFromTemplate(t).popup({ window: win });
  });
});

/* ---------- Session: permissions & downloads ---------- */

function setupSession() {
  const ses = session.fromPartition(PARTITION);
  const autoAllow = new Set(['fullscreen', 'pointerLock', 'clipboard-sanitized-write', 'window-management']);
  const askLabel = {
    media: 'use your camera and microphone',
    geolocation: 'know your location',
    notifications: 'show notifications',
    'clipboard-read': 'read your clipboard',
    midi: 'use your MIDI devices',
    midiSysex: 'use your MIDI devices',
    'display-capture': 'capture your screen',
  };
  const remembered = new Map(); // `${origin}|${permission}` -> boolean, for this run only

  // file:, data: and sandboxed documents all share the opaque origin "null"; never key on it.
  const originOf = (url) => {
    try {
      const { origin } = new URL(url);
      return origin && origin !== 'null' ? origin : null;
    } catch { return null; }
  };

  ses.setPermissionRequestHandler((wc, permission, callback, details) => {
    if (autoAllow.has(permission)) return callback(true);
    if (permission === 'openExternal') {
      confirmOpenExternal(details.externalURL || '');
      return callback(false);
    }
    const label = askLabel[permission];
    if (!label || !win) return callback(false);
    const url = details.requestingUrl || wc.getURL();
    const origin = originOf(url);
    const key = origin && `${origin}|${permission}`;
    if (key && remembered.has(key)) return callback(remembered.get(key));
    const who = origin || (url.startsWith('file:') ? url.slice(0, 120) : 'This page');
    dialog.showMessageBox(win, {
      type: 'question',
      message: `Allow ${who} to ${label}?`,
      buttons: ['Allow', 'Don’t Allow'],
      defaultId: 1,
      cancelId: 1,
    }).then(({ response }) => {
      if (key) remembered.set(key, response === 0); // opaque origins are asked every time
      callback(response === 0);
    });
  });

  // Without a check handler Electron reports every permission as already granted.
  ses.setPermissionCheckHandler((_wc, permission, requestingOrigin) => {
    if (autoAllow.has(permission)) return true;
    const origin = originOf(requestingOrigin);
    return !!origin && remembered.get(`${origin}|${permission}`) === true;
  });
  ses.setDevicePermissionHandler(() => false); // no WebUSB / WebHID / Web Serial

  ses.on('will-download', (_e, item) => {
    const name = item.getFilename();
    item.once('done', (_ev, state) => {
      if (state === 'completed') send('toast', { text: `Downloaded ${name}` });
      else if (state === 'interrupted') send('toast', { text: `Download failed: ${name}` });
    });
  });
}

/* ---------- IPC ---------- */

ipcMain.on('state:load', (e) => {
  try { e.returnValue = JSON.parse(fs.readFileSync(statePath(), 'utf8')); }
  catch { e.returnValue = null; }
});

function writeState(data) {
  const tmp = `${statePath()}.tmp`;
  fs.mkdirSync(path.dirname(tmp), { recursive: true });
  fs.writeFileSync(tmp, JSON.stringify(data));
  fs.renameSync(tmp, statePath());
}
ipcMain.on('state:save', (_e, data) => { try { writeState(data); } catch (err) { console.error('state save failed', err); } });
ipcMain.on('state:save-sync', (e, data) => {
  try { writeState(data); } catch (err) { console.error('state save failed', err); }
  e.returnValue = true;
});

ipcMain.on('clipboard:write', (_e, text) => clipboard.writeText(String(text)));

ipcMain.on('window:control', (_e, action) => {
  if (!win) return;
  if (action === 'close') win.close();
  else if (action === 'minimize') win.minimize();
  else if (action === 'maximize') {
    if (isMac) win.setFullScreen(!win.isFullScreen());
    else if (win.isMaximized()) win.unmaximize();
    else win.maximize();
  }
});

// Hide the native traffic lights together with the sidebar.
ipcMain.on('window:buttons', (_e, visible) => {
  if (isMac && win) win.setWindowButtonVisibility(!!visible);
});

// Native context menu described by the renderer; resolves with the chosen id.
ipcMain.handle('menu:popup', (_e, template) => new Promise((resolve) => {
  let chosen = null;
  const build = (items) => items.map((it) => {
    if (it.type === 'separator') return { type: 'separator' };
    const out = { label: it.label, enabled: it.enabled !== false };
    if (it.checked !== undefined) { out.type = 'checkbox'; out.checked = !!it.checked; }
    if (it.submenu) out.submenu = build(it.submenu);
    else out.click = () => { chosen = it.id; };
    return out;
  });
  const menu = Menu.buildFromTemplate(build(template));
  // 'menu-will-close' fires before click handlers, so resolve on the next tick.
  menu.popup({ window: win, callback: () => setTimeout(() => resolve(chosen), 0) });
}));

// Search suggestions are fetched here so the UI needs no network access of its own.
ipcMain.handle('suggest', async (_e, query) => {
  if (process.env.ARCLA_NO_SUGGEST) return []; // tests must not depend on the network
  try {
    const res = await net.fetch(
      `https://suggestqueries.google.com/complete/search?client=firefox&q=${encodeURIComponent(query)}`,
      { signal: AbortSignal.timeout(2500) },
    );
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data[1]) ? data[1].slice(0, 5).map(String) : [];
  } catch {
    return [];
  }
});

/* ---------- Application menu (owns every keyboard shortcut) ---------- */

function buildMenu() {
  const cmd = (label, accelerator, name, arg) => ({ label, accelerator, click: () => send('cmd', { name, arg }) });
  const template = [
    ...(isMac ? [{ role: 'appMenu' }] : []),
    {
      label: 'File',
      submenu: [
        cmd('New Tab…', 'CmdOrCtrl+T', 'new-tab'),
        cmd('Open Location…', 'CmdOrCtrl+L', 'open-location'),
        cmd('New Space…', undefined, 'new-space'),
        { type: 'separator' },
        cmd('Reopen Closed Tab', 'CmdOrCtrl+Shift+T', 'reopen-tab'),
        cmd('Close Tab', 'CmdOrCtrl+W', 'close-tab'),
        { type: 'separator' },
        isMac ? { role: 'close', accelerator: 'CmdOrCtrl+Shift+W' } : { role: 'quit' },
      ],
    },
    {
      label: 'Edit',
      submenu: [
        { role: 'undo' }, { role: 'redo' }, { type: 'separator' },
        { role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' },
        { type: 'separator' },
        cmd('Copy URL', 'CmdOrCtrl+Shift+C', 'copy-url'),
        cmd('Find…', 'CmdOrCtrl+F', 'find'),
      ],
    },
    {
      label: 'View',
      submenu: [
        cmd('Toggle Sidebar', 'CmdOrCtrl+S', 'toggle-sidebar'),
        { type: 'separator' },
        cmd('Reload Page', 'CmdOrCtrl+R', 'reload'),
        cmd('Force Reload Page', 'CmdOrCtrl+Shift+R', 'hard-reload'),
        { type: 'separator' },
        cmd('Actual Size', 'CmdOrCtrl+0', 'zoom', 0),
        cmd('Zoom In', 'CmdOrCtrl+Plus', 'zoom', 1),
        cmd('Zoom Out', 'CmdOrCtrl+-', 'zoom', -1),
        { type: 'separator' },
        { role: 'togglefullscreen' },
        cmd('Developer Tools', isMac ? 'Alt+Cmd+I' : 'Ctrl+Shift+I', 'devtools'),
        ...(process.argv.includes('--dev') ? [{ label: 'Inspect Browser UI', click: () => win && win.webContents.openDevTools({ mode: 'detach' }) }] : []),
      ],
    },
    {
      label: 'Tabs',
      submenu: [
        cmd('Pin / Unpin Tab', 'CmdOrCtrl+D', 'toggle-pin'),
        cmd('Duplicate Tab', undefined, 'duplicate-tab'),
        { type: 'separator' },
        cmd('Next Tab', 'Ctrl+Tab', 'next-tab'),
        cmd('Previous Tab', 'Ctrl+Shift+Tab', 'prev-tab'),
        cmd('Next Tab (Alt)', 'Alt+CmdOrCtrl+Down', 'next-tab'),
        cmd('Previous Tab (Alt)', 'Alt+CmdOrCtrl+Up', 'prev-tab'),
        { type: 'separator' },
        ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => cmd(`Go to Tab ${n}`, `CmdOrCtrl+${n}`, 'goto-tab', n - 1)),
      ],
    },
    {
      label: 'Spaces',
      submenu: [
        cmd('Next Space', 'Alt+CmdOrCtrl+Right', 'next-space'),
        cmd('Previous Space', 'Alt+CmdOrCtrl+Left', 'prev-space'),
        { type: 'separator' },
        ...[1, 2, 3, 4, 5, 6].map((n) => cmd(`Go to Space ${n}`, `Ctrl+${n}`, 'goto-space', n - 1)),
      ].filter((item) => isMac || !/^Ctrl\+\d$/.test(item.accelerator || '')), // Ctrl+N is "go to tab" off macOS
    },
    {
      label: 'History',
      submenu: [
        cmd('Back', 'CmdOrCtrl+[', 'back'),
        cmd('Forward', 'CmdOrCtrl+]', 'forward'),
        ...(isMac ? [] : [cmd('Back (Alt)', 'Alt+Left', 'back'), cmd('Forward (Alt)', 'Alt+Right', 'forward')]),
      ],
    },
    { role: 'windowMenu' },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

/* ---------- Lifecycle ---------- */

const gotLock = process.env.ARCLA_USER_DATA ? true : app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', (_e, argv) => {
    if (!win) return;
    if (win.isMinimized()) win.restore();
    win.focus();
    const url = argv.find((a) => /^https?:\/\//i.test(a));
    if (url) send('open-url', { url, background: false });
  });

  app.whenReady().then(() => {
    setupSession();
    buildMenu();
    createWindow();
    app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
  });

  app.on('window-all-closed', () => { if (!isMac) app.quit(); });
}
