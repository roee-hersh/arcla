// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_BOOSTS_H_
#define CHROME_BROWSER_ARCLA_BOOSTS_H_

#include <optional>
#include <string>
#include <string_view>
#include <vector>

class GURL;
class PrefRegistrySimple;
class PrefService;

namespace arcla {

// Boosts (docs/firefox-design.md, "Boosts"): a site changed for yourself,
// on every visit: elements removed (zaps), a font, a tint and CSS of your
// own. A Boost belongs to an origin (scheme, host and port) and is applied
// to every page of that origin, as a user stylesheet handed to the page's
// process when the page is loaded.

// origin -> {on, zaps, css, font, tint, sheet}.
inline constexpr char kBoostsPref[] = "arcla.boosts";

inline constexpr size_t kBoostMaxSites = 2000;
inline constexpr size_t kBoostMaxZaps = 300;
inline constexpr size_t kBoostMaxCss = 64 * 1024;
inline constexpr size_t kBoostMaxSelector = 1000;
// (zaps, font, tint and the CSS as cleaned rules)
inline constexpr size_t kBoostMaxSheet = 512 * 1024;

struct BoostSite {
  BoostSite();
  BoostSite(const BoostSite&);
  BoostSite& operator=(const BoostSite&);
  ~BoostSite();

  // All of the site's Boosts at once.
  bool on = true;
  // Selectors of the elements removed.
  std::vector<std::string> zaps;
  // The site's CSS, as it was typed.
  std::string css;
  // "", "sans", "serif", "mono" or "rounded".
  std::string font;
  // "", or one of Arcla's colours.
  std::string tint;
  // What all of that is as a stylesheet: made by the Boosts card, which has
  // a CSS parser (only whole rules of the kinds a Boost may hold, every
  // declaration !important).
  std::string sheet;

  // Nothing in it.
  bool IsEmpty() const;
};

void RegisterBoostPrefs(PrefRegistrySimple* registry);

// The origin a Boost for this address belongs to ("https://host[:port]"), or
// empty when the page cannot have Boosts (not http or https).
std::string BoostOriginOf(const GURL& url);
bool IsBoostOrigin(std::string_view origin);

std::optional<BoostSite> GetBoost(PrefService* prefs, std::string_view origin);
// Saves the site's Boosts, checked; one left with nothing is forgotten.
// False when it was not saved (not an origin, or too many sites).
bool SetBoost(PrefService* prefs, std::string_view origin, BoostSite site);
void RemoveBoost(PrefService* prefs, std::string_view origin);

// The stylesheet for a page at this address: its site's Boosts when they
// are on, else empty.
std::string BoostSheetFor(PrefService* prefs, const GURL& url);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_BOOSTS_H_
