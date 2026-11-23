# Arcla on Firefox: status

Experiment on branch `claude/firefox-base` (draft PR #3, not to be merged until an engine is chosen). The
Electron prototype in `src/` is untouched. How the layer is organised and how to build it:
[`firefox/README.md`](../firefox/README.md). Screenshots: [`docs/firefox/`](firefox/).

## What works (run on the compiled Arcla binary, Linux x86_64)

| | Evidence |
|---|---|
| Unmodified Firefox 160.0.1 compiles from source and runs | `docs/firefox/01-unmodified-firefox.png` |
| Arcla builds as a layer: 3 patches (10 lines), branding, one component, no Firefox source in the repo | `firefox/scripts/apply.sh` + `build.sh linux` |
| Sidebar-first window, URL pill, command bar, favorites, pinned rows, spaces with themes, restart persistence | `firefox/test/smoke.py`: 11 stages pass; `02`–`05` screenshots |
| Rebrand: app name, vendor, window title, icon, binary `arcla`, package name | `07-arcla-about-support.png` |
| Google sign-in page shows the normal form | `firefox/test/web.py`; `06-arcla-google-sign-in.png` |
| uBlock Origin installs from addons.mozilla.org through the site's own button and Firefox's prompt | `firefox/test/web.py`; `08`, `09` screenshots |
| Linux package: `arcla-160.0.1.en-US.linux-x86_64.tar.xz`, 82 MB; unpacked into a clean folder it passes the smoke test | `firefox/scripts/package.sh linux` |

## Measured (4 cores, 15 GB RAM)

| Step | Time |
|---|---|
| Download source (781 MB) / unpack (4.9 GB) | 75 s / 53 s |
| `./mach bootstrap` | 2 min 5 s |
| Full compile, unmodified Firefox | 79 min 10 s |
| Full compile, Arcla (separate build directory; the shared compile cache gave 12 hits in ~6,300) | 71 min 26 s |
| Rebuild after changing the vendor and user-agent configuration | 12 min 54 s |
| Rebuild after changing only interface files (`build.sh linux faster`) | 4.7 s |
| Package | 3 min 23 s |
| Configure a Windows cross-build from Linux (fetches a 2 GB Windows SDK from Microsoft) | 3 min 44 s |
| Configure a macOS cross-build from Linux (fetches the macOS SDK) | 39 s |

Artifact mode was not tried: the full compile works on this machine.

## Found along the way

- Rebranding changes the user agent to `Arcla/160.0.1`, and addons.mozilla.org then refuses to install
  ("Download Firefox"). Patch 0003 keeps `Firefox/160.0` in the user agent. The first Arcla build failed the
  add-on check for this reason; the rebuilt one passes.
- The add-on ID stays Firefox's, so extensions written for Firefox consider Arcla compatible.

## Not verified, or not done

- **A real Google login.** Only the first sign-in page was checked; finishing needs an account.
- **Window controls** (close / minimise / maximise). The test display has no window manager, so Firefox
  draws none there. A rule places them at the start of the toolbar strip; it has never been seen working.
- **macOS and Windows, on real machines.** Nothing has been run there. The macOS traffic-light spacing is a guess.
- **Windows and macOS cross-compiles**: see below.
- **Drag and drop** between favorites / pinned / tabs is Firefox's own plus a rule that pins a row dragged above
  the divider; only the keyboard path (`Ctrl+D`) is tested.
- **Remaining Firefox wording and images.** The brand strings are Arcla, but some of Firefox's interface text
  names Firefox products directly (Sync, "Firefox View", Relay), and the Windows installer bitmaps, Windows
  Store tiles and macOS disk-image background still come from Firefox's trademark-free "unofficial" set
  (a globe, not the Firefox logo).
- **Google API keys.** Like any unofficial Firefox build, Arcla has no keys for Google Safe Browsing or Google
  location; about:support lists them as missing. Whether DRM video (Widevine) plays was not checked.
- **Updates.** The updater is disabled in the build; there is no update server.
- **Signing.** Nothing is code-signed or notarised.
- Customize-toolbar mode, private windows, fullscreen and right-to-left layouts were not looked at.
- Differences from the prototype: `Ctrl+T` opens a blank tab under the command bar (the prototype opens no tab
  until you pick something); the pill shows the address, not only the host; pinned rows close like normal tabs;
  no hover-to-peek for the hidden sidebar; no two-finger swipe between spaces.

## Windows and macOS from Linux

Both configure from this Linux machine with Firefox's own bootstrap fetching the SDKs
(`firefox/mozconfigs/windows-cross`, `macos-cross`).

- Windows compile: in progress at the time of writing.
- macOS compile: not started.
- Even when they compile, the results are unsigned. Windows will warn (SmartScreen); macOS will refuse to open an
  unsigned, un-notarised app without the user overriding it. Signing needs certificates this machine does not have.

## Rebuild

See [`firefox/README.md`](../firefox/README.md). Everything large lives outside the repository in `$ARCLA_WORK`.
