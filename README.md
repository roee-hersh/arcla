# Arcla

A sidebar-first browser in the spirit of Arc, built on Chromium: vertical tabs, spaces with their own colours and
Profiles (logins, favorites and history), pinned tabs, folders, split view, Peek and a command bar instead of a
toolbar. Chrome extensions and Google sign-in work as in Chrome.

![Arcla: a space named Personal with a folder Work holding a folder Inner, tabs below the line, and a page beside it](docs/pictures/folders.png)

## Download

[Arcla 1.0](https://github.com/roee-hersh/arcla/releases/latest) for Macs with Apple Silicon, macOS 13 or newer:
open the `.dmg` and drag Arcla to Applications. The app is signed ad hoc, not with an Apple Developer ID, so
macOS refuses it the first time: open it once, then choose System Settings › Privacy & Security › **Open
Anyway**. A Mac managed by an employer may not allow that. After each new version macOS asks once for the
login password, so that Arcla can read its saved passwords and cookies again.

Arcla looks for a new version shortly after each start and then every hour and, as Arc does, downloads it in
the background: a card at the bottom of the sidebar then offers **Relaunch**, and otherwise the new version is
put in place when Arcla quits ([Updates](docs/updates.md)). Updating this way starts with 1.3.0; from an older
version, install 1.3.0 by hand once. What Arcla
sends anywhere: [privacy](docs/privacy.md).

Arcla 0.1.x was built on Firefox. That build is retired; its source is at the tag
[`arcla-0.1.6`](https://github.com/roee-hersh/arcla/tree/arcla-0.1.6). Its data is not read by Arcla 1.0:
move with **Export Spaces** there and **Import Spaces** here.

## What's in it

- **Sidebar** – the address as a pill, favorites, pinned tabs, folders and the day's tabs, newest first: a new
  tab is the first row under **New Tab**, as in Arc; **Clear** sends the unpinned tabs to the Archive. A tab's
  black logo is drawn light in a dark space. Choosing a tab fades its highlight in, as in Arc. `⌘S` hides it.
- **Pinned URL** – as in Arc, a favorite, pinned tab or folder's tab keeps the page it was saved with: browse
  away in it and its row keeps that page's icon and title, with a **/** before the title; click the icon (or
  **Back to Pinned URL** in its menu) to go back. A page under its own (a pull request's commits) is not away.
- **Spaces** – each with its own tabs, name, icon, colour and Appearance (Auto, Light, Dark). Switch with the dots
  at the bottom, two fingers sideways on the sidebar, or the shortcuts below; the **+** at the bottom makes one. A start reopens every space as it was
  left, after a crash or a force quit too.
- **Profiles** – as in Arc, a Profile holds its own cookies and sign-ins, favorites and history, so you can be
  signed in to one site as two people. Any number of spaces use one; Default is the browser's own. The space's
  **…** menu shows its Profile with a tick: pick another (Arcla asks first, in Arc's words) or **New Profile…**.
  **New Profile** and **Change Profile** are in the command bar and the File menu; **Profiles…** (the sidebar's
  menu, the command bar) lists them to rename, with how many spaces use each, **Delete this Profile** (its
  spaces go to Default; its cookies, storage and history are deleted) and **Delete unused Profiles**. A new
  space takes the Profile of the space on screen. Saved passwords, bookmarks and extensions are shared by
  every Profile.
- **History per Profile** – the address bar suggests what was visited in the space's Profile; **History → This
  Space Only** narrows it to that space.
- **Command bar** – `⌘T` opens it over the page; nothing is made until you choose. `⌘L` or a click on the pill
  edits the address in place. As in Arc, it also runs actions by name: type "new folder", "copy url as
  markdown", "dark" or "split" and press Enter.
- **Buttons in the pill** – as in Arc, at the end of the address pill: each extension you pinned in the
  extensions menu, **Copy link** and the Boosts bolt.
- **Folders** – drag tabs in and out; a folder can hold other folders. A **GitHub folder** (right-click an empty
  part of the sidebar) fills itself with your pull requests or the issues assigned to you (as in Arc, pull requests
  updated in the last 14 days, so old ones left open stay out), and stays live: it
  hears GitHub's own live updates, so a pull request that is closed, merged, made ready or asks for your review
  shows within seconds, not at the next refresh. A folder of your own becomes one with **Make a GitHub Folder**
  in its menu, and Arc's live GitHub folder comes over from Arc as one; the pull requests already in it stay as
  its rows. When GitHub leaves out an organization's pull requests until you sign in with its single sign-on,
  the folder shows a **Sign in to *organization* (SSO)** row, and fills once you have.
- **Archive** – a tab below the line not looked at for 12 hours goes to the Archive by itself (24 hours, 7 or 30
  days: per space). The box at the bottom left opens it: searchable, newest first; a click brings a tab back
  with its history.
- **Split view** – hold a dragged tab over another row until they become one, or drop a tab on the left or right
  half of the page. As in Arc, a split holds up to four pages, all side by side or all stacked: **Add Split
  View** (`⌃⇧=`) adds a blank page with the command bar over it, a tab dropped on the page's edge joins the
  split on that side, `⌃⇧-` closes the page in use, and the command bar's **Separate Page from Split View** and
  **Convert to Horizontal / Vertical Split View** take one out or stack them. Drag a divider to resize the two
  pages beside it.
- **Same tabs in every window** – as in Arc, every window shows the same favorites, pinned tabs, folders, split
  views and tabs. A tab's page is open in one window at a time: click its row in another window and the page
  comes there as it is (nothing reloads), and the window it left says **This tab is open in another window**,
  with **Bring It Here**. A tab opened, closed, pinned or put in a folder in one window is so in all; a folder
  is open or closed in each window on its own. Closing a window gives its pages to the window used last.
  Private windows and Little Arcla keep their own tabs.
- **Peek** – Shift+click a link and it opens floating over the page. In a favorite or pinned tab a link to
  another site opens there too. Keep it as a tab or a split, or `Esc` to close it.
- **AI panel** – Claude, ChatGPT, Gemini, Copilot or Le Chat beside the page, signed in on the provider's own
  site; summarize the page, ask about it, or explain a selection. One provider per space.
- **Little Arcla** – a link from another app opens in a small window with **Open in** *space*; rules per site
  (right-click the sidebar › **Links from other apps**) send a site's links to a space instead. `⌘⌥N` opens one
  for a quick search.
- **Boosts** – the ⚡ in the pill: zap parts of a site away, change its font, tint it or add your own CSS; it comes
  back on every visit.
- **Capture** – `⌘⇧2`, as in Arc: drag over a part of the page, or click one, and it is copied to the
  clipboard as a picture.
- **Downloads** – as in Arc, a button in the sidebar's bottom row, with a ring that fills while files come in, opens
  your downloads in the sidebar: filter them, click one to open it, or drag it out to Finder or any app.
- **Mini player** – a tab playing sound that you left gets a player at the bottom of the sidebar.
- **Picture-in-picture by itself** – as in Arc, a video playing in a tab you leave for another tab or space
  moves to a small window of its own, and back into the page when you return.
- **Ad blocker** – uBlock Origin Lite comes installed in every new profile, as an ordinary extension you can turn
  off or remove; **Block Ads and Trackers** in the sidebar's right-click menu.
- **Import from Arc** – each space with its pinned tabs, folders, split views and favourites, plus history and
  form fill; import again whenever you like, choosing what comes. **Import from Chrome** brings form fill
  and history, and passwords from the file Chrome exports. Arc's and Chrome's own files are only read.
- **Export Spaces** and **Import Spaces** – every space with its rows and the favourites in one JSON file.
- **Keyboard shortcuts** – right-click an empty part of the sidebar › **Keyboard Shortcuts…** changes Arcla's
  keys and the browser's most used ones.
- **Everything else is Chromium's**: extensions from the Chrome Web Store, settings, passwords,
  passkeys. No Google sign-in to the browser itself or Chrome Sync: those need Google's keys, which only
  Chrome has.

| Arcla's own shortcuts | |
|---|---|
| Command bar (a new tab) | `⌘T` |
| Edit the address | `⌘L` |
| Pin or unpin a tab | `⌘D` |
| Hide or show the sidebar | `⌘S` |
| Next / previous space | `⌘⌥→` / `⌘⌥←` |
| Go to space 1 to 9 | `⌘1 … 9` |
| Copy the page's link, without tracking parameters | `⌘⇧C` |
| Capture a part of the page | `⌘⇧2` |
| Add a page to the split view / close the page in use in it | `⌃⇧=` / `⌃⇧-` |
| Open or close the AI panel | `⌃X` |
| A Little Arcla for a quick search | `⌘⌥N` |
| In a Peek: keep it as a tab / close it | `⌘↩` / `Esc` |
| The tab used last, and back | `⌃Tab` |

**Dark**, the command bar over a new tab

![Arcla in a dark space: the command bar floating in the middle of an empty page](docs/pictures/dark-command-bar.png)

**Profiles**, the list from the sidebar's menu

![Arcla's Profiles list: Default, Work, Side, Errands and Travel, each with how many spaces use it and Delete this Profile](docs/pictures/profiles.png)

## Layout

- [`chromium/`](chromium/README.md) – Arcla: its new files (`src/`), the patch to Chromium's own files,
  branding, build and packaging scripts, and the interface tests. How each feature is built and tested is in
  its README.
- [`docs/chromium-mac.md`](docs/chromium-mac.md) – building on a Mac without Xcode, what differs from Windows,
  running the tests, known problems.
- [`docs/updates.md`](docs/updates.md) – how a new version reaches people, and the release steps.
- [`docs/privacy.md`](docs/privacy.md) – what Arcla sends anywhere.
- [`docs/firefox-design.md`](docs/firefox-design.md) – the design the sidebar's sizes and colours are measured
  against (written for the Firefox build); [`docs/chromium-port.md`](docs/chromium-port.md) – the port, feature
  by feature.
- [`.github/workflows/ci.yaml`](.github/workflows/ci.yaml) – CI: the checks that need no Chromium tree. A build
  takes hours, so the interface tests are run by hand on a build.

## Not built yet

A Developer ID signature (and with it no **Open Anyway** step, iCloud Keychain passkeys, and sign-ins that apps such as
Claude ask macOS for: those open in Safari), an Intel Mac build, a Windows release (the installer script exists: `chromium/scripts/package.ps1`), Arc's and Chrome's saved passwords and cookies on a Mac (their key is in the Keychain), syncing
spaces between computers, Google Safe Browsing (it needs a key Arcla does not have), custom JavaScript in
Boosts, Arc's panel after a capture (Save, Edit), Capture Full Page and Capture in Portrait Mode, and saved
passwords and extensions of their own for each Profile (they are shared by every Profile; the History page,
`⌘Y`, lists every Profile's visits).

## License

Arcla is open source under the [Mozilla Public License 2.0](LICENSE). That covers everything in this
repository: Arcla's code, the patches, the scripts, the tests, the documentation and its icon and pictures.

A built Arcla is Chromium with these changes, so it also contains everything Chromium contains, under
Chromium's licenses (`chrome://credits` lists them). It also ships one program that is not under the MPL:
[uBlock Origin Lite](https://github.com/uBlockOrigin/uBOL-home), the ad blocker, under the
[GNU General Public License version 3](https://www.gnu.org/licenses/gpl-3.0.html), unchanged as the Chrome Web
Store publishes it and beside the browser rather than combined with it; its licence text is inside the package.
This repository holds none of its files: the build downloads it and checks it against the SHA-256 pinned in
[`chromium/ublock.conf`](chromium/ublock.conf).

Arcla is not made or endorsed by Google or The Browser Company. Chromium is a trademark of Google LLC; Arc is The
Browser Company's. Arcla uses its own name and icon.
