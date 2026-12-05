/* Arcla's window behaviour on top of Firefox's browser window. Loaded by browser.xhtml.
 *
 * Firefox supplies the tabs, the address bar and the sidebar. This file adds:
 *   - spaces: each tab belongs to one space; only the active space's tabs are shown,
 *     using Firefox's own hidden-tab support. Each space has a colour theme.
 *   - pinned tabs: rows kept above the divider. (Firefox's own "pinned" tabs are
 *     the favorites grid, shared by all spaces.)
 *   - the pieces of the sidebar Firefox does not have: space header, divider with
 *     Clear, space switcher, the Archive (tabs closed by auto-archive or Clear).
 */
"use strict";

var Arcla = {
  THEMES: [
    { id: "lavender", h: 258, s: 72 },
    { id: "rose", h: 336, s: 78 },
    { id: "peach", h: 16, s: 88 },
    { id: "sand", h: 42, s: 72 },
    { id: "mint", h: 152, s: 46 },
    { id: "sky", h: 204, s: 78 },
    { id: "ocean", h: 228, s: 74 },
    { id: "graphite", h: 230, s: 7 },
  ],
  PREF_SPACES: "arcla.spaces",
  PREF_ACTIVE: "arcla.activeSpace",
  TAB_SPACE: "arcla-space",
  TAB_PINNED: "arcla-pinned",
  TAB_PLACEHOLDER: "arcla-placeholder",
  // A hidden blank tab that keeps an empty folder in place (Firefox removes a tab group with no tabs).
  // It also carries TAB_PLACEHOLDER, so it is left out wherever the space's blank stand-in is.
  TAB_HOLDER: "arcla-folder-holder",
  WINDOW_ACTIVE: "arcla-active-space",

  spaces: [],
  activeId: null,
  lastTab: new Map(), // space id -> the tab last selected there

  init() {
    // Popups opened by pages have no sidebar; they keep Firefox's own layout. A Little Arcla is a popup.
    if (this._ready || !window.toolbar.visible) {
      if (!this._ready && !window.toolbar.visible) {
        this.littleInit();
      }
      return;
    }
    this._ready = true;
    document.documentElement.setAttribute("arcla", "true");

    this.loadState();
    this.setUpLogins();
    this.trackLayout();
    this.setUpToolbar();
    this.buildSidebar();
    this.setUpTabs();
    this.setUpTabMenu();
    this.setUpTabDrops();
    this.setUpFolders();
    this.setUpSplits();
    this.setUpPeek();
    this.setUpSidebarMenu();
    this.setUpLinks();
    this.setUpArcImport();
    this.setUpSpacesFile();
    this.setUpArchive();
    this.setUpGitHub();
    this.setUpSync();
    this.setUpCommandBar();
    this.setUpAI();
    this.setUpAdBlock();
    this.setUpKeys();
    this.setUpCleanCopy();
    this.setUpUpdates();
    this.setUpMiniPlayer();
    this.setUpBoosts();
    this.setUpAbout();
    this.setUpSwipe();

    this.setUpAppearance();
    this.watchThemes();

    this.restoreActiveSpace();
    this.render();
    this.applySpace();
  },

  /* ---------- State ---------- */

  loadState() {
    // A profile that has never saved its spaces is a new Arcla (see setUpArcImport).
    this._freshProfile = !Services.prefs.prefHasUserValue(this.PREF_SPACES);
    this.loadSpaces();
    const active = Services.prefs.getStringPref(this.PREF_ACTIVE, "");
    this.activeId = this.spaces.some(s => s.id == active) ? active : this.spaces[0].id;

    // Every window shares the list of spaces; each keeps its own active space.
    const observer = () => this.onSpacesChanged();
    Services.prefs.addObserver(this.PREF_SPACES, observer);
    window.addEventListener("unload", () => Services.prefs.removeObserver(this.PREF_SPACES, observer), { once: true });
  },

  loadSpaces() {
    let saved = [];
    try {
      saved = JSON.parse(Services.prefs.getStringPref(this.PREF_SPACES, "[]"));
    } catch (e) {
      console.error("Arcla: saved spaces were unreadable, starting fresh", e);
    }
    this.spaces = (Array.isArray(saved) ? saved : [])
      .filter(s => s && typeof s.id == "string" && s.id)
      .map(s => ({
        id: s.id,
        name: typeof s.name == "string" && s.name ? s.name.slice(0, 40) : "Space",
        icon: typeof s.icon == "string" ? s.icon.slice(0, 8) : "",
        color: this.THEMES.some(t => t.id == s.color) ? s.color : "lavender",
        mode: ["auto", "light", "dark"].includes(s.mode) ? s.mode : "auto",
        theme: this.validTheme(s.theme),
        // The AI panel's provider: a key of AI_PROVIDERS, "none" (no AI in this space) or "" (not chosen yet).
        ai: s.ai == "none" || Object.hasOwn(this.AI_PROVIDERS, s.ai ?? "") ? s.ai : "",
        archiveAfter: this.ARCHIVE_HOURS.includes(s.archiveAfter) ? s.archiveAfter : 12,
        // Its logins: the Firefox container its tabs open in (0 is Firefox's own), and the one made for
        // it, kept while it shares another space's so that going back to Own finds them again.
        container: this.validContainer(s.container),
        own: s.own == null ? null : this.validContainer(s.own),
      }));
    if (!this.spaces.length) {
      this.spaces = [this.newSpace("Personal", "lavender")];
      // The space a new Arcla starts with; an import from Arc replaces it while it is still empty.
      this._starterSpace = this.spaces[0].id;
    }
  },

  saveState() {
    this._saved = JSON.stringify(this.spaces);
    Services.prefs.setStringPref(this.PREF_SPACES, this._saved);
    this.sync?.noteChange();
    // The active space belongs to the window and is saved with its session; the
    // preference only decides where a brand new window starts.
    Services.prefs.setStringPref(this.PREF_ACTIVE, this.activeId);
    try {
      SessionStore.setCustomWindowValue(window, this.WINDOW_ACTIVE, this.activeId);
    } catch (e) {
      // The window is not tracked by the session store (yet).
    }
  },

  restoreActiveSpace() {
    let saved = "";
    try {
      saved = SessionStore.getCustomWindowValue(window, this.WINDOW_ACTIVE);
    } catch (e) {}
    if (saved && saved != this.activeId && this.spaces.some(s => s.id == saved)) {
      this.activeId = saved;
      this.render();
    }
  },

  /* Another window added, edited or deleted a space. */
  onSpacesChanged() {
    if (Services.prefs.getStringPref(this.PREF_SPACES, "[]") == this._saved) {
      return; // our own write
    }
    const before = new Map(this.spaces.map(s => [s.id, s.container]));
    const owns = this.spaces.map(s => s.own);
    this.loadSpaces();
    this._saved = JSON.stringify(this.spaces);
    if (!this.spaces.some(s => s.id == this.activeId)) {
      this.activeId = this.spaces[0].id;
    }
    // Tabs of a space deleted elsewhere join the space on screen, with its logins.
    const moved = [];
    for (const tab of gBrowser.tabs) {
      const id = this.spaceOf(tab);
      if (!tab.pinned && !this.spaces.some(s => s.id == id)) {
        this.setSpace(tab, this.activeId);
        if ((tab.userContextId || 0) == before.get(id)) {
          moved.push(tab);
        }
      }
    }
    this.render();
    // Spaces whose logins were changed elsewhere: their tabs here follow.
    this.followLogins(before, owns);
    const container = this.activeSpace.container;
    this.reopen(moved.filter(t => !t.closing && (t.userContextId || 0) != container).map(t => [t, container]));
    this.applySpace();
  },

  newSpace(name, color, container = 0) {
    return {
      id: "s" + Date.now().toString(36) + Math.floor(Math.random() * 1e6).toString(36),
      name,
      icon: "",
      color,
      mode: "auto",
      theme: null,
      container,
      own: container || null,
      archiveAfter: 12,
      ai: "",
    };
  },

  get activeSpace() {
    return this.spaces.find(s => s.id == this.activeId) || this.spaces[0];
  },

  /* ---------- Layout ---------- */

  /* The toolbar strip is positioned over the sidebar; keep the two sizes in CSS variables. */
  trackLayout() {
    const root = document.documentElement;
    const sidebar = document.getElementById("sidebar-container");
    const toolbox = document.getElementById("navigator-toolbox");
    const update = () => {
      const w = sidebar.getBoundingClientRect().width;
      const h = toolbox.getBoundingClientRect().height;
      if (w) {
        root.style.setProperty("--arcla-sb-w", w + "px");
      }
      if (h) {
        root.style.setProperty("--arcla-top-h", h + "px");
      }
      this.updatePill(); // how much of a long name fits
    };
    this._layoutObserver = new ResizeObserver(update);
    this._layoutObserver.observe(sidebar);
    this._layoutObserver.observe(toolbox);
    update();

    // Firefox's sidebar button collapses the sidebar to a strip of icons; Arcla hides it.
    const main = document.querySelector("sidebar-main");
    const track = () => {
      const hidden = sidebar.hidden || !main.hasAttribute("expanded");
      root.setAttribute("arcla-sidebar", hidden ? "hidden" : "shown");
    };
    new MutationObserver(track).observe(sidebar, { attributes: true, attributeFilter: ["hidden"] });
    new MutationObserver(track).observe(main, { attributes: true, attributeFilter: ["expanded"] });
    customElements
      .whenDefined("sidebar-main")
      .then(() => main.updateComplete)
      .then(() => SidebarController.promiseInitialized)
      .then(() => {
        track();
        // A window opens with its sidebar. Hiding it is for the moment; a window that starts without
        // one is an empty rectangle with a single small button, whatever the last session ended on.
        if (root.getAttribute("arcla-sidebar") == "hidden") {
          this.toggleSidebar();
        }
      });
  },

  toggleSidebar() {
    SidebarController.handleToolbarButtonClick();
  },

  setUpToolbar() {
    // Reload sits next to back and forward.
    try {
      if (CustomizableUI.getPlacementOfWidget("stop-reload-button")?.area != CustomizableUI.AREA_NAVBAR) {
        CustomizableUI.addWidgetToArea("stop-reload-button", CustomizableUI.AREA_NAVBAR, 2);
      }
    } catch (e) {
      console.error("Arcla: could not place the reload button", e);
    }
  },

  el(tag, props = {}, ...children) {
    const node = document.createElementNS("http://www.w3.org/1999/xhtml", tag);
    for (const [k, v] of Object.entries(props)) {
      if (k == "class") {
        node.className = v;
      } else if (k == "text") {
        node.textContent = v;
      } else if (k.startsWith("on")) {
        node.addEventListener(k.slice(2), v);
      } else {
        node.setAttribute(k, v);
      }
    }
    node.append(...children);
    return node;
  },

  buildSidebar() {
    const el = this.el.bind(this);
    const tabs = document.getElementById("tabbrowser-tabs");
    const list = document.getElementById("tabbrowser-arrowscrollbox");

    // Space header, between the favorites grid and the tab list.
    this.spaceIcon = el("span", { id: "arcla-space-icon" });
    this.spaceName = el("span", { id: "arcla-space-name" });
    this.spaceHead = el(
      "div",
      { id: "arcla-space-head" },
      this.spaceIcon,
      this.spaceName,
      el("button", {
        id: "arcla-new-folder",
        class: "arcla-icon-btn small",
        title: "New Folder",
        onclick: () => this.newEmptyFolder(),
      }),
      el("button", {
        id: "arcla-space-more",
        class: "arcla-icon-btn small",
        title: "Space options",
        onclick: e => this.openEditor(e.currentTarget),
      })
    );
    tabs.insertBefore(this.spaceHead, list);

    // Divider with Clear, drawn above Firefox's New Tab row.
    const periphery = document.getElementById("tabbrowser-arrowscrollbox-periphery");
    this.divider = el(
      "div",
      { id: "arcla-divider" },
      el("span", { class: "line" }),
      el("button", { id: "arcla-clear", title: "Archive all unpinned tabs", text: "Clear", onclick: () => this.clearTabs() })
    );
    periphery.prepend(this.divider);
    this.periphery = periphery;

    // Space switcher at the bottom.
    this.dots = el("div", { id: "arcla-space-dots" });
    this.bottom = el(
      "div",
      { id: "arcla-bottom" },
      el("button", { id: "arcla-archive-btn", class: "arcla-icon-btn", title: "Archived Tabs", onclick: () => this.toggleArchive() }),
      el("span", { class: "grow" }),
      this.dots,
      el("span", { class: "grow" }),
      el("button", { id: "arcla-add-space", class: "arcla-icon-btn", title: "New Space", onclick: () => this.addSpace() })
    );
    document.getElementById("sidebar-container").append(this.bottom);

    this.editor = el("div", { id: "arcla-editor", popover: "auto" });
    document.body.append(this.editor);

    // Firefox's own launcher buttons at the bottom of the sidebar live in a shadow tree.
    const main = document.querySelector("sidebar-main");
    customElements.whenDefined("sidebar-main").then(() => {
      const sheet = new CSSStyleSheet();
      // Firefox fixes the width of its inner box; the sidebar is as wide as arcla.css makes it (256 by design).
      sheet.replaceSync(
        ".buttons-wrapper, #sidebar-tools-and-extensions-splitter { display: none !important; } .wrapper { width: 100% !important; }"
      );
      main.shadowRoot.adoptedStyleSheets = [...main.shadowRoot.adoptedStyleSheets, sheet];
    });
  },

  render() {
    const el = this.el.bind(this);
    const sp = this.activeSpace;
    // No dot before the name, as in Arc: only an icon the user chose for the space is shown there.
    this.spaceIcon.replaceChildren(...(sp.icon ? [document.createTextNode(sp.icon)] : []));
    this.spaceName.textContent = sp.name;
    this.dots.replaceChildren(
      ...this.spaces.map(s =>
        el(
          "button",
          {
            class: "arcla-space-dot" + (s.id == sp.id ? " active" : ""),
            title: s.name,
            "data-space": s.id,
            onclick: () => this.switchSpace(s.id),
          },
          s.icon ? document.createTextNode(s.icon) : el("span", { class: "dot" })
        )
      )
    );
    this.applyTheme();
    this.renderArchive?.();
  },

  /* ---------- Light or dark ----------
   * The space on screen decides light or dark for its whole window: Arcla's sidebar and popovers,
   * Firefox's menus and panels (the window's own colour scheme), and the pages in its tabs
   * (each tab's colour scheme, which is what prefers-color-scheme reports). Auto follows Firefox:
   * Settings' "Website appearance" when that is Light or Dark, otherwise Firefox's theme (or the
   * system's, for the default theme). Nothing here writes a global preference, so two windows on
   * spaces with different Appearance do not fight. */

  CONTENT_OVERRIDE: "layout.css.prefers-color-scheme.content-override",
  THEME_PREFS: ["browser.theme.toolbar-theme", "browser.theme.content-theme"],

  setUpAppearance() {
    this.readFirefoxDark();
    // Firefox applies its own change first and reaches the window's prefers-color-scheme only at a
    // later refresh: read a turn later, again after the next frame, and once more a moment after.
    // Always repaint: switching Firefox's theme also resets the window's colour-scheme override,
    // which applyTheme sets again.
    const read = () => {
      if (!window.closed) {
        this.readFirefoxDark();
        this.applyTheme();
      }
    };
    const changed = () => {
      setTimeout(read, 0);
      window.requestAnimationFrame(() => setTimeout(read, 0));
      setTimeout(read, 500);
    };
    const prefs = [this.CONTENT_OVERRIDE, ...this.THEME_PREFS];
    for (const p of prefs) {
      Services.prefs.addObserver(p, changed);
    }
    Services.obs.addObserver(changed, "look-and-feel-changed");
    window.addEventListener(
      "unload",
      () => {
        for (const p of prefs) {
          Services.prefs.removeObserver(p, changed);
        }
        Services.obs.removeObserver(changed, "look-and-feel-changed");
      },
      { once: true }
    );

    // A tab gets its colour scheme when it opens, comes back from the saved session, or moves to a
    // new browsing context (a page in another process, Firefox's own pages): the scheme of a
    // browsing context is not carried over to the one that replaces it.
    const container = gBrowser.tabContainer;
    for (const type of ["TabOpen", "SSTabRestoring", "TabPinned", "TabUnpinned"]) {
      container.addEventListener(type, e => this.paintTab(e.target));
    }
    window.addEventListener(
      "XULFrameLoaderCreated",
      e => {
        const tab = e.target.localName == "browser" && gBrowser.getTabForBrowser(e.target);
        if (tab) {
          this.paintTab(tab);
        }
      },
      true
    );
    gBrowser.addTabsProgressListener({
      onLocationChange: (browser, webProgress) => {
        const tab = webProgress.isTopLevel && gBrowser.getTabForBrowser(browser);
        if (tab) {
          this.paintTab(tab);
        }
      },
    });
  },

  /* What Firefox itself shows, with no space deciding. */
  readFirefoxDark() {
    const site = Services.prefs.getIntPref(this.CONTENT_OVERRIDE, 2);
    if (site == 0 || site == 1) {
      this.firefoxDark = site == 0;
      return;
    }
    // The window's own preference is overridden by the space; look underneath it for a moment.
    const bc = window.browsingContext;
    const set = bc.prefersColorSchemeOverride;
    if (set != "none") {
      bc.prefersColorSchemeOverride = "none";
    }
    // A fresh query: in Firefox 161 a kept MediaQueryList still answers for the override.
    this.firefoxDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    if (set != "none") {
      bc.prefersColorSchemeOverride = set;
    }
  },

  /* The one answer to "is this space dark?". */
  isDark(sp = this.activeSpace) {
    // A space on a Firefox theme is light or dark by the theme's own colours.
    const p = this.themePaletteOf(sp);
    if (p) {
      return p.dark;
    }
    if (sp.mode == "dark" || sp.mode == "light") {
      return sp.mode == "dark";
    }
    return this.firefoxDark;
  },

  /* A tab follows its own space; favorites, which are in every space, follow the space on screen. */
  paintTab(tab) {
    const browser = tab?.linkedBrowser;
    if (!browser || tab.closing) {
      return;
    }
    const sp = (!tab.pinned && this.spaces.find(s => s.id == this.spaceOf(tab))) || this.activeSpace;
    const scheme = this.isDark(sp) ? "dark" : "light";
    if (browser.style.colorScheme != scheme) {
      browser.style.colorScheme = scheme;
    }
    const bc = browser.browsingContext;
    if (bc && !bc.isDiscarded && bc.prefersColorSchemeOverride != scheme) {
      bc.prefersColorSchemeOverride = scheme;
    }
  },

  applyTheme() {
    const sp = this.activeSpace;
    const t = this.THEMES.find(x => x.id == sp.color) || this.THEMES[0];
    const dark = this.isDark(sp);
    // Firefox's own menus, context menus and panels in this window.
    if (window.browsingContext.prefersColorSchemeOverride != (dark ? "dark" : "light")) {
      window.browsingContext.prefersColorSchemeOverride = dark ? "dark" : "light";
    }
    for (const tab of gBrowser.tabs) {
      this.paintTab(tab);
    }
    this.aiPaint();
    const root = document.documentElement;
    const set = (k, v) => root.style.setProperty(k, v);
    root.setAttribute("arcla-mode", dark ? "dark" : "light");
    const p = this.themePaletteOf(sp);
    root.setAttribute("arcla-look", p ? "theme" : "colour");
    root.setAttribute("arcla-theme", p ? "firefox-theme" : t.id);
    if (p) {
      set("--arcla-bg1", p.bg1);
      set("--arcla-bg2", p.bg2);
      set("--arcla-fg", p.fg);
      set("--arcla-muted", p.muted);
      set("--arcla-active-bg", p.active);
      set("--arcla-accent", p.accent);
    } else if (dark) {
      set("--arcla-bg1", `hsl(${t.h} ${t.s * 0.42}% 19%)`);
      set("--arcla-bg2", `hsl(${t.h + 26} ${t.s * 0.46}% 13%)`);
      set("--arcla-fg", `hsl(${t.h} 35% 96%)`);
      set("--arcla-muted", `hsl(${t.h} 25% 78%)`);
      set("--arcla-active-bg", `hsl(${t.h} 30% 96% / 0.2)`);
      set("--arcla-accent", `hsl(${t.h} ${Math.max(t.s * 0.8, 8)}% 56%)`);
    } else {
      // The design's lavender is #CFC2F2 with #2A2340 text and #4E4669 for quiet text.
      set("--arcla-bg1", `hsl(${t.h} ${t.s * 0.9}% 85%)`);
      set("--arcla-bg2", `hsl(${t.h + 28} ${t.s * 0.9}% 84%)`);
      set("--arcla-fg", `hsl(${t.h} 29% 19%)`);
      set("--arcla-muted", `hsl(${t.h} 20% 34%)`);
      // The selected row: the sidebar's colour again, much lighter, not paper white.
      set("--arcla-active-bg", "rgba(255, 255, 255, 0.7)");
      set("--arcla-accent", `hsl(${t.h} ${Math.max(t.s * 0.8, 8)}% 52%)`);
    }
    this.aiColors();
  },

  swatchColor(t) {
    return `linear-gradient(140deg, hsl(${t.h} ${t.s}% 80%), hsl(${t.h + 26} ${t.s}% 70%))`;
  },

  /* ---------- Firefox themes as a space's look ----------
   *
   * A space either uses one of the colours above or an installed Firefox theme. The theme is never
   * enabled browser-wide: its manifest colours are turned into Arcla's own variables and stored in
   * the space, so two spaces can use two themes and a restart paints at once. */

  // Firefox draws its built-in Light and Dark from its own style sheets; their manifests carry no colours.
  BUILTIN_THEME_COLORS: {
    "firefox-compact-light@mozilla.org": { frame: "#f0f0f4", toolbar: "#f9f9fb", tab_background_text: "#15141a", tab_line: "#0061e0" },
    "firefox-compact-dark@mozilla.org": { frame: "#1c1b22", toolbar: "#2b2a33", tab_background_text: "#fbfbfe", tab_line: "#00ddff" },
  },
  // "System theme - auto" is what a colour space with Appearance Auto already is.
  SKIP_THEMES: ["default-theme@mozilla.org"],
  PALETTE_COLOR: /^rgba?\(\d{1,3}, \d{1,3}, \d{1,3}(, (0|1|0?\.\d{1,3}))?\)$/,

  installedThemes: null, // [{ id, name, palette }] once read

  themePaletteOf(sp) {
    return sp?.theme?.palette || null;
  },

  validTheme(t) {
    if (!t || typeof t != "object" || typeof t.id != "string" || !t.id || t.id.length > 200) {
      return null;
    }
    const palette = this.validPalette(t.palette);
    if (!palette) {
      return null;
    }
    return { id: t.id, name: typeof t.name == "string" ? t.name.slice(0, 60) : "Theme", palette };
  },

  validPalette(p) {
    if (!p || typeof p != "object") {
      return null;
    }
    const out = {};
    for (const k of ["bg1", "bg2", "fg", "muted", "accent", "active"]) {
      if (typeof p[k] != "string" || !this.PALETTE_COLOR.test(p[k])) {
        return null;
      }
      out[k] = p[k];
    }
    // The theme's own accent, however faint on the sidebar (palettes saved before it had none).
    out.vivid = typeof p.vivid == "string" && this.PALETTE_COLOR.test(p.vivid) ? p.vivid : out.accent;
    out.dark = !!p.dark;
    return out;
  },

  /* Arcla's variables from a theme manifest's `theme` (or `dark_theme`) section. Themes that are
   * mostly a picture give their frame colour only; Nova themes and others with a CSS gradient
   * background give the gradient's two ends. Text is kept readable whatever the theme says. */
  themePalette(theme) {
    const c = theme?.colors || {};
    const rgba = v => {
      if (Array.isArray(v) && v.length >= 3) {
        return { r: +v[0] || 0, g: +v[1] || 0, b: +v[2] || 0, a: v.length > 3 ? +v[3] : 1 };
      }
      if (typeof v == "string" && v.length < 100) {
        return InspectorUtils.colorToRGBA(v);
      }
      return null;
    };
    const mix = (x, y, t) => ({ r: x.r + (y.r - x.r) * t, g: x.g + (y.g - x.g) * t, b: x.b + (y.b - x.b) * t, a: 1 });
    const over = (x, under) => (x.a >= 1 ? { ...x, a: 1 } : mix(under, { ...x, a: 1 }, x.a));
    const lum = x => {
      const ch = v => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
      return 0.2126 * ch(x.r) + 0.7152 * ch(x.g) + 0.0722 * ch(x.b);
    };
    const contrast = (x, y) => {
      const [a, b] = [lum(x), lum(y)].sort((p, q) => q - p);
      return (a + 0.05) / (b + 0.05);
    };
    const fmt = (x, a) => {
      const n = v => Math.max(0, Math.min(255, Math.round(v)));
      return a == null ? `rgb(${n(x.r)}, ${n(x.g)}, ${n(x.b)})` : `rgba(${n(x.r)}, ${n(x.g)}, ${n(x.b)}, ${a})`;
    };
    const WHITE = { r: 255, g: 255, b: 255, a: 1 };
    const BLACK = { r: 0, g: 0, b: 0, a: 1 };

    let frame = rgba(c.frame || c.accentcolor);
    const gradient = (theme?.images?.additional_backgrounds || []).find(b => b && typeof b == "object" && typeof b["linear-gradient"] == "string");
    const stops = gradient
      ? (gradient["linear-gradient"].match(/#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)/gi) || []).map(rgba).filter(Boolean)
      : [];
    if (!frame && !stops.length) {
      return null;
    }
    frame = over(frame || stops[0], WHITE);
    let bg1 = frame;
    let bg2;
    if (stops.length >= 2) {
      bg1 = over(stops[0], frame);
      bg2 = over(stops[stops.length - 1], frame);
    } else {
      const toolbar = rgba(c.toolbar);
      bg2 = toolbar && over(toolbar, frame);
      if (!bg2 || Math.abs(lum(bg2) - lum(bg1)) < 0.01) {
        bg2 = mix(frame, lum(frame) < 0.18 ? WHITE : BLACK, 0.06);
      }
    }
    let bg = mix(bg1, bg2, 0.5);
    const LIGHT_TEXT = { r: 251, g: 251, b: 254, a: 1 };
    const DARK_TEXT = { r: 21, g: 20, b: 26, a: 1 };
    const worst = x => Math.min(contrast(x, bg1), contrast(x, bg2));
    // The theme's text colour, moved toward white or black (whichever needs the smaller move) until it reads.
    const nudge = (x, min, targets) => {
      let best = null;
      for (const target of targets) {
        for (let t = 0; t <= 1.001; t += 0.05) {
          const y = mix(x, target, t);
          if (worst(y) >= min) {
            if (!best || t < best.t) {
              best = { t, y };
            }
            break;
          }
        }
      }
      return best ? best.y : targets.reduce((p, q) => (worst(q) > worst(p) ? q : p));
    };
    const text = rgba(c.tab_background_text || c.textcolor || c.toolbar_text);
    let fg = nudge(text ? over(text, bg) : lum(bg) < 0.18 ? LIGHT_TEXT : DARK_TEXT, 4.5, [DARK_TEXT, LIGHT_TEXT]);
    if (worst(fg) < 4.5) {
      // A mid-tone colour (a strong red, say) that no text reads on everywhere: keep the text on the
      // theme's own side, light or dark, and deepen or lighten the background just enough.
      const lightText = text ? lum(over(text, bg)) > lum(bg) : lum(bg) < 0.18;
      fg = lightText ? LIGHT_TEXT : DARK_TEXT;
      const away = lightText ? BLACK : WHITE;
      const fix = x => {
        for (let t = 0; t <= 1.001; t += 0.05) {
          const y = mix(x, away, t);
          if (contrast(fg, y) >= 4.5) {
            return y;
          }
        }
        return away;
      };
      bg1 = fix(bg1);
      bg2 = fix(bg2);
      bg = mix(bg1, bg2, 0.5);
    }
    // Light text means a dark space: Firefox's own parts (menus, scroll bars) are drawn dark to match.
    const dark = lum(fg) > lum(bg);
    const muted = nudge(mix(fg, bg, 0.3), 3.5, [dark ? LIGHT_TEXT : DARK_TEXT]);
    const candidates = [c.tab_line, c.popup_highlight, c.icons_attention, c.toolbar_field_border_focus, c.icons].map(rgba);
    const accent = candidates.find(x => x && x.a > 0.5 && contrast(x, bg) >= 2) || fg;
    // The AI panel draws its accent on its own card, not on the sidebar, so it takes the theme's first
    // real colour (not a grey) even where that is too faint on the sidebar (Alpenglow's lavender).
    const chroma = x => Math.max(x.r, x.g, x.b) - Math.min(x.r, x.g, x.b);
    const vivid = [...candidates, rgba(c.focus_outline), rgba(c.sidebar_highlight)].find(x => x && x.a > 0.5 && chroma(x) >= 40) || accent;
    return {
      bg1: fmt(bg1),
      bg2: fmt(bg2),
      fg: fmt(fg),
      muted: fmt(muted),
      accent: fmt({ ...accent, a: 1 }),
      vivid: fmt({ ...vivid, a: 1 }),
      active: dark ? fmt(fg, 0.16) : "rgba(255, 255, 255, 0.7)",
      dark,
    };
  },

  async readTheme(addon, ExtensionData) {
    if (this.SKIP_THEMES.includes(addon.id)) {
      return null;
    }
    let manifest = { theme: { colors: this.BUILTIN_THEME_COLORS[addon.id] } };
    if (!this.BUILTIN_THEME_COLORS[addon.id]) {
      const data = new ExtensionData(addon.getResourceURI());
      await data.loadManifest();
      manifest = data.manifest;
    }
    // A theme's own look, as its swatch shows it. Its `dark_theme` variant (used by Firefox when the
    // system is dark) is not: a space on a theme is already light or dark, and has no Appearance.
    const palette = this.themePalette(manifest?.theme);
    return palette && this.validTheme({ id: addon.id, name: addon.name, palette });
  },

  /* Read the installed themes, keep the spaces' stored colours current, and quietly give a space
   * whose theme was uninstalled its colour back. */
  async refreshThemes() {
    const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
    const { ExtensionData } = ChromeUtils.importESModule("resource://gre/modules/Extension.sys.mjs");
    const list = [];
    for (const addon of await AddonManager.getAddonsByTypes(["theme"])) {
      try {
        const t = await this.readTheme(addon, ExtensionData);
        if (t) {
          list.push(t);
        }
      } catch (e) {
        console.warn("Arcla: could not read the colours of theme", addon.id, e);
      }
    }
    if (window.closed) {
      return;
    }
    this.installedThemes = list;
    let changed = false;
    for (const sp of this.spaces) {
      if (!sp.theme) {
        continue;
      }
      const now = list.find(t => t.id == sp.theme.id);
      if (now) {
        if (JSON.stringify(now) != JSON.stringify(sp.theme)) {
          sp.theme = now;
          changed = true;
        }
      } else if (!(await AddonManager.getAddonByID(sp.theme.id))) {
        sp.theme = null;
        changed = true;
      }
    }
    if (changed) {
      this.saveState();
      this.render();
    }
    this._editorThemes?.();
  },

  watchThemes() {
    const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
    const refresh = addon => {
      if (addon.type == "theme") {
        this.refreshThemes().catch(e => console.error("Arcla: could not read the installed themes", e));
      }
    };
    const listener = { onInstalled: refresh, onUninstalled: refresh };
    AddonManager.addAddonListener(listener);
    window.addEventListener("unload", () => AddonManager.removeAddonListener(listener), { once: true });
    refresh({ type: "theme" });
  },

  setSpaceTheme(sp, theme) {
    sp.theme = theme ? this.validTheme(theme) : null;
    this.saveState();
    this.render();
  },

  openThemesPage() {
    this.editor.hidePopover();
    BrowserAddonUI.openAddonsMgr("addons://list/theme");
  },

  /* ---------- Tabs: spaces and pinned rows ---------- */

  setUpTabs() {
    const container = gBrowser.tabContainer;
    for (const tab of gBrowser.tabs) {
      this.adoptTab(tab, true);
      // The blank tab a window starts with counts as opened blank too (see closeIfBlank).
      try {
        const blank = this.restoring(tab)
          ? this.restoresBlank(tab)
          : isBlankPageURL(tab.linkedBrowser.currentURI.spec) && !tab.hasAttribute("busy") && !this.addressOnTheWay(tab.linkedBrowser);
        tab.toggleAttribute("arcla-opened-blank", blank);
      } catch (ex) {}
      this.markBlank(tab);
    }
    container.addEventListener("TabOpen", e => {
      // Only a tab opened without an address (New Tab) may close itself when left: see closeIfBlank.
      // One opened on a link is blank too at this point, but already has its load under way.
      const opened = e.target;
      // The row is already in the list but not drawn yet, and Firefox only starts the tab's load
      // after this event. Hide a tab with no page now, so it is never drawn for a frame, and settle
      // it once the task that opened it is done (still before the next paint): by then a tab
      // opened on an address has it as its typed value, one opened from a page has an opener, and
      // one reopened or duplicated is being restored.
      try {
        if (!opened.pinned && !opened.openerTab && isBlankPageURL(opened.linkedBrowser.currentURI.spec)) {
          opened.toggleAttribute("arcla-blank", true);
        }
      } catch (ex) {}
      // A page that opens a tab loads into it from its own process, and Firefox hears of the load
      // a moment later: until the first look below, that tab is a row.
      if (opened.openerTab) {
        opened.setAttribute("arcla-opening", "");
        setTimeout(() => opened.removeAttribute("arcla-opening"), 300);
      }
      Promise.resolve().then(() => {
        const browser = opened.linkedBrowser;
        let blank = false;
        try {
          blank = this.restoring(opened)
            ? this.restoresBlank(opened)
            : isBlankPageURL(browser.currentURI.spec) &&
              !this.addressOnTheWay(browser) &&
              !opened.openerTab &&
              !opened.hasAttribute("busy");
        } catch (ex) {}
        opened.toggleAttribute("arcla-opened-blank", blank);
        this.markBlank(opened);
      });
      // A blank page loads too, briefly, and reports nothing when it is done: look again shortly.
      for (const ms of [300, 1500]) {
        setTimeout(() => opened.isConnected && this.markBlank(opened), ms);
      }
      this.adoptTab(e.target, false);
      // Wait a turn: the tab that fills an empty space is marked just after it opens.
      Promise.resolve().then(() => {
        if (!e.target.hasAttribute(this.TAB_PLACEHOLDER) && !e.target.closing && !e.target._arclaSyncId) {
          this.dropPlaceholders(this.spaceOf(e.target), e.target);
        }
      });
    });
    gBrowser.addTabsProgressListener({
      onLocationChange: (browser, webProgress, request, uri) => {
        const tab = gBrowser.getTabForBrowser(browser);
        if (webProgress.isTopLevel && tab) {
          this.markBlank(tab);
        }
        if (webProgress.isTopLevel && tab?.hasAttribute(this.TAB_PLACEHOLDER) && !this.isHolder(tab) && !isBlankPageURL(uri.spec)) {
          this.setPlaceholder(tab, false);
          this.updateDivider();
        }
      },
    });
    // Rows slide into place (slideIn) only once the window and its saved session are there.
    SessionStore.promiseAllWindowsRestored.then(() => setTimeout(() => (this._settled = true), 500));
    container.addEventListener("SSTabRestoring", e => {
      // A tab restored from the session (or reopened) whose page is a blank one is a New Tab left
      // behind: not a row, and it closes itself when left, like one just opened.
      e.target.toggleAttribute("arcla-opened-blank", this.restoresBlank(e.target));
      this.markBlank(e.target);
      this.adoptTab(e.target, true);
      this.scheduleApply();
    });
    // The saved session is applied after the window opens; pick up each tab's saved space
    // and pinned state once it is in place.
    window.addEventListener("SSWindowRestored", () => {
      this.restoreActiveSpace();
      for (const tab of gBrowser.tabs) {
        this.adoptTab(tab, true);
      }
      this.applySpace();
    });
    container.addEventListener("TabSelect", e => {
      this.onTabSelect(e.target);
      // A moment later: when the tab is being closed, that is what brought the other one up; and a
      // tab that was just opened on an address is still blank for an instant before it starts loading.
      const previous = e.detail?.previousTab;
      setTimeout(() => this.closeIfBlank(previous), 400);
    });
    container.addEventListener("TabMove", e => {
      this.onTabMove(e.target);
      this.updateDivider();
    });
    for (const type of ["TabGroupCollapse", "TabGroupExpand"]) {
      container.addEventListener(type, () => this.scheduleMid());
    }
    window.addEventListener("resize", () => this.scheduleMid());
    // Any row that appears, goes or changes height moves the end of the list, which the divider and
    // New Tab are measured from: put them back at once.
    const list = document.getElementById("tabbrowser-arrowscrollbox");
    new MutationObserver(() => {
      this.updateDivider();
    }).observe(list, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "collapsed"] });
    new ResizeObserver(() => this.placeMid()).observe(list);
    container.addEventListener("TabPinned", () => this.scheduleApply());
    for (const type of ["TabPinned", "TabUnpinned", "TabOpen", "TabClose", "TabShow", "TabHide", "SSTabRestored"]) {
      // After the event: a closing tab is still counted while its own event runs.
      container.addEventListener(type, () => setTimeout(() => this.updateFavCols(), 0));
    }
    this.updateFavCols();
    container.addEventListener("TabUnpinned", e => {
      // A favorite dropped back into the list joins the space on screen.
      this.setSpace(e.target, this.activeId);
      this.scheduleApply();
    });
    container.addEventListener("TabClose", () => this.scheduleApply());
    for (const type of ["TabGrouped", "TabUngrouped", "TabGroupCreate", "TabGroupRemoved", "TabGroupExpand"]) {
      container.addEventListener(type, () => this.scheduleApply());
    }

    // Pages without an icon of their own get a coloured letter instead of the same globe.
    for (const tab of gBrowser.tabs) {
      this.updateLetter(tab);
    }
    container.addEventListener("TabOpen", e => this.updateLetter(e.target));
    container.addEventListener("TabAttrModified", e => {
      if (e.detail.changed.some(a => a == "label" || a == "image")) {
        this.updateLetter(e.target);
      }
      // A page that has finished loading (or failed to) settles whether the tab is blank.
      if (e.detail.changed.some(a => a == "busy" || a == "pending")) {
        this.markBlank(e.target);
      }
    });
  },

  updateLetter(tab) {
    // The rows of a GitHub folder have their own icon.
    if (tab.hasAttribute(this.TAB_GH) || tab.hasAttribute("arcla-gh-signin")) {
      tab.removeAttribute("arcla-letter");
      return;
    }
    const label = (tab.label || "").trim();
    let blank = true;
    try {
      blank = this.isEmptyPage(tab.linkedBrowser);
    } catch (e) {}
    const letter = blank ? "" : (label.match(/[\p{L}\p{N}]/u)?.[0] || "").toLocaleUpperCase();
    if (!letter) {
      tab.removeAttribute("arcla-letter");
      return;
    }
    let hash = 0;
    for (const ch of label) {
      hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
    }
    tab.setAttribute("arcla-letter", letter);
    tab.style.setProperty("--arcla-letter", JSON.stringify(letter));
    tab.style.setProperty("--arcla-letter-hue", String(hash % 360));
  },

  /* A folder is a Firefox tab group, started from the tab on screen or from the given tabs (those
   * that can go into one). */
  newFolder(tabs = [gBrowser.selectedTab]) {
    tabs = this.withOtherHalves(tabs).filter(t => !t.pinned && !t.hasAttribute(this.TAB_PLACEHOLDER) && !t.group);
    if (!tabs.length) {
      const tab = gBrowser.addTrustedTab("about:blank", { skipAnimation: true });
      this.setSpace(tab, this.activeId);
      tabs = [tab];
    }
    // At the top of the pinned section.
    const first = this.tabsIn(this.activeId).find(t => !tabs.includes(t) && !t.group && this.isRowPinned(t));
    const group = gBrowser.addTabGroup(this.rowsOf(tabs), {
      label: "New Folder",
      color: "grey",
      insertBefore: this.rowOf(first || tabs[0]),
      showCreateUI: true,
    });
    this.scheduleApply();
    return group;
  },

  /* The folder button (and New Folder in the sidebar's menu) makes an empty folder, as in Arc: at the
   * top of the pinned section, its name ready to type. Nothing moves into it. */
  newEmptyFolder(label = "New Folder", { edit = true } = {}) {
    const holder = this.makeHolder(this.activeId);
    const first = this.tabsIn(this.activeId).find(t => t != holder && !t.group && this.isRowPinned(t));
    this._ordering = true;
    let group;
    try {
      group = gBrowser.addTabGroup([holder], { label, color: "grey", insertBefore: this.rowOf(first || holder) });
    } finally {
      this._ordering = false;
    }
    this.applySpace();
    if (edit && group) {
      this.editFolderName(group);
    }
    return group;
  },

  isHolder(tab) {
    return !!tab?.hasAttribute(this.TAB_HOLDER);
  },

  /* A blank tab that is never a row, never selected and never counted (see TAB_HOLDER). */
  makeHolder(spaceId) {
    // (At the end: it may be for another space than the one on screen, whose top is no place for it.)
    const tab = gBrowser.addTrustedTab("about:blank", {
      skipAnimation: true,
      userContextId: this.containerOf(spaceId),
      tabIndex: Infinity,
    });
    tab.setAttribute(this.TAB_HOLDER, "true");
    SessionStore.setCustomTabValue(tab, this.TAB_HOLDER, "1");
    this.setPlaceholder(tab, true);
    this.setSpace(tab, spaceId);
    gBrowser.hideTab(tab);
    return tab;
  },

  /* Firefox removes a tab group as soon as its last tab has left (a moment later, when it notices),
   * so a folder whose last row leaves gets its holder at once, while that row is still on its way. */
  setUpFolders() {
    const container = gBrowser.tabContainer;
    // Deleting a folder, or Firefox's own Ungroup, is meant to end it: no holder for those.
    for (const type of ["TabGroupRemoveRequested", "TabGroupUngroup"]) {
      container.addEventListener(type, e => {
        e.target._arclaEnding = true;
      });
    }
    container.addEventListener("TabGrouped", e => {
      if (!this.isHolder(e.detail)) {
        // After Firefox has finished moving the tab in.
        const group = e.target;
        Promise.resolve().then(() => this.dropHolders(group));
      }
    });
    container.addEventListener("TabUngrouped", e => {
      const tab = e.detail;
      if (this.isHolder(tab)) {
        // Ungrouped along with the folder's rows: it is nothing outside a folder.
        Promise.resolve().then(() => {
          if (!tab.group && tab.isConnected && !tab.closing) {
            gBrowser.removeTab(tab, { animate: false });
          }
        });
      } else {
        this.keepFolder(e.target, tab);
      }
    });
    container.addEventListener("TabClose", e => {
      const tab = e.target;
      const into = e.detail?.adoptedBy;
      if (into) {
        // Moved to another window (a folder moved with its tabs, or a tab dragged across): nothing to
        // keep here. A holder that goes along stays one there.
        if (this.isHolder(tab)) {
          into.setAttribute(this.TAB_HOLDER, "true");
          into.setAttribute(this.TAB_PLACEHOLDER, "true");
          SessionStore.setCustomTabValue(into, this.TAB_HOLDER, "1");
          SessionStore.setCustomTabValue(into, this.TAB_PLACEHOLDER, "1");
          const other = into.ownerGlobal;
          other.setTimeout(() => {
            if (into.isConnected && !into.selected) {
              other.gBrowser.hideTab(into);
              other.Arcla?.dropHolders(into.group);
            }
          }, 0);
        }
        return;
      }
      if (tab.group && !this.isHolder(tab)) {
        this.keepFolder(tab.group, tab);
      }
    });
    // Firefox falls back to a hidden tab when no other is left to show: never to a holder.
    container.addEventListener("TabSelect", e => {
      const tab = e.target;
      if (!this.isHolder(tab)) {
        return;
      }
      const space = this.spaceOf(tab) || this.activeId;
      const other = this.tabsIn(space).find(
        t => t != tab && !t.hidden && !this.isHolder(t) && !t.closing && !t.hasAttribute("arcla-gh-signin")
      );
      this._switching = true;
      try {
        gBrowser.selectedTab = other || this.openBlankTab(space);
      } finally {
        this._switching = false;
      }
      gBrowser.hideTab(tab);
    });
  },

  /* The last row is leaving `group`: give the folder its holder so it stays, empty. */
  keepFolder(group, leaving) {
    if (!group?.isConnected || group._arclaEnding || group.tabs.some(t => t != leaving && !t.closing)) {
      return;
    }
    const space = (leaving && this.spaceOf(leaving)) || group.tabs.map(t => this.spaceOf(t)).find(Boolean) || this.activeId;
    const holder = this.makeHolder(space);
    this._ordering = true;
    try {
      group.addTabs([holder]);
    } finally {
      this._ordering = false;
    }
  },

  /* A folder with a real row in it does not need its holder. */
  dropHolders(group) {
    if (!group?.isConnected || !group.tabs.some(t => !this.isHolder(t) && !t.closing)) {
      return;
    }
    for (const tab of group.tabs.filter(t => this.isHolder(t) && !t.closing)) {
      gBrowser.removeTab(tab, { animate: false });
    }
  },

  /* The folder's name becomes a text box in place, as in Arc: Enter or a click elsewhere keeps the
   * new name, Escape the old one. */
  editFolderName(group) {
    const box = group.querySelector(".tab-group-label-container");
    if (!box || box.querySelector(".arcla-folder-name")) {
      return;
    }
    group.collapsed = false;
    const old = group.label;
    const input = this.el("input", { class: "arcla-folder-name", type: "text", maxlength: "60" });
    input.value = old;
    let done = false;
    const finish = keep => {
      if (done) {
        return;
      }
      done = true;
      const name = input.value.trim();
      if (keep && name) {
        group.label = name;
        this.onFolderRenamed?.(group);
      } else if (!old) {
        group.label = "New Folder";
      }
      input.remove();
      group.removeAttribute("arcla-editing");
    };
    // The name row would take these as a click on itself (open, close, drag).
    for (const type of ["mousedown", "mouseup", "click", "dblclick", "dragstart", "contextmenu"]) {
      input.addEventListener(type, e => e.stopPropagation());
    }
    input.addEventListener("keydown", e => {
      e.stopPropagation();
      if (e.key == "Enter") {
        e.preventDefault();
        finish(true);
      } else if (e.key == "Escape") {
        e.preventDefault();
        finish(false);
      }
    });
    input.addEventListener("blur", () => finish(true));
    group.setAttribute("arcla-editing", "true");
    box.append(input);
    // Once the folder is drawn (it may have only just been made).
    requestAnimationFrame(() => {
      if (!done) {
        input.focus();
        input.select();
      }
    });
    this._editingFolder = input;
    return input;
  },

  /* ---------- Right-click menu and drop zones: building the sidebar by hand ---------- */

  /* Arcla's own entries at the top of Firefox's tab menu; Firefox's pin and group entries are hidden. */
  setUpTabMenu() {
    const menu = document.getElementById("tabContextMenu");
    if (!menu) {
      return;
    }
    const item = (id, run) => {
      const mi = document.createXULElement("menuitem");
      mi.id = id;
      mi.addEventListener("command", () => {
        const tab = TabContextMenu.contextTab;
        if (tab) {
          // What an entry does goes by the tab that was right-clicked, as its label does.
          run(tab.multiselected ? gBrowser.selectedTabs : [tab], tab);
        }
      });
      return mi;
    };
    const sep = document.createXULElement("menuseparator");
    sep.id = "arcla-ctx-sep";
    menu.prepend(
      item("arcla-ctx-favorite", (tabs, tab) => this.setFavorite(tabs, !tab.pinned)),
      item("arcla-ctx-pin", (tabs, tab) => {
        const on = !this.isRowPinned(tab); // once: the first change can be to this very tab
        tabs.forEach(t => this.setPinned(t, on));
      }),
      item("arcla-ctx-folder", tabs => this.newFolder(tabs)),
      item("arcla-ctx-unfolder", tabs => this.rowsOf(tabs).forEach(row => this.ungroup(row))),
      this.moveMenu(),
      sep
    );
    menu.addEventListener("popupshowing", e => {
      if (e.target == menu && TabContextMenu.contextTab) {
        this.updateTabMenu(TabContextMenu.contextTab);
        // A GitHub folder's sign-in row is not a page to put next to another one (see arcla.css).
        const tab = TabContextMenu.contextTab;
        const tabs = tab.multiselected ? gBrowser.selectedTabs : [tab];
        menu.toggleAttribute("arcla-no-split", tabs.some(t => t.hasAttribute("arcla-gh-signin")));
      }
    });
  },

  /* "Move to Space": the other spaces, each a menu item. */
  moveMenu() {
    const menu = document.createXULElement("menu");
    menu.id = "arcla-ctx-space";
    menu.setAttribute("label", "Move to Space");
    const popup = document.createXULElement("menupopup");
    popup.id = "arcla-ctx-space-popup";
    menu.append(popup);
    popup.addEventListener("popupshowing", e => {
      if (e.target != popup) {
        return;
      }
      const tab = TabContextMenu.contextTab;
      const from = tab && this.spaceOf(tab);
      popup.replaceChildren(
        ...this.spaces
          .filter(s => s.id != from)
          .map(s => {
            const mi = document.createXULElement("menuitem");
            mi.setAttribute("label", s.icon ? `${s.icon} ${s.name}` : s.name);
            mi.dataset.space = s.id;
            mi.addEventListener("command", () => {
              const t = TabContextMenu.contextTab;
              if (t) {
                this.moveToSpace(t.multiselected ? gBrowser.selectedTabs : [t], s.id);
              }
            });
            return mi;
          })
      );
    });
    return menu;
  },

  /* Tabs moved to another space land at the top of its unpinned tabs, out of any folder. With other
   * logins there, they open again with those. Arcla stays on the space it is on. */
  moveToSpace(tabs, id) {
    const sp = this.spaces.find(s => s.id == id);
    tabs = this.withOtherHalves(tabs).filter(t => !t.pinned && !t.closing && this.spaceOf(t) != id);
    if (!sp || !tabs.length) {
      return;
    }
    const top = this.tabsIn(id).find(t => !this.isRowPinned(t) && !this.isHolder(t) && !this.isPeek(t));
    this._ordering = true;
    try {
      for (const row of this.rowsOf(tabs)) {
        this.ungroup(row);
        this.markPinned(row, false);
        for (const tab of this.tabsOf(row)) {
          this.setSpace(tab, id);
          if (tab.hasAttribute(this.TAB_PLACEHOLDER)) {
            this.setPlaceholder(tab, false);
          }
        }
        if (top && top != row && !this.tabsOf(row).includes(top)) {
          gBrowser.moveTabBefore(row, this.rowOf(top));
        } else if (!top) {
          // A space with no unpinned tab yet: after its last one, below its pinned rows and folders.
          const last = this.tabsIn(id).filter(t => !this.tabsOf(row).includes(t)).at(-1);
          if (last) {
            gBrowser.moveTabAfter(row, last.group || this.rowOf(last));
          }
        }
      }
    } finally {
      this._ordering = false;
    }
    this.reopen(tabs.filter(t => (t.userContextId || 0) != sp.container).map(t => [t, sp.container]));
    this.applySpace();
  },

  updateTabMenu(tab) {
    const set = (id, label, hidden) => {
      const mi = document.getElementById(id);
      mi.setAttribute("label", label);
      mi.hidden = hidden;
    };
    set("arcla-ctx-favorite", tab.pinned ? "Remove from Favorites" : "Add to Favorites", !!tab.splitview);
    set("arcla-ctx-pin", this.isRowPinned(tab) ? "Unpin" : "Pin", tab.pinned || !!tab.group);
    set("arcla-ctx-folder", "Move to New Folder", tab.pinned || !!tab.group);
    set("arcla-ctx-unfolder", "Remove from Folder", !tab.group);
    // A favorite belongs to its logins, not to a space; a GitHub folder's rows to their folder.
    document.getElementById("arcla-ctx-space").hidden =
      tab.pinned || this.spaces.length < 2 || (tab.multiselected ? gBrowser.selectedTabs : [tab]).some(t => t.pinned || t.group?.hasAttribute("arcla-github"));
  },

  /* With `at`, new favorites take that place among the favorites (as shown while dragging). */
  setFavorite(tabs, on, at) {
    // Firefox's pinned tabs (the favorites) cannot be in a split view.
    tabs = tabs.filter(t => !t.splitview);
    const favs = this.favsHere().filter(t => !tabs.includes(t));
    const before = on && at != null ? favs[at] : null;
    for (const tab of tabs) {
      if (on && !tab.pinned) {
        gBrowser.pinTab(tab);
        if (before) {
          gBrowser.moveTabBefore(tab, before);
        }
      } else if (!on && tab.pinned) {
        // Firefox puts it at the top of the list, among the pinned rows: it is an ordinary tab again.
        this._ordering = true;
        try {
          gBrowser.unpinTab(tab);
        } finally {
          this._ordering = false;
        }
        this.setPinned(tab, false);
      }
    }
    this.scheduleApply();
  },

  /* While a tab is dragged, two drop zones appear: over the favorites (or, with none yet, over the
   * space name) and over the divider. They are overlays, so nothing in the list shifts under the
   * pointer. Dropping on them makes the tab a favorite or a pinned row. */
  setUpTabDrops() {
    const TAB_TYPE = "application/x-moz-tabbrowser-tab";
    const side = document.getElementById("sidebar-container");
    // Firefox turns a tab dragged near the top of the list into one of its pinned tabs (a favorite
    // here) while there are none. In Arcla the top of the list is the pinned rows; favorites are
    // made on the drop zone.
    const dnd = gBrowser.tabContainer.tabDragAndDrop;
    if (dnd?._checkWithinPinnedContainerBounds) {
      dnd._checkWithinPinnedContainerBounds = () => {};
    }
    // Firefox's own shuffle of the favorites grid moves tiles by their width alone, without the
    // gaps between them, and wraps them by a row's height without its gap: tiles landed on top of
    // each other. Arcla moves them itself, from the places they were drawn in (moveFavTile).
    if (dnd?._animateExpandedPinnedTabMove) {
      dnd._animateExpandedPinnedTabMove = e => this.moveFavTile(e);
    }
    // Firefox finds the place for a dragged row from the row its top edge is over, and keeps the
    // last place while that edge is over nothing. Its list box starts at the favorites here, so a row
    // could be carried above the first row, where it is over nothing: the first row never made way,
    // and the row was only put first after it was let go. Like the start of Firefox's own strip, the
    // first row's place is as high as a dragged row goes.
    if (dnd?._animateTabMove) {
      const animate = dnd._animateTabMove.bind(dnd);
      dnd._animateTabMove = e => animate(this.keepBelowFirstRow(this.holdOverFolder(this.holdOverTab(e))));
    }
    const zone = (id, text, drop) => {
      const z = this.el("div", { id, class: "arcla-drop", text });
      z.hidden = true;
      z.addEventListener("dragover", e => {
        e.preventDefault();
        e.stopPropagation();
        e.dataTransfer.dropEffect = "move";
        z.setAttribute("over", "true");
        z.onover?.();
      });
      z.addEventListener("dragleave", e => {
        if (!z.contains(e.relatedTarget)) {
          z.removeAttribute("over");
          z.onout?.();
        }
      });
      z.addEventListener("drop", e => {
        e.preventDefault();
        e.stopPropagation();
        // Without this Firefox takes the drag as dropped outside the tabs and opens a new window.
        e.dataTransfer.dropEffect = "move";
        const tabs = this._dragTabs || [];
        const at = this._favAt;
        this.endTabDrag();
        drop(
          tabs.filter(t => t.isConnected && !t.closing),
          at
        );
      });
      side.append(z);
      return z;
    };
    // A dashed tile among the favorites shows the place the dragged tab would take (placeFavDrop).
    this.favDrop = zone("arcla-fav-drop", "", (tabs, at) => this.setFavorite(tabs, true, at));
    this.favTile = this.el("div", { class: "tile" });
    this.favDrop.append(this.favTile);
    this.favDrop.onover = () => this.setFavGrow(true);
    this.favDrop.onout = () => this.setFavGrow(false);
    // The favorites part where the pointer is, to show the place the tab will take.
    this.favDrop.addEventListener("dragover", e => this.placeFavDrop(this.favIndexAt(e.clientX, e.clientY)));
    // What follows the pointer is the row itself (or its tile), not a thumbnail of the page. Firefox
    // sets a drag image of its own in its dragstart handler (a picture of the page, a white box until
    // the picture is ready, or the folder's label) and then, on Windows and macOS, swaps in the page
    // picture with updateDragImage once it has been taken, which overrode anything set after it. So
    // before Firefox's handler runs, this drag's own setDragImage is made to set an empty image and
    // its updateDragImage to do nothing. What Firefox asked for is kept in _dragImages for the tests.
    this.noDragImage = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
    this.noDragImage.width = this.noDragImage.height = 1;
    window.addEventListener(
      "dragstart",
      e => {
        const dt = e.dataTransfer;
        if (!dt || !(e.target instanceof Node) || !gBrowser.tabContainer.contains(e.target)) {
          return;
        }
        const name = el => (el ? `${el.localName}${el.id ? "#" + el.id : ""} ${el.width ?? ""}x${el.height ?? ""}` : String(el));
        const log = (this._dragImages = []);
        const set = dt.setDragImage.bind(dt);
        Object.defineProperty(dt, "setDragImage", {
          configurable: true,
          value: el => {
            log.push(["set", name(el), "empty"]);
            set(this.noDragImage, 0, 0);
          },
        });
        Object.defineProperty(dt, "updateDragImage", {
          configurable: true,
          value: el => log.push(["update", name(el), "ignored"]),
        });
        set(this.noDragImage, 0, 0);
        this.leaveSplitByDrag(e);
      },
      true
    );
    // The page that was on screen before a drag began: Firefox shows a tab as soon as it is pressed.
    gBrowser.tabContainer.addEventListener(
      "mousedown",
      e => {
        if (e.button != 0) {
          return;
        }
        this._shownBefore = gBrowser.selectedTab;
        this.dropPageShot();
        const press = (this._pressed = {});
        const from = e.target.nodeType == Node.ELEMENT_NODE ? e.target : e.target.parentElement;
        const row = from?.closest(".tabbrowser-tab")?.splitview;
        if (row) {
          // For the drag that may follow (leaveSplitByDrag); not kept when it was only a click. A split
          // that is not on screen yet is, once Firefox has switched to it: until then the page area
          // shows the tab before.
          const shoot = () => {
            this.shootPage();
            const shot = this._pageShot;
            setTimeout(() => this._pageShot == shot && !this._dragTabs && this.dropPageShot(), 1500);
          };
          if (row.tabs.includes(gBrowser.selectedTab)) {
            shoot();
          } else {
            const switched = () => this._pressed == press && row.tabs.includes(gBrowser.selectedTab) && !this._leftSplit && shoot();
            gBrowser.addEventListener("TabSwitchDone", switched, { once: true });
            setTimeout(() => gBrowser.removeEventListener("TabSwitchDone", switched), 1500);
          }
        }
      },
      true
    );
    // Over the page a dragged tab makes a split with the page on screen (placePageDrop).
    this.pageDrop = this.el(
      "div",
      { id: "arcla-page-drop", class: "arcla-drop" },
      this.el("div", { class: "fill" }),
      this.el("div", { class: "who dragged" }),
      this.el("div", { class: "who other" })
    );
    this.pageDrop.hidden = true;
    this.pageDrop.addEventListener("dragover", e => {
      e.preventDefault();
      e.stopPropagation();
      e.dataTransfer.dropEffect = "move";
      const box = this.pageDrop.getBoundingClientRect();
      this.pageDrop.setAttribute("side", e.clientX < box.left + box.width / 2 ? "left" : "right");
      if (!this.pageDrop.hasAttribute("seen")) {
        // The page as it is, before anything is drawn over it (for fadePage); the half shows from the next move.
        this.pageDrop.setAttribute("seen", "true");
        this.shootPage();
        return;
      }
      this.pageDrop.setAttribute("over", "true");
      gBrowser.tabContainer.setAttribute("arcla-over-page", "true");
    });
    this.pageDrop.addEventListener("dragleave", e => {
      if (!this.pageDrop.contains(e.relatedTarget)) {
        this.pageDrop.removeAttribute("over");
        gBrowser.tabContainer.removeAttribute("arcla-over-page");
      }
    });
    this.pageDrop.addEventListener("drop", e => {
      e.preventDefault();
      e.stopPropagation();
      // Without this Firefox takes the drag as dropped outside the tabs and opens a new window.
      e.dataTransfer.dropEffect = "move";
      const [dragged] = this._dragTabs || [];
      const other = this._pagePartner;
      // A split's first tab is on the left (on the right in a right-to-left language).
      const first = (this.pageDrop.getAttribute("side") == "left") != document.documentElement.matches(":-moz-locale-dir(rtl)");
      const before = this.rowBoxes(); // as drawn, before the drag's own state is put back
      this.endTabDrag();
      this.makeSplit(other, dragged, { swap: first, before });
    });
    document.getElementById("browser").append(this.pageDrop);
    this.pinDrop = zone("arcla-pin-drop", "Pin", tabs => {
      for (const tab of tabs) {
        if (tab.pinned) {
          gBrowser.unpinTab(tab);
          this.setSpace(tab, this.activeId);
        }
        this.ungroup(this.rowOf(tab));
        this.setPinned(tab, true);
      }
      this.scheduleApply();
    });
    this.pinDrop.onover = () => this.setOverPin(true);
    this.pinDrop.onout = () => this.setOverPin(false);

    gBrowser.tabContainer.addEventListener("dragstart", e => {
      // A drag that starts on the title has the text itself as its target, not an element.
      const from = e.target.nodeType == Node.ELEMENT_NODE ? e.target : e.target.parentElement;
      // (On the edge of a split, or between its two tabs, the split itself.)
      const row = from?.closest(".tabbrowser-tab, tab-split-view-wrapper");
      const tab = this.isSplit(row) ? row.tabs.find(t => t.selected) || row.tabs[0] : row;
      if (!tab || !e.dataTransfer?.types.includes(TAB_TYPE)) {
        this.rejoinSplit(); // Firefox did not start a drag of the tab that was taken out of its split for it
        return;
      }
      // A split view is dragged whole, by either half.
      this._dragTabs = this.withOtherHalves(tab.multiselected ? gBrowser.selectedTabs : [tab]);
      this.watchTabDrag();
      this.startOutOfSplit(tab, e);
      this.fillFavTile(tab);
      // A favorite: note where every tile is drawn, before Firefox takes the dragged one out of the
      // grid (on the first dragover). These places are the slots the tiles move between.
      this._favDrag = null;
      if (tab.pinned) {
        const tiles = this.favsHere();
        const r = tab.getBoundingClientRect();
        this._favDrag = {
          tab,
          tiles,
          slots: tiles.map(t => t.getBoundingClientRect()),
          from: tiles.indexOf(tab),
          at: tiles.indexOf(tab),
          grabX: e.clientX - r.x,
          grabY: e.clientY - r.y,
        };
      }
      // Before Firefox measures the rows (on the first dragover): see the gap rules in arcla.css.
      this._midFrozen = this.divider.getBoundingClientRect().top;
      // Nothing above the line (no pinned row, no folder) and the dragged tabs are from below it: see placeMid.
      const up = t => !t.pinned && (t.group || this.isRowPinned(t));
      this._nothingAbove = !this._dragTabs.some(t => t.pinned || up(t)) && !this.tabsIn(this.activeId).some(up);
      if (this.isDragged(this._gapRow)) {
        const next = this.tabsIn(this.activeId).find(
          t =>
            !this.isRowPinned(t) &&
            !t.hidden &&
            !this.isPeek(t) &&
            !t.hasAttribute("arcla-blank") &&
            !t.hasAttribute(this.TAB_PLACEHOLDER) &&
            !this._dragTabs.includes(t)
        );
        this.rowOf(next)?.setAttribute("arcla-gap-next", "true");
      }
      this.scheduleMid();
      // After Firefox has started the drag: changing the document inside dragstart can cancel it.
      // Firefox can cancel the drag right after dragstart (a tiny move, a click), and then no
      // dragend comes: nothing is shown unless the drag is really on by then.
      clearTimeout(this._dropZonesTimer);
      this._dropZonesTimer = setTimeout(() => {
        if (!this._dragTabs) {
          return;
        }
        if (!this.dragSession()) {
          this.rejoinSplit();
          this.endTabDrag();
          return;
        }
        if (!tab.pinned && !this._dragTabs.some(t => t.splitview)) {
          this.placeFavDrop();
        }
        gBrowser.tabContainer.setAttribute("arcla-dragging", "true");
        this.placePageDrop(tab);
        // With rows already pinned, a tab is pinned by dropping it between them. The slot on the
        // divider is for when there is nothing to drop between (and for a favorite on its way down).
        const anyPinned = this.tabsIn(this.activeId).some(t => this.isRowPinned(t) && !this._dragTabs.includes(t));
        if (tab.pinned || (!this.isRowPinned(tab) && !anyPinned)) {
          this.pinDrop.hidden = false;
          this.placePinDrop();
        }
      }, 0);
    });
    // Over a folder the tab goes into it. Firefox's drag code decides by the dragged row's edge and
    // not the pointer, so it misses a closed folder and the folder's name row: Arcla decides here, by
    // the pointer, and shows it (see setFolderDrop).
    window.addEventListener(
      "dragover",
      e => {
        if (this._dragTabs) {
          const zone = e.target.closest?.(".arcla-drop");
          // (A copy, with Ctrl or Option held, is Firefox's to place: the tab itself does not move.)
          this.trackSplitDrop(zone || e.dataTransfer.dropEffect == "copy" ? null : e.clientX, e.clientY);
          const folder = zone || this._split?.shown ? null : this.folderDropAt(e.clientX, e.clientY);
          this.setFolderDrop(folder);
          if (!folder) {
            this.placeOverTab(e.clientY);
          }
        }
      },
      true
    );
    // A tab dragged out of its split and let go of nowhere (Esc, or over nothing that takes it) is put
    // back. This is after Firefox's own dragend handler, which puts the list's rows back, and which
    // lets the event come no further when it makes a new window of the tab: then it is not put back.
    window.addEventListener("dragend", () => {
      const left = this._leftSplit;
      if (left && !left.dropped) {
        setTimeout(() => this.rejoinSplit(left), 0);
      }
    });
    // Out of the window: no more dragover comes to say that the pointer is not over the tab.
    window.addEventListener("dragleave", e => !e.relatedTarget && this.clearSplitDrop(), true);
    for (const type of ["dragend", "drop"]) {
      // After the zone's own drop handler, which still needs the dragged tabs.
      window.addEventListener(
        type,
        e => {
          const split =
            type == "drop" &&
            e.dataTransfer.dropEffect != "copy" &&
            !e.target.closest?.(".arcla-drop") &&
            this._split?.shown == "ready"
              ? this._split.over
              : null;
          if (split && this._dragTabs) {
            // Arcla's drop, not Firefox's, which would move the tab in the list.
            e.preventDefault();
            e.stopPropagation();
            e.dataTransfer.dropEffect = "move";
            const [dragged] = this._dragTabs;
            // At once: a frame drawn before the split is made would show the two rows apart again.
            const before = this.rowBoxes();
            const swap = !!this._split.swap;
            this.endTabDrag();
            this.makeSplit(split, dragged, { before, swap });
            return;
          }
          // A tab dragged out of its split has gone somewhere. A copy has not (Firefox puts a new tab
          // there): its split is put back, once Firefox has dropped.
          if (this._leftSplit && type == "drop") {
            const left = this._leftSplit;
            left.dropped = true;
            if (e.dataTransfer.dropEffect == "copy") {
              setTimeout(() => this.rejoinSplit(left), 0);
            }
          }
          const tabs = type == "drop" && !e.target.closest?.(".arcla-drop") ? this._dragTabs : null;
          const y = e.clientY;
          const folder = type == "drop" && this.folderDropAt(e.clientX, y);
          const held = this.heldRow; // (gone once the drag has ended, below)
          // Where the divider is drawn as the tab is let go: above it the tab is pinned.
          const side = document.getElementById("sidebar-container").getBoundingClientRect();
          const line = this.divider.getBoundingClientRect();
          const overSide = e.clientX >= side.left && e.clientX <= side.right;
          const pinned = overSide && line.height ? y < line.top + line.height / 2 : null;
          const groupsBefore = new Map((tabs || []).map(t => [t, t.group]));
          // Where closed folders are drawn now: Firefox moves their rows back once it has dropped.
          const closedAt = new Map(
            (gBrowser.tabGroups || [])
              .filter(g => g.collapsed)
              .map(g => [g, g.querySelector(".tab-group-label-container").getBoundingClientRect()])
          );
          // Before Firefox measures the dragged row for its drop animation.
          this.setFolderDrop(null);
          // The tab was showing as a favorite tile when it was let go, but the drop itself went to
          // something else (the list had just moved to make room): it still becomes a favorite.
          const asFavorite = !!this._favGrow;
          const at = this._favAt;
          // A dragged favorite followed the pointer without delay; from here it slides into its place.
          if (this._favDrag) {
            this._favDrag.tab.style.transition = "";
          }
          setTimeout(() => {
            if (tabs && asFavorite) {
              this.setFavorite(
                tabs.filter(t => t.isConnected && !t.closing),
                true,
                at
              );
            } else if (tabs && folder) {
              this.dropIntoFolder(tabs, folder);
            } else if (tabs) {
              this.leaveClosedFolders(tabs, groupsBefore, closedAt, y);
              // (A page can take the drop too: that moves nothing in the list.)
              if (overSide) {
                this.dropAboveFirstRow(tabs, y, held);
              }
              if (pinned != null) {
                this.pinByDivider(tabs, pinned);
              }
            }
            this.endTabDrag();
          }, 0);
        },
        true
      );
    }
  },

  /* The place among the favorites (four to a row, 8 apart) that a tab dragged from the list would
   * take, and around it and the grid the area that takes the drop. The place is `at` (where the
   * pointer is over the favorites; the end of them until then): the favorites from there on move
   * one place on to leave it open. When the row is full, or there are no favorites yet, one more
   * place means a new row: the list moves down to make room for it while the pointer is over the
   * favorites (setFavGrow), and until then the place is the end and is not drawn. */
  placeFavDrop(at) {
    const side = document.getElementById("sidebar-container").getBoundingClientRect();
    const strip = document.getElementById("tabbrowser-tabs").getBoundingClientRect();
    const favs = this.favsHere();
    const n = favs.length;
    // Favorites fill their row; while a tab is dragged they move up to leave the next place free.
    this._favRoom = true;
    const cols = this.updateFavCols();
    const width = (side.width - 16 - 8 * (cols - 1)) / cols;
    const left = side.x + 8;
    const top = n ? document.getElementById("pinned-tabs-container").getBoundingClientRect().top : strip.top + 10;
    const rows = Math.ceil(n / 4);
    const newRow = n % 4 == 0;
    this._favGrowBy = !newRow ? 0 : n ? 52 : 54;
    const grown = newRow && this._favGrow;
    at = Math.max(0, Math.min(n, at ?? this._favAt ?? n));
    if (newRow && !grown) {
      at = n;
    }
    this._favAt = at;
    const slot = i => ({ x: left + (i % cols) * (width + 8), y: top + Math.floor(i / cols) * 52 });
    this.shiftTiles(favs.map((t, i) => [t, slot(i), slot(i < at ? i : i + 1)]));
    // A new row shows its tile only once the pointer is over the favorites and the list has made
    // room: there is nowhere to draw it before that (a squashed stub read as a glitch).
    const tile = { ...slot(at), height: newRow && !grown ? 0 : 44 };
    const zoneTop = top - 4;
    // Collapsed, the drop area reaches half way down the space name so that it is easy to enter.
    const zoneBottom = newRow && !grown ? this.spaceHead.getBoundingClientRect().top + 14 : slot(n).y + 44 + 4;
    this._favSlots = { n: newRow && !grown ? n : n + 1, slot, width };
    Object.assign(this.favDrop.style, {
      left: left + "px",
      width: side.width - 16 + "px",
      top: zoneTop + "px",
      height: zoneBottom - zoneTop + "px",
    });
    Object.assign(this.favTile.style, {
      left: tile.x - left + "px",
      top: tile.y - zoneTop + "px",
      width: width + "px",
      height: tile.height + "px",
    });
    this.favTile.hidden = !tile.height;
    this.favDrop.hidden = false;
  },

  /* The dragover event Firefox moves a dragged row by, with the pointer held low enough that the
   * row's top edge is no higher than the first row's place (where the first row is laid out, not
   * where it has moved to make way). Higher up, a row is over the favorites' drop area anyway. */
  keepBelowFirstRow(event) {
    const dragged = event.dataTransfer?.mozGetDataAt("application/x-moz-tabbrowser-tab", 0);
    const data = dragged?._dragData;
    if (!data || dragged.pinned) {
      return event;
    }
    const moving = new Set(data.movingTabs);
    const box = e => (e.classList.contains("tab-group-label") ? e.closest(".tab-group-label-container") : e);
    const first = gBrowser.tabContainer.dragAndDropElements
      .filter(e => !moving.has(e) && !e.pinned)
      .map(box)
      .find(e => e?.getBoundingClientRect().height > 0);
    if (!first) {
      return event;
    }
    // (screenY, as Firefox uses it here, leaves out the moves made with transforms; the dragged row
    // itself is held at its old place, which is the first row's when it was the first row.)
    const lowest = data.screenY + Math.min(first.screenY, dragged.screenY) - dragged.screenY;
    if (event.screenY >= lowest) {
      return event;
    }
    return {
      dataTransfer: event.dataTransfer,
      target: event.target,
      originalTarget: event.originalTarget,
      clientX: event.clientX,
      clientY: event.clientY + lowest - event.screenY,
      screenX: event.screenX,
      screenY: lowest,
    };
  },

  /* Which place among the favorites (as laid out by placeFavDrop) is nearest the pointer. */
  favIndexAt(x, y) {
    const s = this._favSlots;
    if (!s) {
      return undefined;
    }
    let best = 0;
    let bestD = Infinity;
    for (let i = 0; i < s.n; i++) {
      const p = s.slot(i);
      const d = (x - p.x - s.width / 2) ** 2 + (y - p.y - 22) ** 2;
      if (d < bestD) {
        best = i;
        bestD = d;
      }
    }
    return best;
  },

  /* Move tiles from where they are laid out (`base`) to where they are to be shown (`to`), as
   * [tile, base, to]. They slide along their row; when one has to go to another row, all of them
   * move at once instead, since sliding there it would pass over the others. */
  shiftTiles(moves) {
    const shift = (this._tileShift ||= new Map());
    const next = moves.map(([el, base, to]) => [el, to.x - base.x, to.y - base.y]);
    const old = el => shift.get(el) || [0, 0];
    const changed = next.filter(([el, dx, dy]) => Math.abs(old(el)[0] - dx) > 0.5 || Math.abs(old(el)[1] - dy) > 0.5);
    if (!changed.length) {
      return;
    }
    const jump = changed.some(([el, , dy]) => Math.abs(old(el)[1] - dy) > 0.5);
    for (const [el, dx, dy] of jump ? next : changed) {
      if (jump) {
        el.style.transition = "none";
      }
      el.style.transform = Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5 ? `translate(${dx}px, ${dy}px)` : "";
      shift.set(el, [dx, dy]);
    }
    if (jump) {
      next[0][0].getBoundingClientRect();
      for (const [el] of next) {
        el.style.transition = "";
      }
    }
  },

  /* A favorite dragged within the grid (Firefox calls this on every dragover): the tile follows the
   * pointer, and the others move to the places they will have when it is dropped where the pointer
   * is. The places are where the tiles were drawn when the drag started; Firefox keeps the tiles
   * that stay laid out there while the dragged one is out of the grid. Below the grid, on its way
   * to the list, the others stay where they were. */
  moveFavTile(event) {
    const d = this._favDrag;
    const dragged = event.dataTransfer?.mozGetDataAt("application/x-moz-tabbrowser-tab", 0);
    if (!d || dragged != d.tab || !dragged._dragData) {
      return;
    }
    const side = document.getElementById("sidebar-container").getBoundingClientRect();
    const own = d.slots[d.from];
    const x = Math.min(Math.max(event.clientX - d.grabX, side.x + 8), side.right - 8 - own.width);
    const y = Math.min(Math.max(event.clientY - d.grabY, d.slots[0].y), side.bottom - own.height);
    dragged.style.transition = "none";
    const now = dragged.getBoundingClientRect();
    const m = new DOMMatrix(getComputedStyle(dragged).transform);
    const dx = x - (now.x - m.m41);
    const dy = y - (now.y - m.m42);
    dragged.style.transform = `translate(${dx}px, ${dy}px)`;

    const px = event.clientX;
    const py = event.clientY;
    const box = {
      left: Math.min(...d.slots.map(r => r.left)) - 4,
      right: Math.max(...d.slots.map(r => r.right)) + 4,
      top: Math.min(...d.slots.map(r => r.top)) - 4,
      bottom: Math.max(...d.slots.map(r => r.bottom)) + 4,
    };
    let at = d.from;
    if (px >= box.left && px <= box.right && py >= box.top && py <= box.bottom) {
      let bestD = Infinity;
      d.slots.forEach((r, i) => {
        const dist = (px - r.x - r.width / 2) ** 2 + (py - r.y - r.height / 2) ** 2;
        if (dist < bestD) {
          at = i;
          bestD = dist;
        }
      });
    }
    d.at = at;
    const rest = d.tiles.filter(t => t != dragged);
    this.shiftTiles(rest.map((t, j) => [t, d.slots[d.tiles.indexOf(t)], d.slots[j < at ? j : j + 1]]));
    // What Firefox's drop handler reads to put the tile in its new place.
    const data = dragged._dragData;
    data.animDropElementIndex = at;
    data.dropElement = rest.length ? rest[Math.min(at, rest.length - 1)] : undefined;
    data.dropBefore = rest.length ? at < rest.length : undefined;
  },

  /* Favorites fill their row, as in Arc: one is a wide tile, two are halves, four or more are
   * quarters. While a tab is dragged towards them, one more place is kept free for it. */
  updateFavCols() {
    const n = this.favsHere().length;
    const cols = Math.max(1, Math.min(4, n + (this._favRoom ? 1 : 0)));
    document.getElementById("pinned-tabs-container")?.style.setProperty("--arcla-fav-cols", cols);
    return cols;
  },

  /* The pointer came over the favorites with a tab (or left again): the dragged row turns into
   * its tile in the free place, and a full grid makes room for one more row. */
  setFavGrow(on) {
    if (!!this._favGrow == on) {
      return;
    }
    this._favGrow = on;
    if (!on) {
      this._favAt = undefined; // away from the favorites: the open place goes back to their end
    }
    const by = this._favGrowBy || 0;
    this.spaceHead.style.marginTop = on && by ? 12 + by + "px" : "";
    if (by && this._midFrozen != null) {
      this._midFrozen += on ? by : -by;
    }
    // The stub that hints at a new row is only worth showing once the pointer is there.
    document.getElementById("tabbrowser-tabs").toggleAttribute("arcla-over-fav", on);
    if (!this.favDrop.hidden) {
      this.placeFavDrop();
    }
    this.scheduleMid();
  },

  /* What the tile shows while the dragged tab is over it: the tab's own icon, or its letter. */
  fillFavTile(tab) {
    this.favTile.replaceChildren(this.iconOf(tab));
  },

  /* A copy of a tab's icon, or of its letter. */
  iconOf(tab) {
    const image = tab.getAttribute("image");
    let icon;
    // (A page still loading has its icon already, but not always a letter: an empty square showed.)
    if (image && (!tab.hasAttribute("busy") || !tab.getAttribute("arcla-letter"))) {
      icon = document.createElementNS("http://www.w3.org/1999/xhtml", "img");
      icon.src = image;
    } else {
      icon = this.el("span", { class: "letter", text: tab.getAttribute("arcla-letter") || "" });
      icon.style.background = `hsl(${tab.style.getPropertyValue("--arcla-letter-hue") || 250} 60% 40%)`;
    }
    return icon;
  },

  /* Firefox lets a dragged tab travel above the first row (its list starts at the favorites here),
   * and a tab dropped up there overlaps no row, so Firefox leaves it where it was. Dropped above
   * the middle of the first row, it becomes the first row. */
  dropAboveFirstRow(tabs, y, held) {
    const list = document.getElementById("tabbrowser-arrowscrollbox");
    const first = [...list.children].find(e =>
      e.localName == "tab-group"
        ? e.tabs.some(t => this.spaceOf(t) == this.activeId)
        : this.isRow(e) && !e.hidden && this.tabsOf(e).some(t => this.spaceOf(t) == this.activeId)
    );
    const box = first?.localName == "tab-group" ? first.querySelector(".tab-group-label-container") : first;
    const rect = box?.getBoundingClientRect();
    const head = this.spaceHead.getBoundingClientRect();
    // Over the first row the place is beside it on the side the pointer came from, as shown.
    const goesFirst = held && held.tab == first ? held.down : y <= rect?.top + rect?.height / 2;
    if (!rect?.height || y < head.top || !goesFirst) {
      return;
    }
    const above = first.localName == "tab-group" || this.isRowPinned(first);
    const rows = this.rowsOf(tabs.filter(t => t.isConnected && !t.closing && !t.pinned));
    for (const row of rows.filter(r => r != first).reverse()) {
      this.ungroup(row);
      this._ordering = true;
      try {
        gBrowser.moveTabBefore(row, first);
      } finally {
        this._ordering = false;
      }
      this.setPinned(this.tabsOf(row)[0], above);
    }
  },

  /* The folder a tab dragged to this point would go into, and the row it would go before (none: at
   * the end). A folder takes the tab over its name row and its rows (the gaps between them
   * included); a closed folder over its name row, as its first row. Rows are measured where they are
   * drawn, so with rows parted for the dragged one the place is the open one. */
  folderDropAt(x, y) {
    const dragged = this._dragTabs;
    const side = document.getElementById("sidebar-container").getBoundingClientRect();
    if (!dragged?.length || dragged.some(t => t.pinned) || x < side.left || x > side.right) {
      return null;
    }
    const drawn = e => {
      const r = e.getBoundingClientRect();
      return r.height ? r : null;
    };
    // A folder's name row is taken where it is laid out, not where Firefox has moved it to make way
    // for the dragged row: a folder that is the first row moves down as a row is carried up to it,
    // and would move out from under the pointer (while it is the target it stays: holdOverFolder).
    const laidOut = e => {
      const r = drawn(e);
      if (!r) {
        return null;
      }
      let dy = 0;
      try {
        dy = new DOMMatrixReadOnly(getComputedStyle(e).transform == "none" ? undefined : getComputedStyle(e).transform).m42;
      } catch (ex) {}
      return { top: r.top - dy, bottom: r.bottom - dy };
    };
    // A GitHub folder holds only what GitHub puts in it.
    const groups = (gBrowser.tabGroups || []).filter(g => !g.hasAttribute("arcla-elsewhere") && !g.hasAttribute("arcla-github"));
    for (const group of groups) {
      const label = laidOut(group.querySelector(".tab-group-label-container"));
      if (!label || y < label.top) {
        continue;
      }
      const rows = group.collapsed
        ? []
        : this.rowsOf(group.tabs.filter(t => !t.hidden && !dragged.includes(t)))
            .map(row => [row, drawn(row)])
            .filter(([, r]) => r);
      if (y <= label.bottom) {
        const first = group.collapsed ? this.rowOf(group.tabs.find(t => !dragged.includes(t))) : rows[0]?.[0];
        return { group, before: first || null, top: label.bottom, onLabel: true };
      }
      if (group.collapsed) {
        continue;
      }
      // Under the last row is outside the folder: there the tab is pinned after it (pinByDivider).
      const last = Math.max(label.bottom, ...rows.map(([, r]) => r.bottom));
      if (y <= last) {
        // Over a row the place is beside it on the side the pointer came from, as everywhere (heldBy).
        const held = this.heldRow;
        const isAbove = ([row, r]) => (held && held.tab == row ? !held.down : r.top + r.height / 2 <= y);
        const above = rows.filter(isAbove);
        return {
          group,
          before: rows.find(row => !isAbove(row))?.[0] || null,
          top: Math.max(label.bottom, ...above.map(([, r]) => r.bottom)),
        };
      }
    }
    return null;
  },

  /* While a dragged tab is over a folder, the folder's name row is lit, a closed folder shows open,
   * and the dragged row takes the indent of the rows in the folder and is drawn where it will land:
   * right under the name row or the folder's row above the pointer, so that neither is covered. */
  setFolderDrop(target) {
    const group = target?.group || null;
    for (const g of gBrowser.tabGroups || []) {
      g.toggleAttribute("arcla-drop-into", g == group);
    }
    for (const row of this.allRows()) {
      row.toggleAttribute("arcla-into-folder", !!group && this.isDragged(row));
    }
    this._folderTop = group ? target.top : null;
    this._folderOnLabel = !!target?.onLabel;
    cancelAnimationFrame(this._folderFrame);
    if (!group) {
      // (A tab that is half of a split-to-be stays in that row: placeOverTab.)
      if (this._split?.shown != "ready") {
        for (const row of this._dragTabs ? this.rowsOf(this._dragTabs) : this.allRows()) {
          row.style.removeProperty("translate");
        }
      }
      return;
    }
    // After Firefox has placed the dragged row for this move (its handler runs after this one).
    this._folderFrame = requestAnimationFrame(() => {
      const row = this.rowOf(this._dragTabs?.[0]);
      if (this._folderTop == null || !row) {
        return;
      }
      const now = parseFloat(row.style.getPropertyValue("translate").split(" ")[1]) || 0;
      const by = this._folderTop + 1 - (row.getBoundingClientRect().top - now);
      for (const r of this.rowsOf(this._dragTabs)) {
        r.style.setProperty("translate", `0 ${Math.round(by)}px`);
      }
    });
  },

  /* The dragover event Firefox moves a dragged row by, while the pointer is over a folder's name row:
   * as if the pointer were where the row is drawn (right under the name, setFolderDrop), so that
   * Firefox makes way there, inside the folder, and does not move the name row out of the way. */
  holdOverFolder(event) {
    const dragged = event.dataTransfer?.mozGetDataAt("application/x-moz-tabbrowser-tab", 0);
    const data = dragged?._dragData;
    if (this._folderTop == null || !this._folderOnLabel || !data || dragged.pinned) {
      return event;
    }
    // Firefox draws the row at its laid-out place moved by how far the pointer has moved.
    const laidTop = dragged.screenY - window.mozInnerScreenY;
    const screenY = data.screenY + (this._folderTop + 1 - laidTop);
    return {
      dataTransfer: event.dataTransfer,
      target: event.target,
      originalTarget: event.originalTarget,
      clientX: event.clientX,
      clientY: event.clientY + screenY - event.screenY,
      screenX: event.screenX,
      screenY,
    };
  },

  /* Firefox puts a tab into a closed folder once it has been dragged over the folder's name for a
   * moment, even when it is let go elsewhere. Arcla decides folders by the pointer (folderDropAt):
   * a tab that was not let go over the folder comes back out, next to it on the side it was let go. */
  leaveClosedFolders(tabs, groupsBefore, closedAt, y) {
    for (const row of this.rowsOf(tabs)) {
      const tab = this.tabsOf(row)[0];
      const group = tab?.group;
      const label = closedAt.get(group);
      if (!label || !group.collapsed || groupsBefore.get(tab) == group || !tab.isConnected) {
        continue;
      }
      this._ordering = true;
      try {
        this.ungroup(row);
        if (y < label.top + label.height / 2) {
          gBrowser.moveTabBefore(row, group);
        } else {
          gBrowser.moveTabAfter(row, group);
        }
      } finally {
        this._ordering = false;
      }
    }
  },

  /* A tab let go above the divider is pinned and one let go below it is not, whatever is next to it:
   * Firefox's order is the same for the last place above the divider and the first one below it,
   * and a folder next to the tab is not a pinned tab that the rules in onTabMove could go by. */
  pinByDivider(tabs, pinned) {
    for (const tab of tabs) {
      if (tab.isConnected && !tab.closing && !tab.pinned && !tab.group && this.isRowPinned(tab) != pinned) {
        this.setPinned(tab, pinned);
      }
    }
  },

  /* Put dropped tabs into a folder, before a row of it or at its end. A closed folder opens: the
   * dragged tab is the one on screen (pressing on a row selects it), and Firefox keeps that one in
   * sight under a closed folder anyway, leaving it half open. */
  dropIntoFolder(tabs, { group, before }) {
    const rows = this.rowsOf(tabs.filter(t => t.isConnected && !t.closing && !t.pinned)).filter(row => row != before);
    if (!group.isConnected || !rows.length) {
      return;
    }
    group.collapsed = false;
    this._ordering = true;
    try {
      const outside = rows.filter(row => row.group != group);
      if (outside.length) {
        group.addTabs(outside);
      }
      for (const row of rows) {
        const last = this.rowOf(group.tabs.at(-1));
        if (before?.group == group) {
          gBrowser.moveTabBefore(row, before);
        } else if (last != row) {
          gBrowser.moveTabAfter(row, last);
        }
      }
    } finally {
      this._ordering = false;
    }
    this.scheduleApply();
  },

  /* The drag Firefox is running in this window, if any. */
  dragSession() {
    try {
      return Cc["@mozilla.org/widget/dragservice;1"].getService(Ci.nsIDragService).getCurrentSession(window);
    } catch (ex) {
      return window.windowUtils.dragSession;
    }
  },

  /* The slot for pinning, on the divider (its line through the slot's middle). It is drawn over the
   * sidebar, so it is placed again whenever the divider moves (placeMid). */
  placePinDrop() {
    const s = document.getElementById("sidebar-container").getBoundingClientRect();
    const d = this.divider.getBoundingClientRect();
    // (With nothing above the line it stays where the line is at rest, and reaches over the dragged
    // row while that is drawn in its place: see setOverPin.)
    const top = this._nothingAbove && this._lineRest != null ? this._lineRest : d.y;
    Object.assign(this.pinDrop.style, {
      left: s.x + 8 + "px",
      width: s.width - 16 + "px",
      top: top + d.height / 2 - 15 + "px",
      height: this._overPin ? "46px" : "30px",
    });
  },

  /* The pointer came over the Pin slot with a tab (or left it) and nothing is above the line: what a
   * drop would give is shown. The dragged row is drawn right above the line, in the slot's place, and
   * the line and New Tab move down a row for it (placeMid), all eased. (With rows above the line the
   * slot is on the line among them, and nothing has to move.) */
  setOverPin(on) {
    on = on && !!this._nothingAbove && this._lineRest != null && !!this._dragTabs;
    if (!!this._overPin == on) {
      return;
    }
    const ms = this.calm ? 0 : this.PIN_MS;
    const line = this.pinLineBy();
    clearTimeout(this._pinBackTimer);
    if (on) {
      let moves = this._pinBack;
      this._pinBack = null;
      if (moves) {
        moves.forEach(a => a.reverse()); // still on their way back: up again from where they are
      } else {
        const rows = this.rowsOf(this._dragTabs).filter(row => row.getBoundingClientRect().height);
        if (!rows.length) {
          return;
        }
        // From where the row is laid out and Firefox has moved it to; whatever else is moving it just
        // now (the last of a move away from a row it was held over) ends at nothing.
        const all = parseFloat(getComputedStyle(rows[0]).translate.split(" ")[1]) || 0;
        const own = parseFloat(rows[0].style.translate.split(" ")[1]) || 0;
        const by = this._lineRest - (rows[0].getBoundingClientRect().top - all) - own;
        moves = rows.map(row =>
          row.animate({ translate: ["0px 0px", `0px ${by}px`] }, { duration: ms, easing: "ease-out", fill: "both", composite: "add" })
        );
        moves.step = rows.reduce((sum, row) => sum + row.getBoundingClientRect().height, 0);
      }
      this._overPin = moves;
      this._pinLine = { from: line, to: moves.step, since: performance.now() };
    } else {
      const moves = this._overPin;
      this._overPin = null;
      moves.forEach(a => a.reverse());
      this._pinBack = moves;
      this._pinBackTimer = setTimeout(() => {
        moves.forEach(a => a.cancel());
        this._pinBack = null;
      }, ms + 40);
      this._pinLine = { from: line, to: 0, since: performance.now() };
    }
    this.pinDrop.toggleAttribute("holds", on);
    this.scheduleMid();
  },

  PIN_MS: 140,

  /* How far below its place the line is drawn for a row shown above it (setOverPin), on its way there or back. */
  pinLineBy() {
    const m = this._pinLine;
    if (!m) {
      return 0;
    }
    const f = this.calm ? 1 : Math.min(1, (performance.now() - m.since) / this.PIN_MS);
    return m.from + (m.to - m.from) * (1 - (1 - f) ** 2);
  },

  /* The drag is over: nothing of setOverPin is left (a drop on the slot has pinned the row by now, or does next). */
  endOverPin() {
    clearTimeout(this._pinBackTimer);
    for (const a of [...(this._overPin || []), ...(this._pinBack || [])]) {
      a.cancel();
    }
    this._overPin = this._pinBack = this._pinLine = null;
    this.pinDrop?.removeAttribute("holds");
  },

  /* Firefox does not always send dragend: not when the dragged tab has left the window (closed, or
   * dropped into another window) and not when it ends a drag it finds stale itself (its tab strip's
   * stale-drag check ends the session without one). So, like Zen, a drag's state does not wait for
   * it: it ends as soon as the pointer moves or a button is pressed or let go with no drag on, and a
   * timer checks every half second. A real drag runs the system's drag loop, which takes the mouse:
   * no mouse event reaches the window while it is on. */
  watchTabDrag() {
    if (!this._dragWatch) {
      const check = () => {
        if (this._dragTabs && !this.dragSession()) {
          this.endTabDrag();
        }
      };
      this._dragWatch = { check, timer: setInterval(check, 500) };
      for (const type of ["mousemove", "mousedown", "mouseup"]) {
        window.addEventListener(type, check, true);
      }
    }
  },

  /* ---------- Dropping a tab on another one: a split view ----------
   * Between two rows a dragged tab is moved, as ever. Kept over a row for a moment it makes a split
   * with it (docs/firefox/19-split-view.png): first that row is lit and the dragged one gets small,
   * so that both names can be read; then the split shows as it will be, and a drop makes it.
   * A hand is never still, so what counts is where the pointer is on average, up and down only: it
   * has to stop travelling along the list, not to stop moving (a drag past a row keeps travelling).
   *
   * Firefox moves a row out of the way as soon as the dragged one covers enough of it, so the pointer would
   * never be over a row for long. Arcla has it wait until the pointer is past the row's middle, on the
   * side it was going to: Firefox is told that the dragged row is right beside that one, on the side
   * it came from (holdOverTab), so that this is the place that is open and where a drop puts it. It
   * is drawn at the pointer all the same (placeOverTab). */

  SPLIT_NEAR: 3, // px of a row, on the side the pointer comes from, that are still "between rows"
  SPLIT_FAR: 4, // and on the other side: past there the row moves aside
  SPLIT_KEEP: 6, // px the pointer can be off the row once its split is shown
  SPLIT_STILL: 8, // px its average height can change by while it is kept over a row
  SPLIT_LIT_STILL: 3, // and before the row is lit: less, or a slow drag past rows would light each one
  // How fast the average travels, in px/ms. Faster than this nobody is aiming at a row, and it moves
  // aside from its middle; slower than that, only the average being past the row's end counts.
  SPLIT_FAST: 0.3,
  SPLIT_SLOW: 0.1,
  SPLIT_LIT_MS: 100,
  SPLIT_READY_MS: 300,

  canSplit(tab) {
    return (
      !!tab?.isConnected &&
      !tab.closing &&
      !tab.hidden &&
      !tab.pinned &&
      !tab.splitview &&
      !this.isHolder(tab) &&
      !tab.hasAttribute(this.TAB_PLACEHOLDER) &&
      // A GitHub folder's rows are GitHub's.
      !tab.hasAttribute(this.TAB_GH) &&
      !tab.hasAttribute("arcla-gh-signin") &&
      this.spaceOf(tab) == this.activeId
    );
  },

  /* The row at this height that the dragged tab could make a split with, as { tab, top, bottom }: where
   * it is or is sliding to, not where it is drawn on the way there. */
  splitRowAt(x, y) {
    const side = document.getElementById("sidebar-container").getBoundingClientRect();
    // (Rows scrolled out of view still have their places, over or under the list.)
    const list = gBrowser.tabContainer.arrowScrollbox.scrollbox.getBoundingClientRect();
    if (
      x == null ||
      x < side.left ||
      x > side.right ||
      y < list.top ||
      y >= list.bottom ||
      this._dragTabs?.length != 1 ||
      !this.canSplit(this._dragTabs[0]) ||
      !Services.prefs.getBoolPref("browser.tabs.splitView.enabled", false)
    ) {
      return null;
    }
    const shift = transform => {
      try {
        return new DOMMatrixReadOnly(!transform || transform == "none" ? undefined : transform).m42;
      } catch (ex) {
        return 0;
      }
    };
    for (const tab of gBrowser.tabs) {
      if (tab == this._dragTabs[0] || !this.canSplit(tab)) {
        continue;
      }
      const r = tab.getBoundingClientRect();
      const by = shift(tab.style.transform) - shift(getComputedStyle(tab).transform);
      if (r.height && y >= r.top + by && y < r.bottom + by) {
        return { tab, top: r.top + by, bottom: r.bottom + by };
      }
    }
    return null;
  },

  /* Called for every move of a drag, before Firefox's own handler. */
  trackSplitDrop(x, y) {
    const now = performance.now();
    const s = (this._split ||= { y, time: now, speed: 0, height: y });
    const from = s.y;
    const ms = now - s.time;
    const share = over => 1 - Math.exp(-ms / over);
    // The average height, leaving out how a hand shakes, and how fast that travels.
    const step = (y - s.height) * share(80);
    s.height += step;
    s.speed += (step / Math.max(ms, 1) - s.speed) * share(60);
    s.y = y;
    s.time = now;
    if (s.shown == "ready" && x != null && y >= s.at.top - this.SPLIT_KEEP && y < s.at.bottom + this.SPLIT_KEEP && this.splitRowAt(x, s.restAt)) {
      return; // a little off the row is still on it
    }
    const at = this.splitRowAt(x, y);
    if (at?.tab != s.passed) {
      s.passed = null;
    }
    if (!at || s.passed) {
      this.clearSplitDrop(true);
      s.at = null;
      return;
    }
    if (at.tab != s.at?.tab) {
      s.down = from < at.top || (from < at.bottom && y < (at.top + at.bottom) / 2);
    }
    s.at = at;
    // Once the row is lit it is the one meant, until the pointer is off it.
    if (!(s.shown && s.over == at.tab)) {
      const speed = Math.abs(s.speed);
      const far = speed > this.SPLIT_FAST ? (at.bottom - at.top) / 2 : this.SPLIT_FAR;
      const isPast = height => (s.down ? height > at.bottom - far : height < at.top + far);
      if (isPast(y) && (speed > this.SPLIT_SLOW || isPast(s.height))) {
        s.passed = at.tab;
        this.clearSplitDrop(true);
        s.at = null;
        return;
      }
      if (s.down ? y < at.top + this.SPLIT_NEAR : y > at.bottom - this.SPLIT_NEAR) {
        this.clearSplitDrop(true);
        return;
      }
    }
    if (s.over == at.tab && Math.abs(s.height - s.rest) <= (s.shown ? this.SPLIT_STILL : this.SPLIT_LIT_STILL)) {
      if (s.litDue) {
        clearTimeout(s.litTimer);
        s.light();
      }
      return; // it stays here: the timers below run on
    }
    if (s.over != at.tab) {
      this.clearSplitDrop(true);
    }
    clearTimeout(s.litTimer);
    clearTimeout(s.readyTimer);
    Object.assign(s, { over: at.tab, rest: s.height, restAt: (at.top + at.bottom) / 2 });
    const show = shown => {
      if (this._split == s && s.over == at.tab && this.dragSession() && this.canSplit(at.tab) && this.canSplit(this._dragTabs?.[0])) {
        this.showSplitDrop(shown);
      }
    };
    s.litDue = false;
    s.light = () => {
      s.litDue = false;
      if (!s.shown) {
        show("lit");
      }
    };
    if (!s.shown) {
      // The time is up when no move has said otherwise. A pointer that was still travelling when last
      // heard of (as fast as takes it out of reach within the wait) has not stopped for all that is
      // known: the next move says whether it is still here, or a little more time with none does (it
      // has stopped, and a pointer at rest sends few). Without this a slow drag past the rows lit one
      // whenever a move came a moment late (a slow frame).
      s.litTimer = setTimeout(() => {
        if (Math.abs(s.speed) > this.SPLIT_LIT_STILL / this.SPLIT_LIT_MS) {
          s.litDue = true;
          s.litTimer = setTimeout(() => s.litDue && s.light(), this.SPLIT_LIT_MS * 0.8);
        } else {
          s.light();
        }
      }, this.SPLIT_LIT_MS);
    }
    s.readyTimer = setTimeout(() => show("ready"), this.SPLIT_READY_MS);
  },

  /* "lit": the row is lit and the dragged tab small. "ready": the split as it will be, made of the two
   * rows themselves: the one under the pointer keeps the left half of its row, and the dragged one
   * takes the right half of that row and stays there (placeOverTab). Nothing is hidden and nothing is
   * drawn in their place, so there is no frame without them (arcla.css eases every step). */
  showSplitDrop(shown) {
    const s = this._split;
    const [dragged] = this._dragTabs;
    s.shown = shown;
    this.setFolderDrop(null);
    for (const tab of [s.over, dragged]) {
      // A folder's rows start 16 further in, and so does a split in one.
      tab.style.setProperty("--arcla-split-indent", s.over.group ? "24px" : "8px");
    }
    s.over.setAttribute("arcla-split-target", shown);
    dragged.setAttribute("arcla-split-drag", shown);
    this.placeOverTab(s.y);
    if (shown == "ready") {
      this.shootPage();
    }
  },

  /* `back`: the pointer has left the row, and the dragged tab goes back to it (eased for a moment). */
  clearSplitDrop(back = false) {
    const s = this._split;
    if (!s) {
      return;
    }
    clearTimeout(s.litTimer);
    clearTimeout(s.readyTimer);
    s.litDue = false;
    if (s.shown) {
      const dragged =
        back && s.shown == "ready" ? gBrowser.tabs.find(t => t.hasAttribute("arcla-split-drag") && t.hasAttribute("dragtarget")) : null;
      // Where it is drawn now, and where Firefox, held back no more, draws it for this move.
      const drawn = dragged?.getBoundingClientRect().top;
      const by = dragged ? this.heldBy(s.y) : null;
      this.clearSplitMarks();
      if (dragged && by != null && s.at) {
        // From where it is to the pointer, eased: it starts as far from Firefox's place as it is drawn now.
        // (Added to whatever else moves it meanwhile: the next row on its way may hold it at once.)
        const free = (s.down ? s.at.top - (s.at.bottom - s.at.top) : s.at.bottom) - by;
        dragged.style.removeProperty("translate");
        if (!this.calm) {
          dragged.animate({ translate: [`0px ${drawn - free}px`, "0px 0px"] }, { duration: 140, easing: "ease-out", composite: "add" });
        }
      }
    }
    s.over = s.shown = s.swap = null;
  },

  clearSplitMarks() {
    for (const tab of gBrowser.tabs) {
      for (const name of ["arcla-split-target", "arcla-split-drag", "arcla-split-side", "arcla-split-pulled"]) {
        tab.removeAttribute(name);
      }
      tab.style.removeProperty("--arcla-split-pulled");
    }
  },

  /* The row that waits under the pointer, and whether the pointer came to it from above (`down`): the
   * place for a drop is before it then, and after it otherwise. Everything that shows a place or drops
   * something there goes by this, not by the middle of the row. */
  get heldRow() {
    const s = this._split;
    return s?.at ? { tab: s.at.tab, down: s.down } : null;
  },

  /* While the pointer is on its way over a row: how far from where Firefox would draw the dragged row the
   * place beside that row is. (Firefox draws it at its laid-out place, moved by how far the pointer
   * has moved. The place is a whole row away, not where the pointer came in: there the row before can
   * still be half covered and not have made way.) */
  heldBy(y) {
    const at = this._split?.at;
    const dragged = this._dragTabs?.[0];
    const data = dragged?._dragData;
    // (Not before Firefox has lifted the row, on the first move: it measures the row where it lies.)
    if (!at || !data || !dragged.hasAttribute("dragtarget")) {
      return null;
    }
    const place = this._split.down ? at.top - (at.bottom - at.top) : at.bottom;
    const drawn = dragged.screenY - window.mozInnerScreenY + (y + window.mozInnerScreenY - data.screenY);
    return place - drawn;
  },

  /* The dragover event Firefox moves a dragged row by, while the pointer is on its way over a row. */
  holdOverTab(event) {
    const by = this.heldBy(event.clientY);
    if (by == null) {
      return event;
    }
    return {
      dataTransfer: event.dataTransfer,
      target: event.target,
      originalTarget: event.originalTarget,
      clientX: event.clientX,
      clientY: event.clientY + by,
      screenX: event.screenX,
      screenY: event.screenY + by,
    };
  },

  /* Draw the dragged row at the pointer while Firefox is held back, all the time and also while it is
   * small, so that it never jumps. Firefox keeps it between the first and the last place in the
   * list: so does this, or it would jump there when the row is let go. */
  placeOverTab(y) {
    const by = this.heldBy(y);
    if (by == null) {
      return;
    }
    const { at, down } = this._split;
    const dragged = this._dragTabs[0];
    if (this._split.shown == "ready") {
      // In the row it makes a split with, as its right half: exactly, from where it is drawn now (it may be
      // on its way there).
      const moved = parseFloat(getComputedStyle(dragged).translate.split(" ")[1]) || 0;
      dragged.style.setProperty("translate", `0 ${at.top - (dragged.getBoundingClientRect().top - moved)}px`);
      if (dragged.hasAttribute("arcla-split-pulled")) {
        // Just out of its split (leaveSplitByDrag): the row itself is in that row from here on, at once.
        getComputedStyle(dragged).translate;
        dragged.removeAttribute("arcla-split-pulled");
        dragged.style.removeProperty("--arcla-split-pulled");
      }
      return;
    }
    const place = down ? at.top - (at.bottom - at.top) : at.bottom;
    let top = place - by;
    const others = gBrowser.tabContainer.dragAndDropElements
      .filter(e => !e.pinned && !this.isDragged(e))
      .map(e => (e.classList.contains("tab-group-label") ? e.closest(".tab-group-label-container") : e))
      .filter(e => e?.getBoundingClientRect().height > 0);
    if (!down && others[0] == at.tab) {
      top = Math.max(top, at.top);
    } else if (down && others.at(-1) == at.tab) {
      top = Math.min(top, at.top);
    }
    dragged.style.setProperty("translate", `0 ${top - place}px`);
  },

  /* The split takes the place of `target`, which is on the left (on the right with `swap`); the dragged
   * tab is selected. `before`: where the rows were drawn (rowBoxes) while the drag was still on. Every
   * row slides from there to its new place, and the page fades from what it showed. */
  makeSplit(target, dragged, { swap = false, before = this.rowBoxes() } = {}) {
    if (!target || !dragged || target == dragged || !this.canSplit(target) || !this.canSplit(dragged)) {
      return;
    }
    // Firefox ends a drag (on dragend, still to come) by putting back the rows of the list, and in the split
    // these two are not rows any more: they would stay where the drag had moved them to.
    const dnd = gBrowser.tabContainer.tabDragAndDrop;
    dnd?.finishAnimateTabMove?.();
    dnd?._resetTabsAfterDrop?.(dragged);
    this.clearSplitMarks();
    gBrowser.addTabSplitView([target, dragged], { insertBefore: target });
    const row = target.splitview;
    if (!row || row != dragged.splitview) {
      return;
    }
    if (swap) {
      row.reverseTabs();
    }
    gBrowser.selectedTab = dragged;
    row.setAttribute("arcla-split-new", "true");
    setTimeout(() => row.removeAttribute("arcla-split-new"), 60);
    this.slideRows(before, new Map([[row, before.get(target)]]));
    this.fadePage(row.tabs.map(t => document.getElementById(t.linkedPanel)));
  },

  /* ---------- Rows and pages that change place without a jump ---------- */

  SLIDE_MS: 180,

  get calm() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  },

  /* Where every row of the list is drawn now: of a tab, its tile (a dragged tab's tile can be a part of
   * its row only). */
  rowBoxes() {
    const boxes = new Map();
    const list = gBrowser.tabContainer.arrowScrollbox;
    for (const el of list.querySelectorAll(
      ".tabbrowser-tab, tab-split-view-wrapper, .tab-group-label-container, #tabbrowser-arrowscrollbox-periphery"
    )) {
      const box = (el.classList.contains("tabbrowser-tab") && el.querySelector(".tab-background")) || el;
      const r = box.getBoundingClientRect();
      if (r.height > 0 && r.width > 0) {
        boxes.set(el, r);
      }
    }
    return boxes;
  },

  /* After the list was rearranged at once: every row slides from where it was drawn (`before`, or
   * `from` for a row that is new) to where it is now. A tab in a split moves with the split, plus
   * what its own place in it has changed by. `skip` is left alone, and `short` stops 1 px before
   * the old place (see leaveSplitByDrag). */
  slideRows(before, from = new Map(), { skip = null, short = false } = {}) {
    if (this.calm) {
      return;
    }
    const now = this.rowBoxes();
    const by = el => {
      const was = from.get(el) || before.get(el);
      const is = now.get(el);
      return was && is ? [was.left - is.left, was.top - is.top] : [0, 0];
    };
    for (const el of now.keys()) {
      if (el == skip) {
        continue;
      }
      let [dx, dy] = by(el);
      const row = el.classList.contains("tabbrowser-tab") && el.splitview;
      if (row) {
        const [rx, ry] = by(row);
        dx -= rx;
        dy -= ry;
      } else {
        dx = 0; // rows only move up and down
        if (short) {
          dy -= Math.sign(dy);
        }
      }
      if (Math.max(Math.abs(dx), Math.abs(dy)) < 4) {
        continue;
      }
      el.animate({ translate: [`${dx}px ${dy}px`, "0px 0px"] }, { duration: this.SLIDE_MS, easing: "cubic-bezier(0.2, 0.7, 0.2, 1)" });
    }
  },

  /* A picture of the page area as it is drawn now, for fadePage. It is taken ahead (when a split is ready
   * to be made), since it takes a few frames to come. */
  shootPage() {
    this.dropPageShot();
    if (this.calm) {
      return;
    }
    const box = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
    const shot = (this._pageShot = { box });
    try {
      window.browsingContext.currentWindowGlobal
        .drawSnapshot(new DOMRect(box.x, box.y, box.width, box.height), window.devicePixelRatio, "rgb(255, 255, 255)")
        .then(
          image => {
            if (this._pageShot == shot) {
              shot.image = image;
            } else {
              image.close();
            }
          },
          () => {}
        );
    } catch (ex) {}
  },

  dropPageShot() {
    this._pageShot?.image?.close();
    this._pageShot = null;
  },

  /* The page area has just changed at once (one page became two side by side, or two became one): what it
   * showed fades out over what it shows now, so no frame is without a page, and the two `panels` of a
   * new split move apart into their halves under it. */
  fadePage(panels = []) {
    const shot = this._pageShot;
    this._pageShot = null;
    if (!shot?.image || this.calm) {
      shot?.image?.close();
      return;
    }
    const canvas = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
    canvas.id = "arcla-page-fade";
    canvas.width = shot.image.width;
    canvas.height = shot.image.height;
    canvas.getContext("2d").drawImage(shot.image, 0, 0);
    shot.image.close();
    Object.assign(canvas.style, {
      left: shot.box.x + "px",
      top: shot.box.y + "px",
      width: shot.box.width + "px",
      height: shot.box.height + "px",
    });
    document.getElementById("browser").append(canvas);
    const done = () => canvas.remove();
    canvas.animate({ opacity: [1, 0] }, { duration: 220, easing: "ease-out" }).finished.then(done, done);
    const rtl = document.documentElement.matches(":-moz-locale-dir(rtl)");
    panels.forEach((panel, i) => {
      const inward = (i == 0) != rtl ? 20 : -20;
      panel?.animate({ translate: [`${inward}px 0px`, "0px 0px"] }, { duration: 220, easing: "cubic-bezier(0.2, 0.7, 0.2, 1)" });
    });
  },

  /* ---------- Dropping a tab on the page: a split with the page on screen ---------- */

  /* The tab a dragged one would share the page area with: the one that was on screen when the drag began
   * (Firefox shows the dragged tab as soon as it is pressed). For a tab that was on screen itself, the
   * tab of this space that was looked at last before it. */
  pagePartner(dragged) {
    if (
      this._dragTabs?.length != 1 ||
      !this.canSplit(dragged) ||
      !Services.prefs.getBoolPref("browser.tabs.splitView.enabled", false)
    ) {
      return null;
    }
    const shown = this._shownBefore;
    if (shown?.isConnected && shown != dragged) {
      return this.canSplit(shown) ? shown : null;
    }
    return (
      this.tabsIn(this.activeId)
        .filter(t => t != dragged && this.canSplit(t) && !t.hasAttribute("arcla-blank"))
        .sort((a, b) => b.lastAccessed - a.lastAccessed)[0] || null
    );
  },

  /* The area over the page that takes the dragged tab: its left or right half shows, softly, which half
   * the tab will have, and both halves name their tabs. */
  placePageDrop(dragged) {
    const other = (this._pagePartner = this.pagePartner(dragged));
    if (!other) {
      return;
    }
    const box = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
    Object.assign(this.pageDrop.style, {
      left: box.x + "px",
      top: box.y + "px",
      width: box.width + "px",
      height: box.height + "px",
    });
    const who = (cls, tab) =>
      this.pageDrop.querySelector(cls).replaceChildren(this.iconOf(tab), this.el("span", { class: "name", text: tab.label }));
    who(".dragged", dragged);
    who(".other", other);
    clearTimeout(this._pageDropTimer);
    for (const name of ["over", "seen", "leaving"]) {
      this.pageDrop.removeAttribute(name);
    }
    this.pageDrop.hidden = false;
  },

  /* ---------- Dragging a tab out of its split ----------
   * A drag that starts on one of a split's two tabs takes that tab out: the other one stays where the
   * split was, a row like any other, and the dragged one is a tab like any other from then on (it can
   * go anywhere a tab can, also onto another tab or the page for a new split). By its edge, or by the
   * gap between its tabs, the split is dragged whole. This runs before Firefox's own dragstart
   * handler, which would take the whole split. */
  leaveSplitByDrag(e) {
    const from = e.target.nodeType == Node.ELEMENT_NODE ? e.target : e.target.parentElement;
    const tab = from?.closest(".tabbrowser-tab");
    const row = tab?.splitview;
    if (
      !row ||
      row.tabs.length != 2 ||
      tab.multiselected ||
      this.spaceOf(tab) != this.activeId ||
      gBrowser.tabContainer._isCustomizing || // (Firefox starts no drag then)
      // A copy (Ctrl held; Option on a Mac) takes nothing out of anything.
      (AppConstants.platform == "macosx" ? e.altKey : e.ctrlKey)
    ) {
      return;
    }
    const other = row.tabs.find(t => t != tab);
    const first = row.tabs[0] == tab;
    const before = this.rowBoxes();
    row.unsplitTabs();
    if (tab.splitview || other.splitview) {
      return;
    }
    // Firefox takes the emptied split out of the list only once this handler is done, or later still: by
    // then its own drag code has measured the rows with an empty row among them.
    row.remove();
    // The one that stays keeps the split's place: the dragged one's own place is right after it.
    if (first) {
      gBrowser.moveTabAfter(tab, other);
    }
    this._leftSplit = { tab, other, first };
    // The two are still drawn as the split they were: the other one's row is the box, and the dragged tab
    // is the half of it that it was, as a split is shown before a drop makes it (showSplitDrop). So
    // nothing moves as the drag begins, and a drop right there makes the split again. The dragged tab's
    // own row is the one after: until Firefox has lifted it (placeOverTab) only its tile is moved up.
    for (const t of [tab, other]) {
      t.style.setProperty("--arcla-split-indent", other.group ? "24px" : "8px");
      t.toggleAttribute("arcla-split-side", first);
    }
    other.setAttribute("arcla-split-target", "ready");
    tab.setAttribute("arcla-split-drag", "ready");
    tab.style.setProperty("--arcla-split-pulled", other.getBoundingClientRect().top - tab.getBoundingClientRect().top + "px");
    tab.setAttribute("arcla-split-pulled", "true");
    // The rows after it make room. (1 px short: Firefox, which lifts the dragged row on the first move,
    // holds in place the rows that are lower than it by then.)
    this.slideRows(before, new Map([[other, before.get(row)]]), { skip: tab, short: true });
    this.fadePage();
  },

  /* Firefox has started the drag of a tab that leaveSplitByDrag took out of its split: the tab is held
   * over the other one's row, as if it had been dragged there and kept still (trackSplitDrop). Firefox
   * draws a dragged row at its own place plus how far the pointer has moved; this one is drawn a row
   * above its place, so the drag is told to have begun a row lower. */
  startOutOfSplit(tab, e) {
    const left = this._leftSplit;
    if (left?.tab != tab) {
      return;
    }
    if (!tab._dragData || !this.canSplit(left.other)) {
      this.clearSplitMarks();
      return;
    }
    const r = left.other.getBoundingClientRect();
    tab._dragData.screenY += tab.getBoundingClientRect().top - r.top;
    this._split = {
      y: e.clientY,
      time: performance.now(),
      speed: 0,
      height: e.clientY,
      at: { tab: left.other, top: r.top, bottom: r.bottom },
      down: false,
      over: left.other,
      rest: e.clientY,
      restAt: (r.top + r.bottom) / 2,
      shown: "ready",
      swap: left.first,
    };
  },

  /* The drag that took a tab out of its split came to nothing: the split is as it was again. */
  rejoinSplit(left = this._leftSplit) {
    if (!left) {
      return;
    }
    if (this._leftSplit == left) {
      this._leftSplit = null;
    }
    this.clearSplitMarks();
    if (this.canSplit(left.tab) && this.canSplit(left.other) && left.tab.group == left.other.group) {
      this.makeSplit(left.other, left.tab, { swap: left.first });
    }
  },

  endTabDrag() {
    this.clearSplitDrop();
    this._split = null;
    this._leftSplit = null;
    gBrowser.tabContainer.removeAttribute("arcla-dragging");
    gBrowser.tabContainer.removeAttribute("arcla-over-page");
    if (this.pageDrop && !this.pageDrop.hidden && !this.pageDrop.hasAttribute("leaving")) {
      // What it showed fades out; it takes no more drags from now.
      this.pageDrop.removeAttribute("over");
      this.pageDrop.setAttribute("leaving", "true");
      this._pageDropTimer = setTimeout(() => {
        this.pageDrop.hidden = true;
        this.pageDrop.removeAttribute("leaving");
      }, this.calm ? 0 : 200);
    }
    // A picture of the page taken for a split that was not made, in the end.
    setTimeout(() => this._dragTabs || this.dropPageShot(), 0);
    if (this._dragWatch) {
      clearInterval(this._dragWatch.timer);
      for (const type of ["mousemove", "mousedown", "mouseup"]) {
        window.removeEventListener(type, this._dragWatch.check, true);
      }
      this._dragWatch = null;
    }
    clearTimeout(this._dropZonesTimer);
    this.setFolderDrop(null);
    this.setFavGrow(false);
    // Tiles moved aside for a tab from the list go back (Firefox puts back the ones it moved itself:
    // those of a dragged favorite, which it slides from there to their new places).
    for (const [el] of this._tileShift || []) {
      el.style.transition = "";
      if (!this._favDrag) {
        el.style.transform = "";
      }
    }
    this._tileShift = null;
    if (this._favDrag) {
      this._favDrag.tab.style.transition = "";
    }
    this._favDrag = null;
    this._favAt = undefined;
    this._favSlots = null;
    // All of it whether or not a drag was noted: this also runs after a drag that ended unseen.
    const dragged = this._dragTabs;
    this._dragTabs = null;
    this._midFrozen = undefined;
    this._nothingAbove = false;
    this._lineRest = null;
    this.endOverPin();
    for (const row of this.splits()) {
      row.removeAttribute("arcla-gap-next");
      delete row.currentIndex;
    }
    for (const tab of gBrowser.tabs) {
      tab.removeAttribute("arcla-gap-next");
      // Firefox notes each row's place during a drag and forgets it in its own drop handler,
      // which does not run for a drop on one of the zones: left behind, the notes make the
      // next drag shift the wrong rows.
      delete tab.currentIndex;
    }
    for (const label of document.getElementsByClassName("tab-group-label")) {
      delete label.currentIndex;
    }
    document.getElementById("tabbrowser-tabs").removeAttribute("arcla-over-fav");
    if (dragged) {
      this.scheduleApply();
      this.scheduleMid();
    }
    this._favRoom = false;
    this.updateFavCols();
    for (const z of [this.favDrop, this.pinDrop]) {
      z.hidden = true;
      z.removeAttribute("over");
    }
  },

  /* Give a tab its space and pinned state, from the saved session when it has one. */
  adoptTab(tab, fromSession) {
    let space = "";
    let pinned = "";
    try {
      space = SessionStore.getCustomTabValue(tab, this.TAB_SPACE);
      pinned = SessionStore.getCustomTabValue(tab, this.TAB_PINNED);
    } catch (e) {
      // The tab is not known to the session store yet.
    }
    if (space && this.spaces.some(s => s.id == space)) {
      tab.setAttribute(this.TAB_SPACE, space);
    } else if (!tab.hasAttribute(this.TAB_SPACE) || !fromSession) {
      this.setSpace(tab, this.activeId);
    }
    tab.toggleAttribute(this.TAB_PINNED, pinned == "1");
    if (fromSession) {
      let placeholder = "";
      try {
        placeholder = SessionStore.getCustomTabValue(tab, this.TAB_PLACEHOLDER);
      } catch (e) {}
      if (placeholder == "1") {
        tab.setAttribute(this.TAB_PLACEHOLDER, "true");
      }
      let holder = "";
      try {
        holder = SessionStore.getCustomTabValue(tab, this.TAB_HOLDER);
      } catch (e) {}
      if (holder == "1") {
        tab.setAttribute(this.TAB_HOLDER, "true");
        gBrowser.hideTab(tab);
      }
    }
    this.paintTab(tab);
  },

  spaceOf(tab) {
    return tab.getAttribute(this.TAB_SPACE);
  },

  setSpace(tab, id) {
    tab.setAttribute(this.TAB_SPACE, id);
    SessionStore.setCustomTabValue(tab, this.TAB_SPACE, id);
    this.paintTab(tab);
  },

  /* ---------- Logins ----------
   * Each space's cookies and site storage are a Firefox container (a userContextId; 0 is Firefox's own).
   * Spaces that share logins have the same one. History and bookmarks are not kept per container, so
   * they stay shared. A tab's container is fixed when it is made: a tab that has to change logins is
   * opened again in its place, with its history (reopen). Favorites belong to a set of logins, not to a
   * space: a space shows the favorites of its own container. */

  setUpLogins() {
    this.checkContainers();
    // A tab opened without a container named (New Tab, the command bar, an address from another app,
    // Firefox's own Add Split View...) gets the one of the space it opens in. Links opened from a page
    // already take the page's (Firefox: openerTab), and a restored tab names its own.
    const addTab = gBrowser.addTab;
    gBrowser.addTab = function (uri, params = {}) {
      if (params.userContextId == null && !params.openerBrowser && !params.relatedToCurrent && !params.referrerInfo?.originalReferrer) {
        const container = Arcla.activeSpace.container;
        if (container) {
          params = { ...params, userContextId: container };
        }
      }
      return Arcla.addAtTop(params, placed => addTab.call(this, uri, placed));
    };
    window.addEventListener("unload", () => (gBrowser.addTab = addTab), { once: true });
    // A new window's first tab was made before Arcla was here: when the space it starts on has its own
    // logins, that tab (blank, or the home page) opens again with them. A restored window names its own.
    SessionStore.promiseAllWindowsRestored.then(() => {
      const first = !window.closed && gBrowser.tabs.length == 1 && gBrowser.tabs[0];
      if (
        first &&
        !first.pinned &&
        !this.restoring(first) &&
        (first.userContextId || 0) != this.containerOf(this.spaceOf(first)) &&
        (first.linkedBrowser.browsingContext?.sessionHistory?.count ?? 0) <= 1
      ) {
        this.reopen([[first, this.containerOf(this.spaceOf(first))]]);
      }
    });
  },

  /* ---------- New tabs open at the top ----------
   * As in Arc, a new tab is the first row under New Tab: one from the New Tab row, Ctrl+T or the command
   * bar, a link a page opens in a tab (also from a pinned row or a folder: it does not join them), an
   * address from another app. Several opened at once (a folder of bookmarks) go there in their order.
   * A tab that is given a place keeps it: anything restored from the session (a restart, a closed tab
   * opened again, a duplicate, a tab opened again with other logins), a folder's stand-in tab, a tab
   * that waits unloaded (Sync, Import from Arc, a GitHub folder's rows), a favorite, and a Peek, which
   * Firefox puts after the tab it is over (keepPeek).
   * The place is given to Firefox as it makes the tab (addTab is wrapped in setUpLogins), so the tab is
   * never somewhere else first. */

  /* The first tab below the divider in the space on screen. (Not an open Peek's own tab, which is no row
   * and sits beside the tab it is over, among the pinned rows if that is one.) */
  firstLoose(except) {
    return this.tabsIn(this.activeId).find(t => t != except && !this.isRowPinned(t) && !this.isPeek(t));
  },

  topPlace(params) {
    if (
      this._peekOpening ||
      typeof params.tabIndex == "number" ||
      typeof params.elementIndex == "number" ||
      params.tabGroup ||
      params.pinned ||
      // Left for someone else to fill: the session, mostly. A page that opens a tab fills it itself.
      (params.skipLoad && !params.openWindowInfo) ||
      params.createLazyBrowser ||
      params.insertTab === false
    ) {
      return null;
    }
    const mine = this.tabsIn(this.activeId);
    // One of several opened together goes after the one before it.
    const bulk = params.bulkOrderedOpen && this._bulkLast;
    if (bulk && mine.includes(bulk) && !this.isRowPinned(bulk)) {
      return this.tabsOf(this.rowOf(bulk)).at(-1).index + 1;
    }
    const first = this.firstLoose();
    if (first) {
      return first.index;
    }
    // Nothing below the divider yet: after the space's last pinned row or folder.
    return mine.length ? mine.at(-1).index + 1 : null;
  },

  addAtTop(params, add) {
    const tabIndex = this.topPlace(params);
    if (tabIndex == null) {
      return add(params);
    }
    // The tab it is opened from, as Firefox works it out. From a page in a folder, Firefox puts the new tab
    // in the folder, and opens a closed one for it.
    const opener =
      (params.openerBrowser && gBrowser.getTabForBrowser(params.openerBrowser)) ||
      ((params.relatedToCurrent ?? !!params.referrerInfo?.originalReferrer) && gBrowser.selectedTab) ||
      null;
    const closed = !!opener?.group?.collapsed;
    // Only a tab a page opens is a row at once (see TabOpen): the others get their row later, in markBlank.
    const before = opener && !params.bulkOrderedOpen && this._settled && !this.calm ? this.rowBoxes() : null;
    const tab = add({ ...params, tabIndex });
    if (params.bulkOrderedOpen) {
      this._bulkLast = tab;
      Promise.resolve().then(() => (this._bulkLast = null));
    }
    if (tab.group) {
      const group = tab.group;
      const next = this.firstLoose(tab);
      const last = this.tabsIn(this.activeId).findLast(t => t != tab);
      this._ordering = true;
      try {
        if (next) {
          gBrowser.moveTabBefore(tab, this.rowOf(next));
        } else {
          gBrowser.moveTabAfter(tab, last?.group || this.rowOf(last) || group);
        }
        if (closed && !group.collapsed) {
          group.collapsed = true;
        }
      } finally {
        this._ordering = false;
      }
    }
    if (before && !tab.hidden && !tab.hasAttribute("arcla-blank")) {
      this.slideIn(tab, before);
    }
    return tab;
  },

  /* A row that has just appeared: the rows that were drawn at `before` slide to where they are now, and
   * the new one fades in, so nothing jumps. Firefox gives a new tab its row a frame after it is made
   * (`fadein`): the slide starts then, before that frame is drawn. */
  slideIn(tab, before) {
    if (this.calm || !tab.isConnected || tab.closing) {
      return;
    }
    if (!tab.hasAttribute("fadein")) {
      const drawn = new MutationObserver(() => {
        drawn.disconnect();
        if (tab.hasAttribute("fadein")) {
          this.slideIn(tab, before);
        }
      });
      drawn.observe(tab, { attributes: true, attributeFilter: ["fadein"] });
      // (A tab closed before it was ever drawn never gets there.)
      setTimeout(() => drawn.disconnect(), 2000);
      return;
    }
    this.slideRows(before);
    this.rowOf(tab).animate({ opacity: [0, 1] }, { duration: this.SLIDE_MS, easing: "ease-out" });
  },

  validContainer(id) {
    return Number.isInteger(id) && id > 0 && id < 0x7fffffff ? id : 0;
  },

  containerOf(spaceId) {
    return this.spaces.find(s => s.id == spaceId)?.container || 0;
  },

  /* The container (userContextId, 0 = Firefox's own) for a space object or id: for other parts of
   * Arcla that load a site for a space (the AI panel). A change shows as a change of `arcla.spaces`. */
  userContextIdOf(space) {
    return this.containerOf(typeof space == "string" ? space : space?.id);
  },

  /* Whether a favorite is shown in this window's space. */
  isFavHere(tab) {
    return tab.pinned && !tab.closing && (tab.userContextId || 0) == this.activeSpace.container;
  },

  favsHere() {
    return gBrowser.tabs.filter(t => this.isFavHere(t) && !t.hidden);
  },

  /* A new set of logins, named after the space it is made for. */
  makeContainer(name) {
    try {
      return ContextualIdentityService.create(name || "Space", "fingerprint", "purple").userContextId;
    } catch (e) {
      console.error("Arcla: could not make a container", e);
      return 0;
    }
  },

  containerExists(id) {
    return !id || !!ContextualIdentityService.getPublicIdentityFromId(id);
  },

  /* A container that is gone (its data cleared in Firefox's settings, say) is made again, empty, so a
   * space never quietly falls back to another space's logins. Spaces that shared one share the new one. */
  checkContainers() {
    const made = new Map();
    let changed = false;
    for (const sp of this.spaces) {
      for (const key of ["container", "own"]) {
        const id = sp[key];
        if (id && !this.containerExists(id)) {
          if (!made.has(id)) {
            made.set(id, this.makeContainer(sp.name));
          }
          sp[key] = made.get(id) || (key == "own" ? null : 0);
          changed = true;
        }
      }
    }
    if (changed) {
      this.saveState();
    }
  },

  /* Keep the name Firefox shows for a space's own container the same as the space's. */
  nameContainer(sp) {
    const id = sp.own;
    const identity = id && ContextualIdentityService.getPublicIdentityFromId(id);
    if (identity && identity.name != sp.name) {
      try {
        ContextualIdentityService.update(id, sp.name, identity.icon, identity.color);
      } catch (e) {}
    }
  },

  /* Remove containers no space uses any more (with their cookies and site data). Firefox's own logins stay. */
  dropContainers(ids) {
    for (const id of ids) {
      if (id && !this.spaces.some(s => s.container == id || s.own == id)) {
        try {
          ContextualIdentityService.remove(id);
        } catch (e) {
          console.error("Arcla: could not remove a container", e);
        }
      }
    }
  },

  /* Whose logins a space uses besides itself. */
  sharers(sp) {
    return this.spaces.filter(s => s != sp && s.container == sp.container);
  },

  /* Give a space its own logins (`to` null) or those of space `to`. Its open tabs follow. */
  setLogins(sp, to) {
    const before = sp.container;
    if (to) {
      sp.container = to.container;
    } else if (this.sharers(sp).length) {
      const own = sp.own && this.containerExists(sp.own) && !this.spaces.some(s => s != sp && s.container == sp.own);
      if (!own) {
        sp.own = this.makeContainer(sp.name);
      }
      sp.container = sp.own;
    }
    if (sp.container == before) {
      return 0;
    }
    this.saveState();
    // (The count the menu shows is of the space's own tabs, not of favorites that moved with them.)
    return this.followLogins(new Map([[sp.id, before]])).tabs;
  },

  /* The spaces in `before` (id -> container it had) have other logins now: their tabs in this window that
   * had the old ones open again with the new ones. Favorites whose logins no space has or keeps any more (in
   * `before`, or the containers in `gone`) join the space on screen. Returns { tabs }: how many of the spaces' own tabs were opened again. */
  followLogins(before, gone = []) {
    const moves = [];
    for (const tab of gBrowser.tabs) {
      if (tab.closing) {
        continue;
      }
      const had = tab.userContextId || 0;
      if (tab.pinned) {
        // (Logins a space keeps for going back to Own keep their favorites too, for then.)
        if (had && !this.spaces.some(s => s.container == had || s.own == had) && [...before.values(), ...gone].includes(had)) {
          moves.push([tab, this.activeSpace.container]);
        }
        continue;
      }
      const id = this.spaceOf(tab);
      // (Not a tab of a space that is gone: the blank stand-in a deleted space leaves is closed, not moved.)
      if (before.has(id) && before.get(id) == had && this.spaces.some(s => s.id == id) && this.containerOf(id) != had) {
        moves.push([tab, this.containerOf(id)]);
      }
    }
    const tabs = moves.filter(([t]) => !t.pinned).length;
    this.reopen(moves);
    return { tabs };
  },

  /* Open each [tab, container] again in that container, in the same place: same address and history,
   * same space, favorite, pinned row, folder and split; the one on screen stays on screen. */
  reopen(moves) {
    if (!moves.length) {
      return 0;
    }
    const to = new Map(moves);
    const fresh = new Map();
    const selected = gBrowser.selectedTab;
    const splits = new Set();
    this._ordering = true;
    this._reopening = true;
    try {
      for (const [tab, container] of moves) {
        if (tab.splitview) {
          // Both halves go, or neither: a split's tabs are always in the same space.
          const row = tab.splitview;
          if (row.tabs.every(t => to.has(t))) {
            splits.add(row);
          }
          continue;
        }
        fresh.set(tab, this.reopenTab(tab, container, tab));
      }
      for (const row of splits) {
        const tabs = [...row.tabs];
        const made = tabs.map(t => this.reopenTab(t, to.get(t), null));
        // The new pair takes the old one's place, then the old one goes.
        gBrowser.addTabSplitView(made, { insertBefore: tabs[0] });
        // (In a folder too: a split put in place by Firefox is not in its group by itself.)
        const group = row.group || tabs[0].group;
        const split = made[0].splitview;
        if (group && split && split.group != group) {
          group.addTabs([split]);
          gBrowser.moveTabBefore(split, row);
        }
        made.forEach((t, i) => fresh.set(tabs[i], t));
      }
      const now = fresh.get(selected);
      if (now) {
        this._switching = true;
        try {
          gBrowser.selectedTab = now;
        } finally {
          this._switching = false;
        }
      }
      for (const [old, made] of fresh) {
        for (const [space, last] of this.lastTab) {
          if (last == old) {
            this.lastTab.set(space, made);
          }
        }
        if (old.splitview) {
          old.splitview._arclaTabs = null;
        }
        gBrowser.removeTab(old, { animate: false, skipSessionStore: true, closeWindowWithLastTab: false });
      }
    } finally {
      this._ordering = false;
      this._reopening = false;
    }
    this.adoptSplits(true);
    this.scheduleApply();
    return fresh.size;
  },

  /* One tab opened again in `container`; placed before `before` when that is given. */
  reopenTab(tab, container, before) {
    let state = null;
    try {
      state = JSON.parse(SessionStore.getTabState(tab));
    } catch (e) {}
    if (!state?.entries?.length) {
      let url = "about:blank";
      try {
        url = tab.linkedBrowser.currentURI.spec;
      } catch (e) {}
      state = { ...(state || {}), entries: [{ url, triggeringPrincipal_base64: E10SUtils.SERIALIZED_SYSTEMPRINCIPAL }], index: 1 };
    }
    state.userContextId = container;
    // A tab that has not been loaded since a restart may have no title in its history: keep the one it shows.
    const entry = state.entries[Math.max(0, Math.min(state.entries.length, state.index || state.entries.length) - 1)];
    if (entry && !entry.title && tab.label && tab.label != entry.url) {
      entry.title = tab.label;
    }
    const made = gBrowser.addTrustedTab(null, {
      userContextId: container,
      pinned: tab.pinned,
      skipLoad: true,
      skipAnimation: true,
    });
    if (before) {
      gBrowser.moveTabBefore(made, before);
    }
    // The marks Arcla keeps on a tab come back from the state (its extData), on SSTabRestoring.
    SessionStore.setTabState(made, state);
    this.adoptTab(made, true);
    if (tab.hidden) {
      gBrowser.hideTab(made);
    }
    return made;
  },

  /* ---------- Split views ----------
   * Two tabs side by side are Firefox's own. Both are in one element (tab-split-view-wrapper), which is
   * one row of the list: it is what Firefox moves, and what Arcla orders, measures and leaves room
   * above. Its two tabs are always in the same space and both pinned or both not; the element has
   * the pinned mark too, for arcla.css. */

  isSplit(e) {
    return e?.localName == "tab-split-view-wrapper";
  },

  isRow(e) {
    return this.isSplit(e) || !!e?.classList?.contains("tabbrowser-tab");
  },

  /* The row a tab is drawn in: its split, or the tab itself. */
  rowOf(tab) {
    return tab?.splitview || tab;
  },

  rowsOf(tabs) {
    return [...new Set(tabs.map(t => this.rowOf(t)))];
  },

  tabsOf(row) {
    return this.isSplit(row) ? row.tabs : [row];
  },

  withOtherHalves(tabs) {
    return [...new Set(tabs.flatMap(t => this.tabsOf(this.rowOf(t))))];
  },

  splits() {
    return [...document.querySelectorAll("#tabbrowser-tabs tab-split-view-wrapper")];
  },

  allRows() {
    return [...gBrowser.tabs, ...this.splits()];
  },

  isDragged(row) {
    return !!row && !!this._dragTabs && this.tabsOf(row).some(t => this._dragTabs.includes(t));
  },

  /* Take a row out of its folder, if it is in one. */
  ungroup(row) {
    if (!this.tabsOf(row)[0]?.group) {
      return;
    }
    if (this.isSplit(row)) {
      gBrowser.ungroupSplitView(row);
    } else {
      gBrowser.ungroupTab(row);
    }
  },

  setUpSplits() {
    const container = gBrowser.tabContainer;
    // Sent once Firefox has put both tabs in. The first one is the tab whose place the split takes
    // (the one on screen, for Firefox's menus, shortcut and Alt+click): the other one follows it.
    container.addEventListener("SplitViewCreated", () => this.adoptSplits());
    // A tab of it was replaced by another one.
    container.addEventListener("SplitViewTabChange", e => {
      if (e.target._arclaTabs) {
        this.matchSplit(e.target);
      }
    });
    // Separated, or one half closed (also sent when a split is only moved). A blank tab was shown as a
    // half, but is no row: it is a New Tab like any other again, not pinned and not in a folder, and as
    // it may have been left already, it closes now unless it is on screen.
    container.addEventListener("SplitViewRemoved", () => {
      setTimeout(() => {
        for (const tab of [...this._halves]) {
          if (tab.splitview) {
            continue;
          }
          this._halves.delete(tab);
          if (!tab.isConnected || tab.closing) {
            continue;
          }
          this.markBlank(tab);
          if (tab.hasAttribute("arcla-blank")) {
            this.ungroup(tab);
            this.markPinned(tab, false);
            this.closeIfBlank(tab);
          }
        }
        this.scheduleApply();
      }, 0);
    });
  },

  _halves: new Set(), // the tabs that are, or just were, half of a split

  /* Splits not seen before: just made, or (`restored`) brought back with their tabs' own state. */
  adoptSplits(restored = false) {
    for (const row of this.splits()) {
      if (row._arclaTabs || !row.tabs.length) {
        continue;
      }
      row._arclaTabs = new WeakSet(restored ? row.tabs : [row.tabs[0]]);
      for (const tab of row.tabs) {
        this._halves.add(tab);
      }
      if (!restored) {
        this.matchSplit(row);
      }
    }
  },

  /* Give a tab new to the split the space and pinned state of the one that was there. */
  matchSplit(row) {
    const tabs = row.tabs;
    const lead = tabs.find(t => row._arclaTabs.has(t)) || tabs[0];
    // (With no tab new to it there is nothing to match. While a session is being restored the tabs do not have
    // their pinned mark back yet, and it would be saved as they are.)
    if (!lead || tabs.length < 2 || tabs.every(t => row._arclaTabs.has(t))) {
      return;
    }
    const signin = tabs.find(t => t.hasAttribute("arcla-gh-signin"));
    if (signin) {
      // A GitHub folder's sign-in row is not a page: it goes back to being only a row.
      row.unsplitTabs();
      gBrowser.removeTab(signin, { animate: false });
      for (const group of this.ghFolders()) {
        this.ghRefresh(group);
      }
      return;
    }
    const pinned = !!row.group || lead.hasAttribute(this.TAB_PINNED);
    if (row.group?.hasAttribute("arcla-github")) {
      // A GitHub folder holds only its own rows. Taken out, they are ordinary tabs (setUpGitHub).
      this._ordering = true;
      try {
        this.ungroup(row);
      } finally {
        this._ordering = false;
      }
    }
    for (const tab of tabs) {
      row._arclaTabs.add(tab);
      this._halves.add(tab);
      if (tab.hasAttribute(this.TAB_PLACEHOLDER)) {
        this.setPlaceholder(tab, false);
      }
      if (tab != lead && this.spaceOf(tab) != this.spaceOf(lead)) {
        this.setSpace(tab, this.spaceOf(lead));
      }
      this.markBlank(tab);
    }
    if (row.group) {
      this.markPinned(row, lead.hasAttribute(this.TAB_PINNED));
    } else {
      this.markPinned(row, pinned);
    }
    this.scheduleApply();
  },

  /* Note whether a row is pinned, on every tab of it (also in the session). */
  markPinned(row, on) {
    for (const tab of this.tabsOf(row)) {
      tab.toggleAttribute(this.TAB_PINNED, on);
      SessionStore.setCustomTabValue(tab, this.TAB_PINNED, on ? "1" : "");
    }
    if (this.isSplit(row)) {
      row.toggleAttribute(this.TAB_PINNED, on);
    }
    this.tabsOf(row).forEach(t => this.markAppTab(t));
    this.sync?.noteChange();
  },

  /* Above the divider: pinned rows and the rows inside folders. */
  isRowPinned(row) {
    const tab = this.tabsOf(row)[0];
    return !!tab && (tab.hasAttribute(this.TAB_PINNED) || !!tab.group) && !tab.pinned;
  },

  /* Tabs of a space, in order, leaving out favorites (which belong to every space). */
  tabsIn(id) {
    return gBrowser.tabs.filter(t => !t.pinned && !t.closing && this.spaceOf(t) == id);
  },

  scheduleApply() {
    if (this._applyQueued) {
      return;
    }
    this._applyQueued = true;
    Promise.resolve().then(() => {
      this._applyQueued = false;
      this.applySpace();
    });
  },

  /* Show the active space's tabs and hide everyone else's. */
  applySpace() {
    this.adoptSplits(true); // those just made have been seen by now (SplitViewCreated)
    const id = this.activeId;
    const selected = gBrowser.selectedTab;
    if (selected.pinned ? !this.isFavHere(selected) : this.spaceOf(selected) != id) {
      // (Not a GitHub folder's sign-in row: bringing it up opens the sign-in page.)
      const mine = this.tabsIn(id).filter(t => !this.isHolder(t) && !t.hasAttribute("arcla-gh-signin"));
      const last = this.lastTab.get(id);
      const target = mine.includes(last) ? last : mine[0];
      this._switching = true;
      try {
        gBrowser.selectedTab = target || this.openBlankTab(id);
      } finally {
        this._switching = false;
      }
    }
    for (const tab of gBrowser.tabs) {
      if (tab.pinned || tab.closing) {
        // Favorites of other logins: Firefox does not hide a pinned tab, so arcla.css does.
        tab.toggleAttribute("arcla-fav-elsewhere", tab.pinned && !this.isFavHere(tab));
        continue;
      }
      if (this.spaceOf(tab) == id && !this.isHolder(tab)) {
        gBrowser.showTab(tab);
      } else {
        gBrowser.hideTab(tab);
      }
    }
    // A folder belongs to the space of its tabs.
    for (const group of gBrowser.tabGroups || []) {
      group.toggleAttribute("arcla-elsewhere", !group.tabs.some(t => this.spaceOf(t) == id));
    }
    // A space with a real tab does not need its blank stand-in any more.
    if (this.tabsIn(id).some(t => !t.hasAttribute(this.TAB_PLACEHOLDER))) {
      this.dropPlaceholders(id, gBrowser.selectedTab);
    }
    this.orderPinned();
    this.updateDivider();
    this.updateFavCols();
    this.aiFollowSpace();
  },

  /* Firefox always needs one tab on screen. An empty space gets a blank one that is not
   * listed in the sidebar; it becomes an ordinary tab once it loads a page, and goes away
   * when another tab is opened in the space. */
  openBlankTab(spaceId) {
    const tab = gBrowser.addTrustedTab("about:blank", {
      skipAnimation: true,
      userContextId: this.containerOf(spaceId),
      tabIndex: Infinity, // as makeHolder
    });
    this.setSpace(tab, spaceId);
    this.setPlaceholder(tab, true);
    return tab;
  },

  setPlaceholder(tab, on) {
    tab.toggleAttribute(this.TAB_PLACEHOLDER, on);
    SessionStore.setCustomTabValue(tab, this.TAB_PLACEHOLDER, on ? "1" : "");
  },

  dropPlaceholders(spaceId, except) {
    for (const tab of this.tabsIn(spaceId)) {
      if (tab != except && tab.hasAttribute(this.TAB_PLACEHOLDER) && !this.isHolder(tab)) {
        gBrowser.removeTab(tab, { animate: false });
      }
    }
  },

  /* Pinned rows and folders stay ahead of the other rows of their space, so Firefox's tab order
   * matches what is drawn. It has to: Firefox's drag code makes room for a dragged tab by shifting
   * the rows that come between in its own order, and shifts the wrong ones when the two differ. */
  orderPinned() {
    const list = document.getElementById("tabbrowser-arrowscrollbox");
    const isFolder = e => e.localName == "tab-group";
    // (Not an open Peek's own tab: it is no row, and stays beside the tab it is over.)
    const items = () =>
      [...list.children].filter(
        e =>
          (isFolder(e) || this.isRow(e)) &&
          !this.isPeek(e) &&
          (isFolder(e) ? e.tabs : this.tabsOf(e)).some(t => this.spaceOf(t) == this.activeId)
      );
    // While a window is being restored a tab's pinned state is in the session before adoptTab has
    // put it on the tab: read it there too, or a row pinned above a folder is sorted below it.
    const saved = e => {
      try {
        return !e.group && !e.pinned && SessionStore.getCustomTabValue(this.tabsOf(e)[0], this.TAB_PINNED) == "1";
      } catch (ex) {
        return false;
      }
    };
    const above = e => isFolder(e) || this.isRowPinned(e) || saved(e);
    const mine = items();
    const sorted = [...mine.filter(above), ...mine.filter(e => !above(e))];
    this._ordering = true;
    try {
      sorted.forEach((item, i) => {
        const current = items();
        if (current[i] != item) {
          gBrowser.moveTabBefore(item, current[i]);
        }
      });
    } finally {
      this._ordering = false;
    }
  },

  updateDivider() {
    // (Not an open Peek's own tab. It is no row, and sits right after the tab it is over: among the pinned
    // rows when that is one, where it would be taken for the first row below the line, which keeps the
    // room for the line and New Tab above itself.)
    const mine = this.tabsIn(this.activeId).filter(t => !this.isPeek(t));
    const loose = mine.filter(
      t => !this.isRowPinned(t) && !t.hasAttribute(this.TAB_PLACEHOLDER) && !t.hasAttribute("arcla-blank")
    );
    const side = document.getElementById("sidebar-container");
    side.toggleAttribute("arcla-has-tabs", !!loose.length);
    // The first row below the divider keeps a gap above itself for the divider and New Tab.
    const first = mine.find(
      t => !this.isRowPinned(t) && !t.hidden && !t.hasAttribute(this.TAB_PLACEHOLDER) && !t.hasAttribute("arcla-blank")
    );
    const gap = this.rowOf(first);
    for (const row of this.allRows()) {
      row.toggleAttribute("arcla-gap", row == gap);
    }
    for (const row of this.splits()) {
      row.toggleAttribute(this.TAB_PINNED, !!row.tabs[0]?.hasAttribute(this.TAB_PINNED));
    }
    side.toggleAttribute("arcla-gap", !!gap);
    this._gapRow = gap;
    this.scheduleMid();
  },

  /* The divider and New Tab are drawn in the gap above the first unpinned row, but stay inside
   * Firefox's box at the end of the list (see arcla.css): move them up by the distance between. */
  placeMid() {
    const gap = this._gapRow;
    const current = this._midTop || 0;
    let top = 0;
    if (gap?.isConnected && gap.hasAttribute("arcla-gap")) {
      // The divider and New Tab stay right above the first unpinned row, also while rows part for a
      // dragged tab (a row pinned or unpinned by the drag moves that first row up or down a place).
      // While that first row is itself the one in the air, the next one stands in for it; with none,
      // they stay where they were.
      // (Firefox takes it out once the drag is under way, on its first dragover: until then it is
      // still in its place.)
      let anchor = gap;
      let open = Infinity;
      const held = this.heldRow;
      if (this.isDragged(gap) && gap.hasAttribute("dragtarget")) {
        anchor = this.allRows().find(row => row.hasAttribute("arcla-gap-next"));
        // Over the favorites the list closes up where the row was, as it will once it is one.
        // Over the last pinned row, coming from below, the place is after it but above the line, where the
        // pointer is: the same place in the list, with the line under it.
        if (!this._favGrow && !(held && !held.down && this.isRowPinned(held.tab))) {
          open = this.openPlaceTop(anchor);
        }
      } else if (this._nothingAbove) {
        // With nothing above the line there is no place up there to drop between rows (the Pin slot is
        // for that): a row carried to the first place is the first row under New Tab. The line and New
        // Tab stay where they are while the first row moves down a place for it; following that row
        // would put them under the dragged one.
        open = gap.getBoundingClientRect().top - Math.max(0, this.shiftOf(gap));
      } else if (held?.down && held.tab == gap) {
        // And over the first unpinned one, coming from above, it is before that row and under the line.
        const box = gap.getBoundingClientRect();
        open = box.top - box.height;
      }
      const box = anchor?.getBoundingClientRect();
      // (A row that is not drawn has no place to follow.)
      let target = box?.height ? Math.min(box.top, open) - 51 : (this._midFrozen ?? this.divider.getBoundingClientRect().top);
      if (this._nothingAbove) {
        // Over the Pin slot the dragged row is shown above the line, which is a row lower for it (setOverPin).
        this._lineRest = target;
        target += this.pinLineBy();
      }
      top = Math.round((current + target - this.divider.getBoundingClientRect().top) * 100) / 100;
    }
    if (top != current) {
      this._midTop = top;
      this.periphery.style.setProperty("--arcla-mid-top", top + "px");
    }
    if (this.pinDrop && !this.pinDrop.hidden) {
      this.placePinDrop();
    }
  },

  /* Where the place a dragged first row came from is drawn, while it is still open there. Firefox
   * keeps it open: the rows after it are laid out a row higher (the dragged row is out of the
   * layout) and drawn back down by a row with `top`. The place closes as the dragged row is
   * carried past the rows below it (they move up into it) and moves up as it is carried among the
   * rows above the divider (they move down by a row): then there is none here. Infinity for none. */
  openPlaceTop(next) {
    if (!next?.isConnected) {
      return Infinity;
    }
    const moved = e => this.shiftOf(e);
    const laidOut = e => e.getBoundingClientRect().top - moved(e) - (parseFloat(e.style.top) || 0);
    const place = laidOut(next);
    const list = document.getElementById("tabbrowser-arrowscrollbox");
    for (const e of list.querySelectorAll(".tabbrowser-tab, .tab-group-label-container, tab-split-view-wrapper")) {
      if (!e.hasAttribute("dragtarget") && !e.hidden && moved(e) > 0 && laidOut(e) < place) {
        return Infinity;
      }
    }
    return place;
  },

  /* How far down an element is drawn from its place by a transform (Firefox parts rows for a dragged one so). */
  shiftOf(e) {
    try {
      const t = getComputedStyle(e).transform;
      return new DOMMatrixReadOnly(t == "none" ? undefined : t).m42;
    } catch (ex) {
      return 0;
    }
  },

  /* Rows open, close and move with short animations: follow them for a moment (all through a drag). */
  scheduleMid(ms = 700) {
    this._midUntil = Math.max(this._midUntil || 0, performance.now() + ms);
    this.placeMid(); // now, not a frame later: a window that is covered gets few frames
    if (this._midLoop) {
      return;
    }
    const tick = () => {
      this.placeMid();
      this._midLoop = this._dragTabs || performance.now() < this._midUntil ? requestAnimationFrame(tick) : 0;
    };
    this._midLoop = requestAnimationFrame(tick);
  },

  /* A tab with no page in it (and none on the way) is not drawn as a row: see arcla.css. */
  markBlank(tab) {
    let blank = false;
    try {
      const browser = tab.linkedBrowser;
      // A tab opened (or restored) blank loads its blank page too, which counts as loading but
      // never as busy: only busy, or a page, makes it a row. Any other tab with a document on the
      // way, or an address Firefox is about to load into it, is a row already.
      const openedBlank = tab.hasAttribute("arcla-opened-blank");
      blank =
        !tab.pinned &&
        !tab.splitview && // half of a row that is there anyway
        // A row of a GitHub folder waits blank until it is clicked.
        !tab.hasAttribute(this.TAB_GH) &&
        !tab.hasAttribute("arcla-gh-signin") &&
        isBlankPageURL(browser.currentURI.spec) &&
        !this.pageControlsBlank(browser) &&
        !tab.hasAttribute("busy") &&
        !tab.hasAttribute("arcla-opening") &&
        (this.restoring(tab)
          ? this.restoresBlank(tab)
          : openedBlank || (!browser.webProgress?.isLoadingDocument && !this.addressOnTheWay(browser)));
    } catch (e) {}
    if (tab.hasAttribute("arcla-blank") != blank) {
      // A row that appears in the list on screen (a new tab that got its page) does not make the others jump.
      // (Not while the window is still being put together at startup.)
      const before =
        !blank && this._settled && !this.calm && !tab.hidden && !tab.closing && this.spaceOf(tab) == this.activeId
          ? this.rowBoxes()
          : null;
      tab.toggleAttribute("arcla-blank", blank);
      this.updateDivider();
      if (before) {
        this.slideIn(tab, before);
      }
    }
  },

  /* about:blank is not always an empty page: one opened by a site's page belongs to that site, which
   * can put anything in it. Firefox's own test, which its address bar uses too. */
  pageControlsBlank(browser) {
    const uri = browser.currentURI;
    if (uri?.spec != "about:blank") {
      return false;
    }
    // A tab waiting to be restored has no page yet, only what the session says of it (restoresBlank),
    // and one that has not loaded anything has no principal.
    const tab = gBrowser.getTabForBrowser(browser);
    if ((tab && this.restoring(tab)) || (!browser.hasContentOpener && !browser.contentPrincipal)) {
      return false;
    }
    return !BrowserUIUtils.checkEmptyPageOrigin(browser, uri);
  },

  /* A page with nothing in it: a new tab. */
  isEmptyPage(browser) {
    return isBlankPageURL(browser.currentURI.spec) && !this.pageControlsBlank(browser);
  },

  /* Firefox gives a tab opened on an address that address as its typed value before it starts the
   * load, and keeps it until the page is there. (Typing in the search box sets it too, which is why
   * a tab opened blank does not ask this.) */
  addressOnTheWay(browser) {
    const typed = browser.userTypedValue;
    return !!typed && !isBlankPageURL(typed);
  },

  /* A tab waiting to be restored from the session, or being restored (reopened, duplicated, or the
   * selected one at startup), shows about:blank whatever its page: whether it is blank is in its saved
   * state. */
  restoring(tab) {
    try {
      return tab.hasAttribute("pending") || SessionStore.isTabRestoring(tab);
    } catch (e) {
      return tab.hasAttribute("pending");
    }
  },

  restoresBlank(tab) {
    try {
      const state = JSON.parse(SessionStore.getTabState(tab));
      const entries = state.entries || [];
      const entry = entries[(state.index || entries.length) - 1];
      return !state.userTypedValue && (!entry || isBlankPageURL(entry.url));
    } catch (e) {
      return false;
    }
  },

  /* As in Arc, a new tab that never got an address does not stay behind as a "New Tab" row:
   * it closes when you go to another tab of the same space. */
  closeIfBlank(tab) {
    if (
      !tab?.isConnected ||
      tab.closing ||
      tab.pinned ||
      tab.group ||
      tab.splitview ||
      this._switching ||
      this.isRowPinned(tab) ||
      tab.hasAttribute(this.TAB_PLACEHOLDER) ||
      tab.hasAttribute("busy") ||
      tab.hasAttribute("pending") ||
      tab.selected ||
      this.spaceOf(tab) != this.activeId ||
      this.spaceOf(gBrowser.selectedTab) != this.activeId
    ) {
      return;
    }
    const browser = tab.linkedBrowser;
    let blank = false;
    try {
      blank =
        this.isEmptyPage(browser) &&
        !browser.canGoBack &&
        !browser.canGoForward &&
        // Not on its way somewhere: nothing loading, nothing typed for it, and it was opened blank.
        !browser.webProgress?.isLoadingDocument &&
        !browser.userTypedValue &&
        tab.hasAttribute("arcla-opened-blank");
    } catch (e) {}
    if (blank) {
      gBrowser.removeTab(tab, { animate: false });
    }
  },

  onTabSelect(tab) {
    if (tab.pinned || tab.hasAttribute(this.TAB_PEEK)) {
      // A favorite of other logins brought up (Ctrl+Tab, say): go to a space that has them.
      if (tab.pinned && !this._switching && !this.isFavHere(tab)) {
        const there = this.spaces.find(s => s.container == (tab.userContextId || 0));
        if (there) {
          this.switchSpace(there.id);
        }
      }
      return;
    }
    // In a long list the selected row is brought into view.
    setTimeout(() => {
      if (tab.isConnected && tab.selected && !tab.hidden) {
        tab.scrollIntoView({ block: "nearest" });
      }
    }, 0);
    const space = this.spaceOf(tab);
    this.lastTab.set(space, tab);
    // Something outside the sidebar brought up a tab from another space: follow it.
    if (!this._switching && space != this.activeId && this.spaces.some(s => s.id == space)) {
      this.switchSpace(space);
    }
  },

  /* Dragging a row across the divider pins or unpins it. */
  onTabMove(tab) {
    // (A Peek's own tab is no row: wherever it is put, it is neither pinned nor unpinned by it.)
    if (this._ordering || tab.pinned || tab.group || this.isPeek(tab) || this.spaceOf(tab) != this.activeId) {
      return;
    }
    // While Firefox is still putting a split together its place says nothing yet (see adoptSplits).
    if (tab.splitview && !tab.splitview._arclaTabs) {
      return;
    }
    // (An open Peek's own tab is no neighbour: it is not drawn, and sits after the tab it is over.)
    const mine = this.rowsOf(this.tabsIn(this.activeId).filter(t => !t.group && !this.isPeek(t)));
    const i = mine.indexOf(this.rowOf(tab));
    const before = mine[i - 1];
    const after = mine[i + 1];
    if (after && this.isRowPinned(after) && !this.isRowPinned(tab)) {
      this.setPinned(tab, true);
    } else if (before && !this.isRowPinned(before) && this.isRowPinned(tab)) {
      this.setPinned(tab, false);
    }
  },

  setPinned(tab, on) {
    if (tab.pinned || tab.group) {
      return;
    }
    this.markPinned(this.rowOf(tab), on);
    this.orderPinned();
    this.updateDivider();
  },

  togglePinned(tab = gBrowser.selectedTab) {
    this.setPinned(tab, !this.isRowPinned(tab));
  },

  clearTabs() {
    // (Not an open Peek's own tab: it is no row. Over a pinned row or a favorite it stays; over a row that
    // is cleared it closes, as it does whenever another tab is brought up: see below.)
    const loose = this.tabsIn(this.activeId).filter(
      t => !this.isRowPinned(t) && !t.hasAttribute(this.TAB_PLACEHOLDER) && !this.isPeek(t)
    );
    if (!loose.length) {
      return;
    }
    // Keep something on screen: a pinned row if there is one, otherwise a fresh blank tab.
    // (A Peek over a row that goes counts as that row: bringing up another tab closes it.)
    if (loose.includes(gBrowser.selectedTab) || loose.includes(this.peekTab()?._arclaPeekFrom)) {
      const keep = this.tabsIn(this.activeId).find(
        t => this.isRowPinned(t) && !this.isHolder(t) && !t.hasAttribute("arcla-gh-signin")
      );
      gBrowser.selectedTab = keep || this.openBlankTab(this.activeId);
    }
    // As in Arc, cleared tabs go to the Archive, so a Clear by mistake can be undone.
    this.archiveTabs(loose, "clear");
  },

  /* ---------- Archive ----------
   * As in Arc: tabs below the divider that have not been on screen for their space's time
   * (archiveAfter, in hours) close by themselves and go to the Archive, where they can be found and
   * opened again. Clear sends its tabs there too. Kept always: favorites, pinned rows, folders and
   * what is in them, split views, the tab on screen, a tab playing sound and a page that would ask
   * before it is left. "On screen" is Firefox's own tab.lastAccessed, which the session keeps.
   *
   * The Archive is one file in the profile (ARCHIVE_FILE, compressed JSON), shared by all windows:
   * each window keeps a copy, every change is told to the others (ARCHIVE_TOPIC) and the window that
   * made it writes the file. An entry keeps the tab's back/forward history from the session store
   * (http and https pages only), without form contents, session storage or posted data. Private
   * windows neither archive nor read it. Arcla.now() is the clock, so tests can move it on. */

  ARCHIVE_FILE: "arcla-archive.jsonlz4",
  ARCHIVE_TOPIC: "arcla-archive-changed",
  ARCHIVE_HOURS: [12, 24, 168, 720],
  ARCHIVE_KEEP_DAYS: 30,
  ARCHIVE_MAX: 1000,
  ARCHIVE_CHECK_MS: 5 * 60 * 1000,
  ARCHIVE_SETTLE_MS: 60 * 1000, // after start and after waking, before the first check

  now() {
    return Date.now();
  },

  setUpArchive() {
    this.archive = [];
    this.archiveScope = "space";
    this.archiveQuery = "";
    this.archivePrivate = PrivateBrowsingUtils.isWindowPrivate(window);
    document.documentElement.toggleAttribute("arcla-private", this.archivePrivate);
    this.buildArchiveView();
    document.getElementById("arcla-sidebar-archive")?.toggleAttribute("hidden", this.archivePrivate);
    if (this.archivePrivate) {
      return;
    }
    this._archiveOnClose = new WeakMap();
    this._archiveRemovedWhileLoading = new Set();
    gBrowser.tabContainer.addEventListener("TabClose", e => this.onArchivedTabClose(e.target));
    this.archiveReady = this.loadArchive();
    // A change just before quitting is still written.
    const blocker = () => this._archiveWrite;
    IOUtils.profileBeforeChange.addBlocker("Arcla: saving the Archive", blocker);

    const changed = (subject, topic, data) => {
      if (subject != window) {
        this.applyArchiveChange(JSON.parse(data));
      }
    };
    const wake = () => this.scheduleArchiveCheck(this.ARCHIVE_SETTLE_MS);
    Services.obs.addObserver(changed, this.ARCHIVE_TOPIC);
    Services.obs.addObserver(wake, "wake_notification");
    this._archiveTimer = setInterval(() => this.archiveDue(), this.ARCHIVE_CHECK_MS);
    this.scheduleArchiveCheck(this.ARCHIVE_SETTLE_MS);
    window.addEventListener(
      "unload",
      () => {
        Services.obs.removeObserver(changed, this.ARCHIVE_TOPIC);
        Services.obs.removeObserver(wake, "wake_notification");
        clearInterval(this._archiveTimer);
        clearTimeout(this._archiveSoon);
        // Once this window's last write is done it no longer needs to hold up the quit.
        Promise.resolve(this._archiveWrite).finally(() => IOUtils.profileBeforeChange.removeBlocker(blocker));
      },
      { once: true }
    );
  },

  scheduleArchiveCheck(ms) {
    clearTimeout(this._archiveSoon);
    this._archiveSoon = setTimeout(() => this.archiveDue(), ms);
  },

  get archivePath() {
    return PathUtils.join(PathUtils.profileDir, this.ARCHIVE_FILE);
  },

  /* Another window's copy, if one is open; otherwise the file. */
  async loadArchive() {
    for (const w of Services.wm.getEnumerator("navigator:browser")) {
      if (w != window && w.Arcla?._archiveLoaded && !w.Arcla.archivePrivate) {
        this.archive = this.cleanArchive(structuredClone(w.Arcla.archive));
        this._archiveLoaded = true;
        return;
      }
    }
    let saved = [];
    try {
      if (await IOUtils.exists(this.archivePath)) {
        saved = await IOUtils.readJSON(this.archivePath, { decompress: true });
      }
    } catch (e) {
      console.error("Arcla: the Archive was unreadable, starting empty", e);
    }
    // Changes other windows made while the file was being read win: theirs are newer.
    const removed = this._archiveRemovedWhileLoading;
    const fromFile = (Array.isArray(saved) ? saved : []).filter(e => !removed.has(e?.id));
    this.archive = this.cleanArchive([...this.archive, ...fromFile]);
    this._archiveLoaded = true;
    removed.clear();
    this.renderArchive();
  },

  /* Only well-formed entries of http(s) pages, newest first, none twice, at most ARCHIVE_MAX and none
   * older than ARCHIVE_KEEP_DAYS. */
  cleanArchive(list) {
    const oldest = this.now() - this.ARCHIVE_KEEP_DAYS * 864e5;
    const seen = new Set();
    const out = [];
    for (const e of list) {
      const entry = this.validEntry(e);
      if (entry && entry.at >= oldest && !seen.has(entry.id)) {
        seen.add(entry.id);
        out.push(entry);
      }
    }
    out.sort((a, b) => b.at - a.at);
    return out.slice(0, this.ARCHIVE_MAX);
  },

  isWebAddress(url) {
    try {
      const u = new URL(url);
      return u.protocol == "https:" || u.protocol == "http:";
    } catch (e) {
      return false;
    }
  },

  /* A history entry of the session store, kept to what is needed to go back to the page. */
  cleanHistoryEntry(h) {
    if (!h || typeof h.url != "string" || !this.isWebAddress(h.url)) {
      return null;
    }
    const out = { url: h.url.slice(0, 8192), title: typeof h.title == "string" ? h.title.slice(0, 500) : "" };
    for (const k of ["triggeringPrincipal_base64", "principalToInherit_base64", "partitionedPrincipalToInherit_base64", "csp", "referrerInfo", "hasUserInteraction"]) {
      if (h[k] !== undefined && typeof h[k] != "object") {
        out[k] = h[k];
      }
    }
    return out;
  },

  validEntry(e) {
    if (!e || typeof e != "object" || typeof e.id != "string" || !Number.isFinite(e.at)) {
      return null;
    }
    const history = (Array.isArray(e.history) ? e.history : []).map(h => this.cleanHistoryEntry(h)).filter(Boolean).slice(-50);
    if (!history.length) {
      return null;
    }
    const index = Number.isInteger(e.index) ? Math.min(Math.max(e.index, 0), history.length - 1) : history.length - 1;
    return {
      id: e.id.slice(0, 40),
      at: e.at,
      space: typeof e.space == "string" ? e.space.slice(0, 40) : "",
      spaceName: typeof e.spaceName == "string" ? e.spaceName.slice(0, 40) : "",
      why: e.why == "clear" ? "clear" : "auto",
      url: history[index].url,
      title: (typeof e.title == "string" && e.title ? e.title : history[index].title || history[index].url).slice(0, 500),
      history,
      index,
      userContextId: Number.isInteger(e.userContextId) && e.userContextId > 0 ? e.userContextId : 0,
    };
  },

  /* The entry for a tab, or null for one with no web page in it (nothing to go back to). */
  entryFor(tab, why) {
    let state;
    try {
      state = JSON.parse(SessionStore.getTabState(tab));
      // The session store reads a page's history a while after it changes; a tab that has loaded
      // reads its own, which is always up to date. (A tab not loaded since the restart has none,
      // and the session's copy is right.)
      const bc = tab.linkedBrowser.browsingContext;
      if (!tab.hasAttribute("pending") && bc?.sessionHistory?.count) {
        const { SessionHistory } = ChromeUtils.importESModule("resource://gre/modules/sessionstore/SessionHistory.sys.mjs");
        Object.assign(state, SessionHistory.collectFromParent(bc.currentURI?.spec, true, bc.sessionHistory));
      }
    } catch (e) {
      return null;
    }
    const all = Array.isArray(state.entries) ? state.entries : [];
    // The session's index counts from 1; leave out the entries that are not web pages.
    const current = all[Math.min(Math.max((state.index || all.length) - 1, 0), all.length - 1)];
    if (!current || !this.isWebAddress(current.url)) {
      return null;
    }
    const kept = all.filter(h => h && this.isWebAddress(h.url));
    const sp = this.spaces.find(s => s.id == this.spaceOf(tab));
    return this.validEntry({
      id: "a" + this.now().toString(36) + Math.floor(Math.random() * 1e9).toString(36),
      at: this.now(),
      space: sp?.id || "",
      spaceName: sp?.name || "",
      why,
      title: tab.label,
      history: kept,
      index: kept.indexOf(current),
      userContextId: state.userContextId,
    });
  },

  /* Close tabs into the Archive. Tabs with nothing to go back to just close. */
  archiveTabs(tabs, why) {
    tabs = tabs.filter(t => t && !t.closing);
    if (!tabs.length) {
      return;
    }
    if (!this.archivePrivate) {
      // Read now (the page is still there) but added only when the tab really closes: a page that
      // asks before it is left can be kept open.
      for (const t of tabs) {
        const entry = this.entryFor(t, why);
        if (entry) {
          this._archiveOnClose.set(t, entry);
        }
      }
    }
    gBrowser.removeTabs(tabs, { animate: false });
  },

  /* A tab closed by archiveTabs: its entry joins the Archive (those closing together, in one change). */
  onArchivedTabClose(tab) {
    const entry = this._archiveOnClose.get(tab);
    if (!entry) {
      return;
    }
    this._archiveOnClose.delete(tab);
    (this._archiveClosing ||= []).push(entry);
    if (this._archiveClosing.length == 1) {
      Promise.resolve().then(() => {
        const add = this._archiveClosing;
        this._archiveClosing = null;
        this.changeArchive({ add });
      });
    }
  },

  /* A change made here: applied, told to the other windows, saved. */
  changeArchive(change) {
    this.applyArchiveChange(change);
    Services.obs.notifyObservers(window, this.ARCHIVE_TOPIC, JSON.stringify(change));
    this.saveArchive();
  },

  applyArchiveChange({ add = [], remove = [] }) {
    const gone = new Set(remove);
    if (!this._archiveLoaded) {
      remove.forEach(id => this._archiveRemovedWhileLoading.add(id));
    }
    this.archive = this.cleanArchive([...add, ...this.archive.filter(e => !gone.has(e.id))]);
    this.renderArchive();
  },

  saveArchive() {
    // One write at a time; a write asked for meanwhile saves the list as it is then.
    this._archiveWrite = (this._archiveWrite || Promise.resolve())
      .then(() => this.archiveReady)
      .then(() => IOUtils.writeJSON(this.archivePath, this.archive, { compress: true, tmpPath: this.archivePath + ".tmp" }))
      .catch(e => console.error("Arcla: could not save the Archive", e));
    return this._archiveWrite;
  },

  /* Hours a space keeps an unused tab. */
  archiveHours(spaceId) {
    const h = this.spaces.find(s => s.id == spaceId)?.archiveAfter;
    return this.ARCHIVE_HOURS.includes(h) ? h : 12;
  },

  /* Whether a tab is one auto-archive may close. */
  canAutoArchive(tab) {
    if (tab.pinned || tab.closing || tab.selected || tab.splitview || this.isRowPinned(tab)) {
      return false;
    }
    if (this.isHolder(tab) || tab.hasAttribute(this.TAB_PLACEHOLDER) || tab.hasAttribute(this.TAB_GH) || tab.hasAttribute("arcla-gh-signin")) {
      return false;
    }
    if (tab.hasAttribute("soundplaying") || tab.multiselected) {
      return false;
    }
    // Only web pages: there is nothing to go back to in the others (Settings, a new tab), so they stay.
    try {
      return !tab.linkedBrowser.hasBeforeUnload && this.isWebAddress(tab.linkedBrowser.currentURI?.spec);
    } catch (e) {
      return false;
    }
  },

  archiveDue() {
    if (this.archivePrivate || !this._archiveLoaded || this._dragTabs) {
      return;
    }
    const now = this.now();
    const due = gBrowser.tabs.filter(t => {
      if (!this.canAutoArchive(t)) {
        return false;
      }
      const last = t.lastAccessed;
      return Number.isFinite(last) && last > 0 && now - last >= this.archiveHours(this.spaceOf(t)) * 36e5;
    });
    if (!due.length) {
      return;
    }
    this.archiveTabs(due, "auto");
    this.updateDivider();
  },

  /* ---------- The Archive view: in the sidebar, in place of the space's rows ---------- */

  buildArchiveView() {
    const el = this.el.bind(this);
    this.archiveSearch = el("input", {
      id: "arcla-archive-search",
      type: "search",
      placeholder: "Search the Archive",
      oninput: () => {
        this.archiveQuery = this.archiveSearch.value;
        this.renderArchive();
      },
    });
    this.archiveScopes = el(
      "div",
      { class: "seg" },
      ...[
        ["space", ""],
        ["all", "All spaces"],
      ].map(([scope, text]) =>
        el("button", {
          "data-scope": scope,
          text,
          onclick: () => {
            this.archiveScope = scope;
            this.renderArchive();
          },
        })
      )
    );
    this.archiveList = el("div", { id: "arcla-archive-list" });
    this.archiveView = el(
      "div",
      { id: "arcla-archive", hidden: "true" },
      el(
        "div",
        { class: "head" },
        el("button", { id: "arcla-archive-back", class: "arcla-icon-btn small", title: "Back to tabs", onclick: () => this.toggleArchive(false) }),
        el("span", { class: "title", text: "Archive" })
      ),
      el("div", { class: "search" }, this.archiveSearch),
      this.archiveScopes,
      this.archiveList
    );
    this.archiveView.addEventListener("keydown", e => {
      if (e.key == "Escape") {
        e.preventDefault();
        this.toggleArchive(false);
      }
    });
    const tabs = document.getElementById("tabbrowser-tabs");
    tabs.insertBefore(this.archiveView, document.getElementById("tabbrowser-arrowscrollbox"));
    // Another tab coming on screen (Ctrl+T, a link, Ctrl+Tab) brings the rows back, so the tab on
    // screen is always in sight.
    gBrowser.tabContainer.addEventListener("TabSelect", () => this.archiveOpen && this.toggleArchive(false));
  },

  get archiveOpen() {
    return !!this.archiveView && !this.archiveView.hidden;
  },

  toggleArchive(open = !this.archiveOpen) {
    if (this.archivePrivate) {
      open = false;
    }
    this.archiveView.hidden = !open;
    document.getElementById("tabbrowser-tabs").toggleAttribute("arcla-archive", open);
    document.getElementById("arcla-archive-btn")?.toggleAttribute("open", open);
    if (open) {
      this.archiveQuery = this.archiveSearch.value = "";
      this.renderArchive();
      this.archiveSearch.focus();
    }
  },

  dayLabel(at) {
    const day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const today = day(new Date(this.now()));
    const that = day(new Date(at));
    if (that == today) {
      return "Today";
    }
    if (that == day(new Date(today - 12 * 36e5))) {
      return "Yesterday";
    }
    const opts = { weekday: "long", day: "numeric", month: "long" };
    if (new Date(at).getFullYear() != new Date(this.now()).getFullYear()) {
      opts.year = "numeric";
    }
    return new Date(at).toLocaleDateString(undefined, opts);
  },

  /* What the Archive shows now: its scope and the search, newest first. */
  archiveShown() {
    const words = this.archiveQuery.toLocaleLowerCase().split(/\s+/).filter(Boolean);
    return this.archive.filter(
      e =>
        (this.archiveScope == "all" || e.space == this.activeId) &&
        words.every(w => e.title.toLocaleLowerCase().includes(w) || e.url.toLocaleLowerCase().includes(w))
    );
  },

  renderArchive() {
    if (!this.archiveOpen) {
      return;
    }
    const el = this.el.bind(this);
    for (const b of this.archiveScopes.children) {
      if (b.dataset.scope == "space") {
        b.textContent = this.activeSpace.name;
      }
      b.classList.toggle("sel", b.dataset.scope == this.archiveScope);
    }
    const shown = this.archiveShown();
    const nodes = [];
    let day = null;
    for (const e of shown) {
      const label = this.dayLabel(e.at);
      if (label != day) {
        day = label;
        nodes.push(el("div", { class: "day", text: label }));
      }
      const sp = this.spaces.find(s => s.id == e.space);
      const end =
        this.archiveScope == "all"
          ? el("span", { class: "space", text: sp?.icon ? `${sp.icon} ${sp.name}` : sp?.name || e.spaceName || "" })
          : el("span", { class: "when", text: new Date(e.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) });
      const icon = el("img", { class: "icon", alt: "" });
      icon.src = "page-icon:" + e.url;
      nodes.push(
        el(
          "div",
          { class: "row", "data-id": e.id, title: `${e.title}\n${e.url}`, onclick: () => this.reopenArchived(e.id) },
          icon,
          el("span", { class: "label", text: e.title }),
          end,
          el("button", {
            class: "remove",
            title: "Remove from the Archive",
            onclick: ev => {
              ev.stopPropagation();
              this.changeArchive({ remove: [e.id] });
            },
          })
        )
      );
    }
    if (!shown.length) {
      nodes.push(el("div", { class: "empty", text: this.archiveQuery ? "Nothing archived matches" : "Nothing archived yet" }));
    }
    this.archiveList.replaceChildren(...nodes);
  },

  /* Open an archived tab again: at the top of today's tabs in the space on screen, with its history. */
  reopenArchived(id) {
    const entry = this.archive.find(e => e.id == id);
    if (!entry) {
      return null;
    }
    const tab = gBrowser.addTrustedTab("about:blank", { skipAnimation: true, userContextId: entry.userContextId });
    this.setSpace(tab, this.activeId);
    SessionStore.setTabState(
      tab,
      JSON.stringify({
        entries: entry.history,
        index: entry.index + 1,
        userContextId: entry.userContextId,
        extData: { [this.TAB_SPACE]: this.activeId },
      })
    );
    const first = this.tabsIn(this.activeId).find(
      t => t != tab && !this.isRowPinned(t) && !t.hasAttribute(this.TAB_PLACEHOLDER) && !this.isHolder(t) && !this.isPeek(t)
    );
    if (first) {
      gBrowser.moveTabBefore(tab, this.rowOf(first));
    }
    gBrowser.selectedTab = tab;
    this.changeArchive({ remove: [id] });
    this.toggleArchive(false);
    this.updateDivider();
    return tab;
  },

  /* ---------- Spaces ---------- */

  switchSpace(id) {
    if (!this.spaces.some(s => s.id == id) || id == this.activeId) {
      return;
    }
    const from = this.spaces.findIndex(s => s.id == this.activeId);
    const to = this.spaces.findIndex(s => s.id == id);
    this.activeId = id;
    this.saveState();
    this.render();
    this.applySpace();
    const list = document.getElementById("tabbrowser-tabs");
    list.removeAttribute("arcla-slide");
    void list.offsetWidth;
    list.setAttribute("arcla-slide", to > from ? "next" : "prev");
  },

  stepSpace(delta) {
    const i = this.spaces.findIndex(s => s.id == this.activeId);
    const next = this.spaces[(i + delta + this.spaces.length) % this.spaces.length];
    this.switchSpace(next.id);
  },

  addSpace() {
    const used = new Set(this.spaces.map(s => s.color));
    const color = (this.THEMES.find(t => !used.has(t.id)) || this.THEMES[this.spaces.length % this.THEMES.length]).id;
    const name = "Space " + (this.spaces.length + 1);
    // A new space starts with logins of its own, signed out everywhere (its menu can share another's).
    const sp = this.newSpace(name, color, this.makeContainer(name));
    this.spaces.push(sp);
    this.switchSpace(sp.id);
    this.openEditor(document.getElementById("arcla-space-more"));
  },

  /* Deleting the last space with a set of logins deletes those logins too: ask first. */
  deleteSpace(id, { confirmed = false } = {}) {
    if (this.spaces.length < 2) {
      return;
    }
    const i = this.spaces.findIndex(s => s.id == id);
    const sp = this.spaces[i];
    const heir = this.spaces[i == 0 ? 1 : i - 1];
    if (!confirmed && sp.container && !this.sharers(sp).length) {
      this.confirmDelete(sp, heir);
      return;
    }
    // Its tabs are kept: they move to the neighbouring space, with its logins. The blank stand-in of an
    // empty space is not a tab anyone opened; it is closed once the heir is on screen.
    const blanks = [];
    const moved = [];
    for (const tab of this.tabsIn(id)) {
      if (tab.hasAttribute(this.TAB_PLACEHOLDER) && !this.isHolder(tab)) {
        blanks.push(tab);
      } else {
        this.setSpace(tab, heir.id);
        if ((tab.userContextId || 0) != heir.container) {
          moved.push([tab, heir.container]);
        }
      }
    }
    this.spaces.splice(i, 1);
    this.lastTab.delete(id);
    this.activeId = heir.id;
    this.saveState();
    this.render();
    this.reopen(moved);
    // Favorites with logins no space has now join the heir's.
    this.followLogins(new Map([[id, sp.container]]), [sp.own]);
    this.applySpace();
    for (const tab of blanks) {
      if (!tab.selected && !tab.closing) {
        gBrowser.removeTab(tab, { animate: false });
      }
    }
    this.dropContainers([sp.container, sp.own]);
  },

  confirmDelete(sp, heir) {
    const el = this.el.bind(this);
    if (!this.confirmBox) {
      this.confirmBox = el("div", { id: "arcla-confirm", popover: "auto", role: "alertdialog" });
      document.body.append(this.confirmBox);
    }
    const box = this.confirmBox;
    const close = () => box.hidePopover();
    const yes = el("button", {
      class: "danger",
      text: "Delete Space",
      onclick: () => {
        close();
        this.deleteSpace(sp.id, { confirmed: true });
      },
    });
    box.replaceChildren(
      el("div", { class: "title", text: `Delete “${sp.name}”?` }),
      el("div", {
        class: "text",
        text: `Its tabs move to ${heir.name} and open with ${heir.name}'s logins. ${sp.name}'s cookies and sign-ins are deleted.`,
      }),
      el("div", { class: "buttons" }, el("button", { text: "Cancel", onclick: close }), yes)
    );
    box.showPopover();
    yes.focus();
  },

  openEditor(anchor) {
    const el = this.el.bind(this);
    const sp = this.activeSpace;
    // Which half of the Look switch is showing. Choosing Theme alone changes nothing until a theme is picked.
    let look = sp.theme ? "theme" : "colour";
    // The Logins switch: Own, or Shared (with the spaces listed). Choosing Shared alone changes nothing until a
    // space is picked.
    let logins = this.sharers(sp).length ? "shared" : "own";
    let reopened = 0;
    const loginsNote = el("div", { class: "note" });
    const update = () => {
      this.saveState();
      this.render();
      this.editor.setAttribute("look", look);
      for (const b of this.editor.querySelectorAll("[data-color]")) {
        b.classList.toggle("sel", !sp.theme && b.dataset.color == sp.color);
      }
      for (const b of this.editor.querySelectorAll("[data-mode]")) {
        b.classList.toggle("sel", b.dataset.mode == sp.mode);
      }
      for (const b of this.editor.querySelectorAll("[data-look]")) {
        b.classList.toggle("sel", b.dataset.look == look);
      }
      for (const b of this.editor.querySelectorAll("[data-theme]")) {
        b.classList.toggle("sel", b.dataset.theme == sp.theme?.id);
      }
      for (const b of this.editor.querySelectorAll("[data-archive]")) {
        b.classList.toggle("sel", Number(b.dataset.archive) == sp.archiveAfter);
      }
      this.editor.setAttribute("logins", logins);
      const shared = this.sharers(sp);
      for (const b of this.editor.querySelectorAll("[data-logins]")) {
        b.classList.toggle("sel", b.dataset.logins == logins);
      }
      for (const b of this.editor.querySelectorAll("[data-share]")) {
        b.classList.toggle("sel", shared.some(s => s.id == b.dataset.share));
      }
      loginsNote.textContent =
        logins == "own"
          ? "Sites in this space have their own cookies and sign-ins. History and bookmarks are shared by all spaces."
          : shared.length
            ? `Signed in wherever ${shared.map(s => s.name).join(", ")} ${shared.length > 1 ? "are" : "is"}.`
            : "Choose the space whose logins this one uses.";
      if (reopened) {
        loginsNote.textContent += ` ${reopened} open ${reopened == 1 ? "tab" : "tabs"} reloaded with these logins.`;
      }
    };
    const icon = el("input", { id: "arcla-sp-icon", type: "text", maxlength: "8", placeholder: "●", value: sp.icon });
    const name = el("input", { id: "arcla-sp-name", type: "text", maxlength: "40", value: sp.name });
    icon.addEventListener("input", () => {
      sp.icon = icon.value.trim();
      update();
    });
    name.addEventListener("input", () => {
      sp.name = name.value.trim() || "Space";
      this.nameContainer(sp);
      update();
    });
    name.addEventListener("keydown", e => {
      if (e.key == "Enter") {
        this.editor.hidePopover();
      }
    });
    const swatches = this.THEMES.map(t =>
      el("button", {
        class: "swatch",
        "data-color": t.id,
        title: t.id,
        style: `background:${this.swatchColor(t)}`,
        onclick: () => {
          sp.color = t.id;
          sp.theme = null;
          look = "colour";
          update();
        },
      })
    );
    const lookSwitch = [
      ["colour", "Colour"],
      ["theme", "Theme"],
    ].map(([l, label]) =>
      el("button", {
        "data-look": l,
        text: label,
        onclick: () => {
          look = l;
          // Back on Colour the space takes the colour it kept all along; Theme waits for a theme to be picked.
          if (l == "colour") {
            sp.theme = null;
          }
          update();
        },
      })
    );
    const themeList = el("div", { class: "themes" });
    const fillThemes = () => {
      const chip = p => `background:linear-gradient(135deg, ${p.bg1}, ${p.bg2})`;
      const themes = this.installedThemes || [];
      themeList.replaceChildren(
        ...themes.map(t =>
          el(
            "button",
            {
              class: "theme",
              "data-theme": t.id,
              title: t.name,
              onclick: () => {
                sp.theme = t;
                update();
              },
            },
            el("span", { class: "chip", style: chip(this.themePaletteOf({ theme: t })) }),
            el("span", { class: "name", text: t.name }),
            el("span", { class: "tick" })
          )
        ),
        ...(this.installedThemes && !themes.length ? [el("div", { class: "none", text: "No themes with colours installed" })] : [])
      );
      update();
    };
    this._editorThemes = () => {
      if (this.editor.matches(":popover-open")) {
        fillThemes();
      }
    };
    const getMore = el("button", { class: "more", text: "Get more themes", onclick: () => this.openThemesPage() });
    const modes = [
      ["auto", "Auto"],
      ["light", "Light"],
      ["dark", "Dark"],
    ].map(([m, label]) =>
      el("button", {
        "data-mode": m,
        text: label,
        onclick: () => {
          sp.mode = m;
          update();
        },
      })
    );
    const archiveAfter = [
      [12, "12 hours"],
      [24, "24 hours"],
      [168, "7 days"],
      [720, "30 days"],
    ].map(([h, label]) =>
      el("button", {
        "data-archive": h,
        text: label,
        onclick: () => {
          sp.archiveAfter = h;
          update();
        },
      })
    );
    this.editor.replaceChildren(
      el("label", { text: "Space" }),
      el("div", { class: "pop-row" }, icon, name),
      el("label", { text: "Look" }),
      el("div", { class: "seg look" }, ...lookSwitch),
      el(
        "div",
        { class: "look-colour" },
        el("div", { class: "swatches" }, ...swatches),
        el("label", { text: "Appearance" }),
        el("div", { class: "seg" }, ...modes)
      ),
      el("div", { class: "look-theme" }, themeList, getMore),
      el("label", { text: "Archive tabs after" }),
      el("div", { class: "seg archive" }, ...archiveAfter),
      el("div", { class: "hint", text: "Tabs below the line you have not used for this long go to the Archive." }),
      el("label", { text: "AI panel" }),
      el(
        "select",
        { id: "arcla-sp-ai", onchange: e => this.aiChoose(e.target.value, sp) },
        el("option", { value: "", text: "Choose when first opened" }),
        ...Object.entries(this.AI_PROVIDERS).map(([id, p]) => el("option", { value: id, text: p.name })),
        el("option", { value: "none", text: "None" })
      )
    );
    this.editor.querySelector("#arcla-sp-ai").value = sp.ai;
    fillThemes();
    const loginsSwitch = [
      ["own", "Own"],
      ["shared", "Shared"],
    ].map(([l, label]) =>
      el("button", {
        "data-logins": l,
        text: label,
        onclick: () => {
          logins = l;
          if (l == "own") {
            reopened += this.setLogins(sp, null);
          }
          update();
        },
      })
    );
    const others = this.spaces.filter(s => s != sp);
    const shareList = el(
      "div",
      { class: "themes spaces" },
      ...others.map(s =>
        el(
          "button",
          {
            class: "theme",
            "data-share": s.id,
            title: s.name,
            onclick: () => {
              reopened += this.setLogins(sp, s);
              update();
            },
          },
          el("span", { class: "dot", style: `background:${s.theme ? this.themePaletteOf(s).bg1 : this.swatchColor(this.THEMES.find(t => t.id == s.color) || this.THEMES[0])}` }),
          el("span", { class: "name", text: s.icon ? `${s.icon} ${s.name}` : s.name }),
          el("span", { class: "tick" })
        )
      )
    );
    if (others.length) {
      this.editor.append(
        el(
          "div",
          { class: "logins" },
          el("label", { text: "Logins" }),
          el("div", { class: "seg" }, ...loginsSwitch),
          el("div", { class: "logins-shared" }, shareList),
          loginsNote
        )
      );
    }
    if (this.spaces.length > 1) {
      this.editor.append(
        el("button", {
          class: "pop-danger",
          text: "Delete Space",
          onclick: () => {
            this.editor.hidePopover();
            this.deleteSpace(sp.id);
          },
        })
      );
    }
    update();
    const r = anchor.getBoundingClientRect();
    this.editor.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 268)) + "px";
    this.editor.style.top = r.bottom + 6 + "px";
    this.editor.showPopover();
    name.select();
  },

  /* ---------- The sidebar's own right-click menu ---------- */

  /* Right-click on an empty part of the sidebar: new tab, folder, GitHub folder, space. */
  setUpSidebarMenu() {
    const popup = (this.sidebarMenu = document.createXULElement("menupopup"));
    popup.id = "arcla-sidebar-menu";
    const item = (label, run, id) => {
      const mi = document.createXULElement("menuitem");
      mi.setAttribute("label", label);
      if (id) {
        mi.id = id;
      }
      mi.addEventListener("command", run);
      return mi;
    };
    const gh = document.createXULElement("menu");
    gh.id = "arcla-sidebar-github";
    gh.setAttribute("label", "New GitHub folder");
    const ghPopup = document.createXULElement("menupopup");
    ghPopup.append(
      item("Pull requests", () => this.newGitHubFolder("pulls"), "arcla-sidebar-github-pulls"),
      item("Issues assigned to me", () => this.newGitHubFolder("issues"), "arcla-sidebar-github-issues")
    );
    gh.append(ghPopup);
    popup.append(
      item("New Tab", () => BrowserCommands.openTab(), "arcla-sidebar-newtab"),
      item("New Folder", () => this.newEmptyFolder(), "arcla-sidebar-folder"),
      gh,
      document.createXULElement("menuseparator"),
      item("New Space", () => this.addSpace(), "arcla-sidebar-space"),
      item("Archived Tabs", () => this.toggleArchive(true), "arcla-sidebar-archive"),
      item("Boost This Site…", () => this.openBoosts(), "arcla-sidebar-boosts"),
      document.createXULElement("menuseparator"),
      item("", () => {}, "arcla-sidebar-sync-state"),
      item("Sync Now", () => this.syncCommand(), "arcla-sidebar-sync")
    );
    popup.querySelector("#arcla-sidebar-sync-state").setAttribute("disabled", "true");
    // Where a link to another site opens from a pinned tab or a favorite: in Peek, or in a new tab.
    const peek = document.createXULElement("menu");
    peek.id = "arcla-sidebar-peek";
    peek.setAttribute("label", "Links in pinned tabs and favorites");
    const peekPopup = document.createXULElement("menupopup");
    const choice = (label, on, id) => {
      const mi = item(label, () => Services.prefs.setBoolPref(this.PREF_PEEK_PINNED, on), id);
      mi.setAttribute("type", "radio");
      mi.setAttribute("name", "arcla-sidebar-peek");
      return mi;
    };
    peekPopup.append(choice("Open in Peek", true, "arcla-sidebar-peek-peek"), choice("Open in a new tab", false, "arcla-sidebar-peek-tab"));
    peek.append(peekPopup);
    popup.append(document.createXULElement("menuseparator"), peek);
    this.setUpLinksMenu(popup);
    popup.addEventListener("popupshowing", e => {
      if (e.target == popup) {
        this.updateSyncItems();
        popup.querySelector("#arcla-sidebar-boosts").disabled = !this.boostOrigin?.();
        const on = Services.prefs.getBoolPref(this.PREF_PEEK_PINNED, true);
        for (const [id, checked] of [["arcla-sidebar-peek-peek", on], ["arcla-sidebar-peek-tab", !on]]) {
          const mi = popup.querySelector("#" + id);
          if (checked) {
            mi.setAttribute("checked", "true");
          } else {
            mi.removeAttribute("checked");
          }
        }
      }
    });
    document.getElementById("mainPopupSet").append(popup);

    const side = document.getElementById("sidebar-container");
    side.addEventListener(
      "contextmenu",
      e => {
        const t = e.composedTarget || e.target;
        const on = t.closest?.(
          ".tabbrowser-tab, tab-split-view-wrapper, tab-group, #urlbar-container, #nav-bar, toolbarbutton, button, input, #arcla-space-head, #arcla-bottom"
        );
        if (on) {
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        popup.openPopupAtScreen(e.screenX, e.screenY, true, e);
      },
      true
    );
  },

  /* ---------- Import from Arc (agreed 2026-12-02; drawing: docs/firefox/20-arc-import.png) ----------
   * Arc's spaces, pinned tabs, folders, split views and favourites become Arcla's own; history, passwords
   * and cookies come from Arc's Chromium profiles. Reading Arc's files is in arcla-arc.sys.mjs, next to
   * this file; building the sidebar from what it read is here. Arc's files are never changed.
   *
   * What was imported is kept in the profile (arcla-arc-import.json): a second import brings only what
   * is new in Arc, and leaves alone what was imported and then closed, moved or deleted here. */

  // Where this file was loaded from, so the module beside it is found in a build and in a preview copy.
  ARC_MODULE: new URL("arcla-arc.sys.mjs", Components.stack.filename.split(" -> ").pop()).href,
  PREF_ARC_OFFER: "arcla.arc.offer",

  arcModule() {
    return ChromeUtils.importESModule(this.ARC_MODULE);
  },

  setUpArcImport() {
    const el = this.el.bind(this);
    this.arcSheet = el("div", { id: "arcla-arc", popover: "manual" });
    this.arcSheet.addEventListener("keydown", e => {
      if (e.key == "Escape" && !this._arcBusy) {
        this.closeArcSheet();
      }
    });
    document.body.append(this.arcSheet);

    const item = document.createXULElement("menuitem");
    item.id = "arcla-sidebar-arc";
    item.setAttribute("label", "Import from Arc…");
    item.addEventListener("command", () => this.startArcImport());
    this.sidebarMenu.append(document.createXULElement("menuseparator"), item);
    this.sidebarMenu.addEventListener("popupshowing", e => {
      if (e.target != this.sidebarMenu) {
        return;
      }
      // Greyed until Arc is found, which takes a moment the first time.
      item.disabled = !this._arc;
      this.arcModule()
        .findArc()
        .then(arc => {
          this._arc = arc;
          item.disabled = !arc;
          item.setAttribute("label", arc ? "Import from Arc…" : "Import from Arc… (Arc not found)");
        })
        .catch(console.error);
    });

    // A new Arcla, on the computer of someone with Arc: offer it once, before anything else.
    if (this._freshProfile && Services.prefs.getBoolPref(this.PREF_ARC_OFFER, true)) {
      this.arcModule()
        .findArc()
        .then(arc => {
          this._arc = arc;
          if (arc && !window.closed && Services.prefs.getBoolPref(this.PREF_ARC_OFFER, true)) {
            Services.prefs.setBoolPref(this.PREF_ARC_OFFER, false);
            this.showArcOffer();
          }
        })
        .catch(console.error);
    }
  },

  openArcSheet(...children) {
    this.arcSheet.replaceChildren(...children);
    if (!this.arcSheet.matches(":popover-open")) {
      this.arcSheet.showPopover();
    }
    (this.arcSheet.querySelector("button.pri") || this.arcSheet.querySelector("button"))?.focus();
  },

  closeArcSheet() {
    if (this.arcSheet.matches(":popover-open")) {
      this.arcSheet.hidePopover();
    }
  },

  arcButtons(...buttons) {
    return this.el(
      "div",
      { class: "btns" },
      ...buttons.map(([text, run, pri]) => this.el("button", { class: pri ? "pri" : "", text, onclick: run }))
    );
  },

  /* 1: the offer on a new Arcla's first window. */
  showArcOffer() {
    const el = this.el.bind(this);
    this.openArcSheet(
      el("div", { class: "logo" }),
      el("h2", { text: "Moving from Arc?" }),
      el("p", {
        text: "Bring everything over in one step: your spaces with their names, colours and icons, pinned tabs, folders, favourites and split views, plus history, saved passwords and sign-ins.",
      }),
      el("p", { text: "Arc stays as it is. Nothing is changed or deleted there." }),
      this.arcButtons(["Not now", () => this.closeArcSheet()], ["Import from Arc…", () => this.startArcImport(), true])
    );
  },

  /* From the menu or the offer: read what Arc has, then let the user choose (3), after telling them about
   * an earlier import (7) or a sidebar file that could not be read (8). */
  async startArcImport() {
    const el = this.el.bind(this);
    // One import at a time: a second one would bring the same tabs again.
    if (this._arcBusy) {
      this.arcSheet.showPopover?.();
      return;
    }
    const arc = this.arcModule();
    let found, plan, state, profiles;
    try {
      found = await arc.findArc();
      this._arc = found;
      if (!found) {
        this.openArcSheet(
          el("h2", { text: "Arc was not found" }),
          el("p", { text: "Arcla looks for Arc where it installs itself. Arc's data is not on this computer." }),
          this.arcButtons(["Close", () => this.closeArcSheet(), true])
        );
        return;
      }
      plan = { readable: false, spaces: [], favorites: [], left: { other: 0 } };
      if (found.sidebar) {
        try {
          plan = await arc.readSidebar(found.sidebar);
        } catch (e) {
          console.error("Arcla: could not read Arc's sidebar", e);
        }
      }
      state = await arc.loadState();
      profiles = found.userData ? await arc.arcProfiles(found.userData) : [];
    } catch (e) {
      console.error("Arcla: could not read Arc's data", e);
      this.openArcSheet(
        el("h2", { text: "Arc's data could not be read" }),
        el("p", { text: String(e.message || e) }),
        this.arcButtons(["Close", () => this.closeArcSheet(), true])
      );
      return;
    }
    const ctx = { arc, found, plan, state, profiles };
    const choose = () => this.showArcChooser(ctx);
    const date = state?.date ? new Date(state.date).toLocaleDateString(undefined, { day: "numeric", month: "long" }) : "";
    if (!plan.readable && profiles.length) {
      this.openArcSheet(
        el("h2", { text: "Arc's sidebar could not be read" }),
        el("p", { text: "This Arc saves its spaces in a way Arcla does not know yet. History, passwords and sign-ins can still be imported." }),
        el("p", { text: "Please report it with the version of Arc in Arc › About Arc." }),
        this.arcButtons(["Cancel", () => this.closeArcSheet()], ["Import the rest", choose, true])
      );
    } else if (!plan.readable) {
      this.openArcSheet(
        el("h2", { text: "Nothing to import" }),
        el("p", { text: "Arc's folder is there, but neither its sidebar nor its browser data could be read." }),
        this.arcButtons(["Close", () => this.closeArcSheet(), true])
      );
    } else if (state) {
      this.openArcSheet(
        el("h2", { text: date ? `Arc was imported on ${date}` : "Arc was imported before" }),
        el("p", { text: "Import again to bring over what is new in Arc since then:" }),
        el(
          "ul",
          {},
          el("li", { text: "new spaces, and new pinned tabs, folders, splits and favourites in the spaces you have" }),
          el("li", { text: "new passwords (ones already saved are skipped)" }),
          el("li", { class: "minus", text: "tabs you closed or moved in Arcla stay closed or moved" })
        ),
        el("p", { text: "History is unticked this time: importing it twice would count visits twice." }),
        this.arcButtons(["Cancel", () => this.closeArcSheet()], ["Choose what to import…", choose, true])
      );
    } else {
      choose();
    }
  },

  /* The space's colour among Arcla's eight: the nearest hue, or graphite for a colour that is nearly grey. */
  nearestTheme(rgb) {
    if (!rgb) {
      return "lavender";
    }
    const [r, g, b] = rgb.map(v => v / 255);
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const l = (max + min) / 2;
    const d = max - min;
    const s = d == 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
    if (s < 0.15 || l < 0.08 || l > 0.96) {
      return "graphite";
    }
    let h = max == r ? ((g - b) / d) % 6 : max == g ? (b - r) / d + 2 : (r - g) / d + 4;
    h = (h * 60 + 360) % 360;
    const dist = t => Math.min(Math.abs(t.h - h), 360 - Math.abs(t.h - h));
    return this.THEMES.filter(t => t.id != "graphite").reduce((a, t) => (dist(t) < dist(a) ? t : a)).id;
  },

  /* What of a space is new since the last import. */
  arcNew(items, ids) {
    return items.flatMap(i => {
      if (i.type == "folder") {
        const inner = this.arcNew(i.items, ids);
        return ids.has(i.arcId) ? inner : [{ ...i, items: inner }];
      }
      return ids.has(i.arcId) ? [] : [i];
    });
  },

  /* 3: choose what comes over. */
  showArcChooser(ctx) {
    const el = this.el.bind(this);
    const { arc, plan, state, profiles } = ctx;
    const ids = state?.ids || new Set();
    const again = !!state;
    const checks = [];
    const check = (label, count, on, extra = {}) => {
      const box = el("input", { type: "checkbox" });
      box.checked = on;
      checks.push(box);
      return [box, el("label", { class: "pick" }, box, ...(extra.swatch ? [extra.swatch] : []), el("span", { class: "name", text: label }), el("span", { class: "cnt", text: count }))];
    };
    const spaceRows = [];
    const rows = [];
    // A space imported before and since deleted here stays deleted; one still here gets what is new.
    for (const sp of plan.spaces) {
      const mine = state?.spaces[sp.arcId];
      if (ids.has(sp.arcId) && !this.spaces.some(s => s.id == mine)) {
        continue;
      }
      const n = arc.countItems(this.arcNew(sp.pinned, ids));
      const parts = [`${n.tabs} pinned`];
      if (n.folders) {
        parts.push(`${n.folders} folder${n.folders == 1 ? "" : "s"}`);
      }
      if (n.splits) {
        parts.push(`${n.splits} split${n.splits == 1 ? "" : "s"}`);
      }
      const swatch = el("span", { class: "sw", style: sp.rgb ? `background:rgb(${sp.rgb.join(",")})` : "" });
      const [box, row] = check(`${sp.icon ? sp.icon + " " : ""}${sp.title}`, again && ids.has(sp.arcId) ? `${parts.join(" · ")} new` : parts.join(" · "), true, { swatch });
      spaceRows.push([sp, box]);
      rows.push(row);
    }
    const favs = plan.favorites.filter(f => !ids.has(f.arcId));
    const unpinned = plan.spaces.reduce((sum, sp) => sum + arc.countItems(this.arcNew(sp.unpinned, ids)).tabs, 0);
    const [favBox, favRow] = check("Favourites", String(favs.length), favs.length > 0);
    const [todayBox, todayRow] = check("Today's unpinned tabs", String(unpinned), false);
    const hasData = profiles.length > 0;
    const logins = ChromeUtils.importESModule("moz-src:///browser/components/migration/ChromeMigrationUtils.sys.mjs")
      .ChromeMigrationUtils.supportsLoginsForPlatform;
    const [historyBox, historyRow] = check("History", "", hasData && !again);
    const [passwordsBox, passwordsRow] = check("Saved passwords", "", hasData && logins);
    const [cookiesBox, cookiesRow] = check("Stay signed in to sites (cookies)", "", hasData);
    const go = el("button", { class: "pri", text: "Import" });
    const update = () => {
      go.disabled = !checks.some(c => c.checked && !c.disabled);
    };
    for (const c of checks) {
      c.addEventListener("change", update);
    }
    favBox.disabled = !favs.length;
    todayBox.disabled = !unpinned;
    for (const b of [historyBox, passwordsBox, cookiesBox]) {
      b.disabled = !hasData;
    }
    passwordsBox.disabled ||= !logins;
    go.addEventListener("click", () =>
      this.runArcImport(ctx, {
        spaces: spaceRows.filter(([, b]) => b.checked).map(([sp]) => sp),
        favorites: favBox.checked ? favs : [],
        unpinned: todayBox.checked,
        history: historyBox.checked,
        passwords: passwordsBox.checked && logins,
        cookies: cookiesBox.checked,
      })
    );
    const children = [el("h2", { text: "Import from Arc" })];
    if (plan.readable) {
      children.push(el("div", { class: "sec", text: "Spaces" }), ...rows, favRow, todayRow);
    }
    if (hasData) {
      children.push(el("div", { class: "sec", text: "From Arc's browser data" }), historyRow);
      if (logins) {
        children.push(passwordsRow);
      }
      children.push(cookiesRow);
    }
    children.push(el("div", { class: "btns" }, el("button", { text: "Cancel", onclick: () => this.closeArcSheet() }), go));
    this.openArcSheet(...children);
    update();
  },

  /* 4 and 5: import, a step at a time, then say what came over and what did not. */
  async runArcImport(ctx, choice) {
    const el = this.el.bind(this);
    const { arc, found, state: before } = ctx;
    const state = before || { date: 0, ids: new Set(), spaces: {}, folders: {} };
    const steps = [];
    const step = label => {
      const row = el("div", { class: "st wait" }, el("span", { class: "mark" }), el("span", { class: "txt", text: label }));
      steps.push(row);
      return row;
    };
    const tabsStep = choice.spaces.length || choice.favorites.length ? step("Spaces and tabs") : null;
    const historyStep = choice.history ? step("History") : null;
    const passwordsStep = choice.passwords ? step("Passwords") : null;
    const cookiesStep = choice.cookies ? step("Cookies") : null;
    const bar = el("div", { class: "prog" }, el("i"));
    this._arcStop = false;
    this._arcBusy = true;
    this.openArcSheet(el("h2", { text: "Importing from Arc…" }), bar, ...steps, this.arcButtons(["Stop", () => (this._arcStop = true)]));
    let done = 0;
    const finish = (row, ok, label, note) => {
      row.className = "st " + (ok ? "ok" : "warn");
      row.querySelector(".txt").textContent = label;
      if (note) {
        row.after(el("p", { class: "note", text: note }));
      }
      done++;
      bar.firstChild.style.width = Math.round((100 * done) / steps.length) + "%";
    };
    const start = row => row && row.classList.add("now");
    const results = [];
    let firstSpace = null;
    try {
      if (tabsStep) {
        start(tabsStep);
        // Site icons, so the tabs, which come over unloaded, do not all show the same globe.
        const urls = [];
        const walk = list => {
          for (const i of list) {
            if (i.type == "tab") {
              urls.push(i.url);
            } else {
              walk(i.type == "split" ? i.tabs : i.items);
            }
          }
        };
        choice.spaces.forEach(sp => walk(sp.pinned.concat(choice.unpinned ? sp.unpinned : [])));
        walk(choice.favorites);
        const iconProfiles = [...new Set([...choice.spaces.map(s => s.profile), ...choice.favorites.map(f => f.profile)])].filter(p => ctx.profiles.includes(p));
        const icons = found.userData ? await arc.readIcons(found.userData, iconProfiles, urls) : {};
        let n;
        try {
          n = await this.buildFromArc(choice, state, icons);
        } finally {
          // Even after a failure part-way: what was made is recorded, so importing again does not double it.
          state.date = Date.now();
          await arc.saveState(state);
        }
        firstSpace = n.firstSpace;
        const parts = [`${n.spaces} space${n.spaces == 1 ? "" : "s"}`, `${n.tabs} tab${n.tabs == 1 ? "" : "s"}`];
        if (n.folders) {
          parts.push(`${n.folders} folder${n.folders == 1 ? "" : "s"}`);
        }
        if (n.splits) {
          parts.push(`${n.splits} split view${n.splits == 1 ? "" : "s"}`);
        }
        if (n.favorites) {
          parts.push(`${n.favorites} favourite${n.favorites == 1 ? "" : "s"}`);
        }
        finish(tabsStep, true, parts.join(", "));
      }
      // Browser data comes from every Arc profile a chosen space uses (all of them when no space was chosen).
      let profiles = ctx.profiles;
      const used = new Set([...choice.spaces.map(s => s.profile), ...choice.favorites.map(f => f.profile)]);
      if (used.size) {
        profiles = profiles.filter(p => used.has(p));
      }
      if ((historyStep || passwordsStep) && !this._arcStop) {
        start(historyStep || passwordsStep);
        const total = { history: 0, passwords: 0 };
        const failed = { history: false, passwords: false };
        for (const p of profiles) {
          if (this._arcStop) {
            break;
          }
          try {
            const r = await arc.importBrowserData(p, { history: !!historyStep, passwords: !!passwordsStep });
            for (const k of ["history", "passwords"]) {
              if (r[k] === null && (k == "history" ? historyStep : passwordsStep)) {
                failed[k] = true;
              }
              total[k] += r[k] || 0;
            }
          } catch (e) {
            console.error("Arcla: Arc profile", p, e);
            failed.history = failed.passwords = true;
          }
        }
        if (historyStep) {
          finish(historyStep, !failed.history, failed.history ? `History: ${total.history} pages, some could not be read` : `${total.history} history pages`);
        }
        if (passwordsStep) {
          start(passwordsStep);
          finish(
            passwordsStep,
            !failed.passwords,
            failed.passwords ? `Passwords: ${total.passwords} imported, some could not be read` : `${total.passwords} password${total.passwords == 1 ? "" : "s"}`,
            failed.passwords && AppConstants.platform == "macosx" ? "macOS asks for the key \"Arc Safe Storage\"; choose Allow to import passwords." : ""
          );
        }
        if (state.date == 0) {
          state.date = Date.now();
        }
        await arc.saveState(state);
      }
      if (cookiesStep && !this._arcStop) {
        start(cookiesStep);
        const total = { added: 0, kept: 0, unreadable: 0, appBound: 0 };
        let busy = false;
        for (const p of profiles) {
          try {
            const r = await arc.importCookies(found.userData, p);
            for (const k in total) {
              total[k] += r[k];
            }
          } catch (e) {
            if (e instanceof arc.ArcBusyError) {
              busy = true;
            } else {
              console.error("Arcla: Arc cookies", p, e);
              total.unreadable++;
            }
          }
        }
        if (busy && !total.added) {
          finish(cookiesStep, false, "Cookies: Arc is still open", "Quit Arc and choose Import from Arc… again to stay signed in. Everything else is done and will not be doubled.");
        } else if (total.appBound && !total.added) {
          finish(cookiesStep, false, "Cookies: Arc locks them to itself", "This Arc encrypts its cookies so that only Arc can read them. Sign in to your sites again in Arcla.");
        } else {
          const bad = total.unreadable + total.appBound;
          finish(
            cookiesStep,
            !bad && !busy,
            `${total.added} cookie${total.added == 1 ? "" : "s"}` + (bad ? `, ${bad} could not be read` : "") + (busy ? " (Arc is open: quit it and import again for the rest)" : "")
          );
        }
      }
      const left = ctx.plan.left.other;
      if (tabsStep && left) {
        results.push(el("p", { class: "note", text: `${left} thing${left == 1 ? "" : "s"} only Arc can open (easels, notes, arc:// pages) stayed in Arc.` }));
      }
      if (this._arcStop) {
        results.push(el("p", { class: "note", text: "Stopped. What was imported is kept; import again for the rest." }));
      }
    } catch (e) {
      console.error("Arcla: import from Arc failed", e);
      results.push(el("p", { class: "note", text: "Something went wrong: " + (e.message || e) }));
    } finally {
      this._arcBusy = false;
    }
    for (const row of steps) {
      if (!row.classList.contains("ok") && !row.classList.contains("warn")) {
        row.className = "st skip";
      }
    }
    const show = () => {
      this.closeArcSheet();
      if (firstSpace) {
        this.switchSpace(firstSpace);
      }
    };
    this.openArcSheet(
      el("h2", { text: steps.some(r => r.classList.contains("ok")) ? "Arc is in Arcla" : "Import from Arc" }),
      ...steps.flatMap(r => [r, ...(r.nextElementSibling?.classList.contains("note") ? [r.nextElementSibling] : [])]),
      ...results,
      this.arcButtons([firstSpace ? "Show my spaces" : "Close", show, true])
    );
    if (!steps.length) {
      this.closeArcSheet();
    }
  },

  /* Build the chosen spaces from Arc's plan. Spaces imported before (and still here) get only what is new.
   * Resolves to the numbers brought over and the first space. */
  async buildFromArc(choice, state, icons = {}) {
    const n = { spaces: 0, tabs: 0, folders: 0, splits: 0, favorites: 0, firstSpace: null };
    const ids = state.ids;
    let opened = 0;
    const breathe = async () => {
      if (++opened % 25 == 0) {
        await new Promise(resolve => setTimeout(resolve, 0));
      }
    };
    const open = async (item, spaceId) => {
      // The address comes from Arc's file, not from Arcla: it loads as one from nowhere in particular would,
      // not with the browser's own (system) rights.
      const tab = gBrowser.addTab(item.url, {
        triggeringPrincipal: Services.scriptSecurityManager.createNullPrincipal({}),
        createLazyBrowser: true,
        lazyTabTitle: item.title,
        skipAnimation: true,
        inBackground: true,
        // With the logins of the space it goes to, not of the one being looked at.
        userContextId: this.containerOf(spaceId),
      });
      this.setSpace(tab, spaceId);
      let icon = icons[item.url];
      if (!icon) {
        try {
          icon = icons[new URL(item.url).origin];
        } catch (e) {}
      }
      if (icon) {
        gBrowser.setIcon(tab, icon);
      }
      ids.add(item.arcId);
      n.tabs++;
      await breathe();
      return tab;
    };
    // A row (tab or split) of the given items, outside any folder; pinned or not.
    const place = async (items, spaceId, pinned, folderName) => {
      const rows = [];
      const later = []; // folders inside this folder: their own folder, right after
      for (const item of items) {
        if (this._arcStop) {
          break;
        }
        if (item.type == "tab") {
          if (ids.has(item.arcId)) {
            continue;
          }
          const tab = await open(item, spaceId);
          if (pinned && !folderName) {
            this.markPinned(tab, true);
          }
          rows.push(tab);
        } else if (item.type == "split") {
          if (ids.has(item.arcId) || item.tabs.some(t => ids.has(t.arcId))) {
            continue;
          }
          const tabs = [];
          for (const t of item.tabs) {
            tabs.push(await open(t, spaceId));
          }
          ids.add(item.arcId);
          for (const t of tabs) {
            if (pinned && !folderName) {
              this.markPinned(t, true);
            }
          }
          gBrowser.addTabSplitView(tabs, { insertBefore: tabs[0] });
          n.splits++;
          rows.push(tabs[0]);
        } else if (folderName) {
          later.push(item);
        } else {
          await folder(item, spaceId, item.title);
        }
      }
      for (const sub of later) {
        await folder(sub, spaceId, `${folderName} › ${sub.title}`.slice(0, 200));
      }
      return rows;
    };
    const folder = async (item, spaceId, label) => {
      // One imported before: what is new in it goes into it, if it is still here.
      if (ids.has(item.arcId)) {
        const group = gBrowser.tabGroups.find(g => g.id == state.folders[item.arcId]);
        const rows = await place(item.items, spaceId, true, label);
        if (group && rows.length) {
          group.addTabs(this.rowsOf(rows));
        } else {
          for (const r of rows) {
            this.markPinned(this.rowOf(r), true);
          }
        }
        return;
      }
      ids.add(item.arcId);
      // A folder with no tabs of its own (only folders inside, or nothing) is held in its place by a hidden
      // blank tab, made first so the folder comes before the ones inside it.
      const holder = item.items.some(i => i.type != "folder") ? null : this.makeHolder(spaceId);
      const rows = await place(item.items, spaceId, true, label);
      const tabs = rows.length ? rows : [holder || this.makeHolder(spaceId)];
      if (holder && rows.length) {
        gBrowser.removeTab(holder, { animate: false });
      }
      this._ordering = true;
      let group;
      try {
        group = gBrowser.addTabGroup(this.rowsOf(tabs), { label, color: item.color || "grey", insertBefore: this.rowOf(tabs[0]) });
      } finally {
        this._ordering = false;
      }
      if (group) {
        state.folders[item.arcId] = group.id;
        // As tidy as Arc keeps them: closed until opened (a Spaces file says how each was).
        group.collapsed = item.collapsed ?? true;
        n.folders++;
      }
    };

    for (const sp of choice.spaces) {
      if (this._arcStop) {
        break;
      }
      let space = this.spaces.find(s => s.id == state.spaces[sp.arcId]);
      if (!space) {
        // (A space from a Spaces file comes with its colour, Appearance, logins and settings; see importSpaces.)
        space = this.newSpace(sp.title, sp.color || this.nearestTheme(sp.rgb), sp.container || 0);
        space.icon = sp.icon;
        space.mode = sp.mode || (sp.dark ? "dark" : "auto");
        Object.assign(space, sp.settings);
        this.spaces.push(space);
        state.spaces[sp.arcId] = space.id;
        n.spaces++;
        this.saveState();
        this.render();
      }
      ids.add(sp.arcId);
      n.firstSpace ??= space.id;
      await place(sp.pinned, space.id, true, "");
      if (choice.unpinned) {
        await place(sp.unpinned, space.id, false, "");
      }
    }

    // Favourites are Firefox's pinned tabs, shared by every space with the same logins. One already there is not added again.
    const have = new Set(gBrowser.tabs.filter(t => t.pinned).map(t => t.linkedBrowser.currentURI?.spec));
    for (const fav of choice.favorites) {
      if (this._arcStop) {
        break;
      }
      ids.add(fav.arcId);
      if (have.has(fav.url)) {
        continue;
      }
      have.add(fav.url);
      // With the logins of the space it had them from, when that space was made by this import.
      const logins = state.spaces[fav.loginsOf];
      const tab = await open(fav, logins && this.spaces.some(s => s.id == logins) ? logins : this.activeId);
      n.tabs--;
      gBrowser.pinTab(tab);
      n.favorites++;
    }
    // A new Arcla's own empty starting space is not wanted beside the ones from Arc.
    const starter = this.spaces.find(s => s.id == this._starterSpace);
    const empty = s => this.tabsIn(s.id).every(t => !t.group && (t.hasAttribute(this.TAB_PLACEHOLDER) || t.hasAttribute("arcla-blank")));
    if (n.spaces && starter && empty(starter)) {
      // Its blank tab goes with it rather than to the neighbouring space (see deleteSpace).
      for (const t of this.tabsIn(starter.id)) {
        this.setPlaceholder(t, true);
      }
      this.activeId = n.firstSpace;
      this.deleteSpace(starter.id);
    }
    this._starterSpace = null;
    this.saveState();
    this.render();
    this.applySpace();
    return n;
  },

  /* ---------- Export Spaces and Import Spaces (issue #88; docs/firefox-design.md, "Spaces file") ----------
   * Every space, its pinned rows, folders and splits, and the favorites, written to one JSON file and read
   * back in, here or on another computer. The file's format is in arcla-spaces-file.sys.mjs; what is written
   * is the picture of the window Sync makes (syncProject), and what is read is built by Import from Arc's
   * buildFromArc. The sheets are Import from Arc's (#arcla-arc). Imported spaces are added beside the
   * ones here, never in their place. */

  SPACES_FILE_MODULE: new URL("arcla-spaces-file.sys.mjs", Components.stack.filename.split(" -> ").pop()).href,

  spacesFileModule() {
    return ChromeUtils.importESModule(this.SPACES_FILE_MODULE);
  },

  setUpSpacesFile() {
    const item = (label, id, run) => {
      const mi = document.createXULElement("menuitem");
      mi.id = id;
      mi.setAttribute("label", label);
      mi.addEventListener("command", run);
      return mi;
    };
    this.sidebarMenu.append(
      item("Export Spaces…", "arcla-sidebar-export", () => this.exportSpaces().catch(console.error)),
      item("Import Spaces…", "arcla-sidebar-import", () => this.importSpaces().catch(console.error))
    );
  },

  /* The file to write (`save`) or read, from Firefox's file dialog; null when cancelled. */
  pickSpacesFile(save) {
    return new Promise(resolve => {
      const fp = Cc["@mozilla.org/filepicker;1"].createInstance(Ci.nsIFilePicker);
      fp.init(window.browsingContext, save ? "Export Spaces" : "Import Spaces", save ? Ci.nsIFilePicker.modeSave : Ci.nsIFilePicker.modeOpen);
      fp.appendFilter("Arcla Spaces", "*.json");
      fp.appendFilters(Ci.nsIFilePicker.filterAll);
      if (save) {
        fp.defaultString = this.spacesFileModule().fileName();
        fp.defaultExtension = "json";
      }
      try {
        fp.displayDirectory = Services.dirsvc.get("Docs", Ci.nsIFile);
      } catch (e) {}
      fp.open(r => resolve(r == Ci.nsIFilePicker.returnCancel || !fp.file ? null : fp.file.path));
    });
  },

  /* "3 spaces, 7 pinned tabs, 1 folder, 1 split view, 2 favourites". */
  spacesCounts(n) {
    const one = (k, word, words = word + "s") => `${k} ${k == 1 ? word : words}`;
    const parts = [one(n.spaces, "space"), one(n.tabs, "pinned tab")];
    if (n.folders) {
      parts.push(one(n.folders, "folder"));
    }
    if (n.splits) {
      parts.push(one(n.splits, "split view"));
    }
    parts.push(one(n.favorites, "favourite"));
    return parts.join(", ");
  },

  /* The sidebar menu's Export Spaces…: choose where, write, say what was written. `path` skips the dialog. */
  async exportSpaces(path) {
    const el = this.el.bind(this);
    path ??= await this.pickSpacesFile(true);
    if (!path) {
      return null;
    }
    const mod = this.spacesFileModule();
    const version = Services.prefs.getStringPref("arcla.version", "");
    const { data, counts } = mod.toFile(this.spaces, this.syncProject({}, { fromSession: true }), version ? `Arcla ${version}` : "Arcla");
    try {
      await IOUtils.writeUTF8(path, JSON.stringify(data, null, 2) + "\n");
    } catch (e) {
      console.error("Arcla: could not export spaces", e);
      this.openArcSheet(
        el("h2", { text: "Spaces could not be saved" }),
        el("p", { text: String(e.message || e) }),
        this.arcButtons(["Close", () => this.closeArcSheet(), true])
      );
      return null;
    }
    this.openArcSheet(
      el("h2", { text: "Spaces exported" }),
      el("div", { class: "st ok" }, el("span", { class: "mark" }), el("span", { class: "txt", text: this.spacesCounts(counts) })),
      el("p", { class: "file", text: PathUtils.filename(path) }),
      el("p", { text: "Addresses and names only: no cookies, passwords or history. Import Spaces… in Arcla's sidebar menu reads it back, here or on another computer." }),
      this.arcButtons(["Close", () => this.closeArcSheet(), true])
    );
    return counts;
  },

  /* The sidebar menu's Import Spaces…: choose a file, show what it holds, and import it only when asked.
   * `path` skips the dialog. A file that cannot be read changes nothing. */
  async importSpaces(path) {
    const el = this.el.bind(this);
    // One import at a time (this one or Import from Arc): both build with buildFromArc.
    if (this._arcBusy) {
      this.arcSheet.showPopover?.();
      return;
    }
    path ??= await this.pickSpacesFile(false);
    if (!path) {
      return;
    }
    const mod = this.spacesFileModule();
    let plan;
    try {
      const { size } = await IOUtils.stat(path);
      if (size > mod.MAX_BYTES) {
        throw new mod.SpacesFileError("This file is too large to be an Arcla Spaces file.");
      }
      plan = mod.parse(await IOUtils.readUTF8(path), { colors: this.THEMES.map(t => t.id), folderColors: this.FOLDER_COLORS });
    } catch (e) {
      if (!(e instanceof mod.SpacesFileError)) {
        console.error("Arcla: could not read a Spaces file", e);
      }
      this.openArcSheet(
        el("h2", { text: "This file cannot be imported" }),
        el("p", { text: e instanceof mod.SpacesFileError ? e.message : "It could not be read: " + (e.message || e) }),
        el("p", { text: "Nothing was changed." }),
        this.arcButtons(["Close", () => this.closeArcSheet(), true])
      );
      return;
    }
    // Names as they will be: one already here gets a number.
    const taken = new Set(this.spaces.filter(s => !this.isEmptyStarter(s)).map(s => s.name.toLowerCase()));
    for (const sp of plan.spaces) {
      sp.title = mod.freeName(sp.title, taken);
    }
    const arc = this.arcModule();
    const rows = plan.spaces.map(sp => {
      const c = arc.countItems(sp.pinned);
      const parts = [`${c.tabs} pinned`];
      if (c.folders) {
        parts.push(`${c.folders} folder${c.folders == 1 ? "" : "s"}`);
      }
      if (c.splits) {
        parts.push(`${c.splits} split${c.splits == 1 ? "" : "s"}`);
      }
      const theme = this.THEMES.find(t => t.id == sp.color);
      return el(
        "div",
        { class: "item" },
        el("span", { class: "sw", style: `background:${this.swatchColor(theme)}` }),
        el("span", { class: "name", text: `${sp.icon ? sp.icon + " " : ""}${sp.title}` }),
        el("span", { class: "cnt", text: parts.join(" · ") })
      );
    });
    const children = [el("h2", { text: "Import Spaces" }), el("p", { class: "file", text: PathUtils.filename(path) })];
    if (plan.spaces.length) {
      children.push(el("div", { class: "sec", text: "Spaces" }), ...rows);
    }
    children.push(el("div", { class: "item" }, el("span", { class: "name", text: "Favourites" }), el("span", { class: "cnt", text: String(plan.favorites.length) })));
    children.push(el("p", { text: "They are added beside your spaces; nothing here is replaced or deleted." }));
    if (plan.spaces.some(sp => sp.logins == "own")) {
      children.push(el("p", { class: "note", text: "Spaces with their own logins start signed out: the file has addresses and names, not cookies or passwords." }));
    }
    if (plan.skipped) {
      children.push(el("p", { class: "note", text: `${plan.skipped} thing${plan.skipped == 1 ? "" : "s"} in this file could not be read and will be left out.` }));
    }
    children.push(this.arcButtons(["Cancel", () => this.closeArcSheet()], ["Import", () => this.runSpacesImport(plan), true]));
    this.openArcSheet(...children);
  },

  /* A new Arcla's starting space, still empty (an import takes its place; see buildFromArc). */
  isEmptyStarter(sp) {
    return sp.id == this._starterSpace && this.tabsIn(sp.id).every(t => !t.group && (t.hasAttribute(this.TAB_PLACEHOLDER) || t.hasAttribute("arcla-blank")));
  },

  async runSpacesImport(plan) {
    const el = this.el.bind(this);
    if (this._arcBusy) {
      return;
    }
    this._arcBusy = true;
    this._arcStop = false;
    this.openArcSheet(el("h2", { text: "Importing Spaces…" }), el("div", { class: "prog" }, el("i")));
    // Logins: own ones are new (and empty); shared ones are those of the space shared with, from this file.
    const made = new Map(); // arcId -> container
    for (const sp of plan.spaces) {
      const container = sp.logins == "own" ? this.makeContainer(sp.title) : sp.logins == "firefox" ? 0 : (made.get(sp.logins) ?? 0);
      made.set(sp.arcId, container);
      sp.container = container;
      sp.settings = {
        own: sp.logins == "own" && container ? container : null,
        theme: this.validTheme(sp.theme),
        archiveAfter: this.ARCHIVE_HOURS.includes(sp.archiveAfter) ? sp.archiveAfter : 12,
        ai: sp.ai == "none" || (typeof sp.ai == "string" && Object.hasOwn(this.AI_PROVIDERS, sp.ai)) ? sp.ai : "",
      };
    }
    const state = { date: 0, ids: new Set(), spaces: {}, folders: {} };
    let n = null;
    let error = null;
    try {
      n = await this.buildFromArc({ spaces: plan.spaces, favorites: plan.favorites, unpinned: false }, state);
    } catch (e) {
      console.error("Arcla: Import Spaces failed", e);
      error = e;
    } finally {
      this._arcBusy = false;
      // Logins made for a space the import did not get to.
      this.dropContainers([...made.values()]);
    }
    const firstSpace = n?.firstSpace || Object.values(state.spaces)[0] || null;
    const show = () => {
      this.closeArcSheet();
      if (firstSpace && this.spaces.some(s => s.id == firstSpace)) {
        this.switchSpace(firstSpace);
      }
    };
    const done = n || { spaces: Object.keys(state.spaces).length, tabs: 0, folders: 0, splits: 0, favorites: 0 };
    this.openArcSheet(
      el("h2", { text: error ? "Import Spaces" : "Spaces imported" }),
      el("div", { class: "st " + (error ? "warn" : "ok") }, el("span", { class: "mark" }), el("span", { class: "txt", text: this.spacesCounts(done) })),
      ...(error ? [el("p", { class: "note", text: "Something went wrong part-way: " + (error.message || error) + ". What was imported is kept." })] : []),
      ...(plan.skipped ? [el("p", { class: "note", text: `${plan.skipped} thing${plan.skipped == 1 ? "" : "s"} in the file could not be read and were left out.` })] : []),
      this.arcButtons([firstSpace ? "Show my spaces" : "Close", show, true])
    );
    return done;
  },

  /* ---------- Sync ----------
   * Arcla's half of syncing (arcla-sync.sys.mjs has the Sync engine): what this window shows, as
   * records, and records from another computer put into this window. Only the window opened first is
   * synced (ArclaSync.ownerWindow). Records here are plain objects: {id, kind, ...} as in validRecord. */

  TAB_SYNC: "arcla-sync-id",
  SYNC_ID: /^[A-Za-z0-9_-]{1,64}$/,
  FOLDER_COLORS: ["blue", "purple", "cyan", "orange", "yellow", "pink", "green", "red", "grey"],

  setUpSync() {
    try {
      // Next to this file: chrome://browser/content/arcla/ in a build, the repository in a preview.
      const here = Components.stack.filename.split(" -> ").pop().replace(/[^/]*$/, "");
      this.syncModule = here + "arcla-sync.sys.mjs";
      ({ ArclaSync: this.sync } = ChromeUtils.importESModule(this.syncModule));
    } catch (e) {
      console.error("Arcla: spaces cannot be synced", e);
      return;
    }
    const note = () => this.sync.noteChange();
    const container = gBrowser.tabContainer;
    for (const type of [
      "TabPinned",
      "TabUnpinned",
      "TabMove",
      "TabGrouped",
      "TabUngrouped",
      "TabGroupCreate",
      "TabGroupRemoved",
      "TabGroupUpdate",
      "TabGroupCollapse",
      "TabGroupExpand",
      "TabClose",
      "SplitViewCreated",
      "SplitViewRemoved",
    ]) {
      container.addEventListener(type, note);
    }
    gBrowser.addTabsProgressListener({
      onLocationChange: (browser, webProgress) => {
        const tab = webProgress.isTopLevel && gBrowser.getTabForBrowser(browser);
        if (tab && (tab.pinned || this.isRowPinned(tab))) {
          note();
        }
      },
    });
    this.sync.attach(window);
  },

  newSyncId() {
    const bytes = crypto.getRandomValues(new Uint8Array(9));
    return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_");
  },

  /* A tab's id in Sync, kept in its session. A duplicated tab comes with the same one: it gets its own. */
  syncIdOf(tab, used) {
    let id = tab._arclaSyncId;
    if (!id) {
      try {
        id = SessionStore.getCustomTabValue(tab, this.TAB_SYNC);
      } catch (e) {}
    }
    if (!id || !this.SYNC_ID.test(id) || used?.has(id)) {
      id = this.newSyncId();
    }
    if (id != tab._arclaSyncId) {
      tab._arclaSyncId = id;
      try {
        SessionStore.setCustomTabValue(tab, this.TAB_SYNC, id);
      } catch (e) {}
    }
    used?.add(id);
    return id;
  },

  syncTab(id) {
    const known = gBrowser.tabs.find(t => t._arclaSyncId == id && !t.closing);
    if (known) {
      return known;
    }
    // A tab that is not synced now (below the line, say) still has its id in its session.
    for (const tab of gBrowser.tabs) {
      if (!tab._arclaSyncId && !tab.closing) {
        try {
          if (SessionStore.getCustomTabValue(tab, this.TAB_SYNC) == id) {
            tab._arclaSyncId = id;
            return tab;
          }
        } catch (e) {}
      }
    }
    return null;
  },

  /* Not loaded in this session: a tab restored but never shown, or one made by Sync. */
  syncIsAsleep(tab) {
    return !tab.linkedPanel || tab.hasAttribute("pending");
  },

  /* id -> record of everything this window has that is synced. `snapshot` is what was last synced.
   * `fromSession` (Export Spaces): a tab not loaded since a restart, which says about:blank, is taken at the
   * address its session has for it. */
  syncProject(snapshot = {}, { fromSession = false } = {}) {
    const out = new Map();
    const used = new Set();
    const before = id => {
      try {
        return snapshot[id] ? JSON.parse(snapshot[id]) : null;
      } catch (e) {
        return null;
      }
    };
    this.spaces.forEach((sp, i) => {
      if (this.SYNC_ID.test(sp.id)) {
        out.set(sp.id, { kind: "space", name: sp.name, icon: sp.icon, color: sp.color, mode: sp.mode, theme: sp.theme || null, order: i });
      }
    });
    // Only web pages are synced. A tab now on another kind of page keeps the address it was synced
    // with. A page's title changes all the time (counts of new mail): it is taken again only with a
    // new address.
    const page = (tab, id) => {
      let url = "";
      try {
        url = tab.linkedBrowser.currentURI.spec;
      } catch (e) {}
      const old = before(id);
      if (fromSession && !/^https?:/i.test(url)) {
        try {
          const state = JSON.parse(SessionStore.getTabState(tab));
          url = state.entries?.[state.index - 1]?.url || url;
        } catch (e) {}
      }
      if (!/^https?:/i.test(url) || url.length > 8192) {
        return old?.url ? { url: old.url, title: old.title } : null;
      }
      return { url, title: old?.url == url ? old.title : (tab.label || "").slice(0, 1000) };
    };
    let fav = 0;
    for (const tab of gBrowser.tabs) {
      if (tab.pinned && !tab.closing) {
        const id = this.syncIdOf(tab, used);
        const p = page(tab, id);
        if (p) {
          out.set(id, { kind: "fav", space: this.syncLoginsSpace(tab, before(id)?.space), url: p.url, title: p.title, order: fav++ });
        }
      }
    }
    const counts = new Map();
    const next = space => {
      const n = counts.get(space) || 0;
      counts.set(space, n + 1);
      return n;
    };
    const addRow = (row, space, folder, order) => {
      const tabs = this.tabsOf(row).filter(
        t =>
          !t.closing &&
          !this.isHolder(t) &&
          // (A Peek over a tab in a folder is in the folder too, as Firefox files it, but is no row of it.)
          !this.isPeek(t) &&
          !t.hasAttribute(this.TAB_PLACEHOLDER) &&
          !t.hasAttribute(this.TAB_GH) &&
          !t.hasAttribute("arcla-gh-signin")
      );
      const ids = tabs.map(t => this.syncIdOf(t, used));
      tabs.forEach((tab, i) => {
        const p = page(tab, ids[i]);
        if (p) {
          const split = tabs.length == 2 ? ids[1 - i] : null;
          out.set(ids[i], { kind: "pin", space, folder, url: p.url, title: p.title, order, split, half: split ? i : 0 });
        }
      });
    };
    for (const e of document.getElementById("tabbrowser-arrowscrollbox").children) {
      if (e.localName == "tab-group") {
        const space = e.tabs.map(t => this.spaceOf(t)).find(Boolean);
        if (e.hasAttribute("arcla-github") || !space || !this.SYNC_ID.test(e.id)) {
          continue;
        }
        out.set(e.id, { kind: "folder", space, name: e.label || "", color: e.color || "grey", collapsed: !!e.collapsed, order: next(space) });
        let n = 0;
        for (const row of this.rowsOf(e.tabs)) {
          if (!this.isHolder(this.tabsOf(row)[0])) {
            addRow(row, space, e.id, n++);
          }
        }
      } else if (this.isRow(e) && !this.tabsOf(e)[0]?.pinned && this.isRowPinned(e)) {
        const space = this.spaceOf(this.tabsOf(e)[0]);
        if (space) {
          addRow(e, space, null, next(space));
        }
      }
    }
    return out;
  },

  /* First sync on a computer with its own spaces: the local item that is the same as an incoming one
   * (a space or folder of the same name, a pinned tab or favorite of the same address), if any.
   * `synced(id)` says whether a local id is already one Sync knows. */
  syncFindDupe(c, synced) {
    const now = this.sync.project();
    if (!now || now.has(c.id)) {
      return null;
    }
    const same = (a, b) => String(a ?? "").trim().toLowerCase() == String(b ?? "").trim().toLowerCase();
    // A favorite: one at the same address with the logins of the same space, if there is one.
    if (c.kind == "fav" && c.space) {
      for (const [id, item] of now) {
        if (!synced(id) && item.kind == "fav" && item.url == c.url && item.space == c.space) {
          return id;
        }
      }
    }
    for (const [id, item] of now) {
      if (synced(id) || item.kind != c.kind) {
        continue;
      }
      if (
        (c.kind == "space" && same(item.name, c.name)) ||
        (c.kind == "folder" && item.space == c.space && same(item.name, c.name)) ||
        (c.kind == "pin" && item.space == c.space && item.url == c.url) ||
        (c.kind == "fav" && item.url == c.url)
      ) {
        return id;
      }
    }
    return null;
  },

  /* A local item takes the id of the same item from another computer. */
  syncRenameId(from, to, kind, owner) {
    if (!this.SYNC_ID.test(to)) {
      return;
    }
    if (kind == "space") {
      for (const tab of gBrowser.tabs) {
        if (this.spaceOf(tab) == from) {
          this.setSpace(tab, to);
        }
      }
      if (this.lastTab.has(from)) {
        this.lastTab.set(to, this.lastTab.get(from));
        this.lastTab.delete(from);
      }
      const sp = this.spaces.find(s => s.id == from);
      if (sp) {
        sp.id = to;
      }
      if (this.activeId == from) {
        this.activeId = to;
      }
      // The AI panel's page and its open state go with the space (AI panel).
      if (this.aiBrowsers?.has(from)) {
        this.aiBrowsers.set(to, this.aiBrowsers.get(from));
        this.aiBrowsers.delete(from);
      }
      if (this.aiOpen?.delete(from)) {
        this.aiOpen.add(to);
        this.aiSaveOpen();
      }
      if (this._aiPending?.space == from) {
        this._aiPending.space = to;
      }
      if (owner) {
        this.saveState();
      } else {
        // The owner window saves the list; this one has the same list already.
        this._saved = JSON.stringify(this.spaces);
        try {
          SessionStore.setCustomWindowValue(window, this.WINDOW_ACTIVE, this.activeId);
        } catch (e) {}
      }
      this.render();
    } else if (kind == "folder") {
      const group = gBrowser.getTabGroupById(from);
      if (group) {
        group.id = to;
      }
    } else {
      const tab = this.syncTab(from);
      if (tab) {
        tab._arclaSyncId = to;
        SessionStore.setCustomTabValue(tab, this.TAB_SYNC, to);
      }
    }
  },

  /* A tab for a pinned row or favorite from another computer. It loads when it is first shown. */
  syncNewTab(r, space) {
    this._syncing = true;
    let tab;
    try {
      tab = gBrowser.addTab(r.url, {
        createLazyBrowser: true,
        lazyTabTitle: r.title || r.url,
        skipAnimation: true,
        inBackground: true,
        triggeringPrincipal: Services.scriptSecurityManager.createNullPrincipal({}),
        // The logins of the space it is for, not of the one on screen (setUpLogins).
        userContextId: this.containerOf(space),
      });
    } finally {
      this._syncing = false;
    }
    this.setSpace(tab, space);
    tab._arclaSyncId = r.id;
    SessionStore.setCustomTabValue(tab, this.TAB_SYNC, r.id);
    return tab;
  },

  /* A space whose logins a tab has: `wanted` if it does, else the space on screen if it does, else
   * the first that does; null when none has them. */
  syncLoginsSpace(tab, wanted) {
    const c = tab.userContextId || 0;
    const has = id => id && this.SYNC_ID.test(id) && this.containerOf(id) == c && this.spaces.some(s => s.id == id);
    if (has(wanted)) {
      return wanted;
    }
    if (has(this.activeId)) {
      return this.activeId;
    }
    const found = this.spaces.find(s => has(s.id))?.id;
    // A favorite waiting with a space's own logins while that space shares another's: that space.
    return found || this.spaces.find(s => c && s.own == c && this.SYNC_ID.test(s.id))?.id || null;
  },

  /* A favorite with a space's own logins, kept while that space shares another's (Logins). */
  syncWaiting(tab) {
    const c = tab.userContextId || 0;
    return !!c && !this.spaces.some(s => (s.container || 0) == c) && this.spaces.some(s => s.own == c);
  },

  /* Another computer's address for a tab. A tab whose page is loaded here keeps it. */
  syncSetAddress(tab, r) {
    if (!this.syncIsAsleep(tab) || tab.linkedBrowser.currentURI?.spec == r.url) {
      return;
    }
    const { E10SUtils } = ChromeUtils.importESModule("resource://gre/modules/E10SUtils.sys.mjs");
    let state = {};
    try {
      state = JSON.parse(SessionStore.getTabState(tab));
    } catch (e) {}
    state.entries = [
      {
        url: r.url,
        title: r.title || r.url,
        triggeringPrincipal_base64: E10SUtils.serializePrincipal(Services.scriptSecurityManager.createNullPrincipal({})),
      },
    ];
    state.index = 1;
    SessionStore.setTabState(tab, state);
    // A tab that has never loaded answers its address from a copy made the first time it was asked
    // (Tabbrowser's lazy browser): forget it, so the new address is read.
    if (tab.linkedBrowser && "_cachedCurrentURI" in tab.linkedBrowser) {
      tab.linkedBrowser._cachedCurrentURI = null;
    }
  },

  /* Take a tab out of its split, if it is in one. */
  syncUnsplit(tab) {
    if (tab.splitview) {
      this._ordering = true;
      try {
        tab.splitview.unsplitTabs();
      } finally {
        this._ordering = false;
      }
    }
  },

  /* Put records from another computer into this window. Returns the ids to try again later (what they
   * are in is not here yet). Nothing that is loaded here is closed: a pinned tab or favorite deleted
   * elsewhere moves below the line instead. */
  syncApply(records) {
    const failed = [];
    const pre = this.sync.project() || new Map();
    const order = new Map(records.filter(r => !r.deleted).map(r => [r.id, r]));
    const keyOf = id => order.get(id)?.order ?? pre.get(id)?.order ?? 100000;
    // At the same place, what came from the other computer goes first.
    const byKey = (idA, idB) => keyOf(idA) - keyOf(idB) || order.has(idB) - order.has(idA);
    const halfOf = id => order.get(id)?.half ?? pre.get(id)?.half ?? 0;
    const known = id => this.spaces.some(s => s.id == id);
    const byKind = kind => records.filter(r => r.kind == kind);
    const spacesBefore = JSON.stringify(this.spaces);
    // Tabs given another space here: with other logins there, they open again with those (Logins).
    const moved = new Set();
    // Favorites to open again with other logins, after everything else here (reopen orders tabs itself).
    const relogin = [];

    // Spaces.
    for (const r of byKind("space")) {
      let sp = this.spaces.find(s => s.id == r.id);
      if (!sp) {
        // With Firefox's own logins, as a space made before logins per space (Logins).
        sp = { id: r.id, container: 0, own: null, ai: "" };
        this.spaces.push(sp);
      }
      sp.name = r.name.slice(0, 40) || "Space";
      sp.icon = r.icon.slice(0, 8);
      sp.color = this.THEMES.some(t => t.id == r.color) ? r.color : "lavender";
      sp.mode = ["auto", "light", "dark"].includes(r.mode) ? r.mode : "auto";
      sp.theme = this.validTheme(r.theme);
    }
    for (const r of records) {
      const i = this.spaces.findIndex(s => s.id == r.id);
      if (!r.deleted || i < 0) {
        continue;
      }
      if (this.spaces.length < 2) {
        // The last space here stays; tried again once there is another one.
        failed.push(r.id);
        continue;
      }
      // What is left of it here joins the space next to it, as when a space is deleted here.
      const heir = this.spaces[i == 0 ? 1 : i - 1];
      for (const tab of this.tabsIn(r.id)) {
        if (tab.hasAttribute(this.TAB_PLACEHOLDER) && !this.isHolder(tab) && !tab.selected) {
          gBrowser.removeTab(tab, { animate: false });
        } else {
          this.setSpace(tab, heir.id);
          moved.add(tab);
        }
      }
      this.spaces.splice(i, 1);
      this.lastTab.delete(r.id);
      if (this.activeId == r.id) {
        this.activeId = heir.id;
      }
    }
    const spaceIndex = new Map(this.spaces.map((s, i) => [s.id, i]));
    this.spaces.sort((a, b) => byKey(a.id, b.id) || spaceIndex.get(a.id) - spaceIndex.get(b.id));
    if (JSON.stringify(this.spaces) != spacesBefore) {
      this.saveState();
      this.render();
    }

    this._ordering = true;
    try {
      // Splits that are not wanted any more come apart first.
      for (const r of records) {
        const tab = this.syncTab(r.id);
        if (tab?.splitview && (r.deleted || r.kind != "pin" || !r.split || !tab.splitview.tabs.some(t => t._arclaSyncId == r.split))) {
          this.syncUnsplit(tab);
        }
      }

      // Favorites, each with the logins of the space it names (Logins: a favorite belongs to a set of
      // logins). One that has other logins here opens again with those, in place.
      for (const r of byKind("fav")) {
        const space = known(r.space) ? r.space : this.activeId;
        let tab = this.syncTab(r.id);
        if (tab) {
          this.syncUnsplit(tab);
          if (tab.group) {
            gBrowser.ungroupTab(tab);
          }
          // (Not one waiting with a space's own logins while that space shares another's.)
          if (known(r.space) && (tab.userContextId || 0) != this.containerOf(space) && !this.syncWaiting(tab)) {
            relogin.push([tab, this.containerOf(space)]);
          }
          this.syncSetAddress(tab, r);
        } else {
          tab = this.syncNewTab(r, space);
        }
        if (!tab.pinned) {
          gBrowser.pinTab(tab);
        }
      }

      // Folders.
      for (const r of byKind("folder")) {
        if (!known(r.space)) {
          failed.push(r.id);
          continue;
        }
        let group = gBrowser.getTabGroupById(r.id);
        if (group?.hasAttribute("arcla-github")) {
          continue;
        }
        const color = this.FOLDER_COLORS.includes(r.color) ? r.color : "grey";
        if (!group) {
          const holder = this.makeHolder(r.space);
          group = gBrowser.addTabGroup([holder], { id: r.id, label: r.name, color, insertBefore: holder });
        } else {
          group.label = r.name;
          group.color = color;
          for (const tab of group.tabs) {
            if (this.spaceOf(tab) != r.space) {
              this.setSpace(tab, r.space);
              moved.add(tab);
            }
          }
        }
        group.collapsed = r.collapsed;
      }

      // Pinned rows.
      for (const r of byKind("pin")) {
        const group = r.folder && gBrowser.getTabGroupById(r.folder);
        if (!known(r.space) || (r.folder && (!group || group.hasAttribute("arcla-github")))) {
          failed.push(r.id);
          continue;
        }
        let tab = this.syncTab(r.id);
        if (tab) {
          if (tab.pinned) {
            gBrowser.unpinTab(tab);
          }
          this.syncSetAddress(tab, r);
        } else {
          tab = this.syncNewTab(r, r.space);
        }
        for (const t of this.tabsOf(this.rowOf(tab))) {
          if (this.spaceOf(t) != r.space) {
            this.setSpace(t, r.space);
            moved.add(t);
          }
        }
        if (group && tab.group != group) {
          this.syncUnsplit(tab);
          gBrowser.moveTabToExistingGroup(tab, group);
        } else if (!group && tab.group) {
          this.ungroup(this.rowOf(tab));
        }
        this.markPinned(this.rowOf(tab), true);
      }

      // Deleted elsewhere.
      for (const r of records) {
        if (!r.deleted) {
          continue;
        }
        const group = gBrowser.getTabGroupById(r.id);
        if (group && !group.hasAttribute("arcla-github")) {
          // Its rows are records of their own; what is still in it here leaves it.
          group._arclaEnding = true;
          for (const tab of group.tabs.filter(t => !this.isHolder(t))) {
            if (this.syncIsAsleep(tab) && tab._arclaSyncId) {
              gBrowser.removeTab(tab, { animate: false });
            } else {
              this.markPinned(this.rowOf(tab), false);
            }
          }
          group.ungroupTabs();
          continue;
        }
        const tab = this.syncTab(r.id);
        if (!tab) {
          continue;
        }
        if (this.syncIsAsleep(tab) && !tab.selected) {
          gBrowser.removeTab(tab, { animate: false });
        } else if (tab.pinned) {
          // It joins the space on screen, or, with other logins, a space that has them.
          this.setSpace(tab, this.syncLoginsSpace(tab) || this.activeId);
          this.setFavorite([tab], false);
        } else {
          this.syncUnsplit(tab);
          if (tab.group) {
            gBrowser.ungroupTab(tab);
          }
          this.markPinned(tab, false);
        }
      }

      // Order: favorites, then the rows and folders of each space, then the rows in each folder. Items
      // not in this batch keep their place in the order they had.
      const rowId = row => {
        const tab = this.tabsOf(row).find(t => t._arclaSyncId) || this.tabsOf(row)[0];
        return tab?._arclaSyncId;
      };
      const arrange = (items, id) => {
        const index = new Map(items.map((e, i) => [e, i]));
        const sorted = [...items].sort((a, b) => byKey(id(a), id(b)) || index.get(a) - index.get(b));
        if (sorted.every((e, i) => e == items[i])) {
          return;
        }
        for (let i = sorted.length - 2; i >= 0; i--) {
          gBrowser.moveTabBefore(sorted[i], sorted[i + 1]);
        }
      };
      arrange(
        gBrowser.tabs.filter(t => t.pinned && !t.closing),
        t => t._arclaSyncId
      );
      const list = document.getElementById("tabbrowser-arrowscrollbox");
      for (const sp of this.spaces) {
        const top = [...list.children].filter(e =>
          e.localName == "tab-group"
            ? !e.hasAttribute("arcla-github") && e.tabs.some(t => this.spaceOf(t) == sp.id)
            : this.isRow(e) && !this.tabsOf(e)[0]?.pinned && this.spaceOf(this.tabsOf(e)[0]) == sp.id && this.isRowPinned(e)
        );
        arrange(top, e => (e.localName == "tab-group" ? e.id : rowId(e)));
      }
      for (const group of gBrowser.tabGroups || []) {
        if (!group.hasAttribute("arcla-github")) {
          arrange(
            this.rowsOf(group.tabs).filter(row => !this.isHolder(this.tabsOf(row)[0])),
            rowId
          );
        }
      }

      // Splits: two pinned rows that are side by side elsewhere.
      for (const r of byKind("pin")) {
        const tab = this.syncTab(r.id);
        const other = r.split && this.syncTab(r.split);
        if (!tab || !other || tab.pinned || other.pinned || tab.splitview || other.splitview || tab.group != other.group) {
          continue;
        }
        const [left, right] = halfOf(r.id) == 0 ? [tab, other] : [other, tab];
        gBrowser.addTabSplitView([left, right], { insertBefore: left });
      }
    } finally {
      this._ordering = false;
    }
    const logins = t => this.containerOf(this.spaceOf(t));
    const rows = [...moved].filter(
      t => !t.closing && !t.pinned && !this.isHolder(t) && !t.hasAttribute(this.TAB_PLACEHOLDER) && (t.userContextId || 0) != logins(t)
    );
    this.reopen([...relogin.filter(([t]) => !t.closing), ...rows.map(t => [t, logins(t)])]);
    this.render();
    this.applySpace();
    return failed;
  },

  /* Where Sync is, for the sidebar's menu: [state, command] (docs/firefox/22-sync.png, 2). */
  syncState() {
    const { UIState } = ChromeUtils.importESModule("resource://services-sync/UIState.sys.mjs");
    const state = UIState.get();
    if (state.status == UIState.STATUS_NOT_CONFIGURED) {
      return ["Spaces are not synced", "Turn On Sync…", "prefs"];
    }
    if (state.status != UIState.STATUS_SIGNED_IN) {
      return ["Sync needs you to sign in again", "Sync Settings…", "prefs"];
    }
    if (!Services.prefs.getBoolPref("services.sync.engine.arcla", true)) {
      return ["Spaces are not synced", "Sync Settings…", "prefs"];
    }
    if (state.syncing) {
      return ["Syncing…", "Sync Now", "sync"];
    }
    if (!state.lastSync) {
      return ["Not synced yet", "Sync Now", "sync"];
    }
    const seconds = Math.round((state.lastSync - Date.now()) / 1000);
    const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
    const when =
      seconds > -60
        ? "just now"
        : seconds > -3600
          ? rtf.format(Math.round(seconds / 60), "minute")
          : seconds > -86400
            ? rtf.format(Math.round(seconds / 3600), "hour")
            : rtf.format(Math.round(seconds / 86400), "day");
    return ["Synced " + when, "Sync Now", "sync"];
  },

  updateSyncItems() {
    const [state, label, command] = this.syncState();
    document.getElementById("arcla-sidebar-sync-state").setAttribute("label", state);
    const item = document.getElementById("arcla-sidebar-sync");
    item.setAttribute("label", label);
    item.dataset.command = command;
  },

  syncCommand() {
    const command = document.getElementById("arcla-sidebar-sync").dataset.command;
    if (command == "sync") {
      gSync.doSync();
    } else {
      gSync.openPrefs("arcla");
    }
  },

  /* ---------- GitHub folders ----------
   * A folder above the divider that fills itself from github.com with the login already in the
   * browser: no token. The way of asking github.com follows Zen Browser's live folders
   * (src/zen/live-folders/ZenLiveFolder.sys.mjs and providers/GithubLiveFolder.sys.mjs, MPL-2.0 like
   * Firefox): the request is made as the site itself, so its cookies go with it; /pulls answers JSON
   * to "Accept: application/json", the older HTML list otherwise; 404 means not signed in; any other
   * failure leaves the folder as it was.
   *
   * Each row is a tab that loads only when clicked. A folder's options, the repositories seen and what
   * was last seen of each row are kept in arcla.github.folders, by the tab group's id (which the
   * session keeps); a row's tab carries its pull request's id in the session (TAB_GH). */

  PREF_GH_BASE: "arcla.github.base",
  PREF_GH_FOLDERS: "arcla.github.folders",
  TAB_GH: "arcla-gh",
  TAB_GH_WAS: "arcla-gh-was",
  GH_INTERVALS: [5, 15, 30, 60],

  get ghBase() {
    let base = Services.prefs.getStringPref(this.PREF_GH_BASE, "https://github.com");
    try {
      const u = new URL(base);
      base = u.protocol == "https:" || u.protocol == "http:" ? u.origin : "https://github.com";
    } catch (e) {
      base = "https://github.com";
    }
    return base;
  },

  setUpGitHub() {
    this.ghState = {};
    // A private window's folders live and go with it: nothing of them is written to the profile.
    this.ghPrivate = PrivateBrowsingUtils.isWindowPrivate(window);
    try {
      const saved = this.ghPrivate ? {} : JSON.parse(Services.prefs.getStringPref(this.PREF_GH_FOLDERS, "{}"));
      if (saved && typeof saved == "object" && !Array.isArray(saved)) {
        this.ghState = saved;
      }
    } catch (e) {
      console.error("Arcla: saved GitHub folders were unreadable", e);
    }
    this.buildGitHubMenu();
    const container = gBrowser.tabContainer;
    const adopt = () => {
      for (const tab of gBrowser.tabs) {
        this.adoptGitHubTab(tab);
      }
      this.markGitHubFolders();
    };
    adopt();
    window.addEventListener("SSWindowRestored", adopt);
    container.addEventListener("SSTabRestoring", e => {
      this.adoptGitHubTab(e.target);
      this.markGitHubFolders();
    });
    container.addEventListener("TabSelect", e => {
      const tab = e.target;
      const prev = e.detail?.previousTab;
      if (tab.hasAttribute("arcla-gh-signin")) {
        // Once Firefox is done bringing the row up. Not when the tab on screen was closed and Firefox
        // chose this row to show instead: nobody asked to sign in (a click on it still does, below).
        // Firefox brings the next tab up before it marks the old one as closing, so look only then.
        Promise.resolve().then(() => {
          if (tab.selected && !(prev && (prev.closing || !prev.isConnected))) {
            this.openGitHubSignIn(tab);
          }
        });
        return;
      }
      if (tab.hasAttribute(this.TAB_GH)) {
        this.ghSeen(tab);
      }
      // A merged or closed pull request stayed while it was on screen.
      if (prev?.hasAttribute("arcla-gh-gone") && prev.isConnected && !prev.closing) {
        this.ghRemove(prev);
      }
      // Leaving a pull request's row asks again: you may have merged, closed or changed it on its
      // page, which does not move the page (as Arc does). Not more than once every 10 seconds.
      // After a failed try the longer waits of ghRefreshIfDue hold.
      const left = prev?.isConnected && !prev.closing && prev.hasAttribute(this.TAB_GH) ? prev.group : null;
      const leftState = left?.hasAttribute("arcla-github") && this.ghState[left.id];
      if (leftState && !leftState.failures && Date.now() - (leftState.lastAttempt || 0) > 10 * 1000) {
        this.ghRefresh(left);
      }
    });
    // The sign-in row is on screen already (see above), so a click on it selects nothing.
    container.addEventListener("click", e => {
      const row = e.button == 0 && e.target.closest?.(".tabbrowser-tab[arcla-gh-signin]");
      if (row && row.selected) {
        this.openGitHubSignIn(row);
      }
    });
    container.addEventListener("TabGroupExpand", e => {
      if (e.target.hasAttribute("arcla-github")) {
        this.ghRefreshIfDue(e.target);
      }
    });
    // Nothing goes into a GitHub folder but its own rows: a tab Firefox's drag put there comes out
    // right after it (outside, under the folder).
    container.addEventListener("TabGrouped", e => {
      const group = e.target;
      const tab = e.detail;
      const foreign = () => !tab.hasAttribute(this.TAB_GH) && !tab.hasAttribute("arcla-gh-signin") && !this.isHolder(tab);
      if (group.hasAttribute("arcla-github") && foreign()) {
        setTimeout(() => {
          if (tab.group == group && !tab.closing && foreign()) {
            this._ordering = true;
            try {
              this.ungroup(this.rowOf(tab));
            } finally {
              this._ordering = false;
            }
            this.setPinned(tab, true);
            this.scheduleApply();
          }
        }, 0);
      }
    });
    // A row taken out of its folder is an ordinary tab from then on.
    container.addEventListener("TabUngrouped", e => {
      const tab = e.detail;
      if (e.target.hasAttribute("arcla-github") && tab.hasAttribute(this.TAB_GH) && !tab.closing && !this._ghRemoving) {
        const id = tab.getAttribute(this.TAB_GH);
        tab.removeAttribute(this.TAB_GH);
        tab.removeAttribute("arcla-gh-new");
        tab.removeAttribute("arcla-gh-gone");
        SessionStore.setCustomTabValue(tab, this.TAB_GH, "");
        SessionStore.setCustomTabValue(tab, this.TAB_GH_WAS, id);
        tab.setAttribute(this.TAB_GH_WAS, id);
        this.updateLetter(tab);
        this.ghCount(e.target);
      }
    });
    // A row keeps its pull request's title once its page is loaded (the page's own title repeats
    // the repository, the number and "GitHub").
    container.addEventListener("TabAttrModified", e => {
      const tab = e.target;
      if (e.detail.changed.includes("label") && tab.hasAttribute(this.TAB_GH)) {
        this.ghKeepTitle(tab);
      }
    });
    // A row closed by hand stays away until its pull request changes again.
    container.addEventListener("TabClose", e => {
      const tab = e.target;
      const group = tab.group;
      if (!group?.hasAttribute("arcla-github") || !tab.hasAttribute(this.TAB_GH) || this._ghRemoving || group._arclaEnding) {
        return;
      }
      const st = this.ghState[group.id];
      const id = tab.getAttribute(this.TAB_GH);
      if (st) {
        st.dismissed ||= {};
        st.dismissed[id] = st.items?.find(i => i.id == id)?.mark ?? "";
        this.ghSave();
      }
      setTimeout(() => this.ghCount(group), 0);
    });
    container.addEventListener("TabGroupRemoved", e => {
      const id = e.target.id;
      // Removed by deleting it (not by its window closing, which keeps it in the session).
      if (this.ghState[id] && e.target._arclaEnding && !window.closed) {
        (this._ghDeleted ||= new Set()).add(id);
        delete this.ghState[id];
        this.ghSave();
      }
    });
    // Signing in on the site fills a signed-out folder.
    gBrowser.addTabsProgressListener({
      onLocationChange: (browser, webProgress, request, uri) => {
        if (!webProgress.isTopLevel) {
          return;
        }
        let origin = "";
        try {
          origin = uri.prePath;
        } catch (e) {}
        if (origin == this.ghBase && this.ghFolders().some(g => this.ghState[g.id]?.signedOut)) {
          clearTimeout(this._ghSignInTimer);
          this._ghSignInTimer = setTimeout(() => {
            for (const g of this.ghFolders()) {
              if (this.ghState[g.id]?.signedOut) {
                this.ghRefresh(g);
              }
            }
          }, 1500);
        }
      },
    });
    // Each folder refreshes on its own interval; a minute's tick is enough to keep to it.
    const tick = () => {
      for (const g of this.ghFolders()) {
        this.ghRefreshIfDue(g);
      }
    };
    this._ghTimer = setInterval(tick, 60 * 1000);
    setTimeout(tick, 3000);
    window.addEventListener("unload", () => clearInterval(this._ghTimer), { once: true });
    this.onFolderRenamed = group => {
      const st = this.ghState[group.id];
      if (st) {
        st.name = group.label;
        this.ghSave();
      }
    };
  },

  /* Every window keeps the folders of its own tab groups in the one preference: this window writes
   * its own and those it deleted, and leaves the others as the preference has them now. */
  ghSave() {
    if (this.ghPrivate) {
      return;
    }
    let saved = {};
    try {
      saved = JSON.parse(Services.prefs.getStringPref(this.PREF_GH_FOLDERS, "{}")) || {};
    } catch (e) {}
    const mine = new Set((gBrowser.tabGroups || []).map(g => g.id));
    for (const id of [...mine, ...(this._ghDeleted || [])]) {
      delete saved[id];
    }
    for (const id of mine) {
      if (this.ghState[id]) {
        saved[id] = this.ghState[id];
      }
    }
    for (const id of Object.keys(saved)) {
      if (!mine.has(id)) {
        this.ghState[id] = saved[id];
      }
    }
    Services.prefs.setStringPref(this.PREF_GH_FOLDERS, JSON.stringify(saved));
  },

  ghFolders() {
    return (gBrowser.tabGroups || []).filter(g => g.isConnected && this.ghState[g.id]);
  },

  /* A tab from the session that is a row of a GitHub folder (or the sign-in row) gets its marks back. */
  adoptGitHubTab(tab) {
    let id = "";
    let was = "";
    let signin = "";
    try {
      id = SessionStore.getCustomTabValue(tab, this.TAB_GH);
      was = SessionStore.getCustomTabValue(tab, this.TAB_GH_WAS);
      signin = SessionStore.getCustomTabValue(tab, "arcla-gh-signin");
    } catch (e) {}
    if (id) {
      tab.setAttribute(this.TAB_GH, id);
      this.updateLetter(tab);
    }
    if (was) {
      tab.setAttribute(this.TAB_GH_WAS, was);
    }
    if (signin == "1") {
      tab.setAttribute("arcla-gh-signin", "true");
      this.updateLetter(tab);
    }
  },

  markGitHubFolders() {
    for (const g of gBrowser.tabGroups || []) {
      const st = this.ghState[g.id];
      g.toggleAttribute("arcla-github", !!st);
      if (st) {
        g.setAttribute("arcla-github", st.kind || "pulls");
        // Its rows' dots come from what was last seen of them.
        for (const tab of g.tabs) {
          const id = tab.getAttribute(this.TAB_GH);
          if (id) {
            tab.toggleAttribute("arcla-gh-new", !!st.items?.find(i => i.id == id)?.changed);
          }
        }
        this.ghCount(g);
      }
    }
  },

  newGitHubFolder(kind = "pulls") {
    const group = this.newEmptyFolder(kind == "issues" ? "Issues" : "Pull requests", { edit: false });
    if (!group) {
      return null;
    }
    this.ghState[group.id] = {
      kind,
      name: group.label,
      options: { assigned: true, review: true, created: true, drafts: true },
      hiddenRepos: [],
      repos: [],
      interval: 30,
      lastRefresh: 0,
      lastAttempt: 0,
      items: [],
      dismissed: {},
    };
    this.ghSave();
    this.markGitHubFolders();
    this.ghRefresh(group);
    return group;
  },

  ghRefreshIfDue(group) {
    const st = this.ghState[group.id];
    if (!st || group._ghBusy) {
      return;
    }
    const due = (st.interval || 30) * 60 * 1000;
    // After a failed try, the next waits 1, 2, 4 … minutes, never longer than the interval.
    const retry = st.failures ? Math.min(due, 60 * 1000 * 2 ** Math.min(st.failures - 1, 10)) : 0;
    if (Date.now() - (st.lastRefresh || 0) >= due && Date.now() - (st.lastAttempt || 0) >= Math.max(55 * 1000, retry - 5000)) {
      this.ghRefresh(group);
    }
  },

  /* Ask github.com as the site itself, so the browser's own login goes with the request. Resolves to
   * { status, text, type }; a request that never got an answer rejects. */
  ghFetch(url, accept, container = 0) {
    const { NetUtil } = ChromeUtils.importESModule("resource://gre/modules/NetUtil.sys.mjs");
    const uri = Services.io.newURI(url);
    const principal = this.ghPrincipal(uri, container);
    const channel = NetUtil.newChannel({
      uri,
      // As Zen found: a document load would take its principal from a page that is not there.
      contentPolicyType: Ci.nsIContentPolicy.TYPE_SAVEAS_DOWNLOAD,
      loadingPrincipal: principal,
      triggeringPrincipal: principal,
      securityFlags: Ci.nsILoadInfo.SEC_ALLOW_CROSS_ORIGIN_SEC_CONTEXT_IS_NULL | Ci.nsILoadInfo.SEC_COOKIES_INCLUDE,
    }).QueryInterface(Ci.nsIHttpChannel);
    channel.setRequestHeader("Accept", accept, false);
    const max = 5 * 1024 * 1024;
    return new Promise((resolve, reject) => {
      const chunks = [];
      let length = 0;
      let status = 0;
      let type = "";
      channel.asyncOpen({
        onStartRequest: req => {
          try {
            status = req.QueryInterface(Ci.nsIHttpChannel).responseStatus;
            type = req.getResponseHeader("content-type");
          } catch (e) {}
        },
        onDataAvailable: (req, stream, offset, count) => {
          length += count;
          if (length > max) {
            req.cancel(Cr.NS_ERROR_FILE_TOO_BIG);
            return;
          }
          chunks.push(new Uint8Array(NetUtil.readInputStream(stream, count)));
        },
        onStopRequest: (req, result) => {
          if (!Components.isSuccessCode(result)) {
            reject(new Error("GitHub request failed: " + result));
            return;
          }
          const bytes = new Uint8Array(length);
          let at = 0;
          for (const c of chunks) {
            bytes.set(c, at);
            at += c.length;
          }
          let final = url;
          try {
            final = req.QueryInterface(Ci.nsIChannel).URI.spec;
          } catch (e) {}
          resolve({ status, type, final, text: new TextDecoder().decode(bytes) });
        },
      });
    });
  },

  /* The site as itself, in this window's kind of browsing: a private window uses its private
   * session's login, as its pages do. Otherwise the logins of the folder's space
   * (`container`). */
  ghPrincipal(uri, container = 0) {
    const attrs = PrivateBrowsingUtils.isWindowPrivate(window) ? { privateBrowsingId: 1 } : container ? { userContextId: container } : {};
    return Services.scriptSecurityManager.createContentPrincipal(uri, attrs);
  },

  /* The search for a folder: open, not archived, newest change first, with its options. */
  ghQuery(st, which) {
    const q = [st.kind == "issues" ? "is:issue" : "is:pr", "is:open", "archived:false", "sort:updated-desc"];
    if (st.kind != "issues" && !st.options.drafts) {
      q.push("draft:false");
    }
    for (const repo of st.hiddenRepos || []) {
      q.push("-repo:" + repo);
    }
    if (st.kind == "issues") {
      q.push("assignee:@me");
      return q.join(" ");
    }
    const parts = this.ghWhich(st);
    return q.join(" ") + " " + (which ? which : parts.length > 1 ? "(" + parts.join(" OR ") + ")" : parts[0]);
  },

  ghWhich(st) {
    const o = st.options;
    return [o.created && "author:@me", o.assigned && "assignee:@me", o.review && "user-review-requested:@me"].filter(Boolean);
  },

  /* What github.com answered, as rows: { id, repo, number, title, author, url, updated }. */
  ghParse(text, kind, url) {
    const base = new URL(url);
    const item = (repo, number, title, author, href, updated, state = "open") => {
      let link;
      try {
        link = new URL(href, base);
      } catch (e) {
        return null;
      }
      // Only pages of the site itself become tabs.
      if (link.origin != base.origin || !repo || !number) {
        return null;
      }
      return {
        id: `${repo}#${number}`,
        repo,
        number: Number(number),
        title: String(title || "").trim() || `${repo}#${number}`,
        author: String(author || "").trim(),
        url: link.href,
        updated: updated ? String(updated) : "",
        state: ["open", "draft", "merged", "closed"].includes(state) ? state : "open",
      };
    };
    // A pull request's state as GitHub shows it (open, draft, merged, closed), from whichever of the
    // usual fields the answer has.
    const jsonState = pr => {
      const st = String(pr.state || pr.status || "").toLowerCase();
      if (pr.isMerged || pr.merged || st == "merged") {
        return "merged";
      }
      if (st == "closed") {
        return "closed";
      }
      return pr.isDraft || pr.draft || st == "draft" ? "draft" : "open";
    };
    // In the HTML list the state is the row's octicon (or its label).
    const htmlState = row => {
      const icon = row.querySelector("svg[class*='octicon-git-'], [aria-label$='ull request' i], [aria-label$='ull Request' i]");
      const c = ((icon?.getAttribute("class") || "") + " " + (icon?.getAttribute("aria-label") || "")).toLowerCase();
      return /merge/.test(c) ? "merged" : /closed/.test(c) ? "closed" : /draft/.test(c) ? "draft" : "open";
    };
    let json = null;
    try {
      json = JSON.parse(text);
    } catch (e) {}
    if (json) {
      const results = json?.payload?.pullsDashboardSurfaceContentRoute?.results;
      if (!Array.isArray(results)) {
        throw new Error("GitHub answered JSON of an unknown shape");
      }
      const read = results
        .map(pr =>
          item(
            pr.repoNameWithOwner,
            pr.number,
            pr.title,
            pr.author?.displayLogin,
            pr.permalink,
            pr.updatedAt || pr.updated_at || pr.lastUpdatedAt || "",
            jsonState(pr)
          )
        )
        .filter(Boolean);
      if (results.length && !read.length) {
        throw new Error("GitHub answered JSON whose rows could not be read");
      }
      return { json: true, items: read };
    }
    const doc = new DOMParser().parseFromString(text, "text/html");
    const items = [];
    if (kind == "issues") {
      for (const a of doc.querySelectorAll('a[data-testid="issue-listitem-title-link"]')) {
        const m = new URL(a.getAttribute("href"), base).pathname.match(/^\/([^/]+\/[^/]+)\/(?:issues|pull)\/(\d+)/);
        if (!m) {
          continue;
        }
        const li = a.closest("li");
        const author = li?.querySelector('[data-testid="author-filter-link"]')?.lastChild?.textContent;
        const updated = li?.querySelector("relative-time[datetime], time[datetime]")?.getAttribute("datetime");
        items.push(item(m[1], m[2], a.textContent, author, a.getAttribute("href"), updated));
      }
    } else {
      for (const row of doc.querySelectorAll("div[id^=issue_]")) {
        const a = row.querySelector("a[id^=issue_]");
        if (!a) {
          continue;
        }
        const m = new URL(a.getAttribute("href"), base).pathname.match(/^\/([^/]+\/[^/]+)\/pull\/(\d+)/);
        const repo = a.previousElementSibling?.textContent.trim() || m?.[1];
        const number = m?.[2] || row.querySelector(".opened-by")?.textContent.match(/#(\d+)/)?.[1];
        const author = row.querySelector(".opened-by a")?.textContent;
        const updated = row.querySelector("relative-time[datetime], time[datetime]")?.getAttribute("datetime");
        items.push(item(repo, number, a.textContent, author, a.getAttribute("href"), updated, htmlState(row)));
      }
    }
    const read = items.filter(Boolean);
    // A page with no rows is an empty list only when it says so (GitHub's "blankslate"). Any other is a
    // page this does not know (a notice, a single sign-on step, a new design): taken as an empty
    // list it would close every row.
    if (!read.length && (items.length || !doc.querySelector('[class*="blankslate" i]'))) {
      throw new Error("GitHub answered a page that could not be read as a list");
    }
    return { json: false, items: read };
  },

  /* Sent on to another site (a company's sign-on page): what came back is not GitHub's answer. */
  ghFromElsewhere(r) {
    try {
      return new URL(r.final).origin != new URL(this.ghBase).origin;
    } catch (e) {
      return true;
    }
  },

  /* Ask for the folder's rows. Resolves to { status: "ok", items } | { status: "signin" } |
   * { status: "failed", why }. */
  async ghLoad(st, container = 0) {
    const base = this.ghBase;
    const accept = "application/json,text/html";
    if (st.kind != "issues" && !this.ghWhich(st).length) {
      return { status: "ok", items: [] };
    }
    const ask = async query => {
      const url = new URL(st.kind == "issues" ? "/issues/assigned" : "/pulls", base);
      url.searchParams.set("q", query);
      const r = await this.ghFetch(url.href, accept, container);
      if (this.ghFromElsewhere(r)) {
        throw new Error("GitHub sent the request on to another site");
      }
      // Sent to the sign-in page (an ended session) is not signed in either, not an empty list.
      let path = "";
      try {
        path = new URL(r.final).pathname;
      } catch (e) {}
      if (r.status == 200 && /^\/(login|session|sessions)(\/|$)/.test(path)) {
        return { ...r, status: 404, url: url.href };
      }
      return { ...r, url: url.href };
    };
    let r = await ask(this.ghQuery(st));
    // The shape of the answer (never its content), so an empty folder can be told from an unread page.
    try {
      let json = null;
      try {
        json = JSON.parse(r.text);
      } catch (e) {}
      st.lastAnswer = {
        status: r.status,
        type: String(r.type || "").slice(0, 60),
        path: new URL(r.final).pathname,
        length: r.text.length,
        keys: json ? Object.keys(json).slice(0, 20) : null,
        payload: json?.payload ? Object.keys(json.payload).slice(0, 20) : null,
        results: Array.isArray(json?.payload?.pullsDashboardSurfaceContentRoute?.results)
          ? json.payload.pullsDashboardSurfaceContentRoute.results.length
          : null,
        htmlRows: json ? null : (r.text.match(/id="issue_\d+"/g) || []).length,
        embedded: json ? null : (r.text.match(/data-target="react-app\.embeddedData"/g) || []).length,
      };
    } catch (e) {}
    if (r.status == 404) {
      return { status: "signin" };
    }
    if (r.status != 200) {
      return { status: "failed", why: "HTTP " + r.status };
    }
    let parsed = this.ghParse(r.text, st.kind, r.url);
    if (parsed.json || st.kind == "issues") {
      return { status: "ok", items: parsed.items };
    }
    // The older HTML list does not take OR: one search for each kind of pull request.
    const which = this.ghWhich(st);
    if (which.length < 2) {
      return { status: "ok", items: parsed.items };
    }
    const all = new Map();
    for (const w of which) {
      r = await ask(this.ghQuery(st, w));
      if (r.status == 404) {
        return { status: "signin" };
      }
      if (r.status != 200) {
        return { status: "failed", why: "HTTP " + r.status };
      }
      for (const it of this.ghParse(r.text, st.kind, r.url).items) {
        if (!all.has(it.id)) {
          all.set(it.id, it);
        }
      }
    }
    // Newest first across the searches, when the list says when; otherwise in the order found.
    const items = [...all.values()];
    if (items.every(i => i.updated)) {
      items.sort((a, b) => (a.updated < b.updated ? 1 : a.updated > b.updated ? -1 : 0));
    }
    return { status: "ok", items };
  },

  /* With `changed` (the folder's options are not those a refresh under way asked with) that refresh's
   * answer is dropped and GitHub is asked again. */
  async ghRefresh(group, { changed = false } = {}) {
    const st = this.ghState[group.id];
    if (!st || group._ghBusy) {
      group._ghAgain ||= !!st && changed;
      return;
    }
    group._ghBusy = true;
    group._ghAgain = false;
    st.lastAttempt = Date.now();
    let result;
    try {
      result = await this.ghLoad(st, this.containerOf(this.spaceOf(group.tabs[0]) || this.activeId));
    } catch (e) {
      console.error("Arcla: could not refresh a GitHub folder", e);
      result = { status: "failed", why: String(e.message || e) };
    } finally {
      group._ghBusy = false;
    }
    if (!group.isConnected || this.ghState[group.id] != st) {
      return;
    }
    if (group._ghAgain) {
      this.ghRefresh(group);
      return;
    }
    if (result.status == "failed") {
      // The rows stay as they were.
      st.lastError = result.why;
      st.failures = (st.failures || 0) + 1;
      this.ghSave();
      group.dispatchEvent(new CustomEvent("ArclaGitHubRefreshed", { detail: result }));
      return;
    }
    st.lastError = "";
    st.failures = 0;
    st.lastRefresh = Date.now();
    st.signedOut = result.status == "signin";
    if (st.signedOut) {
      // What was seen of each row is kept for when you are signed in again.
      this.ghRows(group, st, true);
    } else {
      this.ghFill(group, st, result.items, false);
    }
    this.ghSave();
    group.dispatchEvent(new CustomEvent("ArclaGitHubRefreshed", { detail: { status: result.status } }));
  },

  /* What a row was when last looked at, to tell whether it changed: its time of last change when
   * GitHub gives one, otherwise its place in the list (newest change first: a row that moved up past
   * one it was below has changed since). */
  ghFill(group, st, items, signin) {
    const before = new Map((st.items || []).map(i => [i.id, i]));
    const firstFill = !st.filled;
    const oldOrder = (st.items || []).map(i => i.id);
    const outside = new Set(
      gBrowser.tabs.filter(t => !t.hasAttribute(this.TAB_GH) && t.hasAttribute(this.TAB_GH_WAS)).map(t => t.getAttribute(this.TAB_GH_WAS))
    );
    const next = [];
    items.forEach((it, index) => {
      const old = before.get(it.id);
      let mark = it.updated;
      let changed = false;
      if (!old) {
        // New since the folder last looked (not on its first fill).
        changed = !firstFill;
        mark = it.updated || "n" + Date.now();
      } else if (it.updated) {
        // Times of change compare with times of change only: a row last seen through an answer
        // without them (its mark is a place in the list) takes this time as seen.
        const timed = v => typeof v == "string" && /^\d{4}-/.test(v);
        changed = old.changed || (timed(old.seen) && old.seen != it.updated);
        mark = it.updated;
      } else {
        // Moved up past a row that it was below: changed since.
        const was = oldOrder.indexOf(it.id);
        const passed = items.slice(index + 1).some(o => oldOrder.indexOf(o.id) >= 0 && oldOrder.indexOf(o.id) < was);
        changed = old.changed || passed;
        mark = passed ? "r" + Date.now() : old.mark;
      }
      const seen = old ? old.seen : firstFill ? mark : null;
      if (outside.has(it.id)) {
        return; // taken out of the folder: an ordinary tab now
      }
      // Closed by hand: kept out of the folder (but remembered) until it changes again.
      let dismissed = false;
      if (st.dismissed?.[it.id] != null) {
        if (st.dismissed[it.id] == mark) {
          dismissed = true;
        } else {
          delete st.dismissed[it.id];
          changed = true;
        }
      }
      next.push({ ...it, mark, seen: changed ? seen : mark, changed, dismissed });
    });
    // Rows that are not in the answer any more (merged, closed) are gone too, from the list of those closed by hand.
    for (const id of Object.keys(st.dismissed || {})) {
      if (!items.some(i => i.id == id)) {
        delete st.dismissed[id];
      }
    }
    st.items = next;
    // Not signed in is not a first look at the list: that comes once there is one.
    st.filled = st.filled || !signin;
    const repos = new Set([...(st.repos || []), ...items.map(i => i.repo)]);
    st.repos = [...repos].sort((a, b) => a.localeCompare(b));
    this.ghRows(group, st, signin);
  },

  /* Make the folder's tabs match st.items, newest first. */
  ghRows(group, st, signin) {
    const spaceId = this.spaceOf(group.tabs[0]) || this.activeId;
    const want = signin ? [] : st.items.filter(i => !i.dismissed);
    const byId = new Map();
    this._ghRemoving = true;
    try {
      for (const tab of [...group.tabs]) {
        if (tab.hasAttribute("arcla-gh-signin")) {
          if (signin) {
            byId.set("signin", tab);
          } else if (tab.selected) {
            tab.setAttribute("arcla-gh-gone", "true");
          } else {
            gBrowser.removeTab(tab, { animate: false });
          }
          continue;
        }
        const id = tab.getAttribute(this.TAB_GH);
        if (!id) {
          continue;
        }
        if (want.some(i => i.id == id) && !byId.has(id)) {
          byId.set(id, tab);
          tab.removeAttribute("arcla-gh-gone");
        } else if (tab.selected) {
          // Merged or closed while it is on screen: it goes once another tab is. Which of the two
          // shows in its icon.
          if (!tab.hasAttribute("arcla-gh-gone")) {
            tab.setAttribute("arcla-gh-gone", "true");
            this.ghWhyGone(tab, st);
          }
        } else {
          gBrowser.removeTab(tab, { animate: false });
        }
      }
      const rows = [];
      if (signin) {
        let tab = byId.get("signin");
        if (!tab) {
          tab = this.ghTab(group, spaceId, "about:blank", "Sign in to GitHub", "arcla-gh-signin", "1");
        }
        rows.push(tab);
      }
      for (const it of want) {
        let tab = byId.get(it.id);
        if (!tab) {
          tab = this.ghTab(group, spaceId, it.url, it.title, this.TAB_GH, it.id);
        } else {
          this.ghKeepTitle(tab); // the title may have changed on GitHub
        }
        tab.toggleAttribute("arcla-gh-new", !!it.changed);
        tab.arclaGhTitle = it.title;
        tab.setAttribute("arcla-gh-state", it.state || "open");
        tab.setAttribute("tooltiptext", `${it.title}\n${it.id}${it.author ? " · " + it.author : ""}`);
        rows.push(tab);
      }
      // In the order of the list.
      this._ordering = true;
      try {
        let prev = null;
        for (const tab of rows) {
          if (prev) {
            if (tab.previousElementSibling != prev) {
              gBrowser.moveTabAfter(tab, prev);
            }
          } else if (group.tabs[0] != tab) {
            gBrowser.moveTabBefore(tab, group.tabs[0]);
          }
          prev = tab;
        }
      } finally {
        this._ordering = false;
      }
    } finally {
      this._ghRemoving = false;
    }
    // Rows that went (or none to begin with) leave the holder in charge; new ones replace it.
    if (group.isConnected) {
      if (!group.tabs.some(t => !t.closing)) {
        this.keepFolder(group, null);
      }
      this.dropHolders(group);
    }
    this.ghCount(group);
    this.scheduleApply();
  },

  /* A pull request on screen left the list: ask GitHub (one search of that repository's merged pull
   * requests) whether it was merged; otherwise it was closed (or its repository unticked: then it
   * keeps its icon). */
  async ghWhyGone(tab, st) {
    const id = tab.getAttribute(this.TAB_GH);
    const repo = id?.split("#")[0];
    if (!repo || st.kind == "issues" || (st.hiddenRepos || []).includes(repo)) {
      return;
    }
    try {
      const url = new URL("/pulls", this.ghBase);
      url.searchParams.set("q", `is:pr is:merged archived:false sort:updated-desc repo:${repo}`);
      const r = await this.ghFetch(url.href, "application/json,text/html", tab.userContextId || 0);
      if (r.status != 200 || this.ghFromElsewhere(r) || !tab.isConnected || !tab.hasAttribute("arcla-gh-gone")) {
        return;
      }
      const merged = this.ghParse(r.text, "pulls", url.href).items.some(i => i.id == id);
      tab.setAttribute("arcla-gh-state", merged ? "merged" : "closed");
    } catch (e) {
      console.error("Arcla: could not tell whether a pull request was merged", e);
    }
  },

  /* A row: a tab that loads its page only when it is clicked. It is marked (`mark`, also in the
   * session) before it goes into the folder, which takes in nothing else. */
  ghTab(group, spaceId, url, title, mark, value) {
    const container = this.containerOf(spaceId);
    const principal = this.ghPrincipal(Services.io.newURI(this.ghBase), container);
    const tab = gBrowser.addTab(url, {
      userContextId: container,
      createLazyBrowser: true,
      lazyTabTitle: title,
      triggeringPrincipal: principal,
      skipAnimation: true,
    });
    tab.setAttribute(mark, value);
    SessionStore.setCustomTabValue(tab, mark, value);
    this.updateLetter(tab);
    this.setSpace(tab, spaceId);
    this._ordering = true;
    try {
      group.addTabs([tab]);
    } finally {
      this._ordering = false;
    }
    return tab;
  },

  ghKeepTitle(tab) {
    const st = tab.group && this.ghState[tab.group.id];
    const it = st?.items?.find(i => i.id == tab.getAttribute(this.TAB_GH));
    if (!it) {
      return; // on its way out: whatever page it shows names it
    }
    const title = it.title;
    let onIt = false;
    try {
      const spec = tab.linkedBrowser.currentURI.spec;
      // The pull request's page or one under it (/files, ?w=1, #…), not /pull/401 for /pull/40.
      onIt = isBlankPageURL(spec) || (spec.startsWith(it.url) && /^($|[/?#])/.test(spec.slice(it.url.length)));
    } catch (e) {}
    if (title && onIt && tab.label != title) {
      this.setTabLabel(tab, title);
    }
  },

  /* Firefox's own way of naming a tab is private; this public door to it only names the tab. */
  setTabLabel(tab, label) {
    if (gBrowser.setTabLabelForAuthPrompts) {
      gBrowser.setTabLabelForAuthPrompts(tab, label);
    } else {
      tab.setAttribute("label", label);
    }
  },

  /* Not signed in: the folder's one row opens the site's sign-in page in a tab of its own, under the
   * divider, and the row itself stays as it is. */
  openGitHubSignIn(row) {
    const url = new URL("/login", this.ghBase).href;
    const space = this.spaceOf(row) || this.activeId;
    const container = this.containerOf(space);
    const principal = this.ghPrincipal(Services.io.newURI(this.ghBase), container);
    const tab = gBrowser.addTab(url, { triggeringPrincipal: principal, userContextId: container, skipAnimation: true });
    this.setSpace(tab, space);
    gBrowser.selectedTab = tab;
  },

  /* Opening a row clears its dot. */
  ghSeen(tab) {
    const group = tab.group;
    const st = group && this.ghState[group.id];
    const id = tab.getAttribute(this.TAB_GH);
    const it = st?.items?.find(i => i.id == id);
    if (it && it.changed) {
      it.changed = false;
      it.seen = it.mark;
      this.ghSave();
    }
    tab.removeAttribute("arcla-gh-new");
    if (group) {
      this.ghCount(group);
    }
  },

  ghRemove(tab) {
    const group = tab.group;
    this._ghRemoving = true;
    try {
      gBrowser.removeTab(tab, { animate: false });
    } finally {
      this._ghRemoving = false;
    }
    if (group) {
      setTimeout(() => this.ghCount(group), 0);
    }
  },

  /* The number of changed rows, on the folder's name row. */
  ghCount(group) {
    const label = group?.querySelector(".tab-group-label");
    if (!label) {
      return;
    }
    const n = group.tabs.filter(t => t.hasAttribute("arcla-gh-new") && !t.closing).length;
    if (n) {
      label.setAttribute("arcla-count", String(n));
    } else {
      label.removeAttribute("arcla-count");
    }
  },

  /* ---------- A GitHub folder's right-click menu ---------- */

  buildGitHubMenu() {
    const popup = (this.ghMenu = document.createXULElement("menupopup"));
    popup.id = "arcla-github-menu";
    const item = (id, label, run, type) => {
      const mi = document.createXULElement("menuitem");
      mi.id = id;
      mi.setAttribute("label", label);
      if (type) {
        mi.setAttribute("type", type);
      }
      if (run) {
        mi.addEventListener("command", run);
      }
      return mi;
    };
    const sub = (id, label) => {
      const menu = document.createXULElement("menu");
      menu.id = id;
      menu.setAttribute("label", label);
      const p = document.createXULElement("menupopup");
      menu.append(p);
      return [menu, p];
    };
    const option = key => () => {
      const st = this.ghState[this._ghMenuGroup?.id];
      if (st) {
        st.options[key] = !st.options[key];
        this.ghSave();
        this.ghRefresh(this._ghMenuGroup, { changed: true });
      }
    };
    const [repos, reposPopup] = sub("arcla-gh-repos", "Repositories");
    const [every, everyPopup] = sub("arcla-gh-every", "Refresh every 30 minutes");
    this.ghReposPopup = reposPopup;
    for (const min of this.GH_INTERVALS) {
      everyPopup.append(
        item(`arcla-gh-every-${min}`, `${min} minutes`, () => {
          const st = this.ghState[this._ghMenuGroup?.id];
          if (st) {
            st.interval = min;
            this.ghSave();
          }
        }, "radio")
      );
    }
    const sep = () => document.createXULElement("menuseparator");
    popup.append(
      item("arcla-gh-assigned", "Assigned to me", option("assigned"), "checkbox"),
      item("arcla-gh-review", "My review requests", option("review"), "checkbox"),
      item("arcla-gh-created", "Created by me", option("created"), "checkbox"),
      item("arcla-gh-drafts", "Include drafts", option("drafts"), "checkbox"),
      sep(),
      repos,
      every,
      sep(),
      item("arcla-gh-refresh", "Refresh now", () => this._ghMenuGroup && this.ghRefresh(this._ghMenuGroup)),
      item("arcla-gh-last", "Last refreshed", null),
      sep(),
      item("arcla-gh-rename", "Rename", () => this._ghMenuGroup && this.editFolderName(this._ghMenuGroup)),
      item("arcla-gh-delete", "Delete folder", () => this._ghMenuGroup && this.deleteFolder(this._ghMenuGroup))
    );
    popup.querySelector("#arcla-gh-last").setAttribute("disabled", "true");
    popup.addEventListener("popupshowing", e => {
      if (e.target == popup) {
        this.updateGitHubMenu();
      }
    });
    popup.addEventListener("popuphidden", e => {
      if (e.target == popup) {
        this._ghMenuGroup?.removeAttribute("arcla-menu-open");
      }
    });
    document.getElementById("mainPopupSet").append(popup);

    // Right-click on a GitHub folder's name opens this menu instead of Firefox's group editor.
    gBrowser.tabContainer.addEventListener(
      "contextmenu",
      e => {
        const t = e.composedTarget || e.target;
        const box = t.closest?.(".tab-group-label-container");
        const group = box?.closest("tab-group");
        if (!group || !this.ghState[group.id]) {
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        this.openGitHubMenu(group, e.screenX, e.screenY);
      },
      true
    );
  },

  openGitHubMenu(group, x, y) {
    this._ghMenuGroup = group;
    group.setAttribute("arcla-menu-open", "true");
    if (x == null) {
      this.ghMenu.openPopup(group.querySelector(".tab-group-label-container"), "after_end", 0, 0, true);
    } else {
      this.ghMenu.openPopupAtScreen(x, y, true);
    }
  },

  updateGitHubMenu() {
    const group = this._ghMenuGroup;
    const st = group && this.ghState[group.id];
    if (!st) {
      return;
    }
    const $ = id => this.ghMenu.querySelector("#" + id);
    const pulls = st.kind != "issues";
    for (const [id, key] of [
      ["arcla-gh-assigned", "assigned"],
      ["arcla-gh-review", "review"],
      ["arcla-gh-created", "created"],
      ["arcla-gh-drafts", "drafts"],
    ]) {
      $(id).setAttribute("checked", st.options[key] ? "true" : "false");
      $(id).hidden = !pulls;
    }
    this.ghMenu.querySelector("menuseparator").hidden = !pulls;
    $("arcla-gh-every").setAttribute("label", `Refresh every ${st.interval || 30} minutes`);
    for (const min of this.GH_INTERVALS) {
      $(`arcla-gh-every-${min}`).setAttribute("checked", (st.interval || 30) == min ? "true" : "false");
    }
    const ago = ms => {
      const min = Math.floor(ms / 60000);
      return min < 1 ? "just now" : min == 1 ? "1 min ago" : min < 60 ? `${min} min ago` : `${Math.floor(min / 60)} h ago`;
    };
    $("arcla-gh-last").setAttribute(
      "label",
      st.lastError
        ? `Could not refresh${st.lastRefresh ? " · last refreshed " + ago(Date.now() - st.lastRefresh) : ""}`
        : st.lastRefresh
          ? `Last refreshed ${ago(Date.now() - st.lastRefresh)}`
          : "Not refreshed yet"
    );
    // Every repository seen in the folder; unticked ones are left out of the search.
    const hidden = new Set(st.hiddenRepos || []);
    const repos = [...new Set([...(st.repos || []), ...hidden])].sort((a, b) => a.localeCompare(b));
    this.ghReposPopup.replaceChildren(
      ...(repos.length
        ? repos.map(repo => {
            const mi = document.createXULElement("menuitem");
            mi.setAttribute("type", "checkbox");
            mi.setAttribute("label", repo);
            mi.setAttribute("checked", hidden.has(repo) ? "false" : "true");
            mi.setAttribute("closemenu", "none");
            mi.addEventListener("command", () => {
              const h = new Set(st.hiddenRepos || []);
              if (h.has(repo)) {
                h.delete(repo);
              } else {
                h.add(repo);
              }
              st.hiddenRepos = [...h];
              this.ghSave();
              this.ghRefresh(group, { changed: true });
            });
            return mi;
          })
        : [
            (() => {
              const mi = document.createXULElement("menuitem");
              mi.setAttribute("label", "None yet");
              mi.setAttribute("disabled", "true");
              return mi;
            })(),
          ])
    );
  },

  /* Firefox asks first if a page in it has something unsaved (a half-written comment); the folder's
   * settings go once it is gone (TabGroupRemoved). */
  deleteFolder(group) {
    gBrowser.removeTabGroup(group, { animate: false });
  },

  /* ---------- Command bar ---------- */

  /* Firefox's address bar is the command bar. It opens in the middle of the page for a new tab,
   * and in the address pill itself when editing the address of a page, as in Arc. */
  setUpCommandBar() {
    const root = document.documentElement;
    const place = () => {
      const blank = this.isEmptyPage(gBrowser.selectedBrowser);
      root.setAttribute("arcla-cmd", blank ? "center" : "anchored");
      // Editing a page's address happens in the pill itself: the bar opens exactly over it.
      const pill = document.getElementById("urlbar-container").getBoundingClientRect();
      if (pill.width) {
        // Whole pixels, so the box's lines are sharp on every side.
        root.style.setProperty("--arcla-pill-top", Math.round(pill.top) + "px");
        root.style.setProperty("--arcla-pill-left", Math.round(pill.left) + "px");
        root.style.setProperty("--arcla-pill-width", Math.round(pill.width) + "px");
      }
      this.updatePill();
    };
    gBrowser.tabContainer.addEventListener("TabAttrModified", e => {
      if (e.target.selected && e.detail.changed.includes("label")) {
        this.updatePill();
      }
    });
    // Whenever Firefox sets its own address: for another site's sign-in prompt it does so with no
    // change of location, before the prompt opens and after it closes.
    gURLBar.inputField.addEventListener("SetURI", () => this.updatePill());
    gURLBar.inputField.addEventListener("focus", place, true);
    // Firefox keeps the bar focused across a tab switch, so focus alone is not enough.
    gBrowser.tabContainer.addEventListener("TabSelect", place);
    gBrowser.addProgressListener({
      onLocationChange: webProgress => {
        if (webProgress.isTopLevel) {
          place();
        }
      },
      // Content without https can load long after the page.
      onSecurityChange: () => this.updatePill(),
      QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
    });
    place();
  },

  /* What the address pill says while it is not being edited: as in Arc, the site's name and nothing
   * else (no scheme, no "www.", no path, no icon). A page that is not served over https says so in
   * words, since the icon that used to say it is gone, and so does an https page that Firefox warns
   * about (connectionWarning). Firefox's own pages show their address (about:preferences). Nothing
   * shows its title: a page picks its own, and could pick another site's name; an about:blank that
   * belongs to a page says about:blank, whatever follows it in the address. Clicking the pill shows
   * the whole address to edit, as before.
   * (While another site's sign-in prompt is open, currentURI is that site's address.) */
  updatePill() {
    this.boostsIndicate(); // Boosts' ⚡ first: fitSite leaves room for it
    const browser = gBrowser.selectedBrowser;
    const uri = browser.currentURI;
    const siteOf = u => {
      try {
        return u.displayHost.replace(/^www\./, "");
      } catch (e) {
        return "";
      }
    };
    const host = siteOf(uri);
    let text = "";
    if (this.isEmptyPage(browser)) {
      text = "";
    } else if (uri.schemeIs("https") && host) {
      text = this.fitSite(this.connectionWarning(browser) ? "Not secure · " : "", host);
    } else if (uri.schemeIs("http") && host) {
      text = this.fitSite("Not secure · ", host);
    } else if (uri.schemeIs("blob")) {
      // Made by a site's script: the site is in the address after "blob:".
      let site = "";
      try {
        site = siteOf(Services.io.newURI(uri.spec.slice("blob:".length)));
      } catch (e) {}
      text = this.fitSite("blob: ", site);
    } else if (uri.schemeIs("about") && !uri.spec.startsWith("about:reader")) {
      text = uri.spec.split(/[?#]/)[0];
    } else if (uri.schemeIs("about")) {
      let site = "";
      try {
        site = siteOf(Services.io.newURI(new URLSearchParams(uri.spec.split("?")[1]).get("url")));
      } catch (e) {}
      text = this.fitSite("Reader · ", site);
    } else if (uri.schemeIs("file")) {
      let name = uri.spec.split(/[?#]/)[0].split("/").pop();
      try {
        name = decodeURIComponent(name);
      } catch (e) {}
      text = "File · " + name;
    } else if (uri.schemeIs("moz-extension")) {
      text = "Extension · " + (WebExtensionPolicy.getByURI(uri)?.name || "");
    } else {
      text = uri.scheme + ":";
    }
    const root = document.documentElement;
    root.style.setProperty("--arcla-pill-text", JSON.stringify(text));
    root.toggleAttribute("arcla-pill-empty", !text);
    document.getElementById("urlbar").setAttribute("arcla-pill", text);
  },

  /* Whether Firefox warns about the connection of the https page on screen: a certificate that the
   * user accepted or has yet to (its error page), weak encryption, or content that came without
   * https. Only what Firefox says is wrong counts: a page that is still loading, or could not be
   * reached, has no connection to warn about. The state is the page's, read when it is needed. */
  connectionWarning(browser) {
    if (browser.currentAuthPromptURI) {
      return false; // the state is the page's under the prompt, not that of the site that asks
    }
    const page = browser.documentURI;
    if (page?.schemeIs("about") && ["certerror", "neterror", "httpsonlyerror", "blocked"].includes(page.filePath)) {
      // As in Firefox (_isCertErrorPage in browser-siteIdentity.js).
      return (
        page.filePath == "certerror" ||
        (page.filePath == "neterror" && new URLSearchParams(page.query).get("e") == "nssFailure2")
      );
    }
    const wpl = Ci.nsIWebProgressListener;
    const wrong =
      wpl.STATE_IS_BROKEN |
      wpl.STATE_CERT_USER_OVERRIDDEN |
      wpl.STATE_LOADED_MIXED_ACTIVE_CONTENT |
      wpl.STATE_LOADED_MIXED_DISPLAY_CONTENT;
    return !!((browser.securityUI?.state || 0) & wrong);
  },

  /* A site's name that does not fit the pill loses its start, not its end: who runs a site is at the
   * end of its name (accounts.google.com.example.org is example.org's). */
  fitSite(prefix, site) {
    const pill = document.getElementById("urlbar-container");
    // 12 on each side, and 2 to spare; and the lit Boosts ⚡ (24) when it is there.
    const room = pill.getBoundingClientRect().width - 26 - (pill.hasAttribute("arcla-boosted") ? 24 : 0);
    const ctx = (this._pillMeasure ||= document.createElementNS("http://www.w3.org/1999/xhtml", "canvas").getContext("2d"));
    ctx.font = `13px ${getComputedStyle(pill).fontFamily}`;
    let shown = prefix + site;
    for (let cut = 1; room > 0 && cut < site.length && ctx.measureText(shown).width > room; cut++) {
      shown = prefix + "…" + site.slice(cut);
    }
    return shown;
  },

  /* ---------- Boosts (issue #85; docs/firefox-design.md, "Boosts") ----------
   * A site's zaps, font, tint and CSS. The Boosts themselves (the file, the stylesheet, the actor) are in
   * arcla-boosts.sys.mjs, shared by every window; this is the ⚡ in the pill, the card and Zap mode. */

  BOOST_FONT_NAMES: { "": "Page", sans: "Sans", serif: "Serif", mono: "Mono", rounded: "Rounded" },

  setUpBoosts() {
    const el = this.el.bind(this);
    const here = Components.stack.filename.split(" -> ").pop().replace(/[^/]*$/, "");
    try {
      ({ ArclaBoosts: this.boosts } = ChromeUtils.importESModule(here + "arcla-boosts.sys.mjs"));
    } catch (e) {
      console.error("Arcla: Boosts are not available", e);
      return;
    }
    // The tints are Arcla's own colours (not graphite), light enough to tint a page and keep it readable.
    const tints = Object.fromEntries(this.THEMES.filter(t => t.id != "graphite").map(t => [t.id, `hsl(${t.h} ${t.s}% 80%)`]));
    this.boostTints = Object.keys(tints);
    this.boostsPrivate = PrivateBrowsingUtils.isWindowPrivate(window);
    this.boosts
      .start(window, { actorModule: here + "arcla-boosts-child.sys.mjs", tints })
      .then(() => this.updatePill())
      .catch(e => console.error("Arcla: Boosts could not be loaded", e));

    // The ⚡ at the end of the pill: on hover for a web page, and always when the site has Boosts on.
    this.boostBtn = el("button", {
      id: "arcla-boost-btn",
      title: "Boosts",
      hidden: "true",
      onclick: e => {
        e.stopPropagation();
        this.openBoosts();
      },
    });
    // A press on it is not a click on the pill (which would open the address to edit).
    for (const type of ["mousedown", "pointerdown"]) {
      this.boostBtn.addEventListener(type, e => e.stopPropagation());
    }
    document.getElementById("urlbar-container").append(this.boostBtn);

    this.boostCard = el("div", { id: "arcla-boosts", popover: "auto" });
    this.boostCard.addEventListener("toggle", e => {
      if (e.newState == "closed") {
        // CSS typed just before the card closed is saved now, for the site it was typed for.
        if (this._boostCssTimer && this.boostCss && this.boostCardOrigin) {
          clearTimeout(this._boostCssTimer);
          const text = this.boostCss.value;
          this.boosts.update(window, this.boostCardOrigin, s => (s.css = text));
        }
        this._boostCssTimer = 0;
        this.boostCardOrigin = "";
      }
    });
    document.body.append(this.boostCard);

    this.zapCount = el("span", { class: "count" });
    this.zapBar = el(
      "div",
      { id: "arcla-zap-bar", popover: "manual" },
      el("span", { class: "bolt" }),
      el("span", { class: "text", text: "Click anything on the page to remove it." }),
      this.zapCount,
      el("button", { id: "arcla-zap-done", text: "Done", onclick: () => this.endZap(true) })
    );
    document.body.append(this.zapBar);

    // updatePill lights the ⚡ and fits the site's name around it.
    const changed = (subject, topic, origin) => {
      this.updatePill();
      if (this.boostCardOrigin && this.boostCardOrigin == origin) {
        this.renderBoosts(false);
      }
    };
    Services.obs.addObserver(changed, "arcla-boosts-changed");
    window.addEventListener("unload", () => Services.obs.removeObserver(changed, "arcla-boosts-changed"), { once: true });
    // The card and Zap are for the page on screen: another tab or another page ends them.
    const leave = () => {
      this.endZap(false);
      if (this.boostCard.matches(":popover-open") && this.boostOrigin() != this.boostCardOrigin) {
        this.boostCard.hidePopover();
      }
    };
    gBrowser.tabContainer.addEventListener("TabSelect", leave);
    gBrowser.addProgressListener({
      onLocationChange: (webProgress, request, location, flags) => {
        if (webProgress.isTopLevel && !(flags & Ci.nsIWebProgressListener.LOCATION_CHANGE_SAME_DOCUMENT)) {
          leave();
        }
      },
      QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
    });
    // Esc ends Zap also while the keyboard is still in the window (the page's own Esc is the actor's).
    window.addEventListener(
      "keydown",
      e => {
        if (this.zapping && e.key == "Escape") {
          e.preventDefault();
          e.stopPropagation();
          this.endZap(true);
        }
      },
      true
    );
    this.boostsIndicate();
  },

  /* The site of the page on screen that Boosts can be made for, or "". */
  boostOrigin() {
    const browser = gBrowser.selectedBrowser;
    if (!this.boosts || this.boostsPrivate || this.isEmptyPage(browser)) {
      return "";
    }
    return this.boosts.originOf(browser.currentURI);
  },

  /* The pill's ⚡: there for a web page, lit when its site has Boosts that are on. */
  boostsIndicate() {
    if (!this.boostBtn) {
      return;
    }
    const origin = this.boostOrigin();
    // A private window shows a site's Boosts as lit too, but cannot open the card.
    const shown = this.boosts.originOf(gBrowser.selectedBrowser.currentURI);
    const on = !!shown && this.boosts.active(shown);
    this.boostBtn.hidden = !origin && !on;
    this.boostBtn.disabled = !origin;
    this.boostBtn.title = on ? "Boosts are on for this site" : "Boost this site";
    document.getElementById("urlbar-container").toggleAttribute("arcla-boosted", on);
  },

  openBoosts() {
    const origin = this.boostOrigin();
    if (!origin) {
      return;
    }
    this.endZap(false);
    this.boostCardOrigin = origin;
    this.renderBoosts(true);
    const r = document.getElementById("urlbar-container").getBoundingClientRect();
    this.boostCard.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 316)) + "px";
    this.boostCard.style.top = r.bottom + 6 + "px";
    if (!this.boostCard.matches(":popover-open")) {
      this.boostCard.showPopover();
    }
  },

  /* The card for the site in boostCardOrigin. `full` builds it again; otherwise it only shows the state,
   * and the CSS box keeps what is being typed. */
  renderBoosts(full) {
    const el = this.el.bind(this);
    const origin = this.boostCardOrigin;
    const site = this.boosts.get(origin) || { on: true, zaps: [], css: "", font: "", tint: "" };
    const change = fn => this.boosts.update(window, origin, fn);
    const card = this.boostCard;
    if (full) {
      card.replaceChildren();
      const host = origin.replace(/^https?:\/\//, "");
      this.boostCss = el("textarea", {
        id: "arcla-boosts-css",
        spellcheck: "false",
        placeholder: "h1 { color: tomato }",
        rows: "5",
      });
      this.boostCss.value = site.css;
      this.boostCss.addEventListener("input", () => {
        clearTimeout(this._boostCssTimer);
        const text = this.boostCss.value;
        this._boostCssTimer = setTimeout(() => {
          this._boostCssTimer = 0;
          change(s => (s.css = text));
        }, 250);
      });
      this.boostZaps = el("div", { class: "zaps" });
      card.append(
        el(
          "div",
          { class: "head" },
          el("span", { class: "bolt" }),
          el("span", { class: "title", text: "Boosts" }),
          el("span", { class: "site", text: host, title: origin }),
          el("button", {
            id: "arcla-boosts-on",
            class: "switch",
            role: "switch",
            title: "All of this site's Boosts",
            onclick: () => change(s => (s.on = !s.on)),
          })
        ),
        el("button", {
          id: "arcla-boosts-zap",
          class: "zap",
          text: "Zap something",
          title: "Click an element of the page to remove it, on every visit",
          onclick: () => this.startZap(),
        }),
        this.boostZaps,
        el("label", { text: "Font" }),
        el(
          "div",
          { class: "seg fonts" },
          ...Object.entries(this.BOOST_FONT_NAMES).map(([id, name]) =>
            el("button", { "data-font": id, text: name, onclick: () => change(s => (s.font = id)) })
          )
        ),
        el("label", { text: "Tint" }),
        el(
          "div",
          { class: "swatches" },
          el("button", { class: "swatch none", "data-tint": "", title: "No tint", onclick: () => change(s => (s.tint = "")) }),
          ...this.boostTints.map(id => {
            const t = this.THEMES.find(x => x.id == id);
            return el("button", {
              class: "swatch",
              "data-tint": id,
              title: id,
              style: `background:${this.swatchColor(t)}`,
              onclick: () => change(s => (s.tint = id)),
            });
          })
        ),
        el("label", { text: "CSS" }),
        this.boostCss,
        el("button", {
          id: "arcla-boosts-remove",
          class: "pop-danger",
          text: "Remove all Boosts",
          onclick: () => {
            clearTimeout(this._boostCssTimer); // a save still waiting would bring the CSS back
            this.boostCss.value = "";
            this.boosts.remove(window, origin);
          },
        })
      );
    }
    const sw = card.querySelector("#arcla-boosts-on");
    sw.setAttribute("aria-checked", String(site.on));
    sw.textContent = site.on ? "On" : "Off";
    card.toggleAttribute("off", !site.on);
    for (const b of card.querySelectorAll("[data-font]")) {
      b.classList.toggle("sel", b.dataset.font == site.font);
    }
    for (const b of card.querySelectorAll("[data-tint]")) {
      b.classList.toggle("sel", b.dataset.tint == site.tint);
    }
    if (document.activeElement != this.boostCss && this.boostCss.value != site.css) {
      this.boostCss.value = site.css;
    }
    card.querySelector("#arcla-boosts-remove").hidden = !this.boosts.get(origin);
    this.boostZaps.replaceChildren();
    if (site.zaps.length) {
      this.boostZaps.append(
        el("label", { text: `Zapped (${site.zaps.length})` }),
        ...site.zaps.map(sel =>
          el(
            "div",
            { class: "zap-row" },
            el("span", { class: "sel", text: sel, title: sel }),
            el("button", {
              class: "back",
              title: "Bring it back",
              onclick: () => change(s => (s.zaps = s.zaps.filter(z => z != sel))),
            })
          )
        )
      );
    }
  },

  /* Zap mode on the page on screen: the page's actor outlines what is under the pointer and sends the
   * selector of what is clicked (arcla-boosts-child.sys.mjs). */
  startZap() {
    const origin = this.boostOrigin();
    const browser = gBrowser.selectedBrowser;
    const wg = browser.browsingContext?.currentWindowGlobal;
    let actor = null;
    try {
      actor = origin && wg && wg.getActor("ArclaBoosts");
    } catch (e) {
      console.error("Arcla: Zap is not available on this page", e);
    }
    if (!actor) {
      this.toast?.("Zap is not available on this page");
      return;
    }
    if (this.boostCard.matches(":popover-open")) {
      this.boostCard.hidePopover();
    }
    this.zapping = { browser, origin, wg, count: 0 };
    actor.sendAsyncMessage("zap-start");
    this.zapCount.textContent = "";
    const area = document.getElementById("tabbrowser-tabbox").getBoundingClientRect();
    this.zapBar.style.left = area.left + area.width / 2 + "px";
    this.zapBar.style.top = area.top + 12 + "px";
    this.zapBar.showPopover();
    browser.focus(); // so the page's Esc reaches Zap
    document.documentElement.setAttribute("arcla-zapping", "true");
  },

  endZap(reopen) {
    const z = this.zapping;
    if (!z) {
      return;
    }
    this.zapping = null;
    try {
      if (!z.wg.isClosed) {
        z.wg.getActor("ArclaBoosts").sendAsyncMessage("zap-stop");
      }
    } catch (e) {}
    if (this.zapBar.matches(":popover-open")) {
      this.zapBar.hidePopover();
    }
    document.documentElement.removeAttribute("arcla-zapping");
    if (reopen && gBrowser.selectedBrowser == z.browser) {
      this.openBoosts();
    }
  },

  /* A message from a page's Boosts actor (its parent half calls this). Only the page Zap was started on,
   * while it is on, and only a selector that parses. */
  boostsFromPage(browser, name, data, wg) {
    const z = this.zapping;
    if (!z || browser != z.browser || wg != z.wg || this.boosts.originOf(wg.documentURI) != z.origin) {
      return;
    }
    if (name == "zap-ended") {
      this.endZap(true);
      return;
    }
    const selector = this.boosts.cleanSelector(window, data?.selector);
    if (!selector) {
      return;
    }
    this.boosts.update(window, z.origin, s => {
      if (!s.zaps.includes(selector)) {
        s.zaps.push(selector);
      }
      s.on = true;
    });
    z.count++;
    this.zapCount.textContent = `${z.count} zapped`;
  },

  /* ---------- Updates (docs/updates.md) ---------- */

  // Where a build without Firefox's updater learns of a new release, and where it may send people. Every
  // Arcla build has the updater since issue #89 (macOS 0.1.5 and older did not; their copy of this code
  // reads the same feed, which is why it keeps its name and address).
  UPDATE_FEED: "https://github.com/roee-hersh/arcla/releases/latest/download/update-mac.xml",
  UPDATE_PAGE: /^https:\/\/github\.com\/roee-hersh\/arcla\/releases\/tag\/arcla-\d+\.\d+\.\d+$/,
  PREF_UPDATE_FEED: "arcla.update.feed", // a test's own feed; also turns on Arcla's own check
  PREF_UPDATE_OFFER: "arcla.update.offer", // what the last own check found, shared by every window
  PREF_UPDATE_CHECKED: "arcla.update.lastCheck", // seconds
  PREF_UPDATE_READING: "arcla.update.reading", // seconds: a window is reading the feed now
  // A check shortly after each start, then about once an hour (issue #90). An hourly tick that comes a few
  // minutes early (another window's timer) still counts as due.
  UPDATE_EVERY: 3600,
  UPDATE_EARLY: 300,
  UPDATE_START_DELAY: 10 * 1000,
  // Firefox's updater: the check this run asked for, its timer's last check, its failed checks.
  PREF_UPDATE_START_RUN: "arcla.update.startCheckRun",
  PREF_FIREFOX_LAST_CHECK: "app.update.lastUpdateTime.background-update-timer", // seconds
  PREF_FIREFOX_CHECK_ERRORS: "app.update.backgroundErrors",

  /* The update card above the space switcher. Firefox's updater does the work (Windows and macOS)
   * and the card stands in for its prompts on the menu button. A build without the updater checks
   * the feed itself and the card offers the release page, to install by hand once. */
  setUpUpdates() {
    const el = this.el.bind(this);
    this.updateTitle = el("span", { class: "title" });
    this.updateDetail = el("div", { class: "detail" });
    this.updateGo = el("button", { class: "go", onclick: () => this.updateShown?.action() });
    this.updateCard = el(
      "div",
      { id: "arcla-update", hidden: "true" },
      el("div", { class: "head" }, el("span", { class: "icon" }), this.updateTitle),
      this.updateDetail,
      el("div", { class: "actions" }, this.updateGo, el("button", { class: "later", text: "Later", onclick: () => this.laterUpdate() }))
    );
    this.bottom.before(this.updateCard);

    if (this.updateFeed() || !AppConstants.MOZ_UPDATER) {
      this.watchOwnUpdates();
    } else {
      this.watchFirefoxUpdates();
      this.checkFirefoxUpdatesAtStart();
    }
  },

  /* When this run of the app started, in seconds. */
  appStarted() {
    return Math.floor(Services.startup.getStartupInfo().process.getTime() / 1000);
  },

  /* Firefox's updater checks when its timer says so (app.update.interval, an hour in Arcla), counted
   * from its last check, even one from before a restart. This asks it once more shortly after each
   * start, so a release published since is seen at once. Only Arcla's own builds, and once a run. */
  checkFirefoxUpdatesAtStart() {
    if (!Services.prefs.getStringPref("arcla.version", "")) {
      return;
    }
    const timer = setTimeout(() => {
      this.askFirefoxForUpdates()
        .then(result => (this._updateStartCheck = result))
        .catch(e => console.error("Arcla: update check at start", e));
    }, this.UPDATE_START_DELAY);
    window.addEventListener("unload", () => clearTimeout(timer), { once: true });
  },

  /* Says what it did: "asked", or why not. Firefox's own rules still apply after "asked": it does
   * nothing while updates are off by policy, while an update downloads, or once a whole update is
   * downloaded, and it never downloads one that is not newer than the one it has. */
  async askFirefoxForUpdates() {
    const started = this.appStarted();
    const now = Math.floor(Date.now() / 1000);
    if (Services.prefs.getStringPref(this.PREF_UPDATE_START_RUN, "") == String(started)) {
      return "skipped: already asked in this run";
    }
    Services.prefs.setStringPref(this.PREF_UPDATE_START_RUN, String(started));
    const last = Services.prefs.getIntPref(this.PREF_FIREFOX_LAST_CHECK, 0);
    if (last <= now && (last >= started || now - last < 600)) {
      return "skipped: Firefox checked since this start or less than 10 minutes ago";
    }
    // Firefox's back-off: after a failed check it waits for its timer (and for the network to come back
    // when it was offline). A start does not hurry it.
    if (Services.prefs.getIntPref(this.PREF_FIREFOX_CHECK_ERRORS, 0) > 0) {
      return "skipped: the last check failed; Firefox's hourly timer tries again";
    }
    const aus = this._updateService || Cc["@mozilla.org/updates/update-service;1"].getService(Ci.nsIApplicationUpdateService);
    if (!(await aus.checkForBackgroundUpdates())) {
      return "Firefox did not check: updates off, or an update downloading or downloaded";
    }
    // Counted as the timer's check, so the timer's next one is an hour from now, not in a few minutes.
    Services.prefs.setIntPref(this.PREF_FIREFOX_LAST_CHECK, now);
    return "asked";
  },

  /* What to show, or null: { id, kind ("restart" or "download"), title, detail, go, action }. */
  showUpdate(info) {
    this.updateShown = info;
    const shown = info && info.id != this._updateLater;
    this.updateCard.toggleAttribute("hidden", !shown);
    if (shown) {
      this.updateCard.setAttribute("kind", info.kind);
      this.updateTitle.textContent = info.title;
      this.updateDetail.textContent = info.detail;
      this.updateGo.textContent = info.go;
    }
  },

  /* Later hides the card in this window until something new comes up; it is back at the next start. */
  laterUpdate() {
    this._updateLater = this.updateShown?.id;
    this.showUpdate(this.updateShown);
  },

  /* "Arcla 0.1.3, based on Firefox 162.0": Arcla's version, and Firefox's only when that changes too. */
  describeUpdate(version, firefox) {
    if (!/^\d+\.\d+\.\d+$/.test(version || "")) {
      return "A new version of Arcla";
    }
    const ff = firefox && firefox != Services.appinfo.version ? `, based on Firefox ${firefox}` : "";
    return `Arcla ${version}${ff}`;
  },

  watchFirefoxUpdates() {
    const { AppMenuNotifications } = ChromeUtils.importESModule("resource://gre/modules/AppMenuNotifications.sys.mjs");
    const KINDS = {
      "update-restart": { kind: "restart", title: "Update ready", go: "Restart" },
      "update-available": { kind: "download", title: "Update available", go: "Download" },
      "update-manual": { kind: "download", title: "Update couldn't install", go: "Get it" },
    };
    const refresh = async () => {
      const n = AppMenuNotifications.notifications.find(x => x.id in KINDS);
      if (!n) {
        this.showUpdate(null);
        return;
      }
      if (!n.dismissed) {
        // Firefox opens its own prompt on the menu button for a notification not yet dismissed. This
        // leaves it the badge, and calls back here.
        AppMenuNotifications.dismissNotification(n.id);
        return;
      }
      let update = null;
      try {
        const um = Cc["@mozilla.org/updates/update-manager;1"].getService(Ci.nsIUpdateManager);
        update = (await um.getReadyUpdate()) || (await um.getDownloadingUpdate());
      } catch (e) {}
      if (!AppMenuNotifications.notifications.includes(n)) {
        return; // replaced while the update was being read
      }
      const k = KINDS[n.id];
      this.showUpdate({
        id: n.id + (update?.buildID || ""),
        ...k,
        detail: this.describeUpdate(update?.displayVersion, update?.appVersion),
        action: () => AppMenuNotifications.callMainAction(window, n, false),
      });
    };
    const observer = () => refresh().catch(e => console.error("Arcla: update card", e));
    Services.obs.addObserver(observer, "appMenu-notifications");
    window.addEventListener("unload", () => Services.obs.removeObserver(observer, "appMenu-notifications"), { once: true });
    observer();
  },

  /* A test's feed (http only to this computer), or null. */
  updateFeed() {
    const url = Services.prefs.getStringPref(this.PREF_UPDATE_FEED, "");
    return /^(https:\/\/|http:\/\/(127\.0\.0\.1|localhost)(:\d+)?\/)/.test(url) ? url : null;
  },

  watchOwnUpdates() {
    const feed = this.updateFeed();
    // Only Arcla's own builds check (not a preview copy made from stock Firefox), and not when a
    // policy turns updates off, unless a test gave its own feed.
    if (!feed && (!Services.prefs.getStringPref("arcla.version", "") || !Services.policies.isAllowed("appUpdate"))) {
      return;
    }
    const refresh = () => {
      let offer = null;
      try {
        offer = JSON.parse(Services.prefs.getStringPref(this.PREF_UPDATE_OFFER, "null"));
      } catch (e) {}
      if (!this.validOffer(offer) || !this.isNewer(offer)) {
        this.showUpdate(null);
        return;
      }
      this.showUpdate({
        id: offer.build,
        kind: "download",
        title: "New Arcla version",
        // The release a build without the updater is offered has it: one install by hand, then no more.
        detail: `${this.describeUpdate(offer.version, offer.firefox)}. Install this one by hand; after it, Arcla updates itself.`,
        go: "Download",
        action: () => openTrustedLinkIn(offer.url, "tab"),
      });
    };
    const check = () => this.checkOwnUpdates(feed || this.UPDATE_FEED).catch(e => console.error("Arcla: update check", e));
    Services.prefs.addObserver(this.PREF_UPDATE_OFFER, refresh);
    const first = setTimeout(check, feed ? 1000 : 15000);
    const timer = setInterval(check, 3600 * 1000);
    window.addEventListener(
      "unload",
      () => {
        Services.prefs.removeObserver(this.PREF_UPDATE_OFFER, refresh);
        clearTimeout(first);
        clearInterval(timer);
      },
      { once: true }
    );
    refresh();
  },

  /* Reads the feed once after each start, then about every hour, whichever window gets there first.
   * A failed read is tried again on the next hourly tick. */
  async checkOwnUpdates(feed) {
    const now = Math.floor(Date.now() / 1000);
    const last = Services.prefs.getIntPref(this.PREF_UPDATE_CHECKED, 0);
    const recent = last <= now && last >= this.appStarted() && now - last < this.UPDATE_EVERY - this.UPDATE_EARLY;
    // Windows restored together all get here at once; the first one reads for all.
    const reading = Services.prefs.getIntPref(this.PREF_UPDATE_READING, 0);
    if (recent || this._updateChecking || (reading <= now && now - reading < 60)) {
      return;
    }
    this._updateChecking = true;
    Services.prefs.setIntPref(this.PREF_UPDATE_READING, now);
    let text = "";
    try {
      const res = await fetch(feed, { cache: "no-store", credentials: "omit" });
      text = res.ok ? await res.text() : "";
    } finally {
      this._updateChecking = false;
      Services.prefs.clearUserPref(this.PREF_UPDATE_READING);
    }
    if (!text || text.length > 65536) {
      return;
    }
    Services.prefs.setIntPref(this.PREF_UPDATE_CHECKED, now);
    const u = new DOMParser().parseFromString(text, "text/xml").querySelector("updates > update");
    const offer = u && {
      version: u.getAttribute("displayVersion"),
      firefox: u.getAttribute("appVersion"),
      build: u.getAttribute("buildID"),
      url: u.getAttribute("detailsURL"),
    };
    if (this.validOffer(offer)) {
      Services.prefs.setStringPref(this.PREF_UPDATE_OFFER, JSON.stringify(offer));
    }
  },

  validOffer(o) {
    return (
      !!o &&
      /^\d+\.\d+\.\d+$/.test(o.version) &&
      /^\d+\.\d+(\.\d+)?$/.test(o.firefox) &&
      /^\d{14}$/.test(o.build) &&
      this.UPDATE_PAGE.test(o.url)
    );
  },

  /* Newer Firefox, or the same Firefox built later (an Arcla-only release). */
  isNewer(o) {
    const c = Services.vc.compare(o.firefox, Services.appinfo.version);
    return c > 0 || (c == 0 && o.build > Services.appinfo.appBuildID);
  },

  /* ---------- Mini player (issue #83; docs/firefox-design.md, "Mini player") ----------
   * A tab that plays sound and is not on screen gets a card at the bottom of the sidebar, above the
   * update card: the page's title and artwork or icon, play/pause, previous/next when the page has
   * them, mute, and a click that goes back to the tab. Everything goes through Firefox's media
   * controller for the tab, as media keys do; nothing runs in the page. A tab whose video is in
   * Picture-in-Picture has that window instead. */
  MINI_WAIT: 400, // ms after leaving a tab, so a video going to Picture-in-Picture does not flash a player
  MINI_ART_MAX: 1 << 20,
  MINI_EVENTS: ["activated", "deactivated", "metadatachange", "playbackstatechange", "supportedkeyschange"],

  setUpMiniPlayer() {
    const el = this.el.bind(this);
    const button = (cls, title, act) =>
      el("button", {
        class: "arcla-mini-btn " + cls,
        title,
        onclick: e => {
          e.stopPropagation();
          act();
        },
      });
    this.miniArt = el("img", { class: "art", alt: "" });
    this.miniTitle = el("span", { class: "title" });
    this.miniSub = el("span", { class: "sub" });
    this.miniPrev = button("prev", "Previous", () => this.miniCall("prevTrack"));
    this.miniPlay = button("play", "Pause", () => this.miniCall(this.miniController?.isPlaying ? "pause" : "play"));
    this.miniNext = button("next", "Next", () => this.miniCall("nextTrack"));
    this.miniMute = button("mute", "Mute", () => this.miniTab?.toggleMuteAudio());
    // The card takes a click anywhere off its buttons; its picture and title are also a button, for the keyboard.
    this.miniPlayer = el(
      "div",
      { id: "arcla-miniplayer", hidden: "true", title: "Go to the tab", onclick: () => this.miniGo() },
      el("button", { class: "info" }, this.miniArt, el("div", { class: "text" }, this.miniTitle, this.miniSub)),
      el("div", { class: "controls" }, this.miniPrev, this.miniPlay, this.miniNext, this.miniMute)
    );
    this.updateCard.before(this.miniPlayer);

    this.miniStarted = new WeakMap(); // tab -> when it last began to sound
    this._miniOnEvent = e => (e.type == "deactivated" || e.type == "activated" ? this.miniRefresh() : this.miniRender());
    const container = gBrowser.tabContainer;
    container.addEventListener("TabAttrModified", e => {
      const changed = e.detail?.changed || [];
      if (changed.includes("soundplaying") && e.target.hasAttribute("soundplaying")) {
        this.miniStarted.set(e.target, Date.now());
      }
      if (["soundplaying", "pictureinpicture", "muted", "label", "image"].some(a => changed.includes(a))) {
        this.miniRefresh();
      }
    });
    container.addEventListener("TabSelect", () => {
      this._miniHold = Date.now() + this.MINI_WAIT;
      this.miniRefresh();
    });
    container.addEventListener("TabClose", () => setTimeout(() => this.miniRefresh(), 0));
    window.addEventListener("unload", () => this.miniShow(null), { once: true });
  },

  /* The tab to show, or null: Firefox can control its media and it is not on screen. Of two, the one that
   * began to sound last. */
  miniCandidate() {
    let best = null;
    let bestAt = -1;
    for (const tab of this.miniCandidates()) {
      const at = this.miniStarted.get(tab) ?? 0;
      if (at > bestAt) {
        best = tab;
        bestAt = at;
      }
    }
    return best;
  },

  /* Every tab that could have the player. */
  miniCandidates() {
    const here = gBrowser.selectedTab;
    // The selected tab, the other half of its split, and the page a Peek is drawn over.
    const onScreen = new Set([here, ...(here?.splitview?.tabs || []), this.isPeek(here) ? here._arclaPeekFrom : null]);
    const found = new Set();
    for (const tab of gBrowser.tabs) {
      if (tab.closing || !tab.linkedPanel || onScreen.has(tab) || tab.hasAttribute("pictureinpicture")) {
        continue;
      }
      if (tab.linkedBrowser?.browsingContext?.mediaController?.isActive) {
        found.add(tab);
      }
    }
    return found;
  },

  miniRefresh() {
    clearTimeout(this._miniTimer);
    if (!this.miniPlayer) {
      return;
    }
    const tab = this.miniCandidate();
    const wait = (this._miniHold || 0) - Date.now();
    if (tab && tab != this.miniTab && wait > 0) {
      // A tab just left waits; a player still right for its tab stays meanwhile, so nothing blinks.
      if (this.miniTab && !this.miniCandidates().has(this.miniTab)) {
        this.miniShow(null);
      }
      this._miniTimer = setTimeout(() => this.miniRefresh(), wait);
      return;
    }
    this.miniShow(tab);
  },

  miniShow(tab) {
    const mc = tab?.linkedBrowser.browsingContext?.mediaController || null;
    if (mc != this.miniController) {
      for (const type of this.MINI_EVENTS) {
        try {
          this.miniController?.removeEventListener(type, this._miniOnEvent);
        } catch (e) {} // a controller whose browsing context is gone
        mc?.addEventListener(type, this._miniOnEvent);
      }
      this.miniController = mc;
    }
    this.miniTab = tab;
    this.miniPlayer.toggleAttribute("hidden", !tab);
    if (tab) {
      this.miniRender();
    } else {
      this.miniSetArt(null);
    }
  },

  miniRender() {
    const tab = this.miniTab;
    const mc = this.miniController;
    if (!tab || !mc) {
      return;
    }
    let meta = {};
    try {
      meta = mc.getMetadata() || {};
    } catch (e) {} // no metadata
    let site = "";
    try {
      site = tab.linkedBrowser.currentURI.displayHost.replace(/^www\./, "");
    } catch (e) {} // an address without a host
    this.miniTitle.textContent = meta.title || tab.label;
    this.miniSub.textContent = [meta.artist, site].filter(Boolean).join(" · ");
    const playing = mc.isPlaying;
    this.miniPlay.toggleAttribute("playing", playing);
    this.miniPlay.title = playing ? "Pause" : "Play";
    const keys = mc.supportedKeys || [];
    this.miniPrev.hidden = !keys.includes("previoustrack");
    this.miniNext.hidden = !keys.includes("nexttrack");
    this.miniMute.toggleAttribute("muted", tab.muted);
    this.miniMute.title = tab.muted ? "Unmute" : "Mute";
    this.miniPlayer.setAttribute("aria-label", `${playing ? "Playing" : "Paused"} in another tab: ${this.miniTitle.textContent}`);
    this.miniSetArt(tab, meta.artwork);
  },

  miniCall(what) {
    try {
      const mc = this.miniController;
      if (what == "pause") {
        mc?.pause("user"); // Firefox 161 asks why; "user" is the media key's reason
      } else {
        mc?.[what]();
      }
    } catch (e) {
      console.error("Arcla: mini player", what, e);
    }
  },

  miniGo() {
    if (this.miniTab && !this.miniTab.closing) {
      gBrowser.selectedTab = this.miniTab; // onTabSelect goes to its space
    }
  },

  /* The Media Session's largest picture, else the tab's icon. */
  miniSetArt(tab, artwork) {
    const size = a => Math.max(0, ...String(a.sizes || "").split(/\s+/).map(s => parseInt(s, 10) || 0));
    const pick = (artwork || []).filter(a => /^(https?|data):/i.test(a.src || "")).sort((a, b) => size(b) - size(a))[0];
    const icon = tab ? tab.getAttribute("image") || "chrome://global/skin/icons/defaultFavicon.svg" : "";
    const key = tab ? (pick ? "art:" + pick.src : "icon:" + icon) : "";
    if (key == this._miniArtKey) {
      return;
    }
    this._miniArtKey = key;
    if (this._miniArtUrl) {
      URL.revokeObjectURL(this._miniArtUrl);
      this._miniArtUrl = null;
    }
    if (icon) {
      this.miniArt.src = icon;
    } else {
      this.miniArt.removeAttribute("src");
    }
    this.miniArt.toggleAttribute("artwork", false);
    if (!pick) {
      this._miniArtChannel?.cancel(Cr.NS_BINDING_ABORTED);
      return;
    }
    this.miniLoadArt(tab.linkedBrowser, pick.src).then(
      url => {
        if (this._miniArtKey != key) {
          URL.revokeObjectURL(url);
          return;
        }
        this._miniArtUrl = url;
        this.miniArt.src = url;
        this.miniArt.toggleAttribute("artwork", true);
      },
      () => {} // the icon stays
    );
  },

  /* The picture is fetched without cookies or sign-ins (a principal of no site, in the tab's own container), so
   * a page cannot send a request with any site's cookies through it. At most 1 MB is read, and the load is cut
   * off past that or when another picture is wanted. A picture on this computer or the local network is
   * fetched only for a page on that same address. */
  miniLoadArt(browser, src) {
    this._miniArtChannel?.cancel(Cr.NS_BINDING_ABORTED);
    this._miniArtChannel = null;
    const { NetUtil } = ChromeUtils.importESModule("resource://gre/modules/NetUtil.sys.mjs");
    const uri = Services.io.newURI(src);
    if (uri.schemeIs("http") || uri.schemeIs("https")) {
      let pageHost = "";
      try {
        pageHost = browser.currentURI.host;
      } catch (e) {} // a page without a host
      const local = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|0\.|::1$|::ffff:|f[cd][0-9a-f]{2}:|fe80:)/i;
      if (local.test(uri.host) && uri.host != pageHost) {
        return Promise.reject(new Error("a local address"));
      }
    }
    const channel = NetUtil.newChannel({
      uri,
      loadingPrincipal: Services.scriptSecurityManager.createNullPrincipal(browser.contentPrincipal.originAttributes),
      securityFlags: Ci.nsILoadInfo.SEC_ALLOW_CROSS_ORIGIN_SEC_CONTEXT_IS_NULL,
      contentPolicyType: Ci.nsIContentPolicy.TYPE_INTERNAL_IMAGE,
    });
    channel.loadFlags |= Ci.nsIRequest.LOAD_ANONYMOUS;
    this._miniArtChannel = channel;
    const max = this.MINI_ART_MAX;
    return new Promise((resolve, reject) => {
      const chunks = [];
      let size = 0;
      let type = "";
      channel.asyncOpen({
        QueryInterface: ChromeUtils.generateQI(["nsIStreamListener", "nsIRequestObserver"]),
        onStartRequest(request) {
          type = channel.contentType;
          if (!/^image\//.test(type) || channel.contentLength > max) {
            request.cancel(Cr.NS_BINDING_ABORTED);
          }
        },
        onDataAvailable(request, stream, offset, count) {
          const input = Cc["@mozilla.org/binaryinputstream;1"].createInstance(Ci.nsIBinaryInputStream);
          input.setInputStream(stream);
          const bytes = input.readByteArray(count); // read even when not kept: the channel wants it read
          size += count;
          if (size > max) {
            request.cancel(Cr.NS_BINDING_ABORTED);
          } else {
            chunks.push(new Uint8Array(bytes));
          }
        },
        onStopRequest: (request, status) => {
          if (this._miniArtChannel == channel) {
            this._miniArtChannel = null;
          }
          if (Components.isSuccessCode(status) && size > 0 && size <= max && /^image\//.test(type)) {
            resolve(URL.createObjectURL(new Blob(chunks, { type })));
          } else {
            reject(new Error("not an image to show"));
          }
        },
      });
    });
  },

  /* ---------- About (issue #62) ----------
   *
   * Firefox's About window shows the app's version, which in Arcla is Firefox's (such as 161.0.1) and has to
   * stay that: websites, add-ons and the updater go by it. What people are shown is Arcla's own version
   * (firefox/VERSION, which a build carries as the locked pref arcla.version), with Firefox's on the
   * line below as "Based on Firefox 161.0.1". A preview copy made from stock Firefox has no Arcla version
   * and keeps Firefox's line. The window is Firefox's own and is changed after it has filled itself in. */
  ABOUT_WINDOW: "chrome://browser/content/aboutDialog.xhtml",

  setUpAbout() {
    const opened = win => win.addEventListener("load", () => this.showVersionInAbout(win), { once: true });
    Services.obs.addObserver(opened, "domwindowopened");
    window.addEventListener("unload", () => Services.obs.removeObserver(opened, "domwindowopened"), { once: true });
  },

  showVersionInAbout(win) {
    const doc = win.document;
    const arcla = Services.prefs.getStringPref("arcla.version", "");
    // Every browser window watches for the About window; the first one there changes it.
    if (doc.documentURI != this.ABOUT_WINDOW || !/^\d+\.\d+\.\d+$/.test(arcla) || doc.documentElement.hasAttribute("arcla-version")) {
      return;
    }
    const version = doc.getElementById("version");
    // The same line as Firefox's, "161.0.1 (64-bit)", with Arcla's version in it.
    const { id, args } = version ? doc.l10n.getAttributes(version) : {};
    if (!id) {
      return; // not the window Firefox 161 makes: leave it as it is
    }
    doc.documentElement.setAttribute("arcla-version", arcla);
    doc.l10n.setAttributes(version, id, { ...args, version: arcla });
    // Its own line under the version's row (the version shares a row with Firefox's "What's new").
    // The two go into one box in the row's place: where Firefox's updater is built in, the row is one
    // of exactly three in a grid, and a fourth would be drawn over the next.
    const based = doc.createXULElement("label");
    based.id = "arcla-based-on";
    based.className = "text-blurb";
    based.setAttribute("value", `Based on Firefox ${Services.appinfo.version}`);
    const row = version.closest("hbox") || version;
    const box = doc.createXULElement("vbox");
    row.replaceWith(box);
    box.append(row, based);
  },

  /* ---------- Peek (agreed 2026-12-02; drawing: docs/firefox/20-peek.png) ----------
   *
   * A link opened in Peek is a real tab, selected, but not listed in the sidebar: its page is drawn as
   * a card over a still picture of the tab it came from, which stays lit in the sidebar. Being a tab,
   * it has Back, Forward and the address pill, and "Open as tab" only has to list it: nothing reloads.
   * It opens by Firefox's own means (openLinkIn, the browser window's new-tab handler), so the link is
   * loaded with the page's principal, referrer and container exactly as a new tab would be. */
  TAB_PEEK: "arcla-peek",
  // Links to other sites in pinned tabs and favorites: in Peek (true, the default) or in a new tab.
  // The sidebar's right-click menu sets it. Shift+click opens a Peek either way.
  PREF_PEEK_PINNED: "arcla.peek.pinnedLinks",
  PEEK_OUT_MS: 140,
  PEEK_GROW_MS: 200,

  setUpPeek() {
    // Shift+click on a link in a page: Firefox would open a new window. Only a click in a page passes
    // the page's browser along (ClickHandlerParent); menus, bookmarks and the address bar do not.
    const openLinkIn = window.openLinkIn;
    window.openLinkIn = (url, where, params) => {
      const from = params?.openerBrowser;
      if (where == "window" && from && gBrowser.getTabForBrowser(from)) {
        return this.openPeek(from, () => openLinkIn(url, "tab", { ...params, inBackground: false, relatedToCurrent: true }));
      }
      return openLinkIn(url, where, params);
    };

    // A link in a favorite or a pinned row that leads to another site. Firefox already sends those to a
    // new tab for its pinned tabs (nsDocShell::ShouldOpenInBlankTarget, "app tabs"); Arcla's pinned rows
    // are marked the same way (markAppTab). The new tab is asked of the window's browserDOMWindow, which
    // scripts only see through XPConnect: its class (one for all windows) is wrapped, once, and each
    // window's Arcla decides for its own tabs.
    try {
      const { BrowserDOMWindow } = ChromeUtils.importESModule("resource:///modules/BrowserDOMWindow.sys.mjs");
      const proto = BrowserDOMWindow.prototype;
      if (!proto.arclaPeek) {
        proto.arclaPeek = true;
        for (const name of ["openURIInFrame", "createContentWindowInFrame"]) {
          const original = proto[name];
          proto[name] = function (uri, params, where, flags, frameName) {
            const open = () => original.call(this, uri, params, where, flags, frameName);
            const arcla = this.win?.Arcla;
            if (arcla?._ready && where == Ci.nsIBrowserDOMWindow.OPEN_NEWTAB && !(flags & Ci.nsIBrowserDOMWindow.OPEN_EXTERNAL)) {
              const from = params?.openerBrowser;
              if (from?.ownerDocument == this.win.document && arcla.peeksLink(from, uri)) {
                return arcla.openPeek(from, open);
              }
            }
            return open();
          };
        }
      }
    } catch (ex) {
      console.error(ex);
    }
    for (const tab of gBrowser.tabs) {
      this.markAppTab(tab);
    }
    const container = gBrowser.tabContainer;
    // (Firefox marks a page's browser afresh, as a pinned tab or not, each time it puts one in.)
    // (TabGrouped and TabUngrouped come from the folder, with the tab as their detail.)
    for (const type of ["TabBrowserInserted", "SSTabRestored", "TabGrouped", "TabUngrouped", "TabPinned", "TabUnpinned"]) {
      container.addEventListener(type, e => this.markAppTab(e.target.localName == "tab-group" ? e.detail : e.target));
    }
    gBrowser.addTabsProgressListener({
      onLocationChange: (browser, webProgress) => {
        const tab = gBrowser.getTabForBrowser(browser);
        if (!webProgress.isTopLevel || !tab) {
          return;
        }
        this.markAppTab(tab);
        if (tab == this.peekTab()) {
          this.fillPeekBar();
        }
      },
    });
    container.addEventListener("TabAttrModified", e => {
      if (e.target == this.peekTab() && e.detail.changed.some(a => a == "image" || a == "label")) {
        this.fillPeekBar();
      }
    });

    // Anything else brought up closes the Peek: a row picked in the sidebar, another Peek, a tab
    // opened from inside it.
    container.addEventListener("TabSelect", e => {
      const previous = e.detail?.previousTab;
      // A moment later: when the Peek is itself being closed, Firefox brings up the next tab before it
      // marks the Peek as closing.
      if (previous?.hasAttribute(this.TAB_PEEK)) {
        Promise.resolve().then(() => {
          if (previous.isConnected && !previous.closing && !previous.selected && previous.hasAttribute(this.TAB_PEEK)) {
            gBrowser.removeTab(previous, { animate: false });
          }
        });
      }
      this.showPeek();
    });
    container.addEventListener("TabClose", e => {
      if (e.target.hasAttribute(this.TAB_PEEK)) {
        Promise.resolve().then(() => this.showPeek());
      }
    });

    const tabbox = document.getElementById("tabbrowser-tabbox");
    const button = (id, label, act) =>
      this.el("button", { id, class: "arcla-peek-button", title: label, "aria-label": label, onclick: e => { e.stopPropagation(); act(); } });
    this.peekSite = this.el("span", { class: "arcla-peek-site" });
    this.peekPath = this.el("span", { class: "arcla-peek-path" });
    this.peekIcon = this.el("span", { class: "arcla-peek-icon" });
    this.peekBar = this.el(
      "div",
      { id: "arcla-peek-bar" },
      this.peekIcon,
      this.el("span", { class: "arcla-peek-address" }, this.peekSite, this.peekPath),
      button("arcla-peek-split", "Open in split view", () => this.keepPeek(true)),
      button("arcla-peek-expand", "Open as tab", () => this.keepPeek(false)),
      button("arcla-peek-close", "Close", () => this.closePeek())
    );
    this.peekPicture = this.el("canvas", { id: "arcla-peek-picture" });
    this.peekBack = this.el("div", { id: "arcla-peek-back", onclick: () => this.closePeek() }, this.peekPicture);
    this.peekCard = this.el("div", { id: "arcla-peek-card" });
    tabbox.prepend(this.peekBack, this.peekCard);
    tabbox.append(this.peekBar);

    window.addEventListener("keydown", e => this.onPeekKey(e));
  },

  /* A Peek's own tab: a real tab, but no row of the sidebar. Whatever counts or places rows leaves it out. */
  isPeek(tab) {
    return !!tab?.hasAttribute?.(this.TAB_PEEK);
  },

  /* The tab shown in Peek, if any. */
  peekTab() {
    const tab = gBrowser.selectedTab;
    return tab?.hasAttribute(this.TAB_PEEK) && !tab.closing ? tab : null;
  },

  /* A favorite, or a row above the line (pinned or in a folder), whose new tab for this address opens in
   * Peek: one to another site. Firefox only sends a link of these tabs to a new tab when it leads
   * elsewhere, but a link the page itself marks for a new tab comes here too; one to the same site stays a tab.
   * With the setting on "a new tab" none does: the tab Firefox makes for the link stays a tab, at the top
   * of the list below the line (topPlace). Ctrl+click and a middle click never come here: Firefox opens
   * their tab from the click itself (openLinkIn), not as the page's new window. */
  peeksLink(browser, uri) {
    if (!Services.prefs.getBoolPref(this.PREF_PEEK_PINNED, true)) {
      return false;
    }
    const tab = browser && gBrowser.getTabForBrowser(browser);
    if (!tab || !(tab.pinned || this.isRowPinned(tab)) || tab.hasAttribute(this.TAB_PEEK)) {
      return false;
    }
    if (!uri) {
      return true; // a page that keeps hold of the window it opens; its address comes later
    }
    const host = u => {
      try {
        return u.host.replace(/^www\./, "");
      } catch (ex) {
        return "";
      }
    };
    return !!host(uri) && host(uri) != host(browser.currentURI);
  },

  /* Firefox's "app tab" mark, which makes a page send links to other sites to a new tab: on favorites
   * (Firefox's own pinned tabs) and on Arcla's rows above the line. */
  markAppTab(tab) {
    const bc = tab?.linkedBrowser?.browsingContext;
    if (!bc || tab.closing) {
      return;
    }
    // (Not a Peek, even one Firefox has put in the folder of the tab it came from: its links stay in it.)
    const on = !tab.hasAttribute(this.TAB_PEEK) && (tab.pinned || this.isRowPinned(tab));
    if (bc.isAppTab != on) {
      bc.isAppTab = on;
    }
  },

  /* Opens a Peek over the tab of `fromBrowser`, by `open`, which makes a tab the way Firefox would.
   * From inside a Peek the new one takes its place, over the same tab. */
  openPeek(fromBrowser, open) {
    let from = gBrowser.getTabForBrowser(fromBrowser);
    if (from?.hasAttribute(this.TAB_PEEK)) {
      from = from._arclaPeekFrom || from;
    }
    // A still picture of the page it opens over, taken while that page is still on screen. (A Peek that
    // replaces another keeps the picture it has.)
    if (!this.peekTab()) {
      this.takePeekPicture(from);
    }
    let made = null;
    const mark = e => {
      made = e.target;
      made.setAttribute(this.TAB_PEEK, "");
      made._arclaPeekFrom = from;
    };
    // (Before Arcla's own TabOpen handlers, which file the tab in the sidebar.)
    gBrowser.tabContainer.addEventListener("TabOpen", mark, { capture: true, once: true });
    let result;
    // (A Peek is not a new row at the top of the list: see topPlace.)
    this._peekOpening = true;
    try {
      result = open();
    } finally {
      this._peekOpening = false;
      gBrowser.tabContainer.removeEventListener("TabOpen", mark, { capture: true });
    }
    if (made && !made.closing) {
      made.owner = from; // closing it goes back there
      this.setSpace(made, from.pinned ? this.activeId : this.spaceOf(from));
      if (gBrowser.selectedTab != made) {
        gBrowser.selectedTab = made;
      }
      this.showPeek({ opening: true });
    }
    return result;
  },

  async takePeekPicture(tab) {
    const canvas = this.peekPicture;
    const browser = tab?.linkedBrowser;
    const ticket = (this._peekPictureTicket = (this._peekPictureTicket || 0) + 1);
    canvas.width = canvas.height = 0;
    try {
      const wg = browser?.browsingContext?.currentWindowGlobal;
      if (!wg) {
        return;
      }
      const image = await wg.drawSnapshot(null, window.devicePixelRatio, "white");
      if (ticket != this._peekPictureTicket) {
        return;
      }
      canvas.width = image.width;
      canvas.height = image.height;
      canvas.getContext("2d").drawImage(image, 0, 0);
      image.close?.();
    } catch (ex) {
      // No picture (a page that has not drawn yet, or one that is gone): the dimmed window colour shows.
    }
  },

  /* Draws the window for the tab on screen: as a Peek or not. */
  showPeek({ opening = false } = {}) {
    const root = document.documentElement;
    const peek = this.peekTab();
    for (const tab of document.querySelectorAll(".tabbrowser-tab[arcla-peek-from]")) {
      if (tab != peek?._arclaPeekFrom) {
        tab.removeAttribute("arcla-peek-from");
      }
    }
    if (!peek) {
      root.removeAttribute("arcla-peek");
      root.removeAttribute("arcla-peek-closing");
      this._peekPictureTicket = (this._peekPictureTicket || 0) + 1;
      this.peekPicture.width = this.peekPicture.height = 0;
      return;
    }
    peek._arclaPeekFrom?.setAttribute("arcla-peek-from", "");
    root.setAttribute("arcla-peek", opening ? "opening" : "open");
    root.removeAttribute("arcla-peek-closing");
    if (opening) {
      clearTimeout(this._peekOpened);
      this._peekOpened = setTimeout(() => root.getAttribute("arcla-peek") == "opening" && root.setAttribute("arcla-peek", "open"), 400);
    }
    this.peekBar.querySelector("#arcla-peek-split").hidden = !this.canSplit(peek._arclaPeekFrom);
    this.fillPeekBar();
  },

  fillPeekBar() {
    const peek = this.peekTab();
    if (!peek) {
      return;
    }
    let site = "";
    let rest = "";
    try {
      const uri = peek.linkedBrowser.currentURI;
      if (/^https?$/.test(uri.scheme)) {
        site = uri.host.replace(/^www\./, "");
        rest = uri.pathQueryRef == "/" ? "" : uri.pathQueryRef;
      } else {
        site = uri.spec;
      }
    } catch (ex) {}
    this.peekSite.textContent = site;
    this.peekPath.textContent = rest;
    this.peekIcon.replaceChildren(this.iconOf(peek));
  },

  /* Esc closes it; Ctrl+Enter keeps it as a tab (or the keys chosen in the shortcut editor). Not while typing in the sidebar, and a key the page
   * used itself (to close its own box, say) stays the page's: for a page, only Firefox's second look at
   * a key the page has finished with counts. */
  onPeekKey(e) {
    if (!this.peekTab() || e.defaultPrevented || document.documentElement.hasAttribute("inDOMFullscreen")) {
      return;
    }
    // The keys are in SHORTCUTS (peekClose, peekKeep) and can be changed in the shortcut editor.
    if (this._recordingShortcut) {
      return;
    }
    const close = this.shortcutMatches(e, this.keysFor("peekClose"));
    const keep = this.shortcutMatches(e, this.keysFor("peekKeep"));
    if (!close && !keep) {
      return;
    }
    const browser = gBrowser.selectedBrowser;
    if (e.target == browser && browser.isRemoteBrowser) {
      // Firefox sees a key before the page does. Ask for it back once the page is done with it: it only
      // comes back if the page left it alone.
      if (!e.isReplyEventFromRemoteContent) {
        if (!e.isWaitingReplyFromRemoteContent) {
          e.requestReplyFromRemoteContent();
        }
        return;
      }
    } else if (e.target.closest?.("#sidebar-box, #navigator-toolbox, input, textarea, panel, menupopup")) {
      return;
    }
    if (close) {
      this.closePeek();
    } else {
      this.keepPeek(false);
    }
    e.preventDefault();
    e.stopPropagation();
  },

  /* Shrinks the Peek away and closes it; the tab it was over comes back. */
  closePeek() {
    const peek = this.peekTab();
    const root = document.documentElement;
    if (!peek || root.hasAttribute("arcla-peek-closing")) {
      return;
    }
    root.setAttribute("arcla-peek-closing", "true");
    setTimeout(() => {
      root.removeAttribute("arcla-peek-closing");
      if (peek.isConnected && !peek.closing && peek.hasAttribute(this.TAB_PEEK)) {
        const from = peek._arclaPeekFrom;
        if (from?.isConnected && !from.closing) {
          gBrowser.selectedTab = from; // which closes it (TabSelect)
        }
        if (peek.isConnected && !peek.closing) {
          gBrowser.removeTab(peek, { animate: false });
        }
      }
    }, this.PEEK_OUT_MS);
  },

  /* Keeps the Peek: as a row right under the tab it was over, or with that tab as a split view. */
  keepPeek(split) {
    const peek = this.peekTab();
    if (!peek) {
      return;
    }
    const from = peek._arclaPeekFrom;
    const root = document.documentElement;
    root.setAttribute("arcla-peek-grow", "true");
    setTimeout(() => root.removeAttribute("arcla-peek-grow"), this.PEEK_GROW_MS + 50);
    peek.removeAttribute(this.TAB_PEEK);
    delete peek._arclaPeekFrom;
    this.showPeek();
    // Under the tab it came from, in its place: pinned row, folder or the list below the line. A favorite
    // has no place in the list: the tab goes to the top of the list below the line.
    // (Under a split view Firefox has already put it right after the split; a move next to one of its
    // halves would aim inside it.)
    if (from?.isConnected && !from.pinned && !from.closing) {
      if (!from.splitview && from.nextElementSibling != peek) {
        gBrowser.moveTabAfter(peek, from);
      }
      if (from.group && peek.group != from.group) {
        gBrowser.moveTabToExistingGroup?.(peek, from.group);
      }
      if (!from.group && this.isRowPinned(from) != this.isRowPinned(peek)) {
        this.markPinned(peek, this.isRowPinned(from));
      }
    }
    this.markAppTab(peek);
    this.onTabSelect(peek);
    if (split && this.canSplit(from) && this.canSplit(peek)) {
      gBrowser.addTabSplitView([from, peek], { insertBefore: from });
      gBrowser.selectedTab = peek;
    }
    this.scheduleApply();
  },

  /* ---------- Swipe between spaces ----------
   * Two fingers sideways on the sidebar's touchpad move the space's header and tabs with them, and the
   * name of the space they lead to slides in beside. Let go past a third of the sidebar, or with a
   * flick, and that space opens; otherwise it springs back. There is no space before the first or after
   * the last: the list only gives a little there. Favorites and the address pill stay put. Sideways
   * scrolling is all that is read (wheel events, as a touchpad sends them); up and down still scroll
   * the list, and a swipe over the page still goes back and forward. */

  SWIPE_END_MS: 140, // no event for this long: the fingers have left the touchpad
  SWIPE_FLICK: 0.6, // pixels per millisecond
  SWIPE_FLICK_MIN: 24, // pixels: a flick shorter than this is a nudge, not a swipe

  setUpSwipe() {
    const area = document.getElementById("sidebar-container");
    const tabs = document.getElementById("tabbrowser-tabs");
    const clip = this.el("div", { id: "arcla-swipe-clip" }, this.el("div", { id: "arcla-swipe-ghost" }));
    document.body.append(clip);
    const ghost = clip.firstChild;
    let swipe = null; // { dx, target, width, velocity, at }
    let endTimer = 0;
    let quietUntil = 0; // the rest of a gesture that has already switched (a touchpad's coasting)

    const show = () => {
      const { dx, target, width } = swipe;
      // With a space that way the list follows the fingers; without one it only gives a little.
      const x = target ? Math.max(-width, Math.min(width, dx)) : dx / (1 + Math.abs(dx) / 60);
      tabs.setAttribute("arcla-swiping", "true");
      tabs.style.setProperty("--arcla-swipe-x", `${x}px`);
      tabs.style.setProperty("--arcla-swipe-fade", String(1 - 0.7 * Math.min(1, Math.abs(x) / width)));
      clip.toggleAttribute("shown", !!target);
      if (target) {
        const head = this.spaceHead.getBoundingClientRect();
        const box = area.getBoundingClientRect();
        Object.assign(clip.style, { left: `${box.left}px`, top: `${head.top}px`, width: `${box.width}px`, height: `${head.height}px` });
        ghost.textContent = (target.icon ? target.icon + " " : "") + target.name;
        ghost.style.paddingInlineStart = `${head.left - box.left + 10}px`;
        ghost.style.transform = `translateX(${(x < 0 ? width : -width) + x}px)`;
        ghost.style.opacity = String(Math.min(1, (1.5 * Math.abs(x)) / width));
      }
    };
    const finish = () => {
      clearTimeout(endTimer);
      if (!swipe) {
        return;
      }
      const { dx, target, width, velocity } = swipe;
      swipe = null;
      clip.removeAttribute("shown");
      const flick =
        Math.abs(dx) > this.SWIPE_FLICK_MIN && Math.abs(velocity) > this.SWIPE_FLICK && Math.sign(velocity) == Math.sign(dx);
      if (target && (Math.abs(dx) > width / 3 || flick)) {
        quietUntil = Date.now() + 300;
        tabs.removeAttribute("arcla-swiping");
        tabs.style.removeProperty("--arcla-swipe-x");
        tabs.style.removeProperty("--arcla-swipe-fade");
        this.switchSpace(target.id); // slides the new space in from the side the fingers went
        return;
      }
      // Spring back.
      tabs.setAttribute("arcla-swiping", "back");
      tabs.style.setProperty("--arcla-swipe-x", "0px");
      tabs.style.setProperty("--arcla-swipe-fade", "1");
      setTimeout(() => {
        if (!swipe) {
          tabs.removeAttribute("arcla-swiping");
        }
      }, 240);
    };

    area.addEventListener(
      "wheel",
      e => {
        if (e.ctrlKey || e.metaKey) {
          return; // zoom
        }
        const scale = e.deltaMode == WheelEvent.DOM_DELTA_LINE ? 30 : e.deltaMode == WheelEvent.DOM_DELTA_PAGE ? 300 : 1;
        const deltaX = e.deltaX * scale;
        if (!swipe) {
          if (Math.abs(deltaX) <= Math.abs(e.deltaY * scale) || !deltaX) {
            return; // up and down: the list scrolls as usual
          }
          if (Date.now() < quietUntil) {
            quietUntil = Date.now() + 300;
            e.preventDefault();
            return;
          }
          const width = area.getBoundingClientRect().width || 240;
          swipe = { dx: 0, target: null, width, velocity: 0, at: null };
        }
        e.preventDefault();
        e.stopPropagation();
        // The speed is measured between events: the first one has nothing before it.
        if (swipe.at != null) {
          const dt = Math.max(1, e.timeStamp - swipe.at);
          swipe.velocity = 0.7 * swipe.velocity + 0.3 * (-deltaX / dt);
        }
        swipe.at = e.timeStamp;
        // Natural scrolling: fingers moving left send a positive deltaX, and the list moves left with them.
        swipe.dx -= deltaX;
        const i = this.spaces.findIndex(s => s.id == this.activeId);
        swipe.target = swipe.dx < 0 ? this.spaces[i + 1] : swipe.dx > 0 ? this.spaces[i - 1] : null;
        show();
        clearTimeout(endTimer);
        endTimer = setTimeout(finish, this.SWIPE_END_MS);
      },
      { capture: true, passive: false }
    );
  },

  /* ---------- Copy the page's link ---------- */

  // Firefox loads its lists of tracking parameters only when the stripper is first asked for, and answers
  // "nothing to strip" until they are in. Asking once when the window is idle means the first Ctrl+Shift+C
  // after a start is clean too.
  setUpCleanCopy() {
    window.requestIdleCallback(() => {
      try {
        Cc["@mozilla.org/url-query-string-stripper;1"].getService(Ci.nsIURLQueryStringStripper);
      } catch (e) {
        console.warn("Arcla: no link cleaner", e);
      }
      this._cleanCopyAsked = true;
    });
  },

  copyLink() {
    const browser = gBrowser.selectedBrowser;
    let uri = browser.currentURI;
    if (!uri || this.isEmptyPage(browser)) {
      return;
    }
    // Never a password that was typed into the address.
    if (uri.hasUserPass) {
      uri = uri.mutate().setUserPass("").finalize();
    }
    // Without tracking parameters (utm_source, fbclid, gclid...), as Firefox's Copy Clean Link: the same
    // stripper and lists (Firefox's strip-on-share list and privacy.query_stripping.strip_list with its
    // remote list). It answers null when there is nothing to strip; then the address is copied as it is.
    try {
      uri = Cc["@mozilla.org/url-query-string-stripper;1"].getService(Ci.nsIURLQueryStringStripper).stripForCopyOrShare(uri) ?? uri;
    } catch (e) {
      console.warn("Arcla: could not clean the link", e);
    }
    // The encoded address, as Firefox's address bar copies it: a look-alike name stays visible as xn--...
    // With the window's context, so a private window's copy is kept out of the system's clipboard history.
    Cc["@mozilla.org/widget/clipboardhelper;1"]
      .getService(Ci.nsIClipboardHelper)
      .copyString(uri.spec, window.browsingContext.currentWindowContext);
    this.toast("Copied link");
  },

  /* A small note in the top corner of the page that goes away by itself. It takes no clicks or focus. */
  toast(text) {
    let toast = document.getElementById("arcla-toast");
    if (!toast) {
      toast = this.el("div", { id: "arcla-toast", role: "status" }, this.el("span", { class: "icon" }), this.el("span", { class: "text" }));
      document.body.append(toast);
    }
    toast.querySelector(".text").textContent = text;
    const page = document.getElementById("tabbrowser-tabpanels").getBoundingClientRect();
    toast.style.top = `${Math.round(page.top + 10)}px`;
    toast.style.insetInlineEnd = `${Math.round(window.innerWidth - page.right + 10)}px`;
    toast.removeAttribute("shown");
    void toast.offsetWidth;
    toast.setAttribute("shown", "true");
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => toast.removeAttribute("shown"), 1600);
  },

  /* ---------- AI panel (docs/firefox-design.md, "AI panel") ----------
   * The provider's own chat site in a card on the right of the page, signed in on the provider's own
   * page with the person's own account: Arcla never sees, fills in or keeps a password, token or key.
   * Each space picks its provider and has its own <browser>, in the space's container, so each space
   * keeps its own login and conversation. Asking hands the prompt over the way Firefox's own chatbot
   * does (browser/components/genai): typed into the provider's box and sent (Firefox's GenAI actor),
   * a request header (Gemini) or the address (?q=). The page's text comes from Firefox's
   * PageExtractor; selected text from Firefox's selection shortcut (GenAIChild), shown as Arcla's popup. */

  AI_PROVIDERS: {
    claude: { name: "Claude", url: "https://claude.ai/new", send: "submit", max: 14150 },
    chatgpt: { name: "ChatGPT", url: "https://chatgpt.com", send: "submit", max: 9350 },
    gemini: { name: "Gemini", url: "https://gemini.google.com", send: "header", header: "X-Firefox-Gemini", max: 45000 },
    copilot: { name: "Copilot", url: "https://copilot.microsoft.com/?form=MOZCMC", send: "query", max: 3260 },
    lechat: { name: "Le Chat", url: "https://chat.mistral.ai/chat", send: "query", max: 13350 },
  },
  AI_ICONS: { claude: "claude", chatgpt: "chatgpt", gemini: "gemini", copilot: "copilot", lechat: "lechat" },
  PREF_AI_URLS: "arcla.ai.urls", // {provider: address}; the tests point providers at local stand-ins
  PREF_AI_WIDTH: "arcla.ai.width",
  PREF_AI_POPUP: "arcla.ai.selectionPopup",
  WINDOW_AI_OPEN: "arcla-ai-open",
  AI_MIN_W: 320,
  AI_MAX_W: 640,

  aiIcon(id) {
    return this.AI_ICONS[id]
      ? `chrome://browser/content/genai/assets/brands/${this.AI_ICONS[id]}.svg`
      : "chrome://global/skin/icons/highlights.svg";
  },

  /* The provider's start address: its own, unless the arcla.ai.urls preference names another (tests). */
  aiUrl(id) {
    try {
      const urls = JSON.parse(Services.prefs.getStringPref(this.PREF_AI_URLS, "{}"));
      const u = urls && typeof urls[id] == "string" && new URL(urls[id]);
      if (u && (u.protocol == "https:" || u.protocol == "http:")) {
        return u.href;
      }
    } catch (e) {}
    return this.AI_PROVIDERS[id].url;
  },

  /* The container a space's logins live in (the space-logins work); 0 is Firefox's default. */
  aiContainer(sp) {
    const id = this.userContextIdOf?.(sp);
    return Number.isInteger(id) && id > 0 ? id : 0;
  },

  setUpAI() {
    if (PrivateBrowsingUtils.isWindowPrivate(window)) {
      return; // no AI in private windows: their pages are not sent anywhere
    }
    const el = this.el.bind(this);
    this.aiBrowsers = new Map(); // space id -> {browser, provider, container}
    this.aiOpen = new Set(); // ids of the spaces whose panel is open in this window
    // Which panels were open comes back with the window's session, which can arrive after this.
    const restore = () => {
      try {
        const saved = JSON.parse(SessionStore.getCustomWindowValue(window, this.WINDOW_AI_OPEN) || "[]");
        for (const id of Array.isArray(saved) ? saved : []) {
          this.aiOpen.add(String(id));
        }
      } catch (e) {}
      this.aiFollowSpace();
    };
    restore();
    window.addEventListener("SSWindowRestored", restore);

    // The button sits beside the sidebar button: before it at the end of the top row, after it where
    // that button starts the row (macOS) or stands alone (sidebar hidden). It is not one of Firefox's
    // toolbar items, which Firefox moves into its overflow menu when the row is full.
    const button = el("button", {
      id: "arcla-ai-button",
      title: AppConstants.platform == "macosx" ? "AI panel (⌃X)" : "AI panel (Ctrl+Alt+X)",
      onclick: () => this.aiToggle(),
    });
    document.body.append(button);
    this.aiButton = button;
    const place = () => this.aiPlaceButton();
    new ResizeObserver(place).observe(document.getElementById("navigator-toolbox"));
    new ResizeObserver(place).observe(document.getElementById("sidebar-container"));
    // The sidebar button moves when the toolbar items before it change size or come and go.
    const items = document.getElementById("nav-bar-customization-target");
    if (items) {
      const sizes = new ResizeObserver(place);
      const watch = () => {
        sizes.disconnect();
        for (const item of items.children) {
          sizes.observe(item);
        }
        place();
      };
      new MutationObserver(watch).observe(items, { childList: true });
      watch();
    }
    new MutationObserver(place).observe(document.documentElement, { attributes: true, attributeFilter: ["arcla-sidebar", "inFullscreen", "inDOMFullscreen"] });
    window.addEventListener("resize", () => {
      place();
      this.aiSetWidth(Services.prefs.getIntPref(this.PREF_AI_WIDTH, 400));
    });
    requestAnimationFrame(place);

    const icon = (cls, title, run) => el("button", { class: "arcla-ai-btn " + cls, title, onclick: run });
    this.aiWho = el("button", { id: "arcla-ai-who", onclick: e => this.aiProviderMenu(e.currentTarget) });
    this.aiWhere = el("div", { id: "arcla-ai-where", hidden: "true" });
    this.aiStack = el("div", { id: "arcla-ai-stack" });
    this.aiPick = el("div", { id: "arcla-ai-pick", hidden: "true" });
    this.aiWelcome = this.aiMakeWelcome();
    this.aiStack.append(this.aiPick, this.aiWelcome);
    const edge = el("div", { id: "arcla-ai-edge" });
    this.aiBox = el(
      "div",
      { id: "arcla-ai", hidden: "true" },
      edge,
      el(
        "div",
        { id: "arcla-ai-head" },
        this.aiWho,
        el("span", { class: "grow" }),
        icon("new", "New chat", () => this.aiNewChat()),
        icon("tab", "Open in a tab", () => this.aiOpenInTab()),
        icon("close", "Close", () => this.aiToggle(false))
      ),
      this.aiWhere,
      this.aiStack
    );
    document.getElementById("browser").append(this.aiBox);
    this.aiSetWidth(Services.prefs.getIntPref(this.PREF_AI_WIDTH, 400));
    this.aiDragEdge(edge);

    // The page's top margin differs by platform and with the sidebar hidden: the panel takes the page's.
    const tabbox = document.getElementById("tabbrowser-tabbox");
    const align = () => {
      this.aiBox.style.marginTop = getComputedStyle(tabbox).marginTop;
    };
    new ResizeObserver(align).observe(tabbox);
    align();

    // A browsing context's colour scheme is not carried to the one that replaces it.
    window.addEventListener(
      "XULFrameLoaderCreated",
      e => {
        if (e.target.classList?.contains("arcla-ai-browser")) {
          this.aiPaint();
          this.aiWatch(e.target);
        }
      },
      true
    );
    gBrowser.tabContainer.addEventListener("TabSelect", () => {
      this.aiHideSelection();
      this.aiUpdateWelcome();
    });
    gBrowser.addProgressListener({
      onLocationChange: webProgress => {
        if (webProgress.isTopLevel) {
          this.aiUpdateWelcome();
        }
      },
      QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
    });

    this.aiSetUpSelection();
    this.aiSetUpContextMenu();
    this.aiSetUpCommandBar();
    this.aiFollowSpace();
  },

  aiPlaceButton() {
    const sb = document.getElementById("sidebar-button")?.getBoundingClientRect();
    const b = this.aiButton;
    if (!sb?.width || document.documentElement.hasAttribute("inDOMFullscreen")) {
      b.style.visibility = "hidden";
      return;
    }
    b.style.visibility = "";
    const after = AppConstants.platform == "macosx" || document.documentElement.getAttribute("arcla-sidebar") == "hidden";
    b.style.left = Math.round(after ? sb.right + 2 : sb.left - 30) + "px";
    b.style.top = Math.round(sb.top + (sb.height - 28) / 2) + "px";
  },

  aiSetWidth(w) {
    const max = Math.min(this.AI_MAX_W, Math.max(this.AI_MIN_W, window.innerWidth - 640));
    const width = Math.round(Math.max(this.AI_MIN_W, Math.min(max, w)));
    this.aiBox.style.width = width + "px";
    return width;
  },

  /* Dragging the panel's left edge sets its width, 320 to 640, kept for the next time. */
  aiDragEdge(edge) {
    edge.addEventListener("pointerdown", e => {
      if (e.button != 0) {
        return;
      }
      e.preventDefault();
      edge.setPointerCapture(e.pointerId);
      const startX = e.clientX;
      const startW = this.aiBox.getBoundingClientRect().width;
      document.documentElement.setAttribute("arcla-ai-resizing", "true");
      const move = ev => this.aiSetWidth(startW + startX - ev.clientX);
      const up = ev => {
        edge.removeEventListener("pointermove", move);
        edge.removeEventListener("pointerup", up);
        edge.removeEventListener("lostpointercapture", up);
        document.documentElement.removeAttribute("arcla-ai-resizing");
        Services.prefs.setIntPref(this.PREF_AI_WIDTH, this.aiSetWidth(startW + startX - ev.clientX));
      };
      edge.addEventListener("pointermove", move);
      edge.addEventListener("pointerup", up);
      edge.addEventListener("lostpointercapture", up);
    });
  },

  aiSaveOpen() {
    try {
      SessionStore.setCustomWindowValue(window, this.WINDOW_AI_OPEN, JSON.stringify([...this.aiOpen]));
    } catch (e) {}
  },

  aiIsOpen() {
    return !!this.aiBox && !this.aiBox.hidden;
  },

  aiToggle(open = !this.aiIsOpen()) {
    if (!this.aiBox) {
      return;
    }
    const sp = this.activeSpace;
    if (open && sp.ai == "none") {
      // A space without AI: opening it asks again which provider to use.
      sp.ai = "";
      this.saveState();
    }
    if (open) {
      this.aiOpen.add(sp.id);
    } else {
      this.aiOpen.delete(sp.id);
    }
    this.aiSaveOpen();
    this.aiFollowSpace();
  },

  /* Shows what the space on screen has: its provider, its browser, open or closed. */
  aiFollowSpace() {
    if (!this.aiBox) {
      return;
    }
    const sp = this.activeSpace;
    const root = document.documentElement;
    root.toggleAttribute("arcla-ai-off", sp.ai == "none");
    // Spaces that are gone, or whose provider or container changed, lose their browser.
    for (const [id, entry] of this.aiBrowsers) {
      const s = this.spaces.find(x => x.id == id);
      if (!s || s.ai != entry.provider || this.aiContainer(s) != entry.container) {
        entry.browser.remove();
        this.aiBrowsers.delete(id);
      }
    }
    for (const id of this.aiOpen) {
      if (!this.spaces.some(s => s.id == id)) {
        this.aiOpen.delete(id);
      }
    }
    const open = sp.ai != "none" && this.aiOpen.has(sp.id);
    // A question waiting for a provider is only for this space's panel while it stays open.
    if (this._aiPending && (!open || this._aiPending.space != sp.id)) {
      this._aiPending = null;
    }
    this.aiBox.hidden = !open;
    root.toggleAttribute("arcla-ai-open", open);
    this.aiButton.toggleAttribute("checked", open);
    for (const [id, entry] of this.aiBrowsers) {
      entry.browser.hidden = id != sp.id;
    }
    if (!open) {
      return;
    }
    const chosen = Object.hasOwn(this.AI_PROVIDERS, sp.ai);
    this.aiPick.hidden = chosen;
    this.aiBox.toggleAttribute("picking", !chosen);
    if (chosen) {
      this.aiBrowserOf(sp);
    } else {
      this.aiFillPick();
    }
    this.aiUpdateHead();
    this.aiUpdateWhere();
    this.aiUpdateWelcome();
  },

  /* Before the first question in a chat, Arcla's own start: what to ask about this page, and a box
   * to ask anything. The provider's page loads behind it; the question is handed to that page the
   * way every ask is (aiSend), and from then on the conversation is the provider's own page. */
  aiMakeWelcome() {
    const el = this.el.bind(this);
    const suggestion = (id, cls, label, run) =>
      el("button", { id, class: "arcla-ai-suggest " + cls, onclick: run }, el("span", { class: "icon" }), el("span", { text: label }));
    this.aiTitle = el("div", { id: "arcla-ai-title" });
    this.aiAbout = el("div", { id: "arcla-ai-about", text: "Ask about" });
    this.aiSuggest = el(
      "div",
      { id: "arcla-ai-suggestions" },
      suggestion("arcla-ai-summarize", "summarize", "Summarize this page", () => this.aiAsk("summarize")),
      suggestion("arcla-ai-facts", "facts", "The key facts, in three bullets", () =>
        this.aiAsk("page", { question: "What are the key facts of this page? Three short bullets." })
      ),
      suggestion("arcla-ai-know", "know", "What should I know about it?", () =>
        this.aiAsk("page", { question: "What should I know about this page? Anything surprising, missing or worth checking?" })
      )
    );
    this.aiInput = el("input", { id: "arcla-ai-input", type: "text", "aria-label": "Your question" });
    this.aiInput.addEventListener("keydown", e => {
      if (e.key == "Enter" && !e.isComposing) {
        e.preventDefault();
        this.aiSendTyped();
      }
    });
    this.aiInput.addEventListener("input", () => this.aiUpdateWelcome());
    const chip = (id, label) =>
      el("button", {
        id,
        class: "arcla-ai-with",
        "aria-pressed": "false",
        text: label,
        onclick: e => {
          const on = e.currentTarget.getAttribute("aria-pressed") != "true";
          for (const c of [this.aiWithPage, this.aiWithSel]) {
            c.setAttribute("aria-pressed", String(on && c == e.currentTarget));
          }
          this.aiInput.focus();
        },
      });
    this.aiWithPage = chip("arcla-ai-with-page", "This page");
    this.aiWithPage.setAttribute("aria-pressed", "true");
    this.aiWithSel = chip("arcla-ai-with-sel", "Selection");
    this.aiSendBtn = el("button", { id: "arcla-ai-send", title: "Send", onclick: () => this.aiSendTyped() });
    this.aiNote = el("div", { id: "arcla-ai-note" });
    return el(
      "div",
      { id: "arcla-ai-welcome", hidden: "true" },
      el(
        "div",
        { id: "arcla-ai-hello" },
        el("div", { id: "arcla-ai-hero" }, el("div", { class: "tile" }), this.aiAbout, this.aiTitle),
        this.aiSuggest
      ),
      el(
        "div",
        { id: "arcla-ai-compose" },
        el("div", { id: "arcla-ai-box" }, this.aiInput, el("div", { class: "row" }, this.aiWithPage, this.aiWithSel, this.aiSendBtn)),
        this.aiNote
      )
    );
  },

  /* The question typed in Arcla's box, with the page or the selection if their chip is on. */
  aiSendTyped() {
    const question = this.aiInput.value.trim();
    if (!question) {
      return;
    }
    const withPage = this.aiWithPage.getAttribute("aria-pressed") == "true" && !this.aiWithPage.disabled;
    const sel = this.aiWithSel.getAttribute("aria-pressed") == "true" && !this.aiWithSel.disabled && this._aiLastSel;
    this.aiInput.value = "";
    if (sel) {
      this.aiAsk("selection", { text: sel.text, browser: sel.browser, question });
    } else if (withPage) {
      this.aiAsk("page", { question });
    } else {
      this.aiAsk("question", { text: question });
    }
  },

  /* The space's browser, made the first time it is needed; it loads the provider's start page. */
  aiBrowserOf(sp, { load = true } = {}) {
    let entry = this.aiBrowsers.get(sp.id);
    if (entry) {
      return entry.browser;
    }
    const container = this.aiContainer(sp);
    const b = document.createXULElement("browser");
    b.className = "arcla-ai-browser";
    b.setAttribute("type", "content");
    b.setAttribute("remote", "true");
    b.setAttribute("maychangeremoteness", "true");
    b.setAttribute("disableglobalhistory", "true");
    b.setAttribute("nodefaultsrc", "true");
    b.setAttribute("messagemanagergroup", "browsers");
    if (container) {
      b.setAttribute("usercontextid", String(container));
    }
    b.hidden = sp.id != this.activeId;
    entry = { browser: b, provider: sp.ai, container, welcome: true };
    this.aiBrowsers.set(sp.id, entry);
    this.aiStack.append(b);
    this.aiPaint();
    this.aiWatch(b);
    if (load) {
      this.aiLoad(b, sp, this.aiUrl(sp.ai));
    }
    return b;
  },

  aiLoad(b, sp, url, headers = null) {
    const options = {
      triggeringPrincipal: Services.scriptSecurityManager.createNullPrincipal({ userContextId: this.aiContainer(sp) }),
    };
    if (headers) {
      options.headers = headers;
    }
    b.fixupAndLoadURIString(url, options);
  },

  /* The panel's colours from the space's accent: its own colour, or its Firefox theme's (issue #46).
   * The send button is filled with it, the sparkle tile and the selected chip sit on a pale tint of it,
   * the suggestions' icons are drawn in it. Text on the tint keeps 4.5:1 and icons 3:1 (aimed a little
   * higher, for rounding), whatever the accent; a part the accent cannot make readable stays neutral
   * grey (the CSS fallbacks). AI_CARD is the card's colour in arcla.css (--ai-card). */
  AI_CARD: { light: { r: 255, g: 255, b: 255, a: 1 }, dark: { r: 31, g: 29, b: 39, a: 1 } },
  aiColors() {
    const root = document.documentElement;
    const parse = v => {
      try {
        return v ? InspectorUtils.colorToRGBA(v.trim()) : null;
      } catch {
        return null;
      }
    };
    const mix = (x, y, t) => ({ r: x.r + (y.r - x.r) * t, g: x.g + (y.g - x.g) * t, b: x.b + (y.b - x.b) * t, a: 1 });
    const lum = x => {
      const ch = v => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
      return 0.2126 * ch(x.r) + 0.7152 * ch(x.g) + 0.0722 * ch(x.b);
    };
    const contrast = (x, y) => {
      const [a, b] = [lum(x), lum(y)].sort((p, q) => q - p);
      return (a + 0.05) / (b + 0.05);
    };
    const rgb = (x, a) => {
      const n = v => Math.max(0, Math.min(255, Math.round(v)));
      return a == null ? `rgb(${n(x.r)}, ${n(x.g)}, ${n(x.b)})` : `rgba(${n(x.r)}, ${n(x.g)}, ${n(x.b)}, ${a})`;
    };
    // The smallest move of x toward `to` that reads at `min` on `on`; null if even `to` does not.
    const toward = (x, to, on, min) => {
      for (let t = 0; t <= 1.001; t += 0.05) {
        const y = mix(x, to, t);
        if (contrast(y, on) >= min) {
          return y;
        }
      }
      return null;
    };
    const WHITE = { r: 255, g: 255, b: 255, a: 1 };
    const BLACK = { r: 0, g: 0, b: 0, a: 1 };
    const dark = root.getAttribute("arcla-mode") == "dark";
    const card = dark ? this.AI_CARD.dark : this.AI_CARD.light;
    const out = {};
    let accent = parse(this.themePaletteOf(this.activeSpace)?.vivid || root.style.getPropertyValue("--arcla-accent"));
    if (accent) {
      accent = { ...accent, a: 1 };
      // Fill and icons: the accent, deepened (light card) or lightened (dark card) just enough to show.
      let ink = toward(accent, dark ? WHITE : BLACK, card, 3.1);
      // On a light card a white arrow on a deeper fill (the design's), as long as the colour stays its own.
      const deep = ink && !dark && toward(ink, BLACK, WHITE, 4.6);
      if (deep && contrast(deep, ink) < 2) {
        ink = deep;
      }
      if (ink) {
        out.accent = ink;
        const onDark = mix(ink, BLACK, 0.8);
        const on = [WHITE, onDark].reduce((p, q) => (contrast(q, ink) > contrast(p, ink) ? q : p));
        if (contrast(on, ink) >= 3.1) {
          out.onAccent = on;
        }
      }
      const tint = mix(card, accent, dark ? 0.22 : 0.14);
      const tintFg = toward(accent, dark ? WHITE : BLACK, tint, 4.6);
      if (tintFg) {
        out.tint = tint;
        out.tintFg = tintFg;
      }
    }
    const set = (k, v) => (v ? root.style.setProperty(k, v) : root.style.removeProperty(k));
    // Send button and icons go neutral together, so the arrow never sits on a fill it was not chosen for.
    const fill = out.accent && out.onAccent;
    set("--arcla-ai-accent", fill && rgb(out.accent));
    set("--arcla-ai-on-accent", fill && rgb(out.onAccent));
    set("--arcla-ai-tint", out.tint && rgb(out.tint));
    set("--arcla-ai-tint-fg", out.tintFg && rgb(out.tintFg));
    // The card's shadow: dark spaces get a border and a deeper black shadow; light ones a soft
    // shadow in a very dark shade of the accent, and a hairline where the space is nearly as pale as the card.
    if (dark) {
      set("--arcla-ai-shadow", "0 14px 34px rgba(0, 0, 0, 0.55)");
      set("--arcla-ai-border", rgb(mix(card, WHITE, 0.14)));
    } else {
      const s = mix(accent || { r: 20, g: 20, b: 40, a: 1 }, BLACK, 0.65);
      set("--arcla-ai-shadow", `0 1px 2px ${rgb(s, 0.1)}, 0 14px 34px ${rgb(s, 0.2)}`);
      const bg = [parse(root.style.getPropertyValue("--arcla-bg1")), parse(root.style.getPropertyValue("--arcla-bg2"))].filter(Boolean);
      const pale = bg.length && bg.every(x => contrast({ ...x, a: 1 }, card) < 1.25);
      set("--arcla-ai-border", pale ? rgb(mix(card, BLACK, 0.11)) : "transparent");
    }
  },

  /* Light or dark: each panel's page follows its own space, as tabs do. */
  aiPaint() {
    for (const [id, { browser }] of this.aiBrowsers || []) {
      const sp = this.spaces.find(s => s.id == id);
      if (!sp) {
        continue;
      }
      const scheme = this.isDark(sp) ? "dark" : "light";
      browser.style.colorScheme = scheme;
      const bc = browser.browsingContext;
      if (bc && !bc.isDiscarded && bc.prefersColorSchemeOverride != scheme) {
        bc.prefersColorSchemeOverride = scheme;
      }
    }
  },

  /* The strip with the page's address while the panel is not on the provider's own chat. */
  aiWatch(b) {
    try {
      b.webProgress?.addProgressListener(
        {
          onLocationChange: (wp, req, location, flags) => {
            if (wp.isTopLevel) {
              this.aiUpdateWhere();
            }
          },
          QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
        },
        Ci.nsIWebProgress.NOTIFY_LOCATION
      );
    } catch (e) {}
  },

  aiCurrent() {
    const entry = this.aiBrowsers?.get(this.activeId);
    return entry && Object.hasOwn(this.AI_PROVIDERS, this.activeSpace.ai) ? entry.browser : null;
  },

  aiUpdateWhere() {
    const b = this.aiCurrent();
    let show = false;
    let text = "";
    if (b && this.aiPick.hidden) {
      const uri = b.currentURI;
      const home = new URL(this.aiUrl(this.activeSpace.ai));
      let host = "";
      try {
        host = uri.hostPort;
      } catch (e) {}
      const signIn = /(^|\/)(log-?in|sign-?in|auth|oauth)([/?#.]|$)/i.test(uri.pathQueryRef || "");
      // A page with no host (blob:, data:) is never the provider's own: its address shows too.
      const blank = uri.spec == "about:blank";
      show = !blank && (!host || host != home.host || signIn);
      // Signing in, or a page of another site: the provider's page is what the person needs to see.
      const entry = this.aiBrowsers.get(this.activeId);
      if (show && entry?.welcome) {
        entry.welcome = false;
        this.aiUpdateWelcome();
      }
      text = host ? host + (uri.filePath && uri.filePath != "/" ? uri.filePath : "") : uri.spec.slice(0, 80);
      this.aiWhere.classList.toggle("secure", uri.schemeIs("https"));
    }
    this.aiWhere.hidden = !show;
    this.aiWhere.textContent = text;
  },

  aiUpdateHead() {
    const sp = this.activeSpace;
    const el = this.el.bind(this);
    const p = this.AI_PROVIDERS[sp.ai];
    this.aiWho.replaceChildren(
      el("span", { class: "logo" }, el("img", { src: this.aiIcon(p ? sp.ai : "") })),
      el("span", { class: "name", text: p ? p.name : "AI panel" }),
      ...(p ? [el("span", { class: "acc", text: sp.name })] : []),
      el("span", { class: "caret" })
    );
    this.aiWho.title = p ? `${p.name} in ${sp.name}: change the provider` : "Choose a provider";
  },

  /* Ask and Summarize work on web pages only. */
  aiCanAsk(browser = gBrowser.selectedBrowser) {
    const uri = browser?.currentURI;
    return !!uri && (uri.schemeIs("https") || uri.schemeIs("http")) && !!gBrowser.getTabForBrowser(browser);
  },

  /* The start screen shows while the space's chat has had no question yet; it names the page on screen. */
  aiUpdateWelcome() {
    if (!this.aiBox) {
      return;
    }
    const sp = this.activeSpace;
    const p = this.AI_PROVIDERS[sp.ai];
    const entry = this.aiBrowsers.get(sp.id);
    const show = !!p && !!entry?.welcome && this.aiPick.hidden;
    this.aiWelcome.hidden = !show;
    this.aiBox.toggleAttribute("welcome", show);
    if (!show) {
      return;
    }
    const can = this.aiCanAsk();
    const title = can ? (gBrowser.selectedBrowser.contentTitle || gBrowser.selectedBrowser.currentURI.spec).trim() : "";
    this.aiAbout.hidden = !can;
    this.aiTitle.textContent = can ? title : `Ask ${p.name}`;
    this.aiSuggest.hidden = !can;
    this.aiInput.placeholder = `Ask ${p.name} anything…`;
    this.aiWithPage.disabled = !can;
    const sel = this._aiLastSel;
    this.aiWithSel.disabled = !(sel?.text && sel.browser == gBrowser.selectedBrowser);
    this.aiSendBtn.disabled = !this.aiInput.value.trim();
    this.aiNote.textContent = `Your own ${p.name} account · Arcla never sees your password`;
  },

  /* First run in a space: the providers, and one line on how signing in works. */
  aiFillPick() {
    const el = this.el.bind(this);
    this.aiPick.replaceChildren(
      el("h3", { text: "Chat beside your pages" }),
      el("p", {
        text: "Use your own Claude, ChatGPT or Gemini account. You sign in on their page; Arcla never sees your password.",
      }),
      ...Object.entries(this.AI_PROVIDERS).map(([id, p]) =>
        el(
          "button",
          { class: "arcla-ai-prov", "data-provider": id, onclick: () => this.aiChoose(id) },
          el("img", { src: this.aiIcon(id) }),
          el("span", { class: "name", text: p.name }),
          el("span", { class: "host", text: new URL(this.aiUrl(id)).host })
        )
      )
    );
  },

  aiChoose(id, sp = this.activeSpace) {
    if (id != "" && id != "none" && !Object.hasOwn(this.AI_PROVIDERS, id)) {
      return;
    }
    sp.ai = id;
    if (!this.aiBox) {
      this.saveState(); // a private window has no panel, but its space menu still sets the space
      return;
    }
    if (id == "none") {
      this.aiOpen.delete(sp.id);
      this.aiSaveOpen();
    }
    this.saveState();
    this.aiFollowSpace();
    const pending = this._aiPending;
    if (pending?.space == sp.id && Object.hasOwn(this.AI_PROVIDERS, id) && this.aiIsOpen()) {
      this._aiPending = null;
      this.aiSend(sp, pending.req);
    }
  },

  /* The provider chip's menu: the other providers, and no AI in this space. */
  aiProviderMenu(anchor) {
    let menu = document.getElementById("arcla-ai-menu");
    if (!menu) {
      menu = document.createXULElement("menupopup");
      menu.id = "arcla-ai-menu";
      document.getElementById("mainPopupSet").append(menu);
    }
    const sp = this.activeSpace;
    const item = (label, id, image) => {
      const mi = document.createXULElement("menuitem");
      mi.setAttribute("label", label);
      mi.setAttribute("type", "radio");
      if (sp.ai == id) {
        mi.setAttribute("checked", "true");
      }
      if (image) {
        mi.className = "menuitem-iconic";
        mi.setAttribute("image", image);
      }
      mi.addEventListener("command", () => this.aiChoose(id, sp));
      return mi;
    };
    const sep = document.createXULElement("menuseparator");
    menu.replaceChildren(
      ...Object.entries(this.AI_PROVIDERS).map(([id, p]) => item(p.name, id, this.aiIcon(id))),
      sep,
      item("No AI in this space", "none")
    );
    menu.openPopup(anchor, "after_start", 0, 4);
  },

  aiNewChat() {
    const sp = this.activeSpace;
    if (Object.hasOwn(this.AI_PROVIDERS, sp.ai)) {
      this.aiLoad(this.aiBrowserOf(sp, { load: false }), sp, this.aiUrl(sp.ai));
      this.aiBrowsers.get(sp.id).welcome = true;
      this.aiUpdateWelcome();
      this.aiInput.focus();
    }
  },

  /* The conversation in a tab of its own, in the space's container; the panel stays as it is. */
  aiOpenInTab() {
    const b = this.aiCurrent();
    const uri = b?.currentURI;
    if (!uri || !(uri.schemeIs("https") || uri.schemeIs("http"))) {
      return;
    }
    const sp = this.activeSpace;
    const userContextId = this.aiContainer(sp);
    gBrowser.selectedTab = gBrowser.addTab(uri.spec, {
      userContextId,
      triggeringPrincipal: Services.scriptSecurityManager.createNullPrincipal({ userContextId }),
    });
  },

  /* The page's readable text, from Firefox's PageExtractor, as long as the provider takes. */
  async aiPageText(browser, max) {
    try {
      const actor = browser.browsingContext?.currentWindowGlobal?.getActor("PageExtractor");
      const result = await actor?.getText({ sufficientLength: max });
      return (result?.text || "").trim();
    } catch (e) {
      return "";
    }
  },

  /* What goes to the provider: a short instruction, the page's title and address, then the text,
   * trimmed so the whole prompt fits what the provider accepts. */
  aiPrompt({ kind, text = "", title = "", url = "", question = "" }, max) {
    const lead = question || {
      summarize: "Summarize this page in short, scannable bullet points. Keep the facts exact.",
      page: "Here is the page I am reading. Read it, then answer my questions about it.",
      explain: "Explain this in plain words:",
      selection: "Here is a passage I selected on a page. Read it, then answer my questions about it.",
      question: "",
    }[kind];
    if (kind == "question") {
      return text.slice(0, max);
    }
    const source = [title && `Page: ${title}`, url].filter(Boolean).join("\n");
    const parts = kind == "explain" ? [lead, "", source] : [lead, source, ""];
    const room = Math.max(0, max - parts.join("\n\n").length);
    const body = text.length > room ? text.slice(0, Math.max(0, room - 1)) + "…" : text;
    if (kind == "explain") {
      parts[1] = body;
    } else {
      parts[2] = body;
    }
    return parts.filter(Boolean).join("\n\n");
  },

  /* Ask the space's provider. kind: "summarize" or "page" (the page on screen), "explain" or
   * "selection" (text), "question" (text as typed). Nothing is sent unless one of these was clicked. */
  async aiAsk(kind, { text = "", browser = gBrowser.selectedBrowser, question = "" } = {}) {
    if (!this.aiBox) {
      return;
    }
    const sp = this.activeSpace;
    const req = { kind, text: String(text || "").trim(), title: "", url: "", question: String(question || "").trim() };
    if (kind != "question") {
      if (!this.aiCanAsk(browser)) {
        return;
      }
      req.title = browser.contentTitle || "";
      req.url = browser.currentURI.spec;
    }
    if (kind == "summarize" || kind == "page") {
      const max = this.AI_PROVIDERS[sp.ai]?.max || 14000;
      req.text = await this.aiPageText(browser, max);
      if (sp.id != this.activeId) {
        return; // the space changed while the page was being read
      }
    }
    if (!req.text && kind != "summarize" && kind != "page") {
      return;
    }
    if (sp.ai == "none") {
      sp.ai = "";
      this.saveState();
    }
    this.aiOpen.add(sp.id);
    this.aiSaveOpen();
    this.aiFollowSpace();
    if (!Object.hasOwn(this.AI_PROVIDERS, sp.ai)) {
      this._aiPending = { space: sp.id, req }; // sent once this space's provider is chosen
      return;
    }
    this.aiSend(sp, req);
  },

  aiSend(sp, req) {
    const p = this.AI_PROVIDERS[sp.ai];
    const prompt = this.aiPrompt(req, p.max);
    const b = this.aiBrowserOf(sp, { load: false });
    const url = new URL(this.aiUrl(sp.ai));
    let headers = null;
    if (p.send == "header") {
      headers = Cc["@mozilla.org/io/string-input-stream;1"].createInstance(Ci.nsIStringInputStream);
      headers.setByteStringData(`${p.header}: ${encodeURIComponent(prompt)}\r\n`);
    } else if (p.send == "query") {
      url.searchParams.set("q", prompt);
    }
    b.arclaSendId = (b.arclaSendId || 0) + 1;
    this.aiBrowsers.get(sp.id).welcome = false;
    if (sp.id == this.activeId) {
      this.aiUpdateWelcome();
    }
    const before = b.browsingContext?.currentWindowGlobal;
    this.aiLoad(b, sp, url.href, headers);
    if (p.send == "submit") {
      this.aiAutoSubmit(b, url.origin, prompt, b.arclaSendId, before);
    }
  },

  /* Once the provider's new chat has loaded, Firefox's GenAI actor types the prompt into its box and
   * presses Send, as Firefox's own chatbot does for Claude and ChatGPT. Only into a page of the
   * provider's own origin, only for the latest question, and never into the page that was there before. */
  aiAutoSubmit(b, origin, prompt, sendId, before) {
    const started = Date.now();
    const tryNow = () => {
      if (sendId != b.arclaSendId || !b.isConnected || Date.now() - started > 20000) {
        return;
      }
      const wgp = b.browsingContext?.currentWindowGlobal;
      const ready =
        wgp &&
        wgp != before &&
        !wgp.isInitialDocument &&
        !b.webProgress?.isLoadingDocument &&
        wgp.documentPrincipal?.originNoSuffix == origin;
      if (!ready) {
        setTimeout(tryNow, 100);
        return;
      }
      try {
        wgp.getActor("GenAI").sendAsyncMessage("AutoSubmit", { promptText: prompt });
      } catch (e) {
        console.error("Arcla: could not hand the question to the provider's page", e);
      }
    };
    setTimeout(tryNow, 100);
  },

  /* ----- Selected text: a small popup, from Firefox's own selection shortcut ----- */

  aiSetUpSelection() {
    const el = this.el.bind(this);
    const btn = (cls, label, run) =>
      el("button", { class: cls, text: label, onmousedown: e => e.preventDefault(), onclick: run });
    this.aiSel = el(
      "div",
      { id: "arcla-ai-sel", popover: "manual" },
      btn("explain", "Explain", () => this.aiFromSelection("explain")),
      btn("ask", "Ask…", () => this.aiFromSelection("selection")),
      btn("copy", "Copy", () => {
        Cc["@mozilla.org/widget/clipboardhelper;1"].getService(Ci.nsIClipboardHelper).copyString(this._aiSelection?.text || "");
        this.aiHideSelection();
      }),
      btn("more", "", () => this.aiSel.toggleAttribute("more")),
      btn("hide", "Don't show this popup", () => {
        Services.prefs.setBoolPref(this.PREF_AI_POPUP, false);
        this.aiHideSelection();
      })
    );
    this.aiSel.querySelector(".more").title = "More";
    document.body.append(this.aiSel);
    window.addEventListener(
      "mousedown",
      e => {
        if (!this.aiSel.contains(e.target)) {
          this.aiHideSelection();
        }
      },
      true
    );
    this.aiHookShortcuts();
    const rehook = () => this.aiHookShortcuts();
    Services.obs.addObserver(rehook, "arcla-ai-rehook");
    window.addEventListener(
      "unload",
      () => {
        Services.obs.removeObserver(rehook, "arcla-ai-rehook");
        const GenAI = this.aiGenAI();
        if (GenAI?.arclaHookWindow == window) {
          // Another window takes the hook over, so nothing keeps this closed window alive.
          GenAI.handleShortcutsMessage = GenAI.arclaOriginal;
          delete GenAI.arclaOriginal;
          delete GenAI.arclaHookWindow;
          Services.obs.notifyObservers(null, "arcla-ai-rehook");
        }
      },
      { once: true }
    );
  },

  aiGenAI() {
    try {
      return ChromeUtils.importESModule("moz-src:///browser/components/genai/GenAI.sys.mjs").GenAI;
    } catch (e) {
      return null;
    }
  },

  /* Firefox's GenAI actor reports a selection in a page to GenAI.handleShortcutsMessage, which shows
   * Firefox's own popup. In an Arcla window, Arcla's popup is shown instead. One hook for all
   * windows, held by one open window at a time. */
  aiHookShortcuts() {
    const GenAI = this.aiGenAI();
    if (!GenAI || GenAI.arclaHookWindow) {
      return;
    }
    const original = GenAI.handleShortcutsMessage;
    GenAI.arclaOriginal = original;
    GenAI.arclaHookWindow = window;
    GenAI.handleShortcutsMessage = function (name, data, browser, ...rest) {
      const win = browser?.documentGlobal ?? browser?.ownerGlobal;
      try {
        if (win && !win.closed && win.Arcla?.aiOnSelection?.(name, data, browser)) {
          return undefined;
        }
      } catch (e) {
        console.error(e);
      }
      return original.call(this, name, data, browser, ...rest);
    };
  },

  /* True when the message was for this window and is dealt with here. */
  aiOnSelection(name, data, browser) {
    if (!this.aiBox || !gBrowser.getTabForBrowser(browser)) {
      return false;
    }
    if (name != "GenAI:ShowShortcuts") {
      this.aiHideSelection();
      // A click or a new selection in the page ends the old one; scrolling does not.
      if (data != "scroll" && data != "resize" && this._aiLastSel?.browser == browser) {
        this._aiLastSel = null;
        this.aiUpdateWelcome();
      }
      return true;
    }
    const sp = this.activeSpace;
    const text = String(data?.selection || "").trim();
    // Kept for the Selection chip in the panel's own box, popup or not.
    if (text) {
      this._aiLastSel = { text, browser };
      this.aiUpdateWelcome();
    }
    // The page's right-click menu can open before the selection is reported (on mouse-down on Linux);
    // a popup shown then would close it.
    const menu = document.getElementById("contentAreaContextMenu");
    if (
      !text ||
      menu?.state == "open" ||
      menu?.state == "showing" ||
      sp.ai == "none" ||
      !Services.prefs.getBoolPref(this.PREF_AI_POPUP, true) ||
      browser != gBrowser.selectedBrowser ||
      !this.aiCanAsk(browser)
    ) {
      this.aiHideSelection();
      return true;
    }
    this._aiSelection = { text, browser };
    const scale = window.devicePixelRatio;
    const x = data.screenXDevPx / scale - window.mozInnerScreenX;
    const y = data.screenYDevPx / scale - window.mozInnerScreenY;
    this.aiSel.removeAttribute("more");
    this.aiSel.showPopover();
    const page = browser.getBoundingClientRect();
    const w = this.aiSel.offsetWidth;
    const h = this.aiSel.offsetHeight;
    const left = Math.max(page.left + 4, Math.min(x - w / 2, page.right - w - 4));
    const top = y - h - 24 >= page.top + 4 ? y - h - 24 : Math.min(y + 18, page.bottom - h - 4);
    this.aiSel.style.left = Math.round(left) + "px";
    this.aiSel.style.top = Math.round(top) + "px";
    return true;
  },

  aiHideSelection() {
    if (this.aiSel?.matches(":popover-open")) {
      this.aiSel.hidePopover();
    }
  },

  aiFromSelection(kind) {
    const sel = this._aiSelection;
    this.aiHideSelection();
    if (sel?.text) {
      this.aiAsk(kind, { text: sel.text, browser: sel.browser });
    }
  },

  /* ----- The page's right-click menu ----- */

  aiSetUpContextMenu() {
    const menu = document.getElementById("contentAreaContextMenu");
    if (!menu) {
      return;
    }
    const item = (id, label, run) => {
      const mi = document.createXULElement("menuitem");
      mi.id = id;
      mi.setAttribute("label", label);
      mi.addEventListener("command", () => run(gContextMenu));
      return mi;
    };
    const selection = cm => cm?.contentData?.selectionInfo?.fullText || cm?.selectedText || "";
    const sep = document.createXULElement("menuseparator");
    sep.id = "arcla-ai-ctx-sep";
    const items = [
      item("arcla-ai-ctx-explain", "Explain Selection", cm => this.aiAsk("explain", { text: selection(cm), browser: cm.browser })),
      item("arcla-ai-ctx-ask-sel", "Ask About Selection…", cm => this.aiAsk("selection", { text: selection(cm), browser: cm.browser })),
      item("arcla-ai-ctx-ask-page", "Ask About This Page", cm => this.aiAsk("page", { browser: cm.browser })),
      item("arcla-ai-ctx-summarize", "Summarize Page", cm => this.aiAsk("summarize", { browser: cm.browser })),
      sep,
    ];
    menu.prepend(...items);
    menu.addEventListener("popupshowing", e => {
      if (e.target != menu) {
        return;
      }
      this.aiHideSelection();
      const cm = gContextMenu;
      const on = !!cm && this.activeSpace.ai != "none" && this.aiCanAsk(cm.browser) && !cm.onEditable;
      const selected = on && !!cm.isTextSelected && !!selection(cm).trim();
      items[0].hidden = !selected;
      items[1].hidden = !selected;
      items[2].hidden = !on || (cm.onLink && !selected) || cm.onImage;
      items[3].hidden = items[2].hidden;
      sep.hidden = items.slice(0, 4).every(i => i.hidden);
    });
  },

  /* ----- The command bar: "ask …", Summarize this page, Ask about this page ----- */

  aiSetUpCommandBar() {
    let mods;
    try {
      mods = {
        ...ChromeUtils.importESModule("moz-src:///browser/components/urlbar/UrlbarUtils.sys.mjs"),
        ...ChromeUtils.importESModule("moz-src:///browser/components/urlbar/UrlbarProvidersManager.sys.mjs"),
        UrlbarResult: ChromeUtils.importESModule("chrome://browser/content/urlbar/UrlbarResult.mjs").UrlbarResult,
        UrlbarShared: ChromeUtils.importESModule("chrome://browser/content/urlbar/UrlbarShared.mjs").UrlbarShared,
      };
    } catch (e) {
      console.error("Arcla: the command bar's AI results are not available", e);
      return;
    }
    const { UrlbarProvider, ProvidersManager, UrlbarResult, UrlbarShared } = mods;
    const arcla = this;
    const actions = new WeakMap();
    const name = "ArclaAI" + window.docShell.outerWindowID;
    class ArclaAIProvider extends UrlbarProvider {
      get name() {
        return name;
      }
      get type() {
        return UrlbarShared.PROVIDER_TYPE.PROFILE;
      }
      async isActive(queryContext, controller) {
        return (
          controller?.browserWindow == window &&
          !window.closed &&
          !queryContext.isPrivate &&
          !queryContext.searchMode &&
          arcla.activeSpace.ai != "none" &&
          queryContext.trimmedSearchString.length >= 3
        );
      }
      async startQuery(queryContext, addCallback) {
        const q = queryContext.trimmedSearchString;
        const low = q.toLowerCase();
        const sp = arcla.activeSpace;
        const p = arcla.AI_PROVIDERS[sp.ai];
        const icon = arcla.aiIcon(p ? sp.ai : "");
        const add = (title, action, index) => {
          const result = new UrlbarResult({
            type: UrlbarShared.RESULT_TYPE.AI_CHAT,
            source: UrlbarShared.RESULT_SOURCE.OTHER_LOCAL,
            suggestedIndex: index,
            payload: { icon, query: queryContext.searchString, title },
          });
          actions.set(result, action);
          addCallback(this, result);
        };
        const ask = /^ask\s+(\S.*)$/i.exec(q);
        if (ask && !/^about this page$/i.test(ask[1])) {
          add(`Ask ${p ? p.name : "AI"}: ${ask[1]}`, { kind: "question", text: ask[1] }, 1);
        }
        // The page items act on the page being edited in the pill, not on a new tab.
        if (arcla.aiCanAsk() && !arcla.isEmptyPage(gBrowser.selectedBrowser)) {
          if ("summarize this page".startsWith(low)) {
            add("Summarize this page", { kind: "summarize" }, 1);
          }
          if ("ask about this page".startsWith(low)) {
            add("Ask about this page", { kind: "page" }, 2);
          }
        }
      }
      onEngagement(queryContext, controller, details) {
        const action = details?.result && actions.get(details.result);
        if (!action) {
          return;
        }
        const browser = gBrowser.selectedBrowser;
        gURLBar.handleRevert();
        gURLBar.view.close();
        browser.focus();
        arcla.aiAsk(action.kind, { text: action.text, browser });
      }
    }
    const manager = ProvidersManager.getInstanceForSap("urlbar");
    const provider = new ArclaAIProvider();
    manager.registerProvider(provider);
    window.addEventListener("unload", () => manager.unregisterProvider(provider), { once: true });
  },

  /* ---------- Ad blocker (issue #79; docs/firefox-design.md, "Ad blocker") ----------
   * uBlock Origin comes with Arcla: Firefox installs it into every new profile from the app's
   * distribution/extensions/, as an ordinary add-on that updates itself from addons.mozilla.org and
   * can be turned off or removed in about:addons. Firefox puts its button in the toolbar, where Arcla's
   * narrow top row would push it into the extensions panel; here it stays in the sidebar's top row,
   * beside the AI button, and opens uBlock Origin's own panel, whose big switch turns it off for the
   * site. The sidebar's right-click menu turns it off and on altogether, as about:addons would. */

  ADBLOCK_ID: "uBlock0@raymondhill.net",
  ADBLOCK_BUTTON: "ublock0_raymondhill_net-browser-action", // the id Firefox gives its toolbar button

  setUpAdBlock() {
    const item = document.createXULElement("menuitem");
    item.id = "arcla-sidebar-adblock";
    item.setAttribute("type", "checkbox");
    item.setAttribute("label", "Block Ads and Trackers");
    item.addEventListener("command", () => this.adBlockToggle().catch(console.error));
    this.sidebarMenu.append(document.createXULElement("menuseparator"), item);
    this.sidebarMenu.addEventListener("popupshowing", e => {
      if (e.target == this.sidebarMenu) {
        this.adBlockAddon()
          .then(addon => {
            item.disabled = !addon || addon.appDisabled;
            item.setAttribute("label", addon ? "Block Ads and Trackers" : "Block Ads and Trackers (uBlock Origin was removed)");
            if (addon && !addon.userDisabled && !addon.appDisabled) {
              item.setAttribute("checked", "true");
            } else {
              item.removeAttribute("checked");
            }
          })
          .catch(console.error);
      }
    });

    const place = () => this.adBlockPlaceButton();
    const items = document.getElementById("nav-bar-customization-target");
    if (items) {
      new MutationObserver(place).observe(items, { childList: true });
    }
    // Its button comes and goes with the add-on (turned off, on, updated), and Firefox may put a new
    // one straight into the extensions panel.
    const ours = node => node?.id == this.ADBLOCK_BUTTON && node.ownerGlobal == window && requestAnimationFrame(place);
    const listener = {
      onWidgetOverflow: ours,
      onWidgetAfterDOMChange: ours,
      onWidgetAfterCreation: id => id == this.ADBLOCK_BUTTON && requestAnimationFrame(place),
    };
    CustomizableUI.addListener(listener);
    window.addEventListener("unload", () => CustomizableUI.removeListener(listener), { once: true });
    new ResizeObserver(place).observe(document.getElementById("navigator-toolbox"));
    new ResizeObserver(place).observe(document.getElementById("sidebar-container"));
    new MutationObserver(place).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["arcla-sidebar", "arcla-ai-off", "inFullscreen", "inDOMFullscreen"],
    });
    if (this.aiButton) {
      new MutationObserver(place).observe(this.aiButton, { attributes: true, attributeFilter: ["style"] });
    }
    window.addEventListener("resize", place);
    requestAnimationFrame(place);
  },

  adBlockAddon() {
    const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
    return AddonManager.getAddonByID(this.ADBLOCK_ID);
  },

  /* Off or on everywhere: the same as its switch in about:addons. */
  async adBlockToggle() {
    const addon = await this.adBlockAddon();
    if (addon) {
      await (addon.userDisabled ? addon.enable() : addon.disable());
    }
  },

  /* The button in the top row: just left of the AI button (Windows and Linux), or right of it (macOS,
   * or with the sidebar hidden), as the AI button is to the sidebar button; in the AI button's place
   * in a space without AI and in private windows. Fixed, like the menu and extensions buttons at the
   * bottom, so it takes no room in the toolbar row; Firefox would otherwise move it into the
   * extensions panel because that row looks full. Left alone if the person moved it elsewhere. */
  adBlockPlaceButton() {
    const button = document.getElementById(this.ADBLOCK_BUTTON);
    const target = document.getElementById("nav-bar-customization-target");
    if (!button || !target) {
      return;
    }
    if (button.parentNode != target) {
      // Moved into the extensions panel by Firefox's overflow, not by the person: it is still the toolbar's.
      if (button.getAttribute("overflowedItem") == "true" && CustomizableUI.getPlacementOfWidget(this.ADBLOCK_BUTTON)?.area == "nav-bar") {
        button.setAttribute("overflows", "false");
        button.removeAttribute("overflowedItem");
        button.removeAttribute("cui-anchorid");
        target.append(button);
      }
      return;
    }
    button.setAttribute("overflows", "false");
    const root = document.documentElement;
    const sb = document.getElementById("sidebar-button")?.getBoundingClientRect();
    if (!sb?.width || root.hasAttribute("inDOMFullscreen")) {
      button.style.visibility = "hidden";
      return;
    }
    button.style.visibility = "";
    // Shown, the sidebar's row has room on its left: the button goes before the leftmost of the sidebar
    // and AI buttons (on macOS the AI button sits after the sidebar button, at the sidebar's edge). Hidden,
    // the buttons float over the page and it goes after the rightmost.
    const after = root.getAttribute("arcla-sidebar") == "hidden";
    const ai = this.aiButton && !root.hasAttribute("arcla-ai-off") ? this.aiButton.getBoundingClientRect() : null;
    const next = !ai?.width ? sb : after == ai.left > sb.left ? ai : sb;
    button.style.left = Math.round(after ? next.right + 2 : next.left - 30) + "px";
    button.style.top = Math.round(sb.top + (sb.height - 28) / 2) + "px";
  },

  /* ---------- Keyboard shortcuts (issue #86; docs/firefox-design.md, "Keyboard shortcuts") ----------
   * SHORTCUTS is the one list of Arcla's own shortcuts: the key handler below, Peek's keys, the editor
   * and README's table (firefox/test/shortcuts.py compares them) all come from it. Keys are written the
   * way Firefox's <key> elements and its own editor (about:keyboard) write them: `modifiers` ("accel" is
   * ⌘ on macOS and Ctrl elsewhere; "control" is the Control key on macOS) and a `key` (a character) or a
   * `keycode` (VK_...). The ones the user changed are kept in arcla.shortcuts as {id: keys}; every window
   * reads it, and follows it when it changes.
   *
   * Firefox's own shortcuts listed in FIREFOX_SHORTCUTS are changed through Firefox's own CustomKeys
   * (the engine behind about:keyboard, kept in customKeys.json in the profile), which rewrites the
   * <key> elements of every window, new windows included. So the two editors never disagree. */

  PREF_SHORTCUTS: "arcla.shortcuts",

  // `context: "peek"`: only while a Peek is open. `digits`: the modifiers go with the keys 1 to 9.
  // `fixed`: shown, not changeable (Firefox's tab switcher is not a <key> element, see the design doc).
  SHORTCUTS: [
    { id: "pin", label: "Pin or unpin a tab", keys: { modifiers: "accel", key: "D" } },
    { id: "sidebar", label: "Hide or show the sidebar", keys: { modifiers: "accel", key: "S" } },
    { id: "nextSpace", label: "Next space", keys: { modifiers: "accel,alt", keycode: "VK_RIGHT" } },
    { id: "previousSpace", label: "Previous space", keys: { modifiers: "accel,alt", keycode: "VK_LEFT" } },
    { id: "space", label: "Go to space 1 to 9", keys: { modifiers: "accel", digits: true } },
    { id: "copyLink", label: "Copy the page's link, without tracking parameters", keys: { modifiers: "accel,shift", key: "C" } },
    {
      id: "ai",
      label: "Open or close the AI panel",
      // Firefox's own chatbot shortcut.
      keys: AppConstants.platform == "macosx" ? { modifiers: "control", key: "X" } : { modifiers: "accel,alt", key: "X" },
    },
    // Handled by setUpLittleKey (also in a Little Arcla window), not by the handler below.
    { id: "littleArc", label: "A Little Arcla for a quick search", keys: { modifiers: "accel,alt", key: "N" }, own: true },
    { id: "peekClose", label: "In a Peek: close it", keys: { keycode: "VK_ESCAPE" }, context: "peek" },
    { id: "peekKeep", label: "In a Peek: keep it as a tab", keys: { modifiers: "accel", keycode: "VK_RETURN" }, context: "peek" },
    { id: "recentTab", label: "The tab used last, and back", keys: { modifiers: "control", keycode: "VK_TAB" }, fixed: true },
  ],

  // Firefox's shortcuts people use most, by the id of their <key> element in browser.xhtml. Next and
  // previous tab (Ctrl+Page Down / Page Up, Ctrl+Tab) are not <key> elements and cannot be changed.
  FIREFOX_SHORTCUTS: [
    ["key_newNavigatorTab", "New tab"],
    ["key_close", "Close tab"],
    ["key_restoreLastClosedTabOrWindowOrSession", "Reopen the closed tab"],
    ["focusURLBar", "Edit the address"],
    ["key_find", "Find in page"],
    ["key_reload", "Reload"],
    ["goBackKb", "Back"],
    ["goForwardKb", "Forward"],
    ["key_newNavigator", "New window"],
    ["key_privatebrowsing", "New private window"],
    ["manBookmarkKb", "Bookmarks (Library)"],
    ["showAllHistoryKb", "History (Library)"],
    ["key_openDownloads", "Downloads"],
  ],

  /* Reads arcla.shortcuts, and again whenever it changes. Once per window (a Little Arcla window too). */
  watchShortcuts() {
    if (this._watchingShortcuts) {
      return;
    }
    this._watchingShortcuts = true;
    this.loadShortcuts();
    const observer = () => {
      this.loadShortcuts();
      if (this.keysSheet?.matches(":popover-open")) {
        this.renderShortcuts();
      }
    };
    Services.prefs.addObserver(this.PREF_SHORTCUTS, observer);
    window.addEventListener("unload", () => Services.prefs.removeObserver(this.PREF_SHORTCUTS, observer), { once: true });
  },

  setUpKeys() {
    this.watchShortcuts();

    window.addEventListener(
      "keydown",
      e => {
        if (this._recordingShortcut) {
          return;
        }
        for (const s of this.SHORTCUTS) {
          if (s.context || s.fixed || s.own) {
            continue;
          }
          const hit = this.shortcutMatches(e, this.keysFor(s.id));
          if (!hit) {
            continue;
          }
          // The AI panel's key does nothing (and stays the page's) where there is no panel: a private window.
          if (s.id == "ai" && !this.aiBox) {
            return;
          }
          e.preventDefault();
          e.stopPropagation();
          this.runShortcut(s.id, hit);
          return;
        }
      },
      true
    );
    this.setUpShortcutEditor();
  },

  runShortcut(id, hit) {
    switch (id) {
      case "pin":
        return this.togglePinned();
      case "sidebar":
        return this.toggleSidebar();
      case "nextSpace":
        return this.stepSpace(1);
      case "previousSpace":
        return this.stepSpace(-1);
      case "space": {
        // Ctrl+1..9 picks a space by its place, as in Arc (Firefox uses them for tabs 1 to 8 and the last).
        const sp = this.spaces[hit - 1];
        return sp && this.switchSpace(sp.id);
      }
      case "copyLink":
        return this.copyLink();
      case "ai":
        return this.aiToggle();
    }
    return undefined;
  },

  loadShortcuts() {
    let saved = {};
    try {
      saved = JSON.parse(Services.prefs.getStringPref(this.PREF_SHORTCUTS, "{}"));
    } catch (e) {
      console.error("Arcla: saved shortcuts were unreadable, using the defaults", e);
    }
    this.shortcutKeys = {};
    for (const s of this.SHORTCUTS) {
      const keys = saved && typeof saved == "object" && !s.fixed ? this.cleanKeys(saved[s.id], s) : null;
      if (keys) {
        this.shortcutKeys[s.id] = keys;
      }
    }
  },

  /* Keys from the pref, checked: anything else is dropped and the default stays. */
  cleanKeys(k, s) {
    if (!k || typeof k != "object") {
      return null;
    }
    const mods = typeof k.modifiers == "string" ? k.modifiers.split(",").filter(Boolean) : [];
    if (mods.some(m => !["accel", "alt", "control", "meta", "shift"].includes(m)) || new Set(mods).size != mods.length) {
      return null;
    }
    const out = mods.length ? { modifiers: mods.sort().join(",") } : {};
    if (s.keys.digits) {
      return k.digits === true && mods.length ? { ...out, digits: true } : null;
    }
    if (typeof k.key == "string" && k.key.length >= 1 && k.key.length <= 4 && !k.keycode) {
      out.key = k.key.toUpperCase();
    } else if (typeof k.keycode == "string" && /^VK_[A-Z0-9_]{1,20}$/.test(k.keycode) && !k.key) {
      out.keycode = k.keycode;
    } else {
      return null;
    }
    // The editor's rule: a letter, digit or arrow alone is for typing, not a shortcut.
    const fKey = /^VK_F([1-9]|1[0-9]|2[0-4])$/.test(out.keycode || "");
    if (!mods.some(m => m != "shift") && !fKey && !(s.context == "peek" && out.keycode == "VK_ESCAPE")) {
      return null;
    }
    return out;
  },

  keysFor(id) {
    return this.shortcutKeys?.[id] || this.SHORTCUTS.find(s => s.id == id)?.keys || null;
  },

  /* Does this key press match these keys? true, or for a `digits` shortcut the digit pressed (1-9). */
  shortcutMatches(e, k) {
    if (!k) {
      return false;
    }
    const mac = AppConstants.platform == "macosx";
    if (!mac && e.getModifierState("AltGraph")) {
      return false;
    }
    const mods = new Set((k.modifiers || "").split(",").filter(Boolean));
    const accel = mods.has("accel");
    if (mac) {
      if (e.metaKey != (accel || mods.has("meta")) || e.ctrlKey != mods.has("control")) {
        return false;
      }
    } else if (e.ctrlKey != (accel || mods.has("control")) || e.metaKey != mods.has("meta")) {
      return false;
    }
    if (e.altKey != mods.has("alt") || e.shiftKey != mods.has("shift")) {
      return false;
    }
    if (k.digits) {
      const m = /^(Digit|Numpad)([1-9])$/.exec(e.code);
      return m ? Number(m[2]) : false;
    }
    if (k.key) {
      return this.eventChar(e) == k.key;
    }
    return !!k.keycode && this.eventKeycode(e) == k.keycode;
  },

  /* The character of a key press, as a shortcut means it: the letter or digit on the key when the
   * layout gives something else (Hebrew, Shift+1, Option+letter on macOS), so they keep working. */
  eventChar(e) {
    if (/^[a-z0-9]$/i.test(e.key)) {
      return e.key.toUpperCase();
    }
    const m = /^(?:Key([A-Z])|Digit([0-9]))$/.exec(e.code);
    if (m) {
      return m[1] || m[2];
    }
    return e.key.length <= 2 ? e.key.toUpperCase() : "";
  },

  eventKeycode(e) {
    const names = { ArrowDown: "VK_DOWN", ArrowLeft: "VK_LEFT", ArrowRight: "VK_RIGHT", ArrowUp: "VK_UP", Enter: "VK_RETURN", " ": "VK_SPACE" };
    return names[e.key] ?? ShortcutUtils.getKeycodeAttribute(e.key);
  },

  /* ---------- The shortcut editor ---------- */

  CUSTOM_KEYS: "moz-src:///browser/components/customkeys/CustomKeys.sys.mjs",

  customKeys() {
    try {
      return ChromeUtils.importESModule(this.CUSTOM_KEYS).CustomKeys;
    } catch (e) {
      return null;
    }
  },

  setUpShortcutEditor() {
    this.keysSheet = this.el("div", { id: "arcla-keys", popover: "manual", role: "dialog", "aria-label": "Keyboard shortcuts" });
    this.keysSheet.addEventListener("keydown", e => {
      if (e.key == "Escape" && !this._recordingShortcut) {
        e.preventDefault();
        this.closeShortcuts();
      }
    });
    // Recording stops when the focus goes elsewhere (a click into the page), so typing there works.
    // (Focus that goes to another program, or a button the editor redraws, does not stop it.)
    // A page's <browser> taking the focus fires only "focus" on the window, so the focused element is asked.
    const leave = () => {
      if (this._recordingShortcut && !this.keysSheet.contains(document.activeElement)) {
        this._recordingShortcut = null;
        this._keysNote = null;
        this.renderShortcuts();
      }
    };
    window.addEventListener("focus", leave, true);
    window.addEventListener("focusin", leave, true);
    // Firefox's keys may have changed in about:keyboard or another window's editor meanwhile.
    window.addEventListener("activate", () => {
      if (this.keysSheet.matches(":popover-open") && !this._recordingShortcut) {
        this.renderShortcuts();
      }
    });
    document.body.append(this.keysSheet);
    // While a new shortcut is recorded, the keys go to the editor only: not to Arcla, Firefox or a page.
    window.addEventListener("keydown", e => this.onRecordKey(e), true);
    window.addEventListener(
      "keyup",
      e => {
        if (this._recordingShortcut) {
          e.preventDefault();
          e.stopPropagation();
        }
      },
      true
    );

    if (this.sidebarMenu) {
      const item = document.createXULElement("menuitem");
      item.id = "arcla-sidebar-shortcuts";
      item.setAttribute("label", "Keyboard Shortcuts…");
      item.addEventListener("command", () => this.openShortcuts());
      this.sidebarMenu.append(document.createXULElement("menuseparator"), item);
    }
  },

  openShortcuts() {
    this._recordingShortcut = null;
    this._keysNote = null;
    this.renderShortcuts();
    if (!this.keysSheet.matches(":popover-open")) {
      this.keysSheet.showPopover();
    }
    this.keysSheet.querySelector("button.change")?.focus();
  },

  closeShortcuts() {
    this._recordingShortcut = null;
    if (this.keysSheet.matches(":popover-open")) {
      this.keysSheet.hidePopover();
    }
  },

  /* Every row of the editor: {id, label, firefox, fixed, context, keys, defaults, custom}. */
  shortcutRows() {
    const rows = this.SHORTCUTS.map(s => ({
      id: s.id,
      label: s.label,
      fixed: !!s.fixed,
      context: s.context || "",
      keys: this.keysFor(s.id),
      defaults: s.keys,
      custom: !!this.shortcutKeys[s.id],
    }));
    const ck = this.customKeys();
    if (ck) {
      for (const [id, label] of this.FIREFOX_SHORTCUTS) {
        const keyEl = document.getElementById(id);
        if (!keyEl || keyEl.localName != "key") {
          continue;
        }
        const keys = this.keysOfElement(keyEl);
        const def = ck.getDefaultKey(id);
        rows.push({ id, label, firefox: true, keys, defaults: def ? this.normKeys(def) : keys, custom: !!def });
      }
    }
    return rows;
  },

  keysOfElement(keyEl) {
    return this.normKeys({
      modifiers: keyEl.getAttribute("modifiers"),
      key: keyEl.getAttribute("key"),
      keycode: keyEl.getAttribute("keycode"),
    });
  },

  /* Keys of a <key> element or of CustomKeys, written one way: sorted modifiers, "control" for "ctrl",
   * an upper-case key. null when there is no key (a cleared shortcut). */
  normKeys({ modifiers, key, keycode }) {
    const keys = {};
    const mods = (modifiers || "")
      .split(/[,\s]+/)
      .filter(Boolean)
      .map(m => (m == "ctrl" ? "control" : m));
    if (mods.length) {
      keys.modifiers = [...new Set(mods)].sort().join(",");
    }
    if (key) {
      keys.key = key.toUpperCase();
    } else if (keycode) {
      keys.keycode = keycode.toUpperCase();
    } else {
      return null;
    }
    return keys;
  },

  /* Keys as text, as Firefox shows them on this platform: Ctrl+Shift+C, or ⇧⌘C on macOS. */
  prettyKeys(k) {
    if (!k) {
      return "None";
    }
    const mods = ShortcutUtils.getModifierString(k.modifiers || "");
    const names = { VK_LEFT: "←", VK_RIGHT: "→", VK_UP: "↑", VK_DOWN: "↓", VK_RETURN: "Enter", VK_ESCAPE: "Esc", VK_TAB: "Tab" };
    const key = k.digits ? "1 … 9" : names[k.keycode] || ShortcutUtils.getKeyString(k.keycode || null, k.key || null);
    return mods + key;
  },

  /* What a key combination means everywhere, for comparing: one string per key, "accel" for ⌘ on
   * macOS and Ctrl elsewhere. A digits shortcut is its nine keys. */
  keysIds(k) {
    if (!k) {
      return [];
    }
    const mac = AppConstants.platform == "macosx";
    const mods = new Set(
      (k.modifiers || "")
        .split(",")
        .filter(Boolean)
        .map(m => (!mac && m == "control") || (mac && m == "meta") ? "accel" : m)
    );
    const m = [...mods].sort().join(",");
    if (k.digits) {
      return [1, 2, 3, 4, 5, 6, 7, 8, 9].map(d => `${m}|K:${d}`);
    }
    return [k.key ? `${m}|K:${k.key.toUpperCase()}` : `${m}|C:${k.keycode}`];
  },

  /* Keys the system or Firefox keep for themselves, whatever a <key> element says. */
  reservedKeys() {
    const ids = ["accel|C:VK_TAB", "accel,shift|C:VK_TAB", "accel|C:VK_PAGE_UP", "accel|C:VK_PAGE_DOWN", "accel,shift|C:VK_PAGE_UP", "accel,shift|C:VK_PAGE_DOWN"];
    if (AppConstants.platform == "macosx") {
      ids.push("control|C:VK_TAB", "control,shift|C:VK_TAB", "accel|K:Q", "accel|K: ", "accel|C:VK_SPACE", "control|K: ", "control|C:VK_SPACE", "accel|K:H", "accel,alt|K:H", "accel|K:M", "accel|K:`", "accel,alt|C:VK_ESCAPE");
    } else {
      ids.push("alt|C:VK_F4", "alt|C:VK_TAB", "alt,shift|C:VK_TAB", "alt|K: ", "alt|C:VK_SPACE", "alt|C:VK_ESCAPE", "accel|C:VK_ESCAPE", "accel,shift|C:VK_ESCAPE", "accel,alt|C:VK_DELETE", "accel|C:VK_F4");
    }
    return new Set(ids);
  },

  /* Why these keys cannot be used for this row, or null. A clash with another changeable shortcut is
   * returned as {clash: row}, so the editor can offer to swap. */
  shortcutProblem(row, keys, rows) {
    const pretty = this.prettyKeys(keys);
    const ids = this.keysIds(keys);
    const mods = (keys.modifiers || "").split(",").filter(Boolean);
    const hasCommand = mods.some(m => m != "shift");
    const fKey = /^VK_F([1-9]|1[0-9]|2[0-4])$/.test(keys.keycode || "");
    if (ids.some(id => this.reservedKeys().has(id))) {
      return { text: `${pretty} belongs to ${AppConstants.platform == "macosx" ? "macOS" : "the system"} or Firefox and cannot be changed. Try another.` };
    }
    if (!hasCommand && !fKey && !(row.context == "peek" && keys.keycode == "VK_ESCAPE")) {
      return { text: `${pretty} is needed for typing and moving around. Add ${AppConstants.platform == "macosx" ? "⌘, ⌥ or ⌃" : "Ctrl or Alt"}.` };
    }
    if (row.defaults.digits && !keys.digits) {
      return { text: "Press a number key with the keys to use, for example Alt+1." };
    }
    // Other shortcuts in this editor.
    for (const other of rows) {
      if (other.id == row.id || !this.keysIds(other.keys).some(id => ids.includes(id))) {
        continue;
      }
      // Peek's keys clash too: a shortcut for every page would take the key before Peek sees it.
      if (other.fixed) {
        return { text: `${pretty} is already “${other.label}”, which cannot be changed.` };
      }
      return { text: `${pretty} is already “${other.label}”.`, clash: other };
    }
    // Firefox's other shortcuts: Arcla may take the ones it takes by default (Ctrl+D, Ctrl+S, ...).
    const arclaDefaults = new Set(this.SHORTCUTS.flatMap(s => this.keysIds(s.keys)));
    if (!row.firefox && ids.every(id => arclaDefaults.has(id))) {
      return null;
    }
    const listed = new Set(rows.filter(r => r.firefox).map(r => r.id));
    const command = row.firefox && document.getElementById(row.id)?.getAttribute("command");
    for (const keyEl of document.querySelectorAll("key")) {
      if (listed.has(keyEl.id) || keyEl.getAttribute("disabled") == "true") {
        continue;
      }
      if (this.keysIds(this.keysOfElement(keyEl)).some(id => ids.includes(id))) {
        if (command && keyEl.getAttribute("command") == command) {
          return { text: `${pretty} already does this (a second key Firefox has for it). Try another.` };
        }
        const name = keyEl.id && document.querySelector(`menuitem[key="${CSS.escape(keyEl.id)}"]`)?.label;
        return { text: name ? `${pretty} is already Firefox's “${name}”. Try another.` : `Firefox already uses ${pretty}. Try another.` };
      }
    }
    return null;
  },

  setShortcut(row, keys) {
    if (row.firefox) {
      const ck = this.customKeys();
      const def = row.defaults;
      if (keys && this.keysIds(keys).join() == this.keysIds(def).join()) {
        ck.resetKey(row.id);
      } else if (keys) {
        ck.changeKey(row.id, { modifiers: keys.modifiers || "", key: keys.key, keycode: keys.keycode });
      } else {
        ck.resetKey(row.id);
      }
      return;
    }
    const saved = { ...this.shortcutKeys };
    if (!keys || this.keysIds(keys).join() == this.keysIds(row.defaults).join()) {
      delete saved[row.id];
    } else {
      saved[row.id] = keys;
    }
    Services.prefs.setStringPref(this.PREF_SHORTCUTS, JSON.stringify(saved));
    this.loadShortcuts();
  },

  resetAllShortcuts() {
    Services.prefs.clearUserPref(this.PREF_SHORTCUTS);
    this.loadShortcuts();
    const ck = this.customKeys();
    for (const [id] of this.FIREFOX_SHORTCUTS) {
      ck?.resetKey(id);
    }
    this._keysNote = { text: "All of these shortcuts are back to their defaults." };
    this.renderShortcuts();
  },

  /* A key pressed while a row waits for its new keys. */
  onRecordKey(e) {
    const id = this._recordingShortcut;
    if (!id) {
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    if (["Shift", "Control", "Alt", "Meta", "AltGraph", "OS", "CapsLock"].includes(e.key) || e.isComposing) {
      return;
    }
    const rows = this.shortcutRows();
    const row = rows.find(r => r.id == id);
    if (e.key == "Escape" && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey) {
      // Esc gives up (Peek's own Esc comes back with its reset button).
      this._recordingShortcut = null;
      this._keysNote = null;
      this.renderShortcuts();
      return;
    }
    const keys = this.keysOfEvent(e, row);
    if (!keys) {
      this._keysNote = { text: "That key cannot be used for a shortcut. Try another." };
      this.renderShortcuts();
      return;
    }
    const problem = this.shortcutProblem(row, keys, rows);
    if (problem) {
      this._keysNote = { ...problem, row, keys };
      this.renderShortcuts();
      return;
    }
    this._recordingShortcut = null;
    this.setShortcut(row, keys);
    this._keysNote = { text: `“${row.label}” is now ${this.prettyKeys(keys)}.` };
    this.renderShortcuts();
  },

  /* Keys from a key press, written as Firefox's own editor writes them (CustomKeysParent). */
  keysOfEvent(e, row) {
    const mac = AppConstants.platform == "macosx";
    const mods = [];
    if (e.altKey) {
      mods.push("alt");
    }
    if (e.ctrlKey) {
      mods.push(mac ? "control" : "accel");
    }
    // Not the Windows key: Firefox ignores it in shortcuts on Windows (bug 1100862).
    if (e.metaKey && !mac) {
      return null;
    }
    if (e.metaKey) {
      mods.push("accel");
    }
    if (e.shiftKey) {
      mods.push("shift");
    }
    const keys = mods.length ? { modifiers: mods.sort().join(",") } : {};
    if (row.defaults.digits) {
      return /^(Digit|Numpad)[1-9]$/.test(e.code) ? { ...keys, digits: true } : keys.modifiers ? keys : null;
    }
    let ch;
    if (row.firefox) {
      // What Firefox's <key> matching will see (as CustomKeysParent records it): the character typed, or
      // with AltGraph (Option on macOS) the letter on the key, and its digit only without Shift.
      const alt = e.getModifierState("AltGraph") && (/^Key[A-Z]$/.test(e.code) || (!e.shiftKey && /^Digit[0-9]$/.test(e.code)));
      ch = alt ? e.code.slice(-1) : [...e.key].length == 1 ? e.key.toUpperCase() : "";
    } else {
      ch = e.key.length == 1 || /^[a-z0-9]$/i.test(e.key) || /^(Key[A-Z]|Digit[0-9])$/.test(e.code) ? this.eventChar(e) : "";
    }
    if (ch && ch.trim()) {
      return { ...keys, key: ch };
    }
    if (e.key == "Backspace" || e.key == "Unidentified" || e.key == "Dead" || e.key == "Process") {
      return null;
    }
    return { ...keys, keycode: this.eventKeycode(e) };
  },

  renderShortcuts() {
    const el = this.el.bind(this);
    const rows = this.shortcutRows();
    const recording = this._recordingShortcut;
    const line = row => {
      const now = recording == row.id;
      const keys = now
        ? el("span", { class: "rec", text: "Press the new keys… (Esc: cancel)" })
        : el("kbd", { text: this.prettyKeys(row.keys) });
      const children = [el("span", { class: "what", text: row.label }), keys];
      if (row.fixed) {
        children.push(el("span", { class: "fixed", text: "Can't be changed" }));
      } else {
        children.push(
          el("button", {
            class: "change",
            text: now ? "Cancel" : "Change",
            "aria-label": `${now ? "Cancel changing" : "Change"} ${row.label}`,
            onclick: () => {
              this._recordingShortcut = now ? null : row.id;
              this._keysNote = null;
              this.renderShortcuts();
              this.keysSheet.querySelector(`[data-id="${CSS.escape(row.id)}"] button.change`)?.focus();
            },
          }),
          el("button", {
            class: "reset",
            title: `Back to ${this.prettyKeys(row.defaults)}`,
            "aria-label": `Reset ${row.label} to ${this.prettyKeys(row.defaults)}`,
            ...(row.custom ? {} : { disabled: "true" }),
            onclick: () => {
              this._recordingShortcut = null;
              this.setShortcut(row, null);
              this._keysNote = { text: `“${row.label}” is back to ${this.prettyKeys(row.defaults)}.` };
              this.renderShortcuts();
            },
          })
        );
      }
      return el("div", { class: "row" + (row.custom ? " custom" : "") + (now ? " now" : ""), "data-id": row.id }, ...children);
    };
    const note = this._keysNote;
    const noteBox = el("div", { class: "note" + (note?.clash || note?.row ? " bad" : ""), role: "status" });
    if (note) {
      noteBox.append(el("span", { text: note.text }));
      const other = note.clash;
      // A swap: the other shortcut takes this one's keys, when they fit it.
      if (other && note.row && !other.defaults.digits && !note.row.defaults.digits) {
        const mine = note.row.keys;
        const theirsProblem = this.shortcutProblem(other, mine, rows.filter(r => r.id != note.row.id));
        if (!theirsProblem) {
          noteBox.append(
            el("button", {
              class: "swap",
              text: `Swap: “${other.label}” gets ${this.prettyKeys(mine)}`,
              onclick: () => {
                this._recordingShortcut = null;
                this.setShortcut(other, mine);
                this.setShortcut(note.row, note.keys);
                this._keysNote = { text: `Swapped: “${note.row.label}” is ${this.prettyKeys(note.keys)}, “${other.label}” is ${this.prettyKeys(mine)}.` };
                this.renderShortcuts();
              },
            })
          );
        }
      }
    }
    const list = this.keysSheet.querySelector(".list");
    const scrolled = list?.scrollTop || 0;
    this.keysSheet.replaceChildren(
      el("h2", { text: "Keyboard shortcuts" }),
      el("p", { text: "Click Change, then press the new keys. They work in every window at once." }),
      el(
        "div",
        { class: "list" },
        el("div", { class: "sec", text: "Arcla" }),
        ...rows.filter(r => !r.firefox).map(line),
        el("div", { class: "sec", text: "Firefox" }),
        ...rows.filter(r => r.firefox).map(line)
      ),
      el(
        "p",
        { class: "more" },
        el("a", {
          href: "about:keyboard",
          text: "All of Firefox's shortcuts…",
          onclick: e => {
            e.preventDefault();
            this.closeShortcuts();
            switchToTabHavingURI("about:keyboard", true, { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
          },
        })
      ),
      noteBox,
      el(
        "div",
        { class: "btns" },
        el("button", { class: "reset-all", text: "Reset all", onclick: () => this.resetAllShortcuts() }),
        el("button", { class: "pri done", text: "Done", onclick: () => this.closeShortcuts() })
      )
    );
    // The list keeps its place while rows change under the pointer.
    this.keysSheet.querySelector(".list").scrollTop = scrolled;
    // The focus stays on the row being recorded (its button was redrawn).
    if (recording) {
      this.keysSheet.querySelector(`[data-id="${CSS.escape(recording)}"] button.change`)?.focus();
    }
  },

  /* ---------- Little Arcla and links from other apps (issues #81, #82; docs/firefox-design.md) ----------
   * Arc's Little Arc and Air Traffic Control. A link another app hands to Arcla goes where its site's rule
   * says (a space, as an ordinary tab, or Little Arcla), else to the default (Little Arcla, or the space on
   * screen). Little Arcla is a small Firefox popup window (no toolbar, so Firefox keeps it out of tab moves
   * and sends its new tabs to a main window) with a bar of Arcla's own: the address, and a button that
   * moves the page into a space. Links clicked inside Arcla never come here.
   *
   * Firefox hands a link from another app to its top main window through browserDOMWindow.openURI with
   * OPEN_EXTERNAL (BrowserContentHandler, handURIToExistingBrowser); a link that starts Arcla, or arrives
   * while no main window is open, comes as a new main window's arguments (startupLinks). */

  PREF_LINK_RULES: "arcla.links.rules",
  PREF_LINK_DEFAULT: "arcla.links.default",
  WINDOW_LITTLE: "arcla-little",
  LITTLE_SIZE: [900, 640],

  /* The links from another app this main window was opened with: addresses on the command line that
   * started Arcla, or a link that came while no main window was open. Firefox has already put them in
   * tabs here (none of its arguments are changed); routeStartupLinks moves those tabs where they go. */
  startupLinks() {
    const firstOfRun = !this.firstWindowTaken();
    const args = window.arguments;
    const first = args?.[0];
    if (!first || window.XULElement.isInstance(first) || PrivateBrowsingUtils.isWindowPrivate(window)) {
      return [];
    }
    const opts = args[1] instanceof Ci.nsIPropertyBag2 ? args[1] : null;
    let urls = [];
    if (first instanceof Ci.nsIArray) {
      // Only in the first main window of this run (session restore may already have opened the others;
      // Places' "Open All in New Window" also passes a list, but later).
      if (firstOfRun) {
        urls = Array.from(first.enumerate(Ci.nsISupportsString), s => s.data);
      }
    } else if (opts?.hasKey("fromExternal") && opts.getPropertyAsBool("fromExternal")) {
      urls = [first instanceof Ci.nsISupportsString ? first.data : String(first)];
    }
    // Each with its place among the window's first tabs, which Firefox opened in this order.
    return urls.map((url, at) => ({ url, at })).filter(l => this.isWebAddress(l.url));
  },

  /* True for every main window but the first one of this run to ask. */
  firstWindowTaken() {
    const { BrowserDOMWindow } = ChromeUtils.importESModule("resource:///modules/BrowserDOMWindow.sys.mjs");
    const taken = !!BrowserDOMWindow.prototype.arclaFirstWindow;
    BrowserDOMWindow.prototype.arclaFirstWindow = true;
    return taken;
  },

  /* Each address's tab (the one showing it, else the one Firefox opened for it), moved to Little Arcla or
   * its space. */
  routeStartupLinks(links, first) {
    const norm = spec => URL.parse(spec)?.href || spec;
    const taken = new Set();
    for (const { url, at } of links) {
      const want = norm(url);
      const shows = t => {
        const b = t.linkedBrowser;
        return [b.currentURI?.spec, b.userTypedValue].some(s => s && norm(s) == want);
      };
      const opened = first[at];
      const tab =
        gBrowser.tabs.find(t => !taken.has(t) && !t.pinned && shows(t)) ||
        (opened?.isConnected && !opened.closing && !opened.pinned && !taken.has(opened) && !this.restoring(opened) ? opened : null);
      if (!tab) {
        this.openExternal(url);
        continue;
      }
      taken.add(tab);
      const to = this.linkPlace(url);
      if (to == "little") {
        this.tabToLittle(tab);
      } else {
        if ((tab.userContextId || 0) != this.containerOf(to)) {
          // Other logins: the page has to load again in any case (and may not have started yet, so
          // there is nothing to carry over). It opens there as a new tab, and this one goes.
          this.openExternal(url);
          gBrowser.removeTab(tab, { animate: false });
        } else {
          this.switchSpace(to);
          this.moveToSpace([tab], to);
          gBrowser.selectedTab = tab;
        }
      }
    }
  },

  setUpLinks() {
    // Each main window decides for itself; the class is shared by all windows, so it is wrapped once.
    try {
      const { BrowserDOMWindow } = ChromeUtils.importESModule("resource:///modules/BrowserDOMWindow.sys.mjs");
      const proto = BrowserDOMWindow.prototype;
      if (!proto.arclaLinks) {
        proto.arclaLinks = true;
        const original = proto.openURI;
        proto.openURI = function (uri, openWindowInfo, where, flags, principal, policyContainer) {
          const arcla = this.win?.Arcla;
          if (
            arcla?._ready &&
            !openWindowInfo &&
            flags & Ci.nsIBrowserDOMWindow.OPEN_EXTERNAL &&
            where != Ci.nsIBrowserDOMWindow.OPEN_NEWTAB_BACKGROUND &&
            (uri?.schemeIs("http") || uri?.schemeIs("https")) &&
            !PrivateBrowsingUtils.isWindowPrivate(this.win)
          ) {
            try {
              return arcla.openExternal(uri.spec, principal);
            } catch (ex) {
              console.error(ex);
            }
          }
          return original.call(this, uri, openWindowInfo, where, flags, principal, policyContainer);
        };
      }
    } catch (ex) {
      console.error(ex);
    }
    const urls = this.startupLinks();
    if (urls.length) {
      // Firefox opened them as the window's first tabs, before the saved session's.
      const first = gBrowser.tabs.slice(0, Math.max(...urls.map(l => l.at)) + 1);
      SessionStore.promiseAllWindowsRestored.then(() => !window.closed && this.routeStartupLinks(urls, first));
    }
    this.setUpLittleKey();
  },

  /* ----- Rules ----- */

  /* "github.com", "github.com/mozilla" from what someone typed or an address; null if it is not a site. */
  siteOf(text) {
    text = String(text || "").trim();
    if (!text || /\s/.test(text)) {
      return null;
    }
    const url = URL.parse(/^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : "https://" + text);
    if (!url || !/^https?:$/.test(url.protocol) || !url.hostname || url.username || url.password) {
      return null;
    }
    const host = url.hostname.toLowerCase().replace(/^www\./, "");
    const path = url.pathname.replace(/\/+$/, "");
    return host + path;
  },

  linkRules() {
    let rules = [];
    try {
      rules = JSON.parse(Services.prefs.getStringPref(this.PREF_LINK_RULES, "[]"));
    } catch (ex) {}
    if (!Array.isArray(rules)) {
      return [];
    }
    return rules.filter(r => r && typeof r.site == "string" && this.siteOf(r.site) == r.site && typeof r.to == "string" && r.to);
  },

  saveLinkRules(rules) {
    Services.prefs.setStringPref(this.PREF_LINK_RULES, JSON.stringify(rules.map(({ site, to }) => ({ site, to }))));
  },

  /* Sends `site` to `to` (a space's id, or "little"); a rule for the same site is replaced. */
  setLinkRule(site, to) {
    site = this.siteOf(site);
    if (!site) {
      return false;
    }
    const rules = this.linkRules().filter(r => r.site != site);
    rules.push({ site, to });
    this.saveLinkRules(rules);
    return true;
  },

  removeLinkRule(site) {
    this.saveLinkRules(this.linkRules().filter(r => r.site != site));
  },

  /* The rule for an address: the most specific one whose site is the address's host (or a domain above
   * it) and whose path, if it has one, the address is at or under. */
  linkRuleFor(spec) {
    const url = URL.parse(spec);
    if (!url) {
      return null;
    }
    const host = url.hostname.toLowerCase().replace(/^www\./, "");
    const path = url.pathname;
    let best = null;
    for (const r of this.linkRules()) {
      const cut = r.site.indexOf("/");
      const rhost = cut < 0 ? r.site : r.site.slice(0, cut);
      const rpath = cut < 0 ? "" : r.site.slice(cut);
      if (host != rhost && !host.endsWith("." + rhost)) {
        continue;
      }
      if (rpath && path != rpath && !path.startsWith(rpath + "/")) {
        continue;
      }
      if (!best || r.site.length > best.site.length) {
        best = r;
      }
    }
    return best;
  },

  /* Where a link from another app goes: "little", or a space's id. */
  linkPlace(spec) {
    const rule = this.linkRuleFor(spec);
    if (rule && (rule.to == "little" || this.spaces.some(s => s.id == rule.to))) {
      return rule.to;
    }
    return Services.prefs.getStringPref(this.PREF_LINK_DEFAULT, "little") == "space" ? this.activeId : "little";
  },

  openExternal(spec, principal) {
    principal ||= Services.scriptSecurityManager.getSystemPrincipal();
    const to = this.linkPlace(spec);
    if (to == "little") {
      this.openLittle(spec, principal);
      return null;
    }
    this.switchSpace(to);
    // Opened like any new tab: at the top of the space, with the space's logins (addTab in setUpLogins).
    const tab = gBrowser.addTab(spec, { triggeringPrincipal: principal, fromExternal: true });
    gBrowser.selectedTab = tab;
    window.focus();
    return tab.linkedBrowser.browsingContext;
  },

  /* ----- The sidebar menu: Links from other apps ----- */

  setUpLinksMenu(sidebarPopup) {
    const menu = document.createXULElement("menu");
    menu.id = "arcla-sidebar-links";
    menu.setAttribute("label", "Links from other apps");
    const popup = document.createXULElement("menupopup");
    popup.id = "arcla-links-menu";
    menu.append(popup);
    sidebarPopup.append(menu);
    popup.addEventListener("popupshowing", e => {
      if (e.target == popup) {
        this.fillLinksMenu(popup);
      }
    });
  },

  linkPlaceName(to) {
    if (to == "little") {
      return "Little Arcla";
    }
    return this.spaces.find(s => s.id == to)?.name || "(deleted space)";
  },

  fillLinksMenu(popup) {
    const item = (label, run, { id, type, checked, name, disabled } = {}) => {
      const mi = document.createXULElement("menuitem");
      mi.setAttribute("label", label);
      if (id) {
        mi.id = id;
      }
      if (type) {
        mi.setAttribute("type", type);
        mi.setAttribute("name", name);
        if (checked) {
          mi.setAttribute("checked", "true");
        }
      }
      if (disabled) {
        mi.setAttribute("disabled", "true");
      }
      if (run) {
        mi.addEventListener("command", run);
      }
      return mi;
    };
    // Little Arcla, then each space: the places a site can be sent to.
    const places = (chosen, run, group) => [
      item("Little Arcla", () => run("little"), { type: "radio", name: group, checked: chosen == "little" }),
      ...this.spaces.map(sp => item(sp.name || "Space", () => run(sp.id), { type: "radio", name: group, checked: chosen == sp.id })),
    ];
    const submenu = (label, id, children) => {
      const m = document.createXULElement("menu");
      m.setAttribute("label", label);
      if (id) {
        m.id = id;
      }
      const p = document.createXULElement("menupopup");
      p.append(...children);
      m.append(p);
      return m;
    };
    const space = Services.prefs.getStringPref(this.PREF_LINK_DEFAULT, "little") == "space";
    const setDefault = v => Services.prefs.setStringPref(this.PREF_LINK_DEFAULT, v);
    popup.replaceChildren(
      item("Open in Little Arcla", () => setDefault("little"), { id: "arcla-links-default-little", type: "radio", name: "arcla-links-default", checked: !space }),
      item("Open in the current space", () => setDefault("space"), { id: "arcla-links-default-space", type: "radio", name: "arcla-links-default", checked: space }),
      document.createXULElement("menuseparator")
    );
    const rules = this.linkRules().sort((a, b) => a.site.localeCompare(b.site));
    if (!rules.length) {
      popup.append(item("No sites yet", null, { id: "arcla-links-none", disabled: true }));
    }
    for (const r of rules) {
      const m = submenu(`${r.site} → ${this.linkPlaceName(r.to)}`, null, [
        ...places(r.to, to => this.setLinkRule(r.site, to), "arcla-links-rule"),
        document.createXULElement("menuseparator"),
        item("Remove", () => this.removeLinkRule(r.site), { id: "" }),
      ]);
      m.classList.add("arcla-links-rule");
      m.setAttribute("arcla-site", r.site);
      popup.append(m);
    }
    popup.append(document.createXULElement("menuseparator"));
    let here = null;
    try {
      const uri = gBrowser.selectedBrowser.currentURI;
      here = /^https?$/.test(uri.scheme) ? this.siteOf(uri.host) : null;
    } catch (ex) {}
    if (here) {
      const rule = this.linkRules().find(r => r.site == here);
      popup.append(submenu(`Send ${here} to`, "arcla-links-send", places(rule?.to, to => this.setLinkRule(here, to), "arcla-links-send")));
    }
    popup.append(item("Add a Site…", () => this.promptLinkRule(), { id: "arcla-links-add" }));
  },

  promptLinkRule() {
    const value = { value: "" };
    const ok = Services.prompt.prompt(
      window,
      "Add a Site",
      `Links to this site from other apps will open in ${this.activeSpace.name || "this space"}. ` +
        "A site, or a site with a path (github.com/mozilla):",
      value,
      null,
      {}
    );
    if (ok && !this.setLinkRule(value.value, this.activeId)) {
      Services.prompt.alert(window, "Add a Site", `“${value.value}” is not a web site.`);
    }
  },

  /* ----- Little Arcla ----- */

  /* Opens a Little Arcla on `spec`, or empty with its address box ready (the quick search). */
  openLittle(spec = null, principal = null) {
    const opts = Cc["@mozilla.org/hash-property-bag;1"].createInstance(Ci.nsIWritablePropertyBag2);
    opts.setPropertyAsBool("arclaLittle", true);
    if (!spec) {
      opts.setPropertyAsBool("arclaQuick", true);
    }
    return window.openDialog(
      AppConstants.BROWSER_CHROME_URL,
      "_blank",
      this.littleFeatures(),
      spec,
      opts,
      null,
      null,
      false,
      this.activeSpace.container || 0,
      null,
      null,
      principal || Services.scriptSecurityManager.getSystemPrincipal()
    );
  },

  /* Moves a tab of this window into a Little Arcla, without loading it again (Firefox's tab adoption, as
   * when a tab is dragged out of the window). The window keeps a tab of its own. */
  tabToLittle(tab) {
    if (gBrowser.tabs.length == 1) {
      this.openBlankTab(this.activeId);
    }
    const opts = Cc["@mozilla.org/hash-property-bag;1"].createInstance(Ci.nsIWritablePropertyBag2);
    opts.setPropertyAsBool("arclaLittle", true);
    return window.openDialog(AppConstants.BROWSER_CHROME_URL, "_blank", this.littleFeatures(), tab, opts);
  },

  littleFeatures() {
    const [w, h] = this.LITTLE_SIZE;
    const left = Math.round(screen.availLeft + Math.max(0, (screen.availWidth - w) / 2));
    const top = Math.round(screen.availTop + Math.max(0, (screen.availHeight - h) / 2));
    return `chrome,dialog=no,resizable,minimizable,titlebar,close,width=${w},height=${h},left=${left},top=${top}`;
  },

  /* The main window a Little Arcla belongs to: the one used last. */
  mainWindow() {
    const win = BrowserWindowTracker.getTopWindow({ allowPopups: false, private: false });
    return win?.Arcla?._ready ? win : null;
  },

  /* In a popup window: is it a Little Arcla? One opened by openLittle says so in its arguments; one
   * restored from the session, in its saved window value. */
  littleInit() {
    const opts = window.arguments?.[1];
    if (opts instanceof Ci.nsIPropertyBag2 && opts.hasKey("arclaLittle")) {
      this.makeLittle();
      return;
    }
    const check = () => {
      try {
        if (SessionStore.getCustomWindowValue(window, this.WINDOW_LITTLE) == "1") {
          this.makeLittle();
        }
      } catch (ex) {}
    };
    check();
    window.addEventListener("SSWindowRestored", check);
  },

  makeLittle() {
    if (this._little) {
      return;
    }
    this._little = true;
    const root = document.documentElement;
    root.setAttribute(this.WINDOW_LITTLE, "true");
    try {
      SessionStore.setCustomWindowValue(window, this.WINDOW_LITTLE, "1");
    } catch (ex) {}
    const h = (tag, props = {}) => Object.assign(document.createElementNS("http://www.w3.org/1999/xhtml", tag), props);
    const bar = h("div", { id: "arcla-little-bar" });
    this.littleIcon = h("span", { className: "arcla-little-icon" });
    const address = (this.littleAddress = h("input", { id: "arcla-little-address", type: "text", spellcheck: false }));
    address.setAttribute("placeholder", "Search or enter address");
    address.setAttribute("aria-label", "Address");
    const open = (this.littleOpen = h("button", { id: "arcla-little-open" }));
    const more = h("button", { id: "arcla-little-more", title: "Open in another space" });
    more.setAttribute("aria-label", "Open in another space");
    bar.append(this.littleIcon, address, open, more);
    document.getElementById("navigator-toolbox").after(bar);

    const spaces = document.createXULElement("menupopup");
    spaces.id = "arcla-little-spaces";
    document.getElementById("mainPopupSet").append(spaces);
    spaces.addEventListener("popupshowing", e => {
      if (e.target != spaces) {
        return;
      }
      const main = this.mainWindow();
      spaces.replaceChildren(
        ...(main?.Arcla.spaces || []).map(sp => {
          const mi = document.createXULElement("menuitem");
          mi.setAttribute("label", `Open in ${sp.name || "Space"}`);
          mi.setAttribute("arcla-space", sp.id);
          mi.addEventListener("command", () => this.littleToSpace(sp.id));
          return mi;
        })
      );
    });
    open.addEventListener("click", () => this.littleToSpace(this.mainWindow()?.Arcla.activeId));
    more.addEventListener("click", () => spaces.openPopup(more, "after_end"));

    address.addEventListener("focus", () => address.select());
    address.addEventListener("keydown", e => {
      if (e.key == "Enter") {
        e.preventDefault();
        this.littleGo(address.value);
      } else if (e.key == "Escape") {
        this.fillLittleBar();
        gBrowser.selectedBrowser.focus();
      }
    });

    gBrowser.addProgressListener({
      onLocationChange: (webProgress) => {
        if (webProgress.isTopLevel) {
          this.fillLittleBar();
        }
      },
    });
    gBrowser.tabContainer.addEventListener("TabAttrModified", () => this.fillLittleBar());
    window.addEventListener("activate", () => this.fillLittleBar());
    this.setUpLittleKey();
    this.fillLittleBar();
    // The quick search: an empty Little Arcla waits for an address.
    const opts = window.arguments?.[1];
    if (opts instanceof Ci.nsIPropertyBag2 && opts.hasKey("arclaQuick")) {
      address.focus();
    }
  },

  /* The bar: the address, and the space on screen in the main window, in that space's colours. */
  fillLittleBar() {
    if (!this._little) {
      return;
    }
    const tab = gBrowser.selectedTab;
    const browser = tab.linkedBrowser;
    if (document.activeElement != this.littleAddress) {
      let spec = "";
      try {
        spec = this.isEmptyPage(browser) ? browser.userTypedValue || "" : Services.io.createExposableURI(browser.currentURI).displaySpec;
      } catch (ex) {}
      this.littleAddress.value = spec;
    }
    try {
      this.updateLetter(tab);
    } catch (ex) {}
    this.littleIcon.replaceChildren(this.iconOf(tab));
    this.littleIcon.hidden = this.isEmptyPage(browser);
    const main = this.mainWindow();
    const sp = main?.Arcla.activeSpace;
    this.littleOpen.textContent = `Open in ${sp?.name || "Space"}`;
    this.littleOpen.disabled = !sp;
    const root = document.documentElement;
    if (main) {
      const from = main.document.documentElement;
      for (const k of ["--arcla-bg1", "--arcla-bg2", "--arcla-fg", "--arcla-muted", "--arcla-accent"]) {
        root.style.setProperty(k, from.style.getPropertyValue(k));
      }
      root.setAttribute("arcla-mode", from.getAttribute("arcla-mode") || "light");
    }
  },

  /* Enter in the address box: an address, or a search with the default search engine. */
  littleGo(text) {
    text = text.trim();
    if (!text) {
      return;
    }
    let uri = null;
    try {
      const info = Services.uriFixup.getFixupURIInfo(
        text,
        Ci.nsIURIFixup.FIXUP_FLAG_ALLOW_KEYWORD_LOOKUP | Ci.nsIURIFixup.FIXUP_FLAG_FIX_SCHEME_TYPOS
      );
      uri = info.preferredURI;
    } catch (ex) {}
    if (!uri || !(uri.schemeIs("http") || uri.schemeIs("https"))) {
      return;
    }
    gBrowser.selectedBrowser.fixupAndLoadURIString(uri.spec, {
      triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal(),
    });
    gBrowser.selectedBrowser.focus();
  },

  /* The button: the page becomes a tab of the space, at the top of its list, and this window closes. */
  littleToSpace(id) {
    const main = this.mainWindow();
    if (!main || !id) {
      return;
    }
    main.Arcla.takeLittle(gBrowser.selectedTab, id);
  },

  /* In the main window: take a Little Arcla's page as a tab of space `id`, without loading it again. */
  takeLittle(tab, id) {
    const sp = this.spaces.find(s => s.id == id);
    if (!sp) {
      return null;
    }
    this.switchSpace(id);
    const at = this.topPlace({});
    const moved = gBrowser.adoptTab(tab, { tabIndex: at ?? undefined, selectTab: true });
    if (!moved) {
      return null;
    }
    this.setSpace(moved, id);
    if ((moved.userContextId || 0) != (sp.container || 0)) {
      this.reopen([[moved, sp.container || 0]]);
    }
    this.applySpace();
    window.focus();
    return moved;
  },

  /* Ctrl+Alt+N (Cmd+Option+N on macOS, as in Arc): an empty Little Arcla for a quick search. The keys are
   * SHORTCUTS' littleArc, which the shortcut editor can change. */
  setUpLittleKey() {
    this.watchShortcuts();
    window.addEventListener(
      "keydown",
      e => {
        if (this._recordingShortcut || !this.shortcutMatches(e, this.keysFor("littleArc"))) {
          return;
        }
        const main = this._little ? this.mainWindow() : window;
        if (!main?.Arcla._ready || PrivateBrowsingUtils.isWindowPrivate(main)) {
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        main.Arcla.openLittle();
      },
      true
    );
  },
};

if (window.gBrowserInit?.delayedStartupFinished) {
  Arcla.init();
} else {
  const onStartup = subject => {
    if (subject == window) {
      Services.obs.removeObserver(onStartup, "browser-delayed-startup-finished");
      Arcla.init();
    }
  };
  Services.obs.addObserver(onStartup, "browser-delayed-startup-finished");
}
