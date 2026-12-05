# Arcla on Firefox

Arcla as a layer over unmodified Firefox source, the way Zen and LibreWolf are built. Firefox's source is
never committed here: the scripts download a pinned release, lay this directory over it, and build.

Status, measurements and what is not done: [`docs/firefox-status.md`](../docs/firefox-status.md).

## What is in this directory

| | |
|---|---|
| `upstream.conf` | The Firefox release Arcla is built on (version, checksums of its source and of the Linux build CI tests on, URL). `scripts/bump-firefox.sh` changes it. |
| `ublock.conf` | The uBlock Origin Arcla ships (version, SHA-256 and addons.mozilla.org URL of its `.xpi`), which `scripts/fetch.sh` and `test/preview.py` download and check ([design](../docs/firefox-design.md#ad-blocker-issue-79)). |
| `VERSION` | Arcla's own version, shown in the update card. The app's version stays Firefox's. |
| `update/certs/` | The two certificates the updater checks update files against (made by `scripts/make-mar-key.sh`; the private keys are not in the repository). [Updates](../docs/updates.md). |
| `release-notes.md` | The text of a release made by the release workflow. |
| `mozconfigs/` | Build configurations: `linux`, `windows-cross`, `macos-cross`, `linux-artifact`, plus `vanilla` (unmodified Firefox) and `common` (shared options). |
| `branding/arcla/` | Arcla's names, icons and default preferences. `branding/make-icons.py` draws the icons. |
| `patches/` | Changes to Firefox's own files. Six, each small: register the component, load it in the browser window, set the vendor name and keep `Firefox/NNN` in the user agent, fetch updates from Arcla's releases (`update-win64.xml` on Windows, `update-mac.xml` on a Mac), show Arcla's version in the Windows installer, and package uBlock Origin (one line in Firefox's package list, `0006`). |
| `src/` | New files, copied over the Firefox tree as is. The interface is `src/browser/components/arcla/content/arcla.css` and `arcla.js`, with `.sys.mjs` modules beside them (`arcla-boosts-child.sys.mjs` is the one piece that runs in web pages, only while zapping; a preview copy lets page processes read that folder through `security.sandbox.content.read_path_whitelist`). |
| `scripts/` | `fetch.sh`, `apply.sh`, `build.sh`, `package.sh`, `run.sh`; for updates `make-mar-key.sh`, `mar.py`, `make-update.sh` and `bump-firefox.sh` ([Updates](../docs/updates.md)); for the Mac app's ad-hoc signature `macsign.py` (sign, verify), `get-rcodesign.sh` (the pinned signing tool) and `check-mac-dmg.sh` (the signature of the app in a `.dmg`), which `package.sh` runs on a macOS build ([The Mac app's signature](../docs/updates.md#the-mac-apps-signature)), and `check-on-mac.sh`, which tries a `.dmg` on a Mac: Apple's `codesign`, Gatekeeper, `smoke.py` and `update.py`, pictures ([Tested on a Mac by the release workflow](../docs/updates.md#tested-on-a-mac-by-the-release-workflow)); for Windows code signing `winsign.py` (what is sent to SignPath, the check of what comes back, and the installer built again from signed files), `winsign-rehearsal.sh` (the same steps with a throwaway certificate) and `signpath/` (the two SignPath artifact configurations) ([Windows code signing](../docs/updates.md#windows-code-signing)); for a release `release-files.sh` (the names of its files, after Arcla's version, and the check that a release has exactly those) and `check-on-windows.ps1`, which runs the installer on Windows and reads its title and the name and version Windows lists ([Tested on Windows by the release workflow](../docs/updates.md#tested-on-windows-by-the-release-workflow)). |
| `test/` | `preview.py` (a copy of stock Firefox with the interface, to use by hand; `preview-mac.sh` does it in one command on a Mac, `test_preview.py` checks where its files go), `smoke.py` (each feature, by calling it), `e2e.py` (the same by clicks, drags and the right-click menu, watching every drag; uses `drag.py`), `design.py` (measures the window against [the design](../docs/firefox-design.md)), `tour.py` (full-window screenshots of 18 states, from a copy of a used profile with `--profile`, to be looked at), `blank.py` (a blank tab is never a row, logged frame by frame, across a restart; and where a new tab goes: the top of the list, with the rows under it sliding down, while a closed tab opened again, a duplicate and a restart keep their places), `appearance.py` (a space's Light, Dark or Auto decides the whole window: sidebar, space menu, search boxes, Firefox's menus, Settings and pages, with Firefox set to the opposite; two windows; restored tabs), `github.py` (empty folders and GitHub folders against a fake GitHub it serves itself: signed out, signing in, dots and count, merged, failed fetch, the folder's options as the searches they make, refresh interval, refused and dragged-out tabs, restart; never talks to github.com), `split.py` (split views: where one goes, dragging it, making one by dragging onto a tab or onto the page, dragging a tab out of one, every frame of those three drags watched for a missing row or page and for jumps, reduced motion, separating it, folders, spaces, restart), `logins.py` (each space's logins: cookies kept apart, sharing another space's, tabs reopened in place, favorites, Move to Space, deleting a space, a new window, restart; against pages it serves itself on 127.0.0.1), `arc.py` (Import from Arc on a made-up Arc folder: the first-start offer, choosing, spaces, folders, splits, favourites, site icons, history, cookies and, on Windows, passwords encrypted as Chromium does it; a second import; a sidebar file it cannot read; no Arc; Arc's files left unchanged), `peek.py` (Peek: Shift+click, links from favorites and pinned rows to other sites, closing it, an Esc the page uses itself, keeping it as a tab or a split view, a dark space; its own server on this PC), `littlearc.py` (Little Arcla and links from other apps: a second process hands the browser a link as another app would; the small window, moving it into a space, site rules and the default from the sidebar menu, links clicked in Arcla unchanged, the quick search shortcut, restart, a link that starts Arcla; preview copy only), `archive.py` (auto-archive with the clock moved on, what goes and what stays, the Archive's list, search, both scopes, opening a tab again with its history, Clear, the space's setting, restart, private windows; pages from its own server on this PC), `boosts.py` (Boosts on two sites it serves itself on 127.0.0.1: Zap mode with real clicks, the card's list, CSS live and after a reload, what may not leave its site's block, font, tint, On/Off, restart, Remove all), `adblock.py` (the ad blocker, uBlock Origin: in a new profile with nothing installed by hand, a request to an ad server blocked, its button in the top row and its panel, its switch for one site, "Block Ads and Trackers" in the sidebar menu, a restart, removing it; pages and the ad server are this computer, the filter lists the ones inside the add-on; needs a build or a preview copy), `ai.py` (the AI panel against made-up chat pages it serves itself: the button, the shortcut, choosing a provider, sign-in, Summarize, Ask about this page, the selection popup, the right-click menu, the command bar, resizing, a space with its own provider and container, no AI, a private window, restart; never talks to an AI site), `readme_shots.py` (takes the pictures in the main README: the Firefox themes, with made-up pages it serves itself), `web.py` (Google sign-in page, add-on install), `pill.py` (what the address pill says: pages that fill in about:blank, certificates, content without https, another site's sign-in prompt; its own servers on this PC, needs `openssl`), `window.py` (window buttons, moving the window and dragging tabs with the real mouse; Windows only), `update.py` (the update card: Arcla's own check against a feed it serves, offers it must ignore, and Firefox's "update ready" notification), `update_e2e.py` with `update_e2e_prep.sh` (a real update installed by Firefox's updater in a Windows build, and the update files it must refuse; [Updates](../docs/updates.md#trying-an-update-locally)), `test_mar.py` (signing and checking update files), `test_macsign.py` (signing a made-up Mac app and refusing it after each kind of change; on Linux), `dev.py` (screenshot helper), `marionette.py` (driver). |

## Install

Windows and macOS packages are in the private repository's pre-release
[Arcla 0.1.0](https://github.com/roee-hersh/arcla/releases/tag/arcla-0.1.0), built on Firefox 161.0. A release's downloads are named after Arcla's version (`Arcla-0.1.2-windows-setup.exe`),
and Arcla shows that version in its About window, in the installer and in Windows' list of installed apps, with
Firefox's only as "based on Firefox 161.0.1" ([Arcla's version and Firefox's](../docs/updates.md#arclas-version-and-firefoxs)).
Packages you build yourself come out of the build below, in `$ARCLA_WORK/obj-<target>/dist/`, under the names
Firefox's packaging gives them, which carry Firefox's version; those are the names in this table.

| Platform | Package | How to run | Tested |
|---|---|---|---|
| Linux x86_64 | `arcla-<version>.en-US.linux-x86_64.tar.xz` (82 MB) | Unpack anywhere, run `arcla/arcla`. | On 160.0.1: smoke test and web check pass. Not rebuilt on 161.0. |
| Windows x86_64 | `arcla-<version>.en-US.win64.installer.exe` (91 MB), or the `.zip` | Run the installer. It is unsigned: on the SmartScreen warning choose "More info", then "Run anyway". | The app from the `.zip`: all 8 interface test scripts pass on Windows 11. The installer: run by the release workflow on one of GitHub's Windows machines, which reads its title and what Windows lists for the installed app ([what it does](../docs/updates.md#tested-on-windows-by-the-release-workflow)); not clicked through by a person. |
| macOS, Apple Silicon | `arcla-<version>.en-US.mac.dmg` (109 MB) | Copy `Arcla.app` to Applications and open it. It is ad-hoc signed and not notarized, so macOS asks the first time: choose **Done**, then System Settings → Privacy & Security → **Open Anyway** (macOS 14 and older: Control-click → Open). If macOS still refuses: `xattr -cr /Applications/Arcla.app`. [The Mac app's signature](../docs/updates.md#the-mac-apps-signature). | By the release workflow on one of GitHub's Macs: Apple's `codesign` accepts the signature, Gatekeeper rejects it as not notarized and does not call it damaged, `smoke.py` and `update.py` pass, it opens a window ([what it does](../docs/updates.md#tested-on-a-mac-by-the-release-workflow)). Not by a person: nobody has clicked through the first-open prompts. |

### Preview on a Mac, without a build

Today's interface on stock Firefox, made by one command. It has never been run on a Mac yet: if a step
fails, send back what the Terminal printed and the Browser Console errors (step 6).

1. **Firefox 161.0.1**, the version Arcla is pinned to (`FIREFOX_VERSION` in [`upstream.conf`](upstream.conf)),
   from Mozilla's archive, not from firefox.com (which gives the newest). Open this link in Safari:
   <https://archive.mozilla.org/pub/firefox/releases/161.0.1/mac/en-US/Firefox%20161.0.1.dmg>
   (the pattern is `releases/<version>/mac/en-US/Firefox%20<version>.dmg`). Leave `Firefox 161.0.1.dmg` in
   Downloads; do not install it. Your own Firefox, if you have one, is not changed.
2. **This repository, in your home folder** as `~/arcla` (not in Documents, Desktop or Downloads, which macOS
   guards). Open Terminal and run:
   ```sh
   git clone -b claude/firefox-base https://github.com/roee-hersh/arcla.git ~/arcla
   ```
   If macOS says the `git` command needs the command line developer tools, click **Install**, agree, wait
   for it to finish (several minutes), and run the line again. Without git: on GitHub pick the branch
   `claude/firefox-base`, **Code → Download ZIP**, unzip it and rename the folder to `arcla` in your home folder.
3. **The one command**, in Terminal:
   ```sh
   bash ~/arcla/firefox/test/preview-mac.sh
   ```
   It opens the disk image, warns if the Firefox is not 161.0.1, copies it to `~/arcla-preview/Arcla Preview.app`
   with Arcla's name, icon and interface, signs the copy again for this Mac (changing an app breaks Apple's
   signature), clears the "downloaded from the internet" mark, and starts it on its own profile,
   `~/arcla-preview/profile`. Your Firefox and its profile are never opened.
4. **What macOS may ask the first time**:
   - "“Terminal” would like to access files in your Downloads folder": **Allow** (it reads the disk image).
   - Should macOS still refuse the app ("“Arcla Preview” Not Opened", "Apple could not verify…"): click
     **Done**, open **System Settings → Privacy & Security**, scroll to "“Arcla Preview” was blocked…", click
     **Open Anyway** and confirm with your password. This should not happen, since the script clears the mark.
   - Firefox asking to become your default browser: **Not now**.
   - "Allow “Arcla Preview” to find devices on your local network?": either answer is fine.
5. **Next time** double-click `~/arcla-preview/Start Arcla Preview.command` in Finder (or drag it to the Dock).
   Do not open `Arcla Preview.app` itself: on its own it would not use its profile. After updating the
   repository (`git -C ~/arcla pull`), quit the preview and run the command in step 3 again.
6. **If it goes wrong**, send: everything step 3 printed in Terminal; and, if the window opens without the
   Arcla sidebar, the errors from **Tools → Browser Tools → Browser Console** (Cmd+Shift+J) in the preview.
   To remove everything, delete the folder `~/arcla-preview`.

### Preview on Windows and Linux

`python firefox/test/preview.py <stock Firefox folder> <new folder> --profile <empty folder>`, see [Test](#test).

## Build

These steps were run on Ubuntu 24.04 with 4 cores and 15 GB of RAM: a full compile takes about 75 minutes there.
Needs about 40 GB of disk, Python 3, Rust (`rustup`), and the packages `./mach bootstrap` asks for.
Everything large goes to `$ARCLA_WORK` (default: `../arcla-firefox`, next to the repository).

```sh
export ARCLA_WORK=/somewhere/with/space
firefox/scripts/fetch.sh                 # download + verify + unpack Firefox
(cd $ARCLA_WORK/firefox-*/ && MOZBUILD_STATE_PATH=$ARCLA_WORK/mozbuild ./mach --no-interactive bootstrap --application-choice browser)
firefox/scripts/apply.sh                 # branding, new files, patches
firefox/scripts/build.sh linux           # full compile
firefox/scripts/run.sh linux             # start it
firefox/scripts/package.sh linux         # arcla-<version>.tar.xz in obj-linux/dist/
```

After changing only the interface files: `apply.sh`, then `build.sh linux faster` (measured: 4.7 s).

Other targets, from Linux: `build.sh windows-cross` and `build.sh macos-cross`, then `package.sh` with the same
name. Both compile and package, and the macOS one is ad-hoc signed by `package.sh`. The Windows app has been tested on Windows; the macOS one is run on a Mac by the release workflow only ([Tested on a Mac by the release workflow](../docs/updates.md#tested-on-a-mac-by-the-release-workflow)), not yet by a person. Each needs its Rust target
(`rustup target add x86_64-pc-windows-msvc` / `aarch64-apple-darwin`) and the packages `msitools` and `libc6:i386` (Windows) or `rsync` (macOS).

## Test

```sh
xvfb-run -a -s "-screen 0 1440x900x24" python3 firefox/test/smoke.py $ARCLA_WORK/obj-linux/dist/bin/arcla
xvfb-run -a -s "-screen 0 1440x900x24" python3 firefox/test/web.py   $ARCLA_WORK/obj-linux/dist/bin/arcla
```

On Windows (PowerShell, no display wrapper needed):

```powershell
python firefox\test\smoke.py  C:\path\to\arcla.exe
python firefox\test\web.py    C:\path\to\arcla.exe
python firefox\test\window.py C:\path\to\arcla.exe   # moves the real mouse for about a minute
```

`sync.py` takes the same arguments too: it starts two browsers on two throwaway profiles and passes Arcla's Sync
records between them (no account, nothing leaves the computer; pages come from a server on 127.0.0.1).

`e2e.py` takes the same arguments as `smoke.py`: it uses the sidebar by clicks, drags and the right-click menu
(synthesized inside the browser, so the real mouse is left alone) and watches every drag.

To try the interface by hand without a build, `python firefox\test\preview.py <stock Firefox folder> <new folder> --profile <empty folder>`
makes a copy of stock Firefox that loads the interface from this repository in every window, and starts it. The copy
is not remote-controlled, so sites treat it as a normal browser; the tests also run against it without `--inject`.
Every copy gets `distribution/policies.json` with the `DisableAppUpdate` policy (in `Contents/Resources/` on macOS),
so it stays on the pinned Firefox; Firefox's settings page therefore says the browser is managed by an organization.
It also gets uBlock Origin in `distribution/extensions/`, as a build has it: the pinned `.xpi` (`ublock.conf`),
downloaded once into `$ARCLA_WORK/dl` and checked, or the file given with `--ublock`.
`python firefox/test/test_preview.py` checks where each file goes, for a macOS bundle, Windows and Linux, without
starting Firefox.

Screenshots land in `firefox/test/out/`. Both scripts take `--inject`, which loads the interface files into a
stock Firefox of the pinned version instead: interface work does not have to wait for a compile.

CI ([`.github/workflows/ci.yaml`](../.github/workflows/ci.yaml)) does the same on Linux for every pull request and
for `main`: it downloads Firefox 161.0.1 from archive.mozilla.org, checks its SHA-256, makes a preview copy and runs
`test_preview.py`, `test_mar.py`, `test_macsign.py`, `test_release_files.py`, `test_winsign.py`, `smoke.py`, `e2e.py`, `blank.py`, `edges.py`, `look.py`, `github.py`, `split.py`, `pill.py`, `arc.py`,
`touches.py`, `peek.py`, `logins.py`, `archive.py`, `sync.py`, `ai.py`, `update.py`, `miniplayer.py`, `littlearc.py`, `boosts.py` and `adblock.py` on it under `xvfb-run`. The others are run by hand; why each is left out is in
[`docs/firefox-status.md`](../docs/firefox-status.md) ("CI on Linux").

## How the interface is built

Firefox supplies the hard parts; Arcla rearranges and extends them.

| Arcla | Built from |
|---|---|
| Sidebar | Firefox's vertical tabs (`sidebar.verticalTabs`), always expanded. |
| No top toolbar | Firefox's toolbar, positioned over the top of the sidebar: buttons on one row, address bar below. |
| Inset rounded page | Margin, radius and shadow on Firefox's tab panel box, over a gradient on the window. |
| URL pill | Firefox's address bar, unfocused. |
| Command bar | Firefox's address bar, focused: centred for a blank tab, next to the pill when editing an address. Results, search, history and autofill are Firefox's. |
| Favorites grid | Firefox's pinned tabs, drawn as tiles. Shared by all spaces. |
| Pinned tabs | New: a per-tab flag saved with the session; pinned rows are kept above the divider. |
| Folders | Firefox's tab groups, drawn as folder rows above the divider. Each belongs to the space of its tabs. |
| Making favorites, pinned rows, folders | New: entries at the top of Firefox's tab right-click menu, and two drop zones shown while a tab is dragged. |
| Split views | Firefox's. New: the row keeps its side of the divider, its folder and its space, both tabs are pinned or neither is, it is dragged as one row, and dropping a tab on another makes one. |
| Letter icons | New: a page without an icon gets the first letter of its title on a coloured tile. |
| Spaces | New: each tab is tagged with a space (saved with the session); other spaces' tabs are hidden with Firefox's hidden-tab support. Space list and themes live in the `arcla.spaces` preference. |
| Space themes | CSS variables set from the space's colour and light/dark mode. |

Shortcuts added: next/previous space `Ctrl+Alt+→/←`, pin/unpin `Ctrl+D`, hide sidebar `Ctrl+S`
(`⌘` on macOS). Everything else is Firefox's.

## Moving to a newer Firefox

Change the three values in `upstream.conf`, run `fetch.sh` and `apply.sh`. If a patch no longer applies,
`apply.sh` stops and names it. Then run the smoke test: the interface depends on Firefox's element ids and
theme variables, which change between releases.
