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
