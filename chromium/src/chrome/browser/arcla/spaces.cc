// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/spaces.h"

#include "chrome/browser/arcla/adblock_constants.h"

#include "chrome/browser/arcla/arc_import.h"

#include <algorithm>
#include <map>
#include <utility>

#include "base/i18n/case_conversion.h"
#include "base/no_destructor.h"
#include "base/rand_util.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/time/time.h"
#include "base/values.h"
#include "components/prefs/pref_registry_simple.h"
#include "components/prefs/pref_service.h"

namespace arcla {

namespace {

std::map<int, std::string>& ActiveSpaces() {
  static base::NoDestructor<std::map<int, std::string>> spaces;
  return *spaces;
}

base::RepeatingCallbackList<void(int)>& ActiveSpaceCallbacks() {
  static base::NoDestructor<base::RepeatingCallbackList<void(int)>> list;
  return *list;
}

// At most `letters` characters (not bytes) of `text`.
std::string Clip(const std::string& text, size_t letters) {
  std::u16string wide = base::UTF8ToUTF16(text);
  if (wide.size() > letters) {
    wide.resize(letters);
  }
  return base::UTF16ToUTF8(wide);
}

bool IsColour(std::string_view id) {
  for (const Colour& c : kColours) {
    if (id == c.id) {
      return true;
    }
  }
  return false;
}

}  // namespace

bool IsArchiveHours(int hours) {
  for (int h : kArchiveHours) {
    if (h == hours) {
      return true;
    }
  }
  return false;
}

const Colour& ColourOf(std::string_view id) {
  for (const Colour& c : kColours) {
    if (id == c.id) {
      return c;
    }
  }
  return kColours[0];
}

void RegisterProfilePrefs(PrefRegistrySimple* registry) {
  registry->RegisterListPref(kSpacesPref);
  registry->RegisterListPref(kProfilesPref);
  registry->RegisterStringPref(kActiveSpacePref, std::string());
  registry->RegisterBooleanPref(kPeekPinnedLinksPref, true);
  registry->RegisterBooleanPref(kArcOfferPref, true);
  registry->RegisterBooleanPref(kChromeOfferPref, true);
  registry->RegisterStringPref(kGithubBasePref, "https://github.com");
  registry->RegisterDictionaryPref(kGithubFoldersPref);
  registry->RegisterBooleanPref(kAdblockInstalledPref, false);
  registry->RegisterStringPref(kUpdateOfferPref, std::string());
  registry->RegisterTimePref(kUpdateCheckedPref, base::Time());
  registry->RegisterTimePref(kCrashRestorePref, base::Time());
}

namespace {

bool IsSetId(const std::string& id) {
  // (A set's id is part of a folder's name on disk: letters and digits.)
  return !id.empty() && id.size() <= 32 &&
         std::ranges::all_of(id,
                             [](char c) { return base::IsAsciiAlphaNumeric(c); });
}

std::string LowerProfileName(std::string_view name) {
  std::u16string wide;
  base::TrimWhitespace(base::UTF8ToUTF16(name), base::TRIM_ALL, &wide);
  return base::UTF16ToUTF8(base::i18n::ToLower(wide));
}

}  // namespace

std::vector<SpaceProfile> LoadProfiles(PrefService* prefs) {
  std::vector<SpaceProfile> list = {{.id = "", .name = kDefaultProfileName}};
  for (const base::Value& entry : prefs->GetList(kProfilesPref)) {
    const base::DictValue* dict = entry.GetIfDict();
    const std::string* id = dict ? dict->FindString("id") : nullptr;
    const std::string* name = dict ? dict->FindString("name") : nullptr;
    if (!id || !IsSetId(*id) || ProfileOf(list, *id)) {
      continue;
    }
    std::string clean = name ? CleanProfileName(*name) : std::string();
    list.push_back({.id = *id,
                    .name = FreeProfileName(list, clean.empty() ? "Profile"
                                                                : clean)});
  }
  return list;
}

void SaveProfiles(PrefService* prefs, const std::vector<SpaceProfile>& list) {
  base::ListValue out;
  for (const SpaceProfile& profile : list) {
    if (IsSetId(profile.id)) {
      out.Append(
          base::DictValue().Set("id", profile.id).Set("name", profile.name));
    }
  }
  prefs->SetList(kProfilesPref, std::move(out));
}

const SpaceProfile* ProfileOf(const std::vector<SpaceProfile>& list,
                              std::string_view id) {
  for (const SpaceProfile& profile : list) {
    if (profile.id == id) {
      return &profile;
    }
  }
  return nullptr;
}

const SpaceProfile* ProfileNamed(const std::vector<SpaceProfile>& list,
                                 std::string_view name) {
  const std::string want = LowerProfileName(name);
  for (const SpaceProfile& profile : list) {
    if (LowerProfileName(profile.name) == want) {
      return &profile;
    }
  }
  return nullptr;
}

std::string CleanProfileName(std::string_view name) {
  std::u16string wide;
  base::TrimWhitespace(base::UTF8ToUTF16(name), base::TRIM_ALL, &wide);
  return Clip(base::UTF16ToUTF8(wide), 40);
}

std::string FreeProfileName(const std::vector<SpaceProfile>& list,
                            const std::string& name) {
  std::string free = name;
  for (int n = 2; ProfileNamed(list, free); ++n) {
    free = name + " " + base::NumberToString(n);
  }
  return free;
}

bool SyncProfiles(PrefService* prefs) {
  std::vector<Space> spaces = LoadSpaces(prefs);
  std::vector<SpaceProfile> list = LoadProfiles(prefs);
  bool added = false;
  // The sets in use first, so that each has its space's name as it is.
  for (const bool kept : {false, true}) {
    for (const Space& space : spaces) {
      const std::string& id = kept ? space.own : space.logins;
      if (!id.empty() && !ProfileOf(list, id)) {
        list.push_back({.id = id, .name = FreeProfileName(list, space.name)});
        added = true;
      }
    }
  }
  bool kept = false;
  for (Space& space : spaces) {
    kept |= !space.own.empty();
    space.own.clear();
  }
  if (added) {
    SaveProfiles(prefs, list);
  }
  if (kept) {
    SaveSpaces(prefs, spaces);
  }
  return added || kept;
}

namespace {

// Each profile's starting space made in this run (by its preferences, which
// are only compared).
std::map<PrefService*, std::string>& Starters() {
  static base::NoDestructor<std::map<PrefService*, std::string>> starters;
  return *starters;
}

}  // namespace

std::vector<Space> LoadSpaces(PrefService* prefs) {
  std::vector<Space> spaces;
  for (const base::Value& entry : prefs->GetList(kSpacesPref)) {
    const base::DictValue* dict = entry.GetIfDict();
    const std::string* id = dict ? dict->FindString("id") : nullptr;
    if (!id || id->empty()) {
      continue;
    }
    Space space;
    space.id = *id;
    const std::string* name = dict->FindString("name");
    space.name = name && !name->empty() ? Clip(*name, 40) : "Space";
    const std::string* icon = dict->FindString("icon");
    space.icon = icon ? Clip(*icon, 8) : "";
    const std::string* color = dict->FindString("color");
    space.color = color && IsColour(*color) ? *color : "lavender";
    const std::string* mode = dict->FindString("mode");
    space.mode = mode && (*mode == "light" || *mode == "dark") ? *mode : "auto";
    const std::optional<int> hours = dict->FindInt("archiveAfter");
    space.archive_after = hours && IsArchiveHours(*hours) ? *hours : 12;
    const std::string* ai = dict->FindString("ai");
    space.ai = ai ? Clip(*ai, 16) : "";
    const auto set_id = [&](const char* key) {
      const std::string* id = dict->FindString(key);
      return id && IsSetId(*id) ? *id : std::string();
    };
    space.logins = set_id("logins");
    space.own = set_id("ownLogins");
    if (space.own == space.logins) {
      space.own.clear();
    }
    const std::string* history = dict->FindString("history");
    space.history = history && *history == "own" ? "own" : "";
    spaces.push_back(std::move(space));
  }
  if (spaces.empty()) {
    spaces.push_back({.id = NewSpaceId(),
                      .name = "Personal",
                      .icon = "",
                      .color = "lavender",
                      .mode = "auto",
                      .archive_after = 12,
                      .ai = "",
                      .logins = "",
                      .own = "",
                      .history = ""});
    SaveSpaces(prefs, spaces);
    Starters()[prefs] = spaces[0].id;
  }
  return spaces;
}

std::string StarterSpace(PrefService* prefs) {
  const auto it = Starters().find(prefs);
  return it == Starters().end() ? std::string() : it->second;
}

void ForgetStarterSpace(PrefService* prefs) {
  Starters().erase(prefs);
}

void SaveSpaces(PrefService* prefs, const std::vector<Space>& spaces) {
  base::ListValue list;
  for (const Space& space : spaces) {
    list.Append(base::DictValue()
                    .Set("id", space.id)
                    .Set("name", space.name)
                    .Set("icon", space.icon)
                    .Set("color", space.color)
                    .Set("mode", space.mode)
                    .Set("archiveAfter", space.archive_after)
                    .Set("ai", space.ai)
                    .Set("logins", space.logins)
                    .Set("ownLogins", space.own)
                    .Set("history", space.history));
  }
  prefs->SetList(kSpacesPref, std::move(list));
}

std::string NewSpaceId() {
  // "s" + the time and a random number, both in base 36 as in arcla.js.
  auto base36 = [](uint64_t n) {
    std::string out;
    do {
      out.insert(out.begin(), "0123456789abcdefghijklmnopqrstuvwxyz"[n % 36]);
      n /= 36;
    } while (n);
    return out;
  };
  return "s" +
         base36(static_cast<uint64_t>(
             base::Time::Now().InMillisecondsSinceUnixEpoch())) +
         base36(base::RandGenerator(1000000));
}

std::string ActiveSpace(int window_id) {
  const auto found = ActiveSpaces().find(window_id);
  return found == ActiveSpaces().end() ? std::string() : found->second;
}

void SetActiveSpace(int window_id, std::string_view space_id) {
  std::string& now = ActiveSpaces()[window_id];
  if (now == space_id) {
    return;
  }
  now = std::string(space_id);
  ActiveSpaceCallbacks().Notify(window_id);
}

base::CallbackListSubscription AddActiveSpaceCallback(
    base::RepeatingCallback<void(int)> callback) {
  return ActiveSpaceCallbacks().Add(std::move(callback));
}

void ForgetWindow(int window_id) {
  ActiveSpaces().erase(window_id);
}

namespace {

std::map<int, KeyHandler>& KeyHandlers() {
  static base::NoDestructor<std::map<int, KeyHandler>> handlers;
  return *handlers;
}

}  // namespace

void SetKeyHandler(int window_id, KeyHandler handler) {
  if (handler) {
    KeyHandlers()[window_id] = std::move(handler);
  } else {
    KeyHandlers().erase(window_id);
  }
}

bool RunKey(int window_id, Key key, int place) {
  auto it = KeyHandlers().find(window_id);
  if (it == KeyHandlers().end()) {
    return false;
  }
  it->second.Run(key, place);
  return true;
}

namespace {

std::map<int, ActionHandler>& ActionHandlers() {
  static base::NoDestructor<std::map<int, ActionHandler>> handlers;
  return *handlers;
}

}  // namespace

void SetActionHandler(int window_id, ActionHandler handler) {
  if (handler) {
    ActionHandlers()[window_id] = std::move(handler);
  } else {
    ActionHandlers().erase(window_id);
  }
}

bool RunAction(int window_id, const std::string& action) {
  auto it = ActionHandlers().find(window_id);
  if (it == ActionHandlers().end()) {
    return false;
  }
  it->second.Run(action);
  return true;
}

namespace {

WindowClosingHandler& ClosingHandler() {
  static base::NoDestructor<WindowClosingHandler> handler;
  return *handler;
}

}  // namespace

void SetWindowClosingHandler(WindowClosingHandler handler) {
  ClosingHandler() = std::move(handler);
}

void WindowClosing(int window_id) {
  if (ClosingHandler()) {
    ClosingHandler().Run(window_id);
  }
}

}  // namespace arcla
