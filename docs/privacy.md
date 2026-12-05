# Arcla and your data

Arcla is Firefox with a different window around it. This page is about what Arcla itself adds. Everything else
(history, bookmarks, passwords, extensions, Firefox's own online services) works as it does in Firefox.

## Arcla runs no server

Arcla's makers receive nothing from Arcla: no account, no analytics, no crash reports of its own.

## Sync

If you sign in to Firefox Sync with a Mozilla account (Settings › Sync), Firefox stores what you choose to sync
on Mozilla's Sync servers, encrypted on your computer with a key that comes from your account password. Mozilla's
own [privacy notice](https://www.mozilla.org/privacy/mozilla-accounts/) covers that service.

With "Spaces and pinned tabs" ticked in "Choose what to sync" (it is on unless you untick it), Arcla adds, as
records encrypted the same way:

- each space: its name, icon, colour, light or dark, theme and place in the list;
- each folder above the line: its name, colour, whether it is open, the space it is in and its place;
- each pinned tab and favorite: its address and title, its space, folder and place, and the tab it is split with.

Tabs below the line, GitHub folders, private windows, cookies and which spaces share logins are not sent. Untick the line, or sign out of Sync, and
Arcla sends nothing more. Signing out does not delete what is on your computer.

Arcla also keeps, in your profile folder, a copy of what it last synced (`arcla-sync.json`), to tell what changed.

Arcla is not made or endorsed by Mozilla.

## GitHub folders

A GitHub folder reads github.com with the GitHub login already in the browser, as the page would if you opened it.
Nothing is sent anywhere else.

## Updates

Shortly after each start and then every hour Arcla asks github.com whether there is a newer release: Firefox's updater reads
`update-win64.xml` (Windows) or `update-mac.xml` (Mac) from the latest release, then downloads the update
from github.com. (On a Mac, Arcla 0.1.5 and older read `update-mac.xml` themselves and download nothing.) The addresses are fixed: unlike Firefox's own, they carry no version,
system or locale. GitHub sees your IP address and the request, as it would for any download.
How updates work: [updates.md](updates.md).
