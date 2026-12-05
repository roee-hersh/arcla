/* Boosts: per-site zaps, font, tint and CSS (docs/firefox-design.md, "Boosts"). One copy for the whole
 * browser, shared by every window: it keeps the profile's arcla-boosts.json, turns all Boosts into one
 * user stylesheet with a block per site, and registers the window actor that Zap uses. */

const FILE = "arcla-boosts.json";
const SHEETS = Cc["@mozilla.org/content/style-sheet-service;1"].getService(Ci.nsIStyleSheetService);
const MAX_SITES = 2000;
const MAX_ZAPS = 300;
const MAX_CSS = 64 * 1024;
const MAX_SELECTOR = 1000;

// The fonts the card offers, by name; "" is the page's own.
export const BOOST_FONTS = {
  sans: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  serif: 'Georgia, "Times New Roman", serif',
  mono: 'ui-monospace, "Cascadia Mono", Menlo, Consolas, monospace',
  rounded: 'ui-rounded, "Arial Rounded MT Bold", "Nunito", system-ui, sans-serif',
};

// Rules a Boost may hold. Anything else (@import, @namespace, @-moz-document, @page, ...) is dropped.
const KEEP = new Set([
  "CSSStyleRule",
  "CSSNestedDeclarations",
  "CSSMediaRule",
  "CSSSupportsRule",
  "CSSLayerBlockRule",
  "CSSLayerStatementRule",
  "CSSContainerRule",
  "CSSScopeRule",
  "CSSStartingStyleRule",
  "CSSKeyframesRule",
  "CSSFontFaceRule",
]);

export const ArclaBoosts = {
  sites: {}, // origin -> { on, zaps: [selector], css, font, tint }
  tints: {}, // tint id -> CSS colour, from the window that started this
  ready: null,
  sheet: null, // the registered stylesheet's URI

  /* Once per browser: the actor, then the saved Boosts. Every window waits on the same promise. */
  start(win, { actorModule, tints }) {
    if (this.ready) {
      return this.ready;
    }
    this.tints = tints;
    try {
      ChromeUtils.registerWindowActor("ArclaBoosts", {
        parent: { esModuleURI: actorModule },
        child: { esModuleURI: actorModule },
        matches: ["http://*/*", "https://*/*"],
        messageManagerGroups: ["browsers"],
        // Firefox loads an actor into a web page's process only when it says it may be.
        safeForUntrustedWebProcess: true,
      });
    } catch (e) {
      console.error("Arcla: Zap is not available", e);
    }
    this.path = PathUtils.join(PathUtils.profileDir, FILE);
    this.ready = (async () => {
      let saved = {};
      try {
        if (await IOUtils.exists(this.path)) {
          saved = await IOUtils.readJSON(this.path);
        }
      } catch (e) {
        console.error("Arcla: saved Boosts were unreadable", e);
      }
      for (const [origin, site] of Object.entries(saved?.sites || {}).slice(0, MAX_SITES)) {
        const clean = this.cleanSite(site);
        if (this.isOrigin(origin) && clean) {
          this.sites[origin] = clean;
        }
      }
      this.apply(win);
    })();
    return this.ready;
  },

  /* The origin a Boost for this address belongs to: "https://host[:port]", or "" when the page cannot
   * have Boosts (not http or https). */
  originOf(uri) {
    try {
      if (!uri || !(uri.schemeIs("http") || uri.schemeIs("https")) || !uri.asciiHost) {
        return "";
      }
      const port = uri.port == -1 ? "" : ":" + uri.port;
      const host = uri.asciiHost.includes(":") ? `[${uri.asciiHost}]` : uri.asciiHost;
      return `${uri.scheme}://${host.toLowerCase()}${port}`;
    } catch (e) {
      return "";
    }
  },

  isOrigin(origin) {
    try {
      return typeof origin == "string" && this.originOf(Services.io.newURI(origin)) === origin;
    } catch (e) {
      return false;
    }
  },

  cleanSite(site) {
    if (!site || typeof site != "object") {
      return null;
    }
    const zaps = Array.isArray(site.zaps) ? site.zaps : [];
    return {
      on: site.on !== false,
      zaps: [...new Set(zaps.filter(z => typeof z == "string" && z && z.length <= MAX_SELECTOR))].slice(0, MAX_ZAPS),
      css: typeof site.css == "string" ? site.css.slice(0, MAX_CSS) : "",
      font: Object.hasOwn(BOOST_FONTS, site.font) ? site.font : "",
      tint: typeof site.tint == "string" && /^[a-z]{1,20}$/.test(site.tint) ? site.tint : "",
    };
  },

  get(origin) {
    return this.sites[origin] || null;
  },

  /* Whether the site has Boosts that are on and do something. */
  active(origin) {
    const s = this.sites[origin];
    return !!s && s.on && !this.isEmpty(s);
  },

  isEmpty(s) {
    return !s.zaps.length && !s.css.trim() && !s.font && !s.tint;
  },

  /* Change a site's Boosts with fn(site), then save and apply them. A site left with nothing is forgotten. */
  update(win, origin, fn) {
    if (!this.isOrigin(origin)) {
      return;
    }
    const site = this.sites[origin] || this.cleanSite({});
    fn(site);
    const clean = this.cleanSite(site);
    if (this.isEmpty(clean)) {
      delete this.sites[origin];
    } else if (Object.keys(this.sites).length < MAX_SITES || this.sites[origin]) {
      this.sites[origin] = clean;
    } else {
      console.error(`Arcla: Boosts are kept for at most ${MAX_SITES} sites; ${origin} was not saved`);
      win.Arcla?.toast?.(`Boosts are kept for at most ${MAX_SITES} sites`);
      return;
    }
    this.apply(win);
    this.save();
    Services.obs.notifyObservers(null, "arcla-boosts-changed", origin);
  },

  remove(win, origin) {
    delete this.sites[origin];
    this.apply(win);
    this.save();
    Services.obs.notifyObservers(null, "arcla-boosts-changed", origin);
  },

  save() {
    // One write at a time; each writes the Boosts as they are when it starts.
    this._write = (this._write || Promise.resolve())
      .then(() => IOUtils.writeJSON(this.path, { version: 1, sites: this.sites }, { tmpPath: this.path + ".tmp" }))
      .catch(e => console.error("Arcla: could not save Boosts", e));
    return this._write;
  },

  /* A zap's selector as the parser reads it, or "" if it is not exactly one selector list. */
  cleanSelector(win, selector) {
    if (typeof selector != "string" || !selector.trim() || selector.length > MAX_SELECTOR) {
      return "";
    }
    const sheet = new win.CSSStyleSheet();
    try {
      sheet.replaceSync(`${selector} { display: none !important; }`);
    } catch (e) {
      return "";
    }
    const rule = sheet.cssRules[0];
    if (sheet.cssRules.length != 1 || ChromeUtils.getClassName(rule) != "CSSStyleRule" || rule.cssRules.length) {
      return "";
    }
    return rule.selectorText;
  },

  /* CSS someone wrote, as the rules it turns into: only the kinds in KEEP, every declaration !important
   * (so it wins over the site's own, as in Arc). Whatever the text was, the result is whole rules, so it
   * cannot close the site's block and reach other pages. */
  cleanCss(win, text) {
    if (!text || !text.trim()) {
      return "";
    }
    const sheet = new win.CSSStyleSheet();
    try {
      sheet.replaceSync(text.slice(0, MAX_CSS));
    } catch (e) {
      return "";
    }
    this.cleanGroup(sheet);
    return [...sheet.cssRules].map(r => r.cssText).join("\n");
  },

  // In a sheet, a group or a style rule with nested rules: drop what is not kept, make the rest !important.
  cleanGroup(group) {
    const list = group.cssRules;
    for (let i = list.length - 1; i >= 0; i--) {
      const rule = list[i];
      const kind = ChromeUtils.getClassName(rule);
      if (!KEEP.has(kind)) {
        group.deleteRule(i);
        continue;
      }
      if (rule.style && kind != "CSSFontFaceRule") {
        for (const prop of [...rule.style]) {
          const value = rule.style.getPropertyValue(prop);
          if (value) {
            rule.style.setProperty(prop, value, "important");
          }
        }
      }
      if (rule.cssRules && kind != "CSSKeyframesRule") {
        this.cleanGroup(rule);
      }
    }
  },

  /* One site's Boosts as CSS, without the block around them. */
  siteCss(win, site) {
    const parts = [];
    const zaps = site.zaps.map(z => this.cleanSelector(win, z)).filter(Boolean);
    if (zaps.length) {
      parts.push(`${zaps.join(",\n")} { display: none !important; }`);
    }
    if (site.font) {
      parts.push(
        `body, body :not(i, i *, code, code *, pre, pre *, kbd, kbd *, samp, samp *, tt, tt *, svg, svg *, math, math *, [class*="icon" i], [class*="icon" i] *, [class*="symbol" i], [class*="symbol" i] *, [class*="fa-"], [class*="fa-"] *) { font-family: ${BOOST_FONTS[site.font]} !important; }`
      );
    }
    const tint = Object.hasOwn(this.tints, site.tint) ? this.tints[site.tint] : "";
    if (tint) {
      parts.push(
        `html::after { content: "" !important; display: block !important; position: fixed !important; inset: 0 !important; z-index: 2147483647 !important; pointer-events: none !important; background: ${tint} !important; mix-blend-mode: multiply !important; opacity: 0.5 !important; }`
      );
    }
    const css = this.cleanCss(win, site.css);
    if (css) {
      parts.push(css);
    }
    return parts.join("\n");
  },

  /* Every site's Boosts that are on, as one user stylesheet; registered in place of the last one. */
  apply(win) {
    // The window that asked may have closed meanwhile (start reads the file first); any browser window parses CSS.
    if (!win || win.closed) {
      win = Services.wm.getMostRecentWindow("navigator:browser");
    }
    if (!win) {
      return;
    }
    const blocks = [];
    for (const [origin, site] of Object.entries(this.sites)) {
      if (!site.on || !this.isOrigin(origin)) {
        continue;
      }
      const css = this.siteCss(win, site);
      if (css) {
        // url-prefix with the origin and its "/": the whole origin, and no other (":8080" or ".evil" after it).
        blocks.push(`@-moz-document url-prefix(${JSON.stringify(origin + "/")}) {\n${css}\n}`);
      }
    }
    const old = this.sheet;
    this.sheet = null;
    if (blocks.length) {
      this.sheet = Services.io.newURI("data:text/css;charset=utf-8," + encodeURIComponent("/* Arcla Boosts */\n" + blocks.join("\n")));
      SHEETS.loadAndRegisterSheet(this.sheet, SHEETS.USER_SHEET);
    }
    if (old && SHEETS.sheetRegistered(old, SHEETS.USER_SHEET)) {
      SHEETS.unregisterSheet(old, SHEETS.USER_SHEET);
    }
    this.css = blocks.join("\n"); // for tests and the console
  },
};
