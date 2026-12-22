# Arcla

A sidebar-first desktop browser: vertical tabs, spaces with their own colours or themes, favorites, pinned tabs, folders and a command bar instead of a toolbar. Built on Firefox, as a layer over its unmodified source, so Google sign-in and Firefox extensions work.

![Arcla in the Firefox Alpenglow theme, pink fading to orange: favorites, a folder and tabs in the sidebar, and an illustrated article beside it](docs/firefox/themes/alpenglow.png)

## Download

Early test version: the [latest Arcla release](https://github.com/roee-hersh/arcla/releases/latest), built on Firefox, for Windows and Macs with Apple Silicon. Read its notes first: the apps are not signed yet, so Windows SmartScreen warns and macOS asks before it opens Arcla the first time. Arcla updates itself on Windows and on a Mac; a Mac with Arcla 0.1.5 or older installs the next release by hand once, and from then on it updates itself too ([Updates](docs/updates.md)). What Arcla sends anywhere: [privacy](docs/privacy.md).

[Code signing policy](docs/code-signing-policy.md): Arcla plans to sign its Windows releases through SignPath Foundation's program for open-source projects. Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org). No release is signed yet.

## Themes

Each space can have its own look: one of Arcla's colours, or a Firefox theme. Hover over the space's name, open its **…** menu and choose **Look → Theme**. Firefox comes with the three shown here (Alpenglow is at the top of the page), and **Get more themes** opens Firefox's themes page. Arcla uses a theme's colours, not its pictures. The page areas show made-up sample pages.

**Dark**, with two pages in a split view

![Arcla in Firefox's Dark theme: two dark pages side by side, the one in use outlined in cyan](docs/firefox/themes/dark.png)

**Light**, with a tab in a folder open

![Arcla in Firefox's Light theme: a project board, and its tab selected in a folder in the sidebar](docs/firefox/themes/light.png)

**Choosing a theme** for a space

![The space menu with Theme chosen under Look: Light, Dark and Firefox Alpenglow, which is ticked](docs/firefox/themes/choose-a-theme.png)

## AI panel

The chat site of Claude, ChatGPT, Gemini, Copilot or Le Chat beside the page, signed in with your own account and subscription: you sign in on the provider's own page, and Arcla never sees the password or a key. Open it with the sparkle button next to the sidebar button, `Ctrl+Alt+X`, or by typing `ask …` in the command bar. Before the first question it offers to summarize the page or ask about it, and a box to ask anything, with the page or the selected text if you like; then the provider's own chat page takes over. Select text for **Explain**, or right-click it. Each space chooses its own provider, or none (space menu → **AI panel**). The panel takes the space's colours: its accent, or its Firefox theme's, on the send button, the chips and the icons, always kept readable. The chat pages here are made up.

![Arcla with the AI panel open beside an article: a white card with Claude and the space's name at the top, "Ask about Autumn on the Coast" with three suggestions, and a box to ask Claude anything](docs/firefox/themes/ai-panel.png)

In a dark space, in a conversation: the provider's page under Arcla's header

![The AI panel in a dark space: Claude's chat with a summary of the article and a follow-up question](docs/firefox/themes/ai-panel-dark.png)

## What's in it

- **Sidebar** – the address as a pill, favorites, pinned tabs, folders and the day's tabs, newest first: a new tab, or a link opened in one, is the first row under **New Tab**, as in Arc; `Clear` sends the unpinned tabs of the space to the Archive. It can be hidden.
- **Spaces** – each has its own tabs, and its own colour or Firefox theme, light or dark. Switch with the dots at the bottom, a two-finger swipe sideways on the sidebar, or the shortcuts below.
- **Logins per space** – each space can have its own cookies and sign-ins (a Firefox container), so you can be signed in to the same site as two people in two spaces; history and bookmarks stay shared. A new space starts signed out everywhere; in its **…** menu, **Logins → Shared** puts it on another space's logins instead (two Work spaces on one login). Changing it reopens the space's open tabs in place with the new logins. Favorites go with the logins: spaces that share logins share favorites. Right-click a tab for **Move to Space**; to a space with other logins, the tab opens again with those. Deleting the last space with a set of logins asks first, since those cookies are deleted. Spaces you had before this change keep Firefox's own logins together, so nobody is signed out.
- **History per space** (Chromium build) – in a space's **…** menu, **History → This Space Only** has the address bar suggest only pages and searches from that space, and the other spaces stop suggesting them; **Shared** (the default) puts it back. Chrome's History page still lists everything.
- **Command bar** – Firefox's address bar, centred for a new tab; a page's address is edited in the pill.
- **Buttons in the pill** (Chromium build) – as in Arc, one row at the end of the address pill, all alike: each extension pinned in the extensions menu (the bottom row's puzzle button; a click opens its panel there), **Copy link** (the same as the shortcut) and the Boosts bolt. A dark, colourless extension icon is drawn light in a dark space.
- **Folders** – start empty; drag tabs in and out. As in Arc, a folder can hold other folders: drop a folder on another folder's name, or right-click a folder › **New Folder Inside**; drag it above the line, or **Move Out of Folder**, to take it out. Import from Arc, Export Spaces and Import Spaces keep them so. A **GitHub folder** fills itself with your pull requests or the issues assigned to you, using its space's GitHub login (right-click an empty part of the sidebar).
- **Auto-archive** – as in Arc, a tab below the line that you have not looked at for 12 hours closes by itself and goes to the **Archive** (24 hours, 7 days or 30 days instead: the space's **…** menu, per space). Pinned tabs, folders, split views, the tab on screen, a tab playing sound and a page with something unsaved stay. The box button at the bottom left of the sidebar opens the Archive: newest first by day, searchable, this space or all spaces; click a tab to open it again with its history. It keeps 30 days. Private windows archive nothing.
- **Split view** – two pages side by side, as one row in the sidebar. Hold a dragged tab over another one for a moment, until the two rows become one, and drop it; or drag a tab out over the page and drop it on the left or right half, which shows softly where it will go, beside the page that was on screen (or use Firefox's menus, or Alt+click another tab). The split takes the place of the tab you dropped onto, pinned, unpinned or in its folder. Drag one of its two tabs away to take it out of the split: the other stays as a normal row. (A tab let go outside the window becomes a window of its own; over the page it makes a split.) Drag the split by its edge, or between its tabs, to move it whole. Rows and pages slide and fade into place, never jump (not animated with the system's reduced-motion setting).
- **Import from Arc** – in one step, on a Mac or Windows: each Arc space with its name, emoji and nearest colour, its pinned tabs, folders and split views, the favourites and, if you like, today's tabs; plus history, what you typed into forms (the emails and names a field suggests) and saved addresses, saved passwords and cookies (so you stay signed in). A new Arcla offers it on its first start when Arc is on the computer; later it is in the sidebar's right-click menu. Arc is only read, never changed. Import again whenever you like: you pick what comes, a deleted space comes back, and what is already there is not doubled. Easels, Boosts and notes stay in Arc.
- **Export Spaces** – save every space, with its name, icon, colour, logins setting, pinned tabs, folders and split views, plus the favourites, to one file (`Arcla Spaces 2026-12-05.json`), and **Import Spaces** to read it back, on this computer or another: a backup, a move without a Mozilla account, or a way to take your spaces elsewhere ([the format](docs/firefox-design.md#the-format-version-1)). Both are in the sidebar's right-click menu. An import shows what the file holds and asks first, and adds its spaces beside yours (a name in use gets a number); nothing is replaced. The file has addresses and names only, no cookies or passwords, so a space with its own logins starts signed out.
- **Updates** – Arcla looks for a new version shortly after each start and then every hour. On Windows and on a Mac it downloads updates by itself, checks their signature, and a card above the space switcher offers **Restart**. A Mac with Arcla 0.1.5 or older has no updater: its card offers the download, to install by hand once. Each release's Mac update is installed on one of GitHub's Macs before the release is made. A new Firefox release becomes a pull request by itself. [How, and what the maintainer sets up once](docs/updates.md).
- **Picture-in-picture by itself** – a video playing in a tab moves to a small window of its own when you switch to another tab or space, and back when you return (Firefox's setting, on by default in Arcla).
- **Mini player** – when a tab plays sound and you switch to another tab or space, a small player at the bottom of the sidebar shows what is playing, with the page's picture or icon, play/pause, previous and next (when the page has them) and mute; click it to go back to the tab. It goes when the sound ends or you return. A video that moved to picture-in-picture has that window instead. The update card stays right above the space dots, under the player.
- **Boosts** – change a site for yourself, as in Arc, and the change comes back on every visit: the ⚡ at the end of the address pill (or **Boost This Site…** in the sidebar's right-click menu) opens its card. **Zap something**, then click anything on the page to remove it (`Esc` or **Done** to stop); the card lists what was zapped, each with a button to bring it back. Also a font for the site, a tint over it in one of Arcla's colours, and your own CSS, applied as you type. **On/Off** turns all of a site's Boosts off at once; the ⚡ stays lit, in the space's colour, on a site that has Boosts on. A Boost belongs to one site exactly (`mail.example.com` is not `example.com`), is never applied to Firefox's or Arcla's own pages, and stays on this computer (not synced). Not made in private windows.
- **Copy a clean link** – `Ctrl+Shift+C` copies the page's address without tracking parameters (`utm_source`, `fbclid`, `gclid` and the rest of Firefox's Copy Clean Link list; the page's own parameters stay) and says so in a small note in the corner of the page.
- **AI panel** – a provider's own chat site beside the page, one per space, with a start screen to summarize the page, ask about it or ask anything, and a popup to explain a selection. Not in private windows.
- **Peek** – Shift+click a link and it opens floating over the page instead of in a new window. In a favorite or a pinned tab, a link to another site opens there too, unless you choose **Open in a new tab** under **Links in pinned tabs and favorites** in the sidebar's right-click menu; `Ctrl+click` or a middle click on such a link always opens a tab, at the top of the list, and Shift+click always a Peek. `Esc`, a click beside it or its close button closes it; its buttons keep it as a tab right under the one you were on (nothing reloads) or as a split view with it.
- **Sync** – spaces, pinned tabs, folders and favorites follow you to your other computers through Firefox Sync (sign in with a Mozilla account in Settings › Sync; "Spaces and pinned tabs" in its list). Changes merge item by item, and the later change wins; tabs below the line stay on each computer. The sidebar's right-click menu says when it last synced. With more than one window, the first window's are the ones synced.
- **Little Arcla and links from other apps** – as Arc's Little Arc and Air Traffic Control: a link from another app (a mail, a chat, a document) opens in a small window of its own, without the sidebar, with its address and an **Open in** *space* button that makes it a tab of that space (▾ for another space); closing the small window closes the page. `Ctrl+Alt+N` opens an empty one for a quick search. Rules per site (`github.com`, or with a path, `github.com/mozilla`) send its links to a chosen space as a tab, or to Little Arcla, and a default says where the rest go: Little Arcla, or the current space. All in the sidebar's right-click menu under **Links from other apps**; the rules follow Firefox Sync's Settings line. Links clicked inside Arcla are not affected.
- **Full screen** – a video goes full screen, and comes back, at once: Firefox's fade to black and back is off.
- **Ad blocker** – ads and trackers are blocked from the first start, with nothing to install: Arcla comes with [uBlock Origin](https://github.com/gorhill/uBlock), on in every new profile. Its red shield in the sidebar's top row opens its panel, whose big power switch turns it off for the site you are on; "Block Ads and Trackers" in the sidebar's right-click menu turns it off and on everywhere. It is an ordinary add-on: it updates itself from addons.mozilla.org, and about:addons can turn it off or remove it (removed, it stays removed). Like any add-on it does not run in private windows unless you allow it there. What it downloads: [privacy](docs/privacy.md#ad-blocker).
- **Everything else is Firefox's**: history, downloads, extensions, settings, syncing them, and Firefox's own tracking protection, which stays on beside the ad blocker. Firefox's own promos are off: no feature tips over the window ("Split view: a better way to multitask"), recommendations, what's-new pages, onboarding or "make this your default browser" questions.

Arcla's own shortcuts (`⌘` on macOS, `Ctrl` elsewhere). They can be changed: right-click an empty part of the sidebar and choose **Keyboard Shortcuts…**, click **Change** and press the new keys; **↺** puts one back, **Reset all** all of them. Keys another shortcut already uses are refused with its name, with an offer to swap the two; keys macOS, Windows or Firefox keep for themselves are refused. A change works at once in every window and stays after a restart.

| Arcla's own shortcuts | |
|---|---|
| Pin or unpin a tab | `Ctrl+D` |
| Hide or show the sidebar | `Ctrl+S` |
| Next space | `Ctrl+Alt+→` |
| Previous space | `Ctrl+Alt+←` |
| Go to space 1 to 9 | `Ctrl+1 … 9` (in Firefox these pick a tab) |
| Copy the page's link, without tracking parameters | `Ctrl+Shift+C` (Firefox's Inspector is still on `F12` and `Ctrl+Shift+I`) |
| Open or close the AI panel | `Ctrl+Alt+X` (`⌃X` on macOS) |
| A Little Arcla for a quick search | `Ctrl+Alt+N` (`⌘⌥N` on macOS, as in Arc) |
| In a Peek: close it | `Esc` |
| In a Peek: keep it as a tab | `Ctrl+Enter` |
| The tab used last, and back | `Ctrl+Tab` goes through the space's tabs in the order they were used, not their order in the sidebar (Firefox's; it cannot be changed) |

The same editor changes Firefox's shortcuts people use most: new tab, close tab, reopen the closed tab, edit the address, find, reload, back, forward, new window, new private window, bookmarks, history and downloads. **All of Firefox's shortcuts…** at its bottom opens Firefox's own editor (`about:keyboard`, also in Firefox's Settings) for the rest; both keep the same list, so a change in one shows in the other. Next and previous tab (`Ctrl+Page Down` / `Ctrl+Page Up`) cannot be changed.

Like Arc's, Arcla's own keys are Arcla's even inside a page: a web page that uses `Ctrl+Shift+C` (a terminal in the browser, for example) or `Ctrl+1` … `Ctrl+9` for itself does not get them. Keys an Arcla shortcut no longer uses go back to Firefox (`Ctrl+D` bookmarks the page again) and to pages.

`Shift+click` on a link opens it in Peek, not in a new window. `Ctrl+click` and a middle click open a tab, also in a favorite or a pinned tab, whose plain links to other sites open in Peek.

## Layout

- [`firefox/`](firefox/README.md) – Arcla: the interface, branding, patches, build scripts and tests. How to build it, test it and try it without a build is in its README.
- [`docs/updates.md`](docs/updates.md) – updates: how they reach people, the release steps, and the signing keys.
- [`docs/privacy.md`](docs/privacy.md) – what Arcla sends anywhere (Sync, the ad blocker's filter lists, updates).
- [`docs/code-signing-policy.md`](docs/code-signing-policy.md) – the code signing policy: who may sign a release, what is signed, and how a release is built. [`docs/signpath-application.md`](docs/signpath-application.md) – for the maintainer: applying to SignPath Foundation for free Windows code signing.
- [`LICENSE`](LICENSE) – the Mozilla Public License 2.0.
- [`docs/firefox-design.md`](docs/firefox-design.md) – the design. [`docs/firefox-status.md`](docs/firefox-status.md) – what was tested, and what was not. [`docs/firefox-handoff.md`](docs/firefox-handoff.md) – notes for whoever continues the work.
- [`.github/workflows/ci.yaml`](.github/workflows/ci.yaml) – CI: on every pull request and on `main` it runs the Firefox interface tests against stock Firefox 161.0.1 on Linux. Which ones, and which are run only by hand: [`docs/firefox-status.md`](docs/firefox-status.md).
- [`.github/workflows/firefox-watch.yaml`](.github/workflows/firefox-watch.yaml) – once a day, a pull request moving Arcla to a newer Firefox when there is one. [`.github/workflows/release.yaml`](.github/workflows/release.yaml) – builds Windows and macOS and makes a draft release when `firefox/VERSION` changes on `main`; on pull requests that change the build, builds only. Windows code signing through SignPath is built into it and switched off until SignPath Foundation accepts Arcla ([how](docs/updates.md#windows-code-signing)).

## Not built yet

Signed apps (and with them updates that need no administrator permission on Windows, and no "Open Anyway" step on a Mac): Windows signing is built into the release workflow and switched off, waiting for SignPath Foundation to accept Arcla ([code signing policy](docs/code-signing-policy.md)); Mac signing needs an Apple Developer ID. Also: Google Safe Browsing (Firefox's warnings about phishing and malware sites need a key Arcla does not have), syncing GitHub folders and the pinned tabs of a second window, AI that tidies tabs with a model on your computer, using your own API key in the AI panel instead of the provider's site, and custom JavaScript in Boosts (Arc had it; Arcla's Boosts are CSS only, and add-ons such as Violentmonkey run your own scripts on a site: [why](docs/firefox-design.md#boosts-issue-85-as-built-docsfirefox25-boosts-cardpng-25-boosts-zappng)).

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org). That is the plan for Arcla's Windows releases, once SignPath Foundation accepts the project; no release is signed yet. Who may sign a release, what is signed and how a release is built: [docs/code-signing-policy.md](docs/code-signing-policy.md).

## License

Arcla is open source under the [Mozilla Public License 2.0](LICENSE), the license of Firefox. That covers everything in this repository: the interface code, the patches, the build scripts, the tests, the documentation, and Arcla's own icon and pictures. Nothing in it is proprietary.

A built Arcla is Firefox with these changes, so it also contains everything Firefox contains, under Firefox's licenses (`about:license` in Arcla lists them). On Windows that includes a few libraries from Microsoft (the Windows App SDK), which Firefox ships too.

A built Arcla also ships one program that is not under the MPL: [uBlock Origin](https://github.com/gorhill/uBlock), the ad blocker, under the [GNU General Public License version 3](https://www.gnu.org/licenses/gpl-3.0.html). It is shipped unchanged, as the file Mozilla signed on addons.mozilla.org, beside Firefox rather than combined with it (in the build's `distribution/extensions/`); its licence text is inside that file (`LICENSE.txt`), and its source for the version shipped is on GitHub at `https://github.com/gorhill/uBlock/tree/<version>` (the version is in [`firefox/ublock.conf`](firefox/ublock.conf)). This repository holds no uBlock Origin file: the build downloads it and checks it against the SHA-256 pinned there.

Arcla is not made or endorsed by Mozilla. Firefox is a trademark of the Mozilla Foundation; Arcla uses its own name and icon, not Firefox's.
