#!/usr/bin/env python3
"""Open a browser, optionally inject the Arcla interface files, and save a screenshot.

  dev.py BINARY OUT.png [--inject] [--url URL ...] [--js FILE]

--inject loads arcla.css and arcla.js from the layer into a stock Firefox of the pinned
version, so interface work does not have to wait for a build. A real Arcla build already
contains them and must be run without it.
"""
import argparse
import os
import pathlib
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marionette import launch, close  # noqa: E402

LAYER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENT = os.path.join(LAYER, "src", "browser", "components", "arcla", "content")

ARCLA_PREFS = {}
with open(os.path.join(LAYER, "branding/arcla/pref/firefox-branding.js"), encoding="utf-8") as f:
    import json
    import re
    for key, value in re.findall(r'^pref\("([^"]+)",\s*(.+?)(?:,\s*(?:locked|sticky))?\);', f.read(), re.M):
        ARCLA_PREFS[key] = json.loads(value)

INJECT = """
  const [dir] = arguments;
  Services.io.getProtocolHandler("resource").QueryInterface(Ci.nsIResProtocolHandler)
    .setSubstitution("arcla-dev", Services.io.newURI(dir + "/"));
  window.windowUtils.loadSheet(Services.io.newURI("resource://arcla-dev/arcla.css"), window.windowUtils.AUTHOR_SHEET);
  Services.scriptloader.loadSubScript("resource://arcla-dev/arcla.js", window);
"""


def inject(m):
    m.js(INJECT, pathlib.Path(CONTENT).resolve().as_uri())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("out")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--js", help="file with a chrome-context function body to run before the screenshot")
    args = ap.parse_args()

    proc, m, profile = launch(args.binary, prefs=ARCLA_PREFS if args.inject else None)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        for i, url in enumerate(args.url):
            m.js("""
              const [url, first] = arguments;
              const sp = Services.scriptSecurityManager.getSystemPrincipal();
              if (first) { gBrowser.selectedBrowser.fixupAndLoadURIString(url, { triggeringPrincipal: sp }); }
              else { gBrowser.selectedTab = gBrowser.addTab(url, { triggeringPrincipal: sp }); }
            """, url, i == 0)
        time.sleep(3)
        if args.js:
            with open(args.js) as f:
                print(m.js(f.read()))
            time.sleep(1)
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(args.out)
    finally:
        close(proc, m, profile)


if __name__ == "__main__":
    main()
