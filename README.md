# Arcla

A sidebar-first desktop browser: vertical tabs, spaces with their own colour themes, favorites, pinned tabs and a command bar instead of a toolbar.

Arcla is moving from an Electron prototype to a real browser built from Chromium's source. Both live here for now:

- **Chromium build** (`chromium/`) – the real browser. So far it is Chromium 158 renamed to Arcla, with the tabs, the navigation buttons and the address bar in a sidebar, no toolbar across the top, the page shown as a rounded card set into the window colour, favorites, a "Clear" button, spaces with their own colour, and a command bar on `Ctrl+T` and `Ctrl+L`. It now looks like the prototype below: a lavender-to-pink window, the window buttons as three dots at the top of the sidebar, a plain address field, square favorite tiles and a white card for the active tab. It builds for Linux and, cross-compiled on Linux, for Windows (an unsigned installer that has not been run on a real Windows PC yet).
- **Electron prototype** (`src/`) – the full sidebar design, used as the reference for what the Chromium build should become. Google blocks sign-in from it, so it is not meant for daily use.

![Arcla](docs/screenshot.png)

## Chromium build

![Arcla on Chromium](docs/chromium-screenshot.png)

```sh
chromium/fetch.sh   # download depot_tools and the pinned Chromium source (about 30 GB)
chromium/apply.sh   # apply the Arcla patches
chromium/build.sh   # build; the result is src/out/Arcla/chrome in the build directory
```

The checkout and build output need about 60 GB and live outside the repository, in `../chromium-build` unless `ARCLA_CHROMIUM_DIR` points elsewhere. The first build compiles all of Chromium, which took about 8 hours on 4 cores with 15 GB of memory. A rebuild after the rename patch (every English string) took 9 minutes; a rebuild after a one-file C++ change took under a minute.

- `chromium/VERSION`, `chromium/DEPOT_TOOLS_REVISION` – the pinned Chromium and build-tool versions.
- `chromium/args.gn` – build settings, tuned for a small machine.
- `chromium/patches/` – every change Arcla makes to Chromium, applied in name order. After editing the checkout, `chromium/export.sh <name.patch> <paths...>` writes the changes to those files back as a patch; each Chromium file belongs to one patch, and files a patch already covers are re-exported without being named. `chromium/apply.sh` can be run again after a patch changes.

### Windows

The Windows installer is built on Linux, the way Chromium's own cross-build works: Chromium's clang compiles, and Microsoft's headers and libraries come straight from Microsoft.

```sh
chromium/win-toolchain.sh   # once: Microsoft's C++ libraries and Windows SDK (3 GB kept), plus the Windows parts of the checkout
chromium/build-win.sh       # build; the result is src/out/ArclaWin/mini_installer.exe in the build directory
```

- `win-toolchain.sh` needs `msitools`, `cabextract`, `ciopfs` and `fuse`. Running it accepts Microsoft's Visual Studio licence terms. The files it downloads are Microsoft's and must not be redistributed, so they stay in the build directory and never go into this repository or a release.
- The toolchain sits in a case-insensitive mount (`ciopfs`) at `wintc/vs_files` in the build directory, because Windows headers are named without regard to case. The mount is gone after a restart; the scripts put it back. The downloader, `chromium/win/vsdownload.py`, is a copy of the one from [msvc-wine](https://github.com/mstorsjo/msvc-wine); the Windows SDK version is read from the Chromium checkout, and the compiler libraries are the current Visual Studio 2026 release's.
- `chromium/args.win.gn` holds the Windows build settings (64-bit, one self-contained build). The first Windows build compiles everything again: about 8 hours on 4 cores, and about 13 GB more disk.
- `mini_installer.exe` installs Arcla for the person who runs it, without administrator rights. It is not signed, so Windows warns about an unknown publisher. Arcla installs under its own name, with its own icons, profile folder (`%LOCALAPPDATA%\Arcla`) and file associations, so it keeps its files and settings apart from an installed Chromium or Chrome. One thing is still shared: the program file is named `chrome.exe`, so Windows' "App Paths" entry for `chrome.exe` (what Win+R `chrome` opens) points at Arcla after installing, and uninstalling Arcla removes that entry. Installing for all users (`--system-level`) is switched off, because the services such an install registers still carry Chromium's ids.
- On Windows the window keeps the system's own minimise, maximise and close buttons; the three dots are Linux only for now.
- Tested so far: the build completes, and under Wine `chrome.exe` starts and runs into browser start-up before stopping on a Windows function Wine 9 lacks. It has not been run on Windows itself.

What the patches do today: name the browser Arcla (English strings and product name, keeping the Chromium credit and copyright), turn on Chromium's vertical tab strip by default, keep Arcla's profile in `~/.config/arcla` so it never touches an installed Chromium's profile, and move the toolbar into the sidebar: back, forward, reload and the menus on one row, the address bar on the next, both hidden while the sidebar is collapsed. Switching to horizontal tabs puts the toolbar back on top. With the toolbar in the sidebar, the window colour runs around the page, which is inset 8 px from the window edges with rounded corners; fullscreen, split view and an open side panel keep Chromium's own framing. `Ctrl+T` and `Ctrl+L` open the command bar: the address bar lifts out of the sidebar and floats over the middle of the page with its suggestions. From `Ctrl+T` it starts empty and opens the result in a new tab; from `Ctrl+L` it holds the current address. `Esc` or clicking elsewhere puts it back. Pinned tabs show as a grid of tiles at the top of the sidebar (Arc's favorites). Under them a divider carries a "Clear" button that closes every unpinned tab, and a "New Tab" row opens the command bar. Spaces: a row of dots at the bottom of the sidebar switches between spaces and "+" starts a new one. A space is a Chromium tab group shown on its own, so only its tabs are listed, new tabs open inside it, "Clear" only clears it, and the window takes a tint of its colour. Coming back to a space returns to the tab last used there, and jumping to a tab in another space (from tab search, say) switches to that space. The first dot shows every tab from every space; "Clear" there only closes tabs that belong to no space. While the sidebar is collapsed the switcher is hidden and the space's header shows Chromium's "Unfocus" button instead. Pinned tabs (favorites) are shared by all spaces. A profile's first window starts inside a space called "Personal" (purple). It is made once per profile: deleting it does not bring it back, and a profile that already has tab groups keeps what it has. Arcla reopens the last session on start by default (changeable in settings), so tabs, favorites and spaces are still there next time; as in Chromium with that setting, sites that sign you in only "until the browser closes" then stay signed in across restarts. A second window opened with `Ctrl+N` starts outside any space, in the all-tabs view. The selected space's name, with a dot of its colour, is shown under the favorites, above the divider; clicking it opens the editor to rename or recolour the space. While a space is shown, the rest of the interface keeps Arcla's palette instead of being regenerated from the space's colour.

The look: with no theme chosen, Arcla's palette grows from violet instead of Chromium's blue, and the window is a lavender-to-pink gradient (dark violet in dark mode); a chosen theme or accent colour still wins. On Linux the window buttons are three coloured dots (close, minimize, maximize, in that order) at the leading end of the sidebar's top row, whatever the desktop's own button setting, and the page card reaches the top edge of the window. They are followed by the sidebar toggle (one sidebar glyph for both states) and the menu button, with back, forward and reload at the trailing end. The address field is a rounded rectangle the height of a tab, showing only the address at rest: the bookmark star and the other page actions are left out there, and the security chip appears only when it has a warning to give ("Not secure", dangerous). Everything is back in the command bar. Favorites are square tiles, four to a row. The divider under them is a thin line; "Clear" shows at its end under the pointer or with keyboard focus. "New Tab" is a quiet grey row. Tabs have no box of their own; the active one is a white card with a soft lower edge, and a tab's close button shows only under the pointer or with focus. The bookmark bar no longer opens on new tabs just because a space exists. A collapsed sidebar is 76 px wide, enough for the window buttons. The profile button is not shown in the sidebar (profiles are in the menu); an Incognito or guest window says so at the start of the sidebar's bottom row. Under an extension theme or a chosen accent colour the gradient, the tinted address field and the unboxed tabs stand down and that theme's colours are used; popup and app windows keep Chromium's own window buttons.

## Electron prototype

### Run

```sh
npm install
npm start
```

`npm run dist` packages an installer with electron-builder (dmg / nsis / AppImage).

### What's in it

- **Sidebar** – URL pill, favorites grid, pinned tabs, today's tabs, `Clear`, resizable, hideable (hover the left edge to peek).
- **Spaces** – separate pinned/unpinned tabs per space, 8 colour themes, light/dark/auto, emoji icon. Switch with the dots, a two-finger swipe on the sidebar, or shortcuts.
- **Command bar** – open URLs, search, jump to open tabs, history, search suggestions and commands.
- **Tabs** – drag to reorder or move between favorites / pinned / today, lazy loading for pinned tabs, mute, duplicate, move to another space, reopen closed.
- Find in page, zoom, page context menu, downloads, permission prompts, session restore.

### Shortcuts (`⌘` on macOS, `Ctrl` elsewhere)

| | |
|---|---|
| New tab / command bar | `⌘T` |
| Edit URL | `⌘L` |
| Close tab · reopen | `⌘W` · `⌘⇧T` |
| Toggle sidebar | `⌘S` |
| Copy URL | `⌘⇧C` |
| Pin / unpin | `⌘D` |
| Next / previous tab | `Ctrl+Tab` · `Ctrl+Shift+Tab` |
| Tab 1–9 | `⌘1`–`⌘9` |
| Next / previous space | `⌘⌥→` · `⌘⌥←` |
| Back / forward | `⌘[` · `⌘]` |
| Find · reload · zoom | `⌘F` · `⌘R` · `⌘+` `⌘-` `⌘0` |

### Layout

- `src/main/main.js` – window, app menu (owns all shortcuts), permissions, downloads, persistence.
- `src/main/preload.js` – the small API the UI is allowed to call.
- `src/renderer/` – the whole browser UI; each tab is a sandboxed `<webview>`.
- `test/smoke.js` – end-to-end test (`npm test`, or `npm run test:headless` on headless Linux). CI runs it on every pull request.

State lives in `state.json` in the app's user-data directory.

## Not built yet

- **Chromium build:** the rest of the Arc-style sidebar (a separate tier of pinned tabs under the favorites, per-space pinned tabs, swiping between spaces, per-space gradient themes, open tabs and commands in the command bar, the window-button dots on Windows), translated strings, a signed Windows installer tested on Windows, a Windows program file of its own instead of `chrome.exe`, installing for all users on Windows, a macOS build, Linux packages, auto-update, a persistent build machine and CI for the Chromium build.
- **Electron prototype:** folders, split view, profiles, tab auto-archiving, extensions, sync, password manager.
