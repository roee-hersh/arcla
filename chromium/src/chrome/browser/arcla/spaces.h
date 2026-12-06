// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_SPACES_H_
#define CHROME_BROWSER_ARCLA_SPACES_H_

#include <string>
#include <string_view>
#include <vector>

class PrefRegistrySimple;
class PrefService;

namespace arcla {

// The spaces, kept in the profile as the Firefox build keeps them
// ("arcla.spaces"): a list of {id, name, icon, color, mode}, in the
// switcher's order. Every window shares the list; each window has its own
// space on screen (the active space), kept here for the run.
inline constexpr char kSpacesPref[] = "arcla.spaces";
// Where a new window starts.
inline constexpr char kActiveSpacePref[] = "arcla.active_space";

struct Space {
  std::string id;
  std::string name;
  // An emoji, or empty.
  std::string icon;
  // One of the eight colours (kColours).
  std::string color;
  // "auto", "light" or "dark".
  std::string mode;
};

// The eight colours a space can have (THEMES in arcla.js): a hue and a
// saturation, from which the light and dark looks are made.
struct Colour {
  const char* id;
  float h;
  float s;
};
inline constexpr Colour kColours[] = {
    {"lavender", 258, 72}, {"rose", 336, 78}, {"peach", 16, 88},
    {"sand", 42, 72},      {"mint", 152, 46}, {"sky", 204, 78},
    {"ocean", 228, 74},    {"graphite", 230, 7},
};
const Colour& ColourOf(std::string_view id);

void RegisterProfilePrefs(PrefRegistrySimple* registry);

// The spaces, checked (a broken entry is left out); never empty: a profile
// with none gets the first one, "Personal", lavender.
std::vector<Space> LoadSpaces(PrefService* prefs);
void SaveSpaces(PrefService* prefs, const std::vector<Space>& spaces);
// A new space's id, as the Firefox build makes them.
std::string NewSpaceId();

// The window's space on screen (by the window's session id). Empty until the
// window's sidebar sets it.
std::string ActiveSpace(int window_id);
void SetActiveSpace(int window_id, std::string_view space_id);
void ForgetWindow(int window_id);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_SPACES_H_
