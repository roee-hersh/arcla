/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

/* Import from Arc: reading Arc's data (docs/firefox-design.md, "Import from Arc"). arcla.js asks this module
 * what Arc has and builds the spaces itself.
 *
 * Arc keeps its sidebar in StorableSidebar.json beside a Chromium "User Data" folder:
 *   Windows  %LOCALAPPDATA%\Packages\TheBrowserCompany.Arc_<hash>\LocalCache\Local\Arc
 *   macOS    ~/Library/Application Support/Arc
 * The way the sidebar file is read follows Firefox's own ArcMigrationUtils.sys.mjs (Firefox 162 and later,
 * MPL-2.0, like this file); Firefox makes bookmarks of it, Arcla makes spaces. History and passwords go
 * through Firefox's Chromium importer, pointed at Arc's folder. Firefox does not import cookies from
 * Chromium browsers, so that part is here, using Firefox's own decryption of Chromium passwords (cookies
 * are encrypted the same way).
 *
 * Arc's files are only ever read. Its databases are copied to a temporary file before they are opened. */

const lazy = {};
ChromeUtils.defineESModuleGetters(lazy, {
  AppConstants: "resource://gre/modules/AppConstants.sys.mjs",
  ChromeMigrationUtils: "moz-src:///browser/components/migration/ChromeMigrationUtils.sys.mjs",
  MigrationUtils: "moz-src:///browser/components/migration/MigrationUtils.sys.mjs",
  Sqlite: "resource://gre/modules/Sqlite.sys.mjs",
});

const MAX_DEPTH = 32;
const DEFAULT_PROFILE = "Default";
// Arc's own hidden profile, not one the user made.
const SYSTEM_PROFILE = "__ARC_SYSTEM_PROFILE";
// Only these are brought over as tabs; arc:// pages and the like have no meaning outside Arc.
const TAB_PROTOCOLS = new Set(["http:", "https:"]);
// Arc's built-in space icons, by name, as the nearest emoji.
const ICONS = { planet: "🪐", briefcase: "💼", book: "📖", code: "💻", star: "⭐", heart: "❤️", house: "🏠", home: "🏠" };
const STATE_FILE = "arcla-arc-import.json";
// Chromium counts time in microseconds from 1601-01-01.
const CHROMIUM_EPOCH_MS = 11644473600000;
// The longest a cookie may live in Firefox (and in Chromium): 400 days.
const MAX_COOKIE_MS = 400 * 24 * 3600 * 1000;

/* ---------- Where Arc is ---------- */

/* Arc's folder: { root, sidebar, userData }, each path null when that part is missing, or null when there is
 * no Arc. The pref arcla.arc.folder names another folder laid out like Arc's (tests use it). */
export async function findArc() {
  const roots = [];
  const override = Services.prefs.getStringPref("arcla.arc.folder", "");
  if (override) {
    roots.push(override);
  } else if (lazy.AppConstants.platform == "win") {
    try {
      const packages = PathUtils.join(Services.dirsvc.get("LocalAppData", Ci.nsIFile).path, "Packages");
      for (const child of await IOUtils.getChildren(packages, { ignoreAbsent: true })) {
        // The part after the underscore is a hash of the publisher.
        if (PathUtils.filename(child).startsWith("TheBrowserCompany.Arc_")) {
          roots.push(PathUtils.join(child, "LocalCache", "Local", "Arc"));
        }
      }
    } catch (e) {
      console.error("Arcla: could not look for Arc", e);
    }
  } else if (lazy.AppConstants.platform == "macosx") {
    roots.push(PathUtils.join(Services.dirsvc.get("ULibDir", Ci.nsIFile).path, "Application Support", "Arc"));
  }
  for (const root of roots) {
    const sidebar = PathUtils.join(root, "StorableSidebar.json");
    const userData = PathUtils.join(root, "User Data");
    const [hasSidebar, hasData] = await Promise.all([IOUtils.exists(sidebar), IOUtils.exists(userData)]);
    if (hasSidebar || hasData) {
      return { root, sidebar: hasSidebar ? sidebar : null, userData: hasData ? userData : null };
    }
  }
  return null;
}

/* Firefox 161's Chromium importer finds each browser's folder by name in a fixed list, and its Windows
 * password decryption asks for it the same way. Teach it "Arc". */
const originalGetDataPath = lazy.ChromeMigrationUtils.getDataPath;
if (!originalGetDataPath.arcla) {
  const getDataPath = async function (name = "Chrome") {
    if (name == "Arc") {
      return (await findArc())?.userData ?? null;
    }
    return originalGetDataPath.call(this, name);
  };
  getDataPath.arcla = true;
  lazy.ChromeMigrationUtils.getDataPath = getDataPath;
}

/* ---------- The sidebar file ---------- */

/* Arc writes Swift dictionaries as flat lists: [key, value, key, value, ...]. */
function pairs(list) {
  const out = [];
  if (Array.isArray(list)) {
    for (let i = 0; i + 1 < list.length; i += 2) {
      out.push([list[i], list[i + 1]]);
    }
  }
  return out;
}

const text = v => (typeof v == "string" ? v.trim() : "");

/* The Chromium profile folder an Arc profile marker names: { default: ... } or
 * { custom: { _0: { directoryBasename } } }. */
function profileOf(marker) {
  const dir = marker?.custom?._0?.directoryBasename;
  return typeof dir == "string" && /^[^/\\]+$/.test(dir) && dir != "." && dir != ".." ? dir : DEFAULT_PROFILE;
}

/* "pinned" / "unpinned", written as a string, or (older Arc) as an object { pinned: {} }. */
function markerName(key) {
  return typeof key == "string" ? key : key && typeof key == "object" ? Object.keys(key)[0] || "" : "";
}

export function tabURL(url) {
  if (typeof url != "string") {
    return null;
  }
  try {
    const parsed = new URL(url.trim());
    return TAB_PROTOCOLS.has(parsed.protocol) ? parsed.href : null;
  } catch (e) {
    return null;
  }
}

function spaceIcon(iconType) {
  const emoji = iconType?.emoji_v2 ?? iconType?.emoji;
  if (typeof emoji == "string" && emoji.trim()) {
    return emoji.trim().slice(0, 8);
  }
  if (Number.isInteger(emoji) && emoji > 0 && emoji <= 0x10ffff) {
    return String.fromCodePoint(emoji);
  }
  return ICONS[iconType?.icon] || "";
}

/* The space's colour as [r, g, b] (0-255), and whether Arc draws it dark. Arc keeps colours as 0-1 numbers
 * that can fall outside that range (extended sRGB). */
function spaceLook(customInfo) {
  const theme = customInfo?.windowTheme;
  const background = theme?.background?.single?._0;
  const style = background?.style?.color?._0;
  const c =
    style?.blendedSingleColor?._0?.color ?? style?.blendedGradient?._0?.baseColors?.[0] ?? theme?.primaryColorPalette?.midTone;
  let rgb = null;
  if (c && ["red", "green", "blue"].every(k => typeof c[k] == "number" && Number.isFinite(c[k]))) {
    rgb = ["red", "green", "blue"].map(k => Math.round(Math.min(1, Math.max(0, c[k])) * 255));
  }
  return { rgb, dark: background?.contentOverBackgroundAppearance == "dark" };
}

/* What Arc's sidebar holds, as Arcla will build it:
 *   { readable, spaces: [{ arcId, title, icon, rgb, dark, profile, pinned: [Item], unpinned: [Item] }],
 *     favorites: [{ arcId, url, title, profile }], left: { other } }
 * Item: { type: "tab", arcId, url, title } | { type: "folder", arcId, title, items: [Item] }
 *     | { type: "split", arcId, tabs: [tab, tab] }
 * `left.other` counts what cannot come over (easels, notes, arc:// pages). */
export function parseSidebar(json) {
  const plan = { readable: false, spaces: [], favorites: [], left: { other: 0 } };
  const containers = json?.sidebar?.containers;
  if (!Array.isArray(containers)) {
    return plan;
  }
  for (const [kind, container] of pairs(containers)) {
    // The `global` entry is the main sidebar; `littleBrowser` ones are Little Arc windows.
    if (!kind?.global || !container || typeof container != "object" || !Array.isArray(container.items)) {
      continue;
    }
    plan.readable = true;
    const items = new Map();
    for (const [, item] of pairs(container.items)) {
      if (item && typeof item == "object" && typeof item.id == "string" && item.id) {
        items.set(item.id, item);
      }
    }
    const childrenOf = parentId => {
      const parent = items.get(parentId);
      const listed = Array.isArray(parent?.childrenIds) ? parent.childrenIds.map(id => items.get(id)).filter(Boolean) : [];
      return listed.length ? listed : [...items.values()].filter(i => i.parentID === parentId);
    };
    const convert = (parentId, depth, seen) => {
      const out = [];
      if (depth > MAX_DEPTH) {
        return out;
      }
      for (const item of childrenOf(parentId)) {
        if (seen.has(item.id)) {
          continue;
        }
        seen.add(item.id);
        const data = item.data && typeof item.data == "object" ? item.data : {};
        if (data.tab) {
          const url = tabURL(data.tab.savedURL) || tabURL(data.tab.currentURL);
          if (url) {
            out.push({ type: "tab", arcId: item.id, url, title: (text(item.title) || text(data.tab.savedTitle) || url).slice(0, 500) });
          } else {
            plan.left.other++;
          }
        } else if (data.list) {
          out.push({ type: "folder", arcId: item.id, title: (text(item.title) || "Folder").slice(0, 200), items: convert(item.id, depth + 1, seen) });
        } else if (data.splitView) {
          const tabs = flatten(convert(item.id, depth + 1, seen));
          if (tabs.length >= 2) {
            // Firefox's split view holds two tabs; the rest of a larger Arc split follow it as rows.
            out.push({ type: "split", arcId: item.id, tabs: tabs.slice(0, 2) }, ...tabs.slice(2));
          } else {
            out.push(...tabs);
          }
        } else {
          plan.left.other++;
        }
      }
      return out;
    };
    const seen = new Set();

    // Favorites are kept per Arc profile; Arcla has one set, shared by every space.
    const urls = new Set();
    for (const [marker, id] of pairs(container.topAppsContainerIDs)) {
      if (typeof id != "string") {
        continue;
      }
      for (const tab of flatten(convert(id, 0, seen))) {
        if (!urls.has(tab.url)) {
          urls.add(tab.url);
          plan.favorites.push({ ...tab, profile: profileOf(marker) });
        }
      }
    }

    for (const [, space] of pairs(container.spaces)) {
      if (!space || typeof space != "object" || typeof space.id != "string" || !space.id) {
        continue;
      }
      const ids = {};
      for (const [key, id] of [...pairs(space.containerIDs), ...pairs(space.newContainerIDs)]) {
        const name = markerName(key);
        if ((name == "pinned" || name == "unpinned") && typeof id == "string" && !ids[name]) {
          ids[name] = id;
        }
      }
      const { rgb, dark } = spaceLook(space.customInfo);
      plan.spaces.push({
        arcId: space.id,
        title: (text(space.title) || `Space ${plan.spaces.length + 1}`).slice(0, 40),
        icon: spaceIcon(space.customInfo?.iconType),
        rgb,
        dark,
        profile: profileOf(space.profile),
        pinned: ids.pinned ? convert(ids.pinned, 0, seen) : [],
        unpinned: ids.unpinned ? convert(ids.unpinned, 0, seen) : [],
      });
    }
    break;
  }
  return plan;
}

function flatten(items) {
  return items.flatMap(i => (i.type == "folder" ? flatten(i.items) : i.type == "split" ? i.tabs : [i]));
}

/* How many tabs, folders and splits a list of items holds. */
export function countItems(items) {
  const n = { tabs: 0, folders: 0, splits: 0 };
  const walk = list => {
    for (const i of list) {
      if (i.type == "tab") {
        n.tabs++;
      } else if (i.type == "split") {
        n.splits++;
        n.tabs += i.tabs.length;
      } else {
        n.folders++;
        walk(i.items);
      }
    }
  };
  walk(items);
  return n;
}

export async function readSidebar(path) {
  // The file is Arc's alone: read it, never write it. A file of tens of megabytes is far beyond any real
  // sidebar; refuse it rather than hold it all.
  const info = await IOUtils.stat(path);
  if (info.size > 64 * 1024 * 1024) {
    throw new Error("StorableSidebar.json is too large");
  }
  return parseSidebar(await IOUtils.readJSON(path));
}

/* The Arc profiles that hold browser data: their folder names. */
export async function arcProfiles(userData) {
  const out = [];
  try {
    const state = JSON.parse(await IOUtils.readUTF8(PathUtils.join(userData, "Local State")));
    for (const id of Object.keys(state?.profile?.info_cache || {})) {
      if (id != SYSTEM_PROFILE && /^[^/\\]+$/.test(id) && id != "." && id != "..") {
        out.push(id);
      }
    }
  } catch (e) {
    // No Local State: Arc's first profile is still where it always is.
  }
  if (!out.length && (await IOUtils.exists(PathUtils.join(userData, DEFAULT_PROFILE)))) {
    out.push(DEFAULT_PROFILE);
  }
  return out;
}

/* ---------- History and passwords: Firefox's Chromium importer ---------- */

let ArcMigrator = null;
function migrator() {
  if (!ArcMigrator) {
    const { ChromeProfileMigrator } = ChromeUtils.importESModule(
      "moz-src:///browser/components/migration/ChromeProfileMigrator.sys.mjs"
    );
    ArcMigrator = class extends ChromeProfileMigrator {
      static get key() {
        return "arc";
      }
      _chromeUserDataPathSuffix = "Arc";
      _keychainServiceName = "Arc Safe Storage";
      _keychainAccountName = "Arc";
    };
  }
  return new ArcMigrator();
}

/* Import history and/or passwords of one Arc profile. `what` is { history, passwords }. Resolves to
 * { history, passwords }, each the number imported, or null when that part failed. */
export async function importBrowserData(profile, what) {
  const types = lazy.MigrationUtils.resourceTypes;
  const m = migrator();
  const resources = await m.getResources({ id: profile, name: profile });
  let items = 0;
  if (what.history && resources.some(r => r.type == types.HISTORY)) {
    items |= types.HISTORY;
  }
  if (what.passwords && resources.some(r => r.type == types.PASSWORDS)) {
    items |= types.PASSWORDS;
  }
  const result = { history: what.history ? 0 : null, passwords: what.passwords ? 0 : null };
  if (!items) {
    return result;
  }
  const ok = {};
  await m.migrate(items, false, { id: profile, name: profile }, (type, success) => {
    ok[type] = success;
  });
  const q = lazy.MigrationUtils._importQuantities || {};
  if (items & types.HISTORY) {
    result.history = ok[types.HISTORY] ? q.history || 0 : null;
  }
  if (items & types.PASSWORDS) {
    result.passwords = ok[types.PASSWORDS] ? q.logins || 0 : null;
  }
  return result;
}

/* ---------- Site icons ----------
 * The tabs come over unloaded, so without these they would all show the same globe until clicked. Arc keeps
 * each page's icon in its profile's Favicons database (as PNG). */

const PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

/* { pageURL or origin: "data:image/png;base64,..." } for the given pages, from the given Arc profiles. */
export async function readIcons(userData, profiles, urls) {
  const want = new Set(urls);
  const origins = new Set();
  for (const u of want) {
    try {
      origins.add(new URL(u).origin);
    } catch (e) {}
  }
  const icons = {};
  for (const profile of profiles) {
    const path = PathUtils.join(userData, profile, "Favicons");
    if (!(await IOUtils.exists(path))) {
      continue;
    }
    let tmp;
    let db;
    try {
      tmp = await copyOut(path);
      db = await lazy.Sqlite.openConnection({ path: tmp }); // our own copy; a log beside it needs writing to be read
      // The bitmap nearest 32 pixels for each page (16 and 32 are the usual sizes).
      const rows = await db.execute(
        `SELECT m.page_url AS page, b.image_data AS data, b.width AS width
         FROM icon_mapping m JOIN favicon_bitmaps b ON b.icon_id = m.icon_id
         WHERE b.width BETWEEN 1 AND 128 AND length(b.image_data) < 65536
         ORDER BY abs(b.width - 32), b.last_updated DESC`
      );
      for (const row of rows) {
        const page = row.getResultByName("page");
        let key = want.has(page) ? page : null;
        if (!key) {
          try {
            const origin = new URL(page).origin;
            key = origins.has(origin) ? origin : null;
          } catch (e) {}
        }
        if (!key || icons[key]) {
          continue;
        }
        const data = row.getResultByName("data");
        if (!data || data.length < 8 || PNG.some((b, i) => data[i] != b)) {
          continue;
        }
        let binary = "";
        for (let i = 0; i < data.length; i += 0x8000) {
          binary += String.fromCharCode(...data.slice(i, i + 0x8000));
        }
        icons[key] = "data:image/png;base64," + btoa(binary);
      }
    } catch (e) {
      console.warn("Arcla: Arc's site icons could not be read", profile, e);
    } finally {
      await db?.close().catch(() => {});
      if (tmp) {
        await removeCopy(tmp);
      }
    }
  }
  return icons;
}

/* ---------- Cookies ---------- */

export class ArcBusyError extends Error {}

/* Copies one of Arc's databases to a temporary file, so it is never opened where it is. Arc keeps its cookie
 * file locked on Windows while it runs: that is an ArcBusyError. */
async function copyOut(path) {
  const tmp = await IOUtils.createUniqueFile(PathUtils.tempDir, "arcla-arc.sqlite", 0o600);
  try {
    await IOUtils.copy(path, tmp);
    // What Arc has written but not yet folded into the file is in its write-ahead log or journal.
    for (const end of ["-wal", "-journal"]) {
      if (await IOUtils.exists(path + end)) {
        await IOUtils.copy(path + end, tmp + end);
      }
    }
  } catch (e) {
    await removeCopy(tmp);
    throw new ArcBusyError(String(e));
  }
  return tmp;
}

async function removeCopy(tmp) {
  for (const end of ["", "-wal", "-journal", "-shm"]) {
    await IOUtils.remove(tmp + end, { ignoreAbsent: true });
  }
}

/* A decrypter for this platform's Chromium cookie values, or null where there is none (Linux: values are
 * taken only when Arc left them unencrypted). */
async function cookieDecrypter() {
  const platform = lazy.AppConstants.platform;
  if (platform == "win") {
    const { ChromeWindowsLoginCrypto } = ChromeUtils.importESModule(
      "moz-src:///browser/components/migration/ChromeWindowsLoginCrypto.sys.mjs"
    );
    const c = new ChromeWindowsLoginCrypto("Arc");
    return {
      async decrypt(bytes) {
        const head = String.fromCharCode(...bytes.slice(0, 3));
        if (head == "v10") {
          // AES-256-GCM: a 12-byte nonce, then the ciphertext and its tag.
          const key = await c._keyPromise;
          return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes.slice(3, 15) }, key, bytes.slice(15)));
        }
        if (head == "v20") {
          // Chrome's app-bound encryption: only the browser itself can read these.
          throw Object.assign(new Error("app-bound"), { appBound: true });
        }
        return new TextEncoder().encode(await c._decryptUnversioned(String.fromCharCode(...bytes)));
      },
      finalize: () => c.finalize(),
    };
  }
  if (platform == "macosx") {
    const { ChromeMacOSLoginCrypto } = ChromeUtils.importESModule(
      "moz-src:///browser/components/migration/ChromeMacOSLoginCrypto.sys.mjs"
    );
    const c = new ChromeMacOSLoginCrypto("Arc Safe Storage", "Arc");
    return {
      async decrypt(bytes) {
        if (String.fromCharCode(...bytes.slice(0, 3)) != "v10") {
          throw new Error("Unknown encryption version");
        }
        // AES-128-CBC with Chromium's fixed IV of sixteen spaces.
        const key = await c._keyPromise;
        return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-CBC", iv: new Uint8Array(16).fill(0x20) }, key, bytes.slice(3)));
      },
      finalize() {},
    };
  }
  return null;
}

/* Brings one Arc profile's cookies into Arcla. A cookie Arcla already has is left as it is. Resolves to
 * { added, kept, unreadable, appBound }. Throws ArcBusyError when Arc holds the file. */
export async function importCookies(userData, profile) {
  let path = PathUtils.join(userData, profile, "Network", "Cookies");
  if (!(await IOUtils.exists(path))) {
    path = PathUtils.join(userData, profile, "Cookies");
    if (!(await IOUtils.exists(path))) {
      return { added: 0, kept: 0, unreadable: 0, appBound: 0 };
    }
  }
  const tmp = await copyOut(path);
  const out = { added: 0, kept: 0, unreadable: 0, appBound: 0 };
  let db;
  let decrypter;
  try {
    db = await lazy.Sqlite.openConnection({ path: tmp }); // our own copy; a log beside it needs writing to be read
    const columns = new Set((await db.execute("SELECT name FROM pragma_table_info('cookies')")).map(r => r.getResultByName("name")));
    let version = 0;
    try {
      version = parseInt((await db.execute("SELECT value FROM meta WHERE key = 'version'"))[0]?.getResultByName("value"), 10) || 0;
    } catch (e) {}
    const optional = ["samesite", "source_scheme", "top_frame_site_key"].map(c => (columns.has(c) ? c : `NULL AS ${c}`));
    const rows = await db.execute(
      `SELECT host_key, name, value, encrypted_value, path, expires_utc, is_secure, is_httponly, is_persistent, ${optional.join(", ")}
       FROM cookies`
    );
    const now = Date.now();
    const decoder = new TextDecoder();
    for (const [i, row] of rows.entries()) {
      if (i % 200 == 199) {
        await new Promise(resolve => Services.tm.dispatchToMainThread(resolve));
      }
      const get = name => row.getResultByName(name);
      const host = String(get("host_key") || "");
      const name = String(get("name") ?? "");
      const cookiePath = String(get("path") || "/");
      // Partitioned cookies belong to one site embedded in another; Arcla leaves them.
      if (!host || get("top_frame_site_key")) {
        continue;
      }
      const persistent = !!get("is_persistent");
      const expiresUtc = Number(get("expires_utc") || 0);
      let expiry = persistent ? expiresUtc / 1000 - CHROMIUM_EPOCH_MS : now + MAX_COOKIE_MS;
      if (persistent && expiry <= now) {
        continue;
      }
      expiry = Math.min(expiry, now + MAX_COOKIE_MS);
      let value = String(get("value") ?? "");
      const encrypted = get("encrypted_value");
      if (encrypted?.length) {
        try {
          if (decrypter === undefined) {
            decrypter = await cookieDecrypter();
          }
          if (!decrypter) {
            out.unreadable++;
            continue;
          }
          let bytes = await decrypter.decrypt(new Uint8Array(encrypted));
          // From version 24 Chromium puts a SHA-256 of the host before the value.
          if (version >= 24) {
            bytes = bytes.slice(32);
          }
          value = decoder.decode(bytes);
        } catch (e) {
          if (e.appBound) {
            out.appBound++;
          } else {
            out.unreadable++;
          }
          continue;
        }
      }
      if (Services.cookies.cookieExists(host, cookiePath, name, {})) {
        out.kept++;
        continue;
      }
      const sameSite = { 0: Ci.nsICookie.SAMESITE_NONE, 1: Ci.nsICookie.SAMESITE_LAX, 2: Ci.nsICookie.SAMESITE_STRICT }[get("samesite")] ?? Ci.nsICookie.SAMESITE_UNSET;
      const scheme = { 1: Ci.nsICookie.SCHEME_HTTP, 2: Ci.nsICookie.SCHEME_HTTPS }[get("source_scheme")] ?? (get("is_secure") ? Ci.nsICookie.SCHEME_HTTPS : Ci.nsICookie.SCHEME_HTTP | Ci.nsICookie.SCHEME_HTTPS);
      try {
        const v = Services.cookies.add(host, cookiePath, name, value, !!get("is_secure"), !!get("is_httponly"), !persistent, Math.round(expiry), {}, sameSite, scheme);
        if (v?.result === undefined || v.result == Ci.nsICookieValidation.eOK) {
          out.added++;
        } else {
          out.unreadable++;
        }
      } catch (e) {
        out.unreadable++;
      }
    }
  } finally {
    decrypter?.finalize();
    await db?.close().catch(() => {});
    await removeCopy(tmp);
  }
  return out;
}

/* ---------- What was imported before ----------
 * { date, ids: [Arc ids brought over or chosen to leave], spaces: { arcSpaceId: arclaSpaceId },
 *   folders: { arcFolderId: tabGroupId } }, in the profile folder. */

function statePath() {
  return PathUtils.join(PathUtils.profileDir, STATE_FILE);
}

export async function loadState() {
  try {
    const s = await IOUtils.readJSON(statePath());
    return {
      date: typeof s.date == "number" ? s.date : 0,
      ids: new Set(Array.isArray(s.ids) ? s.ids.filter(i => typeof i == "string") : []),
      spaces: s.spaces && typeof s.spaces == "object" ? s.spaces : {},
      folders: s.folders && typeof s.folders == "object" ? s.folders : {},
    };
  } catch (e) {
    return null;
  }
}

export async function saveState(state) {
  await IOUtils.writeJSON(
    statePath(),
    { date: state.date, ids: [...state.ids], spaces: state.spaces, folders: state.folders },
    { tmpPath: statePath() + ".tmp" }
  );
}
