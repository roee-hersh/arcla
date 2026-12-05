#!/usr/bin/env python3
"""Make a copy of stock Firefox that starts with the Arcla interface, to use by hand.

  preview.py STOCK DEST [--profile DIR]

STOCK is an unpacked stock Firefox of the pinned version: on Windows and Linux the folder with
firefox.exe or firefox, on macOS Firefox.app (or the folder that holds it, such as a mounted .dmg).
DEST is a new folder; on macOS the copy is DEST/Arcla Preview.app, or DEST itself if it ends in .app.
On macOS the copy also gets Arcla's Dock icon and name and is signed again ad hoc, since changing a
signed bundle breaks its signature; firefox/test/preview-mac.sh does all of it in one command.

Every copy gets an enterprise policy that turns off Firefox's updater, so it stays on the pinned
version. The copy gets a Firefox "autoconfig" file that sets Arcla's preferences and
loads arcla.css and arcla.js from this repository into every browser window, so an edit shows after
a restart. Nothing drives the copy from outside: unlike the tests' --inject it has no remote-control
connection (pages cannot tell it from a normal browser), and every window gets the interface.

Every copy also gets uBlock Origin in distribution/extensions/, as a real build has it, so a new profile
starts with the ad blocker installed (docs/firefox-design.md, "Ad blocker"). It is the pinned .xpi from
addons.mozilla.org (firefox/ublock.conf), downloaded once into $ARCLA_WORK/dl (default: arcla-firefox/dl
beside the repository's folder) and checked against its SHA-256; --ublock FILE uses a copy you have.

It is still stock Firefox underneath: the program file and the user agent are Firefox's. Each window
is given Arcla's icon (Windows) and name once it is open, and Firefox's own pages (settings, a new
tab) show Arcla's icon, as in a real build. With
--profile it also starts the copy on that profile folder (never your everyday Firefox profile).
"""
import argparse
import glob
import hashlib
import json
import os
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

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
  // Boosts' Zap runs a module from this repository in the page's process (arcla-boosts-child.sys.mjs). A build
  // has it inside Arcla; here the page processes may read that one folder, which they cannot otherwise.
  defaultPref("security.sandbox.content.read_path_whitelist", %(read_path)s);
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


MAC_APP_NAME = "Arcla Preview"
with open(os.path.join(LAYER, "upstream.conf"), encoding="utf-8") as _f:
    PINNED = re.search(r"^FIREFOX_VERSION=(\S+)", _f.read(), re.M).group(1)
with open(os.path.join(LAYER, "ublock.conf"), encoding="utf-8") as _f:
    UBLOCK = dict(re.findall(r"^(UBLOCK_\w+)=(\S+)", _f.read(), re.M))
# Firefox reads these from distribution/policies.json in its own folder. Without it a copy updates itself
# to the newest release and its profile can then no longer be opened by the pinned version.
POLICIES = {"DisableAppUpdate": True}
# Never start a copy on the everyday Firefox profiles.
FIREFOX_PROFILES = [os.path.expanduser("~/Library/Application Support/Firefox"),
                    os.path.expanduser("~/.mozilla/firefox"),
                    os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Mozilla", "Firefox")]


def layout(root, platform):
    """(program, resources) of a Firefox at `root`: a folder, or on macOS a .app bundle. `resources` is
    Firefox's own folder, which holds application.ini, defaults/pref/, the autoconfig file and distribution/."""
    if platform == "darwin":
        return os.path.join(root, "Contents", "MacOS", "firefox"), os.path.join(root, "Contents", "Resources")
    return os.path.join(root, "firefox.exe" if platform == "win32" else "firefox"), root


def find_stock(stock, platform):
    stock = os.path.abspath(stock)
    if platform == "darwin":
        if stock.lower().endswith(".dmg"):
            sys.exit(f"{stock} is a disk image: open it and pass the Firefox.app inside, or use "
                     "firefox/test/preview-mac.sh, which does that")
        for app in [stock] + sorted(glob.glob(os.path.join(stock, "*.app"))):
            if os.path.isfile(layout(app, platform)[0]):
                return app
        sys.exit(f"no Firefox.app (with Contents/MacOS/firefox) at {stock}")
    if not os.path.isfile(layout(stock, platform)[0]):
        sys.exit(f"no {os.path.basename(layout(stock, platform)[0])} in {stock}")
    return stock


def dest_root(dest, platform):
    dest = os.path.abspath(dest)
    if platform == "darwin" and not dest.endswith(".app"):
        return os.path.join(dest, MAC_APP_NAME + ".app")
    return dest


def inside(path, folder):
    path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def version(resources):
    try:
        with open(os.path.join(resources, "application.ini"), encoding="utf-8") as f:
            found = re.search(r"^Version=(\S+)", f.read(), re.M)
    except OSError:
        return None
    return found and found.group(1)


def write_policies(resources):
    path = os.path.join(resources, "distribution", "policies.json")
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    data.setdefault("policies", {}).update(POLICIES)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    return path


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ublock_file(given=None):
    """The pinned uBlock Origin .xpi, checked: `given`, or the one in $ARCLA_WORK/dl, downloaded if missing."""
    if given:
        if sha256(given) != UBLOCK["UBLOCK_SHA256"]:
            sys.exit(f"{given} is not uBlock Origin {UBLOCK['UBLOCK_VERSION']}: its SHA-256 is not the one in firefox/ublock.conf")
        return given
    work = os.environ.get("ARCLA_WORK") or os.path.join(os.path.dirname(os.path.dirname(LAYER)), "arcla-firefox")
    path = os.path.join(work, "dl", f"ublock_origin-{UBLOCK['UBLOCK_VERSION']}.xpi")
    if os.path.exists(path) and sha256(path) == UBLOCK["UBLOCK_SHA256"]:
        return path
    if not UBLOCK["UBLOCK_URL"].startswith("https://"):
        sys.exit("UBLOCK_URL in firefox/ublock.conf is not https")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print(f"downloading uBlock Origin {UBLOCK['UBLOCK_VERSION']} from {UBLOCK['UBLOCK_URL']}")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        try:
            with os.fdopen(fd, "wb") as out, urllib.request.urlopen(UBLOCK["UBLOCK_URL"], timeout=120) as res:
                shutil.copyfileobj(res, out)
        except OSError as e:
            # A Python without certificates (python.org's on a Mac, often): curl uses the system's.
            if not shutil.which("curl"):
                raise
            print(f"Python could not download it ({e}); trying curl")
            subprocess.run(["curl", "-fsSL", "--proto", "=https", "--tlsv1.2", "--retry", "3", "-o", tmp, UBLOCK["UBLOCK_URL"]], check=True)
        if sha256(tmp) != UBLOCK["UBLOCK_SHA256"]:
            sys.exit(f"the download from {UBLOCK['UBLOCK_URL']} does not have the SHA-256 in firefox/ublock.conf")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def write_ublock(resources, xpi):
    """Where Firefox looks for add-ons to install into a new profile: distribution/extensions/<id>.xpi."""
    path = os.path.join(resources, "distribution", "extensions", UBLOCK["UBLOCK_ID"] + ".xpi")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(xpi, path)
    return path


def _rename_strings(path):
    """Set the app's name in a localized InfoPlist.strings, which macOS prefers to Info.plist's."""
    with open(path, "rb") as f:
        raw = f.read()
    keys = ("CFBundleName", "CFBundleDisplayName")
    if raw.startswith(b"bplist"):
        data = plistlib.loads(raw)
        data.update({k: MAC_APP_NAME for k in keys if k in data})
        out = plistlib.dumps(data, fmt=plistlib.FMT_BINARY)
    else:
        encoding = ("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
                    else "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")
        text = re.sub(r'(^\s*"?CFBundle(?:Display)?Name"?\s*=\s*)"[^"]*"',
                      lambda m: m.group(1) + '"' + MAC_APP_NAME + '"', raw.decode(encoding), flags=re.M)
        out = text.encode(encoding)
    with open(path, "wb") as f:
        f.write(out)


def mac_brand(app):
    """Arcla's icon and name for the Dock, the menu bar and Finder. Must happen before signing."""
    contents = os.path.join(app, "Contents")
    info = os.path.join(contents, "Info.plist")
    with open(info, "rb") as f:
        raw = f.read()
    data = plistlib.loads(raw)
    icon = data.get("CFBundleIconFile") or "firefox"
    icon = icon if icon.endswith(".icns") else icon + ".icns"
    shutil.copyfile(os.path.join(BRANDING, "firefox.icns"), os.path.join(contents, "Resources", icon))
    # An icon in an asset catalog (Assets.car, named by CFBundleIconName) wins over the .icns file.
    data.pop("CFBundleIconName", None)
    data["CFBundleName"] = data["CFBundleDisplayName"] = MAC_APP_NAME
    with open(info, "wb") as f:
        plistlib.dump(data, f, fmt=plistlib.FMT_BINARY if raw.startswith(b"bplist") else plistlib.FMT_XML)
    for strings in glob.glob(os.path.join(contents, "Resources", "*.lproj", "InfoPlist.strings")):
        _rename_strings(strings)


def mac_commands(app):
    """Run after every change to the bundle. Quarantine first: codesign refuses files that carry it."""
    return [["xattr", "-cr", app],
            ["codesign", "--force", "--deep", "--sign", "-", app],
            ["codesign", "--verify", "--deep", "--strict", app],
            ["touch", app]]  # so Finder and the Dock read the new icon


def launch_command(root, platform, profile):
    if platform == "darwin":
        # Through LaunchServices, so it gets its own Dock icon and outlives the Terminal window.
        return ["open", "-n", "-a", root, "--args", "--no-remote", "--profile", profile]
    return [layout(root, platform)[0], "--no-remote", "--profile", profile]


def _run(cmd):
    subprocess.run(cmd, check=True)


def build(stock, dest, platform=sys.platform, run=_run, ublock=None):
    """Make or refresh the copy and return its root (folder or .app). `ublock` is the checked .xpi
    (ublock_file()); main() always passes it."""
    stock = find_stock(stock, platform)
    root = dest_root(dest, platform)
    if inside(root, stock) or inside(stock, root):
        sys.exit(f"{root} and {stock} overlap: the copy must go somewhere new, never over stock Firefox")
    binary, resources = layout(root, platform)
    if not os.path.exists(binary):
        if platform == "darwin":
            os.makedirs(os.path.dirname(root), exist_ok=True)
            run(["ditto", stock, root])  # keeps the bundle's links and attributes, as Finder does
        else:
            shutil.copytree(stock, root, dirs_exist_ok=True)
    found = version(resources)
    if found != PINNED:
        print(f"warning: this Firefox is {found or 'of unknown version'}, Arcla is pinned to {PINNED} "
              f"(firefox/upstream.conf); the interface may not work on it")
    write_policies(resources)
    if ublock:
        write_ublock(resources, ublock)
    os.makedirs(os.path.join(resources, "defaults", "pref"), exist_ok=True)
    with open(os.path.join(resources, "defaults", "pref", "arcla-preview.js"), "w", encoding="utf-8") as f:
        f.write(AUTOCONFIG)
    manifest = os.path.join(resources, "arcla-preview.manifest")
    with open(manifest, "w", encoding="utf-8") as f:
        for name, source in BRAND_ICONS.items():
            uri = pathlib.Path(os.path.join(BRANDING, source)).resolve().as_uri()
            f.write(f"override chrome://branding/content/{name} {uri}\n")
    if "," in str(pathlib.Path(CONTENT).resolve()):
        # The sandbox's list of folders is split on commas: a comma here would let pages read a wider folder.
        sys.exit(f"the repository's path has a comma, which a preview copy cannot use: {CONTENT}")
    with open(os.path.join(resources, "arcla-preview.cfg"), "w", encoding="utf-8") as f:
        f.write(CFG % {"prefs": json.dumps(ARCLA_PREFS, indent=2),
                       "content": json.dumps(pathlib.Path(CONTENT).resolve().as_uri() + "/"),
                       "manifest": json.dumps(os.path.abspath(manifest)),
                       "read_path": json.dumps(os.path.join(str(pathlib.Path(CONTENT).resolve()), "")),
                       # The window icon is set with Windows calls; elsewhere it comes from the program.
                       "icon": json.dumps(os.path.join(os.path.abspath(BRANDING), "firefox.ico")
                                          if platform == "win32" else "")})
    if platform == "darwin":
        mac_brand(root)
        for cmd in mac_commands(root):
            run(cmd)
    return root


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("dest")
    ap.add_argument("--profile", help="start the copy on this profile folder")
    ap.add_argument("--ublock", help="the pinned uBlock Origin .xpi, instead of downloading it")
    args = ap.parse_args()

    root = build(args.stock, args.dest, ublock=ublock_file(args.ublock))
    print(f"Arcla preview ready: {root}")
    if args.profile:
        profile = os.path.abspath(args.profile)
        if any(inside(profile, real) for real in FIREFOX_PROFILES):
            sys.exit(f"{profile} is inside your everyday Firefox's profiles: give the preview a folder of its own")
        os.makedirs(profile, exist_ok=True)
        subprocess.Popen(launch_command(root, sys.platform, profile),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("started")


if __name__ == "__main__":
    main()
