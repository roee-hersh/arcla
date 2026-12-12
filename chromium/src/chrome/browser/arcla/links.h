// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_LINKS_H_
#define CHROME_BROWSER_ARCLA_LINKS_H_

#include <string>
#include <string_view>
#include <vector>

#include "base/functional/callback.h"

class GURL;
class PrefRegistrySimple;
class PrefService;

namespace content {
class WebContents;
}

namespace arcla {

// Little Arcla and links from other apps (docs/firefox-design.md, "Little
// Arcla and links from other apps"). A link another app hands to Arcla goes
// where its site's rule says (a space, as an ordinary tab, or Little Arcla),
// else to the default: Little Arcla, or the space on screen.

// The rules: a list of {site, to}; `to` is a space's id or "little" (the
// Firefox build's arcla.links.rules).
inline constexpr char kLinkRulesPref[] = "arcla.links.rules";
// "space": a link with no rule opens in the space on screen. Anything else:
// in Little Arcla.
inline constexpr char kLinkDefaultPref[] = "arcla.links.default";
inline constexpr char kLinkToLittle[] = "little";
// A window that is a Little Arcla says so in its session data.
inline constexpr char kLittleKey[] = "arcla-little";

struct LinkRule {
  std::string site;
  std::string to;
};

void RegisterLinkPrefs(PrefRegistrySimple* registry);

// "github.com", or with a path "github.com/mozilla", from what was typed (an
// address or a bare site); empty when it is not a web site.
std::string SiteOf(std::string_view text);
std::vector<LinkRule> LoadLinkRules(PrefService* prefs);
// Sends `site` to `to`; a rule for the same site is replaced. False when
// `site` is not a web site.
bool SetLinkRule(PrefService* prefs, std::string_view site, std::string_view to);
void RemoveLinkRule(PrefService* prefs, std::string_view site);
// The rule for an address: the most specific one whose site is the address's
// host (or a domain above it) and whose path, if it has one, the address is
// at or under. Null with none.
const LinkRule* LinkRuleFor(const std::vector<LinkRule>& rules, const GURL& url);
// Where a link from another app goes: "little", a space's id, or empty for
// the space on screen. A rule whose space is gone is ignored.
std::string LinkPlace(PrefService* prefs, const GURL& url);

// The windows that are a Little Arcla (by session id), and those opened empty
// for a quick search (the address box takes the cursor, once).
bool IsLittle(int window_id);
void SetLittle(int window_id, bool quick);
bool TakeLittleQuick(int window_id);
void ForgetLittle(int window_id);

// A main window's sidebar takes what is sent to one of its spaces: an address
// (`from` null) or the page of a Little Arcla (`from`, moved without loading
// again). `space` empty: the space on screen. Addresses sent before the
// window's sidebar is there wait for it.
using LinkHandler = base::RepeatingCallback<void(const GURL& url,
                                                 content::WebContents* from,
                                                 const std::string& space)>;
// A null handler forgets the window.
void SetLinkHandler(int window_id, LinkHandler handler);
void SendLink(int window_id, const GURL& url, const std::string& space);
// False when the window has no sidebar to take it.
bool SendPage(int window_id, content::WebContents* from, const std::string& space);

// The windows' side opens a Little Arcla (from the main window with this
// session id); set once, when the first window is made.
using LittleOpener =
    base::RepeatingCallback<void(int main_window_id, const GURL& url)>;
void SetLittleOpener(LittleOpener opener);
// A web link from another app, about to open as a tab of the main window
// `window_id`. True when Arcla took it: to a Little Arcla, or to a space of
// that window.
bool OpenExternalLink(int window_id, PrefService* prefs, const GURL& url);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_LINKS_H_
