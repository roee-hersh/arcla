/* Arcla's window behaviour on top of Firefox's browser window. Loaded by browser.xhtml. */
"use strict";

var Arcla = {
  init() {
    if (this._ready) {
      return;
    }
    this._ready = true;
    document.documentElement.setAttribute("arcla", "true");
    this.trackLayout();
  },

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
