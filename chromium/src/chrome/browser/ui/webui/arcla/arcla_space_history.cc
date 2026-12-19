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

void SpaceHistory::Visited(const std::string& space, const GURL& url) {
  if (space.empty() || !url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return;
  }
  // Nothing is kept while every space shares its history.
  if (std::ranges::none_of(Spaces(), [](const Space& each) {
        return each.history == "own";
      })) {
    return;
  }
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
      Add(space, key);
    } else {
      early_.emplace_back(space, std::move(key));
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
  auto has = [&](const std::string& id) {
    const auto it = visits_.find(id);
    return it != visits_.end() && it->second.contains(key);
  };
  for (const Space& each : spaces) {
    if (each.id == space && each.history == "own") {
      return has(space);
    }
  }
  // A space that shares: anything but what was visited only in spaces that
  // keep their history apart.
  bool in_own = false;
  for (const Space& each : spaces) {
    if (has(each.id)) {
      if (each.history != "own") {
        return true;
      }
      in_own = true;
    }
  }
  return !in_own;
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
    for (auto& [_, visits] : visits_) {
      for (const std::string& key : forgotten_) {
        visits.erase(key);
      }
    }
  }
  forgotten_.clear();
  loaded_ = true;
  const bool changed = !early_.empty() || cleared_;
  for (const auto& [space, key] : early_) {
    Add(space, key);
  }
  early_.clear();
  if (changed) {
    Changed();
  }
}

void SpaceHistory::Changed() {
  // Spaces gone are forgotten.
  const std::vector<Space> spaces = Spaces();
  std::erase_if(visits_, [&](const auto& item) {
    return item.second.empty() ||
           std::ranges::none_of(spaces, [&](const Space& each) {
             return each.id == item.first;
           });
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
          base::DictValue().Set("version", 1).Set("spaces", std::move(spaces)),
          &text)) {
    return std::nullopt;
  }
  return text;
}

}  // namespace arcla
