// End-to-end smoke test: boots the real app against local pages and drives the UI.
// Run with `npm test` (needs a display; on headless Linux: `xvfb-run -a npm test`).
const { _electron: electron } = require('playwright-core');
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const assert = require('assert');

const root = path.join(__dirname, '..');
const out = path.join(__dirname, 'out');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const page = (name, color) => `<!doctype html><meta charset="utf-8"><title>${name}</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><rect width='16' height='16' rx='4' fill='${encodeURIComponent(color)}'/></svg>">
<body style="font:16px system-ui;margin:60px;max-width:640px"><h1>${name}</h1>
<p>Sample page for the ${name} tab. The quick brown fox jumps over the lazy dog.</p>
<p><a href="/Other">A link to another page</a> · <a href="/Popup" target="_blank">Opens a new tab</a></p></body>`;
const colors = ['#e5484d', '#3e63dd', '#30a46c', '#f76b15', '#8e4ec6', '#0091ff', '#111'];

async function main() {
  fs.mkdirSync(out, { recursive: true });
  const server = http.createServer((req, res) => {
    const name = decodeURIComponent(req.url.slice(1)) || 'Home';
    res.setHeader('content-type', 'text/html');
    if (name === 'BadIcon') return res.end('<!doctype html><title>BadIcon</title><link rel="icon" href="file:///etc/hostname">bad icon');
    res.end(page(name, colors[name.length % colors.length]));
  }).listen(0);
  const base = `http://localhost:${server.address().port}`;

  const userData = fs.mkdtempSync(path.join(os.tmpdir(), 'arcla-test-'));
  const tab = (id, name, extra = {}) => ({ id, url: `${base}/${encodeURIComponent(name)}`, title: name, favicon: null, ...extra });
  const tabs = {};
  for (const [id, name] of [['f1', 'Mail'], ['f2', 'Calendar'], ['f3', 'Music'], ['f4', 'Chat'],
    ['p1', 'Design System'], ['p2', 'Roadmap'], ['p3', 'Pull Requests'],
    ['t1', 'Reading List'], ['t2', 'Release Notes'], ['t3', 'Weather'], ['w1', 'Work Docs']]) {
    tabs[id] = tab(id, name, id[0] === 't' || id[0] === 'w' ? {} : { home: `${base}/${encodeURIComponent(name)}` });
  }
  fs.writeFileSync(path.join(userData, 'state.json'), JSON.stringify({
    version: 1, activeSpaceId: 's1', favorites: ['f1', 'f2', 'f3', 'f4'], tabs,
    sidebarWidth: 240, sidebarCollapsed: false, history: [],
    spaces: [
      { id: 's1', name: 'Personal', icon: '', theme: { color: 'lavender', mode: 'light' }, pinned: ['p1', 'p2', 'p3'], tabs: ['t1', 't2', 't3'], activeTabId: 't1' },
      { id: 's2', name: 'Work', icon: '💼', theme: { color: 'sky', mode: 'dark' }, pinned: [], tabs: ['w1'], activeTabId: 'w1' },
    ],
  }));

  const app = await electron.launch({
    executablePath: require('electron'),
    args: [root, '--no-sandbox'],
    env: { ...process.env, ARCLA_USER_DATA: userData, ARCLA_NO_SUGGEST: '1' },
  });
  const errors = [];
  // CI must never hang: say where the run is, and give up loudly if it stalls.
  let current = 'launch';
  const step = (name) => { current = name; console.log(`step ${name}`); };
  const watchdog = setTimeout(() => {
    console.error(`smoke test stalled for 2 minutes during: ${current}`);
    try { app.process().kill('SIGKILL'); } catch { /* already gone */ }
    process.exit(1);
  }, 120000);
  try {
    const win = await app.firstWindow();
    win.on('pageerror', (e) => errors.push(String(e)));
    win.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    await win.waitForSelector('#tabs .row');
    const shot = (name) => win.screenshot({ path: path.join(out, `${name}.png`) });
    // Neither of these Playwright calls has a timeout of its own; give them one so a stuck
    // main process or renderer fails the step instead of hanging the run.
    const within = (label, promise) => Promise.race([promise, sleep(20000).then(() => { throw new Error(`${label} did not return within 20s`); })]);
    const menu = (name, arg) => within(`menu command ${name} (main process)`,
      app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('cmd', p), { name, arg }));
    const press = (key) => within(`key press ${key} (renderer)`, win.keyboard.press(key));
    const count = (sel) => win.locator(sel).count();
    const urlText = () => win.locator('#url-text').textContent();
    const waitTitle = (t) => win.waitForFunction((x) => document.querySelector('#tabs .row.active .title, #pinned .row.active .title')?.textContent === x, t);

    // 1. Restores the saved session and loads only the active tab.
    step('1. Restores the saved session and loads only the active tab');
    await waitTitle('Reading List');
    assert.equal(await count('#favorites .tile'), 4);
    assert.equal(await count('#pinned .row'), 3);
    assert.equal(await count('#tabs .row'), 3);
    assert.equal(await count('webview'), 1);
    assert.match(await urlText(), /^localhost:\d+$/);
    await win.waitForSelector('#tabs .row.active .fav img');
    await sleep(400);
    await shot('01-main');

    // 2. Clicking a pinned tab loads it lazily.
    step('2. Clicking a pinned tab loads it lazily');
    await win.click('#pinned .row:nth-child(2)');
    await waitTitle('Roadmap');
    assert.equal(await count('webview'), 2);

    // 3. Command bar: new tab by URL.
    step('3. Command bar: new tab by URL');
    await menu('new-tab');
    await win.waitForSelector('#cmd-backdrop:not([hidden])');
    await win.fill('#cmd-input', `${base}/Fresh`);
    await sleep(100);
    await shot('02-command-bar');
    await press('Enter');
    await waitTitle('Fresh');
    assert.equal(await count('#tabs .row'), 4);
    assert.equal(await win.locator('#tabs .row').first().locator('.title').textContent(), 'Fresh');

    // 4. Command bar: search text resolves to a search URL; typed title finds an open tab.
    step('4. Command bar: search text resolves to a search URL; typed title finds an open tab');
    await menu('new-tab');
    await win.fill('#cmd-input', 'weath');
    await win.waitForSelector('.cmd-item:has-text("Switch to Tab")');
    assert.match(await win.locator('.cmd-item').first().textContent(), /Search Google/);
    await press('ArrowDown');
    await press('Enter');
    await waitTitle('Weather');
    await win.waitForSelector('#tabs .row.active .fav img'); // page actually loaded

    // 5. Edit-URL mode navigates the current tab in place.
    step('5. Edit-URL mode navigates the current tab in place');
    await menu('open-location');
    assert.equal(await win.inputValue('#cmd-input'), `${base}/Weather`);
    await win.fill('#cmd-input', `${base}/Forecast`);
    await press('Enter');
    await waitTitle('Forecast');
    assert.equal(await count('#tabs .row'), 4);
    await win.waitForFunction(() => !document.querySelector('#btn-back').disabled);

    // 6. Pin / unpin, close, reopen.
    step('6. Pin / unpin, close, reopen');
    await menu('toggle-pin');
    await win.waitForFunction(() => document.querySelectorAll('#pinned .row').length === 4);
    await menu('toggle-pin');
    await win.waitForFunction(() => document.querySelectorAll('#pinned .row').length === 3);
    await menu('close-tab');
    await win.waitForFunction(() => document.querySelectorAll('#tabs .row').length === 3);
    await menu('reopen-tab');
    await waitTitle('Forecast');

    // 7. (Keyboard accelerators live in the native app menu; Playwright's synthetic keys bypass it.)

    // 8. Drag a tab into the pinned section, with a sidebar redraw landing mid-press
    step('8. Drag a tab into the pinned section, with a sidebar redraw landing mid-press');
    //    (as when a page finishes loading); the redraw must not cancel the drag.
    const center = (sel, text) => win.evaluate(([q, t]) => {
      const el = [...document.querySelectorAll(q)].find((e) => !t || e.textContent.includes(t));
      const b = el.getBoundingClientRect();
      return [b.x + b.width / 2, b.y + b.height / 2];
    }, [sel, text]);
    const [sx, sy] = await center('#tabs .row', 'Release Notes');
    const [px, py] = await center('#pinned .row');
    await win.mouse.move(sx, sy);
    await win.mouse.down();
    await win.evaluate(() => { render(); return new Promise((r) => setTimeout(r, 50)); });
    await win.mouse.move(px, py - 6, { steps: 6 });
    await win.mouse.up();
    await win.waitForFunction(() => document.querySelectorAll('#pinned .row').length === 4);

    //    The same for a plain click.
    const [cx, cy] = await center('#tabs .row', 'Reading List');
    await win.mouse.move(cx, cy);
    await win.mouse.down();
    await win.evaluate(() => { render(); return new Promise((r) => setTimeout(r, 50)); });
    await win.mouse.up();
    await waitTitle('Reading List');
    await win.click('#tabs .row:has-text("Forecast")');
    await waitTitle('Forecast');

    // 9. Spaces: switch, theme changes, per-space tabs.
    step('9. Spaces: switch, theme changes, per-space tabs');
    await win.click('.space-dot:nth-child(2)');
    await waitTitle('Work Docs');
    assert.equal(await win.evaluate(() => document.documentElement.dataset.mode), 'dark');
    assert.equal(await count('#favorites .tile'), 4);
    await sleep(500);
    await shot('03-dark-space');
    await menu('prev-space');
    await win.waitForFunction(() => document.querySelector('#space-name').textContent === 'Personal');

    // 10. Space editor + collapsed sidebar.
    step('10. Space editor + collapsed sidebar');
    await win.click('#space-head', { button: 'left', clickCount: 2 });
    await win.waitForSelector('#popover:not([hidden])');
    await win.click('[data-color="peach"]');
    await sleep(300);
    await shot('04-space-editor');
    await press('Escape');
    await menu('toggle-sidebar');
    await sleep(400);
    await shot('05-sidebar-hidden');
    await win.mouse.move(2, 300);
    await win.waitForSelector('body.sb-peek');
    await sleep(350);
    await shot('06-sidebar-peek');
    await menu('toggle-sidebar');

    // 11. Failed loads show the error page.
    step('11. Failed loads show the error page');
    await menu('open-location');
    await win.fill('#cmd-input', 'http://localhost:1/');
    await press('Enter');
    await win.waitForSelector('#error:not([hidden])');
    await shot('07-error');

    // 12. Retry targets the page that failed, and the pill names it.
    step('12. Retry targets the page that failed, and the pill names it');
    assert.equal(await urlText(), 'localhost:1');
    assert.equal(await win.evaluate(() => rt[activeTab().id].error.url), 'http://localhost:1/');
    assert.match(await win.evaluate(() => activeTab().url), /\/Forecast$/); // still the committed page

    // 13. Web content can't open local files or OS handlers, read ungranted permissions,
    step('13. Web content can\'t open local files or OS handlers, read ungranted permissions,');
    //     or make the browser UI fetch a file: favicon.
    await win.click('#tabs .row:has-text("Reading List")');
    await waitTitle('Reading List');
    await win.waitForFunction(() => rt[activeTab().id].wcId);
    const before = await count('#tabs .row');
    const perm = await win.evaluate(() => activeView().executeJavaScript(
      "window.open('file:///etc/passwd'); window.open('data:text/html,x'); window.open('vscode://x'); window.open('/BadIcon'); Notification.permission", true));
    assert.notEqual(perm, 'granted');
    await win.waitForSelector('#tabs .row:has-text("BadIcon")');
    assert.equal(await count('#tabs .row'), before + 1);
    // Fourth popup in one burst, so it must not have taken focus.
    assert.equal(await win.locator('#tabs .row.active .title').textContent(), 'Reading List');
    await win.click('#tabs .row:has-text("BadIcon")');
    await waitTitle('BadIcon');
    await sleep(500);
    assert.equal(await win.evaluate(() => activeTab().favicon), null);

    // 14. Popups from a hidden tab open in the background.
    step('14. Popups from a hidden tab open in the background');
    await win.evaluate(() => views.get(activeSpace().tabs.find((id) => state.tabs[id].title === 'Reading List')).executeJavaScript("window.open('/Sneaky')", true));
    await win.waitForSelector('#tabs .row:has-text("Sneaky")');
    assert.equal(await win.locator('#tabs .row.active .title').textContent(), 'BadIcon');

    // 15. A new tab to a dead host shows the error instead of vanishing.
    step('15. A new tab to a dead host shows the error instead of vanishing');
    await menu('new-tab');
    await win.fill('#cmd-input', 'http://localhost:1/dead');
    await press('Enter');
    await win.waitForSelector('#error:not([hidden])');
    assert.equal(await count('#tabs .row'), before + 3);

    // 16. State is persisted.
    step('16. State is persisted');
    await sleep(700);
    const saved = JSON.parse(fs.readFileSync(path.join(userData, 'state.json'), 'utf8'));
    assert.equal(saved.spaces[0].theme.color, 'peach');
    assert.equal(saved.spaces[0].pinned.length, 4);
    assert.ok(saved.history.some((h) => h.url.endsWith('/Forecast')));

    assert.deepEqual(errors, []);
    console.log('smoke test passed; screenshots in test/out');
  } catch (err) {
    // Say what the app looked like when it went wrong.
    const probe = (label, p) => Promise.race([p, sleep(5000).then(() => 'no answer in 5s')]).then((v) => console.error(`${label}:`, v), (e) => console.error(`${label}: ${e.message}`));
    const win = app.windows()[0];
    await probe('main process', app.evaluate(({ BrowserWindow, webContents }) => ({
      windows: BrowserWindow.getAllWindows().length,
      contents: webContents.getAllWebContents().map((w) => `${w.getType()} ${w.getURL().slice(0, 60)}`),
    })));
    if (win) {
      await probe('renderer', win.evaluate(() => ({
        active: activeTab() && { url: activeTab().url, title: activeTab().title, rt: rt[activeTab().id] },
        commandBar: !document.querySelector('#cmd-backdrop').hidden,
        input: document.querySelector('#cmd-input').value,
        tabs: [...document.querySelectorAll('#tabs .row .title')].map((e) => e.textContent),
      })).then(JSON.stringify));
      await probe('screenshot', win.screenshot({ path: path.join(out, 'failure.png'), timeout: 5000 }).then(() => 'saved test/out/failure.png'));
    }
    throw err;
  } finally {
    step('shutdown');
    await Promise.race([app.close().catch(() => {}), sleep(10000).then(() => { try { app.process().kill('SIGKILL'); } catch { /* already gone */ } })]);
    clearTimeout(watchdog);
    server.close();
    fs.rmSync(userData, { recursive: true, force: true });
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
