# Porting map: the Firefox build's interface, for the Chromium port

A map of `firefox/src/browser/components/arcla/content/arcla.js` (11,751 lines) and `arcla.css` (4,162 lines), made
2026-12-06 to port from. Line numbers are of the files at that date. The plan itself is in
[`chromium-port.md`](chromium-port.md).

## The main fact

**arcla.js does not build its own sidebar.** It decorates Firefox's vertical tabs: rows are Firefox's
`.tabbrowser-tab`, favourites are Firefox's pinned tabs, Arcla's pinned rows are ordinary tabs with an `arcla-pinned`
value, folders are Firefox tab groups, split views are Firefox's split wrappers, and the URL pill and command bar are
Firefox's `#urlbar` moved by CSS. Much of arcla.js exists only to work around Firefox's drag code.

So `chrome://arcla/` builds the element tree Firefox supplied, and close button, audio mark, loading mark, middle
click and double click on empty space (all Firefox's own in the Firefox build) are written by us and checked against
the running Firefox build.

## arcla.js by section

| Lines | Section | Main members |
|---|---|---|
| 13-37 | Constants | `THEMES` (lavender 258/72, rose 336/78, peach 16/88, sand 42/72, mint 152/46, sky 204/78, ocean 228/74, graphite 230/7), pref and tab-value names |
| 86-206 | State | `loadState`, `loadSpaces` 101, `saveState` 132, `restoreActiveSpace`, `onSpacesChanged` 158, `newSpace` 188 |
| 207-374 | Layout, sidebar build | `trackLayout` 210, `toggleSidebar`, `buildSidebar` 284, `render` 351 |
| 375-544 | Light and dark | `setUpAppearance`, `isDark` 467, `paintTab` 480, `applyTheme` 496 |
| 545-790 | Themes as a space's look | `themePalette` 597, `setSpaceTheme` 780 |
| 791-1176 | Tabs, folders | `setUpTabs` 793-935, `updateLetter` 937, `newFolder` 964, `setUpFolders` 1024 |
| 1177-2289 | Tab menu, favourites and pin drops, drag | `setUpTabMenu` 1180, `setFavorite` 1308, `setUpTabDrops` 1336-1716, `updateFavCols` 1903 |
| 2290-2622 | Drop a tab on a tab: split | `SPLIT_*` 2303, `makeSplit` 2598 |
| 2623-2746 | Rows sliding | `SLIDE_MS` 180, `slideRows` 2652 |
| 2747-3015 | Drop on the page; drag out of a split; end of drag | `placePageDrop`, `endTabDrag` 2894, `adoptTab` 2971 |
| 3016-3405 | Logins; new tabs at the top | `setUpLogins` 3023 (wraps `addTab`), `topPlace` 3072, `addAtTop` 3100, `slideIn` 3146 |
| 3406-4038 | Split helpers; the space engine | `markPinned` 3564, `applySpace` 3599, `openBlankTab` 3644, `orderPinned` 3671, `updateDivider` 3707, `markBlank` 3833, `closeIfBlank` 3923, `onTabSelect` 3958, `onTabMove` 3984, `clearTabs` 4018 |
| 4039-4529 | Archive and its view | `ARCHIVE_*` 4052, `archiveTabs` 4243, `renderArchive` 4449 |
| 4530-4975 | Spaces; sidebar menu | `switchSpace` 4532, `addSpace`, `deleteSpace`, `openEditor` 4636, `setUpSidebarMenu` 4891 |
| 4976-5847 | Import from Arc; Spaces file | `buildFromArc` 5448, `exportSpaces` 5688, `importSpaces` 5720 |
| 5848-6522 | Sync | `syncProject`, `syncApply` |
| 6523-7632 | GitHub folders | `setUpGitHub` 6552 |
| 7633-7774 | Command bar, URL pill | `setUpCommandBar` 7637, `updatePill` 7684, `fitSite` 7762 |
| 7775-8117 | Boosts | `setUpBoosts` 7781 |
| 8118-8698 | Updates; mini player; About | `setUpUpdates` 8140, `setUpMiniPlayer` 8389 |
| 8699-9084 | Peek | `setUpPeek` 8713, `peeksLink` 8842, `openPeek` 8879 |
| 9085-9253 | Swipe between spaces; clean link; toast | `setUpSwipe`, `copyLink` 9210, `toast` 9237 |
| 9254-10369 | AI panel | `setUpAI` 9302 |
| 10370-11154 | Ad blocker; shortcuts and their editor | `SHORTCUTS` 10500, `setUpKeys` 10555 |
| 11155-11751 | Links from other apps; Little Arcla | `littleInit` 11543 |

Downloads, find, history and bookmarks are not in arcla.js: the engine's own.

## What the sidebar is made of (top to bottom)

- Top: back, forward, reload, sidebar button; the URL pill under them (full width, 36 high, 6 below the buttons).
  Window buttons fixed top right. Menu and extensions buttons fixed bottom left.
- Favourites grid (`--arcla-fav-cols`, 1 to 4).
- `#arcla-space-head`: `#arcla-space-icon`, `#arcla-space-name`, `#arcla-new-folder`, `#arcla-space-more`.
- `#arcla-archive` (the archive view; replaces the rows while open).
- Rows: pinned rows and folders, then `#arcla-divider` (`span.line` + `#arcla-clear` "Clear"), the New Tab row, then
  unpinned rows. The first unpinned row has `arcla-gap` (51px above).
- `#arcla-update`, `#arcla-miniplayer`.
- `#arcla-bottom`: `#arcla-archive-btn`, `#arcla-space-dots` (`button.arcla-space-dot[.active][data-space]`),
  `#arcla-add-space`.
- Floating: `#arcla-fav-drop`, `#arcla-pin-drop`, `#arcla-page-drop`, `#arcla-ai-box`, `#arcla-editor`,
  `#arcla-confirm`, `#arcla-keys`, `#arcla-toast`.
- On `<html>`: `arcla-mode` (light/dark), `arcla-look`, `arcla-theme`, `arcla-sidebar`, `arcla-cmd`
  (center/anchored), `arcla-pill-empty`, `arcla-private`.

## What is saved

| What | Where in the Firefox build | Shape |
|---|---|---|
| Spaces (all windows) | pref `arcla.spaces`, JSON | `[{id, name(≤40), icon(≤8), color: THEMES id, mode: auto/light/dark, theme: null or {id,name,palette{bg1,bg2,fg,muted,accent,active,vivid,dark}}, ai, archiveAfter: 12/24/168/720, container, own}]` |
| Active space | pref `arcla.activeSpace` (where a new window starts) and a value per window | id |
| A tab's space, pinned, placeholder, folder holder | session values per tab | `arcla-space`, `arcla-pinned`, `arcla-placeholder`, `arcla-folder-holder` |
| Favourites | Firefox pinned tabs; a space shows those in its container | |
| Folders | Firefox tab groups; an empty folder keeps a hidden holder tab | |
| Archive | profile file, newest first, at most 1000 entries and 30 days | `[{id, at, space, spaceName, why: auto/clear, url, title, history[≤50], index, userContextId}]` |
| Shortcuts | pref `arcla.shortcuts` | `{id: {modifiers, key or keycode or digits}}` |
| Others | `arcla.peek.pinnedLinks`, `arcla.github.*`, `arcla.ai.*`, `arcla.links.*`, `arcla.update.*`; files `arcla-boosts.json`, `arcla-sync.json` | |

The Spaces file format v1 (`docs/firefox-design.md`) is the engine-neutral picture of the same state and the shape
for the Chromium build's profile service.

## What the interface needs from the engine

- Tabs: id, index, title, URL, icon, favourite, group, split, loading, unloaded, audible, muted, opener, can go
  back/forward, container, last used. Events: created (with opener and how), removed, moved, activated (with the
  previous one), changed. Commands: create (URL, place, container, background, unloaded), close, move, activate,
  hide/show, favourite, group, split.
- A few values per tab and per window that survive a restart; a tab's back/forward entries; "restore finished".
- A store shared by all windows with change notices; a broadcast between windows; system theme; wake from sleep.
- Storage apart per space (logins per Space).
- Light or dark forced per window and per tab's page.
- Menus for tabs and for the sidebar.
- The shown tab's URL and security state; address suggestions.
- Script and style in pages (Boosts, Peek, AI); profile files; file dialogs; media state (mini player).

## arcla.css

Two layers: an older general one (46-2220) and "The design" (2221-2950) with the exact numbers, which wins where both
speak: glass 22%/36%, gap 51px, row corners 8. About 55-60% of the lines carry over as they are (`#arcla-*`,
`.arcla-*`, `.ai-*`), 20-25% with selectors renamed to our own markup (rows, favourites, pill), and 15-20% are
Firefox's own parts and are dropped (page box, toolbox, title bar).

Set by script: `--arcla-bg1`, `--arcla-bg2`, `--arcla-fg`, `--arcla-muted`, `--arcla-active-bg`, `--arcla-accent`
(`applyTheme`); `--arcla-sb-w`, `--arcla-top-h`, `--arcla-pill-*`, `--arcla-mid-top`, `--arcla-fav-cols`,
`--arcla-letter`, `--arcla-letter-hue`. Fixed: `--arcla-gap` 8px, `--arcla-radius` 10px, `--arcla-fg-08/12/20/50/70`,
`--arcla-glass` (`light-dark(rgba(255,255,255,.22), rgba(255,255,255,.14))`), `--arcla-glass-hover` (.36 / .2),
`--arcla-row-radius` 8px, `--arcla-gap-block` 51px, `--arcla-page-top` 36px (8px on macOS).

## Behaviour to get right (milestone 2)

- **New tabs** go in as the first row under the divider of the space on screen. Tabs with a place of their own keep
  it: restored, reopened, duplicated, unloaded, favourites, into a folder, Peek. A link opened from a folder row lands
  at the top of the unpinned rows and a closed folder stays closed. The row slides in: 180 ms,
  `cubic-bezier(0.2,0.7,0.2,1)`; nothing moves with reduced motion or in the first 500 ms after restore.
- **Blank tabs** (opened with no address) are not rows until a page starts loading. Leaving one closes it, 400 ms
  after the switch, when it was opened blank, has no history, loads nothing, has nothing typed and is not pinned or in
  a folder.
- **An empty space** keeps a hidden placeholder tab, removed when a real tab exists.
- **Pinned** means pinned or in a folder; moving a row across the divider pins or unpins. There is no "home URL":
  from a pinned row or favourite, a link to another site opens in Peek (or a new tab if that is off); a link to the
  same site stays.
- **Favourites**: `cols = clamp(n + (dragging ? 1 : 0), 1, 4)`; tiles 44 high, 8 apart, corners 10, icon 20.
- **Clear** archives every unpinned row; if the shown tab is one, the first pinned row or a new blank tab is shown
  first. Visible only with unpinned rows.
- **Tab menu**: Add/Remove Favorites; Pin/Unpin; Move to New Folder; Remove from Folder; Move to Space (2+ spaces).
  The sidebar's own menu opens only on empty space.
- **Rows**: close button 20x20, 6 from the row's end, on the selected row and on hover; hover is `--arcla-glass`;
  selected is `--arcla-active-bg` with shadow `0 1px 2px fg 12%, 0 0 0 .5px fg 6%`; middle click closes; loading
  replaces the icon; a page with no icon gets a letter. The selected row is scrolled into view (`block: nearest`); a
  long list fades over 28px at its edges, no scrollbar.
- **Keys**: Ctrl+D pin, Ctrl+S sidebar, Ctrl+Alt+→/← spaces (wraps), Ctrl+1..9 space N, Ctrl+Shift+C clean link,
  Ctrl+Alt+X AI, Ctrl+Alt+N Little Arcla, Esc and Ctrl+Enter in Peek. Letters by `key`, then `code` (Hebrew
  layouts); AltGr presses ignored. Ctrl+T and Ctrl+L open the command bar: centred on a blank tab or with the sidebar
  hidden (640 wide, 160 under the page's top, corners 14, row 52, text 17, border 2 `light-dark(#cfcfd6, #4c4c55)`,
  surface `light-dark(#fff, #2a2a30)`), otherwise over the pill (36 high, corners 10, text 13).
- **Pill text** (`updatePill` 7684): empty when blank ("Search or enter address"); `Not secure · host`; `blob: host`,
  `Reader · host`, `File · name`, `Extension · name`; host without `www.`, cut at the start with `…` to fit.
- **Times**: row slide 180; space switch 260 (`cubic-bezier(.2,.8,.2,1)`, ±46% and fade); swipe back 220; pin slot
  140; page-drop 160/200; Peek in/out/grow 180/140/200; toast 200.

## How the Chromium build keeps what the Firefox build kept (researched 2026-12-06, Chromium 159)

**Values per tab that survive a restart** (space, pinned row, placeholder): the session service's "extra data".

- Write: `SessionServiceFactory::GetForProfile(profile)->AddTabExtraData(window_id, tab_id, key, value)`, ids from
  `sessions::SessionTabHelper::IdForWindowContainingTab(wc)` / `IdForTab(wc)`. Keys are static strings
  (`"arcla.space"`), values strings. It does nothing for a window that is not tracked yet.
- Read back: `CreateRestoredTab` in `chrome/browser/ui/browser_tabrestore.cc` gets the `extra_data` map before the tab
  is in a window; each feature stashes its keys in a `WebContentsUserData` there (pattern:
  `contextual_tasks/contextual_tasks_tab_restore_data.h`). There is no general store: add Arcla's line there.
- **It is lost when the session file is rebuilt** (every 250 commands and at start-up) unless
  `SessionService::BuildCommandsForTab` (`chrome/browser/sessions/session_service.cc`) writes it again from the
  tab's own data: patch that with `AppendRebuildCommand(CreateAddTabExtraDataCommand(...))`. Restored tabs get new
  session ids, so the same patch covers them.
- A closed tab opened again takes a separate road: add Arcla's keys in
  `BrowserLiveTabContext::GetExtraDataForTab` (`chrome/browser/ui/browser_live_tab_context.cc`); they come back
  through the same `AddRestoredTab`.

**Which tab is which**: a tab's id as the sidebar page gets it is `"<number>:<type>"`, e.g. `"3:2"`; the number is
the decimal `tabs::TabHandle::raw_value()`
(`components/browser_apis/tab_strip/types/node_id.h`, target `//components/browser_apis/tab_strip/types`):
`tabs_api::NodeId(Type::kContent, id).ToTabHandle()->Get()` is the `TabInterface*`. Handles are for this run only:
never saved.

**Favorites** are Chromium's pinned tabs, as they were Firefox's. Pin and unpin through the tab service:
`MoveNode(id, Position{path: [window, tabstrip, pinned or unpinned collection], index})`; the page hears one
`OnNodeMovedEvent`. A tab has no "pinned" field: it is pinned when it is in the pinned collection.

**Spaces and settings**: a profile service (`KeyedService` with a `ProfileKeyedServiceFactory`, registered in
`chrome_browser_main_extra_parts_profiles.cc`; pattern: `chrome/browser/ui/tabs/pinned_tab_service*`), saving to
profile prefs registered by the factory's own `RegisterProfilePrefs`, watched with `PrefChangeRegistrar` so every
window follows.

**Hiding tabs**: Chromium has nothing like Firefox's `hideTab`. Tabs of other spaces stay in the window's tab list and
the sidebar leaves them out; keyboard tab switching (Ctrl+Tab) has to skip them (to do with spaces).

**Where a new tab goes**: `TabStripModel::AddTab` (`chrome/browser/ui/tabs/tab_strip_model.cc`), after the index is
worked out and before the group fix-ups: for a tab that is opened in front and was given no place of its own
(`!(add_types & (ADD_FORCE_INDEX | ADD_PINNED)) && (add_types & ADD_ACTIVE)`), the place Arcla wants. Session restore
and reopening a closed tab use `InsertWebContentsAt` and keep their places.
