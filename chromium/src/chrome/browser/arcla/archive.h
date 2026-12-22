// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_ARCHIVE_H_
#define CHROME_BROWSER_ARCLA_ARCHIVE_H_

#include <optional>
#include <string>
#include <vector>

#include "base/files/file_path.h"
#include "base/files/important_file_writer.h"
#include "base/memory/weak_ptr.h"
#include "base/observer_list.h"
#include "base/observer_list_types.h"
#include "base/supports_user_data.h"
#include "base/time/time.h"

namespace content {
class BrowserContext;
}

namespace arcla {

// Arcla's clock: the system's, moved ahead by --arcla-clock-offset=<seconds>
// (for tests, as the Firefox build's Arcla.now()).
inline constexpr char kClockOffsetSwitch[] = "arcla-clock-offset";
base::Time Now();
// The clock was moved (a test): the first auto-archive check comes at once.
bool ClockMoved();

// A tab in the Archive (docs/firefox-design.md, "Auto-archive").
struct ArchiveEntry {
  ArchiveEntry();
  ArchiveEntry(const ArchiveEntry&);
  ArchiveEntry& operator=(const ArchiveEntry&);
  ~ArchiveEntry();

  std::string id;
  std::string title;
  std::string url;
  // The space it was in, and that space's name then.
  std::string space;
  std::string space_name;
  // "auto" or "clear".
  std::string why;
  base::Time at;
  // Its history of http(s) pages, oldest first, each a pickled
  // sessions::SerializedNavigationEntry in base64 (no form contents); and the
  // one that was on screen.
  std::vector<std::string> history;
  int index = 0;
};

// The Archive: one file in the profile (arcla-archive.json), shared by all
// windows. 30 days, at most 1,000 tabs, newest first.
class Archive : public base::SupportsUserData::Data,
                public base::ImportantFileWriter::DataSerializer {
 public:
  class Observer : public base::CheckedObserver {
   public:
    virtual void OnArchiveChanged() = 0;
  };

  static constexpr int kKeepDays = 30;
  static constexpr size_t kMax = 1000;
  static constexpr size_t kMaxHistory = 50;

  // The profile's Archive, made (and read from its file) the first time.
  static Archive* For(content::BrowserContext* context);

  explicit Archive(const base::FilePath& path);
  Archive(const Archive&) = delete;
  Archive& operator=(const Archive&) = delete;
  ~Archive() override;

  // Read from the file yet. Until then the list is what was added meanwhile.
  bool loaded() const { return loaded_; }
  const std::vector<ArchiveEntry>& entries() const { return entries_; }

  void Add(std::vector<ArchiveEntry> entries);
  // The entry, taken out of the Archive.
  std::optional<ArchiveEntry> Take(const std::string& id);
  void Remove(const std::string& id);

  void AddObserver(Observer* observer);
  void RemoveObserver(Observer* observer);

  // base::ImportantFileWriter::DataSerializer:
  std::optional<std::string> SerializeData() override;

  // A new entry's id, as the Firefox build makes them.
  static std::string NewId();

 private:
  void OnRead(std::optional<std::string> json);
  // Newest first, none too old, none twice, at most kMax.
  void Clean();
  void Changed();

  std::vector<ArchiveEntry> entries_;
  // Taken or removed before the file was read: not to come back from it.
  std::vector<std::string> gone_while_loading_;
  bool loaded_ = false;
  base::ImportantFileWriter writer_;
  base::ObserverList<Observer> observers_;
  base::WeakPtrFactory<Archive> weak_factory_{this};
};

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_ARCHIVE_H_
