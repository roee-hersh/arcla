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
| `test/` | `smoke.py` (interface), `web.py` (Google sign-in page, add-on install), `dev.py` (screenshot helper), `marionette.py` (driver). |

## Install

There is no installer yet. The Linux build produces `arcla-<version>.en-US.linux-x86_64.tar.xz` (82 MB): unpack it
anywhere and run `arcla/arcla`. It is not published anywhere; you get it by building, below.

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

Other targets, from Linux: `build.sh windows-cross` (compiles and packages a zip and an installer; not yet run on
Windows) and `build.sh macos-cross` (see the status file). Each needs its Rust target
(`rustup target add x86_64-pc-windows-msvc` / `aarch64-apple-darwin`) and, for Windows, `msitools` and `libc6:i386`.

## Test

```sh
xvfb-run -a -s "-screen 0 1440x900x24" python3 firefox/test/smoke.py $ARCLA_WORK/obj-linux/dist/bin/arcla
xvfb-run -a -s "-screen 0 1440x900x24" python3 firefox/test/web.py   $ARCLA_WORK/obj-linux/dist/bin/arcla
```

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
| Spaces | New: each tab is tagged with a space (saved with the session); other spaces' tabs are hidden with Firefox's hidden-tab support. Space list and themes live in the `arcla.spaces` preference. |
| Space themes | CSS variables set from the space's colour and light/dark mode. |

Shortcuts added: next/previous space `Ctrl+Alt+→/←`, pin/unpin `Ctrl+D`, hide sidebar `Ctrl+S`
(`⌘` on macOS). Everything else is Firefox's.

## Moving to a newer Firefox

Change the three values in `upstream.conf`, run `fetch.sh` and `apply.sh`. If a patch no longer applies,
`apply.sh` stops and names it. Then run the smoke test: the interface depends on Firefox's element ids and
theme variables, which change between releases.
