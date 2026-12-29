# Arcla on Chromium

Arcla itself, on Chromium (since 1.0; the Firefox build ended at 0.1.6). The plan, feature by feature, is in [`docs/chromium-port.md`](../docs/chromium-port.md).

| | |
|---|---|
| `upstream.conf` | the Chromium release it is built on |
| `args.gn` | build settings |
| `args.mac.gn` | build settings on a Mac ([`docs/chromium-mac.md`](../docs/chromium-mac.md)) |
| `args.release.gn` | what a build for a release adds to either: Chromium's own release optimizations ([`docs/updates.md`](../docs/updates.md), "The release build") |
| `scripts/fetch.ps1`, `fetch.sh` | fetch depot_tools and the pinned source into `C:\cr` (Windows) or `~/cr` (Mac) |
| `scripts/build.ps1`, `build.sh` | hooks, `gn gen`, build; on a Mac also without Xcode (`patches/angle-metal.patch`); with `-Release` or `ARCLA_RELEASE=1` the build for a release, in `out/ArclaRelease` |
| `scripts/package.sh`, `package.ps1` | the release files, Mac (`.dmg`) and Windows (installer), with the update feed and their SHA-256 ([`docs/updates.md`](../docs/updates.md)) |
| `ublock.conf`, `scripts/ublock.ps1`, `ublock.sh` | the ad blocker's package: pinned, downloaded, checked, put beside the program |
| `patches/arcla.patch` | changes to Chromium's own files |
| `src/` | Arcla's new files, copied into the tree |
| `scripts/export.sh`, `apply.sh` | save the tree's work here; put it into a fresh tree |
| `scripts/brand.py` | Arcla's name and icons (`branding/`), by rule (not in the patch) |
| `test/` | interface tests: `smoke.py`, `startup.py`, `design.py`, `pins.py`, `folders.py`, `command.py`, `hide.py`, `recent.py`, `marks.py`, `menus.py`, `drag.py`, `dark.py`, `spaces.py`, `archive.py`, `bars.py`, `split.py`, `peek.py`, `ai.py`, `miniplayer.py`, `pip.py`, `capture.py`, `downloads.py`, `littlearc.py`, `boosts.py`, `spacesfile.py`, `shortcuts.py`, `arc.py`, `chrome.py`, `github.py`, `adblock.py`, `logins.py`, `profiles.py`, `update.py`, `windows.py` (driver: `cdp.py`; on a Mac see [`docs/chromium-mac.md`](../docs/chromium-mac.md)). `speed.py` is no test: it compares how fast two builds are |

## Status

**1.0, 2026-12-22:** the first release, for Macs with Apple Silicon: a `.dmg` made by `scripts/package.sh`,
signed ad hoc. It builds without Xcode and passes 29 of the 30 tests; what differs from Windows, what is left
out and the one problem found are in [`docs/chromium-mac.md`](../docs/chromium-mac.md).

**Milestone 0, done 2026-12-06:** an unchanged Chromium 159.0.8154.59 fetched and built on Windows with these
scripts' steps (6 h 40 min, first build), and `out\Arcla\chrome.exe` starts and loads a page headless.

**Milestone 1, in progress (2026-12-06):** the window is Arcla's. Done and tested (`smoke.py`, `startup.py`):

- the sidebar page (`chrome://arcla/`) docked left, 256 wide, listing the tabs live: open, close, switch, New Tab;
  the chosen tab's white card fades in over 200 ms as the last one's fades out, as in Arc (none with Reduce
  motion; `smoke.py`);
- a start reopens the window as it was left, as in Arc (its spaces' tabs, pinned rows and folders): the
  default startup is Continue where you left off (`pins.py` restarts with no switch). Only the tab on
  screen loads: it is restored first (Chromium makes the first tab put into an empty window the active
  one, which loaded a favorite behind it at every start; `arc.py`); a link from another
  app that starts Arcla still goes where its site's rule says (`littlearc.py`);
- a tab's black logo is drawn light in a dark space, and a white one dark in a light space, as Arc does
  (GitHub's icons are both; `dark.py`);
- a tab restored but not loaded yet shows its page's icon as the browser kept it, not a letter (`pins.py`);
  as in Arc, a tab's title is regular and only a folder's name is bold (`design.py`);
- no Chromium tab strip or toolbar; the page is a card, 36 from the top, 8 from the right and bottom, corners 10;
- one window background behind everything, the Firefox build's three gradients, checked pixel by pixel;
- the page card has the Firefox build's soft shadow (a 0.5 px ring and 0 2px 10px, black);
- the window moves when dragged by the sidebar's top row;
- named Arcla, with Arcla's icon; its data is in `%LOCALAPPDATA%\Arcla Chromium`, apart from Chromium's and from
  the released Arcla's;
- a first start opens the browser and nothing else: no sign-in screen, no "API keys" bar, no default-browser or
  pin-to-taskbar prompt.

Chromium's bars over the page (infobars, `bars.py`) are in the card, at its top, as Firefox's notification bars are
in the Firefox build: the card's rounded top corners and its shadow take them in, the page starts under them, the
strip above them still moves the window, and a closed bar gives the page its room back at once (Chromium left an
empty grey band when the bar's closing animation ended at once; `infobar_container.cc`).

Still open in milestone 1: the native
strip's controls still exist, unseen, under the sidebar; the installer's registry ids are still Chromium's
(milestone 7); in languages other than English, strings with the browser's name fall back to English until the
translations are rewritten by rule (milestone 7).

**Milestone 2, in progress (2026-12-06):** the sidebar. Done and measured against the design (`design.py`, 45
measurements within 1 px of docs/firefox-design.md, the same numbers the Firefox build is held to):

- the top row (back, forward, reload, the sidebar button) and the address pill, fed by `arcla.mojom`;
- the space's name row, the divider with Clear, the New Tab row, tab rows with a letter tile for pages without an
  icon of their own, the bottom row (menu, extensions, archive, the space's dot, new space);
- the window's own buttons at 40 x 28, 4 from the top, 8 from the right, drawn in the space's text colour;
- the sidebar's edge resizes it, up to half the window (Chromium's tab strip stops at 400; `smoke.py`);
- favorites (the browser's pinned tabs) as tiles, pinned rows above the divider, both kept through a restart and
  when a closed tab is reopened (`pins.py`); a new tab, from anywhere, is the first row under New Tab; the tab's
  menu (right click) with Add to Favorites, Pin, Move to New Folder, Remove from Folder, Reload, Close Tab;
- Arc's pinned URL (`pins.py`, `github.py`): a favorite, a pinned row and a row in a folder keep the page they
  were saved with (`arcla.home`, its title `arcla.home.title`, with the session), from the moment they go above
  the divider (a tab under it forgets it). On another site or path, the row keeps that page's icon (the one the
  browser kept for it) and title, with a slash before the title and the page it is on in its tip (a page under
  its own path is on it, unless its own is the site's front page); a favorite
  keeps its icon. Over the icon an arrow, and a click takes the tab back; the tab's menu starts with **Back to
  Pinned URL**. A GitHub folder's row is on its pull request on any of its pages, and keeps its title and state.
  One left on a blank page (no address, nothing to show) loads its own page again when it comes on screen.
  Differences: Arc's way to save another page as the pinned one is not built yet.
- folders (the browser's tab groups) above the divider: the folder button makes an empty one with its name being
  typed, a click opens or closes it (the tab on screen stays in sight), rows in it are 16 further in, it stays
  when its last tab leaves (each folder keeps a hidden blank "holder" tab, as in the Firefox build), and its menu
  has Rename Folder, Ungroup Tabs, Delete Folder (`folders.py`, restart included);
- the command bar (`command.py`): Ctrl+T and the New Tab row open Arcla's own bar, a WebUI page over the window,
  in the middle of the page on screen (640 wide, 160 under the page's top), as in Arc: no tab is made until
  something is chosen, which opens in a new tab (an open tab chosen is switched to), and Esc leaves all as it
  was; with no page on screen, a blank tab (`chrome://arcla/blank.html`) has the bar over it. As in Arc,
  nothing behind it is dimmed: the box floats on a large soft shadow, and a click on the page, or another tab
  coming on screen, closes it.
  Ctrl+L and a click on the pill open it exactly over the pill. Differences from the Firefox build: there, Ctrl+T opened a
  blank tab under the bar; its rows come from Chromium's own
  suggestions (history, open tabs as "Switch to Tab", the search engine), drawn to the Firefox build's numbers.
  As in Arc, it also finds Arc's menu actions as they are typed, by the names (and the second names) of Arc's
  own menu (Arc's `MainMenu.nib`), for those Arcla has: New Space, New Folder, New Boost, Add Split View,
  Separate Page from Split View, Close this Split Pane, Convert to Horizontal and Vertical Split View, Next and
  Previous Space, Rename Space, Copy URL, Copy URL as Markdown
  (`[Title](address)`, the address cleaned), Pin or Unpin Tab, Reset Tab to Original URL, Archive Tab,
  Duplicate, Reopen Closed Tab, Clear Unpinned Tabs, Collapse and Expand All Folders, View Archive, View Downloads
  (the sidebar's) and History, Preferences, Manage Extensions, Toggle Sidebar, the developer tools, Find, Zoom, Print, Save
  Page As, Cast, Toggle Full Screen, Switch to Dark or Light Mode or Automatic Appearance (the space's), New
  Little Arcla Window, the window's. Only what can be done on the page on screen is listed. A name the typed
  text starts (three letters or more) is the first row, which Enter does; one found by the start of its words
  comes after the first row; nothing that looks like an address finds one. Arc's Easels, Notes, Library,
  Profiles and meeting actions are not there (Arcla has none of them);
- a blank new tab is no row (the bar over it stands for it) until a page loads in it, and it closes when you
  leave it (`command.py`, `smoke.py`);
- hiding the sidebar (`hide.py`): the sidebar button or Ctrl+S leaves only the button, the page takes the
  window's width, the command bar opens in the middle of the page; a new window always has its sidebar.
  With a favorite open it no longer closes the browser: Chromium's pinned-tab layout, under the sidebar
  page, divided by 0 when the strip shrank to Arcla's 8 px, narrower than one pinned tab;
- Ctrl+Tab in the order tabs were used (`recent.py`): the tab used last, and with Ctrl held each Tab one further
  back (Shift+Tab forward); the tabs walked past do not count as used, and a folder's holder is never gone to;
- loading and sound on rows (`marks.py`): a spinner in the icon's place while a page loads; a tab playing sound
  has Firefox's speaker right after its icon (where the Firefox build has it), and a click on it mutes or
  unmutes the tab without going to it;
- the bottom row's menu and extensions buttons (`menus.py`) open Chromium's own app menu and extensions menu
  at the button (where the Firefox build opens Firefox's); with no extensions, the Extensions page. An
  extension pinned there (Chromium's pin button in that menu) has its button at the end of the address
  pill, as in Arc: its icon and badge for the page on screen (a dark, colourless icon drawn light in a
  dark space), and its panel opening under it. Beside them, alike, Copy link (`boosts.py`) and the
  Boosts bolt, there for any web page;

- dragging (`drag.py`): a tab row is lifted and follows the pointer while the other rows part live; let go
  below the divider it is a loose tab there, above it a pinned row, on a folder (its name row or between its
  rows) in the folder, which opens; over the favorites it turns into its tile in the place nearest the pointer
  (with fewer than four favorites a dashed free place shows while any row is dragged). With nothing pinned the
  divider shows the quiet "Pin" slot. A favorite tile dragged in the grid makes the others slide to their places
  to be (a tile changing rows moves at once); dragged down into the list it is a tab there again. A folder
  dragged by its name row carries its rows, to another place above the divider. Escape puts everything back.

- spaces (`spaces.py`): a first start has one, Personal, lavender. A window shows one space: its name above
  the divider, its dot lit in the bottom row, its colour and Appearance on the window and the sidebar, and only
  its tabs. A dot goes to its space and to the tab used there last (a space with none gets a blank tab). The name and the tabs
  slide in from the new space's side (0.26 s, as in the Firefox build). Two fingers sideways on the
  sidebar's touchpad switch too, as in Arc and the Firefox build: the name and the tabs follow the
  fingers, the next space's name slides in beside, and past a third of the sidebar or with a flick that
  space opens; a shorter swipe springs back, and before the first or after the last space the list only
  gives a little. Up and down still scroll the list; a swipe over the page still goes back and forward. The
  bottom row's "+" opens Arc's menu over it (the keys: Up, Down, Enter, Esc): New Space, New Folder | New
  Boost (greyed where the page can have none) | New Split, New Tab (Ctrl+T); Arc's New Easel is left out, as
  Arcla has no Easels. New Space makes "Space N" with the next unused colour, goes to it and opens its menu: icon, name,
  colour (the Firefox build's eight), Appearance (Auto, Light, Dark) and Delete Space, which gives its tabs to
  the space before it. Spaces are the profile's (`arcla.spaces`); each tab's space is kept with the session,
  so a restart brings the window back to the same space with the same tabs. The tab's menu has **Move to
  Space** (the other spaces): the tab leaves its folder or the pinned rows and is the first tab of that space;
  the window stays where it is. Keys, as the Firefox build's: Ctrl+Alt+Right and Left (next and previous
  space, round the end), Ctrl+1 to 9 (the space at that place, in place of Chromium's tab numbers), Ctrl+D
  (pin or unpin the tab on screen; the app menu's "Bookmark this tab" still bookmarks), and Ctrl+Tab only
  walks the space's tabs and the favorites.

- the Archive (`archive.py`): Clear ("Archive all unpinned tabs") sends the tabs below the line to it, and a
  tab below the line not used for the space's time goes by itself: 12 hours, 24 hours, 7 days or 30 days, in
  the space's menu ("Archive tabs after"). The time counts from when the tab was last on screen, kept with the
  session, so it runs while the browser is closed. The tab on screen, pinned rows, folders, a tab playing
  sound, a page that asks before it is left and what is no web page always stay. The box in the bottom row
  opens the Archive in place of the space's rows: newest first under the day, search (every word, in the title
  or the address), this space or All spaces, a click opens the tab again as the first tab of its space with
  its back and forward history (without what was typed in forms), x removes one. It is kept in the profile
  (`arcla-archive.json`): 30 days, at most 1000 tabs; a private window has none. `--arcla-clock-offset=N`
  moves Arcla's clock N seconds ahead, for the test. Two Chromium changes come with it: the session keeps
  which tab is on screen when tabs move (`session_service_browser_helper.cc`), and the command bar no longer
  keeps a pointer to a closed tab.

- light and dark (`dark.py`): a space with Appearance Auto follows the browser (and the browser the system). Dark, everything of Arcla's is dark with it: the
  window's background (the dark space's two colours), its buttons, the sidebar, the command bar (#2A2A30, light
  text), a blank new tab, and what pages see. The colours come from one place for the pages (`look.ts`, the
  Firefox build's applyTheme) and its twin for the window (`arcla_window_background.cc`).

- the same tabs in every window (`windows.py`), as in Arc: every normal window of a profile shows the same
  rows: favorites, pinned rows, folders, splits and the tabs below the line, in the same order
  (`webui/arcla/arcla_windows.cc`). Each row has an id (`arcla.row`), the same in every window and kept with
  the session. Its page lives in one window; every other window holds a placeholder for it (`arcla.ph`): a tab
  restored from the page's address and title, with the row's values, that never loads (a navigation throttle
  cancels its loads, `ArclaPlaceholderThrottle`), so it has no renderer, no history and no sound, is left out
  of the debugging targets and of the Archive's timers. A change in one window (a tab opened, closed, moved,
  pinned, made a favorite, put in or out of a folder or a split, a folder renamed, a row's values) is made in
  the others: that window is the model and each other window's tabs are brought to its order, pinning,
  folders (known in every window by the row of their holder; open or closed stays each window's own) and
  splits; a row closed anywhere is closed everywhere, without a Recently Closed entry for the other windows'
  copies. A placeholder's address, title and icon follow its page. Choosing a placeholder (a click, a key, the
  command bar, Ctrl+Tab) moves the page into that window in its place, as Chromium moves a tab between windows
  (the same page: what it holds is kept), and leaves a new placeholder in the window it left; a split moves
  whole, and a split made of placeholders brings their pages first. A window whose tab on screen went
  elsewhere shows the placeholder view over the page (`ArclaPlaceholderView`: the icon, title, "This tab is
  open in another window." and Bring It Here; [picture](../docs/pictures/windows-placeholder.png)). A new window gets a placeholder for every row; a window that
  closes gives its pages to the window used last (not when the browser quits). After a start, a row with no
  page in any window gets one (its first placeholder loads when shown) and a row with two keeps one. GitHub
  folders fill their rows in one window only, and the others get them. Private windows and Little Arcla are
  not shared. A sidebar in a second window no longer crashes it: the downloads list read its notifier before
  it was set when the download manager had already started (`arcla_downloads.cc`).

- split view (`split.py`): a tab dragged and held over the middle of another tab's row makes a split view with
  it, as in the Firefox build. After a moment (its height still within 3 px for 100 ms) the row is lit in the
  space's accent and the dragged tab shrinks into its right half; 300 ms later a drop makes it. A drag that only
  passes over rows makes none: a row moves aside only once the pointer is past its middle part. The tab held
  over is on the left, the dragged one on the right and on screen, and the split takes the first one's place
  (above or below the line, in its folder). The split is one row, 240 x 32 in white at 22%, its two tabs 28
  high and 2 apart, the one on screen white at 70%. Its two pages are apart on the window's colour (8), each
  with the card's corners and its own edge, without the card's shadow; the one in use has a 2 px outline in the
  space's accent, and Chromium's small label with the site's name is on the other only. A tab dragged out of
  the sidebar over the page offers the half under the pointer (filled in the accent at 20%, each half naming
  its tab; its row stays in the list, fainter): dropped, it makes a split with the page that was on screen (or,
  for that tab itself, the space's tab used before it), in that half, in the other tab's place. Either half
  drags the whole row: above the line both are pinned, Pin, Move to New Folder, Remove from Folder and Move to
  Space take both. The tab's menu has Add Split View (with the tab on screen) and Separate Split View; the
  "+" menu's New Split, as in Arc, splits the tab on screen with a new blank tab, the command bar over it (the
  blank half is a row once a page loads in it; greyed for a tab in a split already);
  separating or closing one half leaves the tabs in place. Favorites and a tab already in a split are refused.
  As in Arc, a split holds up to four pages, all side by side or all stacked (the row shows two to four equal
  tabs): Add Split View (Control+Shift+= on a Mac, as Arc's, and Ctrl+Alt+= elsewhere, where Ctrl+Shift+= is Chrome's zoom in; the tab menu; the command bar) adds a
  blank page as its last pane with the command bar over it, or with the tab menu that tab; a tab dragged over
  the page of a split of two or three offers its place among the panes along the split's way (the edge is the
  first or last), and dropped it joins there. Close this Split Pane (Control+Shift+-; Ctrl+Alt+- off the Mac) closes the page in use and
  the others stay a split (the pane beside it in use); Separate Page from Split View takes the page in use out,
  a row right after the split; Convert to Horizontal / Vertical Split View stacks the pages or puts them side by
  side again. Each divider resizes the two pages beside it. A fifth page is refused. A split is kept through a
  restart, with all its pages, its way and its sizes; a split of three or four closed whole comes back from
  Reopen Closed Tab as its tabs.

- Peek (`peek.py`): Shift+click on a link opens it floating over the page, as in the Firefox build: a card 56 in
  from the page's sides and 28 from its top and bottom, corners 12, with a soft shadow, over the page dimmed
  (black at 32%, 50% in a dark space; 150 ms), fading in over 180 ms. Its bar (36 high) is in the space's
  colours: the site's icon, the host (12 px) and the rest of the address quietly, then Open in Split View, Open
  as Tab and Close (28 x 28, white at 62% under the pointer, 12% in a dark space). The tab it came from stays
  selected, with a dashed outline in the space's accent, and no row is added; the pill shows the Peek's site, and
  Back, Forward, Reload and Ctrl+L act on it. From a favorite, a pinned row or a tab in a folder, a plain click
  on a link to another site opens in Peek too (a link to the same site opens in place; a site is its
  domain, as in Arc: mail.google.com and accounts.google.com are one, so a sign-in stays in the tab), and so does a link such
  a tab sends to a new tab or window; the sidebar's menu (a right-click where there is no row) has "Links in
  pinned tabs and favorites": Open in Peek or Open in a new tab. Inside Peek, links open in it and Shift+click
  opens another Peek in its place. Esc, a click on the dimmed page, Close, Ctrl+W or another tab close it
  (140 ms). Open as Tab (or Ctrl+Enter) makes its page a tab right under the one it came from (a favorite's: the
  first below the line), the same page with its history, nothing reloaded; Open in Split View makes a split with
  that tab, the Peek on the right. No split button over a favorite. A Peek open when the window closes or the
  browser quits comes back as a tab. A page in Peek has what a tab's page has for signing in: saved passwords
  and addresses fill, and a passkey (Windows Hello) and other dialogs show over it; without them a passkey
  request waited forever. Not checked by a test: it needs Windows Hello.
- AI panel (`ai.py`): a card at the right of the page, as in the Firefox build: 400 wide (320 to 640, by
  dragging the gap at its left, kept), corners 16, 8 from the page and the window's edges, with the Firefox
  build's shadow and, in dark spaces, its edge line. Arcla's header has the provider chip (its menu: the five
  providers and "No AI in this space"), New chat, Open in a tab and Close. The first time in a space it lists
  the providers (Claude, ChatGPT, Gemini, Copilot, Le Chat); then Arcla's start shows over the provider's page
  while it loads: the sparkle tile, "Ask about" and the page's title, the three suggestions, the box with the
  "This page" and "Selection" chips, in the space's accent. A question goes to the provider as in the Firefox
  build: typed into the page's box and sent (Claude, ChatGPT), in a request header (Gemini) or in `?q=`
  (Copilot, Le Chat), with the page's title, address and text trimmed to what the provider takes. On the
  provider's sign-in page, or another site's, its address shows under the header. Each space has its own
  provider, chat and open or closed, kept with the profile and the window's session. The sparkle button is in
  the sidebar's top row (after the sidebar button when the sidebar is hidden); Ctrl+Alt+X does the same. No
  panel in private windows or full screen. Differences: the providers' marks are their first letters (the
  Firefox build shows Firefox's own pictures of the brands); the width is dragged by the 8 px gap beside the
  card, not the card's first 6 px. The page's right-click menu starts with Arcla's
  items (Explain Selection, Ask About Selection…, Ask About This Page, Summarize Page), not in text boxes,
  private windows or a space with no AI. The command bar offers "Ask <provider>: …" for "ask …", and
  "Summarize this page" and "Ask about this page" as they are typed. Text selected with the mouse gets the
  Firefox build's small popup above it (Explain, Ask…, Copy, and ⋯ for "Don't show this popup"; a click or
  a key in the page closes it). The space's menu has the "AI panel" choice (Choose when first opened, the
  five providers, None). Differences: the popup's Explain mark is Arcla's sparkle, and a click in the 32 px
  round the popup closes it without reaching the page. Only stand-in provider pages have been tried.

- Mini player (`miniplayer.py`): a tab that plays sound and is not on screen (not the tab selected, not
  the other half of its split) gets the Firefox build's card right above the bottom row: the page's picture
  (else the tab's icon), its title, artist and site, previous / play or pause / next (previous and next only
  when the page has them) and mute; a click on it goes to the tab, in its space. Of two tabs the one that
  began last; it stays while paused and goes when the media ends or the tab is on screen again; it waits
  400 ms after a tab is left. The buttons go through Chromium's media session for the tab, as media keys do;
  nothing runs in the page. Differences: the picture is loaded by Chromium's own loader for media pictures
  (as its media controls do), not Arcla's cookie-less fetch with a 1 MB limit; Chromium drops a muted tab's
  media from its session, so a tab muted from the card keeps its card as it was until it is unmuted; Arcla
  a tab whose video is in Picture-in-Picture has no card (`pip.py` checks it).

- Picture-in-Picture by itself (`pip.py`): as in Arc and the Firefox build, a video playing with sound
  goes to a Picture-in-Picture window of its own when its tab is left for another tab or space, and back
  into the page when the tab is on screen again; a paused video stays. It is Chromium's own automatic
  Picture-in-Picture with two defaults changed in the patch: the browser starts it for any site's video
  (`BrowserInitiatedAutomaticPictureInPicture`, which Chromium has off), and the site setting "Automatic
  picture-in-picture" is Allow, not Ask, so no prompt comes first and a site can still be blocked in its
  site settings. Chromium's own conditions stay: https pages only, one video playing with sound, not while
  the page uses the camera or microphone, and not over a Picture-in-Picture window already open.
- Downloads (`downloads.py`): as in Arc (its "View Downloads" pane and sidebar download cells), a button
  in the sidebar's bottom row, there once the profile has a download, opens the downloads in the place of
  the space's name and rows, as the Archive does (one of the two at a time; Esc or the arrow goes back).
  While files come in a ring round the button fills as far as all of them together are (it turns when a
  size is not known). The list is newest first (the last 100), with Arc's "Filter Downloads" (every word,
  in the name or the site). A row has the file's own icon (`chrome://fileicon`), its name and a line under
  it: its speed while it comes in ("3.2 MB/s", with a bar), "Opens when done", Paused, Cancelled, "Failed to
  Download", Deleted, or Arc's kind of file and the site it came from ("Zip Archive from example.com"). A
  click opens a finished file; on one coming in it opens it when it is done (again: it no longer does). The
  magnifier shows the file in Finder (Explorer). A finished file is dragged out of the window as the file
  itself, with its icon, to Finder or any app: the row's own drag gives way to Chromium's file drag
  (`DragDownloadItem`, as the download bubble's rows), started by the browser for that download only once
  it is complete and still there. The list comes from the profile's `DownloadManager`
  (`arcla_downloads.cc`), read with the downloads of earlier days, and sent at most every 300 ms while files
  come in. View Downloads in the command bar opens it.
- Capture (`capture.py`): as in Arc, Cmd+Shift+2 (Ctrl+Shift+2 elsewhere; Arc's key, in the shortcut
  editor) or Capture in the command bar dims the page on screen, the pointer is a cross with Arc's tip by it
  ("Click or drag to capture a portion of this page"), and the part of the page under the pointer is
  outlined; a drag marks out a part, a click takes the part outlined, and that part of the page is copied
  to the clipboard as a picture at the screen's own pixels, with Arc's toast "Screenshot Copied to
  Clipboard" (a private window's copy is kept out of the system's clipboard history). Esc, another tab or
  another page ends it; the page never sees a press while it is on, and the browser's own keys still work.
  A person who had already given Cmd+Shift+2 to another shortcut keeps it: a default that comes in an update
  (`Shortcut::added`) gives way to keys chosen before, and has none until it is given some. The choosing is done in the page,
  in Arcla's own script world, as Boosts' Zap (`arcla_capture_script.h`): Chromium's own region
  screenshot (`image_editor::ScreenshotFlow`) hears only the real mouse on a Mac. Once a part is chosen the
  marks go and, when the page has been drawn without them, the browser copies that part of the page as
  drawn (`CopyFromSurface`). Not there yet: Arc's panel after a capture (Save, Edit, Retake), Capture Full
  Page and Capture in Portrait Mode.

- Little Arcla and links from other apps (`littlearc.py`): a link another app hands to Arcla (an address on
  the command line, which is how Windows hands one over) goes where its site's rule says, else to a Little
  Arcla, in front of the main window: one of Chromium's popup windows (no sidebar, no tabs; its new tabs go to the main window) with the
  Firefox build's bar in place of the popup's address line: the page's icon, its address (click to edit,
  Enter goes there or searches), **Open in <space>** and the arrow's list of spaces. The button moves the
  page into the space as the first row under New Tab, selected, without loading it again, and the small
  window closes. Ctrl+Alt+N opens an empty one with the cursor in its address box. The sidebar's right-click
  menu has **Links from other apps**: the default (Little Arcla or the current space), a line per rule
  (`site → place`, each with Little Arcla, the spaces and Remove), **Send <site> to** and **Add a Site…**.
  The rules are the Firefox build's (`arcla.links.rules`, `arcla.links.default`; a site covers its
  subdomains and `www.`, a path the addresses under it, the most specific wins, a rule whose space is gone
  is ignored). A Little Arcla open at quit comes back as one. On a Mac, macOS hands a link over as an Apple
  event (`app_controller_mac.mm`): a link sent to a space there goes above the window's New Tab, and the
  New Tab Chromium closes after it is found by its page, not by the index it had (which was the link's
  tab; `littlearc.py` step 14). Differences: the window is 900 x 640 inside
  Chromium's own frame and title bar (the Firefox build's is the system's); **Add a Site…** is a card in
  the sidebar, not a system prompt; a link that starts Arcla goes straight to its Little Arcla or space (it
  is not shown in the main window first); the rules are a list in the profile's preferences, not a JSON
  string; the menu lists at most 60 rules; nothing follows sync yet. Tests start the browser with
  `--arcla-links-as-tabs`, which keeps an address on the command line a tab (they open their first page
  that way).
- Boosts (`boosts.py`): the ⚡ at the end of the pill (there for a web page; in the space's accent
  when the site has Boosts that are on) and **Boost This Site…** in the sidebar's menu open the
  card under the pill: On/Off for all of the site's Boosts, **Zap something**, the list of zaps (↺ brings
  one back), Font (Page, Sans, Serif, Mono, Rounded), Tint (none, then Arcla's colours), CSS applied as it
  is typed, and **Remove all Boosts**. Zap closes the card and puts the bar over the page; hovering
  outlines an element, a click removes it and is saved as a selector (never the page's text), and Esc or
  **Done** ends it. A Boost belongs to an origin and is applied to every page of that origin, also in a
  frame of another site's page and in private windows (which show the ⚡ lit but open no card). How: each
  site's Boosts are one stylesheet, made by the card from parsed rules only (style rules, `@media`,
  `@supports`, `@layer`, `@container`, `@scope`, `@starting-style`, `@keyframes`, `@font-face`; every
  declaration `!important`), kept in the profile's preferences (`arcla.boosts`), and handed to the page's
  process with the response the page is made from, as a user stylesheet for documents of that origin
  only (`SetArclaBoost` in `chrome_render_frame.mojom`), so a page is not seen without them. Nothing is
  run in pages except while zapping, when a script in Arcla's own script world (`arcla_zap_script.h`)
  outlines and picks elements. Differences: the card is as wide as the sidebar allows (252 at the
  sidebar's usual width, not 300); the Zap bar and the outline are drawn in the page (in a closed shadow
  root) rather than in the window, and the browser asks the page what was picked several times a second;
  Boosts are kept in preferences, not in `arcla-boosts.json`; no sync, and no custom JavaScript (as in the
  Firefox build).
- Export Spaces and Import Spaces (`spacesfile.py`): the last two lines of the sidebar's menu (not in a
  private window). **Export Spaces…** asks where to save `Arcla Spaces <date>.json` (in Documents) and writes
  every space with its name, icon, colour, appearance, archive time and AI provider, its rows above the line
  (tabs, folders, split views) and the favourites: addresses and names of web pages only, in the Firefox
  build's format (`arcla-spaces`, version 1), so a file from either build is read by the other.
  **Import Spaces…** reads a file, shows what it holds (each space with its counts, the favourites, what
  could not be read) and, on **Import**, adds the spaces after the ones there: a name already taken gets a
  number, a favourite already there is not added again, nothing is replaced; each space goes in the Profile the
  file names (made if it is not here). The tabs are not loaded until
  they are clicked. A new profile's still-empty starting space goes. Files that are not JSON, not a Spaces
  file, from a newer Arcla or over 20 MB are refused with the reason, and nothing changes. These messages are
  a sheet over the window (`ArclaSheet`: `chrome://arcla/sheet.html` in a see-through view, the Firefox
  build's `#arcla-arc` card, 400 wide on the dimmed window; Esc is Cancel). Differences from the Firefox
  build: a folder inside a folder joins the outer one (Chromium's tab groups do not nest);
  Appearance themes are not in this build, so `theme` is written as null and not read.
- Keyboard shortcuts (`shortcuts.py`). One list (`chrome/browser/arcla/shortcuts.h`, the Firefox build's
  `SHORTCUTS`) names Arcla's shortcuts; the window's keys, Peek's keys and the editor come from it, and
  the keys are written as the Firefox build writes them (`accel`, `alt`, `shift`; a `key` or a `keycode`).
  **Keyboard Shortcuts…**, the last line of the sidebar's menu, opens the editor on the sheet: a card 560
  wide with two lists, **Arcla** and **Browser** (new tab, close tab, reopen the closed tab, the address,
  find, reload, back, forward, new window, new private window, bookmarks, history, downloads). Each row has
  its keys, **Change** and, when changed, **↺**; Ctrl+Tab is shown and cannot be changed. Change waits for
  keys (Esc gives up). Refused, with the reason under the list: a letter, digit or arrow without Ctrl or
  Alt (F1 to F24 alone are fine), keys the system keeps (Alt+F4, Ctrl+Tab...), keys the browser uses for
  something not listed, a second key the browser has for the same thing (F5), and keys another row has,
  with **Swap** when the other row may take this row's keys. **Reset all** puts every row back. Changed
  keys are kept in `arcla.shortcuts` (`{id: keys}`) and work in every window at once: each window loads
  its accelerators again when the preference changes, leaving out the browser's default for a command that
  was moved and any default that an Arcla key now has. Arcla's keys are Arcla's even inside a page.
  Differences from the Firefox build: the second list is the browser's own accelerators, changed in
  Arcla's table (Chromium has no editor of its own to share, so there is no "All shortcuts…" link); a
  refused key of the browser's is not named ("The browser already uses Ctrl+P"); Mac keys are not written
  yet.
- Copy link (`shortcuts.py`): Ctrl+Shift+C copies the address of the page on screen without a name and
  password in it and without parameters that only track (`utm_…`, `fbclid`, `gclid` and the rest of
  Firefox's query-stripping list), and "Copied link" shows for 1.6 s in the page's top corner (`ArclaToast`:
  dark on a light window, light on a dark one). A private window's copy is kept out of the clipboard's
  history. Nothing is copied for an empty tab. Difference: Firefox's per-site strip lists are not included.
- Import from Arc (`arc.py`). `chrome/browser/arcla/arc_import.h` finds Arc's folder
  (`%LOCALAPPDATA%\Packages\TheBrowserCompany.Arc_*\LocalCache\Local\Arc`, on a Mac
  `~/Library/Application Support/Arc`; `--arcla-arc-folder` names another for tests) and reads
  `StorableSidebar.json` as the Firefox build does; Arc's files are only read. A new Arcla whose computer
  has Arc offers the import once ("Moving from Arc?", `arcla.arc.offer`); later it is **Import from
  Arc…** in the sidebar's menu, greyed with "(Arc not found)" without Arc. The sheets are the Firefox
  build's: the chooser (Arc's spaces with their colour, icon and counts, Favourites, Today's unpinned tabs
  off; Import is off until something is ticked), progress with Stop, and the result with what stayed in
  Arc. A space keeps its name and emoji (Arc's built-in icons become emoji), takes the nearest of the
  eight colours (graphite for greys) and is Dark when Arc's theme is; pinned tabs are pinned rows in Arc's
  order, not loaded until clicked; folders are folders, closed, and one inside another becomes its own
  ("Reading › Later") right after; a split keeps up to four tabs, as in Arc (any more are rows); each space goes
  in its Arc profile's Profile and favourites come once in each Profile; a new Arcla's empty starting space
  goes. Importing again lists everything in Arc, History
  ticked as the first time: a ticked space still here gets the rows it does not have (by address, so
  a tab closed here comes back and nothing comes twice), one deleted here is made again, and folders
  go into the one of the same name (`arcla-arc-import.json` in the profile remembers which Arcla
  space and folder each came from). Arc's browser data comes from its Chromium profiles
  (`arc_data.h` reads copies of History, Login Data, Network/Cookies and Favicons, never the files
  themselves; `arcla_arc_data.h` puts them into the profile): history (the newest 50,000 pages, web
  pages only), form fill (Web Data: what was typed into forms, by field, and saved addresses, as Import from
  Chrome brings them), saved passwords and cookies, each a tick box under "From Arc's browser data" and a step
  of its own, and Arc's site icons for the imported tabs (a page's own, or else its site's), which would
  otherwise show a letter until first clicked. Passwords and cookies are decrypted with Arc's key
  (Local State, protected by Windows for this account) and stored encrypted with Arcla's own; what
  Arcla already has is kept, expired and partitioned cookies are left. While Arc is open it holds its
  cookie file: the step says "Arc is still open" and the rest is done; cookies Arc locks to itself
  (app-bound encryption) are said to be so. History is unticked on a second import (visits would count
  twice). When the sidebar file cannot be read the rest can still be imported ("Import the rest").
  Differences from the Firefox build: passwords are Windows only (as there), cookies too for now (a
  Mac keeps Arc's key in its Keychain, which is not read yet).
- Import from Chrome (`chrome.py`): **Import from Chrome…** in the sidebar's menu, under Import from Arc, as the
  Firefox build imported from Chrome. At a start, with Chrome on the computer, Arcla offers it once ("Moving
  from Chrome?"; after Arc's offer, at the next start, when that one was shown). Chrome's profiles are listed by the names Chrome gives them (the first
  ticked), then what to bring: **Form fill** (the words typed into forms, by field, and saved addresses with
  all their parts), **Saved passwords**, **History** and **Stay signed in to sites (cookies)**. Chrome's files
  are read as Arc's are (copies, never the files; `chrome/browser/arcla/arc_data.h`); `--arcla-chrome-folder`
  names another folder (the tests always name one, so the user's own Chrome is never read). What is here is
  kept: an address imported before (Chrome's own id) or the same as one here is not added again. Chrome locks
  its passwords and cookies to itself (app-bound encryption, Chrome's since 2025): no other program can read
  them, and the step says so ("1 locked by Chrome"). For passwords the result then offers **Import a password
  file…**, which opens Chromium's password page where the file Chrome exports (Password Manager › Settings ›
  Export passwords) is imported. Signed-in sessions cannot come over from such a Chrome: sites are signed in
  to again. Differences from the Firefox build: Chrome's locked passwords come through its file (Firefox
  could read them only before Chrome locked them); payment cards are not read (Chrome keeps their numbers
  locked too, or with Google).
- GitHub folders (`github.py`): **New GitHub folder** in the sidebar's menu (Pull requests, Issues
  assigned to me) makes a folder whose rows are your open pull requests or issues, newest change
  first. As in Arc, a pull-request folder lists only those updated in the last 14 days (Arc's own
  search is `is:pr is:open updated:>=` today less 14 days), so ones left open and untouched stay out. The reading of GitHub's answers is the Firefox build's, in `resources/arcla/github.ts`: the
  JSON form of `/pulls`, the older HTML lists (one search per kind, merged), 404 or the sign-in page
  as "not signed in", anything else as a failure that keeps the rows and waits 1, 2, 4 … minutes.
  When the answer says GitHub left an organization out until you sign in to its single sign-on (a link
  to `/orgs/<name>/sso`, or in JSON names under a key about SSO or SAML), the folder shows **Sign in to
  *name* (SSO)** above its rows (up to 5), which opens that page (the name checked in the browser too);
  coming back from it, the folder asks again.
  The browser makes the request itself (`arcla_page_handler_github.cc`: as the site, so its own
  cookies go, only to the site's two lists, 5 MB at most); no token is asked for. A row is a tab that
  loads when first clicked (`arcla.gh` and `arcla.gh.folder` in the session); it has the pull
  request's state in its icon (open, draft, merged, closed, in GitHub's colours kept at 3:1 against
  every space colour), its title, a dot when it changed since last opened, and the folder counts
  those. A merged or closed one leaves at the next refresh, or when you move off it if it is on
  screen; leaving a row asks again (not more than every 10 s); a row you close stays away until its
  pull request changes. The folder's menu has the Firefox build's lines (which pull requests,
  Repositories, Refresh every 5/15/30/60 minutes, Refresh now, when it last refreshed, Rename, Delete
  folder), and the row is lit while it is open. Nothing can be dragged in (the tab lands under the
  folder); a row dragged out is an ordinary tab and is not listed again while open. **Make a GitHub
  Folder: Pull Requests / Issues** in an ordinary folder's menu (one with no folder inside) makes it one,
  and Import from Arc makes Arc's live GitHub folder (`automaticLiveFolderData` with a `github` source)
  one of pull requests: at its first refresh a tab in it whose pull request is listed (by the page it was
  pinned with, the one it is on, or the first in its history) becomes that row as it is, its pinned page
  the pull request; the others go under the folder. Each folder's
  options and what was seen are in `arcla.github.folders`; a private window's folder asks with its
  private session and leaves nothing in the profile. Export Spaces leaves GitHub folders out.
  Live: GitHub's own pages hear their changes on GitHub's live socket (`alive.github.com`, the
  published `@github/alive-client` protocol), and so does the folder. After a refresh it reads each
  row's own page (up to 40 rows, again after 45 minutes) for the signed channels GitHub gives it:
  the pull request's (`pull_request:N`), the issue's state (`issue:N:state`) and the user's
  notifications (`notification-changed:N`), and the socket's address. The browser keeps one socket
  for each set of logins (`arcla_github_live.cc`: as the site, with its cookies, only to
  `alive.<site>` over wss), subscribes to those channels and tells the page which one had news; the
  folders that hear it ask GitHub again within a second (not more than every 3 s), and again 5 s
  and 15 s later, since GitHub's lists show a change a few seconds after its push. A row that leaves
  the folder (closed, merged) is still heard for a day (the latest 20), so a reopened one comes back
  in seconds too. A socket that
  drops is made again after 2 s, then longer, and the folders ask once it is back. The interval
  refresh stays as the fallback; the menu's last line starts with "Live" while the socket is open.
  Differences from the Firefox build: "Sign in to GitHub" is a row drawn by the sidebar, not a tab
  (so it can never be the tab on screen); a row taken out of its folder shows its page's own title;
  the menu is the system's.
- Ad blocker (`adblock.py`): Arcla comes with **uBlock Origin Lite**, as the Firefox build comes with
  uBlock Origin (which needs the extension format Chromium has removed). The package is the one the
  Chrome Web Store publishes, pinned by version and SHA-256 in `ublock.conf`; `scripts/ublock.ps1`
  downloads it, checks it and puts it beside the program (`arcla\ublock.crx`, `ublock.json`), and on a
  profile's first start with an Arcla that has it the browser installs it through its own installer
  for extensions that come with it (`chrome/browser/extensions/arcla_adblock_loader.cc`): an ordinary
  extension from the store, which the Extensions page can turn off or remove and which updates
  itself from the store. Arcla records that it installed it (`arcla.adblock.installed`), so removed
  it stays removed; still installed, a newer one in a newer Arcla replaces an older one. As in Arc,
  it has no button of its own by the address unless pinned: it is in the extensions menu (the bottom row's
  extensions button) like any extension, where its row opens the extension's own panel at the
  button, whose slider turns filtering off for the site, and its "⋮" is Chromium's menu for an
  extension (Remove from Arcla among it). **Block Ads and Trackers** in the sidebar's
  menu, ticked while it is on, turns it off and on as the Extensions page does; removed, the line
  says so and is greyed. Like every extension it does not run in private windows unless allowed
  there. It downloads nothing by itself: its lists are inside it and come with its updates.
  Differences from the Firefox build: the extension is uBlock Origin Lite, which filters with the
  browser's own rule engine from the lists inside it and has fewer controls than uBlock Origin; a
  new profile's very first page, loaded in the about four seconds the
  installation takes, is not filtered. Not checked by a test: a newer package replacing an older one (there
  is only one version to test with). Licence: uBlock Origin Lite is under the GPL version 3 and is
  shipped unchanged, as a separate program beside the browser; this repository holds none of its
  files, its licence text is inside the package (`LICENSE.txt`), and its source is at
  <https://github.com/uBlockOrigin/uBOL-home>.
- Updates (`update.py`): the update card, fed the way the Firefox build's was. About 15 s
  after each start and then every hour Arcla reads `update-chromium-win64.xml` beside the latest
  release (`https://github.com/roee-hersh/arcla/releases/latest/download/`), without cookies, and
  only once an hour whichever window gets there first; a failed read is tried again on the next
  tick. A newer Arcla there (its version, `displayVersion`, compared with Arcla's own,
  `chrome/browser/arcla/version.h`) shows the card above the bottom row: **New Arcla version**,
  "Arcla 0.2.4" (with ", based on Chromium …" when that changes too), **Download** and **Later**.
  Download opens the release's page in a tab (only a page of one of Arcla's releases); Later hides
  the card in that window until the next start. What was offered is kept in the profile
  (`arcla.update.offer`), so every window has the card, and after a restart it is back at once. A
  private window neither reads the feed nor shows the card. The feed has the Firefox build's form
  (`<updates><update displayVersion appVersion detailsURL …>`). Releases from 1.0 on have the Mac feed
  (`update-chromium-mac.xml`, `scripts/package.sh`).
  On a Mac, from 1.3.0, Arcla updates itself as Arc does (`arcla_updater.cc`; Chromium's own updater
  is Google's and is not built). A newer version in the feed is downloaded in the background,
  without cookies: the release's `SHA256SUMS-mac.txt`, then `Arcla-<version>-mac-arm64.dmg`, into
  `Arcla Update` in the user-data folder. The image must have the SHA-256 the list gives, and the
  app in it Arcla's bundle id (`app.arcla.chromium`) and a signature that verifies
  (`codesign --verify --deep --strict`); it is copied out of the image and its quarantine mark is
  taken off (Arcla marks every file it writes, `LSFileQuarantineEnabled`). Nothing shows while that
  happens; then the card says **Arcla 1.3.1 is ready**, "Relaunch to update now, or it updates when
  you quit.", **Relaunch** and **Later**. At a quit (or Relaunch) a small shell script, started
  apart from Arcla, waits for Arcla to end, moves the old app aside, puts the new one in its place
  (the old one back if that fails) and, after Relaunch only, opens it. An Arcla run from a disk image,
  moved aside by macOS (App Translocation) or in a folder its user cannot write to, and a download or
  check that failed, keep the card with **Download**, which opens the release's page. A private
  window leaves the download to the other windows. With a test's feed (`--arcla-update-feed`) the
  files come from the feed's folder, the app replaced is the one `--arcla-update-target` names, and
  the bundle id expected is a test's (`app.arcla.test-update`), so a test's app never stands for
  Arcla in macOS. Windows keeps the card that opens the release's page.
- Installer (`scripts/package.ps1`): builds Chromium's own installer (`mini_installer`) with Arcla in it and
  builds with `-Release` and writes the release files to `C:\cr\release`: `Arcla-<version>-chromium-windows-setup.exe`,
  `update-chromium-win64.xml` (the feed above: Arcla's version, Chromium's as `appVersion`, the release's
  page) and `SHA256SUMS-chromium.txt` (`-NoBuild`: from the last build). It uploads nothing. The installer installs for the person who runs
  it, without an administrator, into `%LOCALAPPDATA%\Arcla Chromium\Application`, with Start menu and
  desktop shortcuts named Arcla and an entry in Installed apps; the ad blocker's package goes beside
  `chrome.dll` (`<version>\arcla\`), where Arcla looks for it. Its Windows ids (the program's ids for
  links and PDF files, its Active Setup id, its notification activator) are Arcla's own, so it does not
  clash with an installed Chromium. Differences from the Firefox build's installer: Chromium's
  installer has no pages to click through (it installs at once), and the elevation service's ids, used
  only by an installation for every user of the computer, are still Chromium's. Not checked by a test:
  running the installer (it would register Arcla with Windows); what it packs is checked
  against the file list.
  The program's version is Chromium's with two digits more, one per Arcla release on that Chromium
  (159.0.8154.5905; `upstream.conf`): the installer installs only a newer version, and over the same one does
  nothing. The pages and the Spaces file still name the Chromium release (159.0.8154.59). Chromium's developer
  checks (`dcheck_always_on`) are off, as in Chrome: one of them closed the browser at a passkey sign-in.
  Passkeys go to Windows Hello, a security key or a phone, never to Google Password Manager (its PIN
  window): that needs Chrome's own Google sign-in, which Google allows only in Chrome
  (`chrome_authenticator_request_delegate.cc`). Not checked by a test: it needs Windows Hello.
- A start after a crash, or after Arcla was force-quit or killed (`startup.py`), brings the window back as it
  was, as in Arc: its spaces, pinned tabs and favorites. Chromium opened a new tab and asked in a **Restore
  pages?** bubble, and the next save lost every tab when the bubble was missed
  (`startup_browser_creator_impl.cc`). Only a second crash within two minutes of such a start, when the
  restore may be what crashed, keeps Chromium's way, so a crash at every start cannot loop. Its bubble then hangs from the window's
  top right, as in Chrome: Chromium anchors it to its menu button, hidden here, and stopped there.
- Profiles for spaces (`profiles.py`, `logins.py`), as in Arc: a Profile is a named set of logins (cookies
  and site storage) with its favorites and its history, and any number of spaces use one. The list is the
  pref `arcla.profiles` (`[{id, name}]`, `chrome/browser/arcla/spaces.h`); Default (id "") is the browser's
  own storage and is not in the list. A space's Profile is its `logins` id. Each other Profile is a
  storage partition of the profile (`chrome/browser/arcla/logins.h`; on disk
  `Storage/ext/arcla-logins-<id>`), and a tab is made in its Profile's partition for good (the browser's
  "fixed storage partition", which a `<webview>` uses): wherever its pages go, they stay signed in as that
  Profile. A tab no page opened (New Tab, the command bar, a link from another app, a new window's first
  tab, a Little Arcla) gets the Profile of the window's space; a link opened from a page, with or without
  `noopener`, and a Peek get the page's; a tab that comes back (a restart, Reopen Closed Tab) keeps its own,
  saved with it in the session, and one from the Archive has that of the space it comes back to; the AI
  panel's chat and a GitHub folder's requests use their space's. The space's **…** menu has its Profile:
  the Profiles with a tick on the space's, **New Profile…** (asks "What do you want to call this
  Profile?", refuses a name in use with Arc's "A Profile with that name already exists." and puts the
  space on the new Profile without asking) and **Profiles…**. Picking another Profile asks first, a sheet
  in Arc's words ("Move “Side” to “Work”?", Cancel / Move Space; Arc's line about re-installing an
  extension is left out, as extensions are shared here), then opens the space's tabs again in place with
  the other Profile (same address and way back, same pinned row, folder and split; the one on screen is
  loaded, the others wait). **New Profile** and **Change Profile** are also in the command bar and the
  File menu (`main_menu_builder.mm`, done by `AppController` for the window in front); **Profiles** (the
  command bar, the sidebar's menu) is the list: each Profile's name, renamed in place (not Default's), how
  many spaces use it, **Delete this Profile** (not Default; asks, naming the spaces that move to Default,
  then deletes its cookies at once, its history and its folder on disk at the next start: the browser's own
  sweep of storage nothing names, told to keep the Profiles') and **Delete unused Profiles** (asks, listing
  them). A new space takes the Profile of the space on screen; deleting a space deletes nothing of its
  Profile. Favorites belong to their Profile: a space shows its Profile's, and bringing up another's goes
  to a space that has it; a deleted Profile's go to Default. Move to Space, and a Little Arcla sent to a
  space of another Profile, open the tab again with that space's. History: the command bar suggests what
  was visited in the space's Profile (`arcla_space_history.h` records which, from the first start with
  Profiles; history from before, when it was all shared, is suggested in every Profile), and **History →
  This Space Only** narrows it to the space. Deleting a Profile deletes from the browser's history the pages
  visited only in it since then. An Arcla from before Profiles keeps everything: each set of logins in use becomes a Profile
  named after the first space using it (a name taken gets a number), and nothing is deleted or reopened.
  The Spaces file writes each space's Profile by name (`"profile"`, beside the Firefox build's `"logins"`)
  and the import finds it by name or makes it; Import from Arc puts each space in its Arc profile's
  Profile (Arc's first is Default; another is a Profile named as Arc names it) with that profile's
  favourites. Saved passwords, bookmarks, downloads and extensions are the browser profile's, shared by
  every Profile, and the History page lists every Profile's visits. A private window has no Profiles
  (everything in it is its private session's). Session storage (not cookies or local storage) of a tab of
  a Profile other than Default is not brought back by a restart. Not checked by a test: the AI panel's chat
  (its logins are set where it is made; no test signs in to a provider).
