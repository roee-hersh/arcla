# Arcla on Chromium: the port

Branch `chromium`. The released Arcla stays on Firefox (`main`) until this branch can replace it.

## The goal, in the owner's words

> make a full rework with ALL features on chromium i want it 100% IDENTICAL to what we have now … no shortcuts

> just please dont do stupid stuff, like trying to rebuild firefox in chrome for the "identical" part

> im OK with minor stuff i dont need firefox design inside chrome

So:

- **Identical** means Arcla's own interface and features: everything in [`firefox-design.md`](firefox-design.md)
  looks and behaves the same. That file stays the specification; this one only says how each part is built on
  Chromium.
- **Not copied**: what Firefox itself provides. Settings, history, downloads, the extensions page, right-click
  menus on a page, developer tools, the permission prompts and the like are Chromium's own.
- **Why Chromium**: Netflix and other paid video need Google's Widevine agreement on either engine, but Google
  approves Chromium browsers routinely and Firefox-based ones rarely; and Chrome Web Store extensions come with it.

## How it is built

Chromium's window is written in C++ (Views), not in HTML as Firefox's is, so `arcla.js` cannot be loaded into it.
The port keeps Arcla's look by keeping Arcla's interface in HTML and CSS:

1. **A patch set over a pinned Chromium release**, as `firefox/patches` is over Firefox: `chromium/patches/*.patch`
   applied to an unmodified Chromium source tree, plus new files under `chromium/src/` copied into it. Chromium's
   version and the checksum of what was fetched are pinned in `chromium/upstream.conf`.
2. **Real Chromium tabs.** Every tab is an ordinary Chromium tab in an ordinary Chromium window, so extensions,
   Widevine, developer tools, printing, permissions and so on work as in Chrome. Chromium's tab strip and toolbar are
   hidden, not removed.
3. **The sidebar is a page**: `chrome://arcla/`, shown in a view docked at the window's left edge. Its CSS starts
   as `arcla.css` and its script as `arcla.js`, with the Firefox calls replaced by one small interface
   (`arcla.mojom`) to the C++ side: the tab list and its changes, activate/close/move/pin, navigation state,
   audio state, favicons, windows, prefs, storage.
4. **What floats over the page is a second, transparent page** over the whole window (`chrome://arcla/overlay`):
   the command bar for a new tab, the space menu, the Boosts card, the shortcut editor, notes and cards. It takes
   clicks only where something is drawn.
5. **Views that hold another page** are Chromium views placed by the C++ side at rectangles the sidebar or
   overlay asks for: split view (Chromium's own side-by-side contents view), Peek, the AI panel.
6. **Arcla's data** (spaces, pinned tabs, folders, favourites, archive, boosts, shortcuts) is kept in the profile
   by a keyed service, in the same shapes as today, so the Spaces file and Import from Arc keep their formats.

What does not come over is the Firefox-specific half of `arcla.js`: the code that tames Firefox's own window.
Its Chromium counterpart is the C++ patch set.

## Feature by feature

"Same" = same look and behaviour as the Firefox build. "Differs" = see the note.

| Feature (section of `firefox-design.md`) | On Chromium | Result |
|---|---|---|
| Window, light and dark | Hide tab strip and toolbar; sidebar view; frame colours from the space | Same |
| Sidebar: pill, favourites, pinned tabs, the day's tabs, Clear | `chrome://arcla/`, CSS reused | Same |
| Editing an address; command bar | Arcla's own box in the overlay, fed by Chromium's autocomplete (the omnibox's own results) | Same look; suggestions are Chromium's |
| Dragging a tab (reorder, pin, into folders, between windows) | In the sidebar page; between windows through the C++ side | Same |
| Spaces, switcher, swipe, shortcuts | In the sidebar page; tabs of other spaces hidden through the tab model | Same |
| Space look: colours | Same CSS variables | Same |
| Space look: themes | Chrome Web Store themes, not Firefox themes | Differs: other theme catalogue |
| Folders, folders inside folders | Sidebar page | Same (nested folders are Chromium-only so far) |
| Split view | Chromium's side-by-side contents view, driven from the sidebar | Same |
| Auto-archive and the Archive | Service plus sidebar page | Same |
| GitHub folder | Same requests, in the space's logins | Same |
| Import from Arc | Easier: Arc is Chromium, same cookie and password storage | Same |
| Spaces file: export and import | Same format, version 1 | Same; a file from the Firefox build opens |
| History per space | Space's menu; address bar suggestions kept to the space | Chromium-only so far |
| Logins per space | **Hard.** Chromium has no containers. Each space with its own logins gets its own storage partition, by patch (as Brave's Containers do) | Same for the person, if the patch holds; see Risks |
| Sync | **Differs.** Chrome Sync is Google's and closed to other browsers; Firefox Sync is not available | Needs a decision; see Open questions |
| Peek | A page view floating over the tab, placed by the overlay | Same |
| AI panel | A page view beside the tab, Arcla's header from the overlay | Same |
| Mini player | Chromium's media session data | Same |
| Picture-in-picture by itself | Chromium's automatic picture-in-picture, switched on for tab switches | Same |
| Little Arcla; links from other apps | A small window type of its own; link routing in the startup path | Same |
| Boosts | Zap, CSS, font, tint injected by the C++ side per site | Same |
| Copy a clean link | Arcla ships the parameter list (Firefox's list is MPL, reusable) | Same |
| Keyboard shortcuts editor | Arcla's keys through Chromium's accelerator table; the editor lists Chromium's commands | Same look; the list of browser shortcuts is Chromium's |
| Ad blocker | uBlock Origin needs the old extension format, which Chromium has removed; ship **uBlock Origin Lite**, or keep the old format by patch as Brave does | Differs slightly; see Open questions |
| Updates | Firefox's updater does not exist here. Windows and Mac: an updater of Arcla's own against the same GitHub release feed, signed with Arcla's key | Same for the person |
| Full screen at once | Chromium does not fade | Same |
| No promos or onboarding | Chromium's first-run, sign-in and default-browser prompts off | Same |
| Version names, installer, branding | Chromium's branding files and mini-installer | Same |
| Everything else | Chromium's | By design |

## Honest limits

- **Pixels.** Layout, sizes, colours, radii, shadows and animation timings can match exactly, since the CSS is
  the same. Text is drawn by a different engine (Skia in both, but Gecko and Blink shape and smooth glyphs a
  little differently), so letter edges differ by fractions of a pixel. No port can remove that.
- **Widevine is not automatic.** A Chromium build of ours still has to be approved by Google and signed with the
  certificate they issue before Netflix plays on Windows and Mac. The request sent on 2026-12-05 should be
  followed up naming Chromium once a build exists.
- **Build cost.** A Chromium build takes several hours on this computer (8 cores, 31 GB) and about 100 GB of
  disk, and does not fit a free GitHub runner's six-hour limit in one job. Releases need a split, resumable build
  (as ungoogled-chromium does) or a rented or self-hosted runner. Mac needs a Mac runner.
- **Size of the work.** `arcla.js` is 11,750 lines, `arcla.css` 4,160, plus five modules and 38 test scripts.
  The CSS mostly carries over; the script is re-plumbed; the tests are rewritten on Chromium's remote
  debugging protocol in place of Marionette. This is weeks of work, in milestones below.

## Risks

1. **Logins per space.** The largest. If per-tab storage partitions prove unreliable (extensions, service
   workers, sign-in flows), the fallback is one Chromium profile per space that has its own logins, which also
   separates history and bookmarks: a visible difference from today, to be raised with the owner before choosing.
2. **Overlay input.** A transparent page over the tab must pass clicks through everywhere it draws nothing.
   Chromium does this for its own overlays; it needs care on all three platforms.
3. **Keeping up with Chromium.** A new major version every four weeks; the patch set must stay small and
   mechanical to move. A daily watcher like `firefox-watch.yaml` follows.

## Open questions for the owner

1. **Sync**: no sync at first, a file in the person's own cloud folder, or a server of Arcla's own (cost).
2. **Ad blocker**: uBlock Origin Lite (works in today's Chromium, a little weaker), or patch the old format back
   in for the full uBlock Origin (more upkeep).
3. **Name while both exist**: the Chromium build installs beside the Firefox one under its own name and profile
   folder until it replaces it, so trying it cannot touch the installed Arcla.

## Milestones

Each ends in something that can be run and compared with the Firefox build side by side; a feature is done when
its test passes on both and screenshots match within the text limit above.

| # | Milestone | Done when |
|---|---|---|
| 0 | Source, toolchain, a stock Chromium built here; `chromium/` layout, `upstream.conf`, apply/build scripts | `chrome.exe` starts from our scripts |
| 1 | Branding, no tab strip or toolbar, empty sidebar page docked left, the `arcla.mojom` tab interface | Window frame matches; tabs listed live |
| 2 | Sidebar: tabs, pinned, favourites, pill, command bar, dragging, light and dark | `smoke`, `e2e`, `look`, `pill`, `edges`, `blank` ported and passing |
| 3 | Spaces, looks, folders, archive, Spaces file | `arc`, `archive`, `exportspaces`, `appearance` |
| 4 | Split view, Peek, AI panel, mini player, Little Arcla, link routing | `split`, `peek`, `ai`, `miniplayer`, `littlearc` |
| 5 | Boosts, clean link, shortcuts editor, ad blocker, GitHub folder, Import from Arc | `boosts`, `touches`, `shortcuts`, `adblock`, `github` |
| 6 | Logins per space | `logins` |
| 7 | Installer, updater, signing, Windows and Mac release builds, CI | A release built and updated by the workflow |
| 8 | Widevine with Google; sync as decided | Netflix plays |

## Layout in this branch

```
chromium/
  upstream.conf      Chromium version pinned
  patches/           changes to Chromium's own files
  src/               Arcla's new files, copied into the tree (chrome/browser/arcla, the pages' HTML/CSS/TS)
  scripts/           fetch, apply, build, package
  test/              the interface tests, over the remote debugging protocol
```

`firefox/` stays in the branch untouched, as the reference the port is compared with.
