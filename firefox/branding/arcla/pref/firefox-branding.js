/* Arcla's default preferences. Loaded for every profile; users can still change them. */

pref("startup.homepage_override_url", "");
pref("startup.homepage_welcome_url", "");
pref("startup.homepage_welcome_url.additional", "");
// Updates (docs/updates.md): where to get a new version by hand when an update cannot be installed.
pref("app.update.url.manual", "https://github.com/roee-hersh/arcla/releases/latest");
pref("app.update.url.details", "https://github.com/roee-hersh/arcla/releases/latest");
// Look for an update every hour; Arcla also asks once shortly after each start (issue #90).
// (These prefs replace Firefox's branding ones, so each is set here.)
pref("app.update.interval", 3600);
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

// None of Firefox's own promos and onboarding (issue #64): they advertise Firefox's features and Mozilla's
// products, in Firefox's words ("Right-click this tab and choose Add Split View"), over Arcla's window.
// Firefox's messaging system (ASRouter) shows the feature callouts, the recommendation doorhangers (CFR),
// spotlights, infobars, what's-new and "make this your default browser" messages. Each of its four sources
// is turned off: the messages in Firefox itself, the two lists it fetches (cfr, message-groups) and the
// ones that come with experiments. With no source it has no message to show.
pref("browser.newtabpage.activity-stream.asrouter.providers.onboarding", "{\"id\":\"onboarding\",\"type\":\"local\",\"localProvider\":\"OnboardingMessageProvider\",\"enabled\":false,\"exclude\":[]}");
pref("browser.newtabpage.activity-stream.asrouter.providers.cfr", "{\"id\":\"cfr\",\"enabled\":false,\"type\":\"remote-settings\",\"collection\":\"cfr\",\"updateCycleInMs\":3600000}");
pref("browser.newtabpage.activity-stream.asrouter.providers.message-groups", "{\"id\":\"message-groups\",\"enabled\":false,\"type\":\"remote-settings\",\"collection\":\"message-groups\",\"updateCycleInMs\":3600000}");
pref("browser.newtabpage.activity-stream.asrouter.providers.messaging-experiments", "{\"id\":\"messaging-experiments\",\"enabled\":false,\"type\":\"remote-experiments\",\"updateCycleInMs\":3600000}");
// The same two switches as in Firefox's settings ("Recommend extensions as you browse", "Recommend features
// as you browse"), so the settings page shows them off too.
pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.addons", false);
pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.features", false);
pref("messaging-system.askForFeedback", false);
// The promos Firefox builds in besides: Mozilla VPN, Relay and "pin Firefox" (private windows and others),
// "More from Mozilla" in the settings, and the tours mozilla.org pages may start in the window.
pref("browser.vpn_promo.enabled", false);
pref("browser.promo.pin.enabled", false);
pref("browser.promo.relay.enabled", false);
pref("browser.preferences.moreFromMozilla", false);
pref("browser.uitour.enabled", false);
// No question at startup about being the default browser (Settings > General still has the button), and
// no "what's new" page or dialog after an update (the page's address is emptied at the top of this file).
pref("browser.shell.checkDefaultBrowser", false);
pref("browser.startup.upgradeDialog.enabled", false);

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

// A video (or anything else) going full screen switches at once, as in Arc and Chrome. Firefox fades
// the whole screen to black and back, 200 ms each way, going in and coming out (issue #76).
pref("full-screen-api.transition-duration.enter", "0 0");
pref("full-screen-api.transition-duration.leave", "0 0");

// Each space's logins are a Firefox container (arcla.js, "Logins"). Firefox's own Container Tabs setting stays
// off and cannot be changed: turning it off closes every container tab and deletes the containers' cookies.
pref("privacy.userContext.enabled", false, locked);

// Links from other apps (arcla.js, "Little Arcla and links from other apps"): arcla.links.default (where a
// link goes when no site's rule matches: "little", Little Arcla, as in Arc, unset; or "space", the space on
// screen) and arcla.links.rules (JSON [{"site": "github.com/mozilla", "to": "<space id>" or "little"}]). They
// have no default here (arcla.js has it), as arcla.peek.pinnedLinks. Both follow Firefox Sync's Settings.
pref("services.sync.prefs.sync.arcla.links.default", true);
pref("services.sync.prefs.sync.arcla.links.rules", true);
