# Arcla on Firefox: handoff

For whoever continues this work (a person or another Claude session). Read this, then
[`firefox-status.md`](firefox-status.md) for results and [`../firefox/README.md`](../firefox/README.md) for the layout
and build commands.

## Where things stand

- The maintainer chose Firefox on 2026-12-01 and dropped the Chromium version. `main` is the default branch; this
  work goes into it through PR #3, and later changes follow `CLAUDE.md`. The Electron prototype was removed on
  2026-12-02 (it is in git history); CI now runs the Firefox interface tests on Linux on a preview copy of stock
  Firefox 161.0.1 (`.github/workflows/ci.yaml`; which scripts, and why the others are left out, in
  [`firefox-status.md`](firefox-status.md), "CI on Linux").
- Linux: compiled, tested, packaged. Windows and macOS (Apple Silicon): cross-compiled and packaged from Linux,
  and released as Arcla 0.1.0 on Firefox 161.0. The Windows app from the zip passes the 8 interface
  test scripts; its installer has not been run, and **the macOS app has never been run on a Mac**.
- Priority set by the maintainer: Windows and macOS first, Linux still kept working.

## What is not in the repository

Compiled output is not committed. The three packages existed only on the cloud build machine, which is temporary:

| File | SHA-256 |
|---|---|
| `arcla-160.0.1.en-US.win64.installer.exe` (86 MB) | `72a0fe3ae8c54224f223e351ea44832fb2ce0d56551d5ee0a6b53b1d3c430cae` |
| `arcla-160.0.1.en-US.mac.dmg` (103 MB, arm64) | `cd1c06cb9db78465f158c69ad6c18e24bf2b27872f91aaf7142e9aab7fe34401` |

The maintainer was sent both files in chat. If they are lost, they have to be rebuilt (about 75 minutes each on
4 cores). The Linux `.tar.xz` was not sent to anyone.

## Working on the interface without compiling (works on any system)

This is how most of the interface was written, and it is the fastest loop:

1. Install or unpack **stock Firefox 160.0.1** (same version as `firefox/upstream.conf`) from
   `https://archive.mozilla.org/pub/firefox/releases/160.0.1/`.
2. Run the tests against it with `--inject`:
   `python firefox/test/smoke.py <path to firefox binary> --inject`
   `python firefox/test/dev.py <binary> out.png --inject --url https://example.com`
   `--inject` loads `arcla.css` and `arcla.js` from the repository into that Firefox and applies Arcla's default
   preferences as user preferences. Edit the two files, rerun, look at the screenshots in `firefox/test/out/`.
   To use it by hand instead: `python firefox/test/preview.py <stock folder> <new folder> --profile <empty folder>`
   (on a Mac: `bash firefox/test/preview-mac.sh`, see `firefox/README.md`; never run on a Mac yet)
   makes a copy of stock Firefox that loads the interface by itself, in every window, with no remote control.
3. Limits of `--inject`: only the first window gets the interface (the two-window stage is skipped, and the
   popup-window stage proves nothing); branding, locked preferences and the user agent are not Arcla's.

On Linux the tests need a display: prefix with `xvfb-run -a -s "-screen 0 1440x900x24"`. On Windows and macOS
they use the real desktop. The tests are plain Python 3 with no packages; they run on Linux and (since 2026-11-24)
on Windows. On Windows, stock Firefox can be unpacked from its installer with 7-Zip instead of installed
(the files are in `core\`), and `firefox/test/window.py` checks the window buttons and dragging with the real mouse.

A compiled Arcla keeps the interface inside `browser/omni.ja`; changing it means rebuilding
(`apply.sh` + `build.sh <target> faster`, 5 to 35 seconds) and repackaging (about 3 minutes).

## Building

- The scripts and mozconfigs assume a **Linux** build host, including for the Windows and macOS targets.
  Measured on 4 cores / 15 GB: about 75 minutes per full compile per target, about 50 GB of disk for all three.
- Host packages beyond `./mach bootstrap`: `msitools` and `libc6:i386` (Windows target), `rsync` (macOS target),
  and `rustup target add x86_64-pc-windows-msvc aarch64-apple-darwin`.
- Building natively on Windows (MozillaBuild + Visual Studio) or on a Mac (Xcode) is Firefox's normal path and
  should work with a mozconfig like `firefox/mozconfigs/linux` without the Linux-specific lines, but it has not
  been tried and no mozconfig for it exists. The shell scripts need bash.
- `mach` prints only warnings when it thinks an AI agent is driving it; the full log is under
  `<objdir>/.mozbuild/logs/build/`.

## Things learned the hard way

- **Sync engines** load only once Firefox Sync does (a signed-in profile, or on sign-in): Arcla registers its
  engine on `weave:service:ready` and never loads Sync itself. SessionStore's module moved to `moz-src:` in 161;
  `arcla-sync.sys.mjs` uses the window's `SessionStore` rather than importing it by a path that may move again.

- **User agent.** `--with-app-basename=Arcla` makes the user agent `Arcla/160.0.1`, and addons.mozilla.org then
  refuses to install add-ons. `MOZ_APP_UA_NAME` and `MOZ_APP_VENDOR` cannot be set from a mozconfig, only implied
  from `browser/moz.configure`; that is patch 0003. The add-on ID stays Firefox's on purpose.
- **Cross-builds from a source tarball** need `--enable-bootstrap` in the mozconfig, or the Windows SDK and
  macOS SDK are not fetched.
- **The compile cache (sccache) did not help** between build directories: 12 hits in about 6,300 compiles.
- **Popup windows** are marked with `popup-window` on the root element in this Firefox version (not
  `chromehidden`). The whole stylesheet is nested under a root selector that excludes them.
- **The address bar** is the command bar. It is `position: fixed` while focused; the results list is a popover
  anchored to it. A hidden (`visibility: hidden`) address bar cannot take focus, which is why the hidden-sidebar
  state moves the toolbar strip off screen instead. Firefox clips the open bar's shadow at
  `--urlbar-joint-background-shadow-margin`; the stylesheet widens it.
- **Firefox's own sidebar buttons** live in the shadow tree of `sidebar-main`; they are hidden with an adopted
  stylesheet from `arcla.js`, not from `arcla.css`.
- **An empty space** needs one tab on screen because Firefox always does; `arcla.js` keeps a hidden blank
  "placeholder" tab for that and removes it when a real tab opens.
- **Session restore** applies saved tab data after the window opens; `arcla.js` re-reads each tab's space and
  pinned flag on `SSTabRestoring` and `SSWindowRestored`. The active space is per window (session store), with a
  preference as the starting point for new windows.
- **Firefox's tab drag code assumes its own layout.** It positions a dragged tab against `#tabbrowser-tabs` (which
  must be a positioned box), takes the box that holds New Tab as the end of the list, shifts rows by Firefox's own
  tab order, and cleans up only in its own drop handler. Each of these bit: see the comments in `arcla.css` and
  `arcla.js`, and `firefox/test/e2e.py`, which drags rows and watches every step.
- **A covered window gets few animation frames.** Anything placed from `requestAnimationFrame` alone is late or
  never placed in a window behind another one; place it at once and use frames only to follow animations.
- **Marionette** needs `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` to drive the browser's own window; the test driver
  sets it. Its window screenshot does not include OS-level panels or the window frame; `web.py` uses ImageMagick's
  `import` for one screenshot when it is available.
- **Machines behind an inspecting HTTPS proxy** need the proxy's certificate in the test profile:
  `web.py --ca <file>` (uses `certutil`). A normal PC does not need it.

## Never verified anywhere

- Window controls and window dragging on Linux and macOS. The Linux test display had no window manager, so
  Firefox drew no controls; the 70px padding for the macOS traffic lights is a guess. On **Windows** they were
  checked with real mouse input on 2026-11-24 (`firefox/test/window.py`), with `--inject` on stock Firefox.
- The compiled Arcla on Windows (installer, icon, branding, the two-window stage) and anything on macOS. Only
  stock Firefox with `--inject` has been run on Windows; see `firefox-status.md`.
- Sync of spaces with a real Mozilla account (sign-in, upload, download): `sync.py` plays the server; see
  `firefox-status.md`, 2026-12-02.
- A real Google login, DRM video, drag and drop between favorites / pinned rows / tabs, private windows,
  customize mode, fullscreen, right-to-left.

## Open decisions for the maintainer

- Signing certificates (Windows code signing, Apple Developer ID and notarisation), an update server, and a
  Google Safe Browsing API key: none exist, and all matter before a build is given to users.
- The URL pill shows only the site's name and no security icon (as in Arc); a page without https gets the words
  "Not secure" instead. Whether that is enough is the maintainer's call, as is whether an address should stay
  visible when the sidebar is hidden.
- Window controls sit at the top left of the sidebar on every system. That is where macOS has them; on Windows
  programs normally have them top right. They work there; moving them is a layout choice, not a fix.
- `--version` prints "Arcla Arcla 160.0.1" because vendor and app name are the same word.

## Repository rules that apply

`CLAUDE.md` at the repository root: update the documentation with every change, run the code review and security
review and fix their findings, keep the tests passing and add a test stage for changed behaviour. For this branch,
the maintainer's instruction overrides the "merge to main" part: push only to `claude/firefox-base`.
