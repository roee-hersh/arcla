/* Arcla's window behaviour on top of Firefox's browser window. Loaded by browser.xhtml.
 *
 * Firefox supplies the tabs, the address bar and the sidebar. This file adds:
 *   - spaces: each tab belongs to one space; only the active space's tabs are shown,
 *     using Firefox's own hidden-tab support. Each space has a colour theme.
 *   - pinned tabs: rows kept above the divider. (Firefox's own "pinned" tabs are
 *     the favorites grid, shared by all spaces.)
 *   - the pieces of the sidebar Firefox does not have: space header, divider with
 *     Clear, space switcher.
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
  WINDOW_ACTIVE: "arcla-active-space",

  spaces: [],
  activeId: null,
  lastTab: new Map(), // space id -> the tab last selected there

  init() {
    // Popups opened by pages have no sidebar; they keep Firefox's own layout.
    if (this._ready || !window.toolbar.visible) {
      return;
    }
    this._ready = true;
    document.documentElement.setAttribute("arcla", "true");

    this.loadState();
    this.trackLayout();
    this.setUpToolbar();
    this.buildSidebar();
    this.setUpTabs();
    this.setUpTabMenu();
    this.setUpTabDrops();
    this.setUpCommandBar();
    this.setUpKeys();

    this.darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
    this.darkQuery.addEventListener("change", () => this.applyTheme());
    this.watchThemes();

    this.restoreActiveSpace();
    this.render();
    this.applySpace();
  },

  /* ---------- State ---------- */

  loadState() {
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
      }));
    if (!this.spaces.length) {
      this.spaces = [this.newSpace("Personal", "lavender")];
    }
  },

  saveState() {
    this._saved = JSON.stringify(this.spaces);
    Services.prefs.setStringPref(this.PREF_SPACES, this._saved);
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
    this.loadSpaces();
    this._saved = JSON.stringify(this.spaces);
    if (!this.spaces.some(s => s.id == this.activeId)) {
      this.activeId = this.spaces[0].id;
    }
    // Tabs of a space deleted elsewhere join the space on screen.
    for (const tab of gBrowser.tabs) {
      if (!this.spaces.some(s => s.id == this.spaceOf(tab))) {
        this.setSpace(tab, this.activeId);
      }
    }
    this.render();
    this.applySpace();
  },

  newSpace(name, color) {
    return { id: "s" + Date.now().toString(36) + Math.floor(Math.random() * 1e6).toString(36), name, icon: "", color, mode: "auto", theme: null };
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
        onclick: () => this.newFolder(),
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
      el("button", { id: "arcla-clear", title: "Close all unpinned tabs", text: "Clear", onclick: () => this.clearTabs() })
    );
    periphery.prepend(this.divider);
    this.periphery = periphery;

    // Space switcher at the bottom.
    this.dots = el("div", { id: "arcla-space-dots" });
    this.bottom = el(
      "div",
      { id: "arcla-bottom" },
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
    this.spaceIcon.replaceChildren(sp.icon ? document.createTextNode(sp.icon) : el("span", { class: "dot" }));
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
  },

  /* The one place that says whether a space is drawn dark: a Firefox theme decides by its own
   * colours, a colour space by its Appearance (Auto follows the system). */
  isDark(sp = this.activeSpace) {
    const p = this.themePaletteOf(sp);
    if (p) {
      return p.dark;
    }
    return sp.mode == "dark" || (sp.mode != "light" && this.darkQuery.matches);
  },

  applyTheme() {
    const sp = this.activeSpace;
    const t = this.THEMES.find(x => x.id == sp.color) || this.THEMES[0];
    const dark = this.isDark(sp);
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
    const accent =
      [c.tab_line, c.popup_highlight, c.icons_attention, c.toolbar_field_border_focus, c.icons]
        .map(rgba)
        .find(x => x && x.a > 0.5 && contrast(x, bg) >= 2) || fg;
    return {
      bg1: fmt(bg1),
      bg2: fmt(bg2),
      fg: fmt(fg),
      muted: fmt(muted),
      accent: fmt({ ...accent, a: 1 }),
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
        const blank =
          isBlankPageURL(tab.linkedBrowser.currentURI.spec) && !tab.hasAttribute("busy") && !tab.hasAttribute("pending");
        tab.toggleAttribute("arcla-opened-blank", blank);
      } catch (ex) {}
      this.markBlank(tab);
    }
    container.addEventListener("TabOpen", e => {
      // Only a tab opened without an address (New Tab) may close itself when left: see closeIfBlank.
      // One opened on a link is blank too at this point, but already has its load under way.
      const opened = e.target;
      setTimeout(() => {
        const browser = opened.linkedBrowser;
        let blank = false;
        try {
          blank = isBlankPageURL(browser.currentURI.spec) && !browser.webProgress?.isLoadingDocument && !opened.hasAttribute("busy") && !opened.hasAttribute("pending");
        } catch (ex) {}
        opened.toggleAttribute("arcla-opened-blank", blank);
        this.markBlank(opened);
      }, 0);
      // A blank page loads too, briefly, and reports nothing when it is done: look again shortly.
      for (const ms of [300, 1500]) {
        setTimeout(() => opened.isConnected && this.markBlank(opened), ms);
      }
      this.adoptTab(e.target, false);
      // Wait a turn: the tab that fills an empty space is marked just after it opens.
      Promise.resolve().then(() => {
        if (!e.target.hasAttribute(this.TAB_PLACEHOLDER) && !e.target.closing) {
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
        if (webProgress.isTopLevel && tab?.hasAttribute(this.TAB_PLACEHOLDER) && !isBlankPageURL(uri.spec)) {
          this.setPlaceholder(tab, false);
          this.updateDivider();
        }
      },
    });
    container.addEventListener("SSTabRestoring", e => {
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
    const label = (tab.label || "").trim();
    let blank = true;
    try {
      blank = isBlankPageURL(tab.linkedBrowser.currentURI.spec);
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

  /* A folder is a Firefox tab group, started from the tab on screen. */
  newFolder(tab = gBrowser.selectedTab) {
    if (tab.pinned || tab.hasAttribute(this.TAB_PLACEHOLDER) || tab.group) {
      tab = gBrowser.addTrustedTab("about:blank", { skipAnimation: true });
      this.setSpace(tab, this.activeId);
    }
    // At the top of the pinned section.
    const first = this.tabsIn(this.activeId).find(t => t != tab && !t.group && this.isRowPinned(t));
    const group = gBrowser.addTabGroup([tab], {
      label: "New Folder",
      color: "grey",
      insertBefore: first || tab,
      showCreateUI: true,
    });
    this.scheduleApply();
    return group;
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
          run(tab.multiselected ? gBrowser.selectedTabs : [tab]);
        }
      });
      return mi;
    };
    const sep = document.createXULElement("menuseparator");
    sep.id = "arcla-ctx-sep";
    menu.prepend(
      item("arcla-ctx-favorite", tabs => this.setFavorite(tabs, !tabs[0].pinned)),
      item("arcla-ctx-pin", tabs => tabs.forEach(t => this.setPinned(t, !this.isRowPinned(tabs[0])))),
      item("arcla-ctx-folder", tabs => this.newFolder(tabs[0])),
      item("arcla-ctx-unfolder", tabs => tabs.forEach(t => t.group && gBrowser.ungroupTab(t))),
      sep
    );
    menu.addEventListener("popupshowing", e => {
      if (e.target == menu && TabContextMenu.contextTab) {
        this.updateTabMenu(TabContextMenu.contextTab);
      }
    });
  },

  updateTabMenu(tab) {
    const set = (id, label, hidden) => {
      const mi = document.getElementById(id);
      mi.setAttribute("label", label);
      mi.hidden = hidden;
    };
    set("arcla-ctx-favorite", tab.pinned ? "Remove from Favorites" : "Add to Favorites", false);
    set("arcla-ctx-pin", this.isRowPinned(tab) ? "Unpin" : "Pin", tab.pinned || !!tab.group);
    set("arcla-ctx-folder", "Move to New Folder", tab.pinned || !!tab.group);
    set("arcla-ctx-unfolder", "Remove from Folder", !tab.group);
  },

  setFavorite(tabs, on) {
    for (const tab of tabs) {
      if (on && !tab.pinned) {
        gBrowser.pinTab(tab);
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
        this.endTabDrag();
        drop(tabs.filter(t => t.isConnected && !t.closing));
      });
      side.append(z);
      return z;
    };
    // The favorites stay as they are; a dashed tile shows the place the dragged tab would take.
    this.favDrop = zone("arcla-fav-drop", "", tabs => this.setFavorite(tabs, true));
    this.favTile = this.el("div", { class: "tile" });
    this.favDrop.append(this.favTile);
    this.favDrop.onover = () => this.setFavGrow(true);
    this.favDrop.onout = () => this.setFavGrow(false);
    // What follows the pointer is the row itself (or its tile), not a thumbnail of the page.
    this.noDragImage = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
    this.noDragImage.width = this.noDragImage.height = 1;
    this.pinDrop = zone("arcla-pin-drop", "Pin", tabs => {
      for (const tab of tabs) {
        if (tab.pinned) {
          gBrowser.unpinTab(tab);
          this.setSpace(tab, this.activeId);
        }
        if (tab.group) {
          gBrowser.ungroupTab(tab);
        }
        this.setPinned(tab, true);
      }
      this.scheduleApply();
    });

    const place = (z, r) => {
      const s = side.getBoundingClientRect();
      Object.assign(z.style, {
        left: s.x + 8 + "px",
        width: s.width - 16 + "px",
        top: r.y + "px",
        height: r.height + "px",
      });
      z.hidden = false;
    };
    gBrowser.tabContainer.addEventListener("dragstart", e => {
      // A drag that starts on the title has the text itself as its target, not an element.
      const from = e.target.nodeType == Node.ELEMENT_NODE ? e.target : e.target.parentElement;
      const tab = from?.closest(".tabbrowser-tab");
      if (!tab || !e.dataTransfer?.types.includes(TAB_TYPE)) {
        return;
      }
      this._dragTabs = tab.multiselected ? gBrowser.selectedTabs : [tab];
      e.dataTransfer.setDragImage(this.noDragImage, 0, 0);
      this.fillFavTile(tab);
      // Before Firefox measures the rows (on the first dragover): see the gap rules in arcla.css.
      this._midFrozen = this.divider.getBoundingClientRect().top;
      if (this._dragTabs.includes(this._gapTab)) {
        const next = this.tabsIn(this.activeId).find(
          t =>
            !this.isRowPinned(t) &&
            !t.hidden &&
            !t.hasAttribute("arcla-blank") &&
            !t.hasAttribute(this.TAB_PLACEHOLDER) &&
            !this._dragTabs.includes(t)
        );
        next?.setAttribute("arcla-gap-next", "true");
      }
      this.scheduleMid();
      // After Firefox has started the drag: changing the document inside dragstart can cancel it.
      setTimeout(() => {
        if (!this._dragTabs) {
          return;
        }
        if (!tab.pinned) {
          this.placeFavDrop();
        }
        // With rows already pinned, a tab is pinned by dropping it between them. The slot on the
        // divider is for when there is nothing to drop between (and for a favorite on its way down).
        const anyPinned = this.tabsIn(this.activeId).some(t => this.isRowPinned(t) && !this._dragTabs.includes(t));
        if (tab.pinned || (!this.isRowPinned(tab) && !anyPinned)) {
          const d = this.divider.getBoundingClientRect();
          place(this.pinDrop, { y: d.y + d.height / 2 - 15, height: 30 });
        }
      }, 0);
    });
    for (const type of ["dragend", "drop"]) {
      // After the zone's own drop handler, which still needs the dragged tabs.
      window.addEventListener(
        type,
        e => {
          const tabs = type == "drop" && !e.target.closest?.(".arcla-drop") ? this._dragTabs : null;
          const y = e.clientY;
          // The tab was showing as a favorite tile when it was let go, but the drop itself went to
          // something else (the list had just moved to make room): it still becomes a favorite.
          const asFavorite = !!this._favGrow;
          setTimeout(() => {
            if (tabs && asFavorite) {
              this.setFavorite(
                tabs.filter(t => t.isConnected && !t.closing),
                true
              );
            } else if (tabs) {
              this.dropAboveFirstRow(tabs, y);
            }
            this.endTabDrag();
          }, 0);
        },
        true
      );
    }
  },

  /* The next free place among the favorites (four to a row, 8 apart), and around it and the grid
   * the area that takes the drop. When the row is full, or there are no favorites yet, the next
   * place is the first of a new row: it shows as a short stub under the grid, and the list moves
   * down to make room for the row while the pointer is over the favorites (setFavGrow). */
  placeFavDrop() {
    const side = document.getElementById("sidebar-container").getBoundingClientRect();
    const strip = document.getElementById("tabbrowser-tabs").getBoundingClientRect();
    const favs = gBrowser.tabs.filter(t => t.pinned && !t.hidden);
    const n = favs.length;
    // Favorites fill their row; while a tab is dragged they move up to leave the next place free.
    this._favRoom = true;
    const cols = this.updateFavCols();
    const width = (side.width - 16 - 8 * (cols - 1)) / cols;
    const left = side.x + 8;
    const top = n ? favs[0].getBoundingClientRect().top : strip.top + 10;
    const rows = Math.ceil(n / 4);
    const newRow = n % 4 == 0;
    this._favGrowBy = !newRow ? 0 : n ? 52 : 54;
    const grown = newRow && this._favGrow;
    // A new row shows its tile only once the pointer is over the favorites and the list has made
    // room: there is nowhere to draw it before that (a squashed stub read as a glitch).
    const tile = newRow
      ? { x: left, y: top + rows * 52, height: grown ? 44 : 0 }
      : { x: left + (n % 4) * (width + 8), y: top + (rows - 1) * 52, height: 44 };
    const zoneTop = top - 4;
    // Collapsed, the drop area reaches half way down the space name so that it is easy to enter.
    const zoneBottom = newRow && !grown ? this.spaceHead.getBoundingClientRect().top + 14 : tile.y + tile.height + 4;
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

  /* Favorites fill their row, as in Arc: one is a wide tile, two are halves, four or more are
   * quarters. While a tab is dragged towards them, one more place is kept free for it. */
  updateFavCols() {
    const n = gBrowser.tabs.filter(t => t.pinned && !t.hidden && !t.closing).length;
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
    const image = tab.getAttribute("image");
    let icon;
    if (image && !tab.hasAttribute("busy")) {
      icon = document.createElementNS("http://www.w3.org/1999/xhtml", "img");
      icon.src = image;
    } else {
      icon = this.el("span", { class: "letter", text: tab.getAttribute("arcla-letter") || "" });
      icon.style.background = `hsl(${tab.style.getPropertyValue("--arcla-letter-hue") || 250} 60% 40%)`;
    }
    this.favTile.replaceChildren(icon);
  },

  /* Firefox lets a dragged tab travel above the first row (its list starts at the favorites here),
   * and a tab dropped up there overlaps no row, so Firefox leaves it where it was. Dropped above
   * the middle of the first row, it becomes the first row. */
  dropAboveFirstRow(tabs, y) {
    const list = document.getElementById("tabbrowser-arrowscrollbox");
    const first = [...list.children].find(e =>
      e.localName == "tab-group"
        ? e.tabs.some(t => this.spaceOf(t) == this.activeId)
        : e.classList.contains("tabbrowser-tab") && !e.hidden && this.spaceOf(e) == this.activeId
    );
    const box = first?.localName == "tab-group" ? first.querySelector(".tab-group-label-container") : first;
    const rect = box?.getBoundingClientRect();
    const head = this.spaceHead.getBoundingClientRect();
    if (!rect?.height || y < head.top || y > rect.top + rect.height / 2) {
      return;
    }
    const above = first.localName == "tab-group" || this.isRowPinned(first);
    for (const tab of tabs.filter(t => t.isConnected && !t.closing && !t.pinned && t != first).reverse()) {
      if (tab.group) {
        gBrowser.ungroupTab(tab);
      }
      this._ordering = true;
      try {
        gBrowser.moveTabBefore(tab, first);
      } finally {
        this._ordering = false;
      }
      this.setPinned(tab, above);
    }
  },

  endTabDrag() {
    this.setFavGrow(false);
    if (this._dragTabs) {
      this._midFrozen = undefined;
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
      this.scheduleApply();
    }
    this._dragTabs = null;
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
    }
  },

  spaceOf(tab) {
    return tab.getAttribute(this.TAB_SPACE);
  },

  setSpace(tab, id) {
    tab.setAttribute(this.TAB_SPACE, id);
    SessionStore.setCustomTabValue(tab, this.TAB_SPACE, id);
  },

  /* Above the divider: pinned rows and the tabs inside folders. */
  isRowPinned(tab) {
    return (tab.hasAttribute(this.TAB_PINNED) || !!tab.group) && !tab.pinned;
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
    const id = this.activeId;
    const selected = gBrowser.selectedTab;
    if (!selected.pinned && this.spaceOf(selected) != id) {
      const mine = this.tabsIn(id);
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
        continue;
      }
      if (this.spaceOf(tab) == id) {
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
  },

  /* Firefox always needs one tab on screen. An empty space gets a blank one that is not
   * listed in the sidebar; it becomes an ordinary tab once it loads a page, and goes away
   * when another tab is opened in the space. */
  openBlankTab(spaceId) {
    const tab = gBrowser.addTrustedTab("about:blank", { skipAnimation: true });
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
      if (tab != except && tab.hasAttribute(this.TAB_PLACEHOLDER)) {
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
    const items = () =>
      [...list.children].filter(e =>
        isFolder(e)
          ? e.tabs.some(t => this.spaceOf(t) == this.activeId)
          : e.classList.contains("tabbrowser-tab") && this.spaceOf(e) == this.activeId
      );
    const above = e => isFolder(e) || this.isRowPinned(e);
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
    const mine = this.tabsIn(this.activeId);
    const loose = mine.filter(
      t => !this.isRowPinned(t) && !t.hasAttribute(this.TAB_PLACEHOLDER) && !t.hasAttribute("arcla-blank")
    );
    const side = document.getElementById("sidebar-container");
    side.toggleAttribute("arcla-has-tabs", !!loose.length);
    // The first row below the divider keeps a gap above itself for the divider and New Tab.
    const first = mine.find(
      t => !this.isRowPinned(t) && !t.hidden && !t.hasAttribute(this.TAB_PLACEHOLDER) && !t.hasAttribute("arcla-blank")
    );
    for (const tab of gBrowser.tabs) {
      tab.toggleAttribute("arcla-gap", tab == first);
    }
    side.toggleAttribute("arcla-gap", !!first);
    this._gapTab = first;
    this.scheduleMid();
  },

  /* The divider and New Tab are drawn in the gap above the first unpinned row, but stay inside
   * Firefox's box at the end of the list (see arcla.css): move them up by the distance between. */
  placeMid() {
    const gap = this._gapTab;
    const current = this._midTop || 0;
    let top = 0;
    if (gap?.isConnected && gap.hasAttribute("arcla-gap")) {
      // The divider and New Tab stay right above the first unpinned row, also while rows part for a
      // dragged tab (a row pinned or unpinned by the drag moves that first row up or down a place).
      // While that first row is itself the one in the air, the next one stands in for it; with none,
      // they stay where they were.
      let anchor = gap;
      if (this._dragTabs?.includes(gap)) {
        anchor = gBrowser.tabs.find(t => t.hasAttribute("arcla-gap-next"));
      }
      const box = anchor?.getBoundingClientRect();
      // (A row that is not drawn has no place to follow.)
      const target = box?.height ? box.top - 51 : (this._midFrozen ?? this.divider.getBoundingClientRect().top);
      top = Math.round((current + target - this.divider.getBoundingClientRect().top) * 100) / 100;
    }
    if (top != current) {
      this._midTop = top;
      this.periphery.style.setProperty("--arcla-mid-top", top + "px");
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
      blank =
        !tab.pinned &&
        isBlankPageURL(browser.currentURI.spec) &&
        !browser.webProgress?.isLoadingDocument &&
        !tab.hasAttribute("busy") &&
        !tab.hasAttribute("pending");
    } catch (e) {}
    if (tab.hasAttribute("arcla-blank") != blank) {
      tab.toggleAttribute("arcla-blank", blank);
      this.updateDivider();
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
        isBlankPageURL(browser.currentURI.spec) &&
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
    if (tab.pinned) {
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
    if (this._ordering || tab.pinned || tab.group || this.spaceOf(tab) != this.activeId) {
      return;
    }
    const mine = this.tabsIn(this.activeId).filter(t => !t.group);
    const i = mine.indexOf(tab);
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
    tab.toggleAttribute(this.TAB_PINNED, on);
    SessionStore.setCustomTabValue(tab, this.TAB_PINNED, on ? "1" : "");
    this.orderPinned();
    this.updateDivider();
  },

  togglePinned(tab = gBrowser.selectedTab) {
    this.setPinned(tab, !this.isRowPinned(tab));
  },

  clearTabs() {
    const loose = this.tabsIn(this.activeId).filter(t => !this.isRowPinned(t) && !t.hasAttribute(this.TAB_PLACEHOLDER));
    if (!loose.length) {
      return;
    }
    // Keep something on screen: a pinned row if there is one, otherwise a fresh blank tab.
    if (loose.includes(gBrowser.selectedTab)) {
      const keep = this.tabsIn(this.activeId).find(t => this.isRowPinned(t));
      gBrowser.selectedTab = keep || this.openBlankTab(this.activeId);
    }
    gBrowser.removeTabs(loose, { animate: false });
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
    const sp = this.newSpace("Space " + (this.spaces.length + 1), color);
    this.spaces.push(sp);
    this.switchSpace(sp.id);
    this.openEditor(document.getElementById("arcla-space-more"));
  },

  deleteSpace(id) {
    if (this.spaces.length < 2) {
      return;
    }
    const i = this.spaces.findIndex(s => s.id == id);
    const heir = this.spaces[i == 0 ? 1 : i - 1];
    // Its tabs are kept: they move to the neighbouring space. The blank stand-in of an
    // empty space is not a tab anyone opened; it is closed once the heir is on screen.
    const blanks = [];
    for (const tab of this.tabsIn(id)) {
      if (tab.hasAttribute(this.TAB_PLACEHOLDER)) {
        blanks.push(tab);
      } else {
        this.setSpace(tab, heir.id);
      }
    }
    this.spaces.splice(i, 1);
    this.lastTab.delete(id);
    this.activeId = heir.id;
    this.saveState();
    this.render();
    this.applySpace();
    for (const tab of blanks) {
      if (!tab.selected && !tab.closing) {
        gBrowser.removeTab(tab, { animate: false });
      }
    }
  },

  openEditor(anchor) {
    const el = this.el.bind(this);
    const sp = this.activeSpace;
    // Which half of the Look switch is showing. Choosing Theme alone changes nothing until a theme is picked.
    let look = sp.theme ? "theme" : "colour";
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
    };
    const icon = el("input", { id: "arcla-sp-icon", type: "text", maxlength: "8", placeholder: "●", value: sp.icon });
    const name = el("input", { id: "arcla-sp-name", type: "text", maxlength: "40", value: sp.name });
    icon.addEventListener("input", () => {
      sp.icon = icon.value.trim();
      update();
    });
    name.addEventListener("input", () => {
      sp.name = name.value.trim() || "Space";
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
      el("div", { class: "look-theme" }, themeList, getMore)
    );
    fillThemes();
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

  /* ---------- Command bar ---------- */

  /* Firefox's address bar is the command bar. It opens in the middle of the page for a new tab,
   * and in the address pill itself when editing the address of a page, as in Arc. */
  setUpCommandBar() {
    const root = document.documentElement;
    const place = () => {
      const blank = isBlankPageURL(gBrowser.selectedBrowser.currentURI.spec);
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
    gURLBar.inputField.addEventListener("focus", place, true);
    // Firefox keeps the bar focused across a tab switch, so focus alone is not enough.
    gBrowser.tabContainer.addEventListener("TabSelect", place);
    gBrowser.addProgressListener({
      onLocationChange: webProgress => {
        if (webProgress.isTopLevel) {
          place();
        }
      },
      QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
    });
    place();
  },

  /* What the address pill says while it is not being edited: as in Arc, the site's name and nothing
   * else (no scheme, no "www.", no path, no icon). A page that is not served over https says so in
   * words, since the icon that used to say it is gone; a page with no site (a file, an internal
   * page) shows its title. Clicking the pill shows the whole address to edit, as before. */
  updatePill() {
    const uri = gBrowser.selectedBrowser.currentURI;
    let text = "";
    let host = "";
    try {
      host = uri.displayHost.replace(/^www\./, "");
    } catch (e) {}
    if (isBlankPageURL(uri.spec)) {
      text = "";
    } else if (uri.schemeIs("https") && host) {
      text = host;
    } else if (uri.schemeIs("http") && host) {
      text = "Not secure · " + host;
    } else {
      text = gBrowser.selectedTab.label || uri.scheme + ":";
    }
    const root = document.documentElement;
    root.style.setProperty("--arcla-pill-text", JSON.stringify(text));
    root.toggleAttribute("arcla-pill-empty", !text);
    document.getElementById("urlbar").setAttribute("arcla-pill", text);
  },

  /* ---------- Keys ---------- */

  setUpKeys() {
    window.addEventListener(
      "keydown",
      e => {
        const accel = AppConstants.platform == "macosx" ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey;
        if (!accel || e.shiftKey) {
          return;
        }
        let handled = true;
        if (e.altKey && e.key == "ArrowRight") {
          this.stepSpace(1);
        } else if (e.altKey && e.key == "ArrowLeft") {
          this.stepSpace(-1);
        } else if (!e.altKey && e.key.toLowerCase() == "d") {
          this.togglePinned();
        } else if (!e.altKey && e.key.toLowerCase() == "s") {
          this.toggleSidebar();
        } else {
          handled = false;
        }
        if (handled) {
          e.preventDefault();
          e.stopPropagation();
        }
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
