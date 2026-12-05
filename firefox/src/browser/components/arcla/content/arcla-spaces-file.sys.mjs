/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

/* Export Spaces and Import Spaces (issue #88; docs/firefox-design.md, "Spaces file"): the file's format.
 * arcla.js gathers what to write (the same picture of the window Sync uses) and builds what is read with the
 * Import from Arc code, so this module only turns one into the other and checks what it reads.
 *
 * The file holds names, settings, addresses and titles. Never cookies, passwords, history or tokens. */

export const FORMAT = "arcla-spaces";
export const VERSION = 1;
// Far more than any sidebar needs; a bigger file is not one of these.
export const MAX_BYTES = 20 * 1024 * 1024;
const MAX_SPACES = 200;
const MAX_ITEMS = 20000;
const MAX_DEPTH = 8;
const MAX_URL = 8192;
const MODES = ["auto", "light", "dark"];

export class SpacesFileError extends Error {}

/* "Arcla Spaces 2026-12-05.json", with the local date. */
export function fileName(date = new Date()) {
  const two = n => String(n).padStart(2, "0");
  return `Arcla Spaces ${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}.json`;
}

/* ---------- Writing ---------- */

/* The file's contents from Arcla's spaces and `records` (Arcla.syncProject(): id -> { kind: "space" | "folder"
 * | "pin" | "fav", ... }). Returns the object to write and its counts. */
export function toFile(spaces, records, app = "Arcla") {
  const index = new Map(spaces.map((s, i) => [s.id, i]));
  const all = [...records.entries()].map(([id, r]) => ({ id, ...r }));
  const folders = new Map(all.filter(r => r.kind == "folder" && index.has(r.space)).map(r => [r.id, { ...r, rows: new Map() }]));
  // Top-level entries of each space, by order: a folder, or a row (one tab, or the two halves of a split).
  const top = new Map(spaces.map(s => [s.id, new Map()]));
  for (const f of folders.values()) {
    top.get(f.space).set(f.order, { folder: f });
  }
  for (const r of all) {
    if (r.kind != "pin" || !index.has(r.space)) {
      continue;
    }
    const rows = r.folder ? folders.get(r.folder)?.rows : top.get(r.space);
    if (!rows) {
      continue;
    }
    const row = rows.get(r.order) || { tabs: [] };
    if (!row.folder) {
      row.tabs.push(r);
      rows.set(r.order, row);
    }
  }
  const tab = r => ({ type: "tab", url: r.url, title: r.title || "" });
  const rowItem = row => {
    const tabs = row.tabs.sort((a, b) => (a.half || 0) - (b.half || 0)).map(tab);
    return tabs.length > 1 ? { type: "split", tabs } : tabs[0];
  };
  const sorted = rows => [...rows.entries()].sort((a, b) => a[0] - b[0]).map(([, v]) => v);
  const n = { spaces: spaces.length, tabs: 0, folders: 0, splits: 0, favorites: 0 };
  const count = item => {
    if (item.type == "split") {
      n.splits++;
      n.tabs += item.tabs.length;
    } else {
      n.tabs++;
    }
    return item;
  };
  const out = {
    format: FORMAT,
    version: VERSION,
    exported: new Date().toISOString(),
    app,
    spaces: spaces.map((sp, i) => {
      // Logins: the space's own (made new, signed out, on import), Firefox's own, or those of an earlier space.
      let logins = "own";
      if (!sp.container) {
        logins = "firefox";
      } else {
        const first = spaces.findIndex(s => s.container == sp.container);
        if (first < i) {
          logins = { shareWith: first };
        }
      }
      const pinned = sorted(top.get(sp.id)).map(e => {
        if (!e.folder) {
          return count(rowItem(e));
        }
        n.folders++;
        return {
          type: "folder",
          name: e.folder.name || "",
          color: e.folder.color || "grey",
          collapsed: !!e.folder.collapsed,
          items: sorted(e.folder.rows).map(r => count(rowItem(r))),
        };
      });
      return {
        name: sp.name,
        icon: sp.icon || "",
        color: sp.color,
        appearance: sp.mode,
        theme: sp.theme || null,
        logins,
        archiveAfterHours: sp.archiveAfter,
        aiPanel: sp.ai || "",
        pinned,
      };
    }),
    favorites: all
      .filter(r => r.kind == "fav")
      .sort((a, b) => a.order - b.order)
      .map(r => {
        n.favorites++;
        return { url: r.url, title: r.title || "", space: index.has(r.space) ? index.get(r.space) : null };
      }),
  };
  return { data: out, counts: n };
}

/* ---------- Reading ---------- */

const str = (v, max, fallback = "") => (typeof v == "string" && v.trim() ? v.trim().slice(0, max) : fallback);

function webAddress(url) {
  if (typeof url != "string" || url.length > MAX_URL) {
    return null;
  }
  try {
    const u = new URL(url.trim());
    return u.protocol == "http:" || u.protocol == "https:" ? u.href : null;
  } catch (e) {
    return null;
  }
}

/* What a file holds, in the shape Import from Arc builds from (arcla-arc.sys.mjs, parseSidebar):
 *   { spaces: [{ arcId, title, icon, color, mode, theme, logins, archiveAfter, ai, pinned: [Item], unpinned: [] }],
 *     favorites: [{ type: "tab", arcId, url, title, loginsOf }], skipped, version }
 * `logins` is "own", "firefox" or the arcId of an earlier space whose logins it shares; `loginsOf` the arcId
 * of the space whose logins a favorite has, or null. What cannot be read is left out and counted in
 * `skipped`. Throws SpacesFileError when the file as a whole cannot be imported. `known` lists the colours
 * ({ colors, folderColors }) Arcla has. */
export function parse(text, known) {
  let file;
  try {
    file = JSON.parse(text);
  } catch (e) {
    throw new SpacesFileError("This is not an Arcla Spaces file: it is not readable JSON.");
  }
  if (!file || typeof file != "object" || Array.isArray(file) || file.format != FORMAT) {
    throw new SpacesFileError("This is not an Arcla Spaces file.");
  }
  if (!Number.isInteger(file.version) || file.version < 1) {
    throw new SpacesFileError("This Arcla Spaces file has no version Arcla knows.");
  }
  if (file.version > VERSION) {
    throw new SpacesFileError(`This file was made by a newer Arcla (format version ${file.version}; this Arcla reads version ${VERSION}). Update Arcla, then import it again.`);
  }
  if (!Array.isArray(file.spaces)) {
    throw new SpacesFileError("This Arcla Spaces file has no list of spaces.");
  }
  let skipped = 0;
  let items = 0;
  let next = 0;
  const id = () => "file-" + next++;
  const tab = t => {
    const url = t && typeof t == "object" ? webAddress(t.url) : null;
    if (!url || items >= MAX_ITEMS) {
      skipped++;
      return null;
    }
    items++;
    return { type: "tab", arcId: id(), url, title: str(t.title, 1000, url) };
  };
  const convert = (list, depth) => {
    const out = [];
    if (!Array.isArray(list)) {
      if (list !== undefined) {
        skipped++;
      }
      return out;
    }
    for (const item of list) {
      const type = item && typeof item == "object" ? item.type : null;
      if (type == "tab") {
        const t = tab(item);
        if (t) {
          out.push(t);
        }
      } else if (type == "split") {
        const tabs = (Array.isArray(item.tabs) ? item.tabs : []).map(tab).filter(Boolean);
        if (!Array.isArray(item.tabs)) {
          skipped++;
        }
        // A split of two; what is left of a broken one stays as rows.
        if (tabs.length >= 2) {
          out.push({ type: "split", arcId: id(), tabs: tabs.slice(0, 2) }, ...tabs.slice(2));
        } else {
          out.push(...tabs);
        }
      } else if (type == "folder" && depth < MAX_DEPTH) {
        out.push({
          type: "folder",
          arcId: id(),
          title: str(item.name, 200, "Folder"),
          color: known.folderColors.includes(item.color) ? item.color : "grey",
          collapsed: typeof item.collapsed == "boolean" ? item.collapsed : true,
          items: convert(item.items, depth + 1),
        });
      } else {
        skipped++;
      }
    }
    return out;
  };
  const spaces = [];
  const byIndex = new Map(); // index in the file -> the space read from it
  file.spaces.forEach((s, i) => {
    if (!s || typeof s != "object" || Array.isArray(s) || spaces.length >= MAX_SPACES) {
      skipped++;
      return;
    }
    let logins = "own";
    if (s.logins == "firefox") {
      logins = "firefox";
    } else if (s.logins && typeof s.logins == "object" && Number.isInteger(s.logins.shareWith) && byIndex.has(s.logins.shareWith) && s.logins.shareWith < i) {
      logins = byIndex.get(s.logins.shareWith).arcId;
    }
    const sp = {
      arcId: "space-" + i,
      title: str(s.name, 40, "Space"),
      icon: str(s.icon, 8),
      color: known.colors.includes(s.color) ? s.color : known.colors[0],
      mode: MODES.includes(s.appearance) ? s.appearance : "auto",
      theme: s.theme && typeof s.theme == "object" ? s.theme : null,
      logins,
      archiveAfter: s.archiveAfterHours,
      ai: s.aiPanel,
      pinned: convert(s.pinned, 0),
      unpinned: [],
    };
    spaces.push(sp);
    byIndex.set(i, sp);
  });
  const favorites = [];
  if (Array.isArray(file.favorites)) {
    for (const f of file.favorites) {
      const t = tab(f);
      if (t) {
        t.loginsOf = Number.isInteger(f.space) && byIndex.has(f.space) ? byIndex.get(f.space).arcId : null;
        favorites.push(t);
      }
    }
  } else if (file.favorites !== undefined) {
    skipped++;
  }
  if (!spaces.length && !favorites.length) {
    throw new SpacesFileError(skipped ? "Nothing in this Arcla Spaces file could be read." : "This Arcla Spaces file is empty.");
  }
  return { version: file.version, spaces, favorites, skipped };
}

/* `name`, or "name (2)", "name (3)" ... : the first not in `taken` (a Set of lower-case names), within 40 letters. */
export function freeName(name, taken) {
  let out = name;
  // A copy of a copy is "Work (3)", not "Work (2) (2)".
  if (taken.has(out.toLowerCase())) {
    name = name.replace(/ \(\d+\)$/, "") || name;
  }
  for (let k = 2; taken.has(out.toLowerCase()); k++) {
    const suffix = ` (${k})`;
    out = name.slice(0, 40 - suffix.length) + suffix;
  }
  taken.add(out.toLowerCase());
  return out;
}
