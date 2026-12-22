// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/boosts.h"

#include <algorithm>
#include <utility>

#include "base/strings/string_util.h"
#include "base/values.h"
#include "components/prefs/pref_registry_simple.h"
#include "components/prefs/pref_service.h"
#include "components/prefs/scoped_user_pref_update.h"
#include "url/gurl.h"

namespace arcla {

namespace {

bool IsFont(std::string_view font) {
  return font.empty() || font == "sans" || font == "serif" || font == "mono" ||
         font == "rounded";
}

bool IsTint(std::string_view tint) {
  return tint.size() <= 20 && std::ranges::all_of(tint, [](char c) {
    return c >= 'a' && c <= 'z';
  });
}

// A site as it may be kept: what is not as it should be is left out.
BoostSite Clean(BoostSite site) {
  std::vector<std::string> zaps;
  for (std::string& zap : site.zaps) {
    if (!zap.empty() && zap.size() <= kBoostMaxSelector &&
        zaps.size() < kBoostMaxZaps && !std::ranges::contains(zaps, zap)) {
      zaps.push_back(std::move(zap));
    }
  }
  site.zaps = std::move(zaps);
  if (site.css.size() > kBoostMaxCss) {
    site.css.resize(kBoostMaxCss);
  }
  if (!IsFont(site.font)) {
    site.font.clear();
  }
  if (!IsTint(site.tint)) {
    site.tint.clear();
  }
  if (site.sheet.size() > kBoostMaxSheet) {
    site.sheet.clear();
  }
  return site;
}

BoostSite FromDict(const base::DictValue& dict) {
  BoostSite site;
  site.on = dict.FindBool("on").value_or(true);
  if (const base::ListValue* zaps = dict.FindList("zaps")) {
    for (const base::Value& zap : *zaps) {
      if (zap.is_string()) {
        site.zaps.push_back(zap.GetString());
      }
    }
  }
  auto text = [&](const char* key) {
    const std::string* value = dict.FindString(key);
    return value ? *value : std::string();
  };
  site.css = text("css");
  site.font = text("font");
  site.tint = text("tint");
  site.sheet = text("sheet");
  return Clean(std::move(site));
}

}  // namespace

BoostSite::BoostSite() = default;
BoostSite::BoostSite(const BoostSite&) = default;
BoostSite& BoostSite::operator=(const BoostSite&) = default;
BoostSite::~BoostSite() = default;

bool BoostSite::IsEmpty() const {
  return zaps.empty() && font.empty() && tint.empty() &&
         base::TrimWhitespaceASCII(css, base::TRIM_ALL).empty();
}

void RegisterBoostPrefs(PrefRegistrySimple* registry) {
  registry->RegisterDictionaryPref(kBoostsPref);
}

std::string BoostOriginOf(const GURL& url) {
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS() || url.host().empty()) {
    return std::string();
  }
  // (GURL keeps a port only when it is not the scheme's own, and an IPv6
  // host in its brackets.)
  std::string origin = std::string(url.scheme()) + "://" +
                       base::ToLowerASCII(url.host());
  if (url.has_port()) {
    origin += ":" + std::string(url.port());
  }
  return origin;
}

bool IsBoostOrigin(std::string_view origin) {
  return !origin.empty() && BoostOriginOf(GURL(origin)) == origin;
}

std::optional<BoostSite> GetBoost(PrefService* prefs, std::string_view origin) {
  const base::DictValue* dict = prefs->GetDict(kBoostsPref).FindDict(origin);
  if (!dict || !IsBoostOrigin(origin)) {
    return std::nullopt;
  }
  return FromDict(*dict);
}

bool SetBoost(PrefService* prefs, std::string_view origin, BoostSite site) {
  if (!IsBoostOrigin(origin)) {
    return false;
  }
  site = Clean(std::move(site));
  if (site.IsEmpty()) {
    RemoveBoost(prefs, origin);
    return true;
  }
  ScopedDictPrefUpdate update(prefs, kBoostsPref);
  if (!update->contains(origin) && update->size() >= kBoostMaxSites) {
    return false;
  }
  base::ListValue zaps;
  for (const std::string& zap : site.zaps) {
    zaps.Append(zap);
  }
  // (Set, not SetByDottedPath: an origin has dots.)
  update->Set(origin, base::DictValue()
                          .Set("on", site.on)
                          .Set("zaps", std::move(zaps))
                          .Set("css", site.css)
                          .Set("font", site.font)
                          .Set("tint", site.tint)
                          .Set("sheet", site.sheet));
  return true;
}

void RemoveBoost(PrefService* prefs, std::string_view origin) {
  if (!prefs->GetDict(kBoostsPref).contains(origin)) {
    return;
  }
  ScopedDictPrefUpdate update(prefs, kBoostsPref);
  update->Remove(origin);
}

std::string BoostSheetFor(PrefService* prefs, const GURL& url) {
  const std::string origin = BoostOriginOf(url);
  if (origin.empty()) {
    return std::string();
  }
  const std::optional<BoostSite> site = GetBoost(prefs, origin);
  return site && site->on && !site->IsEmpty() ? site->sheet : std::string();
}

}  // namespace arcla
