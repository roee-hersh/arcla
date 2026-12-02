# Arcla

A sidebar-first desktop browser: vertical tabs, spaces with their own colours or themes, favorites, pinned tabs, folders and a command bar instead of a toolbar. Built on Firefox, as a layer over its unmodified source, so Google sign-in and Firefox extensions work.

![Arcla in the Firefox Alpenglow theme, pink fading to orange: favorites, a folder and tabs in the sidebar, and an illustrated article beside it](docs/firefox/themes/alpenglow.png)

## Download

Early test version: [Arcla 0.1.0](https://github.com/roee-hersh/arcla/releases/tag/arcla-0.1.0), built on Firefox 161.0, for Windows and Macs with Apple Silicon. Read its notes first: the apps are not signed and 0.1.0 does not update itself, the Windows installer has not been run, and the Mac app has never been opened on a Mac. Releases after it update themselves on Windows and offer the new version on a Mac ([Updates](docs/updates.md)).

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
- **Import from Arc** – in one step, on a Mac or Windows: each Arc space with its name, emoji and nearest colour, its pinned tabs, folders and split views, the favourites and, if you like, today's tabs; plus history, saved passwords and cookies (so you stay signed in). A new Arcla offers it on its first start when Arc is on the computer; later it is in the sidebar's right-click menu. Arc is only read, never changed, and a second import brings only what is new. Easels, Boosts and notes stay in Arc.
- **Updates** – on Windows Arcla downloads updates by itself, checks their signature, and a card above the space switcher offers **Restart**; on a Mac the card offers the download. A new Firefox release becomes a pull request by itself. [How, and what the maintainer sets up once](docs/updates.md).
- **Everything else is Firefox's**: history, downloads, extensions, settings.

Shortcuts added to Firefox's (`⌘` on macOS, `Ctrl` elsewhere): pin or unpin a tab `Ctrl+D`, hide or show the sidebar `Ctrl+S`, next or previous space `Ctrl+Alt+→` / `Ctrl+Alt+←`.

## Layout

- [`firefox/`](firefox/README.md) – Arcla: the interface, branding, patches, build scripts and tests. How to build it, test it and try it without a build is in its README.
- [`docs/updates.md`](docs/updates.md) – updates: how they reach people, the release steps, and the signing keys.
- [`docs/firefox-design.md`](docs/firefox-design.md) – the design. [`docs/firefox-status.md`](docs/firefox-status.md) – what was tested, and what was not. [`docs/firefox-handoff.md`](docs/firefox-handoff.md) – notes for whoever continues the work.
- [`.github/workflows/ci.yaml`](.github/workflows/ci.yaml) – CI: on every pull request and on `main` it runs the Firefox interface tests against stock Firefox 161.0 on Linux. Which ones, and which are run only by hand: [`docs/firefox-status.md`](docs/firefox-status.md).
- [`.github/workflows/firefox-watch.yaml`](.github/workflows/firefox-watch.yaml) – once a day, a pull request moving Arcla to a newer Firefox when there is one. [`.github/workflows/release.yaml`](.github/workflows/release.yaml) – builds Windows and macOS and makes a draft release when `firefox/VERSION` changes on `main`; on pull requests that change the build, builds only.

## Not built yet

Signed apps (and with them updates that need no administrator permission on Windows and that install themselves on a Mac), Google Safe Browsing (Firefox's warnings about phishing and malware sites need a key Arcla does not have), separate cookies and logins per space, tab auto-archiving.

