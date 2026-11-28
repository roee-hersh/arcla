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

## Windows 11, on a real PC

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
- **Updates.** The updater is disabled in the build; there is no update server. A distributed build would stay on
  160.0.1, without security fixes, until that exists.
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
- Intel Macs are not covered: this is an Apple Silicon build only.

## Rebuild

See [`firefox/README.md`](../firefox/README.md). Everything large lives outside the repository in `$ARCLA_WORK`.
