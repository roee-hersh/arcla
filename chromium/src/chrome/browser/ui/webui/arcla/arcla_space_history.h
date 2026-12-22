// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SPACE_HISTORY_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SPACE_HISTORY_H_

#include <map>
#include <string>
#include <vector>

#include <optional>

#include "base/files/important_file_writer.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/scoped_observation.h"
#include "base/supports_user_data.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/spaces.h"
#include "components/history/core/browser/history_service.h"
#include "components/history/core/browser/history_service_observer.h"

class GURL;
class Profile;

namespace arcla {

struct Space;  // spaces.h

// History per space, as a choice (as Arc's profiles keep it apart): which
// pages, and which searches, were visited in which space. A space whose
// history is its own (Space::history "own") has the address bar suggest only
// what was visited in it; the other spaces' address bars do not suggest what
// was visited only in such a space. The browser's own history still has
// every visit (its History page lists them all); this only chooses what the
// command bar offers.
//
// Kept in the profile's folder ("Arcla Space History.json"), for as long as
// any space keeps its history apart, at most kPerSpace entries a space;
// what the browser's history forgets (cleared, or a page deleted) is
// forgotten here too. Nothing is kept for a private window.
class SpaceHistory : public base::SupportsUserData::Data,
                     public history::HistoryServiceObserver,
                     public base::ImportantFileWriter::DataSerializer {
 public:
  static constexpr size_t kPerSpace = 5000;

  // The profile's; null for a private one.
  static SpaceHistory* For(Profile* profile);

  explicit SpaceHistory(Profile* profile);
  SpaceHistory(const SpaceHistory&) = delete;
  SpaceHistory& operator=(const SpaceHistory&) = delete;
  ~SpaceHistory() override;

  // A page was visited in the space (a search, if it is one of the default
  // search engine's results pages). Nothing is kept while no space keeps its
  // history apart.
  void Visited(const std::string& space, const GURL& url);

  // Whether the command bar of a window showing `space` may suggest this
  // page from history, or this search from the searches made before.
  bool AllowsPage(const std::string& space, const GURL& url) const;
  bool AllowsSearch(const std::string& space,
                    const std::u16string& terms) const;
  // Whether `space` keeps its history apart.
  bool IsOwn(const std::string& space) const;

  // history::HistoryServiceObserver:
  void OnHistoryDeletions(history::HistoryService* history_service,
                          const history::DeletionInfo& deletion_info) override;
  void HistoryServiceBeingDeleted(
      history::HistoryService* history_service) override;

  // base::ImportantFileWriter::DataSerializer:
  std::optional<std::string> SerializeData() override;

  // For tests: whether the file has been read.
  bool loaded() const { return loaded_; }

 private:
  static std::string PageKey(const GURL& url);
  static std::string SearchKey(const std::u16string& terms);
  bool Allows(const std::string& space, const std::string& key) const;
  std::vector<Space> Spaces() const;
  void Add(const std::string& space, const std::string& key);
  void Loaded(std::optional<std::string> text);
  void Changed();

  raw_ptr<Profile> profile_;
  base::ImportantFileWriter writer_;
  // Space id to key ("u:" and a page's address, "q:" and the words of a
  // search, lower case) to when it was last visited there.
  std::map<std::string, std::map<std::string, base::Time>> visits_;
  bool loaded_ = false;
  // All history was cleared while the file was being read: it is not used.
  bool cleared_ = false;
  // Keys of pages deleted from history while the file was being read.
  std::vector<std::string> forgotten_;
  // Visits while the file was being read, added once it has been.
  std::vector<std::pair<std::string, std::string>> early_;
  base::ScopedObservation<history::HistoryService,
                          history::HistoryServiceObserver>
      history_observation_{this};
  base::WeakPtrFactory<SpaceHistory> weak_factory_{this};
};

}  // namespace arcla

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SPACE_HISTORY_H_
