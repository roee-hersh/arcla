/* Arcla's default preferences. Loaded for every profile; users can still change them. */

pref("startup.homepage_override_url", "");
pref("startup.homepage_welcome_url", "");
pref("startup.homepage_welcome_url.additional", "");
pref("app.update.url.manual", "https://github.com/roee-hersh/arcla");
pref("app.update.url.details", "https://github.com/roee-hersh/arcla");
pref("devtools.selfxss.count", 5);

// Sidebar-first window: Firefox's vertical tabs, always shown and expanded, no title bar.
pref("sidebar.revamp", true);
pref("sidebar.verticalTabs", true);
pref("sidebar.visibility", "always-show");
pref("sidebar.main.tools", "");
pref("sidebar.verticalTabs.dragToPinPromo.dismissed", true);
pref("browser.tabs.inTitlebar", 1);
pref("browser.toolbars.bookmarks.visibility", "never");

// A new tab is an empty page under the command bar.
pref("browser.newtabpage.enabled", false);
pref("browser.startup.homepage", "about:blank");
pref("browser.aboutwelcome.enabled", false);
