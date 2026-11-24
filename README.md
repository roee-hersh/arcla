# Arcla

A sidebar-first desktop browser: vertical tabs, spaces with their own colour themes, favorites, pinned tabs and a command bar instead of a toolbar. Built on Electron (Chromium).

![Arcla](docs/screenshot.png)

> **Experiment in progress:** [`firefox/`](firefox/README.md) rebuilds Arcla as a real browser on Firefox's engine
> (Google sign-in and extensions work there; they cannot in Electron). It builds for Linux, Windows and macOS (only Linux has been
> run and tested); nothing is published to download yet. See [`docs/firefox-status.md`](docs/firefox-status.md).
> Everything below describes the Electron prototype.

## Run

```sh
npm install
npm start
```

`npm run dist` packages an installer with electron-builder (dmg / nsis / AppImage).

## What's in it

- **Sidebar** – URL pill, favorites grid, pinned tabs, today's tabs, `Clear`, resizable, hideable (hover the left edge to peek).
- **Spaces** – separate pinned/unpinned tabs per space, 8 colour themes, light/dark/auto, emoji icon. Switch with the dots, a two-finger swipe on the sidebar, or shortcuts.
- **Command bar** – open URLs, search, jump to open tabs, history, search suggestions and commands.
- **Tabs** – drag to reorder or move between favorites / pinned / today, lazy loading for pinned tabs, mute, duplicate, move to another space, reopen closed.
- Find in page, zoom, page context menu, downloads, permission prompts, session restore.

## Shortcuts (`⌘` on macOS, `Ctrl` elsewhere)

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

## Layout

- `src/main/main.js` – window, app menu (owns all shortcuts), permissions, downloads, persistence.
- `src/main/preload.js` – the small API the UI is allowed to call.
- `src/renderer/` – the whole browser UI; each tab is a sandboxed `<webview>`.
- `test/smoke.js` – end-to-end test (`npm test`, or `npm run test:headless` on headless Linux). CI runs it on every pull request.

State lives in `state.json` in the app's user-data directory.

## Not built yet

Folders, split view, profiles, tab auto-archiving, extensions, sync, password manager.
