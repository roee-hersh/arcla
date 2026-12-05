# Arcla on Firefox: the design

The window is built to a 1:1 design, drawn as real-size screens and agreed with the maintainer on 2026-11-27.
The numbers below are that design. `firefox/test/design.py` sets up the first screen in a real browser, measures
where everything is drawn and fails if anything is more than 1 px off. Change a number here and in `design.py`
first, then in `arcla.css` (section "The design").

All positions are CSS pixels in a 1440 x 900 window, as `[x, y, width, height]`.

## Window

| | |
|---|---|
| Window colour | One colour per space, drifting gently from the top of the window to the bottom (a hue 28 degrees on, a touch darker), as in Arc. Lavender space: from `#CFC2F2`; text `#2A2340`, quiet text `#4E4669`. Other spaces: the same rule from their hue (`applyTheme` in `arcla.js`). |
| Surfaces in the sidebar | The sidebar's own colour, a shade lighter, never a white box: address pill and favorite tiles are white at 22% over it (36% under the pointer); the selected row is white at 70%. Compared with a screenshot of Arc the maintainer supplied on 2026-11-27. |
| Sidebar | 256 wide until its edge is dragged, 8 padding, so 240 of content at the default width; rows, tiles and the pill follow the width. It has no surface or border of its own. |
| Page | Corners 10, 8 from the right and bottom edges, one soft shadow. Top: 36 on Windows and Linux, 8 on macOS. |
| Window buttons | Windows and Linux: the system's three in their usual order at the top right, each 40 x 28, 4 from the top (the same line as the sidebar's top row), 8 from the right; the strip above the page moves the window. macOS: the system's lights at the top left of the sidebar. |
| Font | The system's interface font, 13 px; space name 12 px semibold. |

## Light and dark

One rule: while a space is on screen in a window, that space's Appearance decides light or dark for everything in
that window. That is Arcla's sidebar and popovers (the space menu, the address box in the pill, the command bar),
Firefox's own menus, context menus and panels, Firefox's own pages opened as tabs (Settings, Add-ons), and what
pages see through `prefers-color-scheme` (and the default colours of pages that allow both). Switching to a space
with another Appearance switches all of it. Each tab keeps its own space's setting, so the tabs of a space are
already right when it comes on screen; favorites, which are in every space, follow the space on screen.

- **Light** and **Dark** mean that, whatever Firefox is set to.
- **Auto** follows Firefox: Settings > Website appearance when that is Light or Dark, otherwise Firefox's theme
  (the default theme follows the system; a light or dark theme from Add-ons is light or dark).
- So Firefox's two controls keep a meaning but no longer compete with the space: Website appearance and the
  Firefox theme decide what Auto follows, and nothing else. A space set to Light or Dark ignores both.

How (Firefox 160; nothing global is written, so two windows on spaces with different Appearance do not fight):

| Part | Mechanism |
|---|---|
| Arcla's sidebar and popovers | `color-scheme` on the window's root and the `--arcla-*` colours (`applyTheme`); everything of Arcla's uses `light-dark()`. The address bar is pinned to the space's scheme too: Firefox gives it the Firefox theme's text-field scheme (`:root[lwt-toolbar-field]` in `urlbar.css`), which made a light box with a dark space's light text. In the pill, addresses under result titles are the space's quiet text, not Firefox's link colour (4.2:1 on a dark surface). Every piece of text in both boxes and their results is checked at 4.5:1 or better. |
| Firefox's menus and panels | The window's browsing context: `window.browsingContext.prefersColorSchemeOverride`, which is what `prefers-color-scheme` means in the window's own (chrome) document. Per window. Firefox 161 ignores it while a Firefox theme is enabled (Firefox 160 does not), so `menupopup` and `panel` also get `color-scheme` from the space in `arcla.css`. |
| Pages, Settings, Add-ons | Each tab: its browsing context's `prefersColorSchemeOverride` (wins over Website appearance) and `color-scheme` on its `<browser>` element (which also gives a page the right colours before it loads). A browsing context's setting is not carried over to the one that replaces it (a page in another process, Firefox's own pages), so it is set again when a tab opens, comes back from the session, gets a new frame loader or a new top-level location. Per tab. |
| What Auto follows | The `layout.css.prefers-color-scheme.content-override` preference (Website appearance: 0 dark, 1 light, 2 automatic); when automatic, the window's own `prefers-color-scheme` read with the override taken off for a moment, through a fresh `matchMedia` (in Firefox 161 a kept `MediaQueryList` still answers for the override). Read again when that preference, `browser.theme.toolbar-theme` / `content-theme` (the theme) or the system's look changes. |

`isDark(space)` in `arcla.js` is the one place that answers "is this space dark?"; everything above asks it. A space on a Firefox theme answers with its theme's own light or dark (its palette), whatever its Appearance and whatever Firefox is set to.
`firefox/test/appearance.py` checks all of it, with Firefox set to the opposite of the space.

## Sidebar, top to bottom

| Part | Position and size |
|---|---|
| Back, forward, reload | 28 x 28 each at `[8, 4]`, `[36, 4]`, `[64, 4]` (on macOS at the right end of the row, after the lights). |
| Sidebar button | 28 x 28 at `[220, 4]`, the end of the top row. With the sidebar hidden: at the top left of the window, `[8, 4]`. |
| Address pill | `[8, 38, 240, 36]`, corners 10, white at 22%. Shows the site's name only, 12 in (no scheme, `www.`, path or icon); `Not secure · name` for a page without https. A name too long for the pill loses its start, never its end. `blob: name` for a page a site's script made, `Reader · name`, `File · name`, `Extension · name`; Firefox's own pages show their address (`about:preferences`). Never a title, since a page picks its own: an `about:blank` that a page opened and can fill in says `about:blank`, has a row and is not a new tab. `Not secure · name` also for an https page Firefox warns about: an accepted certificate, its certificate error page, a broken connection, or content that loaded without https, also later. While another site's sign-in prompt is open the pill shows that site. Checked by `test/pill.py`. Clicking it edits the whole address in place (see below). On a blank tab it holds a quiet "Search or enter address". |
| Favorites | Up to four tiles to a row, 44 high, 8 apart, corners 10, white at 22%; first row at y 84. They fill the row, as in Arc: one is 240 wide, two are 116 each, three 74.7, four or more 54. Icon 20 x 20, centred. |
| Space name | Row `[8, 140, 240, 28]`; the name starts at x 18, with nothing before it (no dot, as in Arc). A space the user gave an icon shows it in a 16 x 16 box at x 18, and the name then starts at x 42. |
| Rows (pinned, folders, tabs) | 240 x 32, 2 apart, corners 8, first at y 170. Icon 16 x 16 at x 18; title at x 42. Rows in a folder: icon at x 34, title at x 58. |
| Selected row | White at 70%, shadow `0 1px 2px` at 12% plus a 0.5 px ring at 6% of the text colour. Close button 20 x 20, 6 from the row's end. |
| Divider | 18 high, right under the last pinned row; line 1 px from x 18 to a quiet "Clear" at its right end, 14% of the text colour. Clear sends the tabs below the line to the Archive (see Auto-archive). |
| New Tab | Row 240 x 32 right under the divider, quiet text; then today's tabs, 2 below. |
| Mini player, update card | Only when there is one: 8 in from the sides, one above the other right above the bottom row, the player on top (see "Mini player"). |
| Bottom row | 32 high, 8 from the bottom: menu `[8, 862, 28, 28]`, extensions `[36, 862, 28, 28]`, Archive `[64, 862, 28, 28]`, space dots centred (current 8 px, others 6 px), new space `[220, 862, 28, 28]`. |

## Editing an address

As in Arc, the address of a page is edited in the pill itself (a click on it, or Ctrl/Cmd+L): the box opens exactly
over the pill, 36 high, corners 10, the same 13 px text starting at the same place, the whole address selected. Its
surface is the sidebar's colour a shade lighter (not white), with a 2 px line (the text colour, 20% into the surface)
and a shadow in the text colour, and the list of
results drops from it at the same width; nothing reaches over the page. With the
sidebar hidden there is no pill, and the command bar below is used instead.

## Command bar (new tab)

640 wide and centred on the page, 160 below the page's top, corners 14, input row 52 high with 17 px text. It holds
a search glass and what is typed, and none of Firefox's chips or page buttons. One box for the input and the list,
the same size open or closed. Plain white, with a real 2 px border in a solid neutral grey (`#CFCFD6`; `#4C4C55` on
the dark surface) running unbroken round the input and the list, and a soft neutral shadow under it; no colour from
the space. The line is 2 px because of the corners: at 1 px the straight sides are one pixel of the full colour but
each corner is drawn as pairs of half-covered, paler pixels, so the corners look lighter and beaded next to the
sides. At 2 px every pixel row and column through a corner keeps a pixel of the full colour. Border widths snap to
whole pixels, so there is nothing between 1 and 2; the colour is lighter than the old 1 px line to keep the weight
down. The surface runs under the border (`background-clip: border-box`): clipped to the inside of it, the page
behind showed as a thin seam between line and surface round the corners, plain on a dark box over a light page.
The box sits on whole pixels. (Drawn as a see-through shadow ring the line came out heavier in the corners.)
`test/edges.py` checks sides and corners; with `--screen` it checks the window as presented on screen. Results are soft rows; the
chosen one is a light veil of the accent colour. The address pill stays in the sidebar while the bar is open.

## Dragging a tab

Everything moves aside live, as the pointer moves: the place the dragged tab will land in is always open under it,
and letting go changes nothing more on screen (only the dragged tab settles into that open place).

- In the list the dragged tab stays a row, lifted with a shadow; the other rows part to show the open place it will
  land in, across the divider and in and out of folders too. Dropped above the divider it is pinned, below it is
  not. A row goes no higher than the first row's place: carried up there, the first row moves down for it.
- A favorite tile dragged within the grid is lifted and follows the pointer; the other tiles slide to the places
  they will have if it is dropped where the pointer is (nearest place to the pointer), across rows too. A tile that
  has to change rows does not slide there (it would pass over the others): that step moves all tiles at once.
  Below the grid the tiles go back to their places.
- Over the favorites a tab from the list turns into its tile, in the place nearest the pointer, and the favorites
  from there on move one place on to leave it open. Away from the favorites the free place is after the last one.
  While any tab is dragged, fewer than four favorites move up to leave a place free, shown as an empty dashed tile.
  While the tab is over the favorites the list closes up where its row was, as it will once it is a favorite.
- When the row of favorites is full (or there are none yet), the next place is the first of a new row: it appears,
  and the list moves down to make room for it, once the pointer is over the favorites.
- With nothing pinned yet there is no row to drop between: the divider shows a quiet "Pin" slot instead, in the
  sidebar's own colour. The slot is on the divider line (the line through its middle); it is there only while a
  drag is really on. While the pointer is over the slot, what a drop gives is shown: the dragged row is drawn right
  above the line, in the slot's place, and the line and New Tab move down a row for it (140 ms, ease-out; at once
  with reduced motion). The slot itself shows nothing then. With rows or a folder above the line, or for a favorite
  on its way down, the slot stays as drawn and nothing moves.
- The divider and New Tab stay right above the first unpinned row while rows part for a dragged tab. When that row
  is the one lifted, the place it came from stays open under New Tab until the pointer carries it elsewhere, so the
  divider and New Tab do not move as it is lifted (over the favorites the list closes up, as above).
- With nothing above the line (no pinned row, no folder), the divider and New Tab do not follow the first row down
  when it makes way for a row carried to the first place: that row is the first one under New Tab, not one above
  the line. (They did follow, and were drawn under the dragged row, with the Pin slot over it: #54.)
- Nothing of a drag stays on screen after it, however it ends: let go, Escape, the dragged tab closed or dropped in
  another window, or a drag Firefox drops without telling the page (it does not always send `dragend`). Arcla ends
  the drag's state as soon as the pointer moves or a button is pressed or let go with no drag on, and checks every
  half second as well.
- Where the tab is let go decides whether it is pinned: above the divider it is, below it it is not, whatever is
  next to it (a folder, a pinned row, or nothing), and it stays at the place it was shown, also after a restart.
- Over a folder (its name row, or its rows and the gaps between them) the tab goes into the folder; under the
  folder's last row it is pinned after the folder. Over a folder it shows: the folder's name row is lit in the sidebar's glass with
  a faint ring, a closed folder's icon shows open, and the dragged row takes the folder's indent and is drawn where
  it will land, right under the name or under the folder's row above the pointer, covering neither. Over the name
  row the tab becomes the folder's first row. A closed folder opens when a tab is dropped on it: the dragged tab is
  the one on screen, and Firefox would keep it in sight under the closed folder anyway, half open.
- No page thumbnail or other picture follows the pointer, for rows, pinned rows, folder rows and favorites: the drag
  image is an empty 1 x 1 canvas, and Firefox's own attempts to set one (and to swap in the page picture once it is
  taken) are turned into that.

## Rows and titles

- A new tab with no page in it is not a row in the list, not even for the first frame; the bar over the page is it.
  It becomes a row as soon as a page starts loading in it. A tab opened on an address or by a page is a row from
  the first frame. A blank tab restored from the last session is not a row either, and like a new one it closes
  when you leave it.
- A new tab is the first row under New Tab, as in Arc: one from the New Tab row, `Ctrl+T` or the command bar, a
  link a page opens in a tab (also from a pinned row or from a folder, which it does not join; a closed folder
  stays closed), an address from another app. Several opened at once (a folder of bookmarks) are the first rows,
  in their order. A tab that is given a place keeps it: tabs restored after a restart, a closed tab opened again
  (`Ctrl+Shift+T`), a duplicate (right after its original), a tab opened again with other logins, tabs made by
  Sync and Import from Arc, a GitHub folder's rows, a Peek kept as a tab (under the tab it was over) and a row
  dropped somewhere by hand. A row that is unpinned, moved to another space or opened from the Archive is the
  first row below the line too.
- When a row appears, the rows under it slide down from where they were (180 ms, the list's own slide) and the
  new row fades in; nothing jumps. With reduced motion they are in place at once.
- Titles start beside their icon whatever their language, and fade out at the right.
- With more tabs than fit, the list fades at whichever end has more; no scrollbar is drawn; the selected row is
  brought into view.

## Space menu: Look (drawing: `docs/firefox/16-space-menu-look-switch.png`)

A space uses one of Arcla's eight colours **or** an installed Firefox theme, never both.

| | |
|---|---|
| Rows | Space (icon, name); Look: a two-part switch "Colour \| Theme" drawn like the Appearance control, then what that half holds. |
| Colour half | The eight dots, then Appearance (Auto, Light, Dark), as before. Choosing Colour, or a dot, puts the space on its colour at once (the colour it had before a theme is kept all along). |
| Theme half | The installed Firefox themes, one 32 high row each: a 28 x 18 swatch (radius 5) of the colours the space will get, the name, a tick on the chosen one; at most 264 high, then the list scrolls. Below it "Get more themes" opens the Themes page of the add-ons manager. No Appearance: a theme is already light or dark. Opening this half alone changes nothing until a theme is picked. |
| Not listed | Firefox's "System theme – auto" (a colour space with Appearance Auto is that). |
| Browser-wide | Choosing a theme for a space never turns it on for Firefox. Two spaces (and two windows) can show two themes; switching spaces repaints only the window it happens in. |
| Uninstalled | A space whose theme is uninstalled (or gone at start, a temporary add-on for example) quietly goes back to its colour. |

How a theme becomes a space's colours (`themePalette` in `arcla.js`), from its manifest's `theme` section:

- Window gradient: the two ends of the theme's CSS gradient background when it has one (the Nova themes Sun,
  Spark, Flame, Flare), otherwise `frame` to `toolbar` laid over `frame`; when those are the same, `frame` and a
  touch darker (or lighter). Themes that are a picture (Twilight Cityscape, Moonshine Wood, Sunset Ambience) give
  their frame colour only; the picture is not drawn.
- Text: `tab_background_text` (or `textcolor`, `toolbar_text`), moved toward near-black `#15141A` or near-white
  `#FBFBFE`, whichever needs the smaller move, until it is at least 4.5:1 on both ends of the gradient. When no text
  colour reaches that (a mid-tone red), the text keeps the theme's side and the background is deepened or lightened
  just enough. Quiet text: the text 30% toward the background, at least 3.5:1.
- Dark or light: light text means a dark space (Firefox's own menus and scroll bars follow). `Arcla.isDark()` is the
  one place that answers it, for theme and colour spaces alike.
- Accent: the first of `tab_line`, `popup_highlight`, `icons_attention`, `toolbar_field_border_focus`, `icons` with at
  least 2:1 on the background; else the text colour. Selected row: white at 70% (light), the text colour at 16% (dark).
- A theme's `dark_theme` variant (Firefox uses it when the system is dark) is not used: the space shows the theme
  as its swatch does.
- Firefox's built-in Light and Dark carry no colours in their manifests; Arcla uses Firefox's own values
  (Light: `#F0F0F4` / `#F9F9FB`, text `#15141A`; Dark: `#1C1B22` / `#2B2A33`, text `#FBFBFE`).
- The result is stored with the space (`arcla.spaces`), so a restart paints at once; it is read again from the
  installed theme after start and on every theme install or uninstall.

## Folders

- A new folder starts empty, as in Arc. The folder button in the space's header (and New Folder in the sidebar's
  right-click menu) makes "New Folder" at the top of the pinned section, its name selected in a text box in place
  of the name: Enter or a click elsewhere keeps what was typed, Escape the old name. Nothing moves into it. The
  tab's own right-click item "Move to New Folder" still moves that tab into a new folder.
- A folder stays when its last tab leaves (dragged out, Remove from Folder, closed), as in Arc. It goes only when
  it is deleted (Firefox's folder menu, or Delete folder on a GitHub folder) or ungrouped.
- (How: Firefox removes a tab group with no tabs, so an empty folder holds one hidden blank tab. It is never a
  row, never selected, never counted, and comes back hidden after a restart. It goes once a real tab is in the
  folder and comes back when the last one leaves.)

## Split view (agreed 2026-12-01; drawing: `docs/firefox/19-split-view.png`)

Two pages side by side are Firefox's own split view. Arcla decides where it is in the sidebar and what it looks like.

- **Where:** making a split never pins anything by itself. It takes the place of one tab, and both tabs get that
  tab's state: above the line, below it, or in its folder. That is the tab that was dropped onto; with Firefox's
  menus, shortcut or Alt+click it is the tab on screen (with "Add Split View" on another tab, that tab).
- **Row:** 240 x 32 like any row (16 further in, and narrower, in a folder), white at 22%, corners 8. Its two tabs are
  2 in from its edges and 2 apart, 28 high, corners 6; the selected one is white at 70%. No line between them.
- **Pages:** each has its own corners (10) and edge, with the window's colour between them. The one in use has a
  2 px outline in the space's accent colour. Not in fullscreen.
- **Making one by dragging:** nearly the whole row counts (all but 3 px on the side the pointer comes from and 4 on
  the other, where a drop moves the tab). A hand is never still, so what counts is the pointer's average height,
  over about 80 ms, and not its moves sideways: once that stays within 3 px for 100 ms the row is lit and the
  dragged tab shrinks, over 120 ms, to the right half, at the pointer's height, so that both names can be read.
  300 ms after the average settles (it starts again when it travels more than 8 px) the split is shown as it will
  be, and a drop makes it. Then the pointer can be up to 6 px off the row; further off closes it. A drag
  past rows keeps travelling, so it makes none. The tab dropped onto is on the left; the dragged one is on the
  right and is selected.
- **How the split is shown (2026-12-03):** by the two rows themselves, never by something drawn in their place.
  The row under the pointer becomes the split's box, softly filled with the space's accent at 12%, and keeps its
  name in the left half; the dragged tab moves into the right half of that row, 2 in from its edges, and stays
  there. Each step takes 140 ms, eased. No outline. (Before, both rows were hidden and a picture of the split
  faded in from nothing: for some frames neither was there. Seen in frames recorded during a drag.)
- **Letting go:** the split is made in the same frame, where it was shown. Rows that have to move (the list is one
  row shorter) slide there in 180 ms. The page area fades over 220 ms from what it showed to the two pages, which
  move 20 px apart into their halves; there is never a frame without a page.
- **On the page:** a tab dragged out over the page makes a split with the page that was on screen when the drag
  began (Firefox shows a tab as soon as it is pressed; for a tab that was on screen itself, with the tab of the
  space looked at last before it). The half under the pointer is filled softly (accent at 20%, in over 160 ms,
  across to the other half in 200 ms), each half names its tab, and the tab's row in the list stays, fainter. A
  drop puts the tab in that half; the split takes the place of the other tab's row. Nothing is offered when that
  page cannot be in a split (a favorite, half of a split, a GitHub folder's row) or when several tabs are dragged.
  (Firefox makes a new window of a tab that is let go over the page. With this, that takes a drop outside the
  window, or one over a page that offers no split.)
- **Dragging a tab out of a split:** a drag that starts on one of its two tabs takes that tab out, at once: the
  other one stays where the split was, a row of its own, the rows after it slide down a row, and the page area
  fades from two pages to one. From then on it is a tab like any other: it can be dropped anywhere in the list,
  on another tab, or on the page; let go outside the window it becomes a window of its own, as any tab does. A drag
  that is given up (Esc, or let go where nothing takes it) puts the split back as it was, and so does a copy
  (dragged with Ctrl, or Option on a Mac): the copy is a tab of its own.
- **Reduced motion:** with the system's setting none of this is animated; the drags do the same.
- **While it is dragged:** the dragged tab is at the pointer in every frame, also while it is small: Firefox's
  200 ms animation for the rows that move aside is off for it. So that there is a row to hold over, a row moves
  aside only once the pointer is near its far end (in a fast drag, past its middle). Until then the place shown,
  the line and a drop all go by the place beside that row, on the side the pointer came from.
  (The drawing has the small tab a little lower, and half a second. Tried with a real mouse on 2026-12-01, that
  was too hard to hit, and it jumped.)
- **Moving:** a split is dragged whole by its edge or by the gap between its tabs (by a tab, that tab comes out:
  see above): across the line (both tabs pinned or both not), into or out of a
  folder. Pin, Move to New Folder and Remove from Folder act on both tabs.
- **Separating or closing one half:** the tabs left stay in the same place, also in the last row of a folder.
- **Not by dragging:** favorites, a GitHub folder's rows, several selected tabs, a third tab. Add to Favorites is not
  offered for a tab in a split. A GitHub folder's row put in a split by Firefox's own ways leaves its folder;
  its sign-in row cannot be put in one. A copy (Ctrl or Option held) makes no split.
- **Sizes of text:** in the default width each half has room for a short name; a wider sidebar shows more.

## Auto-archive (agreed 2026-12-02; drawing: `docs/firefox/20-auto-archive.png`)

As in Arc, tabs left alone close by themselves and go to an Archive, where they can be found and opened again.

- **What goes:** a tab below the line that has not been on screen for its space's time: 12 hours (a new space's
  default, as in Arc), 24 hours, 7 days or 30 days, chosen in the space's **…** menu under "Archive tabs after" (a
  four-part switch like Appearance, with one line of explanation under it). The time counts from the last moment the
  tab was on screen, Firefox's own `tab.lastAccessed`, which the session keeps across a restart.
- **What stays, always:** favorites, pinned rows, folders and everything in them (GitHub folders too), split views,
  the tab on screen in its window, a tab playing sound, a page that would ask before it is left (it has a
  `beforeunload` handler), and tabs that are not web pages (Settings, a new tab).
- **When:** a check every 5 minutes, one a minute after the window opens and one a minute after the computer wakes.
  The clock keeps running while the computer sleeps or Arcla is closed, as in Arc: after a weekend, Friday's tabs
  go a minute after the lid is opened.
- **Clear** sends every tab below the line to the Archive at once (split views and playing tabs too: Clear means
  all), so a Clear by mistake can be undone. Its tooltip is "Archive all unpinned tabs". A tab closed with its
  close button or Ctrl+W does not go to the Archive; Firefox's Recently Closed (Ctrl+Shift+T) has it.
- **The Archive** opens from the box button in the bottom row, `[64, 862, 28, 28]` (lit while open), or "Archived
  Tabs" in the sidebar's right-click menu. It takes the place of the space's name and rows; the pill and the
  favorites stay. Top to bottom: a back arrow and "Archive" (28 high), a search box (30 high, corners 8, the
  sidebar's glass), a two-part switch "*space name* | All spaces", then the list: day headings (Today, Yesterday,
  then the weekday and date) and 32-high rows, newest first, with the page's icon, title, and the time it was
  archived at the right (with All spaces, its space's name instead). Under the pointer a row shows a remove button
  in place of the time. Back arrow or Escape closes it.
- **Search** matches every word typed against the title and the address, as you type, across all days.
- **Opening again:** a click opens the tab at the top of today's tabs in the space on screen, selected, with its
  back and forward history, and takes it out of the Archive; the Archive closes.
- **Kept:** 30 days, at most 1,000 tabs. The file is `arcla-archive.jsonlz4` in the profile (compressed JSON, like
  Firefox's own session file), shared by all windows. Each entry: address, title, space, when, why (auto or Clear),
  container, and the tab's history of http(s) pages, without form contents, session storage or posted data.
  Icons are not stored: Firefox's icon cache gives them by address (`page-icon:`).
- **Private windows** archive nothing, write nothing and have no Archive button.

## A GitHub folder (agreed 2026-11-29; drawing: `docs/firefox/17-github-folder.png`)

Agreed by the maintainer on 2026-11-29, as drawn. A folder above the divider that fills itself with your open
pull requests, newest change first, as Arc's and Zen's live folders do.

- It reads github.com with the login already in the browser: no token, nothing to set up. The request is made the
  way Zen Browser's live folders make it (`src/zen/live-folders/ZenLiveFolder.sys.mjs` and
  `providers/GithubLiveFolder.sys.mjs`, MPL-2.0 like Firefox; Arcla's code follows them and says so): as the site
  itself, so github.com's own cookies go with it. `https://github.com/pulls?q=…` with
  `Accept: application/json,text/html`; the search is `is:pr is:open archived:false sort:updated-desc`, then
  `draft:false` when drafts are off, `-repo:owner/name` for each unticked repository, and the kinds of pull
  request OR-ed in brackets (`author:@me`, `assignee:@me`, `user-review-requested:@me`). The JSON answer's rows
  are `payload.pullsDashboardSurfaceContentRoute.results[]`; an HTML answer (the older list, which has no OR) is
  read as Zen reads it, with one search per kind. 404, or being sent to the sign-in page, means not signed in;
  any other failure leaves the folder as it was, and the next try waits 1, 2, 4 … minutes (never longer than
  the refresh interval). A private window asks with its private session's login, as its pages do.
- Each row is a tab that loads only when it is clicked, named by the pull request's title (also once loaded).
- A row's icon shows its pull request's state in GitHub's shapes (open, draft, merged, closed; drawn by Arcla as
  16 x 16 outlines) and colours: light spaces open `#116329`, draft `#57606A`, merged `#6639BA`, closed `#CF222E`;
  dark spaces open `#3FB950`, draft `#8B949E`, merged `#A371F7`, closed `#F85149`. GitHub's own light green and
  purple (`#1A7F37`, `#8250DF`) fell under 3:1 on the sky, ocean and lavender spaces, so the light values are
  GitHub's next shade darker; every value is at least 3:1 against both ends of every space colour in light and
  dark (`github.py` measures it). A space on a Firefox theme takes the light or dark set by the theme's own
  lightness; an unusual theme colour is not measured. The state comes from `isDraft` / `state` in the JSON
  answer and from the row's octicon in the HTML list. Merged and closed are only ever seen on the row on screen
  that has left the list: one search of that repository's merged pull requests tells which. The folder's own
  icon stays in the text colour; an issue row has the issue icon in the open colour.
- A pull request that changed since you last opened it gets a dot at the end of its row, and the folder shows
  how many. Opening it clears its dot. (Changed: its time of change, when GitHub gives one; otherwise it moved up
  the list past one it was below, since the list is newest change first. A pull request new to the folder counts
  as changed, except on the folder's first fill.) The row on screen and a row under the pointer show their close
  button in place of the dot.
- It refreshes every 30 minutes (5, 15, 30 or 60), and when you open the folder after longer than that.
- A pull request that is merged or closed leaves at the next refresh, unless it is the tab on screen: then it
  leaves when you move to another tab. The same goes for rows of a repository you untick.
- Right-click the folder: Assigned to me, My review requests, Created by me, Include drafts (default: the first
  three, and drafts), Repositories (every repository seen in the folder; untick to leave it out), Refresh every …,
  Refresh now, Last refreshed … ago (or "Could not refresh"), Rename (in place, as a new folder's name), Delete
  folder (Firefox asks first if a page in it has something unsaved). The folder's row is lit while the menu is
  open.
- Not signed in, the folder holds one row, "Sign in to GitHub", in the accent colour with a sign-in icon. Clicking
  it opens github.com's sign-in page in a new tab under the divider; once a page of github.com loads after that,
  the folder fills by itself.
- It belongs to its space, like any folder. Dragging a tab into it is refused: the folder is not lit as a drop
  target, and a tab let go over it lands right under it, outside (pinned, as it was let go above the divider).
  Dragging a pull request out (or Remove from Folder) keeps it as an ordinary tab, and the folder stops managing
  it while that tab is open. A row closed with its close button stays away until that pull request changes again.
- Made from the sidebar's right-click menu (right-click an empty part of the sidebar): New Tab, New Folder, New
  GitHub folder > Pull requests / Issues assigned to me, New Space. (The menu also has Archived Tabs, Sync, Links
  in pinned tabs and favorites, which is Peek's setting, Import from Arc, Export Spaces and Import Spaces.) This menu takes the place of Firefox's own menu
  on an empty part of the tab list (its Reopen Closed Tab stays on Ctrl+Shift+T). "Issues assigned to me" is the same folder
  over `https://github.com/issues/assigned` (`is:issue is:open archived:false sort:updated-desc assignee:@me`,
  HTML only), with an issue icon and no pull-request options in its menu.
- What is stored: the folder's options, repositories, last refresh and what was last seen of each row in the
  preference `arcla.github.folders`, by the tab group's id (which the session keeps); each row's tab carries its
  pull request's id in the session. The site is the preference `arcla.github.base` (default
  `https://github.com`; the tests point it at a local fake).
- Not built: Arc's own habit of making a GitHub folder by itself the first time a pull request is opened.

## Import from Arc (agreed 2026-12-02; drawing: `docs/firefox/20-arc-import.png`)

For people moving from Arc, which stops working on 22 December 2026. Arc is only read, never changed.

- **Where it is offered:** the first window of a new Arcla (a profile that has never saved its spaces), when Arc is
  on the computer: a sheet over the window, "Moving from Arc?", with Not now and Import from Arc…. It is offered
  once (preference `arcla.arc.offer`). Later: "Import from Arc…" at the bottom of the sidebar's right-click menu,
  greyed with "(Arc not found)" when there is no Arc.
- **Choosing:** a sheet lists Arc's spaces (Arc's colour, emoji, name, and how many pinned tabs, folders and splits),
  Favourites, Today's unpinned tabs (off), and from Arc's browser data History, Saved passwords (Windows and macOS)
  and Stay signed in to sites (cookies). Everything else is ticked.
- **Importing:** a progress bar and one line per step, ticked off as it finishes (Spaces and tabs, History,
  Passwords, Cookies); Stop keeps what was done. Then the result: what came over, plainly what did not and why
  (Arc still open for cookies, Arc's own cookie lock, a macOS keychain refusal), how many things only Arc can open
  stayed there, and Show my spaces.
- **What becomes what:** a space keeps its name and emoji (Arc's built-in icons become the nearest emoji); its
  colour becomes the nearest of Arcla's eight (graphite for greys) and a dark Arc theme makes its Appearance Dark.
  Pinned tabs are pinned rows in Arc's order, unloaded until clicked, with Arc's names and site icons. Folders are
  folders, closed; a folder inside a folder becomes its own folder ("Reading › Later") right after it. A split of
  two is a split; of three or four, the first two and the rest as rows below. Favourites of every Arc profile are
  Arcla's favourites, once each. Arc has no bookmarks of its own (its pinned tabs are them), so there is no
  bookmarks step. A new Arcla's empty starting space goes when the import brings spaces.
- **Arc profiles:** history, passwords, cookies and site icons come from the Arc profiles the chosen spaces and
  favourites use.
- **A second import:** a sheet says when Arc was imported and what importing again does; then the same choice, with
  counts of what is new and History unticked. Only what is new in Arc comes over: new spaces, and new tabs, folders,
  splits and favourites in the spaces still here. What was imported and then closed, moved or deleted in Arcla is
  left alone. Passwords and cookies already in Arcla are kept as they are.
- **When something is in the way:** a sidebar file Arcla cannot read: a sheet says so and offers to import the
  rest. No Arc: a sheet says so.
- **How:** `arcla-arc.sys.mjs` reads Arc (`StorableSidebar.json` as Firefox's own Arc importer of Firefox 162 reads
  it), points Firefox's Chromium importer at Arc's folder for history and passwords, and reads cookies and site
  icons itself (Firefox does not import cookies from Chromium browsers); `arcla.js` builds the sidebar. What was
  imported is kept in `arcla-arc-import.json` in the profile. The preference `arcla.arc.folder` names another
  folder laid out like Arc's (the tests use it).
## Spaces file: Export Spaces and Import Spaces (issue #88)

Every space and what is pinned in it, saved to one file that the person keeps: a backup, a way to move to a new
computer without a Mozilla account, and a way to leave Arcla.

- **Where:** "Export Spaces…" and "Import Spaces…" at the bottom of the sidebar's right-click menu, under Import
  from Arc.
- **Export:** Firefox's save dialog, in Documents, with the name `Arcla Spaces 2026-12-05.json` (today's date).
  Then a sheet says what was written ("3 spaces, 11 pinned tabs, 2 folders, 2 split views, 2 favourites"), the
  file's name, and that it holds addresses and names only.
- **Import:** Firefox's open dialog. Then, before anything changes, a sheet shows the file's name, each space (its
  colour, icon, name, and how many pinned tabs, folders and splits), how many favourites, that the spaces are added
  beside the ones there and nothing is replaced or deleted, that spaces with their own logins start signed out
  (the file has no cookies or passwords), and how many things in the file could not be read and will be left out.
  Cancel / Import. Then what came over, and Show my spaces.
- **What becomes what:** each space is a new space, after the ones there, with its name, icon, colour or theme,
  Appearance, archive time and AI panel choice. A name already in use gets a number: "Work (2)". Logins: "own"
  gets a new, empty set of logins; "firefox" gets Firefox's own; a space that shared another space's logins in the
  file shares that space's (the new one) here. Pinned rows, folders (with their colour, open or closed) and splits
  come in the file's order, unloaded until clicked. A favourite comes with the logins of the space it had them
  from; one whose address is already a favourite is not added again. A new Arcla's empty starting space goes, as
  after Import from Arc. Importing the same file twice gives numbered copies; nothing that was there changes.
- **A file that cannot be imported** (not JSON, not an Arcla Spaces file, from a newer Arcla, larger than 20 MB,
  or with nothing readable in it): a sheet says which, and "Nothing was changed." A file that is partly broken is
  imported as far as it is sound: an item with an address that is not `http` or `https`, of a kind Arcla does not
  know or not an object is left out and counted; a split with one good tab becomes a row; an unknown colour
  becomes lavender, an unknown folder colour grey, a `shareWith` that names no earlier space "own".
- **How:** `arcla-spaces-file.sys.mjs` writes and reads the format. What is written is the picture of the window
  that Sync makes (`syncProject`): only web pages, no GitHub folders, nothing below the line. What is read is built
  by Import from Arc's `buildFromArc`, so spaces, rows, folders and splits are made in one place.
  A tab not loaded since a restart is written with the address its session keeps.
- **Limits:** the file has the pinned rows of the window it is exported from (each window has its own tabs; the
  spaces are the same in all). A favourite whose address is already a favourite here, with any logins, is not
  added again.

### The format (version 1)

One UTF-8 JSON file. Other browsers may read and write it; Arcla refuses a `version` higher than it knows.

```json
{
  "format": "arcla-spaces",
  "version": 1,
  "exported": "2026-12-05T09:30:00.000Z",
  "app": "Arcla 0.1.5",
  "spaces": [
    {
      "name": "Work",
      "icon": "💼",
      "color": "sky",
      "appearance": "dark",
      "theme": null,
      "logins": "own",
      "archiveAfterHours": 24,
      "aiPanel": "",
      "pinned": [
        { "type": "tab", "url": "https://example.com/plan", "title": "Plan" },
        { "type": "folder", "name": "Docs", "color": "blue", "collapsed": true,
          "items": [{ "type": "tab", "url": "https://example.com/spec", "title": "Spec" }] },
        { "type": "split", "tabs": [{ "type": "tab", "url": "https://example.com/a", "title": "A" },
                                    { "type": "tab", "url": "https://example.com/b", "title": "B" }] }
      ]
    }
  ],
  "favorites": [{ "url": "https://example.com/mail", "title": "Mail", "space": 0 }]
}
```

- `spaces`: in the switcher's order. `name` (up to 40 letters), `icon` (an emoji, or ""), `color` (one of
  `lavender`, `rose`, `peach`, `sand`, `mint`, `sky`, `ocean`, `graphite`), `appearance` (`auto`, `light`,
  `dark`), `theme` (a Firefox theme as Arcla shows it: `{ id, name, palette: { bg1, bg2, fg, muted, accent,
  active } }` with `rgb()` colours, or null; used only while that theme is installed), `logins` (`"own"`,
  `"firefox"`, or `{ "shareWith": i }`, the index of an earlier space), `archiveAfterHours` (12, 24, 168 or 720),
  `aiPanel` (the provider's key, `"none"` or `""`).
- `pinned`: the rows above the line, top to bottom. A row is a `tab` or a `split` (two tabs). A `folder` has
  `name`, `color` (one of Firefox's tab group colours: `blue`, `purple`, `cyan`, `orange`, `yellow`, `pink`,
  `green`, `red`, `grey`), `collapsed` and `items` (its rows).
- `favorites`: in order; `space` is the index of the space whose logins it has, or null.
- `url`: `http` or `https` only. `title`: the tab's name when it was exported.
- **Not in the file:** cookies, passwords, history, site data, GitHub folders, tabs below the line, the
  Archive. A space with its own logins starts signed out after an import. (An address is kept whole, as a
  bookmark keeps it: whatever a site put in it stays in it.)
- **Security:** a file is untrusted. Only `http` and `https` addresses are opened, unloaded and with no rights
  of their own (a null principal, as Import from Arc); names, icons and titles are shown as text; colours,
  themes and settings are checked against what Arcla has; nothing changes until Import is clicked.

## Logins per space (agreed 2026-12-02; drawing: `docs/firefox/21-space-logins.png`)

Each space's cookies and site storage are kept apart, as Arc's profiles do, with a Firefox container (contextual
identity). History, bookmarks, passwords saved in Firefox, downloads and extensions stay shared by all spaces.

- **Space menu:** a "Logins" row under Look, shown when there is more than one space: a two-part switch
  "Own | Shared" drawn like Look. Shared lists the other spaces, one 32 high row each (the space's colour as a
  10 px dot, its name, a tick on the spaces whose logins it uses); choosing Shared alone changes nothing until a
  space is picked. A quiet note below says what it means ("Sites in this space have their own cookies and
  sign-ins. History and bookmarks are shared by all spaces." / "Signed in wherever Work is."), and, after a
  change, how many open tabs were reloaded.
- **A new space** has its own logins: it starts signed out everywhere. Its menu opens as before, on Own.
- **After the update:** spaces made before keep Firefox's own logins (container 0), all together; nobody is
  signed out. The first space on a new profile has Firefox's own logins too.
- **Changing a space's logins** reopens its open tabs in place: same address and back history, same pinned row,
  folder and split, the one on screen stays on screen; tabs not on screen load when they are clicked. Going back to
  Own finds the logins the space had before (they are kept while it shares another space's).
- **Favorites follow the logins:** a space shows the favorites made with its logins, so spaces that share logins
  share favorites, and a space with its own has its own row. While a space shares another's logins, the favorites
  of its own wait with them and come back when it goes back to Own. Bringing up a favorite of other logins (Ctrl+Tab)
  goes to a space that has them.
- **Move to Space** (a tab's right-click menu, not for favorites or a GitHub folder's rows): the tab goes to the
  top of the other space's unpinned tabs, out of any folder; with other logins there it opens again with those.
  Arcla stays on the space it is on.
- **Deleting a space** whose logins no other space uses asks first ("Delete "Work"? Its tabs move to Personal and
  open with Personal's logins. Work's cookies and sign-ins are deleted.", Cancel / Delete Space); otherwise it is
  deleted as before. Firefox's own logins are never deleted.
- **What decides a tab's logins:** a tab opened without a container named (New Tab, the command bar, an address
  from another program, Firefox's Add Split View, a new window's first tab) gets its space's; a link opened from a
  page gets the page's (Firefox's own rule); a restored tab keeps its own. A GitHub folder fetches and opens its
  rows with its space's logins.
- Firefox's own signs of containers (the coloured line on a tab, the container's name in the address bar) are not
  shown: the space says whose logins they are. Firefox's "Container Tabs" setting is off and locked
  (`privacy.userContext.enabled`): turning it off after it was on would close every container tab and delete the
  containers' cookies. The containers are named after their spaces.
- Deleting a space also deletes the logins it kept for Own while it shared another space's, without asking: no
  space was using them.
- **Import from Arc:** spaces made by the import have Firefox's own logins, where the imported cookies go, so
  they stay signed in as in Arc. Their tabs open with their space's logins, whichever space is on screen.

## Sync (agreed 2026-12-02; drawing: `docs/firefox/22-sync.png`)

Spaces, pinned tabs, folders and favorites follow you to your other computers, as in Arc. Through Firefox Sync:
sign in with a Mozilla account as in Firefox; Arcla runs no server.

- **Turning it on:** Settings › Sync, then Firefox's own "Choose what to sync" dialog, which gets one more line at
  the end: "Spaces and pinned tabs". On unless turned off there; like Firefox's own lines, unticking it on one
  computer turns it off on all of them.
- **Where it shows:** the sidebar's right-click menu ends with two items after a line. Signed in: "Synced 2 minutes
  ago" (greyed, "Syncing…" while it runs) and "Sync Now". Signed out: "Spaces are not synced" and "Turn On Sync…",
  which opens Settings › Sync. Signed in with the line turned off: "Spaces are not synced" and "Sync Settings…". No
  other new interface: no dialogs.
- **Synced:** each space (name, icon, colour, light or dark, theme, place among the spaces), each folder (name,
  colour, open or closed, place), each pinned tab (address, title, space, folder, place, split with which other one)
  and each favorite (address, title, place, and a space whose logins it has). Only web pages (http and https): a pinned tab on another kind of page
  keeps the address it last had.
- **Not synced:** tabs below the line (Firefox's own Open tabs lists them), GitHub folders, private windows, which
  space a window shows. With more than one window, only the first window's pinned tabs and folders (the window
  opened first that is still open); when it closes, the next one takes over and gets everything again.
- **First sync on a computer that has its own spaces:** nothing is replaced. A space with the same name as one
  from the other computer becomes that space, with the pinned tabs of both; so does a folder of the same name in
  it, and a pinned tab or favorite of the same address. Where they differ (a colour), the other computer's wins.
- **Changes on both computers** merge item by item. If the same item changed on both, the change synced later wins
  (Firefox Sync's own rule). Arcla asks Firefox Sync to sync a couple of seconds after a change.
- **Nothing that is open closes.** A pinned tab or favorite deleted or unpinned elsewhere moves below the line here
  if its page is loaded (a favorite becomes a tab of the space on screen); one that was never opened here closes.
  A pinned tab whose page is loaded here keeps its page when the other computer's address changes; one not loaded
  takes the new address. A space deleted elsewhere: what is left of it here joins the space next to it.
- **New pinned tabs from elsewhere** wait to load until they are shown.
- **Logins per space** stay on each computer: which spaces have their own logins and which share is not synced,
  nor are cookies. A space that comes from another computer starts with Firefox's own logins, as after the update.
  A favorite comes with the logins of the space it names; a pinned tab with those of its space. A tab given a
  space with other logins by a change from elsewhere (a pinned tab moved, a space deleted) opens again with that
  space's logins, in place, as Move to Space does. A favorite waiting with a space's own logins (while that space
  shares another's) stays waiting. A space deleted elsewhere does not delete its logins here.
- How: a Sync engine of Arcla's own ("arcla"), one encrypted record per item, as Zen does for its spaces. What
  changed is found by comparing the window with what was last synced (`arcla-sync.json` in the profile). Each
  tab's id is kept in its session (`arcla-sync-id`); a folder's is its tab group's id.

## Peek (agreed 2026-12-02; drawing: `docs/firefox/20-peek.png`)

A link opened in Peek floats over the page it came from, as in Arc, instead of opening a new window or tab.

- **Opens:** Shift+click on a link in a page (Firefox would open a new window). In a favorite or a pinned row (or a
  row in a folder), a plain click on a link to another site (another host; `www.` does not count), and a link
  such a page sends to a new tab when it leads elsewhere; a link to the same site opens as before. (A window such a
  page opens and keeps hold of, `window.open` without `noopener`, opens in Peek even on the same site: Firefox
  only says where it goes after it is open.) Firefox's own
  "link preview" (an AI summary card on a long press) is a different thing and stays as it is.
- **The setting** (issue #65): the sidebar's right-click menu has **Links in pinned tabs and favorites**, with
  **Open in Peek** (the default) and **Open in a new tab** (the pref `arcla.peek.pinnedLinks`, true or false).
  On "a new tab" those links open a tab, brought up, at the top of the list below the line, where new tabs go.
  Whatever it says: Shift+click opens a Peek, and Ctrl+click (Cmd on a Mac) and a middle click open a tab at the
  top of the list, never a Peek.
- **Card:** 56 in from the page's left and right, 28 from its top and bottom (`[312, 64, 1064, 800]` in a
  1440 x 900 window, with the page at `[256, 36, 1176, 856]`), corners 12, one large soft shadow. A bar 36 high in
  the space's colours (`--arcla-bg1` to `--arcla-bg2` across), then the page. On the bar: the site's icon and host
  (12 px), the rest of the address in quiet text, and three buttons 28 x 28, corners 6, white at 62% (12% in dark)
  under the pointer: **Open in split view**, **Open as tab**, **Close**. No split button over a favorite.
- **Behind it:** a still picture of the page it opened over, under black at 32% (50% in a dark space). The tab it
  opened over stays lit in the sidebar, with a 1.5 px dashed outline in the accent colour; the Peek is not listed.
  Nothing else in the sidebar changes: every row, the line with Clear, New Tab, the address pill and the
  favorites stay where they are (issue #63). The address pill shows the Peek's address.
- **Moves:** opening, the card grows from 94% at its top middle and fades in, 180 ms, as the page behind dims in
  150 ms; closing, the reverse in 140 ms. Kept as a tab, the page grows from the card to the whole page in 200 ms.
- **Closes:** Esc (unless the page uses that Esc itself, to close a box of its own), a click on the dimmed page,
  the close button, Ctrl+W, or picking another tab. Nothing is left in the sidebar.
- **Inside it:** links open inside it, with Back and Forward. Shift+click there opens a new Peek in its place,
  over the same tab. A link it sends to a new tab opens one, and the Peek closes.
- **Open as tab** (or Ctrl+Enter, when the page does not mark that key as used; a page that sends a message on
  Ctrl+Enter without doing so keeps the Peek too): the same page, not loaded again, becomes a row right under the
  tab it was over, in its place (pinned, in its folder, or below the line); over a split view, right after the
  split; over a favorite, at the top of the list below the line.
  **Open in split view:** that tab on the left and the Peek on the right, as one split in that tab's place.
- A Peek open when Arcla quits comes back as an ordinary tab.

## AI panel (agreed and built 2026-12-02; look B chosen 2026-12-02, issue #46; first drawing: `docs/firefox/23-ai-panel.png`, as built: `docs/firefox/themes/ai-panel.png` and `ai-panel-dark.png`)

The provider's own chat site (claude.ai, chatgpt.com, gemini.google.com, copilot.microsoft.com, chat.mistral.ai) in
a panel beside the page, on the person's own account. They sign in once on the provider's page; Arcla never sees,
fills in or stores a password. Signing in to a Claude, ChatGPT or Gemini plan from a third-party app to call the
models directly is not offered to apps like Arcla, which is why the panel is the provider's own site. API keys are
optional, separate billing, and never asked for (see "Later").

**What Firefox 161 already has** (`browser/components/genai`, prefs `browser.ml.chat.*`), and what Arcla takes from
it. Firefox's chatbot lives in Firefox's sidebar, which in Arcla is the tab list, so Arcla has its own panel and
reuses Firefox's parts underneath:

| Firefox 161 | Arcla |
|---|---|
| `chat.html`: a remote `<browser>` loading the provider's page, with a provider `<select>`, a ⋯ menu and a Summarize button in its footer; shown in Firefox's sidebar | Arcla's own right-side card with a remote `<browser>` per space (so each can have the space's container): Arcla's header, and Arcla's start screen before the first question. |
| `GenAI.chatProviders`: Claude, ChatGPT, Copilot, Gemini, HuggingChat, Le Chat, localhost, Scout; `browser.ml.chat.provider` | Their addresses, icons, prompt limits and ways of taking a prompt, for Claude, ChatGPT, Gemini, Copilot and Le Chat; the provider is stored with each space (below). |
| Context menu "Ask an AI chatbot" with prompts from `browser.ml.chat.prompts.*` (summarize, explain, quiz, proofread); tab menu "Summarize page" | Arcla's four items at the top of the page menu (below), in place of Firefox's, which is hidden. |
| Selection shortcut: a small button over selected text (`browser.ml.chat.shortcuts`), opening a prompt list | Firefox's detection of the selection, shown as an Arcla popover with Explain, Ask…, Copy and ⋯ (Don't show this popup, pref `arcla.ai.selectionPopup`). |
| Summarize sends "summarize the webpage at <url>" | Sends the page's readable text instead (below). |
| Auto-submit into the provider's box (`GenAIChild` `AutoSubmit`) for Claude and ChatGPT; Gemini's prompt header; `?q=` for Copilot and Le Chat | Used for every ask. Ask… sends the page or selection with "read it, then answer my questions about it", so the provider is ready for the question. |
| Shortcut Ctrl+Alt+X (Ctrl+X on macOS) toggles the chatbot sidebar | Toggles the panel. |

**Panel** (look B, chosen from three drawn for issue #46). A card docked on the right: corners 16, a soft two-layer
shadow in a very dark shade of the accent (in dark spaces a 1px border and a deeper black shadow; a hairline border
where the space is nearly as pale as the card), 8 from the page and from the window's right and bottom edges, top
aligned with the page. 400 wide in a 1440 window; its left edge drags from 320 to 640, kept (pref `arcla.ai.width`).
The page narrows; nothing is covered, so the page and the answer can be read together. Header: a pill with the
provider's round logo, its name, the space's name (whose login it is) and a chevron (menu: other providers, No AI in
this space); on the right New chat, Open in a tab, Close. Colours follow the space: the card is light or dark with
it, and its accent (the space's colour, or its Firefox theme's own, the first real colour among the theme's tab line,
highlights and icons) fills the send button, draws the suggestions' icons, and tints the sparkle tile and the selected
chip. Everything is worked out from the accent, nothing per theme: the fill is deepened or lightened until it shows
on the card (3:1), the arrow on it is white or a near-black shade of it, whichever reads, and the tint's text is a
shade of the accent at 4.5:1. A part the accent cannot make readable stays neutral grey. `ai.py` checks the ratios
in light, dark and theme spaces.

**Start screen** (Arcla's, before the first question of a chat): a sparkle tile, "Ask about" and the page's title in
a serif face, then **Summarize this page**, **The key facts, in three bullets** and **What should I know about it?**.
At the bottom a box, "Ask <provider> anything…", with two chips, **This page** (on) and **Selection** (the text last
selected in the tab), and a round send button in the space's accent; under it "Your own <provider> account · Arcla
never sees your password". On a tab that is not a web page it says "Ask <provider>" and offers only the box. The
first question goes to the provider the same way every ask does (below); from then on the conversation is the
provider's own page under Arcla's header, with the provider's own box for follow-ups, and New chat brings the start
screen back. Arcla does not type follow-ups into the provider's page: that would work only where Firefox's
auto-submit knows the page (Claude, ChatGPT) and would break when a provider changes its site. The provider's page
loads behind the start screen; if it goes to a sign-in page or another site, the start screen gives way so the person
can sign in. The right-click menu, the selection popup and the command bar go straight to the provider's page.
The panel stays open across the space's tabs
with the same conversation; closing it keeps the conversation for next time. Light or dark follows the space, for
the bar and for the provider's page (its `prefersColorSchemeOverride`, as for tabs). Not shown in fullscreen, and
not in private windows. Open or closed is kept across a restart.

**Opening it.** A sparkle button in the sidebar's top row (left of the sidebar button; right of it on macOS, where
the window buttons are on the left, and when the sidebar is hidden), Ctrl+Alt+X (Ctrl+X on macOS), or the command
bar: typing `ask …` offers "Ask <provider>: …" just below the first result (Firefox lets only its own results take
the first place), which opens the panel and sends the question; typing the start of "Summarize this page" or "Ask
about this page" offers those, and they act on the tab that was on screen.

**First run** (drawing 2): the first time the panel opens in a space, a list of providers with their addresses, and
one line: "You sign in on their page; Arcla never sees your password." Picking one loads its page; if not signed in,
the provider's own sign-in page shows (drawing 2a), with its address and padlock in a strip under the top bar while
it is on a sign-in page or any page not on the provider's own site. Arcla does nothing on that page.

**Asking.**
- Right-click on a page: **Ask about this page**, **Summarize page**; with text selected, **Explain selection** and
  **Ask about selection…** first. Firefox's own items stay below them.
- The popup over selected text: Explain, Ask…, Copy, ⋯ (Don't show this popup).
- Everything sends at once. Ask… sends the page or selection asking the provider to read it, and the question is
  typed in the provider's own box next.
- "This page" means the page's readable text (from Firefox's `PageExtractor`, which also feeds its own page summaries),
  trimmed to the provider's limit (`maxLength`), with its title and address. So pages behind a login work too.
  Nothing is sent until one of these is clicked; Firefox's own pages, `file:` pages and private windows offer none
  of these items.

**Spaces** (drawing 5 and 1c). Each space has, in its space menu (… → edit), an **AI panel** choice (Choose when first opened,
any provider, or None, which hides the button, panel and menu items in that space). The panel's `<browser>` gets the
space's container (`usercontextid`, from the space-logins work), so each space keeps its own login to the provider:
a personal Claude in Personal and a work ChatGPT in Work. Switching spaces switches the panel: provider, login,
conversation, open or closed. Spaces without a container share the default login. Stored with the space
(`arcla.spaces`), not in `browser.ml.chat.provider`.

**Safety.** No passwords, tokens or keys are asked for, read or stored. The panel's page is an ordinary remote
content browser with the provider's own origin; Arcla only loads the provider's start address and uses Firefox's
`AutoSubmit` to put a prompt in the box. The page text is sent only on a click, only to the panel on screen.

**Tests:** `firefox/test/ai.py` with local stand-in pages for the providers (no real AI site):
panel opens and closes by button, shortcut and command bar; sizes as above; first-run list; Summarize and Explain
deliver the right text to the stand-in; the selection popup and menu items; two spaces with different providers
and containers; no AI in a space; a private window; a restart.

**Later (outline only, not in this build).**
- Tab tidying on the PC: a small local model (Firefox's own on-device ML, which names tab groups today) to rename
  tabs, group today's tabs into folders and suggest what to archive. Nothing leaves the PC; off until turned on.
- Optional API key, per space, separate billing: things the chat site cannot do (AI answers in the command bar,
  a bigger model for tidying). Never asked for; Arcla works fully without one; kept in Firefox's password store.

## Mini player (issue #83)

When a tab plays sound and is no longer on screen (you went to another tab or space), a card at the
bottom of the sidebar plays the part of the tab, as in Arc:

```
  ┌──────────────────────────────┐   8 from the sidebar's sides, 8 above what is below it
  │ ┌──┐ Test song               │   picture 32 x 32, corners 6: the page's artwork, else its icon
  │ └──┘ Arcla · 127.0.0.1       │   title 12 semibold; artist, then the site, quiet 11
  │      ⏮   ⏸   ⏭   🔊        │   28 x 28 buttons, centred; ⏮ ⏭ only when the page has them
  └──────────────────────────────┘   white at 36% (as the update card), corners 10
  ┌ Update ready ─────────────────┐   the update card, when there is one, stays where it was
  ● ● ●                             the bottom row: menu, Archive, space dots, new space
```

- **Stacking:** the player, the update card and the bottom row are three boxes one above the other at the
  bottom of the sidebar, in that order; none is drawn over another. The update card stays right above the
  space dots, where people know it; the player goes above it and the tab list gets shorter by its height.
- **Which tab:** a tab whose media Firefox can control (`browsingContext.mediaController.isActive`) and that is
  not on screen: not the selected tab, not the other half of a split on screen, and not the page a Peek is
  open over. Of two such tabs, the one
  that started playing last. It stays while paused, and goes when Firefox's controller is no longer active
  (the media ended, the page went away, the tab closed) or when you come back to the tab.
- **What it does:** a click on the card (not on a button) selects the tab, in its own space; its picture and
  title are a button, so the keyboard reaches it too. Play/pause, previous
  and next go through Firefox's media controller (`play()`, `pause("user")`, `prevTrack()`, `nextTrack()`),
  the same way media keys do, so a page with a Media Session gets its own handlers. Mute is the tab's own
  (`toggleMuteAudio`), so the tab's speaker icon agrees. Arcla never runs anything in the page.
- **Artwork:** the Media Session's largest picture (http, https or data), else the tab's icon. Arcla fetches it
  without cookies or sign-ins (a principal of no site, in the tab's own container), so no page can send a
  request with a site's cookies through it; it reads at most 1 MB and cuts the load off past that or when
  another picture is wanted, and shows it only if it is an image. A picture on this computer or the local
  network (127.x, 10.x, 192.168.x, ...) is fetched only for a page on that same address.
- **Picture-in-Picture:** Arcla moves a playing video to Picture-in-Picture when you leave its tab. Then the
  video already has its own small window with its own buttons, and a second player would repeat it: a tab whose
  video is in Picture-in-Picture (Firefox's `pictureinpicture` on the tab) has no mini player. Sound, and a video
  that did not go to Picture-in-Picture (too short, muted, or the setting off), get the mini player. The player
  waits 400 ms after you leave a tab before it shows, so it does not flash up while a video opens its window.
- Private windows too; a window's player shows only its own tabs. Not with the sidebar hidden.

## Little Arcla and links from other apps (issues #81, #82)

Arc's Little Arc and Air Traffic Control. A link that comes from another app (a mail, a chat, a document: Windows
or macOS hands it to Arcla when Arcla is the default browser, or an app opens it with Arcla) goes where its site's
rule says, or by default to **Little Arcla**: a small window of its own, without the sidebar. Links clicked inside
Arcla are not affected.

- **Little Arcla:** a window 900 x 640, centred on the screen, with the system's own title bar. Under it a bar 36
  high in the colours of the space on screen (`--arcla-bg1` to `--arcla-bg2` across): the page's icon, its address
  in a box (click to edit it, Enter goes there), and on the right a button **Open in Work** (the space on screen in
  the main window) with a **▾** beside it listing every space. Then the page, nothing else: no tabs, no sidebar.
  The button moves the page into that space as an ordinary tab, the first row under New Tab, selected, without
  loading it again (into a space with other logins it opens again there, as Move to Space does), and the small
  window closes. Closing the small window closes the page. A link the page opens in a new tab goes to the main
  window as a tab, as from any popup. One open at quit comes back as a Little Arcla.
- **Quick search:** `Ctrl+Alt+N` (`⌘⌥N` on macOS, as in Arc; Firefox uses neither) opens an empty Little Arcla with
  the cursor in its address box: type an address or a search, Enter.
- **Rules** (the sidebar's right-click menu, **Links from other apps**):
  - **Open in Little Arcla** (the default) or **Open in the current space**: where a link goes when no rule
    matches.
  - One line per rule, `site → place`, each with a submenu: Little Arcla, each space (the one chosen is ticked),
    and **Remove**.
  - **Send github.com to** (the site of the page on screen) with the same choices, and **Add a Site…**, which asks
    for a site (`github.com`, or with a path: `github.com/mozilla`) and sends it to the current space; change it
    from its line.
  - A rule for `github.com` covers its subdomains (`gist.github.com`) and `www.`; with a path, the addresses under
    that path. The most specific rule wins. A rule whose space was deleted is ignored (the default applies) and
    shows as `site → (deleted space)`.
  - A link sent to a space opens as an ordinary tab there, the first row under New Tab, and the window shows that
    space. Only web addresses (http, https) are routed; files and other kinds of link open as before.
- **Stored** in two preferences: `arcla.links.rules` (JSON: `[{"site": "github.com/mozilla", "to": "<space id>"
  or "little"}]`) and `arcla.links.default` (`"space"`; unset means Little Arcla). Both follow Firefox Sync's
  **Settings** line (`services.sync.prefs.sync.*`), not the "Spaces and pinned tabs" one. A rule names its space by
  id, so on another computer it finds the space once spaces have synced; until then the default applies there.
- **Started by a link** (Arcla was not running, or no main window was open): the main window opens as usual, with
  its spaces; Firefox puts the link in its first tab, and once the session is back that tab moves where the rule
  says (into a Little Arcla or a space), without loading again (into a space with other logins it opens anew
  there). The page shows in the main window for that moment.
- How: Firefox hands a link from another app to its top main window through `browserDOMWindow.openURI` with
  `OPEN_EXTERNAL` (its class wrapped once, as for Peek); a link that opens a main window comes as that window's
  arguments. Little Arcla is a Firefox popup window (no toolbar), so Firefox keeps it out of the main window's
  tabs and sends its new tabs to the main window; a tab moves into one as when a tab is dragged out of a window.

## Boosts (issue #85; as built: `docs/firefox/25-boosts-card.png`, `25-boosts-zap.png`)

As in Arc: a site can be changed for yourself, and the change comes back on every visit.

```
  ┌ example.com          ⚡ ┐   the pill: ⚡ on hover for any web page; always there, in the space's accent,
                                when the site has Boosts that are on (the indicator)
  ┌─────────────────────────────┐  the Boosts card under the pill, 300 wide (as the space menu)
  │ Boosts · example.com   [On] │  On/Off: all of the site's Boosts at once
  │ [ ⚡ Zap something ]         │
  │ ZAPPED                      │
  │ div.banner > p        ↺     │  each zap's selector; ↺ brings it back
  │ FONT  Page · Sans · Serif · Mono · Rounded
  │ TINT  ○ ● ● ● ● ● ● ●       │  none, then Arcla's colours
  │ CSS                         │
  │ ┌─────────────────────────┐ │  applied as you type
  │ └─────────────────────────┘ │
  │ Remove all Boosts           │
  └─────────────────────────────┘
```

- **Where:** the ⚡ in the address pill, and **Boost This Site…** in the sidebar's right-click menu. Only for http and
  https pages; not in private windows (a Boost would keep the site's name in the profile). Boosts made in a
  normal window are applied in private windows too.
- **Zap:** the card closes and a bar over the page says what to do. Hovering outlines an element; a click removes it
  and is saved; `Esc` or **Done** ends it. Arcla stops each click from reaching the page while zapping (a page that listens for clicks before Arcla does
  may still see one). Only real clicks count, not events a page makes. A zap is saved as a CSS selector (an id if it has a stable one, else a short path of tags
  and classes), never the page's text.
- **Font and tint:** a font family for the whole page (code and icons keep theirs) and a tint drawn over the page in
  one of Arcla's colours. Both are CSS, made by Arcla.
- **CSS:** the site's own CSS, applied live. Every rule is made `!important`, so it wins over the site's, as in Arc.
- **Which pages:** a Boost belongs to an origin (scheme, host and port): one made on `mail.example.com` is not
  applied on `example.com` or `www.example.com`, and an `https` one not on `http`. It is applied to every page of
  that origin, also when one is a frame inside another site's page; never to `about:` pages, Arcla's own pages,
  extensions' pages, files or other sites.
- **How:** all Boosts are one user stylesheet (Firefox's stylesheet service) with one
  `@-moz-document url-prefix("origin/")` block per site. Zaps are `selector { display: none !important }`. Every
  piece is parsed first and kept only as the rules it turned into: anything that is not a style rule (or `@media`,
  `@supports`, `@layer`, `@container`, `@keyframes`, `@font-face`) is dropped, so a site's CSS cannot reach out of
  its block, import another sheet or name other sites. Arcla runs nothing in pages except while zapping, when a
  small window actor (`arcla-boosts-child.sys.mjs`) outlines and picks elements.
- **Stored:** in the profile, `arcla-boosts.json`. Boosts do not follow Sync: they stay on each computer (a site's
  CSS from another computer would be applied without being seen here first). Not imported from Arc.
- **Custom JavaScript: not built.** Arc had it. Running your own code in a site's pages needs an isolated script world
  per page, as add-ons have, and code that runs on every visit to, say, a bank is a risk that CSS is not. Add-ons
  such as Violentmonkey do this already, in Firefox's add-on sandbox. Left out (README, "Not built yet").

## Firefox's own promos and onboarding: none (issue #64)

Firefox advertises its features and Mozilla's products over the window, in Firefox's words: feature callouts
("Split view: a better way to multitask. Right-click this tab and choose Add Split View", next to a tab row),
recommendation doorhangers (CFR), spotlights, infobars, what's-new, onboarding and "make this your default
browser". Arcla shows none of them. They are turned off by default preferences
(`firefox/branding/arcla/pref/firefox-branding.js`, which a preview copy takes its preferences from too):

- Firefox's messaging system (ASRouter) draws all of the above from four sources, each a JSON preference
  `browser.newtabpage.activity-stream.asrouter.providers.NAME` with `"enabled"`: `onboarding` (the messages inside
  Firefox, among them "pin Firefox to your taskbar" and "set as default"), `cfr` and `message-groups` (lists it
  fetches), `messaging-experiments` (messages that come with experiments). All four are set to `"enabled":false`,
  so it has no message to show. The callout in issue #64 is not in Firefox's files: it comes from a fetched list.
- `browser.newtabpage.activity-stream.asrouter.userprefs.cfr.addons` and `.cfr.features` false (the two
  "Recommend ... as you browse" boxes in Firefox's settings), `messaging-system.askForFeedback` false.
- `browser.vpn_promo.enabled`, `browser.promo.pin.enabled`, `browser.promo.relay.enabled`,
  `browser.preferences.moreFromMozilla` and `browser.uitour.enabled` false.
- `browser.shell.checkDefaultBrowser` false (the button in Settings > General stays) and
  `browser.startup.upgradeDialog.enabled` false; `browser.aboutwelcome.enabled` and the pages after a first
  start or an update (`startup.homepage_welcome_url`, `startup.homepage_override_url`) were already off, as was
  `sidebar.verticalTabs.dragToPinPromo.dismissed`.

Left as Firefox has them: the recommended extensions and themes on the Add-ons page (a page you open yourself).

## Full screen: no fade to black (issue #76)

When a page goes full screen (a video on YouTube, say), Firefox fades the whole screen to black and back,
200 ms each way, and again on the way out: one black pulse each time. Arc and Chrome switch at once. Arcla's
defaults set `full-screen-api.transition-duration.enter` and `full-screen-api.transition-duration.leave` to
`"0 0"` (fade out, fade in, in milliseconds), which is Firefox's own way to turn the fade off. Nothing else
about full screen changes: Firefox's "is now full screen" notice and `Esc` stay.

## Keyboard shortcuts (issue #86)

Every shortcut of Arcla's, and the Firefox ones people use most, can be given other keys in one editor: right-click
an empty part of the sidebar, **Keyboard Shortcuts…**. It is a sheet over the window, 560 wide (as the Import from
Arc sheet), with two lists, **Arcla** and **Firefox**. Each row: the action, its keys (as Firefox writes them on
this platform: `Ctrl+Shift+C` on Windows and Linux, `⇧⌘C` on a Mac), **Change**, and **↺** (back to the default,
only when changed; changed keys are in bold). **Reset all** puts every row back. **All of Firefox's shortcuts…**
opens Firefox's own editor, `about:keyboard`. **Change** waits for keys; `Esc` gives up.

**One list.** `SHORTCUTS` in `arcla.js` is the only place Arcla's shortcuts are named: the key handler, Peek's keys,
the editor and README's table come from it (`firefox/test/shortcuts.py` fails when README's table and the list
differ). Arcla's keys are its own even inside a page, as before (a listener on the window that sees the key
first); a key Arcla no longer uses goes back to Firefox and pages.

**How keys are written.** As Firefox's `<key>` elements and its `CustomKeys` write them: `modifiers` ("accel" is
⌘ on a Mac and Ctrl elsewhere; "control" is the Control key on a Mac; "alt" is Option on a Mac) and a `key` (a
letter or digit, matched by the key's letter also on a Hebrew, Russian or other layout) or a `keycode`
(`VK_RIGHT`). Arcla's keys are matched by the letter typed, as Firefox matches its own (before, `Ctrl+Shift+C`
and the AI panel's key were matched by the key's place on the keyboard, which differs on Dvorak and similar
layouts). Firefox's rows are recorded as Firefox will see them: `Ctrl+Shift+1` is `Ctrl+!` on a US keyboard. So a binding means the same on every platform, and Mac defaults differ only where Arcla's do (the AI
panel is `⌃X` on a Mac, `Ctrl+Alt+X` elsewhere). Arcla's changed keys are kept in the preference
`arcla.shortcuts` as `{id: keys}`; what is not valid there is dropped and the default stays.

**Firefox's shortcuts: through Firefox's own editor.** Firefox 161 has one (`about:keyboard`, linked from
Firefox's Settings), built on `CustomKeys.sys.mjs`: it rewrites the `key`/`keycode`/
`modifiers` of a `<key>` element (taking off its `data-l10n-id`, or Fluent would write the old key back), removes
the element's `<keyset>` from the window and puts it back (Gecko reads `<key>` elements only when their keyset is
attached), keeps the change in `customKeys.json` in the profile, and does this in every window, new ones
included, at once. Arcla's editor calls the same `CustomKeys.changeKey` / `resetKey`, so the two editors always
show the same keys and nothing of Firefox's is copied. Covered: new tab (`key_newNavigatorTab`), close tab
(`key_close`), reopen the closed tab (`key_restoreLastClosedTabOrWindowOrSession`), edit the address
(`focusURLBar`), find (`key_find`), reload (`key_reload`), back and forward (`goBackKb`, `goForwardKb`), new
window, new private window, the Library's bookmarks and history (`manBookmarkKb`, `showAllHistoryKb`) and
downloads (`key_openDownloads`). Each has one `<key>`; a second key for the same thing stays as it is (`F5` for
reload, `Alt+D` for the address), and `about:keyboard` changes those.

**Left out, and why.** Next and previous tab (`Ctrl+Page Down` / `Ctrl+Page Up`) and Firefox's tab switcher
(`Ctrl+Tab`, the tab used last in Arcla) are not `<key>` elements: Firefox's tab strip reads them straight from
the key press, so they cannot be moved without patching Firefox. `Ctrl+Tab` is listed as **Can't be changed**;
the others are not listed. The history and bookmarks sidebars (`Ctrl+H`, `Ctrl+B`) are left to `about:keyboard`:
Arcla's sidebar is in their place, so the Library's windows are listed instead.

**Refused keys,** with a line under the list saying why:
- keys another row already has: "Ctrl+Alt+← is already “Previous space”", with **Swap** (the other row takes
  this row's keys) when those keys are allowed for it;
- keys of another Firefox shortcut that is not listed: "Ctrl+P is already Firefox's “Print…”" (from the menu
  item that shows that key). Arcla's own rows may take the keys Arcla uses by default (`Ctrl+D`, `Ctrl+S`,
  `Ctrl+Shift+C`, ...), which it takes over from Firefox today;
- keys the system or Firefox keep whatever a `<key>` says: `Ctrl+Tab`, `Ctrl+Shift+Tab`, `Ctrl+Page Up/Down`
  (with or without Shift); on Windows and Linux `Alt+F4`, `Alt+Tab`, `Alt+Space`, `Alt+Esc`, `Ctrl+Esc`,
  `Ctrl+Shift+Esc`, `Ctrl+Alt+Delete`, `Ctrl+F4`; on a Mac `⌘Q`, `⌘Tab`, `⌘Space`, `⌃Space`, `⌘H`, `⌥⌘H`, `⌘M`,
  ``⌘` ``, `⌥⌘Esc`, `⌃Tab`. The Windows key is never recorded (Firefox ignores it in shortcuts on Windows);
- keys needed for typing or moving: a letter, digit, arrow, `Enter`, `Tab`, `Esc` without Ctrl or Alt (⌘, ⌥ or
  ⌃ on a Mac); F1 to F24 alone are allowed, and Peek's close may be `Esc` alone (it acts only in a Peek).
  `Backspace` is never a shortcut. "Go to space 1 to 9" takes a number key with the modifiers to use. A key
another `<key>` of the same Firefox command has (`F5` for Reload) is refused as "already does this". Keys in
`arcla.shortcuts` that break the typing rule are ignored too.

**While recording,** every key goes to the editor; a click elsewhere (the page) stops the recording.

**Every window, at once.** Each window watches `arcla.shortcuts`, and `CustomKeys` updates every window itself;
a new window reads both when it opens. Nothing needs a restart.

**Limits.** The editor lists Firefox's shortcuts by the id of their `<key>` in Firefox 161's `browser.xhtml`;
an id Firefox renames is left out of the list (and `firefox/test/shortcuts.py` fails). Extension shortcuts are
not listed (Firefox's Add-ons page changes those). A key an Arcla row takes from Firefox (`Ctrl+D`) is still
shown by `about:keyboard` as Firefox's.

## Ad blocker (issue #79)

As built: `docs/firefox/24-ad-blocker-blocked.png` (a made-up page whose ad server is blocked, the red shield in
the top row) and `24-ad-blocker-allowed.png` (the same page with blocking off for that site: the shield is grey).

Arc blocks ads and trackers with nothing to install. Arcla does it with **uBlock Origin**, the open-source
blocker, shipped with Arcla and installed into every new profile, on from the first start.

**How it gets there: the `.xpi` in the app, not a policy.** Two ways were compared:

- *Bundled* (chosen): the uBlock Origin `.xpi` that addons.mozilla.org (AMO) publishes, signed by Mozilla, is
  pinned by version and SHA-256 in `firefox/ublock.conf`, as the Firefox source is in `upstream.conf`.
  `scripts/fetch.sh` downloads it and checks it; `scripts/apply.sh` puts it in
  `browser/components/arcla/distribution/`, whose `moz.build` installs it as `distribution/extensions/uBlock0@raymondhill.net.xpi`
  beside the program (`Contents/Resources/` on macOS), and patch `0006` adds that one file to Firefox's package
  list (Firefox packages `distribution/` only in Mozilla's own builds). `package.sh` stops the build if the
  packaged file is not the pinned one, byte for byte. On its first start with a profile Firefox installs every
  add-on in that folder into the profile (`XPIProvider.installDistributionAddons`), copied into the profile
  as an ordinary add-on: not a system or policy add-on. So it works offline from the first second, the
  tests need no network, and what people get is exactly the file that was checked.
- *Enterprise policy* (`ExtensionSettings` with `install_url` on AMO): Firefox would download it on the first
  start. Not chosen: nothing blocks until the download finishes, and nothing at all offline; every new profile
  downloads 6 MB; and a policy makes Firefox say "Your browser is being managed by your organization" in
  Settings, and with `installation_mode` it can stop people removing it, which the issue rules out.

What follows from the bundled way, all Firefox's own behaviour, checked by `adblock.py`:

- **It updates itself from AMO** like any add-on (Firefox's add-on update check, daily), so the pinned
  version is only where a new profile starts. Moving the pin is changing the three values in `ublock.conf`
  (AMO's API gives the file's URL and SHA-256: `https://addons.mozilla.org/api/v5/addons/addon/ublock-origin/`,
  `current_version.file`).
- **It can be turned off or removed** like any add-on (about:addons). Firefox records that it installed it
  (`extensions.installedDistroAddon.uBlock0@raymondhill.net`), so a removed uBlock Origin stays removed, also
  after an Arcla update. On an Arcla update a newer bundled version replaces an older installed one; never
  the other way, so the one AMO updated it to stays.
- **Profiles that already exist** get it on their first start with an Arcla that has it, the same way.
- **Private windows**: like every add-on Firefox installs, it does not run in private windows unless
  "Run in Private Windows" is allowed on its page in about:addons. Arcla leaves Firefox's default.
- **Its filter lists** are the ones inside the add-on at first, so blocking starts at once; it then fetches
  newer ones by itself ([privacy](privacy.md#ad-blocker)).

**Where it is in the window.** Firefox puts uBlock Origin's button (its red shield, with the number of
blocked requests) in the toolbar. In Arcla that is the sidebar's top row, which Firefox thinks is full
because the address pill shares the toolbar, so it moved the button into the extensions panel (the puzzle
piece at the bottom left). Arcla keeps it in the top row, just left of the AI button (on macOS, where the AI
button comes after the sidebar button, just left of the sidebar button; with the sidebar hidden, after the
last of them; in the AI button's place where there is none), fixed like the menu and
extensions buttons at the bottom so it takes no room in the row. Its right-click menu is Firefox's (Pin,
Manage, Remove); moved elsewhere by the person, it is left there.

- **Off for one site**: the button opens uBlock Origin's own panel; its big power switch turns blocking off
  for that site, and the button turns grey there. Its other switches and the dashboard are uBlock Origin's.
- **Off altogether**: "Block Ads and Trackers" in the sidebar's right-click menu, ticked while it is on.
  Unticking it turns the add-on off, exactly as its switch in about:addons does, and ticking it turns it on
  again. Once removed, the item says "(uBlock Origin was removed)" and is greyed: Arcla does not install it again.

**What it does not touch.** Arcla's own pages (the Archive, Import from Arc, the AI panel's start screen,
Settings, new tabs) are the browser's own pages, which add-ons cannot see or change. The update check and
Sync are the browser's own requests, which add-ons do not see either. A GitHub folder's requests go to
github.com as the site itself, which no list blocks. Web pages, the AI panel's chat sites included, are
filtered as in any other tab. Every test script runs with uBlock Origin installed, as in a new profile
(`marionette.py`), `github.py`, `sync.py`, `ai.py` and `update.py` among them. Firefox's Enhanced Tracking
Protection stays on as before; the two overlap and do not conflict.

**Licence.** uBlock Origin is licensed under the GNU GPL version 3. Arcla ships it unchanged, as a separate
program next to Firefox (an "aggregate" in the GPL's words, section 5), not combined with Arcla's or
Firefox's MPL-2.0 code, which keep their own licence. Arcla's repository holds no uBlock Origin file: the
`.xpi` is downloaded by the build. Its licence text is inside the `.xpi` (`LICENSE.txt`), and its source for
the shipped version is at `https://github.com/gorhill/uBlock/tree/<version>` (README, "License").

## Not in the design yet

The colours of dark spaces, hover states and the hidden-sidebar state keep what they had; they follow the same
sizes but were not drawn. (Which parts go dark, and when, is decided: see "Light and dark".) The space menu is
drawn only for its Look row and its Archive row (above).
