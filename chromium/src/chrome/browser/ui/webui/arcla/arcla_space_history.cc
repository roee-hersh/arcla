// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_space_history.h"

#include <algorithm>
#include <utility>

#include "base/files/file_util.h"
#include "base/i18n/case_conversion.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/task_traits.h"
#include "base/task/thread_pool.h"
#include "base/values.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/history/history_service_factory.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/search_engines/template_url_service_factory.h"
#include "components/keyed_service/core/service_access_type.h"
#include "components/search_engines/template_url_service.h"
#include "url/gurl.h"

namespace arcla {

namespace {

const void* const kUserDataKey = &kUserDataKey;
constexpr base::FilePath::CharType kFileName[] =
    FILE_PATH_LITERAL("Arcla Space History.json");
constexpr char kProfileScope[] = "profile:";

std::optional<std::string> ReadFile(const base::FilePath& path) {
  std::string text;
  if (!base::ReadFileToString(path, &text)) {
    return std::nullopt;
  }
  return text;
}

}  // namespace

// static
SpaceHistory* SpaceHistory::For(Profile* profile) {
  if (!profile || profile->IsOffTheRecord()) {
    return nullptr;
  }
  if (auto* history =
          static_cast<SpaceHistory*>(profile->GetUserData(kUserDataKey))) {
    return history;
  }
  auto history = std::make_unique<SpaceHistory>(profile);
  SpaceHistory* raw = history.get();
  profile->SetUserData(kUserDataKey, std::move(history));
  return raw;
}

SpaceHistory::SpaceHistory(Profile* profile)
    : profile_(profile),
      writer_(profile->GetPath().Append(kFileName),
              base::ThreadPool::CreateSequencedTaskRunner(
                  {base::MayBlock(), base::TaskPriority::BEST_EFFORT,
                   base::TaskShutdownBehavior::BLOCK_SHUTDOWN}),
              base::Seconds(2)) {
  if (history::HistoryService* service = HistoryServiceFactory::GetForProfile(
          profile, ServiceAccessType::EXPLICIT_ACCESS)) {
    history_observation_.Observe(service);
  }
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce(&ReadFile, profile->GetPath().Append(kFileName)),
      base::BindOnce(&SpaceHistory::Loaded, weak_factory_.GetWeakPtr()));
}

SpaceHistory::~SpaceHistory() {
  if (writer_.HasPendingWrite()) {
    writer_.DoScheduledWrite();
  }
}

// static
std::string SpaceHistory::PageKey(const GURL& url) {
  return "u:" + url.GetWithoutRef().spec();
}

// static
std::string SpaceHistory::SearchKey(const std::u16string& terms) {
  return "q:" + base::UTF16ToUTF8(base::i18n::ToLower(
                    base::CollapseWhitespace(terms, true)));
}

std::vector<Space> SpaceHistory::Spaces() const {
  return LoadSpaces(profile_->GetPrefs());
}

bool SpaceHistory::IsOwn(const std::string& space) const {
  return std::ranges::any_of(Spaces(), [&](const Space& each) {
    return each.id == space && each.history == "own";
  });
}

// static
std::string SpaceHistory::ScopeOf(const std::vector<Space>& spaces,
                                  const std::string& space,
                                  const std::string& logins) {
  for (const Space& each : spaces) {
    if (each.id == space && each.history == "own") {
      return space;
    }
  }
  return kProfileScope + logins;
}

bool SpaceHistory::InUse(const std::vector<Space>& spaces,
                         const std::string& scope) const {
  if (scope.starts_with(kProfileScope)) {
    return ProfileOf(LoadProfiles(profile_->GetPrefs()),
                     scope.substr(std::size(kProfileScope) - 1)) != nullptr;
  }
  return std::ranges::any_of(spaces, [&](const Space& each) {
    return each.id == scope && each.history == "own";
  });
}

void SpaceHistory::Visited(const std::string& space,
                           const std::string& logins,
                           const GURL& url) {
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return;
  }
  const std::vector<Space> spaces = Spaces();
  const std::string scope = ScopeOf(spaces, space, logins);
  std::vector<std::string> keys = {PageKey(url)};
  if (const TemplateURLService* urls =
          TemplateURLServiceFactory::GetForProfile(profile_)) {
    if (const std::optional<TemplateURLService::SearchMetadata> search =
            urls->ExtractSearchMetadata(url);
        search && !search->search_terms.empty()) {
      keys.push_back(SearchKey(search->search_terms));
    }
  }
  for (std::string& key : keys) {
    if (loaded_) {
      Add(scope, key);
    } else {
      early_.emplace_back(scope, std::move(key));
    }
  }
  if (loaded_) {
    Changed();
  }
}

void SpaceHistory::Add(const std::string& space, const std::string& key) {
  std::map<std::string, base::Time>& visits = visits_[space];
  visits[key] = base::Time::Now();
  if (visits.size() <= kPerSpace) {
    return;
  }
  // The oldest tenth goes.
  std::vector<base::Time> times;
  times.reserve(visits.size());
  for (const auto& [_, when] : visits) {
    times.push_back(when);
  }
  const size_t cut = visits.size() / 10;
  std::nth_element(times.begin(), times.begin() + cut, times.end());
  const base::Time oldest = times[cut];
  std::erase_if(visits, [&](const auto& item) { return item.second < oldest; });
}

bool SpaceHistory::Allows(const std::string& space,
                          const std::string& key) const {
  const std::vector<Space> spaces = Spaces();
  auto has = [&](const std::string& scope) {
    const auto it = visits_.find(scope);
    return it != visits_.end() && it->second.contains(key);
  };
  std::string logins;
  for (const Space& each : spaces) {
    if (each.id == space) {
      logins = each.logins;
    }
  }
  const std::string scope = ScopeOf(spaces, space, logins);
  if (!scope.starts_with(kProfileScope)) {
    return has(scope);
  }
  // A space that shares its Profile's: what was visited in the Profile, and
  // what no scope in use has (history from before Profiles; pages whose
  // scope is gone).
  if (has(scope)) {
    return true;
  }
  for (const auto& [other, visits] : visits_) {
    if (other != scope && visits.contains(key) && InUse(spaces, other)) {
      return false;
    }
  }
  return true;
}

bool SpaceHistory::AllowsPage(const std::string& space, const GURL& url) const {
  return Allows(space, PageKey(url));
}

bool SpaceHistory::AllowsSearch(const std::string& space,
                                const std::u16string& terms) const {
  return Allows(space, SearchKey(terms));
}

void SpaceHistory::OnHistoryDeletions(
    history::HistoryService* history_service,
    const history::DeletionInfo& deletion_info) {
  if (deletion_info.IsAllHistory()) {
    visits_.clear();
    early_.clear();
    cleared_ = true;
  } else {
    const TemplateURLService* urls =
        TemplateURLServiceFactory::GetForProfile(profile_);
    for (const history::URLRow& row : deletion_info.deleted_rows()) {
      std::vector<std::string> keys = {PageKey(row.url())};
      if (urls) {
        if (const std::optional<TemplateURLService::SearchMetadata> search =
                urls->ExtractSearchMetadata(row.url());
            search && !search->search_terms.empty()) {
          keys.push_back(SearchKey(search->search_terms));
        }
      }
      for (auto& [_, visits] : visits_) {
        for (const std::string& key : keys) {
          visits.erase(key);
        }
      }
      std::erase_if(early_, [&](const auto& item) {
        return std::ranges::contains(keys, item.second);
      });
      if (!loaded_) {
        forgotten_.insert(forgotten_.end(), keys.begin(), keys.end());
      }
    }
  }
  if (loaded_) {
    Changed();
  }
}

void SpaceHistory::HistoryServiceBeingDeleted(
    history::HistoryService* history_service) {
  history_observation_.Reset();
}

void SpaceHistory::Loaded(std::optional<std::string> text) {
  if (text && !cleared_) {
    std::optional<base::DictValue> file = base::JSONReader::ReadDict(
        *text, base::JSON_PARSE_RFC);
    const base::DictValue* spaces = file ? file->FindDict("spaces") : nullptr;
    const std::optional<double> since =
        file ? file->FindDouble("since") : std::nullopt;
    if (since) {
      since_ = base::Time::FromSecondsSinceUnixEpoch(*since);
    }
    const int version = file ? file->FindInt("version").value_or(1) : 1;
    const base::DictValue none;
    for (const auto [space, entries] : spaces ? *spaces : none) {
      if (!entries.is_dict()) {
        continue;
      }
      std::map<std::string, base::Time>& visits = visits_[space];
      for (const auto [key, when] : entries.GetDict()) {
        if (when.is_double() || when.is_int()) {
          visits[key] =
              base::Time::FromSecondsSinceUnixEpoch(when.GetDouble());
        }
      }
    }
    // (Before Profiles, version 1, every space's visits were kept by its id:
    // a space that shares has them in its Profile's now. Once.)
    const std::vector<Space> current = version < 2 ? Spaces()
                                                   : std::vector<Space>();
    for (const Space& each : current) {
      const auto it = visits_.find(each.id);
      if (each.history == "own" || it == visits_.end()) {
        continue;
      }
      std::map<std::string, base::Time>& to =
          visits_[ScopeOf(current, each.id, each.logins)];
      for (const auto& [key, when] : it->second) {
        base::Time& kept = to[key];
        kept = std::max(kept, when);
      }
      visits_.erase(each.id);
    }
    for (auto& [_, visits] : visits_) {
      for (const std::string& key : forgotten_) {
        visits.erase(key);
      }
    }
  }
  forgotten_.clear();
  loaded_ = true;
  // (No file, or one from before Profiles: visits are kept from now.)
  const bool changed = !early_.empty() || cleared_ || since_.is_null();
  if (since_.is_null()) {
    since_ = base::Time::Now();
  }
  for (const auto& [space, key] : early_) {
    Add(space, key);
  }
  early_.clear();
  if (changed) {
    Changed();
  }
}

void SpaceHistory::ForgetProfile(const std::string& logins) {
  if (!loaded_ || logins.empty()) {
    return;
  }
  const auto it = visits_.find(kProfileScope + logins);
  if (it == visits_.end()) {
    return;
  }
  std::vector<GURL> urls;
  for (const auto& [key, when] : it->second) {
    if (!key.starts_with("u:")) {
      continue;
    }
    const bool elsewhere = std::ranges::any_of(visits_, [&](const auto& other) {
      return other.first != it->first && other.second.contains(key);
    });
    if (!elsewhere) {
      urls.emplace_back(key.substr(2));
    }
  }
  visits_.erase(it);
  if (history::HistoryService* service = HistoryServiceFactory::GetForProfile(
          profile_, ServiceAccessType::EXPLICIT_ACCESS)) {
    for (const GURL& url : urls) {
      service->QueryURLAndVisits(
          url, history::VisitQuery404sPolicy::kInclude404s,
          base::BindOnce(&SpaceHistory::ForgetIfOnlySince,
                         weak_factory_.GetWeakPtr()),
          &tracker_);
    }
  }
  Changed();
}

void SpaceHistory::ForgetIfOnlySince(history::QueryURLAndVisitsResult result) {
  if (!result.success || since_.is_null() ||
      std::ranges::any_of(result.visits, [&](const history::VisitRow& visit) {
        return visit.visit_time < since_;
      })) {
    return;
  }
  // (Visited in another scope since it was asked: kept.)
  const std::string key = PageKey(result.row.url());
  if (std::ranges::any_of(visits_, [&](const auto& scope) {
        return scope.second.contains(key);
      })) {
    return;
  }
  if (history::HistoryService* service = HistoryServiceFactory::GetForProfile(
          profile_, ServiceAccessType::EXPLICIT_ACCESS)) {
    service->DeleteURLs({result.row.url()});
  }
}

void SpaceHistory::Tidy() {
  if (loaded_) {
    Changed();
  }
}

void SpaceHistory::Changed() {
  // Spaces and Profiles gone are forgotten. (A space that shares now keeps
  // what it had of its own, for when it keeps it apart again.)
  const std::vector<Space> spaces = Spaces();
  const std::vector<SpaceProfile> profiles =
      LoadProfiles(profile_->GetPrefs());
  std::erase_if(visits_, [&](const auto& item) {
    if (item.second.empty()) {
      return true;
    }
    if (item.first.starts_with(kProfileScope)) {
      return !ProfileOf(profiles,
                        item.first.substr(std::size(kProfileScope) - 1));
    }
    return std::ranges::none_of(
        spaces, [&](const Space& each) { return each.id == item.first; });
  });
  writer_.ScheduleWrite(this);
}

std::optional<std::string> SpaceHistory::SerializeData() {
  base::DictValue spaces;
  for (const auto& [space, visits] : visits_) {
    base::DictValue entries;
    for (const auto& [key, when] : visits) {
      entries.Set(key, when.InSecondsFSinceUnixEpoch());
    }
    spaces.Set(space, std::move(entries));
  }
  std::string text;
  if (!base::JSONWriter::Write(
          base::DictValue()
              .Set("version", 2)
              .Set("since", since_.InSecondsFSinceUnixEpoch())
              .Set("spaces", std::move(spaces)),
          &text)) {
    return std::nullopt;
  }
  return text;
}

}  // namespace arcla
