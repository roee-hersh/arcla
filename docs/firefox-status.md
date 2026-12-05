# Arcla on Firefox: status

Firefox is Arcla's engine: the maintainer chose it on 2026-12-01 and dropped the Chromium version, whose files are
only in `main`'s git history. It was built on branch `claude/firefox-base` and went into `main` through PR #3. The
Electron prototype was removed on 2026-12-02 and is only in git history. How the layer is organised and how to build it:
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

## 2026-11-28: the preview on macOS, and preview copies no longer update themselves

**The macOS path has never been run on a Mac.** No Mac is available to this project's sessions; the
maintainer will be the first to run it. What was checked, on Windows 11:

- `test/preview.py` now takes a macOS `Firefox.app` (or the folder holding it, such as a mounted `.dmg`) and
  makes `DEST/Arcla Preview.app` with `ditto`. In the bundle the autoconfig goes where Firefox reads it, in
  its own folder `Contents/Resources/`: `defaults/pref/arcla-preview.js`, `arcla-preview.cfg`, the chrome
  manifest and `distribution/policies.json`. Then it puts `branding/arcla/firefox.icns` in place of the
  bundle's icon file, drops `CFBundleIconName` (an icon in an asset catalog would win over the `.icns`), sets
  `CFBundleName`/`CFBundleDisplayName` to "Arcla Preview" in `Info.plist` and in any `*.lproj/InfoPlist.strings`,
  and runs `xattr -cr`, `codesign --force --deep --sign -`, `codesign --verify --deep --strict`, `touch`. The
  bundle identifier stays `org.mozilla.firefox`: changing it is not needed to launch and was left alone. The
  Windows-only window-icon code stays off (the icon path is empty off Windows). It refuses a destination that
  overlaps stock Firefox and a `--profile` inside the everyday Firefox profiles folder.
- `test/preview-mac.sh` is the one command: it opens `~/Downloads/Firefox 160.0.1.dmg` (or a given `.app` or
  `.dmg`), compares the version in `application.ini` with `upstream.conf` and warns, remakes the copy if its
  Firefox version changed, runs `preview.py`, writes `~/arcla-preview/Start Arcla Preview.command` for later
  starts, and starts the copy with `open -n -a … --args --no-remote --profile ~/arcla-preview/profile`.
  `bash -n` passes; shellcheck is not installed here. The steps for the maintainer are in
  [`firefox/README.md`](../firefox/README.md#preview-on-a-mac-without-a-build).
- `test/test_preview.py` (12 tests, pass) builds a fake bundle on disk and checks every file's place, that
  stock is untouched, the name and icon changes, that every file is written before signing, and the exact
  commands; also the Windows and Linux layouts and merging into an existing `policies.json`.
- Every preview copy, on every platform, gets `distribution/policies.json` with `DisableAppUpdate`. Checked on
  a new Windows copy (`C:\arcla-test\preview-mac-preview`, from `C:\arcla-test\firefox-stock`, 160.0.1): with a
  temp profile, `Services.policies` is active with `DisableAppUpdate: true`, `canCheckForUpdates` is false,
  `about:policies` lists it, the interface loads and the title is "Arcla"; `smoke.py` passed on it, no `--inject`.

Most likely to go wrong on the Mac, in order:
1. **Signing.** `codesign --deep` on a re-signed Firefox drops Mozilla's entitlements; with an ad hoc signature
   and no hardened runtime they should not be needed, but a crash at start or a content process that will
   not start would point here (`codesign --verify` output, Console.app crash report).
2. **Gatekeeper.** If the quarantine mark survives (for example an unusual copy of the repository), macOS
   blocks the app; README step 4 has the way past it.
3. **The autoconfig location.** If the window opens as plain Firefox, `Contents/Resources/defaults/pref/` or
   the `.cfg` beside it was not read: the Browser Console would be empty of Arcla errors and
   `about:config` would show `general.config.filename` unset.
4. **The `resource://arcla-dev/` path.** It is the repository's `file://` URL; a repository in Documents,
   Desktop or Downloads may be blocked by macOS privacy rules, so the README says to clone into the home folder.
5. **Title and icon.** The window title rename was written for Windows titles; the Dock icon may stay
   Firefox's until macOS refreshes its icon cache; the menu bar's "About Firefox" and similar come from
   Firefox's own files and stay "Firefox".
6. **Opening the app by itself** (not through the `.command` file) starts it without `--profile`, and Firefox
   then makes a new profile beside the everyday Firefox's. Not prevented, only documented.

If it fails, the maintainer should send what `preview-mac.sh` printed and the Browser Console (Cmd+Shift+J)
errors.

**The maintainer's Windows copy** (`C:\arcla-test\arcla-preview`) had no such policy and updated itself to
Firefox 161.0; its profile `C:\arcla-test\try-profile` has been used by 161 and now raises Firefox's "you've
launched an older version" dialog when a 160.0.1 copy opens it. Not touched. Re-creating it would mean:
quit it, delete or rename the folder, run `preview.py C:\arcla-test\firefox-stock C:\arcla-test\arcla-preview`
(160.0.1, now with the policy), and then either start on a new profile, or keep the old one and start once with
Firefox's `--allow-downgrade` flag on a backup copy of it first, since a profile written by a newer Firefox is
not guaranteed to work in an older one. The other sessions' copies (`C:\arcla-test\preview-*`) were made
without the policy too and were all still 160.0.1 when looked at; running `preview.py` over each again adds it.

## CI on Linux

### 2026-12-02: CI tests the Firefox version; the Electron prototype is removed

The Electron prototype (`src/`, its test `test/smoke.js`, `package.json`) is removed; it is in git history. Its test
stalled on CI now and then (issue #2), and it was the only thing CI ran.

`.github/workflows/ci.yaml` now runs on every pull request and on `main`, on GitHub's `ubuntu-latest`. It downloads
Firefox 161.0 for Linux from archive.mozilla.org, checks it against the SHA-256 pinned in the workflow and against
the one in Mozilla's `SHA256SUMS` for that release, makes a preview copy of it with `preview.py` (as is done by hand
on Windows), and runs the test scripts on the copy under `xvfb-run -a -s "-screen 0 1440x900x24"`, one job per
script, in parallel. The preview copy rather than `--inject`: with `--inject` only the first window gets the
interface, so `look.py`, `appearance.py` and step 24 of `github.py` (second and private windows) failed every time,
and `smoke.py` skips its second-window step.

| Script | In CI | Runs on CI |
|---|---|---|
| `test_preview.py`, `test_mar.py` | yes | a few seconds |
| `test_macsign.py` | yes, since 2026-12-03 | a few seconds; downloads the pinned `rcodesign` (10 MB) and checks its SHA-256 |
| `test_release_files.py` | yes, since 2026-12-04 | a few seconds; made-up files, nothing is built |
| `test_winsign.py` | yes, since 2026-12-04 | a few seconds, after installing `osslsigncode` and `p7zip-full`; made-up programs, a throwaway certificate, nothing is built |
| `smoke.py`, `blank.py`, `edges.py`, `pill.py`, `look.py`, `github.py`, `e2e.py`, `split.py`, `arc.py`, `touches.py`, `peek.py`, `logins.py`, `archive.py`, `ai.py`, `update.py`, `miniplayer.py`, `littlearc.py`, `boosts.py`, `shortcuts.py` | yes | 0.5 to 7 minutes each (`split.py` is the longest); `archive.py` added 2026-12-02, see below |
| `sync.py` | yes, since 2026-12-02 | two browsers at once; added with Sync (see below) |
| `exportspaces.py` | yes, since 2026-12-05 | two browsers, one after the other; added with Export Spaces (see below) |
| `adblock.py` | yes, since 2026-12-05 | about a minute; the preview copy has uBlock Origin in it (`preview.py` downloads the pinned `.xpi` from addons.mozilla.org and checks its SHA-256). Since then every script runs with uBlock Origin installed, as in a new profile |
| `design.py` | no: fails every time on Linux | The design's window buttons (minimise, maximise, close, top right) are the Windows title bar's. On Linux under Xvfb Firefox draws none, so they measure 0 x 0 and the sidebar button sits 128 px further left than the design says: 4 of 52 measurements off. It measures the Windows window; it passes there. |
| `appearance.py` | no: fails every time on Linux, in two ways | In two runs of three the tabs of the Dark space were not back after the restart within the test's 20 seconds ("the Dark space's restored tabs"). In the third, six results in the search box of a Dark space over a light system had blue text (53, 132, 228) on (42, 42, 48), a contrast of 3.8:1, under the 4.5:1 the test asks. Neither was looked into; both need a Linux machine. It passes on Windows. |
| `window.py` | no | Moves the real mouse; Windows only. |
| `web.py` | no | Needs the real web (Google's sign-in page, addons.mozilla.org). |
| `tour.py` | no | Takes pictures to be looked at; it has nothing to pass or fail. |
| `readme_shots.py` | no | Takes the README's pictures; not a test. |
| `update_e2e.py` | no | Needs a Windows build made with throwaway signing keys ([updates.md](updates.md#trying-an-update-locally)); run by hand before a release changes the updater. |

Which scripts are in: each was run three times on a preview copy on CI, and three more times on the final workflow
(the pull request's last commit and two re-runs of it); only scripts that passed every time are in. `smoke.py`,
`blank.py`, `edges.py` and `pill.py` also passed three times of three with `--inject`. No test was changed. The
tests are still run by hand on a preview copy on Windows (see `firefox/README.md`, "Test"), including the ones CI
leaves out.

### 2026-12-02: Arc's small touches

Four touches, tested by `firefox/test/touches.py` (six steps) on a Windows preview copy of Firefox 161.0, and on CI
from this pull request on (it was not run three times on CI first, as the scripts above were):

- **Ctrl+Tab in the order tabs were used**: Firefox's `browser.ctrlTab.sortByRecentlyUsed`, now on. Arcla hides the
  tabs of other spaces and Firefox leaves hidden tabs out of this list, so Ctrl+Tab stays in the space on screen: the
  test uses a tab in another space more recently and checks Ctrl+Tab skips it. Holding Ctrl shows Firefox's own
  panel of page pictures.
- **Ctrl+Shift+C copies the page's link**, with a "Copied link" note in the page's top corner for 1.6 s (light on a
  dark space). It takes the key from Firefox's Inspector, which keeps F12 and Ctrl+Shift+I. A password typed into the
  address is not copied, and a look-alike name is copied encoded (`xn--...`), as Firefox's address bar copies it;
  a private window's copy is marked private, which keeps it out of Windows' clipboard history. A blank page copies
  nothing. Like Arc's, the key is Arcla's even inside a page: a terminal in a web page does not get it.
  **The copy is clean** (issue #80): tracking parameters are taken out by the stripper behind Firefox's **Copy Clean
  Link** (`nsIURLQueryStringStripper.stripForCopyOrShare`), with Firefox's lists, not one of Arcla's: its
  strip-on-share list (`utm_*`, `fbclid`, `gclid`, `msclkid`, about 200 in all, and more on certain sites) and
  `privacy.query_stripping.strip_list` with its remote list. The page's own parameters and the `#` part stay; an
  address with nothing to take out is copied as it is, and one with only tracking parameters loses its `?` too.
  Firefox loads those lists only when the stripper is first asked for, and until then answers "nothing to strip",
  so Arcla asks once when a window is idle after start (`setUpCleanCopy`); without that the first copy after a
  start kept everything. `privacy.query_stripping.strip_on_share.enabled` (on in Firefox) turns it off.
  `touches.py` checks three local addresses (tracking and own parameters mixed, none to strip, only tracking) and
  that a cleaning question 2 s after that idle moment is already answered. A copy made in the instant
  before (the window not yet idle) can still keep them.
- **Picture-in-picture when you leave a playing video**: Firefox's
  `media.videocontrols.picture-in-picture.enable-when-switching-tabs.enabled`, now on. Firefox only does it for a
  video it would offer the button for (45 s or longer, with sound, at least 140 px), and closes the window when you
  come back. Switching space counts as leaving the tab. The test plays a muted 60 s clip from a local server.
- **Switching spaces**: `Ctrl+1` to `Ctrl+9` pick a space by its place (in Firefox they pick a tab; with fewer spaces
  the key does nothing; the number pad's digits too). Two fingers sideways on the sidebar move the space's header and tabs with them, with the
  name of the space they lead to coming in from the side; past a third of the sidebar, or with a flick, that space
  opens, otherwise the list springs back. A flick counts only after 24 px, so a small sideways nudge while scrolling
  does not switch. No wrapping round at the first or last space. Only sideways scrolling over
  the sidebar is taken; up and down still scroll the list, and a swipe over the page still goes back and forward.
  Tested with wheel events sent to the sidebar, and on Windows also through Firefox's synthesized precision-touchpad
  pan (`sendNativeTouchpadPan`), which goes through the same Direct Manipulation path as a touchpad: 200 px each way
  switched space and back. **Not tried with real fingers**: which way a real swipe goes depends on the system's
  scrolling direction setting (the default, "natural", is what it was written for). On macOS it has not been run.

**Widevine (Netflix-style DRM), report only.** Arcla builds have Widevine compiled in (Firefox's default for desktop
builds; Arcla's mozconfigs do not turn it off). On 2026-12-02, on Windows 11, with fresh profiles: Firefox's own
updater installed Widevine 4.10.3112.0 into both the compiled Arcla 161.0 (a compiled Windows build kept for testing) and stock Firefox
161.0, and on a local page `requestMediaKeySystemAccess('com.widevine.alpha')` succeeded and the module answered a
licence request in both. Playback of real protected video was not tried: that needs a licence server, and Netflix
needs signing in, which these checks do not do. One difference to watch: Mozilla's Windows release has Google's
"verified media path" signatures next to its programs (`firefox.exe.sig`, `xul.dll.sig`,
`plugin-container.exe.sig`), and an Arcla build has none. Services that require that check may refuse to play or
play at a lower quality; only a signed-in try on the real site would tell which.

## Windows 11, on a real PC

### 2026-12-05: Firefox 161.0.1 (#61)

The pin moved from 161.0 to 161.0.1, Mozilla's current release with its security fixes. `bump-firefox.sh
161.0.1` checked the signature on Mozilla's `SHA256SUMS` against Mozilla's release key; the source and Linux
checksums are the same as on the Firefox watch's branch `firefox-161.0.1`, which also raised `firefox/VERSION`
to 0.1.3 and was not merged. Arcla's version is left as it is here. All five patches apply to the 161.0.1 source.
CI reads the version and the Linux checksum from `firefox/upstream.conf`, so it tests on 161.0.1 without a
change of its own.

- Stock Firefox 161.0.1 for Windows (`Firefox Setup 161.0.1.exe`, its SHA-256 the one in Mozilla's signed
  `SHA256SUMS`) is unpacked in `C:\arcla-test\firefox-stock-161.0.1`, for preview copies.
- On a preview copy of it, headless (`MOZ_HEADLESS=1`, 1440 x 900): `smoke.py`, `e2e.py`, `peek.py` and
  `update.py` passed on this branch before and after it was rebased onto the mini player (#91), and
  `miniplayer.py` after (the About window says `Based on Firefox 161.0.1`). After `main` was merged in again
  (#93, #95, #96, #97, #99): `smoke.py`, `update.py`, `miniplayer.py`, `littlearc.py`, `exportspaces.py` and
  `boosts.py` passed. A preview copy made before #97 fails `update.py`'s hourly-check step, because
  `preview.py` writes Arcla's preferences into the copy when it makes it: run `preview.py` over the copy again.
- `blank.py` step 4b failed once in CI on 161.0.1. A tab closed and opened again comes back with its title from
  the session; Firefox then loads the page again and the tab shows its address until the page's title arrives.
  On 161.0.1 that load can start a moment later, and the step read the label in between. The tab was in first
  place throughout. On Linux (WSL, `xvfb-run`) the step failed in 4 of 14 runs on 161.0.1 and in none of 6 on
  161.0 with the same code; it now checks the place at once and the label once the page has loaded, and passed
  8 of 8 there. After `main` was merged in again (#92), on a Windows preview copy of 161.0.1 with uBlock Origin
  in it: `adblock.py`, `blank.py` (four times), `smoke.py` and `e2e.py` passed. The copy reports version 161.0.1;
  its user agent says `Firefox/161.0`, as Firefox gives only the major version.
- `split.py` failed three times there, each time on frame counts and pacing in steps 26, 27, 29 and 31
  ("only 54 frames", "did not come to its half by degrees"), while other sessions ran browser tests on this
  PC. A preview copy of stock 161.0 with the same code, run right after, failed the same steps the same way,
  so it is this PC's load and not 161.0.1. `split.py` on 161.0.1 in CI is the check.
- The update from an installed 161.0 to 161.0.1: [docs/updates.md](updates.md#tested) (5 December).
- The release workflow's signing rehearsal on this pull request failed: `winsign.py repack` writes the Firefox
  version into the installer's own details, which had room for `161.0` but not `161.0.1`. Longer details now go
  at the end of the installer part's resources ([Updates](updates.md#windows-code-signing)). `test_winsign.py`
  has a step for it and passed in WSL with all eight steps; Windows 11 read the moved details, and an
  installer made from Firefox 161.0.1's part with them unpacked and started its `setup.exe`.

### 2026-12-05: the shortcut editor (#86)

Arcla's shortcuts, and Firefox's most used ones, can be given other keys (`docs/firefox-design.md`, "Keyboard
shortcuts"). Firefox's go through Firefox 161's own `CustomKeys` (the engine of `about:keyboard`).

- `shortcuts.py` (new, in CI): ten steps, keys pressed through `nsITextInputProcessor` into the browser
  window. The editor opens from the sidebar's menu and lists every shortcut; README's table has the same
  actions in the same order with the same keys; a clash is refused naming the other shortcut and offers a swap,
  which swaps; `Ctrl+P` (Firefox's Print), `Ctrl+Tab` and a plain letter are refused; Pin moves to
  `Alt+Shift+P` (the new keys pin, `Ctrl+D` no longer does) and Firefox's New tab to `Alt+Shift+T` (the new keys
  open a tab, `Ctrl+T` no longer does) and to `Ctrl+Shift+1` (kept as `Ctrl+!`, which works); `F5` for Reload is
  refused as a key Reload already has; a focus moved into the page stops a recording; Little Arcla's `Ctrl+Alt+N` moves to
  `Ctrl+Alt+K` (the new keys open one, the old ones do not) and back; a second window follows, also a change made while it is open; after a
  restart the keys are still there and work; reset one; reset all (Firefox's too). Passed headless on a Windows
  preview copy of Firefox 161.0 made from this branch. Its screenshots (the editor, a clash, changed keys) were
  looked at.
- `github.py` lists the sidebar's right-click menu exactly; it has the new **Keyboard Shortcuts…** at the end.
- Not run: a Mac (the ⌘ display and `⌃X` default are written from Firefox's own rules, not seen), a real
  keyboard, a non-Latin layout, `about:keyboard` and Arcla's editor open side by side.

### 2026-12-05: Boosts (#85)

Zap, a site's own CSS, a font and a tint, per site (`docs/firefox-design.md`, "Boosts").

- `boosts.py` (new, in CI): two sites on 127.0.0.1 on two ports. Zap mode with real (trusted) mouse events from
  Marionette: the outline, a click hiding the element and not following a link, Esc from the page and from the
  window; the zap after a reload, not on the other site, brought back from the card's list; CSS live and after a
  reload, winning over an inline style, with an `@import` and an `@-moz-document` that tries to leave its block
  both dropped (and nothing fetched); a font (not in code) and a tint; Off and On; a restart; Remove all Boosts.
  Passed headless on a Windows preview copy of Firefox 161.0; its screenshots (Zap mode, the card, the lit ⚡) were
  looked at.
- Firefox 161 loads a window actor into a web page's process only when it is registered with
  `safeForUntrustedWebProcess: true`; without it `getActor` fails with "doesn't match remote type".
- A preview copy loads the interface from the repository, which a page's process may not read (the content
  sandbox): `preview.py` now lets it read that one folder (`security.sandbox.content.read_path_whitelist`). A built
  Arcla has the module inside it and needs nothing. Whether CI's Linux sandbox needs the same is shown by the
  `boosts.py` job.
- Code review (7 findings: Esc before the page has focus, the font reaching code inside `<pre>`, a CSS save after
  Remove, the card staying open on another site, the pill not refitted, a closed window at start, the site limit)
  and a security review (nothing exploitable; three notes fixed) were done; `/security-review` itself could not run
  from this session's folder, so the review was done by a separate reviewer on the branch's diff.
- Not run: a built Arcla (the module from `chrome://browser/content/arcla/`), real sites, a Mac, private windows
  (the card is not offered there; not tested), pages restored at start before the file is read (they get their
  Boosts a moment later).

### 2026-12-05: Export Spaces and Import Spaces (#88)

Every space, its pinned rows, folders, splits and the favourites, to one JSON file and back
(`docs/firefox-design.md`, "Spaces file").

- `exportspaces.py` (new, in CI): two throwaway profiles and a local server. A gets three spaces with the three
  kinds of logins, pinned rows, two folders (one open, one closed), two splits (one in a folder), a tab below the
  line and two favourites, and exports from the sidebar menu; the file is checked field by field. B, a new
  profile, imports it from the menu: the confirmation is checked before anything changes, then every space, row,
  folder, split, favourite and set of logins. A second import adds "Home (2)" and the rest beside them and changes
  nothing that was there. Four files that cannot be imported (not JSON, another kind of JSON, version 2, nothing
  readable) each change nothing; a partly broken one brings what is sound and counts the 7 things left out. After
  a restart the spaces are there, and an export then still has the tabs not loaded since. Firefox's file dialog
  is answered by the test (`Arcla.pickSpacesFile`), not shown.
- Passed headless on a Windows preview copy of Firefox 161.0 made from this branch. Also run there, headless:
  `arc.py` (Import from Arc builds with the same code, which now takes a colour, Appearance, logins and folder
  colours), `github.py` (the sidebar menu's list now ends with Export Spaces and Import Spaces), `sync.py`
  (export reads Sync's picture of the window) and `smoke.py`: all passed.
- The code review found that an export right after a restart left out every pinned tab not loaded since (they
  say about:blank until loaded); export now takes those addresses from the session, and step 10 checks it.
### 2026-12-05: the built-in ad blocker (#79)

uBlock Origin 1.77.4 ships in the release build and in preview copies, as a distribution add-on that a new
profile installs on its first start (`docs/firefox-design.md`, "Ad blocker").

- `adblock.py` (new, in CI): nine steps on a local server only. A new profile has the add-on (profile scope,
  source "distribution", updatable, removable); its button sits in the top row beside the AI button; the test
  page's ad script is blocked; the per-site switch in uBlock's own popup lets it through on that site only; the
  sidebar menu's "Block Ads and Trackers" turns it off and on; a restart keeps it and the site exception; after
  it is removed and the browser restarts it stays removed. Passed headless on a Windows preview copy of
  Firefox 161.0 made from this branch, several times. Screenshots `24-ad-blocker-blocked.png` and
  `24-ad-blocker-allowed.png`.
- Also run headless on that copy, with the add-on in every test profile: `smoke.py`, `e2e.py`, `blank.py`,
  `edges.py`, `look.py`, `pill.py`, `arc.py`, `touches.py`, `peek.py`, `logins.py`, `archive.py`, `sync.py`,
  `ai.py`, `update.py`, `github.py`, `miniplayer.py`, and `test_preview.py`.
- `github.py` expected the old sidebar menu; it now expects the new item last. `sync.py` failed on Linux CI
  twice: a new profile's blocker holds the first requests until its lists are ready, and B's pinned page was
  still `about:blank` when it synced. The test now waits for every page to load first.
- `split.py` failed only its frame-count timing steps (26, 27, 31), twice, while other sessions' browsers
  loaded the machine; run alone, all 42 steps passed.
- The Release workflow's Mac test found the button past the sidebar's edge, over the page: it followed the AI
  button, which on macOS sits after the sidebar button at the sidebar's edge. It now goes before the leftmost
  of the two (on macOS, before the sidebar button), and `adblock.py` checks overlap in both directions.
- Test profiles resolve uBlock's list hosts to the local machine (`network.dns.localDomains`), so no test
  reaches them.
- Not run: the Windows and Mac release builds on a real machine (the Release workflow builds both on this pull
  request; its Mac and Windows test jobs run `adblock.py` and check the packaged add-on's SHA-256), real
  ad-heavy sites, uBlock updating itself from addons.mozilla.org, a Mac by hand.

### 2026-12-05: the mini player (#83)

A tab that plays sound and is off screen gets a player at the bottom of the sidebar, above the update card
(`docs/firefox-design.md`, "Mini player").

- `miniplayer.py` (new, in CI): ten steps on a local server, with a tone the script makes as a WAV file; the
  test profile sets `media.autoplay.default` to 0 so the page's `<audio autoplay>` starts without a click.
  Passed headless on a Windows preview copy of Firefox 161.0 made from this branch, twice (before and after the
  review fixes). Its screenshots, light and dark space, were looked at.
- Also run headless on that copy: `design.py`, `smoke.py`, `e2e.py`, `archive.py` (the sidebar's bottom).
- The security review found that the first version fetched the picture with the top page's principal (a
  frame's Media Session could send a request with that site's cookies) and read all of it before checking the
  1 MB limit. Both are fixed; `miniplayer.py` checks that the player's request has no cookie (the page itself
  sets one) and that a 1.5 MB picture is not shown. Firefox itself also fetches the picture for the page,
  with the page's cookies, as it always has; the test tells the two apart by the page's Referer.
- On Linux CI the runner has no sound card and the page's sound never started; the `miniplayer.py` job now
  starts a silent PulseAudio sink first.
- Firefox 161's `MediaController.pause()` takes a reason; `"user"` is the one that reaches the page's own
  `pause` handler, which the test checks.
- Not run: a real video going to Picture-in-Picture (the test sets Firefox's `pictureinpicture` mark on the tab
  instead), a Peek over a playing tab, a real music site, sound through speakers, a Mac.

### 2026-12-05: Little Arcla and links from other apps (#81, #82)

Arc's Little Arc and Air Traffic Control (`firefox-design.md`, "Little Arcla and links from other apps"). A link
another app hands to Arcla opens in a small window without the sidebar, or in a space a rule chooses; the rules and
the default are in the sidebar's right-click menu. `Ctrl+Alt+N` opens an empty one for a quick search.

- How it hooks in: `BrowserDOMWindow.openURI` with `OPEN_EXTERNAL` (wrapped once on the class, as for Peek); a
  link that opens a main window (Arcla started with it, or no main window open) is found among that window's first
  tabs after the session is back and moved, without loading again. Firefox 161 has a "mini window" of its own
  (`MiniWindow.sys.mjs`: a tab moved into an always-on-top window): looked at and not used, since it is an
  always-on-top picture-in-picture kind of window with its own toolbar rules, not a window for a link.
- `littlearc.py` (12 steps), on a Firefox 161.0 preview copy on Windows 11: the final version passed twice headless
  and once in a window with `--screen` (the rules menu captured from the screen, cut to Arcla's window); earlier
  versions failed on what the review fixed (a startup link into a space with its own logins, a Little Arcla not
  coming back after a restart). `smoke.py`, `peek.py`, `logins.py`, `blank.py` and `e2e.py` passed on it too. A link
  "from another app" is a second process started on the test's own profile with the address, which hands it over
  (Firefox's remote-open); the browser under test is started with `--new-instance` for that, not `--no-remote`,
  which turns the handing over off. A headless second process does not hand anything over (Firefox turns it off
  there), so the test starts that one process without `MOZ_HEADLESS`; it shows no window.
- Not tried: Arcla as the real default browser on Windows or macOS (the system's own hand-over of a link), and
  a Mac at all. The second process is what both systems run, but the registration as default browser is not.
- Found along the way: a preview copy locks every preference in `firefox-branding.js` (`lockPref`), so a setting
  that the menus change must not have its default there (as `arcla.peek.pinnedLinks`); only the two Sync switches
  for the links' preferences are there.

### 2026-12-04: full screen without the black pulse (#76)

Firefox's fade to black when a page enters or leaves full screen is off: both
`full-screen-api.transition-duration` preferences are `"0 0"` in Arcla's defaults.

- `smoke.py` step 10c checks the two values in `firefox-branding.js` and in the running browser's defaults.
  Passed headless on a Windows preview copy of Firefox 161.0 made from this branch.
- Measured once by hand on that copy, in a visible window, on a blank page (not a video site, and not part
  of a test): the time from asking for full screen to being in it, and the same for leaving, three times each.
  With `"0 0"`: 17 to 26 ms in, 36 to 54 ms out. With Firefox's `"200 200"` set in the same copy: 221 to 235 ms
  in, 253 to 273 ms out.
- Not looked at: the owner's installed copy, a Mac, and a real video site. A flicker left after this on some
  PC would be the graphics driver changing mode, which these preferences do not touch.

### 2026-12-04: a Peek leaves the sidebar alone, no Firefox promos, a setting for Peek (#63, #64, #65)

Seen by the maintainer in Arcla 0.1.2: a link clicked in a pinned tab opened in Peek, and the line with Clear and
the New Tab row jumped up onto the last pinned row, with the rows below following; and Firefox's own callout
"Split view: a better way to multitask" sat next to a tab row.

- **The sidebar (#63).** A Peek is a real tab that is not drawn as a row, and Firefox puts it right after the tab it
  is over: among the pinned rows when that is one. `updateDivider` took it for the first row below the line, the
  row that keeps 51 px above itself for the line and New Tab. It is not drawn, so that room was gone, and the line
  was placed where the Peek's tab would have been. Reproduced on `main` before the fix: with a Peek open, Clear at
  y 254 instead of 305, New Tab at 272 over the last pinned row at 271, the rows below 51 px higher. Since #59
  only `topPlace` left a Peek's tab out. Now `isPeek(tab)` does, wherever rows are counted or placed:
  `updateDivider`, `orderPinned` (it stays beside its tab), `onTabMove` (a row moved next to it kept getting
  unpinned, and the Peek's own tab could be pinned), Clear (its page went to the Archive), Sync (over a tab in a
  folder it was sent as a row of the folder), and three lookups of the first row below the line. The dashed
  outline round the row a Peek is over is the design (`firefox-design.md`, "Peek") and stays. The 14 px by which
  the address box sat lower in the second picture of the report is the picture's crop (the whole window is 14 px
  lower in it, the page too); the test measures the address box and the favorites and they do not move.
- **Firefox's promos (#64).** The callout is not in Firefox's files: Firefox's messaging system (ASRouter) fetches
  it. Its four sources are turned off in Arcla's default preferences, with the other promo switches; the list and
  what each does is in `firefox-design.md` ("Firefox's own promos and onboarding"). A preview copy takes the same
  file. With them off Firefox also no longer asks Windows to pin it to the taskbar on a first start (its
  `PIN_FIREFOX_TASKBAR_WIN_OS_PROMPT`, noted below as left alone).
- **The setting (#65).** The sidebar's right-click menu: Links in pinned tabs and favorites > Open in Peek / Open
  in a new tab (`arcla.peek.pinnedLinks`). Ctrl+click and a middle click already opened a tab at the top of the
  list, never a Peek, since Firefox opens their tab from the click itself; that is now tested.
- Tests: `peek.py` has nine more steps (27): the place of every row, the line, New Tab, the address box and the
  favorites before, during and after a Peek from a pinned row (the middle one and the last), a favorite and
  Shift+click on the first and last row below the line; rows moved beside a Peek; Ctrl+click and middle click in
  a pinned row and Ctrl+click in a favorite; the setting both ways, by the menu's own items, with Shift+click
  still a Peek; Clear with a Peek open, over a pinned row and over a row that is cleared. Each step that covers
  a fix failed without it. `smoke.py` step 10b: the messaging system has no source and no message, the moments
  it shows messages at are set off and nothing is drawn, and Firefox's own test callout handed straight to the
  part that draws it is seen by the same look at the window. `github.py` lists the menu's new item.
- Run on a Firefox 161.0 preview copy, headless (1440 x 900), on Windows 11, all passed: `smoke`, `e2e`, `blank`,
  `edges`, `look`, `github`, `split`, `pill`, `arc`, `touches`, `peek`, `logins`, `archive`, `sync`, `ai`,
  `update`, `design` (53), `appearance`, `test_preview.py`, `test_mar.py`. `peek.py` timed out waiting for its
  first page once in seven runs, before any Peek step, as noted on 2026-12-02, and passed when run again.
  Not run: `test_macsign.py` (needs `rcodesign`; CI runs it), `window.py` (moves the real mouse), `web.py` (needs
  the real web), `update_e2e.py` (needs a signed build).
- Not verified: the callout of the report itself going away on the maintainer's profile (it comes from a list
  Firefox fetches; the test shows the sources are off and that a callout would be seen), the real mouse and
  keyboard, a compiled build, a Mac, how the menu's two items look (a menu is not in the tests' pictures).

### 2026-12-03: new tabs open at the top of the list (#58)

The maintainer asked whether new tabs starting at the bottom is like Arc. It is not: in Arc a new tab is the first
row under New Tab.

- `gBrowser.addTab` was already wrapped for a space's logins (`setUpLogins`); the wrapper now also gives Firefox the
  place (`topPlace`, `addAtTop`): the index of the space's first tab below the divider. The tab is never somewhere
  else first, and nothing is moved afterwards, except a tab that Firefox put into its opener's folder, which is
  taken out again (and a closed folder closed again).
- Left alone, because they are given a place by whoever makes them: a call that names an index or a folder, a
  favorite, a tab left for the session to fill (`skipLoad` without a page behind it: a restart, a closed tab opened
  again, a duplicate, a tab opened again with other logins), a tab that waits unloaded (Sync, Import from Arc, a
  GitHub folder's rows) and a Peek. A folder's stand-in tab and an empty space's blank tab are made at the end.
- A row that appears makes the rows under it slide (`slideIn`, on `slideRows` from the split work) and fades in:
  when a new tab gets its page, and when Firefox first draws a tab that a page opened (its `fadein` mark, a frame
  after it is made). Not during startup, and not with reduced motion.
- A link from a GitHub folder's row used to come out as a pinned row under the folder; it is a row at the top
  below the line now, like any link.
- Tests: `blank.py` has the new steps (New Tab both ways, an address, a link, several at once, the slide, a closed
  tab opened again, a duplicate, a restart keeps the order, closing a link's tab goes back to its page); `peek.py`
  a same-site new-tab link from a tab in a closed folder; `smoke.py` step 2b; `e2e.py` now requires newest first.
  Where a test lays out a list in a named order (`smoke.py`, `split.py`, `design.py`, `appearance.py`) its pages
  are given the last place explicitly, and `pill.py` remembers a tab, not its number.
- Run on a Firefox 161.0 preview copy, headless, on Windows 11: `smoke`, `e2e`, `blank`, `edges`, `look`, `github`,
  `split`, `pill`, `arc`, `touches`, `peek`, `logins`, `archive`, `sync`, `ai`, `update`, and of those CI leaves
  out `design` (53), `drag`, `tour`, `web`: all pass. Not run: `window.py` (moves the real mouse), `update_e2e.py`
  (needs a signed build), `test_macsign.py` (needs `rcodesign`; CI runs it). Not tried: a real mouse or
  keyboard, a Mac, Linux other than CI.
- `appearance.py` stopped at "the Dark space's restored tabs" after its restart in four runs of eight on this
  branch. Unchanged `main` passed four of four, then failed one of three with a copy of the test that prints
  the windows, and the print showed why: Firefox takes a window closed just before a quit for part of the
  quit and opens it again at the next start, and the test then looked at that window, not at the first. Not
  every time, since the test's quit is a forced one and the session on disk is whatever Firefox last wrote
  (the `SessionStore.forceSaveState` the test called does not exist in Firefox 161). The test now does
  something in the first window after closing the second (another tab and back, which tells Firefox the
  window was not closed to quit) and has the session written (`SessionSaver.run()`): it passed in eight runs of eight. This is the
  first of the two failures in issue #24, on Windows; Linux and the contrast failure there are not checked.

### 2026-12-02: updates from Arcla's GitHub releases

Windows builds now use Firefox's own updater, fed from `update-win64.xml` on the latest GitHub release and
accepting only update files signed with Arcla's key; macOS builds show a card that opens the new release's page.
A daily workflow moves Arcla to each new Firefox and opens a pull request; merging it builds a draft release.
How it all works, and the maintainer's one-time setup: [updates.md](updates.md).

- Tested on a Windows build of this branch, made in WSL with throwaway keys, by `update_e2e.py`, headless and once
  with a window: an update signed with either key was installed on Restart, and Arcla came back with its tab
  open. Updates signed with another key, made for Firefox's channel or for an older Firefox were refused (errors
  19, 22 and 23), and nothing on disk changed. `update.py` (the card) passed with a window and headless.
- Found while testing: Marionette's settings turn updates off (`app.update.disabledForTesting`), and Firefox
  keeps the `BuildID` it was compiled with, so after a test update the running copy reports the old one.
- Not verified: the release workflow on GitHub's runners (its first pull request run will show it), a copy
  installed in Program Files, and the Mac card against a real release.

### 2026-12-02: auto-archive and the Archive

Agreed with the maintainer as drawn in `docs/firefox/20-auto-archive.png` (design: "Auto-archive" in
`docs/firefox-design.md`). Tabs below the line that have not been on screen for the space's time (12 hours, 24
hours, 7 days or 30 days) close by themselves and go to the Archive; Clear sends its tabs there too. The Archive
opens from a new button in the bottom row, `[64, 862, 28, 28]`; `design.py` measures it.

- How it was checked: `archive.py`, new, on a Firefox 161.0 preview copy on Windows 11. It moves Arcla's clock on
  (`Arcla.now`) instead of waiting and calls the check directly: 13 hours on, unused tabs go and pinned rows, a
  folder, a split, the tab on screen, a tab marked as playing sound, a page with a `beforeunload` handler,
  `about:license` and another space's tab (24 hours) stay; 26 hours on, that tab goes too. Then the Archive's list
  (by day, newest first), All spaces, search by title and by address, the remove button, another tab coming on
  screen closing the Archive, opening a tab again (at the top of today's tabs, selected, with its back history),
  Clear, the setting in the space menu and in `arcla.spaces`, a change made right before quitting, the Archive and
  the setting after a restart, and a private window (no button, nothing archived). Pages come from a server it
  starts on 127.0.0.1.
- Run on a Firefox 161.0 preview copy of the final code on Windows 11, headless (`MOZ_HEADLESS=1`, 1440 x 900)
  unless said: `archive.py` (14 steps; also once with a window before the review fixes), `smoke.py`, `e2e.py`,
  `blank.py`, `edges.py` (20 boxes), `look.py`, `github.py`, `design.py` (53, with the Archive button), `pill.py` and
  `split.py` passed. `look.py` and `github.py` were changed: they list the space menu's rows and the sidebar menu's
  items, which now include "Archive tabs after" and "Archived Tabs". `pill.py` and `split.py` each hung once in the
  first headless run (a Marionette call that never answered) and passed in the two runs after it; not seen
  again. `appearance.py` stops at "the Dark space's restored tabs", headless and with a window, on this branch
  and on unchanged `main` alike (issue #24). The README's pictures were taken again with `readme_shots.py`, with
  a window.
- Found while building it: the session store reads a page's history a while after it changes, so a tab archived
  soon after loading had none; the entry now reads the tab's own history (`SessionHistory.collectFromParent`).
- Not checked: the real timer and waking from sleep (the test calls the check itself; the 5-minute timer is only
  checked to be running), a real tab playing sound (the test sets Firefox's `soundplaying` mark), a page's "leave
  this page?" prompt answered with Stay (the entry is added only when the tab closes, by code, not by a test), a
  second window at the same time as the first, and how the Archive looks in a dark space.

### 2026-12-02: Import from Arc

Arc's spaces, pinned tabs, folders, split views and favourites are read from Arc's `StorableSidebar.json`. History
and saved passwords come through Firefox's own Chromium importer, and cookies are copied by Arcla itself, because
Firefox does not import them from Chromium browsers. Arc's folder is only read, never changed. The design is
`docs/firefox/20-arc-import.html`.

- New test, `arc.py` (13 steps). It builds a made-up Arc folder: a sidebar file, a `Local State` file with a key
  protected by DPAPI, a `History` file, a `Login Data` file, a `Favicons` file, and a `Cookies` file in write-ahead-log
  mode that is held open during the import. It then imports that folder, checks every space, folder, split, favourite,
  icon, history page, password and cookie, restarts the browser, and imports again. It uses only `localhost`
  addresses. It passed on a Firefox 161.0 preview copy on Windows. An earlier version (12 steps) also passed on Linux
  under Xvfb in WSL.
- Code review and security review: the fixes are in the second commit. The security review found nothing.
- `github.py` step 5 lists the sidebar's right-click menu; it now expects "Import from Arc…" after New Space.
- Run on a Firefox 161.0 preview copy, headless (`MOZ_HEADLESS=1`): `arc.py`, `smoke.py`, `e2e.py`, `blank.py`,
  `edges.py` (20 boxes), `look.py`, `github.py`, `split.py` and `pill.py` passed. `github.py` and `split.py` each failed
  once while a second test run shared the PC, and passed when run again, with a window and headless. With a window,
  `smoke.py` once timed out opening the tab menu, which this change does not touch; it passed headless.
- Known limits:
  - On Windows, Arc's cookies cannot be read while Arc is running if Arc locks the file. Arcla then says to close
    Arc and try again.
  - Cookies under Chromium's app-bound encryption (`v20`) cannot be decrypted outside Arc. They are counted and
    reported, not imported.
  - A space's colour becomes the nearest of Arcla's eight colours.
  - Easels, notes, Boosts and `arc://` pages stay in Arc; the result screen says how many were left.
  - A second import brings only what is new, matched by Arc's own IDs, which are saved in
    `arcla-arc-import.json` in the profile.
- Not verified: a real Arc installation (there is none on this PC), and macOS (the Keychain key and the
  AES-CBC cookie path were checked only by reading the code).

### 2026-12-02: Peek

Arc's Peek (`docs/firefox/20-peek.png`, issue #29): Shift+click on a link, or a link from a favorite, pinned row or
folder row to another site, opens it floating over the page. Firefox's own "link preview" was looked at first: it
is an AI summary card, not the live page, and is left as it is. The Peek is a real tab, kept out of the sidebar and
drawn as a card; behind it is a still picture of the page it opened over (`drawSnapshot`).

- How it hooks in: Shift+click through `window.openLinkIn` (only clicks in a page pass the page's browser along);
  links from pinned tabs through Firefox's own "app tab" mark, now also set on Arcla's pinned and folder rows, and
  `BrowserDOMWindow` (its class, wrapped once: the window's `browserDOMWindow` is only an XPConnect wrapper, and
  putting anything in front of it stopped every new tab a page opens). Esc is asked back from the page
  (`requestReplyFromRemoteContent`), so a page that uses Esc itself keeps it.
- `peek.py` (17 steps) on a Firefox 161.0 preview copy: passed 5 times; once it timed out waiting for its first
  page before any Peek step, and passed when run again. Headless (`MOZ_HEADLESS=1`, 1440 x 900) it gives the same
  result. Not yet run on CI at the time of writing: it was added to the CI list with this change.
- Also run on the preview copy after the review fixes: `test_preview.py`, `smoke.py`, `e2e.py`, `blank.py`,
  `edges.py`, `look.py`, `split.py`, `pill.py`, `design.py` (52), `appearance.py` passed. `github.py` timed out
  waiting for its first page once, in a run of all eleven back to back, and passed when run again.
- Found along the way: `ownerGlobal` no longer exists in Firefox 161 (issue #37, not fixed here).
- Not verified: the real mouse and keyboard, a compiled build, a Mac, a Peek open across a restart (it comes back
  as an ordinary tab, by reading the code), right-to-left.

### 2026-12-02: each space's logins

Design: `docs/firefox/21-space-logins.png`, agreed by the maintainer; `docs/firefox-design.md`, "Logins per space".
Issue #25. Each space's cookies and site storage are a Firefox container; spaces can share one.

What changed: `arcla.js` (section "Logins"; the space menu's Logins row; Move to Space in a tab's menu; the question
before Delete Space; favorites shown by logins; the GitHub folder fetches with its space's logins), `arcla.css`,
`firefox-branding.js` (`privacy.userContext.enabled` locked off: Firefox closes every container tab and deletes the
containers' data when that setting goes from on to off), a new test `firefox/test/logins.py` (also in CI), and two
changed expectations: `smoke.py` 8c answers the new question, and `e2e.py` step 35 checks that a new space (its own
logins) shows none of the first space's favorites, and that they are back in the first space.

Run on Windows 11 on a preview copy of stock Firefox 161.0 (`preview.py`), headless (`MOZ_HEADLESS=1`, 1440 x 900)
unless said otherwise:

- `logins.py`: all 11 steps pass, also with a window. It serves its own pages on 127.0.0.1, one of which sets a cookie
  and one shows it: a new space starts signed out, a cookie set there stays there, Ctrl+T and a link clicked in a page
  keep the space's logins, favorites go with the logins, a space with a pinned row, a folder, a split in that folder
  and a favorite of its own shares another's logins and every tab comes back in place with its title, Move to Space,
  back to Own finds the old logins and favorite, deleting asks (Cancel keeps it), Delete moves the tabs and removes
  the container, a space that shares is deleted without a question, a new window starts with its space's logins, and
  after a restart every tab has its space and logins back.
- `smoke.py`, `blank.py`, `edges.py`, `look.py`, `github.py`, `pill.py`: pass. `e2e.py`: passes with a window; headless,
  one run passed and one failed step 6 (a drag with no dragend: the divider 4 px off), a drag-timing step this
  change does not touch.
- `split.py`: passes with a window; headless it stopped with a Marionette time-out, so it was run with a window.
- After rebasing on the Arc import (#42): `logins.py`, `smoke.py` and `arc.py` pass headless. The import now opens
  each tab with its own space's logins (Firefox's own, where Arc's cookies go), not those of the space on screen;
  `arc.py` does its second import from a space with its own logins and checks this.

Found and fixed while testing: deleting a space left its blank stand-in tab selected in the heir, moved to Firefox's
own logins, instead of closing it. Not looked at: Firefox's own "Open Link in New Container Tab" and container
extensions (Firefox's container setting is locked off, so its menus do not show); what a space's tabs do when two
windows change the same space's logins at the same moment.

### 2026-12-02: spaces, pinned tabs, folders and favorites sync between computers

Design and drawing: `docs/firefox-design.md`, "Sync"; `docs/firefox/22-sync.png`. An Arcla Sync engine
(`arcla-sync.sys.mjs`) on Firefox Sync, one encrypted record per space, folder, pinned tab and favorite.

- Whether a Firefox-based browser may use Mozilla's Sync servers: Mozilla's terms for Sync clients ask that data is
  stored only encrypted, that the client has a privacy policy (now `docs/privacy.md`, linked from the README), does
  not hide what it is and does not imply Mozilla made it. Floorp, Waterfox and LibreWolf (when turned on) use Firefox
  Sync; Zen has its own "Spaces" engine on it, as Arcla now does. Riding on Firefox's "Settings" engine was turned
  down: Arcla and a Firefox on the same account would overwrite each other's settings record.
- `firefox/test/sync.py`, on a preview copy of Firefox 161.0 on Windows 11: two browsers at once on two throwaway
  profiles, no account. The script plays the server: it takes what A's engine would upload and gives it to B's
  through Firefox Sync's own `SyncEngine._reconcile` and Arcla's code that puts it on screen. Checked: a first
  sync onto a computer with its own spaces (same-named space merged, nothing lost), renames on both sides (the
  later one wins, both ways round), unpinning and closing on one side while the other has the page open or not,
  a folder closed and moved, a favorite removed, a pinned tab's new address reaching a tab that never loaded, a
  space deleted, a second window, eight malformed or hostile records (`javascript:`, `file:`, `about:`, odd ids),
  logins per space (a favorite made with a space's own logins, a favorite opened again with them, a pinned tab and a folder
  moved into that space: each gets the other computer's logins for that space, and then nothing more is sent),
  the sidebar menu and the "Choose what to sync" line. Pages come from a server on 127.0.0.1.
- Merged with logins per space (#41): Sync now gives each favorite the space whose logins it has, makes new tabs
  with their space's logins (not those of the space on screen, which is what #41's default for a new tab would
  have given them), and opens a tab again with other logins when a change from elsewhere puts it in a space that
  has them. After the merge and its code review's fixes (a space from elsewhere gets Firefox's own logins; a favorite waiting
  with a space's own logins stays waiting), headless on the preview copy, all passed: `sync.py`, `logins.py`, `peek.py`, `touches.py`,
  `arc.py`, `github.py`, `smoke.py`, `e2e.py`, `split.py`, `blank.py`, `edges.py`, `look.py`, `pill.py`.
- Known: a record that comes in ahead of others moves them one place down; the ones moved are sent on the next
  sync, not the same one (`sync.py` step 7 checks that the two computers then have nothing more to send).
- Not tested: a real Mozilla account (sign-in, upload, download, encryption are Firefox's own code; never signed
  in, by the rules of this work); two real computers; a restart with two windows coming back in another order
  (the owner window is marked in its session for this, but only the mark itself is checked); a compiled build
  (the module is in `jar.mn` as `chrome://browser/content/arcla/arcla-sync.sys.mjs`, not built).
- Found along the way: a tab created asleep answers `currentURI` from a copy made the first time it was asked, so
  its new address is not seen after `SessionStore.setTabState` until that copy is cleared (`syncSetAddress`).

### 2026-11-29: a drag's "Pin" slot left on screen, under the divider line

The maintainer, using a real mouse on Firefox 161, saw a dashed "Pin" slot sitting just under the divider line
with no drag going on and nothing pinned. The New Tab row was missing: the slot was drawn over it.

- Reproduced with synthesized drags (`drag.py`'s session, Firefox's drag service). Each of these ways out left
  `_dragTabs`, `_midFrozen`, the gap mark, Firefox's `currentIndex` notes and both drop zones (the Pin slot and
  the favorites zone) on screen for good: the session ending with no `dragend`, which is how Firefox's own
  tab-strip "stale drag" check ends a drag it finds stale (`endDragSession(false)`, in
  `tabbrowser/drag-and-drop.js` of 160.0.1 and 161); the drag ending right after `dragstart` before any
  `dragover`; a `dragstart` that never became a drag; the dragged tab closed mid-drag (`dragend` goes to a node
  that is no longer in the window, so the window's listener never hears it; a tab dropped into another window is
  the same). Escape and an ordinary drop were cleaned up as before.
- Why under the line: with the first unpinned row lifted, Firefox takes it out of the layout and keeps its place
  open by drawing the rows after it a row lower (`top: 34px`). Arcla put the divider above the next row as drawn,
  so as the drag started the divider and New Tab moved down a row (115 to 149 at the maintainer's size, New Tab
  under the lifted row) and the Pin slot was placed there (143). A drag stuck like that keeps the slot at 143
  while the divider goes back to 115: the slot sits under the line, over New Tab, as in the maintainer's
  screenshot.
- `arcla.js`: the drop zones are shown only if Firefox's drag service has a drag on for this window when the
  0 ms timer after `dragstart` runs. While a tab drag is noted, a capture listener on `mousemove`, `mousedown`
  and `mouseup` and a half-second timer end it as soon as there is no drag session (a real drag runs the system's
  drag loop, so no mouse event reaches the window during one). `endTabDrag` clears everything whether or not a
  drag was noted, and stops the watch and the timer, so running it twice is harmless. While the first row is
  lifted, the divider stays above the open place it left (`openPlaceTop`), except over the favorites, where the
  list closes up as before. The Pin slot is placed again whenever the divider moves.
- Checked on the 161 copy at 1457 x 900 with a 348 sidebar: every way out above leaves nothing (read back: no
  zone shown, no drag noted, no marks, no `currentIndex`, divider 115, New Tab 133 right under it). Screenshots
  looked at: the first row lifted (the slot on the divider line, New Tab under it, the lifted row in its own
  place), and after each way out (divider, Clear, New Tab, rows as before).
- `e2e.py` steps 5 to 7 (lift the first row, a drag that ends with no `dragend`, a `dragstart` with no drag):
  they fail on the code before this change (divider 115 to 149; slot, zones and marks left) and pass after.
- On the 161 copy `e2e.py` (all 37 steps), `smoke.py`, `design.py` (52), `edges.py` (20 boxes), `blank.py`,
  `appearance.py`, `look.py` and `test_preview.py` pass. On 160.0.1 steps 5 to 7 pass too; `e2e.py` then stops at
  the missing sidebar button, as before.
- Seen along the way, not looked into: carrying the first unpinned row up among pinned rows with synthesized
  drags, the last pinned row did not move aside (the lifted row was drawn over it).
- Not verified: a real mouse. The maintainer's exact way out is not known; the synthesized ones above are the
  ones that leave this picture.
### 2026-11-29: a new folder starts empty; the GitHub folder

The maintainer asked whether moving the tab on screen into every new folder was on purpose; Arc makes an empty
folder, and so does Arcla now. The GitHub folder drawn in `docs/firefox/17-github-folder.png` was agreed and is
built (design: "Folders" and "A GitHub folder" in [`firefox-design.md`](firefox-design.md)).

- **Checked first: window code can ask github.com with the browser's own login.** Against a local server that set
  three cookies from a page in a tab (SameSite Lax and HttpOnly, Strict and HttpOnly, none), on 161.0 and
  160.0.1: `fetch(url, { credentials: "include" })` from the browser window sent all three; plain `fetch` sent
  none; Zen's way (a channel loaded as the site itself, `TYPE_SAVEAS_DOWNLOAD`, `SEC_COOKIES_INCLUDE`) sent all
  three and `Sec-Fetch-Site: same-origin`, as a page of the site would. Total Cookie Protection (cookie behaviour
  5) stores a site's own cookies unpartitioned, which is what both read. Arcla uses Zen's way.
- Empty folder: a hidden blank "holder" tab keeps a tab group alive (Firefox removes an empty one a moment after
  its last tab leaves, so the holder is added while that tab is still on its way). Folders now stay when emptied,
  also those made with Move to New Folder (`smoke.py` asserted the opposite and was changed). The name is typed in
  place.
- GitHub folder: `arcla.js` section "GitHub folders"; the site is the preference `arcla.github.base`.
- Tests: new `firefox/test/github.py`, 20 stages against a fake GitHub it serves (JSON and HTML forms, 404 while
  not signed in, a redirect to the sign-in page, 500, merged search), screenshots looked at for every state in
  the drawing plus the empty folder. A code review of the change (9 findings) and a security review (none) were
  run; all 9 findings were fixed (folder moved to another window, expired session read as an empty list, Delete
  folder skipping the pages' unsaved-changes prompt, retry back-off, title kept on wrong pages, private windows
  using the normal login, a JSON/HTML switch marking every row changed, the sidebar menu replacing Firefox's
  empty-strip menu now documented, this log). The check of the pull request icon colours found GitHub's light
  green and purple under 3:1 on three space colours; Arcla uses GitHub's next shade.
- Pull request rows show their state in GitHub's icon shapes and colours (open, draft, merged, closed), asked for
  by the maintainer on the same day.
- Final run, on preview copies built from this branch, window 1457 wide and sidebar 348 for e2e.py: on 161.0
  github.py (20 stages), smoke.py, design.py (52), edges.py, blank.py, appearance.py, look.py, e2e.py and
  test_preview.py all passed. On 160.0.1 all passed except the known missing sidebar button (design.py 1 of 52,
  e2e.py stops at that step with no problem before it). e2e.py first caught a real slip: making every folder's
  name row position: relative (for the name box) kept a dragged folder's name from following the pointer; it is
  now only so while a name is typed.
- Not verified: anything against the real github.com (no session signs in anywhere): the JSON field names for a
  draft or a time of change, and whether github.com still answers the older HTML list, are taken from Zen's code
  and not seen; the merged-or-closed search for a row on screen; a folder moved to another window (code only);
  the real mouse.
- Found along the way, not from this change: a restored tab that has not loaded yet shows Firefox's globe, not its
  letter tile (the letter rule leaves out `[pending]` tabs).

### 2026-12-02: pictures of Firefox's themes in the README

`readme_shots.py` takes them, unedited, in a throwaway profile: invented `.example` sites on this PC, over real
https with a certificate only that profile trusts. They are of a Firefox 161.0 preview copy, not a compiled build.
Taking them showed two bugs, fixed here:

- The label Firefox puts on the page of a split that is not in use was white in a dark space. It has the space's
  colours now; `split.py` checks its lightness and contrast in a dark and a light space.
- A white line round the page's corners, seen on dark pages: the colour under the page showed through. That colour
  now starts 1 px in from the page's edges; what is left is a slight softening of the corner's pixels. (Without it
  at all, a page that was still loading showed the window's colour. Seen in pictures of a new tab, a page with no
  colours and one still loading, in a light and a dark space.) `split.py` checks where the colour is.
- Run on a Firefox 161.0 preview copy: `split.py`, `look.py`, `appearance.py`, `design.py` (52), `edges.py` (20
  boxes), `smoke.py`, `blank.py`, `pill.py`, `github.py`, `e2e.py` and `test_preview.py` (12) passed, one run each.
  After that the colour under the page was made to fill the whole area in a page's fullscreen, without the 1 px;
  that was checked by the styles alone, not by looking at a page in fullscreen.
- Not verified: a compiled build, a Mac, high contrast, other display scales (the pictures are at 150%).

### 2026-12-03: a split is made of the rows themselves; drop on the page; drag a tab out of a split

The maintainer saw, with a real mouse, everything disappear and come back while making a split by dragging, and a
border on the row that made it less smooth (#33), and asked to "drag away to split" (#52). Frames of a simulated
drag were recorded (a picture of the window and the place of every row, each frame), on the code before this change:

- When the split became ready, both rows were hidden at once and a picture of the split, with a 1.5 px outline in
  the accent colour, faded in from nothing in their place: for the first frames neither the rows nor the picture
  was there.
- On the drop the picture went away at once, and the split was made a moment later (in a timer): in between, the
  two rows were drawn apart again. The page area changed from one page to two in one frame.

Now the two rows themselves become the split (no picture, no outline, a soft fill), the drop makes the split in the
same frame, rows slide and the page area fades from a picture of what it showed. New: a drop on the left or right
half of the page makes a split with the page that was on screen, and a drag that starts on one of a split's tabs
takes that tab out. All of it is in [the design notes](firefox-design.md).

**This changes two things a hand will notice.** A split is moved whole by its edge or by the gap between its tabs
only: by a tab, that tab comes out. And a tab let go over the page makes a split instead of a new window (a window
takes a drop outside the window).

`split.py` watches every frame of the three drags (about 130 to 150 frames and 65 to 75 pictures of the window
each): every row is drawn in every frame, there is a page in every frame, the page area never shows anything but
the two pages or one fading into the other, a row never moves more than 26 px in a frame (Firefox's own rows move
up to 18 in their first), and the dragged tab never more than 16 on its way out of a split. It also checks the
drop's first frame (the split is there), a drag out by the left tab, a drag that is given up (the split is back),
a copy with Ctrl (the split stays), a tab let go outside the window (no split comes back), the left half of the
page, a page that is half of a split already (no area), and reduced motion (no animation runs).

Run headless (1440x900) on a Firefox 161.0 preview copy of this code, on Windows 11: `split.py` (9 min 19 s; the
tab let go outside the window became a window), `e2e.py` and `smoke.py` passed on the final code. `blank.py`,
`edges.py` (20 boxes), `look.py`, `github.py`, `pill.py`, `peek.py`, `archive.py` and `touches.py` passed one edit
earlier (before a copy drag was made to leave a split alone). In a first run `split.py` had one failure, in its own
new check (it took the first 60 ms of a drag out as "still in the row"; it goes by the state now).

- Found on the way and fixed: the dragged tab jumped back 13 to 16 px for two frames when it left the row it was
  docked in and crossed into the next one (one of its two offsets was still easing); a picture for the fade was of
  the tab before when the split had not been on screen.
- Not verified: how it feels with a real mouse (the maintainer tries it before this is merged); a Mac; a
  right-to-left language (the halves are mirrored in code, not looked at). The area over the page was looked at in
  a dark space, in one picture.

**Found by the maintainer's try, and fixed here (#54).** In a space with nothing pinned, a row carried up to the
first place had the divider, New Tab and the Pin slot drawn under and over it. Reproduced with three tabs: as the
first row moved down 34 px to make way, the divider went from y=115 to 149 and New Tab from 133 to 167, which is
where the dragged row was (167 to 199). The code that places them followed the first row; it is the same on `main`,
so this was not new with the split work. Now, with nothing above the line, they stay where they are and the row is
the first one under New Tab. Over the Pin slot the result of a drop is shown instead: the row above the line, the
line and New Tab a row lower, eased; before, they jumped there at the drop. `e2e.py` has a step for the first
(nothing moves, nothing is drawn over the dragged row, the drop makes it the first row and does not pin it) and a
check in its Pin slot step for the second.

**CI's first run of `split.py` on this branch failed** in two checks of the "as a hand drags" step, which had not
run in CI before (it came with the unmerged `split-feel` commit): a row was lit during a 3 s drag past the rows, and
the dragged row was 5.7 px off the pointer for a frame in a 0.3 s one (the limit is 5). Both go by frame timing.
A row was lit when no move had come for 100 ms, so a move that came late (a slow frame) lit it: now a pointer that
was still travelling when last heard of gets until its next move, or 80 ms more with none. Here both passed before
and after.

The jump was not one. That drag ends 8 px past the last row's place, and the dragged row stays in the list: it stops
at the last place while the pointer goes on. Frames of it here (pointer, then the row's middle): 280.9 and 280,
then 293.5 and 285, then 293.2 and 285. At 0.3 s the pointer does 6 px a frame, so whether one frame holds more
than 5 px of those 8 is chance: 2.4 to 3.9 px here, 5.7 to 6.6 on CI. The check now counts a jump only down to the
last place, where the row can follow, and checks that the row never goes below it.
A first try, counting a long frame for less, did not help (6.6 px on CI's next run) and was taken out again.

The third picture in #54 (two tabs side by side in one row, both cut short) is the split that a tab makes with the
row it is held over for half a second, as it looks before the drop. It was left as it is.

### 2026-12-01: making a split by dragging is easy to hit, and never jumps

With a real mouse the maintainer found the drag nearly impossible to hit, with a little jump before it worked and a
small tab that stuck in place. The tests had only looked once everything had settled. Simulated drags with a move in
every frame, by a hand that shakes, showed why, on the code as merged (one or two runs of each):

- Shaking by 3 px, the split never became ready (any move over 4 px started the wait again). By 5 px or more the row
  was never lit either. 10 px off the middle of the 34 px row nothing happened: only its middle 16 px counted.
- The dragged tab jumped 18 to 30 px in one frame as it got small, then stayed where it was instead of following
  the pointer. In one run it was 129 px from the pointer, then jumped 106. Firefox's 200 ms animation for the rows
  that move aside was on the dragged tab as well; that this caused the 129 px was not proved, only that it is off
  now and has not happened since.

`split.py` now drags like that (the slow shake of a hand, about 9 times a second, and some at random): 30 holds, up to
7 px of shaking and up to 12 px off the middle. All 30 were ready, 0.38 to 0.5 s after the pointer
got there. Reordering up and down in 0.3 to 3 s made no split. Run on a Firefox 161.0 preview copy of this code:
`split.py` twice, then `e2e.py`, `github.py`, `smoke.py`, `design.py` (52), `edges.py` (20 boxes), `blank.py`,
`appearance.py`, `look.py`, `pill.py` and `test_preview.py` (12) once each, all passed.

- Not verified: how it feels with a real mouse. The shake is a guess at a hand's, not measured from one.

### 2026-12-01: dropping a tab on another one makes a split view

Steps 1 and 2 of `docs/firefox/19-split-view.png`. Firefox moves a row aside as soon as a dragged one covers
enough of it, so the pointer never stays over a row. Arcla now tells Firefox that the dragged row is beside the
one under the pointer until the pointer is past its middle part. **That changes how reordering feels, which only a
real mouse can judge**: if it makes splits by accident, change the times, or take this change out on its own.

- `e2e.py` caught a first version that left no room for a tab dragged into a folder. Its drags stop at every
  step, which would now make splits, so it sets the hold time very long; `split.py` uses the real times.
- The independent review found three bugs in this part, all fixed: the place shown and the place dropped could
  differ, a copy (Ctrl or Option) became a split, and rows scrolled out of view were places to drop on. With the
  code from before the fixes, 28 drags in `split.py` showed 6 drops in the wrong place, and 18 after which a row or
  the line jumped; with them, none. Found by those drags: the line also jumped when a pinned tab was dropped on
  the first row below it. The fixes themselves were not reviewed independently.
- Run on a Firefox 161.0 preview copy of this code: `split.py` (33 steps), `smoke.py`, `design.py` (52),
  `edges.py` (20 boxes), `blank.py`, `appearance.py`, `look.py`, `github.py`, `pill.py` and `e2e.py` passed, one run
  each, and `test_preview.py` (12).
- Not verified: a real mouse, a Mac, a compiled build, right-to-left and display scaling.

### 2026-12-01: a split view keeps its place in the sidebar

The maintainer saw a split view (Firefox's own) drawn above the line, as if pinned, with New Tab over the folder
above it. `split.py` reproduced it: the split is one element that holds both tabs, and Arcla's rules for pinned
rows, the line, New Tab's room and dragging only knew tabs and folders. Now the whole row follows them, both tabs
are pinned or neither is, and the two pages are drawn apart, the one in use outlined. Agreed first as a drawing,
`docs/firefox/19-split-view.png`; its steps 1 and 2 (making one by dragging) are a change of their own.

- An independent read of the whole change (this part and the drag) found eight bugs and no security problem. Four
  were in this part and are fixed here: a split dragged by its edge or by the gap between its tabs skipped
  Arcla's rules, Firefox's folder entries were in its menu beside Arcla's, a blank half could stay open with no
  row after separating, and Add Split View on a GitHub folder's sign-in row could leave a hidden pinned tab. A
  fifth, the pinned state of a split lost in some restores, was found by reading and not reproduced; it is
  guarded against, and the guard is tested. `split.py` has steps for all of them.
- Run on a Firefox 161.0 preview copy of this code: `split.py` (22 steps), `smoke.py`, `design.py` (52),
  `edges.py` (20 boxes), `blank.py`, `appearance.py`, `look.py`, `github.py`, `pill.py` and `e2e.py` passed, one run
  each, and `test_preview.py` (12).
- Not verified: a real mouse, a Mac, a compiled build, right-to-left, high contrast, a split moved to another
  window and then restored, and reopening a closed split.

### 2026-12-01: code review and security review before the merge into `main`

**No compiled build has these fixes yet: the Arcla 0.1.0 release has every bug below.** It also has no Google Safe
Browsing, so it does not give Firefox's warnings about phishing and malware sites.

- **`/code-review high main`**: `arcla.js`, `arcla.css`, the patches, build scripts and preview tool were read in full,
  the test scripts in part. It reported its ten most serious findings; all ten are changed as it recommended:
  - GitHub folders: one in a private window was saved to the profile; an answer that could not be read (another site
    after a redirect, an unknown page, unknown fields) was taken as an empty list and closed the rows; an option
    changed during a refresh was not used; leaving a row skipped the wait after a failure; a pull request moved to
    another folder came back as a second one; the sign-in page could open without a click.
  - Pin and Move to New Folder acted on only one of several selected tabs. A tab dropped on a page that takes drops
    could be moved in the list. On macOS the sidebar button of a hidden sidebar was under the window buttons.
  - Less serious, seen and not changed: Duplicate Tab on a pull request's row may copy its mark (not tried); a folder
    lists only the first page of results, so one pushed off it is taken as closed; the space menu keeps editing an
    old copy of its space if another window changes the spaces while it is open.
- **The address pill**, found while doing that review: a `blob:` or file page could choose what the pill said, and a
  long site name lost its end, which is the part that says whose it is.
- **`/security-review`**: a separate reviewer read the code; its three findings were then checked against the Firefox
  161 source and in the browser.
  - A page that opened `about:blank#x` or `about:blank?x` chose the pill's text. Fixed; a plain `about:blank` filled in
    by its opener is no longer taken for a new tab.
  - An https page with an accepted certificate, or with content loaded without https, looked secure, as did Firefox's
    certificate error page. They say `Not secure · name`.
  - A sign-in prompt of another site: mostly not so, since `currentURI` is already the asking site's address. But
    when the tab already had the name Firefox gives it, the pill kept the old site. It now also follows `SetURI`. A
    GitHub row keeps Firefox's name without a change.
- **New test `pill.py`**: real pages, https servers and sign-in prompts on this PC. Before the fixes it reported a
  problem for each of those cases, and none for the ordinary sign-in prompt. A first version of the `about:blank` fix
  made restored empty tabs rows after a restart; `blank.py` caught it.
- **Run on the final code**, on a Firefox 161.0 preview copy on Windows 11, one run each: `smoke.py`, `design.py` (52),
  `edges.py` (20 boxes), `blank.py`, `appearance.py`, `look.py`, `github.py`, `e2e.py` and `pill.py` all passed, and so
  did `test_preview.py` (12). The Electron prototype's `npm test` passed. No test failed only some of the time in
  this round; the earlier failures of that kind (see the next note) are still not explained.
- Not verified: anything on a Mac, the sidebar button included; a compiled build with these fixes; a real mouse;
  Firefox's HTTPS-only error page, weak encryption and scripts loaded without https in the pill; and GitHub's real
  empty-list page. A folder takes an HTML page as an empty list only if it has GitHub's "blankslate", which has only
  been seen on the fake GitHub. If the real page has none, the folder says it could not refresh and keeps its rows.

### 2026-12-01: Firefox 161.0, and the first Windows and macOS builds on this PC

The pin moved from 160.0.1 to 161.0, Mozilla's current release (its security fixes; the updater is off in Arcla).
The source's checksum matches Mozilla's `SHA256SUMS`; all three patches apply. Cross-compiled in WSL Ubuntu
(8 cores, 20 GB): Windows in 46 minutes, macOS (Apple Silicon) in 40. Published as the pre-release
[Arcla 0.1.0](https://github.com/roee-hersh/arcla/releases/tag/arcla-0.1.0) in the private repository (tag
`arcla-0.1.0` on 4a4c9a1; all four uploaded files match the local ones). Not signed. The app still reports 161.0:
Arcla's own version is not in the build yet.

- **Windows**, the app from the `.zip` on Windows 11: `smoke.py`, `design.py` (52), `edges.py` (20 boxes), `blank.py`,
  `appearance.py`, `look.py`, `github.py` and `e2e.py` all passed, one run each. They also passed on a 161.0 preview
  copy of the same code.
- **160.0.1, not released.** On that compiled build `design.py` and `e2e.py` failed because the sidebar button is not on
  screen. Stock 160.0.1 with `--inject` fails the same way and 161.0 does not; the reason was not looked into.
  `smoke.py` (command bar off screen with the sidebar hidden) failed in its one run; it passed on stock 160.0.1.
  `appearance.py`, `look.py` and `github.py` failed once and passed when run again. Those causes are not known.
- `github.py` also failed in two runs on 2026-11-29 and 30 (no rows just after signing in, a changed row's dot
  missing twice, a dot different after a restart) and passed on the next. The pointer resting on a row hides its
  dot, which could explain the dots; not confirmed. The test now names the row under the pointer.
- **macOS**: the `.dmg` was made. In the app that went into it, the main program and `XUL` are arm64, it is named
  Arcla 161.0, and its `arcla.js` and `arcla.css` are the same as the source. It has never been run on a Mac.
- Not verified: the Windows installer, a first start on a normal profile, a real mouse, the GitHub folder with a real
  account in the compiled app, and Linux on 161.0. There is no way yet to send out security updates.

### 2026-11-30: the GitHub folder asks again when you leave a pull request

On the real github.com the folder now lists the user's pull requests (Created by me was the cause). Closing one on
its page did not update the folder: the page does not move, and the next refresh was up to 30 minutes away. Leaving
a pull request's row now refreshes its folder (at most once every 10 seconds), so a merged or closed one goes.
The folder also keeps the shape of GitHub's last answer (status, type, keys, count; no content) in its state.
`github.py` passed with a new step for this, on stock Firefox 160.0.1 with `--inject`.
- Not verified: on the real github.com.

### 2026-11-29: the GitHub folder shows your own pull requests

On the real github.com the folder came up empty: the refresh worked (signed in, no error) but its default search
left out pull requests you opened. Created by me is now on by default, as Arc shows them. A folder made before
this keeps its own options (tick Created by me in its menu). `github.py` passed on stock Firefox 160.0.1 with `--inject` (not 161).
- Not verified: what the folder lists on the real github.com after this.

### 2026-11-29: empty folders, the GitHub folder and the drag clean-up merged

Two more branches merged: new folders start empty (a hidden placeholder tab keeps them), the GitHub folder (as in
`docs/firefox/17-github-folder.png`, with status-coloured pull request icons), and the drag state cleaned up on every
way out with the Pin slot on the divider. On the combined code on Firefox 161: `smoke.py`, `design.py`, `edges.py`,
`blank.py`, `look.py`, `github.py`, `e2e.py`, `test_preview.py` passed. `appearance.py` failed at its restart step,
every time: it looked for the Dark space's restored tabs as soon as the first one was back, and Firefox restores tabs
one by one; the new start-up work made that window longer. Listing every tab after the restart showed none lost. The
test now waits for the whole window to be restored, and passed twice. Screenshots looked at: the GitHub folder
empty, signed out, signed in, with changed PRs, draft and open PRs, and its menu.
- Not verified: the GitHub folder against the real github.com (only a local fake server; it needs a GitHub sign-in in
  the browser), and anything with a real mouse.

### 2026-11-28: six branches merged

Six sessions worked in their own worktrees and were merged here by the lead session: a Mac path for the preview and
no self-updating, a blank tab never being a row, drops into and next to folders, rows and tiles making room during
a drag with no page picture, a space's Appearance deciding light or dark for the whole window, and the space menu's
Colour | Theme switch. Conflicts were in the two docs, in `test/e2e.py` (`drag()` now takes `during=` and `landed=`)
and in `arcla.js` (`isDark()` is the one answer: a theme space by its theme, else Appearance, else Firefox).

- First run on the combined code: folder drops and `appearance.py` failed; both were fixed by their sessions on top
  of the merge (the dark-mode failures were Firefox 161 differing from 160).
- Final run, on the preview copy that had updated itself to Firefox 161: `smoke.py`, `design.py` (52), `edges.py`
  (20 boxes), `blank.py`, `appearance.py`, `look.py`, `e2e.py`, `test_preview.py` all passed; `tour.py` on a copy of
  the maintainer's profile flagged nothing. Screenshots looked at: dark and light spaces with Firefox set the other
  way (address box, space menu, search box), the Theme list and two theme spaces, three mid-drag frames.
- Not run on the combined code: Firefox 160.0.1 (the pinned version), where sessions report `e2e.py` and `design.py`
  stopping at a missing sidebar button, with or without these changes. Not looked into yet.
- Not verified: the Mac path (never run on a Mac); anything with a real mouse, including the reported failure to
  drop the first unpinned row onto a full row of favorites, which no session could reproduce with synthesized drags.
- No code review or security review of the merged changes.


### 2026-11-28: a new tab is never a "New Tab" row, not for one frame

The maintainer saw a selected "New Tab" row with Arcla's icon appear at the bottom of the list for about 200 ms
each time a new tab was opened, and on their profile after a restart a "New Tab" row that stayed.

- Measured first, on a fresh profile and on a copy of the try profile, opening by a synthesized click on the New
  Tab row and by `cmd_newNavigatorTab`: a `MutationObserver` plus a `requestAnimationFrame` loop logged the new
  tab's row height every frame for the first second. The blank tab's row was 34 px high from its first frame to
  about 300 ms (45 to 127 logged moments per open), and Marionette screenshots at 49 ms show it.
- Cause: the tab was only classified on a 0 ms timer after `TabOpen`, and then its `about:newtab` load (which
  counts as loading but never sets `busy`) counted as "a page on the way" until the 300 ms re-check. After a
  restart, a blank tab waiting to be restored is `pending`, and every pending tab counted as a page, so it stayed
  a row until selected.
- `arcla.js`: `TabOpen` hides a tab with a blank address and no opener at once (Firefox inserts the row and fires
  `TabOpen` in the same task, before it starts the load), and settles it at the end of that task, before any
  paint: a tab opened on an address has it as `userTypedValue` by then and is shown again. A tab opened blank
  stays hidden until it is `busy` or has a page; its own blank load no longer counts. A tab a page opens is a
  row from its first frame (before, it vanished for one frame before its load showed as busy). A pending tab is
  blank when its saved state's page is blank (`SessionStore.getTabState`); such a tab, restored or reopened, is
  treated as opened blank: hidden, and it closes when left. A tab being restored (Ctrl+Shift+T, Duplicate Tab,
  the selected tab at startup) is judged by its saved state too, so it is a row from its first frame. That check reads the saved state and leaves restored
  tabs lazy; the old check read `webProgress` on them, which made Firefox create every restored tab's browser at
  startup.
- `test/blank.py` (new): New Tab both ways, logged per frame; a page loaded into a new tab; tabs opened on an
  address, by a page, reopened and duplicated, each a row in every frame; then blank tabs left in the session
  (one opened in the background by something other than the New Tab row), a normal quit and a restart. On the old
  `arcla.js` it fails six ways (rows for about 290 ms both ways, the page-opened tab's missing frame, the "New Tab"
  row after the restart that does not close); on the new one it passes.
- After, the same per-frame log on both profiles, both ways, four opens each: the blank tab's row is 0 px in every
  frame (about 200 frames per open). Screenshots looked at, 1457 wide with a 348 sidebar: at 46 and 51 ms after
  opening the list ends at New Tab (before: a selected "New Tab" row under it, and "Clear" by the divider); a page
  typed into the new tab is a normal selected row; after the restart no "New Tab" row (before: one at the bottom).
- Run on the preview copy: `blank.py`, `smoke.py`, `edges.py` and `tour.py` passed. `design.py` (sidebar button
  not on screen) and `e2e.py` (stops at step 19, no `#sidebar-button`) fail the same way on the unchanged code: on a
  fresh profile the sidebar button is not in the toolbar.
- Not changed, seen in passing: after a restart whose selected tab was a blank one, the page is plain white with no
  search box over it until you open one.
### 2026-11-28: dragging into folders again, on the combined branch

After all six branches were merged, `e2e.py` failed in the folder steps. Two causes:

- Since "tabs make room while dragging", a row carried above the first row is held at the first row's place, so
  the first row makes way (moves down a row). A folder made with Move to New Folder is the first row: as the
  dragged row reached its name, the name moved down out from under the pointer, nothing was lit, and the tab was
  pinned above the folder. Over a closed folder the dragged row was also drawn a row too low. Fixed in `arcla.js`:
  while the pointer is over a folder's name, `holdOverFolder` gives Firefox's drag code the place the row is drawn
  (right under the name), so Firefox makes way inside the folder and the name stays; and `folderDropAt` takes the
  name row where it is laid out, not where it was moved to, so it cannot move away from the pointer.
- The merged test: Bravo became a favorite in drag-room's "drop a tab among the favorites" step, so the folder
  step was dragging a favorite tile. The folder steps now use two pages opened just before them (Lima, Mike) and
  Echo. drag-room's "lift the folder" step runs before them, while the folder still holds one row as it was
  written for (Firefox closes a folder while it is lifted, and with two rows the divider moved up two). The
  closed-folder step passes `landed=False`: the folder opens on the drop, so its rows appear and everything under
  it moves down. The "pin above the folder" step aims above where the folder is laid out: when the pointer
  leaves the name upwards the folder makes way, and a person keeps aiming at the same spot.
- Run on the combined code, on copies loading this worktree: `e2e.py` passes from start to end on Firefox 161.0;
  on 160.0.1 every step through 29 passes and it stops at step 30 on the known missing sidebar button. `smoke.py`
  passed on 161. The folder repro (11 cases) and the 12 "pin next to the only folder" drags were run again on 161
  and end where shown, pinned state kept after a restart. Looked at the mid-drag screenshots of the four folder
  steps (onto the name, under the last row, onto the closed folder, above the folder).

### 2026-11-28: pinning a tab next to a folder that is the only pinned item

Reported with a screenshot: four favorites, a folder as the only thing above the divider, the first tab below
the divider dragged up above the folder; it showed there, and on release went back down among the tabs.

- Reproduced with synthesized drags at 1457 x 900 with a 348 sidebar, for a closed folder, an open one with one
  row and one that looks empty (it holds only a blank tab), dropping above the folder's name row and between the
  folder and the divider, grabbing by the title and by the icon (12 drags). Before: 11 of 12 ended unpinned below
  the divider, or inside the closed folder; only "above an empty-looking folder" worked.
- Why: nothing set the tab pinned. Firefox moved it next to the folder, but `onTabMove` decides by the pinned tabs
  next to it and does not count a folder, `dropAboveFirstRow` skipped the tab once Firefox had already made it the
  first item, and `orderPinned` then sorted the unpinned tab back under the divider. The Pin slot was not
  involved: it is not shown once a folder exists. Over a closed folder, Firefox also puts the tab into the folder
  when it has been dragged over the folder's name for a moment, even if it is let go elsewhere.
- After a restart a row pinned above a folder came back below it: `orderPinned` ran while the window was being
  restored, before `adoptTab` had put each tab's saved pinned state on it.
- Changed in `arcla.js`: a tab let go in the sidebar is pinned when it is let go above the divider and unpinned
  below it (`pinByDivider`, measured as it is let go); a tab Firefox put into a closed folder it was not let go over
  comes back out, on the side of the folder it was let go (`leaveClosedFolders`); `orderPinned` also reads the
  pinned state saved in the session. A folder now takes a dragged tab over its name row and its rows only: under
  its last row the tab is pinned after it (there was no place left to do that before).
- Looked at, mid-drag and after: all 12 drags end pinned at the place shown (above or below the folder), still
  so after `applySpace` and after a restart on the same profile. Also fixed by the same change: a tab let go on the
  lower half of the last pinned row, above the divider, used to end unpinned.
- `e2e.py` step 20: unpin the only pinned row so the folder is the only pinned item, then drag that tab to just
  above the folder's name; it must end pinned and drawn above the folder.
- Still seen: Firefox's own gap can open under the folder's name while the tab is held above it, which suggests the
  wrong place for a moment (the drop goes where the dragged row is drawn). Rows parting is being reworked separately.

### 2026-11-28: dragging a tab into a folder

The maintainer could not drag tabs into a folder just made with Move to New Folder: nothing showed the tab going
in. Reproduced with synthesized drags (`drag.py`) on the preview copy at 1457 x 900 with a 348 sidebar, on new tabs
and on a copy of the try profile's session (tabs, places and icons only, in a temporary folder).

- What happened before: dropped on the folder's name row, open or closed, the tab came out pinned above the folder
  (new folder with one tab, folder with three, the same for a pinned row). Dropped among its rows or just under the
  last one it did go in, by title or by icon. While dragging, the dragged row was drawn over the folder's name or
  over the folder's rows, with nothing lit and no indent, so nothing said "into the folder".
- Why: Move to New Folder puts the folder first in the list, and Arcla's `dropAboveFirstRow` takes any drop above
  the middle of the first item as "make it the first pinned row": Firefox had put the tab in the folder, and Arcla
  took it out again. Over a closed folder Firefox's drag code decides by the dragged row's edge, not the pointer,
  and did not take the folder as the target at all. The locked `createGroup` pref, the Pin slot (not shown once a
  folder exists) and `orderPinned` were not involved.
- Changed in `arcla.js`: Arcla decides by the pointer whether a dragged tab is over a folder (`folderDropAt`: the
  name row or its rows; see the section above for under the last row) and,
  on the drop, puts it in the folder at the place shown (`dropIntoFolder`) instead of running `dropAboveFirstRow`.
  On the name row the tab becomes the first row. A closed folder opens when a tab is dropped on it (the dragged tab
  is the selected one, and Firefox keeps a selected tab in sight under a closed folder with a "+1" count, so the
  folder would be left half open).
- The cue (`setFolderDrop`, `arcla.css`): the folder's name row is lit in the sidebar's glass with a faint ring, a
  closed folder's icon shows open and makes a row of room under its name, and the dragged row takes the folder's
  indent and is drawn where it will land, right under the name or under the folder's row above the pointer.
- Looked at, mid-drag and after, each case: new folder with one tab (on the name, under the last row by title and
  by icon), folder with three (between two rows, under the last), closed folder with one and with three, a pinned
  row onto the name and under the row, and on the try profile's tabs a new folder made under an existing closed
  one (onto the name, under the last row by the icon, between rows, onto it closed). Every drop ended in the folder
  at the place shown, read from the tab's group after the drop. Controls: the lower half of a pinned row after the
  folder, and a folder row dragged below the divider, both stayed out of the folder.
- `e2e.py` has three new steps: onto a new folder's name (checks the cue: name lit, indent, row under the name),
  under the last row (checks the order), and onto a closed folder (cue, folder opens, tab first).
- Still seen: Firefox opens its own gap among the rows by the dragged row's edge, so over a closed folder an empty
  row can show above the folder (when another folder comes before it) or below the room under its name (when a
  pinned row follows it), while the lit folder and the row under its name show the real place. Rows parting is
  being reworked separately.
- Run on the preview copy: `e2e.py` steps 1 to 21 pass, including the new ones (step 20 added in the section above); it stops at step 22 because
  `#sidebar-button` is not on screen in a fresh profile, and `design.py` reports the same button missing (52 of 53
  within 1 px). Both happen on the unchanged code too (checked with `design.py --inject` on a checkout of the base
  commit), so they are not from this change. `smoke.py` and `edges.py` passed; `tour.py` took its 22 screenshots (with
  nothing to click for the sidebar button).
### 2026-11-28: tabs and favorites move aside live while one is dragged

The maintainer, from real mouse drags: a dragged favorite left two tiles drawn on top of each other and a gap
elsewhere; a picture of the page followed the pointer, for a favorite and for a row; rows did not clearly part round a
dragged row. They want the place to open under the pointer, so that letting go changes nothing more.

- Page picture: Firefox's `startTabDrag` sets a 160 x 90 canvas as the drag image and, on Windows and macOS, calls
  `updateDragImage` with the page's picture once `PageThumbs` has taken it. Arcla set its empty image after the first
  call, and the second, a moment later, replaced it. Now a capture-phase `dragstart` listener, which runs before
  Firefox's, gives this drag's own `dataTransfer` a `setDragImage` that always sets an empty 1 x 1 canvas and an
  `updateDragImage` that does nothing; what Firefox asked for is kept in `Arcla._dragImages`. On a synthesized drag
  of a row, a pinned row, a row in a folder, a folder's name and a favorite, Firefox's calls were `set canvas 160x90`
  (or the folder's label) turned into the empty image and `update canvas 160x90` ignored; nothing else set an image.
  A synthesized drag cannot show the operating system's drag image, so this has not been seen with a real mouse.
- Favorites: Arcla's CSS gives every tile `width: auto !important`, so the tile Firefox lifts out of the grid shrank to
  2 px; and Firefox's grid shuffle moves tiles by their width without the 8 px gaps and wraps rows by 44 instead of
  52, which put tiles on top of each other. Firefox's `_animateExpandedPinnedTabMove` is replaced by Arcla's
  `moveFavTile`: the tile follows the pointer, and the others move to the places (where the tiles were drawn when the
  drag started) they will have if it is dropped at the place nearest the pointer, with Firefox's own drop doing the
  move. A step in which a tile changes rows is not animated, so nothing slides over anything.
- A tab from the list over the favorites: the open place is the one nearest the pointer, not the end
  (`placeFavDrop(at)`, `favIndexAt`, `shiftTiles`), and `setFavorite(tabs, true, at)` puts it there. While it is over
  the favorites the list closes up where its row was (the rows Firefox held below its old place with `top`).
- Rows: a row carried above the first row was over nothing in Firefox's sums (its list box starts at the favorites
  here), so the first row never moved down and `dropAboveFirstRow` put the row first only after the drop. Now the
  dragover Firefox moves rows by is held so a row goes no higher than the first row's place (`keepBelowFirstRow`); the
  first row then makes way while dragging.
- The lifted row or tile draws its whole shadow (Firefox clips tabs 4 px outside their box, a hard square round a
  lifted tile).
- `test/e2e.py`: during every drag, favorite tiles and the place shown for a new one must not cover each other; the
  drag image Firefox was handed must have been made empty; after every drop each item must be within 1 px of where
  it was drawn just before it (the dragged tab in the place that was open for it). New steps reorder 2, 3, 4, 5
  (across rows, and back) and 8 favorites (second row to first, first to second), drop a tab from the list onto the
  second favorite's place and onto the place after the first, drop a fifth into a new row, and lift a folder by its
  name (Firefox closes a folder while it is dragged and opens it on the drop, so that step has no before/after
  comparison). `--width` and `--sidebar` run it at the maintainer's size. `test/drag.py` now releases the button
  away from where the drag began: released on the spot it made a click, which a real drag does not, and on a
  folder's name that click closed the folder again after the drop.
- Run on the preview copy: `e2e.py` at 1457 / 348 and at the default size, every drag step without a problem; the
  log shows, for all 18 tab and favorite drags, Firefox's `set canvas 160x90` made empty and its later
  `update canvas 160x90` ignored, and for the folder `set label` made empty. `smoke.py`, `tour.py` and `edges.py`
  passed. `e2e.py` then stops at "Hide the sidebar with its button" and `design.py` reports the sidebar button "not
  on screen"; both happen the same way on a copy built from the commit this work started from, so they are not
  from this change and are left for whoever owns the top row.
- Looked at, at 1457 x 900 with a 348 sidebar, mid-drag and at the moment of release: a favorite dragged across rows
  among five and among eight (the rest closed up in order, no two tiles overlapping, the lifted tile with its full
  shadow); a list tab over the favorites (the tiles from the place under the pointer moved one on, the white tile in
  the open place, the list closed up); a tab carried up above the only pinned row (it sits in the first row's place,
  Delta moved down, no gap); a pinned row onto the Pin slot; a row out of a folder across the divider (the open place
  after the last pinned row). Every before/after comparison in e2e passed.
- Not looked at: a real mouse drag, a scaled display, several tabs dragged at once among the favorites.

Then the maintainer reported that a tab could not be made a favorite by dragging it onto a full row of favorites:
the first unpinned row ("Reddit", selected), with a closed folder above the divider. Not reproduced, on any build:

- The same drag, synthesized, on a copy of the maintainer's own tabs (their try profile, copied to a temporary
  folder) in Firefox 161 (their preview copy has updated itself from 160.0.1): Reddit became a favorite, in the
  place shown during the drag, with this branch and with the code it started from.
- On made-up tabs, Firefox 161, this branch: 3, 4 and 8 favorites x no folder, an open folder, a closed folder x
  the first unpinned row (holding the divider's gap) and the third row x grabbed by its title and by its icon x
  dropped on the second tile and below the last row: 60 of 72 drags pinned the tab in the place shown
  (`tab.pinned`, its place among the favorites, and its tile within 1 px of the tile shown just before the drop).
  The other 12 are all "3 favorites, below the last row": with a row not yet full no new row opens, so that point
  is the space name, outside the favorites, and the tab rightly stayed in the list. The base code on 160
  (4 favorites, closed folder, both rows, title and icon) pinned it every time too. The drags with 4 favorites and
  a closed folder were repeated with Firefox's own order of `dragenter` and `dragleave` and with no
  `relatedTarget`: same result.
- So what stops it happens only in a real drag (the operating system's drag loop), which these tests cannot make.
  It needs trying by hand on this branch.
- Found on the way: while the dragged page was still loading its tile showed an empty coloured square; it now
  shows the page's icon. `e2e.py` has a step for this case (first unpinned row, selected, onto full rows of
  favorites, a folder above the divider).
### 2026-11-28: a space's Appearance decides light or dark for the whole window

The maintainer set a space to Dark and found only the sidebar dark: the page area stayed light, and Firefox's
own pages and menus did not follow. Choosing a dark theme in Add-ons flipped Auto spaces, and Settings had its own
"Website appearance". So three places claimed light or dark.

- What was wrong: Arcla set `color-scheme` only on the window's root. Firefox's menus and context menus take
  light or dark from the window's `prefers-color-scheme` (the theme), not from the root, and pages take it from
  Website appearance and the theme. `applyTheme` read Auto from the window's own media query.
- What Firefox 160 allows, tried in the preview: per window, `window.browsingContext.prefersColorSchemeOverride`
  makes the window's own `prefers-color-scheme` light or dark, and Firefox's menus follow it. Per tab, the
  browsing context's override wins over Website appearance, but it is lost when the tab moves to a new browsing
  context (a page in another process, about:preferences): it was "none" again after each such load. `color-scheme`
  on the tab's `<browser>` element is kept across loads and is what pages see while Website appearance is
  Automatic. The global preferences (`layout.css.prefers-color-scheme.content-override`,
  `browser.theme.content-theme` / `toolbar-theme`) were not used: two windows would fight over them.
- `arcla.js`: `isDark(space)` is the one answer; Auto reads Website appearance, else the window's
  `prefers-color-scheme` with the override taken off for a moment (the theme or the system). The window's override,
  each `<browser>`'s `color-scheme` and each tab's override are set from it (a tab from its own space; favorites
  from the space on screen), again when a tab opens, is restored, gets a new frame loader or a new location, and
  when Website appearance, the theme or the system's look changes. Rule and mechanisms: `firefox-design.md`, "Light
  and dark".
- Checked with `firefox/test/appearance.py` (new) on a preview copy at 1457 x 902, sidebar 348, Firefox set to the
  opposite of the space each time (Website appearance and the built-in light or dark theme). Dark space over a
  light Firefox: sidebar `hsl(258 30% 19%)` with text `rgb(193, 185, 213)`, space menu `rgba(40, 40, 46, 0.96)`,
  address box dark, command bar `rgb(42, 42, 48)`, tab context menu text `rgb(251, 251, 254)` on
  `rgba(0, 0, 0, 0.6)`, Settings page `rgb(18, 17, 20)` and reporting dark, test page "CS-dark". Light space over a
  dark Firefox: all light (space menu `rgba(255, 255, 255, 0.96)`, menu text `rgb(21, 20, 26)`, Settings
  `rgb(252, 251, 255)`, "CS-light"). Switching between them flips all of it; a hidden Dark space's tab stays dark.
  An Auto space follows Website appearance, the theme and the system (`ui.systemUsesDarkTheme`). A new tab, a New
  Tab after a page in another process, a reopened tab and tabs restored after a restart in a Dark space report dark.
  Two windows, one on the Dark and one on the Light space, stay dark and light at once. Screenshots of each state
  were looked at (Settings dark and light, the space menu, both search boxes, with Marionette's stripes taken off
  the address bar); menus are not in Marionette screenshots, so those were read as computed colours.
- Then the maintainer found the address box in the pill unreadable in a Dark space: a pale surface with light
  text and light result rows. The box's surface uses `light-dark()`, and Firefox's `urlbar.css` gives the address
  bar the colour scheme of the Firefox theme's text fields (`:root[lwt-toolbar-field="light"] .urlbar`), while its
  text is the space's. On this branch's Firefox 160 preview, with the default theme and with the built-in light and
  dark themes, the bar already came out dark, so the report could not be reproduced here; the maintainer's own
  preview copy has updated itself to Firefox 161. `arcla.css` now pins `#urlbar`'s colour scheme to the space
  (`[arcla-mode] #urlbar`, `!important`), whatever Firefox's theme says. The new contrast check found one more
  thing: in a Dark space the addresses under result titles in the pill were Firefox's link purple
  `rgb(184, 156, 255)` on `rgb(72, 65, 90)`, 4.2:1; they are now the space's quiet text (5.1:1; 6.4:1 in Light).
  `appearance.py` opens both boxes with results (history entries, "Search with Google", "Manage settings") in a Dark
  space over a light system and over Firefox's light theme, and in a Light space over a dark system and over the
  dark theme, and fails if any of the 16 or 17 pieces of text in each is under 4.5:1 against what is under it
  (lowest now 5.0:1, the "Manage settings" chip in the dark pill). Screenshots of all four looked at: readable.
- Not checked: the Add-ons page on its own (it uses the same per-tab mechanism as Settings), extension popups and
  sidebars, and a real change of the Windows colour mode (the test stands in `ui.systemUsesDarkTheme`). In a Light
  or Dark space, changing Website appearance has no visible effect, by design.
- Other tests on this branch: `smoke.py` and `edges.py` pass. `design.py` fails on one measurement (the sidebar
  button is "not on screen"), `e2e.py` stops at the same button and `tour.py` reports it missing; `design.py` and
  `e2e.py` fail the same way on the commit this starts from (9f3b32a), so it is not this change.
- On the combined branch (all six merged, fcd4a56) and Firefox 161 (the maintainer's preview copy updated
  itself), `appearance.py` failed 12 checks while 160 passed them all. None came from the merge or from this PC
  (Windows here is set to light, `AppsUseLightTheme` 1); both are Firefox 161 behaving differently:
  - Context menus in a Dark space over Firefox's Light theme (and the reverse) kept the Firefox theme's light or
    dark. With a Firefox theme enabled, 161 ignores the window's `prefersColorSchemeOverride` in its own document
    (the override reads "dark", `prefers-color-scheme: dark` stays false); 160 honours it. `arcla.css` now also
    gives `menupopup` and `panel` the space's `color-scheme`, which 161 follows.
  - An Auto space stayed dark after the system went back to light (`ui.systemUsesDarkTheme` 1 then 0). In 161 the
    `MediaQueryList` Arcla kept from startup still answered "dark" when the override was taken off for a moment,
    where a fresh `matchMedia` answered "light" at the same instant. `readFirefoxDark` uses a fresh query now,
    reads again after the next frame and half a second later, and always repaints afterwards, because switching
    Firefox's theme also resets the window's override to "none" (seen on 160 while fixing this).
  - `appearance.py` gained a stage for space-look's Firefox-theme spaces: the Dark space on Firefox's Light theme is
    light everywhere and the Light space on the Dark theme is dark everywhere, with Firefox set the other way.
  - Result: `appearance.py` and `look.py` pass on 161 (a copy of the maintainer's preview folder) and on 160.0.1.
    Screenshots looked at on 161: the Dark space's menu under Firefox's light theme, and the address box with
    results in the Dark space.
### 2026-11-28: a space's Look is a colour or a Firefox theme

- What was wrong: the space menu chose one of Arcla's colours while Firefox's Themes page chose a theme, and Arcla
  used nothing of the theme but light or dark, so picking a theme such as "Sun" seemed to do nothing.
- What changed (`arcla.js`, `arcla.css`, drawing `docs/firefox/16-space-menu-look-switch.png`, numbers in
  `firefox-design.md` under "Space menu: Look"): the menu's Theme row is now Look, with a Colour | Theme switch. Colour
  is the eight dots and Appearance as before; Theme lists the installed Firefox themes (swatch, name, tick) and "Get
  more themes", and hides Appearance. A chosen theme's colours are turned into the space's own colours and stored
  with the space; the theme is never turned on for Firefox, so two spaces (and two windows) show two themes. An
  uninstalled theme puts the space back on its colour, quietly. `Arcla.isDark()` is now the one answer to "is this
  space dark?".
- What the installed themes give (the try profile's, read with `AddonManager` and each manifest):
  - Gradient themes, Sun, Spark, Flame and Flare (Mozilla's "Nova" set), give a gradient's two ends, for example Sun
    `#F9F5E6` to `#FBCC77` with text `#270F00`. Each also has a `dark_theme` variant, which Firefox shows when the
    system is dark (this PC is), and that is why Sun looked dark brown, not yellow, in Firefox here. Arcla shows the
    theme as its swatch does, not the variant.
  - Flat colour themes: Blue, Cyan.
  - Picture themes: Twilight Cityscape, Moonshine Wood and Sunset Ambience (animated). They come out as their frame
    colour only (dark navy, near-black, dark grey); the picture is not drawn.
  - Built-in: Light and Dark carry no colours in their manifests (Firefox draws them from its style sheets), so
    Arcla uses Firefox's own values. Alpenglow has colours (pink `#FF6BBA` to peach `#FFC999`, text `#20123B`). The
    "System theme – auto" is not listed. Firefox 160's built-in themes are only Default, Light, Dark and Alpenglow: no
    colourways, and none was installed. Its Themes page now offers the Nova set (Sun, Spark, Flame, Flare, Lavender...)
    to install.
- Contrast, measured by `look.py` (text on the worse end of the gradient / quiet text): Sun 12.1 / 5.2,
  Blue 8.5 / 3.9, Alpenglow 6.7 / 3.6, Light 16.1 / 6.3, Dark 13.7 / 7.3, Twilight Cityscape 13.1 / 6.8, a test
  "Poppy" mid red whose own text is a faint pink 4.7 / 3.5 (white text, the red deepened a little).
- What was looked at: `look.py` screenshots at 1457 x 900 with a 348 sidebar: the menu on Colour and on Theme (Sun
  ticked), the window painted from Sun, Blue, Twilight Cityscape, Alpenglow, Light, Dark and the test Poppy, the
  Themes page "Get more themes" opens, and Space 2 back on sky after its theme was uninstalled.
- Tests: new `firefox/test/look.py` (switch, choose a theme, two spaces in two windows, colour dot back, Get more
  themes, restart keeps a built-in theme, fallback when the theme is gone at start and when it is uninstalled).
  smoke, edges and tour pass. design.py reports one miss and e2e stops at its sidebar step, both because
  `#sidebar-button` is not on screen; an unchanged copy of the branch fails both the same way.
- Not done: the menu still opens at the ⋯ button's left edge, so with a 348 sidebar it hangs over the page (as before).
  tour.py widens the sidebar by setting `sidebar-main`'s width, which no longer changes it; the width is on
  `#sidebar-container`.

### 2026-11-28: the search box's corners, looked at on real screen pixels

The maintainer kept reporting the corners of the new-tab search box as wrong after each change to its border.
Every earlier check had used Marionette screenshots, which are drawn off screen. This time the window itself was
captured with Win32 `PrintWindow` (flag 2, the image the compositor presents), on a copy of the try profile with
Firefox's default theme, at 1457 x 902 with a 348 sidebar and at 1301 x 800 with a 333 sidebar, and each corner was
enlarged 12 times without smoothing and its pixel values printed.

- What was wrong: with the 1 px `#C4C4CB` border the straight sides were one pixel of exactly `#C4C4CB`, but round
  each corner the line was pairs of paler pixels (`#D2D2D7` beside `#D5D5DA`, `#CDCDD3` beside `#F1F1F1`), with a
  full-colour pixel only now and then. So the arcs read lighter than the sides and beaded, most of all at the
  bottom corners where the shadow outside is darkest. Same at both sizes and in the address box in the pill. It was
  not a half-pixel position (the box was already on whole pixels), not the shadow showing through and not the two
  halves failing to meet: the joint was clean.
- A second fault, seen on a dark box over a light page: between the border and the surface, round the corners, a
  thread of pixels lighter than both (`#727277` between `#4C4C55` and `#2A2A30`). The surface was clipped to the
  inside of the border and the page showed through where the two edges met.
- `arcla.css`: the border is 2 px in `#CFCFD6` (dark: `#4C4C55`; address box: text colour 20% into the surface, was
  26%), on both halves, and the surface runs under the border. Ten ways of drawing the edge were compared side by
  side in the same renderer first (1 px lighter and darker, 1.5 px which snaps to 1, two-tone, shadow rings, 2 px in
  four greys); only the 2 px borders kept their colour round the arc. The whole-pixel placement from the same day
  (`round()` on the box's place and width, rounded `--arcla-pill-*` in `arcla.js`) is kept.
- After, on `PrintWindow` captures: closed and with the list open, new tab and address box, both sizes, light and
  dark: both pixels of the line are the full colour along every side, every row and column through each of the four
  corners has a pixel of the full colour, the joint between the halves shows no break, and the seam inside the dark
  box's corners is gone.
- `test/edges.py` now also opens the list, checks the border's full width on each side, and checks every row and
  column through each corner for a pixel of the line's colour; `--screen` runs the same checks on a `PrintWindow`
  capture instead of a Marionette screenshot (Windows only). Run on the 1 px capture it reports gaps in all four
  corners; on the preview copy with `--screen` it passed, 20 boxes at 5 sizes.
- Run on the preview copy after the change: `smoke.py` passed, `design.py` passed (53 within 1 px), `e2e.py` passed
  (one run), `edges.py` passed with and without `--screen`.
- Not looked at: a scaled display (this PC is 100%), macOS and Linux. Seen in passing and not changed: with a dark
  Firefox theme add-on active, a light space still gets a dark page and a dark search box.

### 2026-11-27, later: address edited in place, favorites fill their row, Arcla's icon in the preview

The maintainer asked for three things after looking at the preview: edit the address in the pill as Arc does
(the centred bar is for a new tab only), let favorites fill their row, and lose the Firefox logo.

- `arcla.css` / `arcla.js`: with a page open, the focused address bar sits exactly over the pill (same height, text
  size and text position, sidebar-tinted surface, results below at the same width). A blank tab and a hidden sidebar
  keep the centred bar. Favorites use `--arcla-fav-cols` (1 to 4); while a tab is dragged, fewer than four leave one
  place free for it.
- `test/preview.py`: the preview copy now uses Arcla's icon for the window and for Firefox's own pages (a chrome
  override manifest and `main-window.ico`). Checked that `chrome://branding/content/icon32.png` resolves to Arcla's
  file; the taskbar icon was not looked at.
- Run on the preview copy (`C:rcla-testrcla-previewirefox.exe`, no `--inject`): `smoke.py` passed,
  `design.py` passed (53 within 1 px), `tour.py` 22 screenshots. `e2e.py` passed 3 runs of 6; the others stopped
  at "timed out waiting for: tab menu", "nothing on screen for tab 'Charlie'" and once rows drawn over each other
  while dragging (step 7), while the PC was in use. Not
  explained yet.
- `design.py` with `--inject` on stock Firefox reports the sidebar button missing, with or without these changes;
  on the preview copy it is there. Not looked into.
- Not done: code review and security review of these changes; nothing tried with a real mouse.
- Later the same day: the window icon was still Firefox's (the `main-window.ico` file was not picked up). The
  preview now sets each window's icon with `WM_SETICON` and replaces the name at the end of the window title;
  read back from a test window: the icon is Arcla's and the title ends in "Arcla". The taskbar was not looked at.
- A review of these changes (read only) found: the in-place address box keeps a stale place if the sidebar or
  window changes size while it is focused, and is on the wrong side in a right-to-left interface; icon handles
  are loaded once per window in the preview. Not fixed yet. No security finding.
- `e2e.py` then passed 3 runs in a row. On a copy of the maintainer's own profile, `tour.py` showed the tab list
  in a drag-like state after a folder was closed (a dashed tile left among the favorites, a gap above New Tab);
  a second script doing the same steps did not show it. Not explained.
- The maintainer rejected the tinted search box with a coloured line and asked, again, for design first. Options
  for the search box and for editing the address are drawn on the design canvas; the build waits for a choice.

Run on 2026-11-24 on Windows 11 Pro (build 26300), 2560x1440 at 100 % scaling, Python 3.14.

**The compiled Arcla for Windows has not been run yet.** Its installer
(`arcla-160.0.1.en-US.win64.installer.exe`) was not on this PC, so everything below was run on **stock Firefox
160.0.1** (the official win64 installer from archive.mozilla.org, SHA-256 checked against Mozilla's `SHA256SUMS`,
Mozilla signature valid, unpacked with 7-Zip instead of installed) with `--inject`. That proves Arcla's interface
files on Windows; it does not prove branding, locked preferences, the installer, the icon, or the second window.

| Command | Result |
|---|---|
| `python firefox\test\smoke.py <firefox.exe> --inject` | Passes, all stages (8d is skipped by `--inject`). Failed at stage 10 before the fix below. |
| `python firefox\test\web.py <firefox.exe> --inject` | Passes: Google shows its sign-in form; uBlock Origin installs from addons.mozilla.org. |
| `python firefox\test\window.py <firefox.exe> --inject` (new) | Passes, three runs in a row. |

Seen on screen (`docs/firefox/10`–`12`, cropped to the browser window; the full-screen originals show the
rest of the desktop and are not committed):

- **Window controls work on Windows.** Firefox draws minimise, maximise and close at the start of the toolbar strip,
  on the row with back and forward. Real mouse clicks on each do what they say; restore replaces maximise
  while maximised; the close button closes the window. Maximised, the buttons sit in the top-left corner of the screen.
  They are at the top *left*, where macOS puts them; Windows programs normally have them top right. Whether to
  move them is a design decision, listed in [`firefox-handoff.md`](firefox-handoff.md).
- **Dragging works** from the empty parts of both toolbar rows (window moves by the drag distance, within the few
  pixels Windows' drag threshold swallows), and a double-click there maximises and restores, like a title bar. The space name,
  the tab list's empty area and the bottom bar do not drag the window (as in stock Firefox's vertical tabs).
- The window has Windows 11's rounded corners and frame; Firefox marks it `windowsmica`, and the
  translucent gradient lets a blurred trace of what is behind show at the very top edge.

Fixed in the tests (verified with `--inject` only):

- `smoke.py` stage 10 asserted that a popup window has no gradient background. On Windows stock Firefox draws a
  gradient of its own there, so the stage now checks that the popup's background differs from Arcla's.
- `dev.py` built the injected files' address as `"file://" + path`, which is not a valid URI with a Windows path
  (Firefox accepted it anyway); it now uses `pathlib`'s `as_uri()`, and reads the preferences file as UTF-8.
- Each fresh test profile made Firefox ask Windows to pin it to the taskbar (a Windows "Would you like to pin
  Firefox to your taskbar?" notification per run, from Firefox's onboarding message
  `PIN_FIREFOX_TASKBAR_WIN_OS_PROMPT`). The test launcher now sets `browser.bypassAutoTriggerActions`;
  checked by relaunching: no new notification. A real Arcla first run will presumably ask the same; that is
  Firefox's normal first-run behaviour and was left alone in the product.
- `web.py` took its full-screen screenshot only with ImageMagick (`import`); it now also uses PowerShell on
  Windows and `screencapture` on macOS (`marionette.capture_screen`).

Interface changes made on this PC afterwards (2026-11-24), run with `--inject` only, `smoke.py` passing
including the new stages 2 (letters) and 6b (folders, kept across a restart in stage 11):

- **Folders in the sidebar.** Firefox's tab groups, switched on and drawn as plain rows with a folder icon above
  the divider; click to open or close, as in Firefox. A folder belongs to the space of its tabs and is hidden in
  the others. Tabs in a folder count as pinned: Clear leaves them. A folder button sits in the space header (shown
  on hover); it puts the tab on screen into a new folder and opens Firefox's rename panel.
- **Letter icons.** A page without an icon of its own shows the first letter of its title on a coloured tile
  (colour picked from the title), instead of every such tab showing the same globe. The tile sits exactly where
  Firefox draws a site's icon (measured: both 17 px in; at first the tiles were centred in Firefox's wider icon
  box and sat 4 px to the right of real icons). The folder icon and the space icon line up with them too.
- **Folder icon.** An outline folder drawn in the text colour, open while the folder is open and closed when it
  is collapsed (Firefox's bookmark-folder icon was used at first and looked out of place).
- **Lighter look.** Hover, favourite tiles and the URL pill use a see-through white over the window gradient
  instead of a grey tint; the gradient has two soft highlights; tab and folder rows are 34 px apart (were 43);
  favourite tiles are rounder; the space name is larger.

Building the sidebar by hand (2026-11-27), after the maintainer tried it and could not. Run with `--inject`
only: `window.py` with the real mouse (stages 2 and 2b) and `smoke.py` (stage 6c), both passing.

- **Dragging a tab** shows two drop zones while the drag lasts: "Add to Favorites" over the favorites grid (over
  the space name while there are none yet) and "Pin" over the divider. Dropping there makes the tab a favorite
  or a pinned row; a favorite dropped on "Pin" becomes a pinned row. Tested with real mouse drags. Before this
  there was nothing to drop on while the pinned area was empty, and Firefox's own pin target opened above the
  list and pushed every row down; that target is now hidden.
- **Right-click on a tab** starts with Arcla's entries: Add to / Remove from Favorites, Pin / Unpin, Move to New
  Folder, Remove from Folder. Firefox's own pin and group entries are hidden.
- **Moving the window**: the space name row and the bottom row of the sidebar drag the window too, not only the
  toolbar strip. The 8 px gap around the page cannot: it is the window's resize edge.
- `firefox/test/preview.py` makes a copy of stock Firefox that loads the interface by itself, to use by hand.

Later the same day the maintainer used it and reported that a dragged tab jumped about 100 px, that nothing
could be pinned by dragging, that Google asked for a captcha on every visit, and that the window buttons were the
wrong way round. Fixed; `e2e.py` (18 steps, new) and `smoke.py` pass, on stock Firefox with `--inject` and on the
preview copy (where the two-window stage 8d runs too). Not re-run: `window.py`, which needs the real mouse, and
the PC was in use.

- **The jump.** Firefox places a dragged tab by its distance from the top of `#tabbrowser-tabs`; that box was not
  positioned here, so the distance was taken from the top of the window: 112 px off, the height of the toolbar
  strip. Fixed with one rule. `e2e.py` fails if a dragged row is not under the pointer.
- **Divider and New Tab** were drawn in the middle of the list by reordering Firefox's end-of-list box, which
  Firefox's drag code uses as the lower limit for a dragged tab. The box stays last now; the first unpinned row
  leaves a 54 px gap above itself and the divider and New Tab are lifted into it.
- **Wrong rows moving during a drag** after an earlier drop on a zone: Firefox's per-row notes were left behind.
  Cleared now. Folders are also kept ahead of unpinned tabs in Firefox's own order.
- **A tab dropped above the first row** becomes the first row (Firefox left it where it was).
- **Dropping a tab on another tab** no longer makes an unnamed folder of the two (preference switched off), and a
  tab dragged near the top is no longer turned into a favorite by Firefox.
- **Removing a favorite** from the menu left it as a pinned row; it is an ordinary tab again.
- **Captcha.** `try.py` kept a remote-control connection open, which pages can see. `preview.py` replaces it.
  Not checked against Google itself.
- **Window buttons** are three small lights at the top left, close first, and the toolbar strip is one row:
  lights on the left, back / forward / reload on the right. The menu and extensions buttons sit at the bottom
  left of the sidebar.
- **A tab grabbed by its title** showed no drop zones (grabbed by its icon it did): such a drag starts on the
  text, not on an element, and was not recognised. `e2e.py` now grabs every row by its title.
- **Favorites drop**: the favorites stay visible and a dashed tile marks the place the dragged tab will take
  (before, one box covered them all). Favorites are four wide tiles to a row.
- The page thumbnail that popped up beside a hovered tab is switched off.
- **Empty New Tab rows** no longer pile up: a new tab that never got an address closes when you go to another
  tab of the same space, as in Arc.
- **The window first drawn as Firefox** in the preview copy: it loaded the stylesheet only after startup. It
  loads it with the window's document now (not checked by eye). A real build links the stylesheet in the window.
- The mouse test once clicked into another program that was in front. `window.py` now refuses to press unless
  the test browser is under the pointer, and drag tests no longer use the real mouse.
- Dragging a tab into a folder and out of it is tested now (`e2e.py` steps 15 and 16).

**Built to a design (2026-11-27, evening).** After several rounds of "still does not look right", the window was
drawn first as 1:1 screens, agreed, and then built to them: [`firefox-design.md`](firefox-design.md) has the
numbers. Run on the preview copy (stock Firefox 160.0.1 loading the interface by itself) and with `--inject`:
`design.py` (52 positions within 1 px of the design), `e2e.py` (19 steps), `smoke.py`. Not run: `window.py`
(real mouse; the PC was in use), anything on macOS, a compiled build.

- Flat colour per space, 256 px sidebar, the design's sizes for the top row, address pill, favorites (four 54 x 44
  tiles to a row), space name, rows, divider, New Tab, bottom row, page and command bar.
- **Window buttons**: the earlier three lights were Mac buttons on Windows. Now the system's own three at the top
  right on Windows and Linux, with a 32 px strip above the page that moves the window; macOS keeps its lights
  (not run there).
- **Dragging**: in the list the row is lifted with a shadow; over the favorites it turns into its tile in the next
  free place; a full row of four opens a second row and the list moves down for it (before, the place was drawn
  over the space name); the "Pin" slot on the divider shows only while nothing is pinned; no page thumbnail
  follows the pointer (not checked with a real mouse drag: the test's drags have no thumbnail either way).
- **Command bar**: 640 wide, centred on the page, no border line, one shadow.
- `smoke.py` timed out twice in about ten runs at the command-bar stage while the PC was busy with other programs;
  not reproduced on demand and not explained.
- `drag.py` crashed the browser once: it sent a drag event to an element a handler had just hidden, which
  Firefox's test-only dispatch function does not survive. The harness now looks again before sending.

**Tested from a used profile (2026-11-27, night).** The maintainer opened the result and found the sidebar gone
and, in a wider sidebar, the rows not filling it. Every test so far started from a clean profile at the default
width. `tour.py` (new) starts on a copy of a real profile, walks through 18 states and saves a full-window
screenshot of each to be looked at, with a line of facts per state (parts drawn over each other, outside the
window, or not as wide as the sidebar). Found by running it and looking, all fixed:

- **No way back from a hidden sidebar.** The design build had removed the sidebar button, and the profile had the
  sidebar switched off. The button ends the top row again, and with the sidebar hidden it stays at the top left of
  the window; the menu and extensions buttons no longer float over the page in that state. `e2e.py` hides and
  shows the sidebar with the button.
- **A sidebar dragged wider kept 240 px of content.** The 256 default was set on the wrong box. It is on the box
  Firefox resizes now; checked at 348.
- **Tabs still loading were closed** by the "close an empty New Tab when left" rule (four sites opened one after
  another vanished). Only a tab opened without an address closes itself now, and not while anything is loading.
- **With more tabs than fit**, New Tab left its place under the divider and a second one appeared at the bottom.
- A blank tab no longer shows an empty address pill.

Intermittent, not explained: in one `e2e.py` run of six the first drag did not move its row (the other five
passed); `smoke.py` timed out twice in about ten runs earlier the same day.

**Reviewed by fresh eyes (2026-11-27, late).** The maintainer kept seeing faults within seconds that the tests
and the developer missed. Screenshots of about 90 states (`tour.py` from a copy of a used profile and from a clean
one, every `e2e.py` drag mid-air and after) went to two independent reviewers with a screenshot of Arc as the
reference and the instruction to assume nothing was intended. They returned about 65 findings. Fixed from them,
with `design.py`, `e2e.py` (three runs) and `smoke.py` passing afterwards on the preview copy:

- The address pill no longer vanishes (leaving a hole) while the bar is open or on a blank tab.
- A new tab with no page is not a "New Tab" row with a Firefox logo; New Tab's hover matches the rows'.
- The bar over the page: no engine chip, shield or page buttons; one box with an even hairline and shadow that
  does not change size when the list opens; soft result rows; no "Firefox Suggest" heading or tab-to-search rows.
- Clicking the address opens that same bar (it opened as a white box hanging out of the sidebar).
- Right-to-left titles start beside their icon instead of being pushed to the right edge.
- The sidebar's top row and the window buttons are on one line; disabled arrows can be seen.
- A long list fades at its ends, has no scrollbar in the gap beside the page, and brings the selected row into
  view; "Clear" is always shown at the divider.
- Dragging: the lifted row is solid (rows showed through it); the squashed dashed stub is gone; the "Pin" slot is
  quiet; the divider and New Tab follow the rows instead of being overlapped by them.

Reported and not done: favorite tiles that stretch to fill their row as in Arc (the design has four fixed tiles);
no cue that a drop will land in a folder; the uneven gap above the page on Windows (36 against 8, for the window
buttons); dark spaces with dark site icons; the space editor's look; the hidden-sidebar state has no address or
navigation; the right-click menu was never captured (the screenshots cannot include it).

Intermittent in tests while the PC was in use by its owner: menus and the results list sometimes did not open
(they need the window to be the active one), and one favorites drop in five runs did not register before a
fallback was added.

Not a browser problem: this PC's DNS does not resolve `example.com` (curl fails the same way), so pages using it
show Firefox's error page here.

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
- **Window controls** (close / minimise / maximise) on Linux and macOS. On Windows they work (see above, with
  `--inject`); the Linux test display has no window manager, and the macOS traffic-light spacing is a guess.
- **The compiled Arcla on Windows** (installer, icon, branding, second window) and **anything on macOS**: not run yet.
- **Drag and drop**: onto the two drop zones is tested with the real mouse on Windows (`--inject`). Reordering
  inside the favorites, inside the pinned rows, and dragging into or out of a folder are Firefox's own and untested.
- **Remaining Firefox wording and images.** The brand strings are Arcla, but some of Firefox's interface text
  names Firefox products directly (Sync, "Firefox View", Relay), and the Windows installer bitmaps, Windows
  Store tiles and macOS disk-image background still come from Firefox's trademark-free "unofficial" set
  (a globe, not the Firefox logo).
- **Google API keys.** Like any unofficial Firefox build, Arcla has no keys for Google Safe Browsing or Google
  location; about:support lists them as missing. Without the Safe Browsing key, phishing and malware list updates
  do not work. Whether DRM video (Widevine) plays was not checked.
- **Updates.** Built and tested locally ([updates.md](updates.md)); not live until the maintainer makes the signing
  keys and publishes a release made by the new workflow. Arcla 0.1.0 has no updater, so its users install the next
  release by hand once.
- **Signing.** Nothing is code-signed or notarised.
- **Address-bar identity cues.** The unfocused URL pill hides the "Not Secure" text label (the icon and address stay),
  and with the sidebar hidden no address is visible at all. A design decision to make, not yet made.
- **Folders** (Firefox's tab groups, see below) were only run with `--inject` on Windows, not in a compiled build.
  Dragging tabs into and out of folders, nested folders and Firefox's own group menu (rename, colour, save) were
  not tested; the folder button and Firefox's "Add tab to new group" are the ways in.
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
- **It has not been run on Windows yet** (the interface files have, with `--inject`; see "Windows 11, on a real PC"). Under the bundled Wine, `arcla.exe --version` prints `Arcla Arcla 160.0.1`,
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
  **Since 2026-12-03 this is out of date:** the maintainer's Mac called the 0.1.1 `.dmg` damaged (issue #55),
  and `package.sh macos-cross` now signs the app ad-hoc. How, what was checked, and how to open it the first
  time: [The Mac app's signature](updates.md#the-mac-apps-signature). The release workflow now runs it on
  one of GitHub's Macs ([Tested on a Mac by the release workflow](updates.md#tested-on-a-mac-by-the-release-workflow));
  no person has opened it on a Mac yet.
- Intel Macs are not covered: this is an Apple Silicon build only.

## Rebuild

See [`firefox/README.md`](../firefox/README.md). Everything large lives outside the repository in `$ARCLA_WORK`.
