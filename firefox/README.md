# Arcla on Firefox

Arcla as a layer over unmodified Firefox source, the way Zen and LibreWolf are built. Firefox's source is
never committed here: the scripts download a pinned release, lay this directory over it, and build.

Status, measurements and what is not done: [`docs/firefox-status.md`](../docs/firefox-status.md).

## What is in this directory

| | |
|---|---|
| `upstream.conf` | The Firefox release Arcla is built on (version, checksum, URL). |
| `mozconfigs/` | Build configurations: `linux`, `windows-cross`, `macos-cross`, `linux-artifact`, plus `vanilla` (unmodified Firefox) and `common` (shared options). |
| `branding/arcla/` | Arcla's names, icons and default preferences. `branding/make-icons.py` draws the icons. |
| `patches/` | Changes to Firefox's own files. Three, adding six lines and changing one: register the component, load it in the browser window, set the vendor name and keep `Firefox/NNN` in the user agent. |
| `src/` | New files, copied over the Firefox tree as is. The interface is `src/browser/components/arcla/content/arcla.css` and `arcla.js`. |
| `scripts/` | `fetch.sh`, `apply.sh`, `build.sh`, `package.sh`, `run.sh`. |
| `test/` | `preview.py` (a copy of stock Firefox with the interface, to use by hand), `smoke.py` (each feature, by calling it), `e2e.py` (the same by clicks, drags and the right-click menu, watching every drag; uses `drag.py`), `design.py` (measures the window against [the design](../docs/firefox-design.md)), `appearance.py` (a space's Light, Dark or Auto decides the whole window: sidebar, space menu, search boxes, Firefox's menus, Settings and pages, with Firefox set to the opposite; two windows; restored tabs), `tour.py` (full-window screenshots of 18 states, from a copy of a used profile with `--profile`, to be looked at), `web.py` (Google sign-in page, add-on install), `window.py` (window buttons, moving the window and dragging tabs with the real mouse; Windows only), `dev.py` (screenshot helper), `marionette.py` (driver). |

## Install

Nothing is published yet; the packages come out of the build below, in `$ARCLA_WORK/obj-<target>/dist/`.

| Platform | Package | How to run | Tested |
|---|---|---|---|
| Linux x86_64 | `arcla-<version>.en-US.linux-x86_64.tar.xz` (82 MB) | Unpack anywhere, run `arcla/arcla`. | Yes: smoke test and web check pass. |
| Windows x86_64 | `arcla-<version>.en-US.win64.installer.exe` (86 MB), or the `.zip` | Run the installer. It is unsigned: on the SmartScreen warning choose "More info", then "Run anyway". | The build itself not yet. Its interface files pass the tests on Windows 11 with `--inject` on stock Firefox. |
| macOS, Apple Silicon | `arcla-<version>.en-US.mac.dmg` (103 MB) | Copy `Arcla.app` to Applications, then run `xattr -cr /Applications/Arcla.app && codesign --force --deep --sign - /Applications/Arcla.app` once, because it is unsigned. | Not on a Mac. |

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
name. Both compile and package; neither result has been run on its own system yet. Each needs its Rust target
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

`e2e.py` takes the same arguments as `smoke.py`: it uses the sidebar by clicks, drags and the right-click menu
(synthesized inside the browser, so the real mouse is left alone) and watches every drag.

To try the interface by hand without a build, `python firefox\test\preview.py <stock Firefox folder> <new folder> --profile <empty folder>`
makes a copy of stock Firefox that loads the interface from this repository in every window, and starts it. The copy
is not remote-controlled, so sites treat it as a normal browser; the tests also run against it without `--inject`.

Screenshots land in `firefox/test/out/`. Both scripts take `--inject`, which loads the interface files into a
stock Firefox of the pinned version instead: interface work does not have to wait for a compile.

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
| Letter icons | New: a page without an icon gets the first letter of its title on a coloured tile. |
| Spaces | New: each tab is tagged with a space (saved with the session); other spaces' tabs are hidden with Firefox's hidden-tab support. Space list and themes live in the `arcla.spaces` preference. |
| Space themes | CSS variables set from the space's colour and light/dark mode. |

Shortcuts added: next/previous space `Ctrl+Alt+→/←`, pin/unpin `Ctrl+D`, hide sidebar `Ctrl+S`
(`⌘` on macOS). Everything else is Firefox's.

## Moving to a newer Firefox

Change the three values in `upstream.conf`, run `fetch.sh` and `apply.sh`. If a patch no longer applies,
`apply.sh` stops and names it. Then run the smoke test: the interface depends on Firefox's element ids and
theme variables, which change between releases.
