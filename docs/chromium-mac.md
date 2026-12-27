# Arcla on Chromium: the Mac

What is Windows-only in the Chromium build and what stands in for it on a Mac. The look follows the
Firefox build's Mac rules in [`firefox-design.md`](firefox-design.md).

**Status, 2026-12-22: version 1.0.0, released as a `.dmg` (`scripts/package.sh`), passes 29 of the 30 tests in `chromium/test/`.** Built
without Xcode on an Apple Silicon Mac. The one left, `arc.py`, finds a real difference (below, "Known
problems").

## Building without Xcode

Xcode can only be downloaded with an Apple account. `scripts/build.sh` does without it when it is not
installed: the Command Line Tools (`xcode-select --install`, no account) have the macOS SDK Chromium asks
for, and Chromium brings its own compiler and linker. Two things differ from a build with Xcode:

- The tools are linked into `build/mac_files/xcode_binaries`, where Chromium looks for its own copy of
  Xcode (`use_system_xcode = false`).
- Apple's Metal shader compiler is not in the Command Line Tools. `patches/angle-metal.patch` adds a switch
  to ANGLE, and with it off ANGLE compiles its few internal shaders when the graphics process starts, as it
  does in a cross build.

## Giving it to other people

Without an Apple Developer ID (99 USD a year, issue #35) the app can only be signed ad hoc, as the Firefox
build's Mac app is ([Updates](updates.md)): macOS refuses it the first time, and the person has to choose
System Settings, Privacy & Security, **Open Anyway**. A Mac managed by an employer may not allow that at all.
More that follows from it:

- The build made here is for Apple Silicon only. Intel Macs need a second build (`target_cpu = "x64"`).
- It needs macOS 13 or newer.
- The Keychain ties the item `Arcla Safe Storage` to the exact program, so after each new version macOS
  asks for the login password once before Arcla can read saved passwords and cookies.
- Passkeys kept in iCloud Keychain need an entitlement only a Developer ID gives. Passkeys in the profile
  and on security keys work.
- Some apps (Claude's desktop app is one) sign in through a macOS sign-in session
  (`ASWebAuthenticationSession`), not a link. macOS gives one to the default browser when its `Info.plist`
  says it takes them. Signing in to Claude with Arcla as the default hung, with no window. The likely cause
  is the one found in [LibreWolf](https://codeberg.org/librewolf/issues/issues/3139): a browser without an
  application identifier in its signature, as one signed ad hoc is, never receives the session. So `patches/arcla.patch`
  takes Chromium's `ASWebAuthenticationSessionWebBrowserSupportCapabilities` out of `app-Info.plist`, and
  macOS opens these sign-ins in Safari. Put it back once Arcla is signed with an application identifier
  (issue #35).
- There is no updater: the update card offers the new version's page, and a new version is a new download
  ([Updates](updates.md)).

| Place | Windows | Mac |
|---|---|---|
| `browser_frame_view_win.cc`: window background | painted by the frame | the same in `browser_frame_view_mac.mm` |
| `browser_frame_view_win.cc`, `windows_caption_button.*`: window buttons | Arcla's three at the top right | the system's, at the sidebar's top left; the sidebar's own buttons are at the right end of that row, the AI button last |
| Page card's top | 36 | 8; 36 with the sidebar hidden, when its button is after the window's |
| Sidebar's least width | 126 | 232, so that the row has room |
| Arcla's keys (`shortcuts.cc`, `arcla_keys.cc`, `browser_view.cc`, `keys.ts`) | Ctrl | Command; the AI panel is Control+X; Back, Forward, Bookmarks, History and Downloads start from the Mac's own keys |
| Browser keys | Chromium's accelerator table | the menu bar's items, which `arcla_keys_mac.mm` keeps in step with the shortcut editor |
| Ctrl+Tab, letting go of Ctrl (`arcla_recent_tabs.cc`) | an aura event handler | the window's events watched; the command taken in `browser_native_widget_mac.mm` |
| Ctrl+W on a Peek | accelerator | `browser_native_widget_mac.mm` |
| Links from other apps | the command line | `application:openURLs:` in `app_controller_mac.mm` |
| Ad blocker's package | `arcla\` beside the program | `Resources/arcla` in the framework |
| Update feed | `update-chromium-win64.xml` | `update-chromium-mac.xml` |
| Data folder | `%LOCALAPPDATA%\Arcla Chromium` | `~/Library/Application Support/Arcla Chromium` |
| Identity | `chromium_install_modes.h` | bundle id `app.arcla.chromium` (the Firefox build's is `app.arcla.arcla`), Keychain item `Arcla Safe Storage` |
| Icon (`brand.py`) | `chromium.ico` | `app.icns` |
| `fetch`, `build`, `ublock` scripts | `.ps1` | `.sh` |

## How it looks on a Mac

As Arc does on a Mac (`arcla.css`, `html[arcla-mac]`): the system's three window buttons at the sidebar's
top left, the sidebar button right after them and the AI panel's button after it, and Back, Forward and
Reload at the row's right end; with the sidebar hidden, its corner keeps those two buttons in the same
places. A folder's icon is filled in the space's colour and its name is bold; a tab's title is a little
heavier (500), and the sidebar has Arc's sizes there: text 14 points (the space's name 13), rows 39
high and 41 apart; the open tab's ✕ and the divider's **Clear** show only under the pointer, keeping their
place.

The tests run the browser at one pixel a point (`--force-device-scale-factor=1`), so that what they
measure is whole pixels: their windows look blurred on a Retina display. Started normally, Arcla draws at
the display's own two pixels a point.

## The tests on a Mac

The same scripts run on both, `python3 <script>.py <path to Arcla.app/Contents/MacOS/Arcla>`. Where Windows
is driven with window messages, a Mac is driven through a hook the browser has only when started with
`--arcla-test-hooks` (`arcla_test_hooks_mac.mm`; `cdp.launch` adds it): `chrome://arcla/test/...`, asked from
one of Arcla's own pages. It lists the windows, copies one (no Screen Recording permission: the browser's
own windows), says what is under a point, and sends clicks, drags and keys to a window through the
application's own queue; nothing moves the real mouse or reaches another app. The other way round, the
real mouse does not reach a test's window: with the switch on, the browser drops every mouse event but
the ones the hook posted (a sidebar grown under the real pointer would otherwise get a move with no
button down, which ends the test's drag). The system's menus take no
events but a person's, so the keys a test sends to an open menu are done to the menu itself (the arrows,
Enter, Esc), and with the switch on the browser goes on answering the tests while a menu is open
(`menu_runner_impl_cocoa.mm`). A system menu has no picture: a test that saves one saves a dot.

What differs in the scripts:

- Ctrl in a test is Command on a Mac (`cdp.py`, `_MAC_KEYS`), except where the Mac's keys are others:
  Control+Tab, Control+X for the AI panel, Command+[ and ] for Back and Forward, Command+Y for History,
  Shift+Command+J for Downloads, Option+Command+B for Bookmarks.
- The page card's top (`cdp.TOP`), the window size asked for (`cdp.outside`), the buttons' places at the
  sidebar's top row, the window's title (the page's name alone).
- The sidebar's edge is dragged with the page's own mouse events (a native drag needs a real button down).
- The shortcut editor's texts are read in Windows' words (`shortcuts.py`, `as_windows`); Option+Command+P
  and R are the browser's on a Mac, so the test uses K and E there, and Reload has no second key (F5).
- Arc's and Chrome's passwords and cookies are not brought over (below): their rows and checks are
  Windows-only, and on a Mac the tests check that nothing came.
- On a display with two pixels a point, a box's round edge is a mix of it and its shadow: `command.py`
  looks one point in.

## Known problems

- After a restart, a favourite loads at once, though it is not on screen (on Windows it waits until it is
  clicked). `arc.py` step 8 finds it: Mail, the first favourite, is asked for. An ordinary tab waits as it
  should. Not found yet.
- Command+C, V, X, A and Z in Arcla's own pages (the command bar, the sheets, the sidebar's renaming, the
  AI selection popup) are the menu bar's, as in a tab: a key the page does not use goes back to the
  browser (`HandleKeyboardEvent`), which sends it to the menu bar. No test covers it: the system hands a
  key to the menu bar only when it came from the keyboard, and the tests use none.

## Left out on the Mac for now

- Saved passwords and cookies from Arc and Chrome: their key is in the Keychain, which Arcla does not read.
  The two choices are not shown.
- Signing with an Apple Developer account.

## Still to do

- The sidebar in full screen: the room kept for the window's buttons stays.
- The favourite loaded at a restart (Known problems).
