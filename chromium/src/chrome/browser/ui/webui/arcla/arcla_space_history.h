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
#include "base/task/cancelable_task_tracker.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/spaces.h"
#include "components/history/core/browser/history_service.h"
#include "components/history/core/browser/history_service_observer.h"

class GURL;
class Profile;

namespace arcla {

struct Space;  // spaces.h

// History per Profile, as in Arc, and per space, as a choice: which pages,
// and which searches, were visited where. Each visit is kept under its
// scope: the space's id for a space whose history is its own (Space::history
// "own"), else its Profile's ("profile:" and the Profile's id; "profile:"
// alone for Default). A space's address bar suggests only what was visited
// in its scope; Default's spaces suggest the rest of the browser's history
// too (the history from before), but not what was visited only in another
// scope. The browser's own history still has every visit (its History page
// lists them all); this only chooses what the command bar offers.
//
// Kept in the Chromium profile's folder ("Arcla Space History.json"), at most
// kPerSpace entries a scope, from the first start of an Arcla with Profiles
// (`since_`): history from before is no Profile's and every space suggests
// it (it was all shared then). What the browser's history forgets (cleared,
// or a page deleted) is forgotten here too, and a deleted Profile's are
// forgotten with it. Nothing is kept for a private window.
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

  // A page was visited in the space, in a tab with these logins (a search,
  // if it is one of the default search engine's results pages).
  void Visited(const std::string& space,
               const std::string& logins,
               const GURL& url);

  // Whether the command bar of a window showing `space` may suggest this
  // page from history, or this search from the searches made before.
  bool AllowsPage(const std::string& space, const GURL& url) const;
  bool AllowsSearch(const std::string& space,
                    const std::u16string& terms) const;
  // Whether `space` keeps its history apart.
  bool IsOwn(const std::string& space) const;
  // Forgets the scopes of spaces and Profiles that are gone.
  void Tidy();
  // A Profile deleted: its scope is forgotten, and the pages visited only in
  // it (none of their visits before `since_`, none in another scope) are
  // deleted from the browser's history too.
  void ForgetProfile(const std::string& logins);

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
  // Where a visit in the space (with these logins) is kept.
  static std::string ScopeOf(const std::vector<Space>& spaces,
                             const std::string& space,
                             const std::string& logins);
  // Whether a scope is one in use now: an own space's, or a Profile's.
  bool InUse(const std::vector<Space>& spaces, const std::string& scope) const;
  void Add(const std::string& space, const std::string& key);
  // The page's visits read: deleted from the browser's history when every
  // one was made since the file began (so in the deleted Profile).
  void ForgetIfOnlySince(history::QueryURLAndVisitsResult result);
  void Loaded(std::optional<std::string> text);
  void Changed();

  raw_ptr<Profile> profile_;
  base::ImportantFileWriter writer_;
  // Scope to key ("u:" and a page's address, "q:" and the words of a
  // search, lower case) to when it was last visited there.
  std::map<std::string, std::map<std::string, base::Time>> visits_;
  bool loaded_ = false;
  // When visits began to be kept here.
  base::Time since_;
  base::CancelableTaskTracker tracker_;
  // All history was cleared while the file was being read: it is not used.
  bool cleared_ = false;
  // Keys of pages deleted from history while the file was being read.
  std::vector<std::string> forgotten_;
  // Visits while the file was being read (scope, key), added once it has
  // been.
  std::vector<std::pair<std::string, std::string>> early_;
  base::ScopedObservation<history::HistoryService,
                          history::HistoryServiceObserver>
      history_observation_{this};
  base::WeakPtrFactory<SpaceHistory> weak_factory_{this};
};

}  // namespace arcla

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SPACE_HISTORY_H_
