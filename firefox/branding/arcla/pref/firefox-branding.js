/* Arcla's default preferences. Loaded for every profile; users can still change them. */

pref("startup.homepage_override_url", "");
pref("startup.homepage_welcome_url", "");
pref("startup.homepage_welcome_url.additional", "");
// Updates (docs/updates.md): where to get a new version by hand when an update cannot be installed.
pref("app.update.url.manual", "https://github.com/roee-hersh/arcla/releases/latest");
pref("app.update.url.details", "https://github.com/roee-hersh/arcla/releases/latest");
// Look for an update every 12 hours. (These prefs replace Firefox's branding ones, so each is set here.)
pref("app.update.interval", 43200);
// Offer a downloaded update at once, in the sidebar's update card, not four days later on the menu button.
pref("app.update.badgeWaitTime", 0);
// Pasting into the developer console asks for confirmation first, as in release Firefox.
pref("devtools.selfxss.count", 0);

// Sidebar-first window: Firefox's vertical tabs, always shown and expanded, no title bar.
// The first two are locked: Arcla's window has no other place to list tabs.
pref("sidebar.revamp", true, locked);
pref("sidebar.verticalTabs", true, locked);
pref("sidebar.visibility", "always-show");
pref("sidebar.main.tools", "");
pref("sidebar.verticalTabs.dragToPinPromo.dismissed", true);
pref("browser.tabs.inTitlebar", 1);
pref("browser.toolbars.bookmarks.visibility", "never");

// A new tab is an empty page under the command bar.
pref("browser.newtabpage.enabled", false);
pref("browser.startup.homepage", "about:blank");
pref("browser.aboutwelcome.enabled", false);

// Closing the last tab of a space leaves the window open.
pref("browser.tabs.closeWindowWithLastTab", false);

// Open with the tabs from last time.
pref("browser.startup.page", 3);

// The command bar lists what you type for, not a default set of sites.
pref("browser.urlbar.suggest.topsites", false);
pref("browser.urlbar.trimHttps", true);
// On a search results page the bar holds the page's address like on any other page, not the search words.
pref("browser.urlbar.showSearchTerms.enabled", false);
// The results list: no "Firefox Suggest" heading and no "press Tab to search with ..." rows.
pref("browser.urlbar.groupLabels.enabled", false);
pref("browser.urlbar.suggest.engines", false);

// Folders in the sidebar are Firefox's tab groups; each belongs to the space of its tabs.
pref("browser.tabs.groups.enabled", true, locked);
// No page thumbnail popping up next to the sidebar while the pointer rests on a tab.
pref("browser.tabs.hoverPreview.enabled", false);
// Dropping a tab on another tab would make an unnamed folder of the two; folders are made on purpose.
pref("browser.tabs.dragDrop.createGroup.enabled", false, locked);

// Ctrl+Tab goes to the tab used last, then the one before, as in Arc. Tabs of other spaces are
// hidden, and Firefox leaves hidden tabs out of this list, so it stays in the space on screen.
pref("browser.ctrlTab.sortByRecentlyUsed", true);

// A video playing in a tab moves to a picture-in-picture window when you switch to another tab
// or space, and back when you return, as in Arc. Firefox's setting is under General > Browsing.
pref("media.videocontrols.picture-in-picture.enable-when-switching-tabs.enabled", true);

// Each space's logins are a Firefox container (arcla.js, "Logins"). Firefox's own Container Tabs setting stays
// off and cannot be changed: turning it off closes every container tab and deletes the containers' cookies.
pref("privacy.userContext.enabled", false, locked);
