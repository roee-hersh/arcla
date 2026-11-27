#!/usr/bin/env python3
"""Make a copy of stock Firefox that starts with the Arcla interface, to use by hand.

  preview.py STOCK_DIR DEST_DIR [--profile DIR]

STOCK_DIR holds an unpacked stock Firefox of the pinned version (the folder with firefox.exe or
firefox). The copy in DEST_DIR gets a Firefox "autoconfig" file that sets Arcla's preferences and
loads arcla.css and arcla.js from this repository into every browser window, so an edit shows after
a restart. Nothing drives the copy from outside: unlike the tests' --inject it has no remote-control
connection (pages cannot tell it from a normal browser), and every window gets the interface.

It is still stock Firefox underneath: the program file and the user agent are Firefox's. Each window
is given Arcla's icon (Windows) and name once it is open, and Firefox's own pages (settings, a new
tab) show Arcla's icon, as in a real build. With
--profile it also starts the copy on that profile folder (never your everyday Firefox profile).
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dev import ARCLA_PREFS, CONTENT, LAYER  # noqa: E402

BRANDING = os.path.join(LAYER, "branding", "arcla")
# Firefox's own pages take their tab icon from these; a real build has Arcla's files under the names.
BRAND_ICONS = {"icon16.png": "default16.png", "icon32.png": "default32.png", "icon48.png": "default48.png",
               "icon64.png": "default64.png", "icon128.png": "default128.png",
               "about-logo.png": "content/about-logo.png", "about-logo@2x.png": "content/about-logo@2x.png",
               "about-logo.svg": "content/about-logo.svg"}

AUTOCONFIG = """// Arcla preview: see firefox/test/preview.py
pref("general.config.filename", "arcla-preview.cfg");
pref("general.config.obscure_value", 0);
pref("general.config.sandbox_enabled", false);
"""

CFG = """// Arcla preview: see firefox/test/preview.py (the first line of this file is skipped)
try {
  const prefs = %(prefs)s;
  for (const [name, value] of Object.entries(prefs)) {
    lockPref(name, value);
  }
  const { Services } = globalThis;
  Services.io.getProtocolHandler("resource").QueryInterface(Ci.nsIResProtocolHandler)
    .setSubstitution("arcla-dev", Services.io.newURI(%(content)s));
  try {
    const manifest = Cc["@mozilla.org/file/local;1"].createInstance(Ci.nsIFile);
    manifest.initWithPath(%(manifest)s);
    Components.manager.QueryInterface(Ci.nsIComponentRegistrar).autoRegister(manifest);
  } catch (e) {
    Cu.reportError(e);
  }
  // A real build is called Arcla and has Arcla's icon in its program file. This copy is Firefox's
  // program, so each window is given the icon and the name once it is open.
  const icon = %(icon)s;
  const brand = window => {
    try {
      // The window's title ends with the program's name, which Firefox keeps where it cannot be set.
      const tabs = window.gBrowser;
      tabs.updateTitlebar = function () {
        this.document.title = this.getWindowTitleForBrowser(this.selectedBrowser).replace(/Mozilla Firefox(?= Private Browsing$|$)/, "Arcla");
      };
      tabs.updateTitlebar();
    } catch (e) {
      Cu.reportError(e);
    }
    try {
      if (!icon) {
        return;
      }
      const { ctypes } = ChromeUtils.importESModule("resource://gre/modules/ctypes.sys.mjs");
      const user32 = ctypes.open("user32.dll");
      const LoadImageW = user32.declare("LoadImageW", ctypes.winapi_abi, ctypes.voidptr_t, ctypes.voidptr_t,
        ctypes.char16_t.ptr, ctypes.uint32_t, ctypes.int, ctypes.int, ctypes.uint32_t);
      const SendMessageW = user32.declare("SendMessageW", ctypes.winapi_abi, ctypes.intptr_t, ctypes.voidptr_t,
        ctypes.uint32_t, ctypes.uintptr_t, ctypes.voidptr_t);
      const handle = window.docShell.treeOwner.QueryInterface(Ci.nsIInterfaceRequestor)
        .getInterface(Ci.nsIBaseWindow).nativeHandle;
      const hwnd = ctypes.voidptr_t(ctypes.UInt64(handle.startsWith("0x") ? handle : "0x" + handle));
      // WM_SETICON with ICON_SMALL (title bar, 16) and ICON_BIG (taskbar and Alt+Tab, 48).
      for (const [which, size] of [[0, 16], [1, 48]]) {
        const image = LoadImageW(null, icon, 1 /* IMAGE_ICON */, size, size, 0x10 /* LR_LOADFROMFILE */);
        if (!image.isNull()) {
          SendMessageW(hwnd, 0x80, which, image);
        }
      }
    } catch (e) {
      Cu.reportError(e);
    }
  };
  // The stylesheet as soon as the window's document exists, so the window is not drawn as Firefox
  // first; the script once the window has finished starting, which is when it expects to run.
  Services.obs.addObserver(doc => {
    try {
      if (doc.documentURI == "chrome://browser/content/browser.xhtml") {
        const utils = doc.defaultView.windowUtils;
        utils.loadSheet(Services.io.newURI("resource://arcla-dev/arcla.css"), utils.AUTHOR_SHEET);
      }
    } catch (e) {
      Cu.reportError(e);
    }
  }, "chrome-document-loaded");
  Services.obs.addObserver(window => {
    try {
      if (window.document.documentElement.getAttribute("windowtype") != "navigator:browser" || window.Arcla) {
        return;
      }
      Services.scriptloader.loadSubScript("resource://arcla-dev/arcla.js", window);
    } catch (e) {
      Cu.reportError(e);
    }
    brand(window);
  }, "browser-delayed-startup-finished");
} catch (e) {
  Cu.reportError(e);
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("dest")
    ap.add_argument("--profile", help="start the copy on this profile folder")
    args = ap.parse_args()

    exe = "firefox.exe" if sys.platform == "win32" else "firefox"
    if not os.path.exists(os.path.join(args.stock, exe)):
        sys.exit(f"no {exe} in {args.stock}")
    if not os.path.exists(os.path.join(args.dest, exe)):
        shutil.copytree(args.stock, args.dest, dirs_exist_ok=True)
    os.makedirs(os.path.join(args.dest, "defaults", "pref"), exist_ok=True)
    with open(os.path.join(args.dest, "defaults", "pref", "arcla-preview.js"), "w", encoding="utf-8") as f:
        f.write(AUTOCONFIG)
    manifest = os.path.join(args.dest, "arcla-preview.manifest")
    with open(manifest, "w", encoding="utf-8") as f:
        for name, source in BRAND_ICONS.items():
            uri = pathlib.Path(os.path.join(BRANDING, source)).resolve().as_uri()
            f.write(f"override chrome://branding/content/{name} {uri}\n")
    with open(os.path.join(args.dest, "arcla-preview.cfg"), "w", encoding="utf-8") as f:
        f.write(CFG % {"prefs": json.dumps(ARCLA_PREFS, indent=2),
                       "content": json.dumps(pathlib.Path(CONTENT).resolve().as_uri() + "/"),
                       "manifest": json.dumps(os.path.abspath(manifest)),
                       "icon": json.dumps(os.path.join(os.path.abspath(BRANDING), "firefox.ico") if sys.platform == "win32" else "")})
    binary = os.path.join(args.dest, exe)
    print(f"Arcla preview ready: {binary}")
    if args.profile:
        os.makedirs(args.profile, exist_ok=True)
        subprocess.Popen([binary, "--no-remote", "--profile", args.profile],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("started")


if __name__ == "__main__":
    main()
