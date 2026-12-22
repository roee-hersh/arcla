// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/links.h"

#include <algorithm>
#include <map>
#include <set>
#include <utility>

#include "base/no_destructor.h"
#include "base/strings/string_util.h"
#include "base/values.h"
#include "chrome/browser/arcla/spaces.h"
#include "components/prefs/pref_registry_simple.h"
#include "components/prefs/pref_service.h"
#include "url/gurl.h"

namespace arcla {

namespace {

// Without "www." in front.
std::string HostOf(const GURL& url) {
  std::string host = base::ToLowerASCII(url.host());
  if (base::StartsWith(host, "www.")) {
    host.erase(0, 4);
  }
  return host;
}

std::map<int, bool>& Littles() {
  static base::NoDestructor<std::map<int, bool>> littles;
  return *littles;
}

std::map<int, LinkHandler>& Handlers() {
  static base::NoDestructor<std::map<int, LinkHandler>> handlers;
  return *handlers;
}

std::map<int, std::vector<std::pair<GURL, std::string>>>& Waiting() {
  static base::NoDestructor<
      std::map<int, std::vector<std::pair<GURL, std::string>>>>
      waiting;
  return *waiting;
}

void SaveLinkRules(PrefService* prefs, const std::vector<LinkRule>& rules) {
  base::ListValue list;
  for (const LinkRule& rule : rules) {
    list.Append(
        base::DictValue().Set("site", rule.site).Set("to", rule.to));
  }
  prefs->SetList(kLinkRulesPref, std::move(list));
}

}  // namespace

void RegisterLinkPrefs(PrefRegistrySimple* registry) {
  registry->RegisterListPref(kLinkRulesPref);
  registry->RegisterStringPref(kLinkDefaultPref, std::string());
}

std::string SiteOf(std::string_view text) {
  text = base::TrimWhitespaceASCII(text, base::TRIM_ALL);
  if (text.empty() ||
      std::ranges::any_of(text, [](char c) { return base::IsAsciiWhitespace(c); })) {
    return std::string();
  }
  const GURL url(text.find("://") != std::string_view::npos
                     ? std::string(text)
                     : "https://" + std::string(text));
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS() || url.host().empty() ||
      url.has_username() || url.has_password()) {
    return std::string();
  }
  std::string path(url.path());
  while (!path.empty() && path.back() == '/') {
    path.pop_back();
  }
  return HostOf(url) + path;
}

std::vector<LinkRule> LoadLinkRules(PrefService* prefs) {
  std::vector<LinkRule> rules;
  for (const base::Value& value : prefs->GetList(kLinkRulesPref)) {
    const base::DictValue* dict = value.GetIfDict();
    const std::string* site = dict ? dict->FindString("site") : nullptr;
    const std::string* to = dict ? dict->FindString("to") : nullptr;
    if (site && to && !to->empty() && SiteOf(*site) == *site) {
      rules.push_back({*site, *to});
    }
  }
  return rules;
}

bool SetLinkRule(PrefService* prefs, std::string_view site, std::string_view to) {
  const std::string clean = SiteOf(site);
  if (clean.empty() || to.empty()) {
    return false;
  }
  std::vector<LinkRule> rules = LoadLinkRules(prefs);
  std::erase_if(rules, [&](const LinkRule& r) { return r.site == clean; });
  rules.push_back({clean, std::string(to)});
  SaveLinkRules(prefs, rules);
  return true;
}

void RemoveLinkRule(PrefService* prefs, std::string_view site) {
  std::vector<LinkRule> rules = LoadLinkRules(prefs);
  std::erase_if(rules, [&](const LinkRule& r) { return r.site == site; });
  SaveLinkRules(prefs, rules);
}

const LinkRule* LinkRuleFor(const std::vector<LinkRule>& rules, const GURL& url) {
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return nullptr;
  }
  const std::string host = HostOf(url);
  const std::string path(url.path());
  const LinkRule* best = nullptr;
  for (const LinkRule& rule : rules) {
    const size_t cut = rule.site.find('/');
    const std::string rule_host = rule.site.substr(0, cut);
    const std::string rule_path =
        cut == std::string::npos ? std::string() : rule.site.substr(cut);
    if (host != rule_host && !base::EndsWith(host, "." + rule_host)) {
      continue;
    }
    if (!rule_path.empty() && path != rule_path &&
        !base::StartsWith(path, rule_path + "/")) {
      continue;
    }
    if (!best || rule.site.size() > best->site.size()) {
      best = &rule;
    }
  }
  return best;
}

std::string LinkPlace(PrefService* prefs, const GURL& url) {
  const std::vector<LinkRule> rules = LoadLinkRules(prefs);
  if (const LinkRule* rule = LinkRuleFor(rules, url)) {
    if (rule->to == kLinkToLittle) {
      return kLinkToLittle;
    }
    const std::vector<Space> spaces = LoadSpaces(prefs);
    if (std::ranges::any_of(
            spaces, [&](const Space& sp) { return sp.id == rule->to; })) {
      return rule->to;
    }
  }
  return prefs->GetString(kLinkDefaultPref) == "space" ? std::string()
                                                       : kLinkToLittle;
}

bool IsLittle(int window_id) {
  return Littles().contains(window_id);
}

void SetLittle(int window_id, bool quick) {
  Littles()[window_id] = quick;
}

bool TakeLittleQuick(int window_id) {
  auto it = Littles().find(window_id);
  if (it == Littles().end() || !it->second) {
    return false;
  }
  it->second = false;
  return true;
}

void ForgetLittle(int window_id) {
  Littles().erase(window_id);
}

void SetLinkHandler(int window_id, LinkHandler handler) {
  if (!handler) {
    Handlers().erase(window_id);
    Waiting().erase(window_id);
    return;
  }
  Handlers()[window_id] = handler;
  auto node = Waiting().extract(window_id);
  if (node) {
    for (const auto& [url, space] : node.mapped()) {
      handler.Run(url, nullptr, space);
    }
  }
}

void SendLink(int window_id, const GURL& url, const std::string& space) {
  auto it = Handlers().find(window_id);
  if (it == Handlers().end()) {
    Waiting()[window_id].emplace_back(url, space);
    return;
  }
  // (A copy: the handler may go while it runs.)
  LinkHandler handler = it->second;
  handler.Run(url, nullptr, space);
}

bool SendPage(int window_id, content::WebContents* from, const std::string& space) {
  auto it = Handlers().find(window_id);
  if (it == Handlers().end()) {
    return false;
  }
  LinkHandler handler = it->second;
  handler.Run(GURL(), from, space);
  return true;
}

LittleOpener& Opener() {
  static base::NoDestructor<LittleOpener> opener;
  return *opener;
}

void SetLittleOpener(LittleOpener opener) {
  Opener() = std::move(opener);
}

bool OpenExternalLink(int window_id, PrefService* prefs, const GURL& url) {
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return false;
  }
  const std::string to = LinkPlace(prefs, url);
  if (to == kLinkToLittle) {
    if (!Opener()) {
      return false;
    }
    Opener().Run(window_id, url);
    return true;
  }
  SendLink(window_id, url, to);
  return true;
}

}  // namespace arcla
