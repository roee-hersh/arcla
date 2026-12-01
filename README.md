# Arcla

A sidebar-first desktop browser: vertical tabs, spaces with their own colours or themes, favorites, pinned tabs, folders and a command bar instead of a toolbar. Built on Firefox, as a layer over its unmodified source, so Google sign-in and Firefox extensions work.

![Arcla in the Firefox Alpenglow theme, pink fading to orange: favorites, a folder and tabs in the sidebar, and an illustrated article beside it](docs/firefox/themes/alpenglow.png)

## Download

Early test version: [Arcla 0.1.0](https://github.com/roee-hersh/arcla/releases/tag/arcla-0.1.0), built on Firefox 161.0, for Windows and Macs with Apple Silicon. Read its notes first: the apps are not signed and do not update themselves, the Windows installer has not been run, and the Mac app has never been opened on a Mac.

## Themes

Each space can have its own look: one of Arcla's colours, or a Firefox theme. Hover over the space's name, open its **…** menu and choose **Look → Theme**. Firefox comes with the three shown here (Alpenglow is at the top of the page), and **Get more themes** opens Firefox's themes page. Arcla uses a theme's colours, not its pictures. The page areas show made-up sample pages.

**Dark**, with two pages in a split view

![Arcla in Firefox's Dark theme: two dark pages side by side, the one in use outlined in cyan](docs/firefox/themes/dark.png)

**Light**, with a tab in a folder open

![Arcla in Firefox's Light theme: a project board, and its tab selected in a folder in the sidebar](docs/firefox/themes/light.png)

**Choosing a theme** for a space

![The space menu with Theme chosen under Look: Light, Dark and Firefox Alpenglow, which is ticked](docs/firefox/themes/choose-a-theme.png)

## What's in it

- **Sidebar** – the address as a pill, favorites, pinned tabs, folders and the day's tabs; `Clear` closes the unpinned tabs of the space. It can be hidden.
- **Spaces** – each has its own tabs, and its own colour or Firefox theme, light or dark. Favorites are shared by all spaces. Spaces do not separate cookies or logins.
- **Command bar** – Firefox's address bar, centred for a new tab; a page's address is edited in the pill.
- **Folders** – start empty; drag tabs in and out. A **GitHub folder** fills itself with your pull requests or the issues assigned to you, using the browser's own GitHub login (right-click an empty part of the sidebar).
- **Split view** – two pages side by side, as one row in the sidebar. Hold a dragged tab over the middle of another one for half a second and drop it (or use Firefox's menus, or Alt+click another tab). The split takes the place of the tab you dropped onto, pinned, unpinned or in its folder, and moves as one.
- **Everything else is Firefox's**: history, downloads, extensions, settings.

Shortcuts added to Firefox's (`⌘` on macOS, `Ctrl` elsewhere): pin or unpin a tab `Ctrl+D`, hide or show the sidebar `Ctrl+S`, next or previous space `Ctrl+Alt+→` / `Ctrl+Alt+←`.

## Layout

- [`firefox/`](firefox/README.md) – Arcla: the interface, branding, patches, build scripts and tests. How to build it, test it and try it without a build is in its README.
- [`docs/firefox-design.md`](docs/firefox-design.md) – the design. [`docs/firefox-status.md`](docs/firefox-status.md) – what was tested, and what was not. [`docs/firefox-handoff.md`](docs/firefox-handoff.md) – notes for whoever continues the work.
- `src/`, `test/` – the Electron prototype (below). CI runs its test on every pull request; the Firefox tests are run by hand.

## Not built yet

Signed apps, automatic updates, Google Safe Browsing (Firefox's warnings about phishing and malware sites need a key Arcla does not have), separate cookies and logins per space, tab auto-archiving.

## Electron prototype

The first version of Arcla, kept for reference. Google blocks sign-in from Electron, so it is not meant for daily use. Everything below is about the prototype only.

![The Electron prototype](docs/screenshot.png)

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

### Not built yet

Folders, split view, profiles, tab auto-archiving, extensions, sync, password manager.
