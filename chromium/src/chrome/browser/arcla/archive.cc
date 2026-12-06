// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/archive.h"

#include <algorithm>
#include <set>
#include <utility>

#include "base/command_line.h"
#include "base/files/file_util.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/rand_util.h"
#include "base/strings/string_number_conversions.h"
#include "base/task/sequenced_task_runner.h"
#include "base/task/task_traits.h"
#include "base/task/thread_pool.h"
#include "base/values.h"
#include "content/public/browser/browser_context.h"
#include "url/gurl.h"

namespace arcla {

namespace {

const char kUserDataKey[] = "arcla.archive";
const base::FilePath::CharType kFileName[] =
    FILE_PATH_LITERAL("arcla-archive.json");

base::TimeDelta ClockOffset() {
  const base::CommandLine* line = base::CommandLine::ForCurrentProcess();
  int seconds = 0;
  if (line->HasSwitch(kClockOffsetSwitch) &&
      base::StringToInt(line->GetSwitchValueASCII(kClockOffsetSwitch),
                        &seconds)) {
    return base::Seconds(seconds);
  }
  return base::TimeDelta();
}

bool IsWebAddress(const std::string& spec) {
  const GURL url(spec);
  return url.is_valid() && url.SchemeIsHTTPOrHTTPS();
}

std::string Clip(const std::string& text, size_t bytes) {
  // (Never in the middle of a character.)
  if (text.size() <= bytes) {
    return text;
  }
  size_t end = bytes;
  while (end > 0 && (static_cast<unsigned char>(text[end]) & 0xC0) == 0x80) {
    --end;
  }
  return text.substr(0, end);
}

std::optional<ArchiveEntry> EntryFrom(const base::Value& value) {
  const base::DictValue* dict = value.GetIfDict();
  if (!dict) {
    return std::nullopt;
  }
  const std::string* id = dict->FindString("id");
  const std::optional<double> at = dict->FindDouble("at");
  const std::string* url = dict->FindString("url");
  const base::ListValue* history = dict->FindList("history");
  if (!id || id->empty() || !at || !url || !IsWebAddress(*url) || !history) {
    return std::nullopt;
  }
  ArchiveEntry entry;
  entry.id = Clip(*id, 40);
  entry.at = base::Time::FromMillisecondsSinceUnixEpoch(*at);
  entry.url = *url;
  for (const base::Value& item : *history) {
    if (const std::string* nav = item.GetIfString(); nav && !nav->empty()) {
      entry.history.push_back(*nav);
    }
  }
  if (entry.history.empty() || entry.history.size() > Archive::kMaxHistory) {
    return std::nullopt;
  }
  entry.index = std::clamp(dict->FindInt("index").value_or(0), 0,
                           static_cast<int>(entry.history.size()) - 1);
  auto text = [&](const char* key, size_t bytes) {
    const std::string* s = dict->FindString(key);
    return s ? Clip(*s, bytes) : std::string();
  };
  entry.title = text("title", 2000);
  if (entry.title.empty()) {
    entry.title = entry.url;
  }
  entry.space = text("space", 40);
  entry.space_name = text("spaceName", 160);
  entry.why = text("why", 8) == "clear" ? "clear" : "auto";
  return entry;
}

std::optional<std::string> ReadFile(const base::FilePath& path) {
  std::string json;
  if (!base::ReadFileToString(path, &json)) {
    return std::nullopt;
  }
  return json;
}

}  // namespace

base::Time Now() {
  return base::Time::Now() + ClockOffset();
}

bool ClockMoved() {
  return !ClockOffset().is_zero();
}

ArchiveEntry::ArchiveEntry() = default;
ArchiveEntry::ArchiveEntry(const ArchiveEntry&) = default;
ArchiveEntry& ArchiveEntry::operator=(const ArchiveEntry&) = default;
ArchiveEntry::~ArchiveEntry() = default;

// static
Archive* Archive::For(content::BrowserContext* context) {
  if (auto* archive = static_cast<Archive*>(context->GetUserData(kUserDataKey))) {
    return archive;
  }
  auto archive = std::make_unique<Archive>(context->GetPath().Append(kFileName));
  Archive* raw = archive.get();
  context->SetUserData(kUserDataKey, std::move(archive));
  return raw;
}

Archive::Archive(const base::FilePath& path)
    : writer_(path,
              base::ThreadPool::CreateSequencedTaskRunner(
                  {base::MayBlock(), base::TaskPriority::BEST_EFFORT,
                   base::TaskShutdownBehavior::BLOCK_SHUTDOWN}),
              base::Seconds(1)) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce(&ReadFile, path),
      base::BindOnce(&Archive::OnRead, weak_factory_.GetWeakPtr()));
}

Archive::~Archive() {
  if (writer_.HasPendingWrite()) {
    writer_.DoScheduledWrite();
  }
}

void Archive::OnRead(std::optional<std::string> json) {
  if (json) {
    std::optional<base::Value> list =
        base::JSONReader::Read(*json, base::JSON_PARSE_RFC);
    if (list && list->is_list()) {
      const std::set<std::string> gone(gone_while_loading_.begin(),
                                       gone_while_loading_.end());
      for (const base::Value& item : list->GetList()) {
        std::optional<ArchiveEntry> entry = EntryFrom(item);
        if (entry && !gone.contains(entry->id)) {
          entries_.push_back(std::move(*entry));
        }
      }
    }
  }
  gone_while_loading_.clear();
  loaded_ = true;
  Clean();
  for (Observer& observer : observers_) {
    observer.OnArchiveChanged();
  }
}

void Archive::Clean() {
  std::stable_sort(entries_.begin(), entries_.end(),
                   [](const ArchiveEntry& a, const ArchiveEntry& b) {
                     return a.at > b.at;
                   });
  const base::Time oldest = Now() - base::Days(kKeepDays);
  std::set<std::string> seen;
  std::erase_if(entries_, [&](const ArchiveEntry& e) {
    return e.at < oldest || !seen.insert(e.id).second;
  });
  if (entries_.size() > kMax) {
    entries_.resize(kMax);
  }
}

void Archive::Changed() {
  Clean();
  if (loaded_) {
    writer_.ScheduleWrite(this);
  }
  for (Observer& observer : observers_) {
    observer.OnArchiveChanged();
  }
}

void Archive::Add(std::vector<ArchiveEntry> entries) {
  if (entries.empty()) {
    return;
  }
  entries_.insert(entries_.begin(), std::make_move_iterator(entries.begin()),
                  std::make_move_iterator(entries.end()));
  Changed();
}

std::optional<ArchiveEntry> Archive::Take(const std::string& id) {
  const auto it = std::ranges::find_if(
      entries_, [&](const ArchiveEntry& e) { return e.id == id; });
  if (it == entries_.end()) {
    return std::nullopt;
  }
  ArchiveEntry entry = std::move(*it);
  entries_.erase(it);
  if (!loaded_) {
    gone_while_loading_.push_back(id);
  }
  Changed();
  return entry;
}

void Archive::Remove(const std::string& id) {
  if (!loaded_) {
    gone_while_loading_.push_back(id);
  }
  if (std::erase_if(entries_, [&](const ArchiveEntry& e) {
        return e.id == id;
      })) {
    Changed();
  }
}

void Archive::AddObserver(Observer* observer) {
  observers_.AddObserver(observer);
}

void Archive::RemoveObserver(Observer* observer) {
  observers_.RemoveObserver(observer);
}

std::optional<std::string> Archive::SerializeData() {
  base::ListValue list;
  for (const ArchiveEntry& e : entries_) {
    base::ListValue history;
    for (const std::string& nav : e.history) {
      history.Append(nav);
    }
    list.Append(base::DictValue()
                    .Set("id", e.id)
                    .Set("title", e.title)
                    .Set("url", e.url)
                    .Set("space", e.space)
                    .Set("spaceName", e.space_name)
                    .Set("why", e.why)
                    .Set("at", e.at.InMillisecondsFSinceUnixEpoch())
                    .Set("history", std::move(history))
                    .Set("index", e.index));
  }
  return base::WriteJson(list);
}

// static
std::string Archive::NewId() {
  auto base36 = [](uint64_t n) {
    std::string out;
    do {
      out.insert(out.begin(), "0123456789abcdefghijklmnopqrstuvwxyz"[n % 36]);
      n /= 36;
    } while (n);
    return out;
  };
  return "a" +
         base36(static_cast<uint64_t>(Now().InMillisecondsSinceUnixEpoch())) +
         base36(base::RandGenerator(1000000000));
}

}  // namespace arcla
