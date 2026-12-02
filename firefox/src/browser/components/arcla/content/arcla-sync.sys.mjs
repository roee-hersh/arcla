/* Arcla's spaces, pinned rows, folders and favorites in Firefox Sync (design: docs/firefox-design.md,
 * "Sync"; drawing: docs/firefox/22-sync.png).
 *
 * One Sync engine, "arcla", with one encrypted record per space, folder, pinned row and favorite, in a
 * collection of its own on the account's Sync storage (as Zen's "Spaces" engine does). Firefox Sync does
 * the rest: sign-in, encryption, when to sync, and "Choose what to sync" (services.sync.engine.arcla).
 *
 * What is synced is read from the window opened first (the "owner"): Arcla's pinned rows are per window.
 * What changed is found by comparing that window with the records as last uploaded or applied (the
 * snapshot, saved in the profile as arcla-sync.json). Incoming records are put into the owner window by
 * Arcla.syncApply in arcla.js. When an item changed on two computers, the later change wins (Firefox
 * Sync's own reconciling, by record age).
 */

import { Store, SyncEngine, Tracker } from "resource://services-sync/engines.sys.mjs";
import { CryptoWrapper } from "resource://services-sync/record.sys.mjs";
import { SCORE_INCREMENT_XLARGE } from "resource://services-sync/constants.sys.mjs";
import { setTimeout } from "resource://gre/modules/Timer.sys.mjs";

const lazy = {};
ChromeUtils.defineESModuleGetters(lazy, {
  JSONFile: "resource://gre/modules/JSONFile.sys.mjs",
  PrivateBrowsingUtils: "resource://gre/modules/PrivateBrowsingUtils.sys.mjs",
});

export const ENGINE_PREF = "services.sync.engine.arcla";
const SNAPSHOT_FILE = "arcla-sync.json";
// Marks the window whose rows are synced, in its session, so it is the same window after a restart.
const OWNER_MARK = "arcla-sync-owner";
const CHOOSE_DIALOG = "chrome://browser/content/preferences/dialogs/syncChooseWhatToSync.xhtml";

// Records come in this order (highest first), so a space is known before what is in it.
const SORT_INDEX = { space: 3, folder: 2, pin: 1, fav: 1 };

function log(...args) {
  if (Services.prefs.getBoolPref("arcla.sync.log", false)) {
    console.log("Arcla sync:", ...args);
  }
}

/* ---------- What is synced, and what changed ---------- */

export const ArclaSync = {
  _windows: new Set(), // browser windows with Arcla set up, in the order they were opened
  _file: null,
  _loaded: null,
  _restored: false,
  _engine: null,
  _tracking: false,
  _timer: null,

  /* A window's Arcla is ready. */
  attach(win) {
    this._windows.add(win);
    this._init(win);
    win.addEventListener(
      "unload",
      () => {
        const wasOwner = this.ownerWindow() == win;
        this._windows.delete(win);
        if (wasOwner && this.ownerWindow() && !Services.startup.shuttingDown) {
          this._ownerChanged();
        }
      },
      { once: true }
    );
  },

  _init(win) {
    if (this._loaded) {
      return;
    }
    // On unless turned off in "Choose what to sync". A default, so it is not saved in the profile.
    Services.prefs.getDefaultBranch("").setBoolPref(ENGINE_PREF, true);
    this._file = new lazy.JSONFile({
      path: PathUtils.join(PathUtils.profileDir, SNAPSHOT_FILE),
      dataPostProcessor: d => ({
        snapshot: d.snapshot && typeof d.snapshot == "object" ? d.snapshot : {},
        changedAt: d.changedAt && typeof d.changedAt == "object" ? d.changedAt : {},
        fresh: d.snapshot ? !!d.fresh : true,
      }),
    });
    this._loaded = this._file.load();
    // (The window's own SessionStore: its module has moved between Firefox versions.)
    win.SessionStore.promiseAllWindowsRestored.then(() => {
      this._restored = true;
    });
    this._watchChooseDialog();
    // Firefox Sync loads only for a signed-in profile (or once someone signs in): register then.
    const xps = Cc["@mozilla.org/weave/service;1"].getService(Ci.nsISupports).wrappedJSObject;
    if (xps.ready) {
      this._register();
    } else {
      const ready = () => {
        Services.obs.removeObserver(ready, "weave:service:ready");
        this._register();
      };
      Services.obs.addObserver(ready, "weave:service:ready");
    }
  },

  async _register() {
    try {
      const { Weave } = ChromeUtils.importESModule("resource://services-sync/main.sys.mjs");
      const { CLIENT_NOT_CONFIGURED } = ChromeUtils.importESModule("resource://services-sync/constants.sys.mjs");
      if (!Weave.Service.engineManager.get("arcla")) {
        await Weave.Service.engineManager.register(ArclaEngine);
      }
      this._engine = Weave.Service.engineManager.get("arcla");
      // Registered after Sync started tracking the built-in engines.
      if (this._engine && Weave.Status.checkSetup() != CLIENT_NOT_CONFIGURED) {
        this._engine.startTracking();
      }
    } catch (e) {
      console.error("Arcla: could not add spaces to Firefox Sync", e);
    }
  },

  /* The window whose pinned rows are synced: the first one opened that is still open (not private). */
  ownerWindow() {
    const open = [...this._windows].filter(w => !w.closed && !lazy.PrivateBrowsingUtils.isWindowPrivate(w) && w.Arcla?._ready);
    return open.find(w => this._marked(w)) || open[0] || null;
  },

  _marked(win) {
    try {
      return win.SessionStore.getCustomWindowValue(win, OWNER_MARK) == "1";
    } catch (e) {
      return false;
    }
  },

  /* The owner carries the mark, and only it. An owner without it is not the window the snapshot was
   * taken from (the windows came back in another order, or that one was closed): start over. */
  _claimOwner(win) {
    if (this._marked(win)) {
      return;
    }
    for (const other of this._windows) {
      if (other != win && this._marked(other)) {
        try {
          other.SessionStore.deleteCustomWindowValue(other, OWNER_MARK);
        } catch (e) {}
      }
    }
    try {
      win.SessionStore.setCustomWindowValue(win, OWNER_MARK, "1");
    } catch (e) {
      return;
    }
    if (Object.keys(this.data.snapshot).length) {
      this._ownerChanged();
    }
  },

  /* Only once the windows of the last session are back: until then a window shows only part of it. */
  ready() {
    return this._restored && !!this.ownerWindow();
  },

  get data() {
    return this._file?.dataReady ? this._file.data : null;
  },

  _save() {
    this._file?.saveSoon();
  },

  /* id -> record of what the owner window shows now, or null while that is not known. */
  project() {
    const win = this.ownerWindow();
    if (!this.ready() || !this.data) {
      return null;
    }
    if (this._caching && this._cache) {
      return this._cache;
    }
    this._claimOwner(win);
    try {
      const now = win.Arcla.syncProject(this.data.snapshot);
      if (this._caching) {
        this._cache = now;
      }
      return now;
    } catch (e) {
      console.error("Arcla: could not read the sidebar for Sync", e);
      return null;
    }
  },

  /* {id: when it changed, in seconds} of every item that differs from the snapshot. */
  async changedIDs() {
    await this._loaded;
    const now = this.project();
    if (!now) {
      return {};
    }
    const d = this.data;
    const changed = {};
    const time = Date.now() / 1000;
    for (const id of new Set([...now.keys(), ...Object.keys(d.snapshot)])) {
      const text = now.has(id) ? JSON.stringify(now.get(id)) : null;
      if (text == (d.snapshot[id] ?? null)) {
        delete d.changedAt[id];
        continue;
      }
      // What is here before the first sync, or after Sync was reset, is older than anything on the
      // server: an item that is on both sides takes the server's version.
      d.changedAt[id] ??= d.fresh ? 0 : time;
      changed[id] = d.changedAt[id];
    }
    d.fresh = false;
    this._save();
    return changed;
  },

  /* The records of these ids are now on the server, or were just applied: they are the snapshot. */
  noteSynced(ids) {
    const d = this.data;
    const now = this.project();
    if (!d || !now) {
      return;
    }
    for (const id of ids) {
      if (now.has(id)) {
        d.snapshot[id] = JSON.stringify(now.get(id));
      } else {
        delete d.snapshot[id];
      }
      delete d.changedAt[id];
    }
    this._save();
  },

  /* Sync was reset (signed out, a new account, or the server was wiped): start over. */
  reset() {
    const d = this.data;
    if (d) {
      d.snapshot = {};
      d.changedAt = {};
      d.fresh = true;
      this._save();
    }
  },

  /* The first window was closed and another one is now the owner. Its rows are not the ones on the
   * server: forget the snapshot (so nothing counts as deleted) and fetch everything again into it. */
  _ownerChanged() {
    this.reset();
    this._engine?.resetLastSync().catch(e => console.error(e));
  },

  /* Something in a sidebar changed: after a moment, ask Sync to come round if it differs. */
  noteChange() {
    this._cache = null;
    if (!this._tracking || this._timer) {
      return;
    }
    this._timer = setTimeout(async () => {
      this._timer = null;
      try {
        if (Object.keys(await this.changedIDs()).length && this._engine) {
          this._engine._tracker.score += SCORE_INCREMENT_XLARGE;
        }
      } catch (e) {
        console.error(e);
      }
    }, 2000);
  },

  /* A local item stands for the same thing as an incoming one (first sync on a computer that has its
   * own spaces): the id of the local one, if any. */
  findDupe(record) {
    const win = this.ownerWindow();
    const d = this.data;
    if (!win || !d || !record.cleartext) {
      return null;
    }
    return win.Arcla.syncFindDupe(record.cleartext, id => id in d.snapshot || this._claimed.has(id)) || null;
  },

  _claimed: new Set(),
  _caching: false,
  _cache: null, // local items that took the id of an incoming one: never matched twice

  switchToDupe(localId, record) {
    const d = this.data;
    const owner = this.ownerWindow();
    this._cache = null;
    this._claimed.add(record.id);
    // The owner saves the list of spaces, which the other windows then read: they go first, so they
    // know the new id by then.
    for (const win of [...this._windows].filter(w => w != owner).concat(owner || [])) {
      win.Arcla?.syncRenameId(localId, record.id, record.cleartext.kind, win == owner);
    }
    if (d && localId in d.changedAt) {
      d.changedAt[record.id] = d.changedAt[localId];
      delete d.changedAt[localId];
      this._save();
    }
  },

  /* Put incoming records into the owner window. Returns the ids that could not be applied now. */
  apply(records) {
    const win = this.ownerWindow();
    if (!this.ready() || !win) {
      return records.map(r => r.id);
    }
    const valid = [];
    for (const r of records) {
      const record = r.deleted ? { id: r.id, deleted: true } : validRecord(r.id, r.cleartext);
      if (record) {
        valid.push(record);
      } else {
        log("ignored an invalid record", r.id);
      }
    }
    let failed = [];
    try {
      failed = win.Arcla.syncApply(valid) || [];
    } catch (e) {
      console.error("Arcla: could not apply synced spaces", e);
      return records.map(r => r.id);
    } finally {
      this._cache = null;
    }
    // Other windows show the same spaces (the preference), but keep their own rows.
    this.noteSynced(records.map(r => r.id).filter(id => !failed.includes(id)));
    return failed;
  },

  /* ---------- "Choose what to sync" gets one more line ---------- */

  _watchChooseDialog() {
    const observer = doc => {
      if (doc.documentURI != CHOOSE_DIALOG) {
        return;
      }
      doc.addEventListener("DOMContentLoaded", () => this._addCheckbox(doc), { once: true });
    };
    Services.obs.addObserver(observer, "document-element-inserted");
  },

  _addCheckbox(doc) {
    const list = doc.querySelector(".sync-engines-list");
    if (!list || doc.getElementById("syncEngineArcla")) {
      return;
    }
    const row = doc.createElementNS("http://www.w3.org/1999/xhtml", "div");
    row.className = "sync-engine-arcla";
    const box = doc.createXULElement("checkbox");
    box.id = "syncEngineArcla";
    box.setAttribute("label", "Spaces and pinned tabs");
    box.setAttribute("tooltiptext", "Arcla's spaces, pinned tabs, folders and favorites");
    box.checked = Services.prefs.getBoolPref(ENGINE_PREF, true);
    row.append(box);
    list.append(row);
    // Like Firefox's own lines, it takes effect when the dialog is saved.
    doc.addEventListener("dialogaccept", () => Services.prefs.setBoolPref(ENGINE_PREF, box.checked));
  },
};

/* ---------- Records from elsewhere are checked before anything is done with them ---------- */

const str = (v, max) => (typeof v == "string" && v.length <= max ? v : null);
const ID = /^[A-Za-z0-9_-]{1,64}$/;

function webURL(v) {
  const url = str(v, 8192);
  if (!url) {
    return null;
  }
  try {
    const uri = Services.io.newURI(url);
    return uri.schemeIs("https") || uri.schemeIs("http") ? uri.spec : null;
  } catch (e) {
    return null;
  }
}

export function validRecord(id, c) {
  if (!ID.test(id) || !c || typeof c != "object" || c.id != id) {
    return null;
  }
  const order = Number.isInteger(c.order) && c.order >= 0 && c.order < 100000 ? c.order : 0;
  switch (c.kind) {
    case "space":
      return {
        id,
        kind: "space",
        name: str(c.name, 200) ?? "Space",
        icon: str(c.icon, 32) ?? "",
        color: str(c.color, 32) ?? "",
        mode: str(c.mode, 16) ?? "auto",
        theme: c.theme && typeof c.theme == "object" ? c.theme : null,
        order,
      };
    case "folder": {
      const space = str(c.space, 64);
      if (!space || !ID.test(space)) {
        return null;
      }
      return {
        id,
        kind: "folder",
        space,
        name: str(c.name, 200) ?? "Folder",
        color: str(c.color, 32) ?? "grey",
        collapsed: !!c.collapsed,
        order,
      };
    }
    case "pin":
    case "fav": {
      const url = webURL(c.url);
      if (!url) {
        return null;
      }
      const out = { id, kind: c.kind, url, title: str(c.title, 1000) ?? "", order };
      if (c.kind == "pin") {
        out.space = str(c.space, 64);
        if (!out.space || !ID.test(out.space)) {
          return null;
        }
        out.folder = typeof c.folder == "string" && ID.test(c.folder) ? c.folder : null;
        out.split = typeof c.split == "string" && ID.test(c.split) && c.split != id ? c.split : null;
        out.half = out.split && c.half == 1 ? 1 : 0;
      } else {
        // A favorite belongs to a set of logins: this is a space that has them (null: any).
        out.space = typeof c.space == "string" && ID.test(c.space) ? c.space : null;
      }
      return out;
    }
  }
  return null;
}

/* ---------- The Sync engine ---------- */

export class ArclaRecord extends CryptoWrapper {
  _logName = "Sync.Record.Arcla";
}
ArclaRecord.prototype.type = "arcla";

class ArclaStore extends Store {
  async getAllIDs() {
    const now = ArclaSync.project();
    return Object.fromEntries([...(now?.keys() || [])].map(id => [id, true]));
  }

  async itemExists(id) {
    return !!ArclaSync.project()?.has(id);
  }

  async createRecord(id, collection) {
    const record = new ArclaRecord(collection, id);
    const item = ArclaSync.project()?.get(id);
    if (!item) {
      record.deleted = true;
      return record;
    }
    record.cleartext = { id, ...item };
    record.sortindex = SORT_INDEX[item.kind] || 0;
    return record;
  }

  async applyIncomingBatch(records, countTelemetry) {
    const failed = ArclaSync.apply(records);
    for (const id of failed) {
      countTelemetry?.addIncomingFailedReason?.(`could not apply ${id}`);
    }
    return failed;
  }

  async wipe() {
    // Never deletes anything on screen: an engine wipe only forgets what was synced.
    ArclaSync.reset();
  }

  async changeItemID() {}
}

class ArclaTracker extends Tracker {
  onStart() {
    ArclaSync._tracking = true;
  }

  onStop() {
    ArclaSync._tracking = false;
  }
}

export class ArclaEngine extends SyncEngine {
  constructor(service) {
    super("Arcla", service);
  }

  get _storeObj() {
    return ArclaStore;
  }

  get _trackerObj() {
    return ArclaTracker;
  }

  get _recordObj() {
    return ArclaRecord;
  }

  get version() {
    return 1;
  }

  get syncPriority() {
    return 12;
  }

  // Spaces first, then folders, then what is in them.
  get _defaultSort() {
    return "index";
  }

  async getChangedIDs() {
    return ArclaSync.changedIDs();
  }

  // While records come in, the window is read once, not once per record (and again after each change).
  async _processIncoming() {
    ArclaSync._caching = true;
    try {
      return await super._processIncoming();
    } finally {
      ArclaSync._caching = false;
      ArclaSync._cache = null;
    }
  }

  async _findDupe(item) {
    return ArclaSync.findDupe(item);
  }

  async _switchItemToDupe(localDupeGUID, incomingItem) {
    ArclaSync.switchToDupe(localDupeGUID, incomingItem);
  }

  async _reconcile(item) {
    const apply = await super._reconcile(item);
    if (apply) {
      // The incoming version won: it must not be overwritten by the local one later in this sync.
      this._modified.delete(item.id);
    } else if (!this._modified.has(item.id)) {
      // Nothing to do here (the same on both sides, say): it is in sync as it is.
      ArclaSync.noteSynced([item.id]);
    }
    return apply;
  }

  async _onRecordsWritten(succeeded) {
    ArclaSync.noteSynced(succeeded);
  }

  // What failed to upload is found again by comparing with the snapshot.
  async trackRemainingChanges() {}

  async _resetClient() {
    await super._resetClient();
    ArclaSync.reset();
  }

  async _wipeClient() {
    // Firefox deletes local data here for its own engines; Arcla keeps every space and tab.
    await this.resetClient();
  }
}
