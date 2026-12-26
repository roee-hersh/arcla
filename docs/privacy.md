# Arcla and your data

Arcla is Chromium with a different window around it. This page is about what Arcla itself adds, and the ad
blocker it comes with. Everything else (history, bookmarks, passwords, extensions, Chromium's own online
requests) works as it does in Chromium built without Google's API keys.

## Arcla runs no server

Arcla's makers receive nothing from Arcla: no account, no analytics, no crash reports of its own. Your spaces,
Boosts, archive and settings stay in your profile folder (`~/Library/Application Support/Arcla Chromium`); there
is no sync.

## Updates

About 15 seconds after each start and then every hour Arcla reads one small public file from github.com,
`update-chromium-mac.xml` beside the latest release, without cookies, to see whether there is a newer version.
The address is fixed and carries nothing about you or your computer; GitHub sees your IP address and the request,
as for any download. When it names a newer version, a Mac Arcla (from 1.3.0) downloads that release's `.dmg`
and its `SHA256SUMS-mac.txt` from the same place, also without cookies, and installs it when you relaunch or
quit. Private windows do not read it. How updates work: [updates.md](updates.md).

## GitHub folders

A GitHub folder reads github.com with the GitHub login already in the browser, as the page would if you opened
it: only GitHub's lists of your pull requests or issues, and each listed pull request's or issue's own page. To
hear changes as they happen it keeps a connection to GitHub's live-update service (`alive.github.com`), the one
GitHub's own pages use, asking only about the pull requests and issues in the folder and your notifications.
Nothing is sent anywhere else.

## AI panel

The AI panel is the provider's own chat site (Claude, ChatGPT, Gemini, Copilot or Le Chat), signed in with your
own account; that provider's privacy terms cover it. Arcla sends it nothing by itself: only when you ask, the
question you typed and, if you chose to include them, the page's title, address and text or the selected text.

## Ad blocker

Arcla comes with uBlock Origin Lite, an ordinary extension from the Chrome Web Store made by its own authors. It
filters with the browser's own rule engine from the lists inside it and downloads nothing by itself; it sends
nothing about the pages you visit. Its updates come from the Chrome Web Store, as every extension's do.
Turn it off ("Block Ads and Trackers" in the sidebar's right-click menu) or remove it on the Extensions page.

## Chromium's own requests

As any Chromium, Arcla asks Google's update service for its components and the Chrome Web Store for extension
updates, and sends what you type in the address bar to your search engine for suggestions (Settings › Search
engine; Settings › Privacy turns suggestions off). Without Google's API keys it has no browser sign-in, no sync,
and no Google Safe Browsing.
