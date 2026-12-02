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

<<<<<<< HEAD
- **Sidebar** – the address as a pill, favorites, pinned tabs, folders and the day's tabs; `Clear` sends the unpinned tabs of the space to the Archive. It can be hidden.
- **Spaces** – each has its own tabs, and its own colour or Firefox theme, light or dark. Favorites are shared by all spaces. Spaces do not separate cookies or logins.
- **Command bar** – Firefox's address bar, centred for a new tab; a page's address is edited in the pill.
- **Folders** – start empty; drag tabs in and out. A **GitHub folder** fills itself with your pull requests or the issues assigned to you, using the browser's own GitHub login (right-click an empty part of the sidebar).
- **Auto-archive** – as in Arc, a tab below the line that you have not looked at for 12 hours closes by itself and goes to the **Archive** (24 hours, 7 days or 30 days instead: the space's **…** menu, per space). Pinned tabs, folders, split views, the tab on screen, a tab playing sound and a page with something unsaved stay. The box button at the bottom left of the sidebar opens the Archive: newest first by day, searchable, this space or all spaces; click a tab to open it again with its history. It keeps 30 days. Private windows archive nothing.
=======
- **Sidebar** – the address as a pill, favorites, pinned tabs, folders and the day's tabs; `Clear` closes the unpinned tabs of the space. It can be hidden.
- **Spaces** – each has its own tabs, and its own colour or Firefox theme, light or dark. Switch with the dots at the bottom, a two-finger swipe sideways on the sidebar, or the shortcuts below.
- **Logins per space** – each space can have its own cookies and sign-ins (a Firefox container), so you can be signed in to the same site as two people in two spaces; history and bookmarks stay shared. A new space starts signed out everywhere; in its **…** menu, **Logins → Shared** puts it on another space's logins instead (two Work spaces on one login). Changing it reopens the space's open tabs in place with the new logins. Favorites go with the logins: spaces that share logins share favorites. Right-click a tab for **Move to Space**; to a space with other logins, the tab opens again with those. Deleting the last space with a set of logins asks first, since those cookies are deleted. Spaces you had before this change keep Firefox's own logins together, so nobody is signed out.
- **Command bar** – Firefox's address bar, centred for a new tab; a page's address is edited in the pill.
- **Folders** – start empty; drag tabs in and out. A **GitHub folder** fills itself with your pull requests or the issues assigned to you, using its space's GitHub login (right-click an empty part of the sidebar).
>>>>>>> origin/main
- **Split view** – two pages side by side, as one row in the sidebar. Hold a dragged tab over the middle of another one for half a second and drop it (or use Firefox's menus, or Alt+click another tab). The split takes the place of the tab you dropped onto, pinned, unpinned or in its folder, and moves as one.
- **Import from Arc** – in one step, on a Mac or Windows: each Arc space with its name, emoji and nearest colour, its pinned tabs, folders and split views, the favourites and, if you like, today's tabs; plus history, saved passwords and cookies (so you stay signed in). A new Arcla offers it on its first start when Arc is on the computer; later it is in the sidebar's right-click menu. Arc is only read, never changed, and a second import brings only what is new. Easels, Boosts and notes stay in Arc.
- **Picture-in-picture by itself** – a video playing in a tab moves to a small window of its own when you switch to another tab or space, and back when you return (Firefox's setting, on by default in Arcla).
- **Copy the link** – `Ctrl+Shift+C` copies the page's address and says so in a small note in the corner of the page.
- **Peek** – Shift+click a link and it opens floating over the page instead of in a new window. In a favorite or a pinned tab, a link to another site opens there too. `Esc`, a click beside it or its close button closes it; its buttons keep it as a tab right under the one you were on (nothing reloads) or as a split view with it.
- **Everything else is Firefox's**: history, downloads, extensions, settings.

Shortcuts added to Firefox's (`⌘` on macOS, `Ctrl` elsewhere):

| | |
|---|---|
| Pin or unpin a tab | `Ctrl+D` |
| Hide or show the sidebar | `Ctrl+S` |
| Next or previous space | `Ctrl+Alt+→` / `Ctrl+Alt+←` |
| Go to space 1 to 9 | `Ctrl+1` … `Ctrl+9` (in Firefox these pick a tab) |
| Copy the page's link | `Ctrl+Shift+C` (Firefox's Inspector is still on `F12` and `Ctrl+Shift+I`) |
| The tab used last, and back | `Ctrl+Tab` goes through the space's tabs in the order they were used, not their order in the sidebar |
| In a Peek: close it, or keep it as a tab | `Esc`, `Ctrl+Enter` |

Like Arc's, these keys are Arcla's even inside a page: a web page that uses `Ctrl+Shift+C` (a terminal in the browser, for example) or `Ctrl+1` … `Ctrl+9` for itself does not get them.

`Shift+click` on a link opens it in Peek, not in a new window.

## Layout

- [`firefox/`](firefox/README.md) – Arcla: the interface, branding, patches, build scripts and tests. How to build it, test it and try it without a build is in its README.
- [`docs/firefox-design.md`](docs/firefox-design.md) – the design. [`docs/firefox-status.md`](docs/firefox-status.md) – what was tested, and what was not. [`docs/firefox-handoff.md`](docs/firefox-handoff.md) – notes for whoever continues the work.
- [`.github/workflows/ci.yaml`](.github/workflows/ci.yaml) – CI: on every pull request and on `main` it runs the Firefox interface tests against stock Firefox 161.0 on Linux. Which ones, and which are run only by hand: [`docs/firefox-status.md`](docs/firefox-status.md).

## Not built yet

<<<<<<< HEAD
Signed apps, automatic updates, Google Safe Browsing (Firefox's warnings about phishing and malware sites need a key Arcla does not have), separate cookies and logins per space.
=======
Signed apps, automatic updates, Google Safe Browsing (Firefox's warnings about phishing and malware sites need a key Arcla does not have), tab auto-archiving.
>>>>>>> origin/main

