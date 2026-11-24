# Arcla on Firefox: status

Experiment on branch `claude/firefox-base` (draft PR #3, not to be merged until an engine is chosen). The
Electron prototype in `src/` is untouched. How the layer is organised and how to build it:
[`firefox/README.md`](../firefox/README.md). Screenshots: [`docs/firefox/`](firefox/). Notes for whoever continues the work:
[`firefox-handoff.md`](firefox-handoff.md).

## What works (run on the compiled Arcla binary, Linux x86_64)

| | Evidence |
|---|---|
| Unmodified Firefox 160.0.1 compiles from source and runs | `docs/firefox/01-unmodified-firefox.png` |
| Arcla builds as a layer: 3 patches (6 lines added, 1 changed), branding, one component, no Firefox source in the repo | `firefox/scripts/apply.sh` + `build.sh linux` |
| Sidebar-first window, URL pill, command bar, favorites, pinned rows, spaces with themes, two windows sharing spaces, restart persistence | `firefox/test/smoke.py`: all 14 stages pass; `02`–`05` screenshots |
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
| Full compile, Arcla for Windows x86_64, cross-compiled from Linux | 77 min 51 s |
| Package for Windows (zip + installer) | 2 min 57 s |
| Full compile, Arcla for macOS arm64, cross-compiled from Linux (interrupted and resumed) | about 68 min in total |
| Package for macOS (dmg) | 28 s |
| Configure a macOS cross-build from Linux (fetches the macOS SDK) | 39 s |

Artifact mode was not tried: the full compile works on this machine.

## Reviews

- Code review (`/code-review high main`): ten findings, all fixed, each behaviour change covered by a smoke-test stage.
- Security review (`/security-review`): no vulnerabilities reported.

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
- **Drag and drop** between favorites / pinned / tabs is Firefox's own plus a rule that pins a row dragged above
  the divider; only the keyboard path (`Ctrl+D`) is tested.
- **Remaining Firefox wording and images.** The brand strings are Arcla, but some of Firefox's interface text
  names Firefox products directly (Sync, "Firefox View", Relay), and the Windows installer bitmaps, Windows
  Store tiles and macOS disk-image background still come from Firefox's trademark-free "unofficial" set
  (a globe, not the Firefox logo).
- **Google API keys.** Like any unofficial Firefox build, Arcla has no keys for Google Safe Browsing or Google
  location; about:support lists them as missing. Without the Safe Browsing key, phishing and malware list updates
  do not work. Whether DRM video (Widevine) plays was not checked.
- **Updates.** The updater is disabled in the build; there is no update server. A distributed build would stay on
  160.0.1, without security fixes, until that exists.
- **Signing.** Nothing is code-signed or notarised.
- **Address-bar identity cues.** The unfocused URL pill hides the "Not Secure" text label (the icon and address stay),
  and with the sidebar hidden no address is visible at all. A design decision to make, not yet made.
- **Tab groups** are switched off: a group is not tied to a space yet.
- Customize-toolbar mode, private windows, fullscreen and right-to-left layouts were not looked at.
- Differences from the prototype: `Ctrl+T` opens a blank tab under the command bar (the prototype opens no tab
  until you pick something); the pill shows the address, not only the host; pinned rows close like normal tabs;
  no hover-to-peek for the hidden sidebar; no two-finger swipe between spaces.

## Windows and macOS from Linux

Both use Firefox's own cross-compile path (clang, with the SDKs fetched by the build's bootstrap):
`firefox/mozconfigs/windows-cross` and `macos-cross`.

**Windows x86_64: compiles and packages.**

- `build.sh windows-cross` finished in 77 min 51 s and `package.sh windows-cross` produced
  `arcla-160.0.1.en-US.win64.zip` (130 MB) and `arcla-160.0.1.en-US.win64.installer.exe` (86 MB).
- Two things had to be installed on the Linux machine first: `msitools` (to unpack the Windows SDK) and the
  32-bit C library (`libc6:i386`; Mozilla's bundled Wine, used to run Microsoft's `midl.exe`, needs it).
- **It has not been run on Windows.** Under the bundled Wine, `arcla.exe --version` prints `Arcla Arcla 160.0.1`,
  so the binary loads; its window did not open there (that Wine build is for build tools), so there is no
  screenshot and the interface is unverified on Windows.
- The installer still shows the generic globe artwork from Firefox's unofficial branding, and nothing is signed:
  Windows SmartScreen will warn on download and on first run.

**macOS (Apple Silicon): compiles and packages.**

- `build.sh macos-cross` compiled, and `package.sh macos-cross` produced `arcla-160.0.1.en-US.mac.dmg` (103 MB)
  containing `Arcla.app` (arm64, bundle id `app.arcla.arcla`, minimum macOS 10.15).
- The compile was interrupted by a restart of the build machine at about 42 minutes and then needed `rsync`
  installed for the app-bundle step. The resumed runs took 25 min 54 s and 23 s, so the total is roughly
  68 minutes; there is no single clean measurement.
- **It has not been run on a Mac**, and cannot be from Linux.
- It is not signed with a Developer ID and not notarised. The main executable carries only the ad-hoc signature
  the linker adds; the app bundle as a whole has none. Gatekeeper will refuse it on first open. To try it:
  copy `Arcla.app` to Applications, then in Terminal run
  `xattr -cr /Applications/Arcla.app && codesign --force --deep --sign - /Applications/Arcla.app`.
  These steps are the usual ones for unsigned apps and are untested for this build.
- Intel Macs are not covered: this is an Apple Silicon build only.

## Rebuild

See [`firefox/README.md`](../firefox/README.md). Everything large lives outside the repository in `$ARCLA_WORK`.
