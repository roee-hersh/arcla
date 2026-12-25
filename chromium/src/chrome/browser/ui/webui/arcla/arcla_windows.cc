// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_windows.h"

#include <algorithm>
#include <utility>

#include "base/auto_reset.h"
#include "base/functional/bind.h"
#include "base/no_destructor.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/sequenced_task_runner.h"
#include "base/uuid.h"
#include "chrome/browser/arcla/links.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/lifetime/browser_shutdown.h"  // nogncheck
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/sessions/session_restore.h"
#include "chrome/browser/sessions/session_service.h"
#include "chrome/browser/sessions/session_service_factory.h"
#include "chrome/browser/ui/browser_tabrestore.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface_iterator.h"
#include "chrome/browser/ui/tabs/split_tab_metrics.h"
#include "chrome/browser/ui/tabs/tab_enums.h"
#include "chrome/browser/ui/tabs/tab_group_model.h"
#include "chrome/browser/ui/tabs/tab_model.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_placeholder_view.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/multi_contents_view.h"
#include "components/sessions/content/content_serialized_navigation_builder.h"
#include "components/sessions/content/session_tab_helper.h"
#include "components/sessions/core/serialized_navigation_entry.h"
#include "components/sessions/core/serialized_user_agent_override.h"
#include "components/split_tabs/split_tab_visual_data.h"
#include "components/tab_groups/tab_group_visual_data.h"
#include "components/tabs/public/split_tab_data.h"
#include "components/tabs/public/tab_group.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/favicon_status.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_entry.h"
#include "content/public/browser/web_contents.h"
#include "ui/base/models/image_model.h"
#include "ui/base/page_transition_types.h"
#include "url/gurl.h"
#include "url/url_constants.h"

namespace {

std::map<Profile*, ArclaWindows*>& Instances() {
  static base::NoDestructor<std::map<Profile*, ArclaWindows*>> instances;
  return *instances;
}

std::string RowOf(content::WebContents* contents) {
  return arcla::TabData::Get(contents, arcla::kRowKey);
}

bool IsPlaceholder(content::WebContents* contents) {
  return arcla::TabData::IsPlaceholder(contents);
}

int IndexOfRow(TabStripModel* model, const std::string& row) {
  if (row.empty()) {
    return TabStripModel::kNoTab;
  }
  for (int i = 0; i < model->count(); ++i) {
    if (RowOf(model->GetWebContentsAt(i)) == row) {
      return i;
    }
  }
  return TabStripModel::kNoTab;
}

// The values that are each tab's own, not the row's.
bool IsOwnKey(const std::string& key) {
  return key == arcla::kRowKey || key == arcla::kPlaceholderKey ||
         key == arcla::kLoginsKey || key == arcla::kClosedWithHistoryKey;
}

// Sets one of Arcla's values on a tab and saves it with the session.
void Save(content::WebContents* contents,
          const char* key,
          const std::string& value) {
  arcla::TabData::Set(contents, key, value);
  Profile* profile =
      Profile::FromBrowserContext(contents->GetBrowserContext());
  SessionService* session = SessionServiceFactory::GetForProfile(profile);
  const SessionID window_id =
      sessions::SessionTabHelper::IdForWindowContainingTab(contents);
  const SessionID tab_id = sessions::SessionTabHelper::IdForTab(contents);
  if (session && window_id.is_valid() && tab_id.is_valid()) {
    session->AddTabExtraData(window_id, tab_id, key, value);
  }
}

// The entry a placeholder copies: where the page is, or is going.
content::NavigationEntry* ShownEntry(content::WebContents* contents) {
  content::NavigationController& controller = contents->GetController();
  content::NavigationEntry* entry = controller.GetVisibleEntry();
  if (!entry || entry->IsInitialEntry()) {
    entry = controller.GetLastCommittedEntry();
  }
  return entry && !entry->IsInitialEntry() ? entry : nullptr;
}

std::string SplitKey(TabStripModel* model, split_tabs::SplitTabId id) {
  std::vector<std::string> rows;
  for (tabs::TabInterface* tab : model->GetSplitData(id)->ListTabs()) {
    rows.push_back(RowOf(tab->GetContents()));
  }
  return base::JoinString(rows, ",");
}

// Whether the split with these tabs can go to `to` (the index its first tab
// will have) in `model` without breaking a folder it is not in, leaving the
// folder it is in, crossing the favorites' line or breaking another split:
// the tab strip stops the browser on such a move.
bool SplitMoveFits(TabStripModel* model,
                   const std::vector<tabs::TabInterface*>& moving,
                   int to) {
  std::vector<int> rest;
  for (int i = 0; i < model->count(); ++i) {
    if (!std::ranges::contains(moving, model->GetTabAtIndex(i))) {
      rest.push_back(i);
    }
  }
  if (to < 0 || to > static_cast<int>(rest.size())) {
    return false;
  }
  const int first = model->GetIndexOfTab(moving.front());
  const bool pinned = model->IsTabPinned(first);
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(first);
  const int before = to > 0 ? rest[to - 1] : -1;
  const int after = to < static_cast<int>(rest.size()) ? rest[to] : -1;
  // (Favorites come before every other tab.)
  if ((before >= 0 && pinned && !model->IsTabPinned(before)) ||
      (after >= 0 && !pinned && model->IsTabPinned(after))) {
    return false;
  }
  const auto group_at = [&](int i) {
    return i >= 0 ? model->GetTabGroupForTab(i) : std::nullopt;
  };
  if (group) {
    if (group_at(before) != group && group_at(after) != group) {
      return false;
    }
  } else if (group_at(before) && group_at(before) == group_at(after)) {
    return false;
  }
  if (before >= 0 && after >= 0 && model->GetSplitForTab(before) &&
      model->GetSplitForTab(before) == model->GetSplitForTab(after)) {
    return false;
  }
  return true;
}

}  // namespace

// How a window's tabs stand: row by row, in order, whether it is a favorite,
// its folder and its split. A folder is known in every window by the row of
// its holder (or of its first tab), a split by its rows.
struct ArclaWindows::Shape {
  std::vector<std::string> rows;
  std::vector<bool> pinned;
  std::vector<std::optional<tab_groups::TabGroupId>> group;
  std::vector<std::optional<split_tabs::SplitTabId>> split;
  std::map<std::string, int> index;
  std::map<tab_groups::TabGroupId, std::string> group_key;
  std::map<split_tabs::SplitTabId, std::string> split_key;

  explicit Shape(TabStripModel* model) {
    if (model->group_model()) {
      for (const tab_groups::TabGroupId& id :
           model->group_model()->ListTabGroups()) {
        const gfx::Range range =
            model->group_model()->GetTabGroup(id)->ListTabs();
        std::string key;
        for (size_t i = range.start(); i < range.end(); ++i) {
          content::WebContents* contents =
              model->GetWebContentsAt(static_cast<int>(i));
          if (key.empty() || arcla::TabData::IsHolder(contents)) {
            key = RowOf(contents);
            if (arcla::TabData::IsHolder(contents)) {
              break;
            }
          }
        }
        group_key[id] = key;
      }
    }
    for (split_tabs::SplitTabId id : model->ListSplits()) {
      split_key[id] = SplitKey(model, id);
    }
    for (int i = 0; i < model->count(); ++i) {
      const std::string row = RowOf(model->GetWebContentsAt(i));
      rows.push_back(row);
      pinned.push_back(model->IsTabPinned(i));
      group.push_back(model->GetTabGroupForTab(i));
      split.push_back(model->GetSplitForTab(i));
      index.emplace(row, i);
    }
  }

  std::string GroupKeyAt(int i) const {
    return group[i] ? group_key.at(*group[i]) : std::string();
  }
  std::string SplitKeyAt(int i) const {
    return split[i] ? split_key.at(*split[i]) : std::string();
  }
};

// static
bool ArclaWindows::Shares(BrowserWindowInterface* browser) {
  return browser &&
         browser->GetType() == BrowserWindowInterface::Type::TYPE_NORMAL &&
         !browser->GetProfile()->IsOffTheRecord() &&
         !arcla::IsLittle(browser->GetSessionID().id());
}

// static
ArclaWindows* ArclaWindows::For(Profile* profile, bool make) {
  auto it = Instances().find(profile);
  if (it != Instances().end()) {
    return it->second;
  }
  if (!make) {
    return nullptr;
  }
  static bool closing_handler = false;
  if (!closing_handler) {
    closing_handler = true;
    arcla::SetWindowClosingHandler(
        base::BindRepeating(&ArclaWindows::OnWindowClosing));
  }
  ArclaWindows* made = new ArclaWindows(profile);
  Instances()[profile] = made;
  return made;
}

// static
void ArclaWindows::Add(BrowserWindowInterface* browser,
                       const void* owner,
                       base::RepeatingClosure marks_changed) {
  if (!Shares(browser)) {
    return;
  }
  For(browser->GetProfile(), /*make=*/true)
      ->AddWindow(browser, owner, std::move(marks_changed));
}

// static
void ArclaWindows::Remove(BrowserWindowInterface* browser,
                          const void* owner) {
  if (!browser) {
    return;
  }
  ArclaWindows* windows = For(browser->GetProfile(), /*make=*/false);
  if (!windows || !windows->Has(browser)) {
    return;
  }
  // (An old handler going after its window's new one came.)
  if (auto it = windows->owners_.find(browser);
      it != windows->owners_.end() && it->second != owner) {
    return;
  }
  windows->RemoveWindow(browser);
  if (windows->windows_.empty()) {
    Instances().erase(browser->GetProfile());
    delete windows;
  }
}

// static
content::WebContents* ArclaWindows::PageOf(content::WebContents* contents) {
  if (!contents || !IsPlaceholder(contents)) {
    return contents;
  }
  ArclaWindows* windows = For(
      Profile::FromBrowserContext(contents->GetBrowserContext()), false);
  if (!windows) {
    return nullptr;
  }
  const std::string row = RowOf(contents);
  for (BrowserWindowInterface* browser : windows->windows_) {
    TabStripModel* model = browser->GetTabStripModel();
    const int i = IndexOfRow(model, row);
    if (i >= 0 && !IsPlaceholder(model->GetWebContentsAt(i))) {
      return model->GetWebContentsAt(i);
    }
  }
  return nullptr;
}

// static
void ArclaWindows::BringHere(BrowserWindowInterface* browser,
                             const std::vector<content::WebContents*>& tabs) {
  ArclaWindows* windows =
      browser ? For(browser->GetProfile(), false) : nullptr;
  if (!windows || !windows->Has(browser)) {
    return;
  }
  std::vector<std::string> rows;
  for (content::WebContents* contents : tabs) {
    if (contents && IsPlaceholder(contents)) {
      rows.push_back(RowOf(contents));
    }
  }
  for (const std::string& row : rows) {
    windows->BringRowHere(browser, row);
  }
}

// static
bool ArclaWindows::IsLead(BrowserWindowInterface* browser) {
  ArclaWindows* windows =
      browser ? For(browser->GetProfile(), false) : nullptr;
  if (!windows || !windows->Has(browser)) {
    return true;
  }
  for (BrowserWindowInterface* each : windows->windows_) {
    if (!windows->leaving_.contains(each)) {
      return each == browser;
    }
  }
  return true;
}

// static
void ArclaWindows::OnWindowClosing(int window_id) {
  for (auto& [profile, windows] : Instances()) {
    if (BrowserWindowInterface* browser = windows->WindowWithId(window_id)) {
      windows->HandOver(browser);
      return;
    }
  }
}

ArclaWindows::ArclaWindows(Profile* profile) : profile_(profile) {
  data_changed_ = arcla::TabData::AddChangedCallback(base::BindRepeating(
      &ArclaWindows::OnDataChanged, base::Unretained(this)));
}

ArclaWindows::~ArclaWindows() {
  for (BrowserWindowInterface* browser : windows_) {
    browser->GetTabStripModel()->RemoveObserver(this);
  }
}

BrowserWindowInterface* ArclaWindows::WindowOf(TabStripModel* model) const {
  for (BrowserWindowInterface* browser : windows_) {
    if (browser->GetTabStripModel() == model) {
      return browser;
    }
  }
  return nullptr;
}

BrowserWindowInterface* ArclaWindows::WindowWithId(int window_id) const {
  for (BrowserWindowInterface* browser : windows_) {
    if (browser->GetSessionID().id() == window_id) {
      return browser;
    }
  }
  return nullptr;
}

bool ArclaWindows::Has(BrowserWindowInterface* browser) const {
  return std::ranges::find(windows_, browser) != windows_.end();
}

std::vector<BrowserWindowInterface*> ArclaWindows::ByActivation() const {
  std::vector<BrowserWindowInterface*> list;
  ForEachCurrentBrowserWindowInterfaceOrderedByActivation(
      [&](BrowserWindowInterface* browser) {
        if (Has(browser) && !leaving_.contains(browser)) {
          list.push_back(browser);
        }
        return true;
      });
  // (Any the system does not list yet, last.)
  for (BrowserWindowInterface* browser : windows_) {
    if (!leaving_.contains(browser) && !std::ranges::contains(list, browser)) {
      list.push_back(browser);
    }
  }
  return list;
}

void ArclaWindows::AddWindow(BrowserWindowInterface* browser,
                             const void* owner,
                             base::RepeatingClosure marks_changed) {
  owners_[browser] = owner;
  marks_changed_[browser] = std::move(marks_changed);
  if (Has(browser)) {
    // Its sidebar started again before the old one went: its new sidebar
    // draws the rows as the others have them.
    MarkDirty(browser);
    for (BrowserWindowInterface* other : ByActivation()) {
      if (other != browser) {
        MarkDirty(other);
        break;
      }
    }
    return;
  }
  // Whether it shared before in this run (its sidebar started again).
  const bool was_joined = joined_.contains(browser->GetSessionID().id());
  // The window the rows come from: the one used last.
  const std::vector<BrowserWindowInterface*> before = ByActivation();
  windows_.push_back(browser);
  browser->GetTabStripModel()->AddObserver(this);
  if (!before.empty()) {
    // The rows the others have.
    std::set<std::string> known;
    for (BrowserWindowInterface* other : before) {
      TabStripModel* model = other->GetTabStripModel();
      for (int i = 0; i < model->count(); ++i) {
        known.insert(RowOf(model->GetWebContentsAt(i)));
      }
    }
    known.erase(std::string());
    TabStripModel* here = browser->GetTabStripModel();
    if (was_joined) {
      // Back after its sidebar started again: the placeholders of rows the
      // others no longer have were closed meanwhile and close here too; its
      // tabs with no row yet are new and go to the others; the others' order
      // stands.
      {
        base::AutoReset<int> applying(&applying_, applying_ + 1);
        for (int i = here->count() - 1; i >= 0; --i) {
          content::WebContents* contents = here->GetWebContentsAt(i);
          const std::string row = RowOf(contents);
          // (Only placeholders: a page is never lost, it goes to the others.)
          if (!row.empty() && !known.contains(row) && IsPlaceholder(contents) &&
              here->count() > 1) {
            here->CloseWebContentsAt(i, TabCloseTypes::CLOSE_NONE);
          }
        }
      }
      MarkDirty(browser);
      MarkDirty(before.front());
    } else {
      // A new window: its rows first (all new to it), then its own (its new
      // tab) to the others.
      MarkDirty(before.front());
      MarkDirty(browser);
    }
  }
  joined_.insert(browser->GetSessionID().id());
  settle_timer_.Start(FROM_HERE, base::Seconds(1),
                      base::BindOnce(&ArclaWindows::Settle,
                                     base::Unretained(this)));
}

void ArclaWindows::RemoveWindow(BrowserWindowInterface* browser) {
  browser->GetTabStripModel()->RemoveObserver(this);
  std::erase(windows_, browser);
  std::erase(dirty_, browser);
  structural_.erase(browser);
  leaving_.erase(browser);
  data_rows_.erase(browser);
  marks_changed_.erase(browser);
  owners_.erase(browser);
}

void ArclaWindows::MarkDirty(BrowserWindowInterface* browser,
                             bool structure) {
  if (!browser || leaving_.contains(browser)) {
    return;
  }
  if (structure) {
    // The window whose rows changed last is the model last (its change
    // stands).
    std::erase(dirty_, browser);
    dirty_.push_back(browser);
    structural_.insert(browser);
  } else if (!std::ranges::contains(dirty_, browser)) {
    dirty_.insert(dirty_.begin(), browser);
  }
  if (!flush_queued_) {
    flush_queued_ = true;
    // (The model takes no changes while it tells of one.)
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE,
        base::BindOnce(&ArclaWindows::Flush, weak_factory_.GetWeakPtr()));
  }
}

void ArclaWindows::OnDataChanged(content::WebContents* contents) {
  if (copying_) {
    return;
  }
  tabs::TabInterface* tab = tabs::TabInterface::MaybeGetFromContents(contents);
  BrowserWindowInterface* browser =
      tab ? tab->GetBrowserWindowInterface() : nullptr;
  if (!browser || !Has(browser) || leaving_.contains(browser)) {
    return;
  }
  const std::string row = RowOf(contents);
  if (row.empty()) {
    return;
  }
  data_rows_[browser].insert(row);
  MarkDirty(browser, /*structure=*/false);
}

void ArclaWindows::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  BrowserWindowInterface* browser = WindowOf(tab_strip_model);
  if (!browser || applying_ || leaving_.contains(browser) ||
      tab_strip_model->closing_all()) {
    return;
  }
  switch (change.type()) {
    case TabStripModelChange::kInserted:
      for (const auto& added : change.GetInsert()->contents) {
        fresh_.insert(added.contents.get());
        // A row closed and opened again (Reopen Closed Tab).
        closed_.erase(RowOf(added.contents));
        closed_with_history_.erase(RowOf(added.contents));
      }
      MarkDirty(browser);
      break;
    case TabStripModelChange::kRemoved:
      for (const auto& removed : change.GetRemove()->contents) {
        if (removed.remove_reason != TabRemovedReason::kDeleted &&
            removed.remove_reason !=
                TabRemovedReason::kDeletedAndExpandSidePanel) {
          continue;
        }
        const std::string row = RowOf(removed.contents);
        // (A tab opened again in its place, with other logins, keeps it.)
        if (!row.empty() && IndexOfRow(tab_strip_model, row) < 0) {
          closed_.insert(row);
          if (!arcla::TabData::Get(removed.contents,
                                   arcla::kClosedWithHistoryKey)
                   .empty()) {
            closed_with_history_.insert(row);
          }
        }
      }
      MarkDirty(browser);
      break;
    case TabStripModelChange::kReplaced: {
      // A tab given a new page in its place (discarded) stays the same row.
      const auto* replace = change.GetReplace();
      if (RowOf(replace->new_contents).empty()) {
        base::AutoReset<int> copying(&copying_, copying_ + 1);
        for (const auto& [key, value] :
             arcla::TabData::All(replace->old_contents)) {
          Save(replace->new_contents, key.c_str(), value);
        }
      }
      MarkDirty(browser);
      break;
    }
    case TabStripModelChange::kMoved:
      MarkDirty(browser);
      break;
    case TabStripModelChange::kSelectionOnly:
      break;
  }
  if (selection.active_tab_changed()) {
    content::WebContents* shown = selection.new_contents;
    // A placeholder chosen: its page comes here. (Not one the browser
    // brought on screen because the tab on screen closed or was replaced:
    // that shows the placeholder.)
    if (shown && IsPlaceholder(shown) && !selection.selected_tabs_were_removed &&
        !(selection.reason & TabStripModelObserver::CHANGE_REASON_REPLACED) &&
        change.type() != TabStripModelChange::kRemoved) {
      base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
          FROM_HERE,
          base::BindOnce(&ArclaWindows::PullOnScreen,
                         weak_factory_.GetWeakPtr(),
                         browser->GetSessionID().id(), RowOf(shown)));
    }
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE, base::BindOnce(&ArclaWindows::UpdateOverlays,
                                  weak_factory_.GetWeakPtr()));
  }
}

void ArclaWindows::OnTabChangedAt(tabs::TabInterface* tab,
                                  TabChangeType change_type) {
  if (applying_ || change_type != TabChangeType::kAll || !tab ||
      IsPlaceholder(tab->GetContents())) {
    return;
  }
  const std::string row = RowOf(tab->GetContents());
  if (row.empty()) {
    return;
  }
  refresh_rows_.insert(row);
  if (!refresh_timer_.IsRunning()) {
    refresh_timer_.Start(FROM_HERE, base::Milliseconds(200),
                         base::BindOnce(&ArclaWindows::RefreshQueued,
                                        base::Unretained(this)));
  }
}

void ArclaWindows::OnTabGroupChanged(const TabGroupChange& change) {
  if (applying_ || !change.model || change.model->closing_all()) {
    return;
  }
  if (change.type == TabGroupChange::kVisualsChanged ||
      change.type == TabGroupChange::kMoved ||
      change.type == TabGroupChange::kCreated ||
      change.type == TabGroupChange::kClosed) {
    MarkDirty(WindowOf(change.model));
  }
}

void ArclaWindows::OnSplitTabChanged(const SplitTabChange& change) {
  if (applying_ || !change.model || change.model->closing_all()) {
    return;
  }
  MarkDirty(WindowOf(change.model));
}

void ArclaWindows::Flush() {
  flush_queued_ = false;
  if (applying_) {
    return;
  }
  std::vector<raw_ptr<BrowserWindowInterface>> sources = std::move(dirty_);
  dirty_.clear();
  std::set<raw_ptr<BrowserWindowInterface>> structural = std::move(structural_);
  structural_.clear();
  std::map<raw_ptr<BrowserWindowInterface>, std::set<std::string>> data =
      std::move(data_rows_);
  data_rows_.clear();
  {
    base::AutoReset<int> applying(&applying_, applying_ + 1);
    for (BrowserWindowInterface* browser : windows_) {
      if (!leaving_.contains(browser)) {
        AssignRows(browser);
      }
    }
    // A placeholder that came back by itself (Reopen Closed Tab) with no
    // page anywhere becomes the page.
    for (BrowserWindowInterface* browser : windows_) {
      TabStripModel* model = browser->GetTabStripModel();
      for (int i = 0; i < model->count(); ++i) {
        content::WebContents* contents = model->GetWebContentsAt(i);
        if (fresh_.contains(contents) && IsPlaceholder(contents) &&
            !PageOf(contents)) {
          Promote(browser, contents);
        }
      }
    }
    for (BrowserWindowInterface* from : sources) {
      if (!Has(from) || leaving_.contains(from)) {
        continue;
      }
      const std::vector<raw_ptr<BrowserWindowInterface>> targets = windows_;
      for (BrowserWindowInterface* to : targets) {
        if (to != from && Has(to) && !leaving_.contains(to)) {
          Reconcile(from, to, data[from], structural.contains(from));
        }
      }
    }
  }
  fresh_.clear();
  // Rows no window has are forgotten.
  std::set<std::string> present;
  for (BrowserWindowInterface* browser : windows_) {
    TabStripModel* model = browser->GetTabStripModel();
    for (int i = 0; i < model->count(); ++i) {
      present.insert(RowOf(model->GetWebContentsAt(i)));
    }
  }
  std::erase_if(closed_,
                [&](const std::string& row) { return !present.contains(row); });
  std::erase_if(closed_with_history_,
                [&](const std::string& row) { return !present.contains(row); });
  // The sidebars draw the values that came to their tabs.
  if (!sources.empty()) {
    const std::vector<raw_ptr<BrowserWindowInterface>> all = windows_;
    for (BrowserWindowInterface* browser : all) {
      auto it = marks_changed_.find(browser);
      if (it != marks_changed_.end() && !leaving_.contains(browser)) {
        base::RepeatingClosure marks = it->second;
        marks.Run();
      }
    }
  }
  UpdateOverlays();
}

void ArclaWindows::AssignRows(BrowserWindowInterface* browser) {
  TabStripModel* model = browser->GetTabStripModel();
  base::AutoReset<int> copying(&copying_, copying_ + 1);
  std::map<std::string, int> seen;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    std::string row = RowOf(contents);
    auto it = row.empty() ? seen.end() : seen.find(row);
    if (it != seen.end()) {
      // Two tabs of one row in a window: the one that came last is a row of
      // its own (a duplicate), and a page of its own.
      content::WebContents* other = model->GetWebContentsAt(it->second);
      content::WebContents* fresh =
          fresh_.contains(other) && !fresh_.contains(contents) ? other
                                                               : contents;
      Save(fresh, arcla::kRowKey,
           base::Uuid::GenerateRandomV4().AsLowercaseString());
      if (IsPlaceholder(fresh)) {
        Promote(browser, fresh);
      }
      if (fresh == other) {
        seen[row] = i;
      }
      continue;
    }
    if (row.empty()) {
      row = base::Uuid::GenerateRandomV4().AsLowercaseString();
      Save(contents, arcla::kRowKey, row);
    }
    seen[row] = i;
  }
}

void ArclaWindows::Reconcile(BrowserWindowInterface* from,
                             BrowserWindowInterface* to,
                             const std::set<std::string>& data_rows,
                             bool structure) {
  TabStripModel* s = from->GetTabStripModel();
  TabStripModel* t = to->GetTabStripModel();
  if (!structure) {
    // Only values changed there.
    for (const std::string& row : data_rows) {
      const int k = IndexOfRow(s, row);
      const int j = IndexOfRow(t, row);
      if (k >= 0 && j >= 0) {
        CopyData(s->GetWebContentsAt(k), t->GetWebContentsAt(j));
      }
    }
    return;
  }
  std::set<std::string> in_s;
  for (int i = 0; i < s->count(); ++i) {
    in_s.insert(RowOf(s->GetWebContentsAt(i)));
  }
  // Rows closed there close here. (Rows only here are new here: they go to
  // the others when this window's turn comes.)
  for (int i = t->count() - 1; i >= 0 && t->count() > 0; --i) {
    if (i >= t->count()) {
      continue;
    }
    content::WebContents* contents = t->GetWebContentsAt(i);
    const std::string row = RowOf(contents);
    if (!row.empty() && closed_.contains(row) && !in_s.contains(row)) {
      {
        base::AutoReset<int> copying(&copying_, copying_ + 1);
        // (The folder there closed it, not a person here.)
        arcla::TabData::Set(contents, arcla::kGithubKey, "");
      }
      // The page itself leaves the Recently Closed entry, with its history
      // (a placeholder leaves none: TabStripModel).
      // The page leaves the Recently Closed entry, with its history, when
      // its placeholder was closed so as to leave one (TabStripModel).
      t->CloseWebContentsAt(i, !IsPlaceholder(contents) &&
                                       closed_with_history_.contains(row)
                                   ? TabCloseTypes::CLOSE_CREATE_HISTORICAL_TAB
                                   : TabCloseTypes::CLOSE_NONE);
    }
  }
  // Rows new there get a placeholder here.
  std::set<std::string> fresh;
  for (int k = 0; k < s->count(); ++k) {
    content::WebContents* page = s->GetWebContentsAt(k);
    const std::string row = RowOf(page);
    if (row.empty() || IndexOfRow(t, row) >= 0) {
      continue;
    }
    const bool pinned = s->IsTabPinned(k);
    if (AddPlaceholder(to, page,
                       pinned ? t->IndexOfFirstNonPinnedTab() : t->count(),
                       pinned, std::nullopt)) {
      fresh.insert(row);
    }
  }
  // The same order, pinning, folders and splits.
  for (int pass = 0; pass < 3; ++pass) {
    if (Arrange(s, t)) {
      break;
    }
    if (pass == 2) {
      LOG(WARNING) << "Arcla: a window's rows could not be put in order";
    }
  }
  SyncVisuals(s, t);
  // The rows' values.
  for (int k = 0; k < s->count(); ++k) {
    content::WebContents* page = s->GetWebContentsAt(k);
    const std::string row = RowOf(page);
    if (!fresh.contains(row) && !data_rows.contains(row)) {
      continue;
    }
    const int j = IndexOfRow(t, row);
    if (j >= 0) {
      CopyData(page, t->GetWebContentsAt(j));
    }
  }
}

bool ArclaWindows::Arrange(TabStripModel* s, TabStripModel* t) {
  const Shape want(s);
  // What `want`'s folders are here: the folder of the tab with each one's
  // key row (once each).
  const auto map_groups = [&](const Shape& have) {
    std::map<tab_groups::TabGroupId, tab_groups::TabGroupId> to;
    std::set<tab_groups::TabGroupId> taken;
    for (const auto& [id, key] : want.group_key) {
      auto it = have.index.find(key);
      if (it == have.index.end() || !have.group[it->second] ||
          taken.contains(*have.group[it->second])) {
        continue;
      }
      to.emplace(id, *have.group[it->second]);
      taken.insert(*have.group[it->second]);
    }
    return to;
  };
  {
    const Shape have(t);
    const auto to = map_groups(have);
    bool same = true;
    int last = -1;
    for (size_t k = 0; k < want.rows.size() && same; ++k) {
      auto it = have.index.find(want.rows[k]);
      if (it == have.index.end()) {
        continue;
      }
      const int j = it->second;
      std::optional<tab_groups::TabGroupId> wanted_group;
      if (want.group[k]) {
        auto g = to.find(*want.group[k]);
        if (g == to.end()) {
          same = false;
          break;
        }
        wanted_group = g->second;
      }
      same = j > last && have.pinned[j] == want.pinned[k] &&
             have.group[j] == wanted_group &&
             have.SplitKeyAt(j) == want.SplitKeyAt(static_cast<int>(k));
      last = j;
    }
    if (same) {
      return true;
    }
  }

  const auto index_of = [&](const std::string& row) {
    return IndexOfRow(t, row);
  };
  std::set<std::string> want_splits;
  for (const auto& [id, key] : want.split_key) {
    want_splits.insert(key);
  }
  // 1. Splits that are not there come apart (and any whose tabs change
  // pinning).
  for (split_tabs::SplitTabId id : t->ListSplits()) {
    if (!t->ContainsSplit(id)) {
      continue;
    }
    bool keep = want_splits.contains(SplitKey(t, id));
    if (keep) {
      for (tabs::TabInterface* tab : t->GetSplitData(id)->ListTabs()) {
        auto it = want.index.find(RowOf(tab->GetContents()));
        keep &= it != want.index.end() &&
                want.pinned[it->second] ==
                    t->IsTabPinned(t->GetIndexOfTab(tab));
      }
    }
    if (!keep) {
      t->RemoveSplit(id);
    }
  }
  // 2. Out of folders they are not in there.
  {
    const Shape have(t);
    const auto to = map_groups(have);
    std::vector<std::string> out;
    for (size_t k = 0; k < want.rows.size(); ++k) {
      auto it = have.index.find(want.rows[k]);
      if (it == have.index.end() || !have.group[it->second]) {
        continue;
      }
      std::optional<tab_groups::TabGroupId> wanted;
      if (want.group[k] && to.contains(*want.group[k])) {
        wanted = to.at(*want.group[k]);
      }
      if (have.group[it->second] != wanted) {
        out.push_back(want.rows[k]);
      }
    }
    for (const std::string& row : out) {
      const int j = index_of(row);
      if (j >= 0 && t->GetTabGroupForTab(j)) {
        t->RemoveFromGroup({j});
      }
    }
  }
  // 3. Favorites or not.
  for (size_t k = 0; k < want.rows.size(); ++k) {
    const int j = index_of(want.rows[k]);
    if (j >= 0 && t->IsTabPinned(j) != want.pinned[k]) {
      if (std::optional<split_tabs::SplitTabId> split = t->GetSplitForTab(j)) {
        t->RemoveSplit(*split);
      }
      t->SetTabPinned(index_of(want.rows[k]), want.pinned[k]);
    }
  }
  // 4. Into the folders they are in there; folders not here are made.
  {
    const Shape have(t);
    const auto to = map_groups(have);
    std::map<tab_groups::TabGroupId, std::vector<std::string>> join;
    std::map<tab_groups::TabGroupId, std::vector<std::string>> make;
    for (size_t k = 0; k < want.rows.size(); ++k) {
      if (!want.group[k] || !have.index.contains(want.rows[k])) {
        continue;
      }
      auto g = to.find(*want.group[k]);
      if (g == to.end()) {
        make[*want.group[k]].push_back(want.rows[k]);
      } else if (have.group[have.index.at(want.rows[k])] != g->second) {
        join[g->second].push_back(want.rows[k]);
      }
    }
    for (const auto& [group, rows] : join) {
      std::vector<int> indices;
      for (const std::string& row : rows) {
        const int j = index_of(row);
        if (j >= 0 && !t->IsTabPinned(j)) {
          indices.push_back(j);
        }
      }
      std::ranges::sort(indices);
      if (!indices.empty() && t->group_model() &&
          t->group_model()->ContainsTabGroup(group)) {
        t->AddToExistingGroup(indices, group, /*add_to_end=*/true);
      }
    }
    for (const auto& [source_group, rows] : make) {
      std::vector<int> indices;
      for (const std::string& row : rows) {
        const int j = index_of(row);
        if (j >= 0 && !t->IsTabPinned(j) && !t->GetTabGroupForTab(j)) {
          indices.push_back(j);
        }
      }
      std::ranges::sort(indices);
      if (indices.empty() || !t->group_model()) {
        continue;
      }
      const tab_groups::TabGroupId made = t->AddToNewGroup(indices);
      if (s->group_model() && s->group_model()->ContainsTabGroup(source_group)) {
        t->ChangeTabGroupVisuals(
            made,
            *s->group_model()->GetTabGroup(source_group)->visual_data());
      }
    }
  }
  // 5. In order: each row right after the one before it there (a split as a
  // whole). The rows only here end up after them.
  int prev = -1;
  for (size_t k = 0; k < want.rows.size(); ++k) {
    const int j = index_of(want.rows[k]);
    if (j < 0) {
      continue;
    }
    const bool first = prev < 0 || want.pinned[k - 1] != want.pinned[k];
    const int target = first ? (want.pinned[k] ? 0 : t->IndexOfFirstNonPinnedTab())
                             : prev + 1;
    const std::optional<split_tabs::SplitTabId> split = t->GetSplitForTab(j);
    if (split && SplitKey(t, *split) == want.SplitKeyAt(static_cast<int>(k))) {
      const std::vector<tabs::TabInterface*> tabs =
          t->GetSplitData(*split)->ListTabs();
      const int start = t->GetIndexOfTab(tabs.front());
      const int size = static_cast<int>(tabs.size());
      // (Where its first tab ends up: past it, the split's own tabs no longer
      // count, and it fits before the end.)
      const int to = std::clamp(start < target ? target - size : target, 0,
                                t->count() - size);
      if (start != to && SplitMoveFits(t, tabs, to)) {
        t->MoveSplitTo(*split, to, want.pinned[k],
                       t->GetTabGroupForTab(start));
      }
      prev = t->GetIndexOfTab(tabs.back());
      k += tabs.size() - 1;
      continue;
    }
    // (Where it ends up: past it, the tab itself no longer counts.)
    const int to = std::min(j < target ? target - 1 : target, t->count() - 1);
    if (j != to) {
      t->MoveWebContentsAt(j, to, /*select_after_move=*/false);
    }
    prev = index_of(want.rows[k]);
  }
  // 6. Splits there that are not here are made, once their tabs stand side
  // by side.
  {
    std::set<std::string> have_splits;
    for (split_tabs::SplitTabId id : t->ListSplits()) {
      have_splits.insert(SplitKey(t, id));
    }
    for (const auto& [id, key] : want.split_key) {
      if (have_splits.contains(key)) {
        continue;
      }
      std::vector<int> indices;
      bool ok = true;
      for (tabs::TabInterface* tab : s->GetSplitData(id)->ListTabs()) {
        const int j = index_of(RowOf(tab->GetContents()));
        ok &= j >= 0 && !t->GetSplitForTab(j) &&
              (indices.empty() || j == indices.back() + 1);
        indices.push_back(j);
      }
      if (ok && indices.size() >= 2u) {
        t->AddToNewSplit(indices, *s->GetSplitData(id)->visual_data(),
                         split_tabs::SplitTabCreatedSource::kTabContextMenu);
      }
    }
  }
  return false;
}

void ArclaWindows::SyncVisuals(TabStripModel* s, TabStripModel* t) {
  const Shape want(s);
  const Shape have(t);
  // Folders: the name and colour (open or closed is each window's own).
  if (s->group_model() && t->group_model()) {
    for (const auto& [id, key] : want.group_key) {
      auto it = have.index.find(key);
      if (it == have.index.end() || !have.group[it->second]) {
        continue;
      }
      const tab_groups::TabGroupId here = *have.group[it->second];
      const tab_groups::TabGroupVisualData* a =
          s->group_model()->GetTabGroup(id)->visual_data();
      const tab_groups::TabGroupVisualData* b =
          t->group_model()->GetTabGroup(here)->visual_data();
      if (a->title() != b->title() || a->color() != b->color()) {
        t->ChangeTabGroupVisuals(
            here, tab_groups::TabGroupVisualData(a->title(), a->color(),
                                                 b->is_collapsed()));
      }
    }
  }
  // Splits: the way and the panes' shares.
  for (const auto& [id, key] : want.split_key) {
    for (const auto& [here, here_key] : have.split_key) {
      if (here_key != key) {
        continue;
      }
      const split_tabs::SplitTabVisualData a = *s->GetSplitData(id)->visual_data();
      const split_tabs::SplitTabVisualData b =
          *t->GetSplitData(here)->visual_data();
      if (a == b) {
        break;
      }
      if (a.split_layout() != b.split_layout()) {
        t->UpdateSplitLayout(here, a.split_layout());
      }
      const size_t count = t->GetSplitData(here)->ListTabs().size();
      if (a.GetPaneRatios(count) != b.GetPaneRatios(count)) {
        t->UpdateSplitPaneRatios(here, a.GetPaneRatios(count));
      }
      break;
    }
  }
}

void ArclaWindows::CopyData(content::WebContents* from,
                            content::WebContents* to) {
  base::AutoReset<int> copying(&copying_, copying_ + 1);
  const std::map<std::string, std::string> want = arcla::TabData::All(from);
  const std::map<std::string, std::string> have = arcla::TabData::All(to);
  for (const auto& [key, value] : want) {
    if (!IsOwnKey(key)) {
      auto it = have.find(key);
      if (it == have.end() || it->second != value) {
        Save(to, key.c_str(), value);
      }
    }
  }
  for (const auto& [key, value] : have) {
    if (!IsOwnKey(key) && !want.contains(key)) {
      Save(to, key.c_str(), std::string());
    }
  }
}

content::WebContents* ArclaWindows::AddPlaceholder(
    BrowserWindowInterface* browser,
    content::WebContents* page,
    int index,
    bool pinned,
    std::optional<tab_groups::TabGroupId> group) {
  std::vector<sessions::SerializedNavigationEntry> navs;
  content::NavigationEntry* entry = ShownEntry(page);
  if (entry) {
    navs.push_back(
        sessions::ContentSerializedNavigationBuilder::FromNavigationEntry(
            0, entry));
  } else {
    const GURL url = page->GetVisibleURL();
    navs.emplace_back();
    navs[0].set_index(0);
    navs[0].set_virtual_url(url.is_valid() ? url : GURL(url::kAboutBlankURL));
    navs[0].set_title(page->GetTitle());
    navs[0].set_transition_type(ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
    navs[0].set_timestamp(base::Time::Now());
  }
  std::map<std::string, std::string> extra = arcla::TabData::All(page);
  extra[arcla::kPlaceholderKey] = "1";
  base::AutoReset<int> applying(&applying_, applying_ + 1);
  base::AutoReset<int> copying(&copying_, copying_ + 1);
  content::WebContents* made = chrome::AddRestoredTab(
      browser, navs, index, /*selected_navigation=*/0,
      /*extension_app_id=*/std::string(), group, /*select=*/false, pinned,
      base::TimeTicks(), base::Time(), /*storage_namespace=*/nullptr,
      sessions::SerializedUserAgentOverride(), extra,
      /*from_session_restore=*/false, /*is_active_browser=*/false);
  if (made) {
    // Its values in the session now, not only when the file is next written
    // whole: a placeholder that came back without them would be a row of its
    // own (a folder's holder, a tab that loads).
    for (const auto& [key, value] : arcla::TabData::All(made)) {
      Save(made, key.c_str(), value);
    }
  }
  if (made && entry) {
    if (content::NavigationEntry* own =
            made->GetController().GetLastCommittedEntry()) {
      own->GetFavicon() = entry->GetFavicon();
    }
  }
  return made;
}

void ArclaWindows::Refresh(content::WebContents* placeholder,
                           content::WebContents* page) {
  content::NavigationEntry* from = ShownEntry(page);
  content::NavigationEntry* to =
      placeholder->GetController().GetLastCommittedEntry();
  if (!from || !to) {
    return;
  }
  bool changed = false;
  if (to->GetURL() != from->GetURL()) {
    to->SetURL(from->GetURL());
    changed = true;
  }
  if (to->GetVirtualURL() != from->GetVirtualURL()) {
    to->SetVirtualURL(from->GetVirtualURL());
    changed = true;
  }
  if (to->GetTitle() != from->GetTitle()) {
    to->SetTitle(from->GetTitle());
    changed = true;
  }
  const content::FaviconStatus& icon = from->GetFavicon();
  if (icon.valid && (to->GetFavicon().url != icon.url ||
                     to->GetFavicon().image.IsEmpty() != icon.image.IsEmpty())) {
    to->GetFavicon() = icon;
    changed = true;
  }
  if (changed) {
    base::AutoReset<int> applying(&applying_, applying_ + 1);
    placeholder->NotifyNavigationStateChanged(content::INVALIDATE_TYPE_ALL);
  }
}

void ArclaWindows::RefreshQueued() {
  const std::set<std::string> rows = std::move(refresh_rows_);
  refresh_rows_.clear();
  for (const std::string& row : rows) {
    content::WebContents* page = nullptr;
    std::vector<content::WebContents*> placeholders;
    for (BrowserWindowInterface* browser : windows_) {
      TabStripModel* model = browser->GetTabStripModel();
      const int i = IndexOfRow(model, row);
      if (i < 0) {
        continue;
      }
      content::WebContents* contents = model->GetWebContentsAt(i);
      if (IsPlaceholder(contents)) {
        placeholders.push_back(contents);
      } else {
        page = contents;
      }
    }
    if (page) {
      for (content::WebContents* placeholder : placeholders) {
        Refresh(placeholder, page);
      }
    }
  }
  UpdateOverlays();
}

void ArclaWindows::PullOnScreen(int window_id, std::string row) {
  BrowserWindowInterface* browser = WindowWithId(window_id);
  if (!browser || leaving_.contains(browser)) {
    return;
  }
  // Only while it is still the one on screen.
  content::WebContents* shown =
      browser->GetTabStripModel()->GetActiveWebContents();
  if (shown && RowOf(shown) == row && IsPlaceholder(shown)) {
    BringRowHere(browser, row);
  }
  UpdateOverlays();
}

void ArclaWindows::OnBringHere(int window_id) {
  BrowserWindowInterface* browser = WindowWithId(window_id);
  if (!browser) {
    return;
  }
  content::WebContents* shown =
      browser->GetTabStripModel()->GetActiveWebContents();
  if (shown && IsPlaceholder(shown)) {
    BringRowHere(browser, RowOf(shown));
  }
  UpdateOverlays();
}

void ArclaWindows::BringRowHere(BrowserWindowInterface* to,
                                const std::string& row) {
  if (applying_) {
    return;
  }
  Flush();
  TabStripModel* t = to->GetTabStripModel();
  const int ti = IndexOfRow(t, row);
  if (ti < 0 || !IsPlaceholder(t->GetWebContentsAt(ti))) {
    return;
  }
  BrowserWindowInterface* from = nullptr;
  int si = -1;
  for (BrowserWindowInterface* browser : windows_) {
    if (browser == to) {
      continue;
    }
    const int i = IndexOfRow(browser->GetTabStripModel(), row);
    if (i >= 0 &&
        !IsPlaceholder(browser->GetTabStripModel()->GetWebContentsAt(i))) {
      from = browser;
      si = i;
      break;
    }
  }
  if (!from) {
    // No window has its page: this placeholder becomes it.
    Promote(to, t->GetWebContentsAt(ti));
    return;
  }
  if (from->GetTabStripModel()->GetSplitForTab(si)) {
    SwapSplit(from, si, to, ti);
  } else {
    if (std::optional<split_tabs::SplitTabId> split = t->GetSplitForTab(ti)) {
      // (Here in a split, there not: it comes apart.)
      base::AutoReset<int> applying(&applying_, applying_ + 1);
      t->RemoveSplit(*split);
    }
    SwapOne(from, si, to, IndexOfRow(t, row));
  }
}

void ArclaWindows::SwapOne(BrowserWindowInterface* from,
                           int si,
                           BrowserWindowInterface* to,
                           int ti) {
  TabStripModel* s = from->GetTabStripModel();
  TabStripModel* t = to->GetTabStripModel();
  if (si < 0 || ti < 0) {
    return;
  }
  base::AutoReset<int> applying(&applying_, applying_ + 1);
  content::WebContents* page = s->GetWebContentsAt(si);
  content::WebContents* old_placeholder = t->GetWebContentsAt(ti);
  const bool page_shown = s->active_index() == si;
  // A placeholder in the page's place there, on screen if the page was.
  content::WebContents* placeholder =
      AddPlaceholder(from, page, si + 1, s->IsTabPinned(si),
                     s->GetTabGroupForTab(si));
  if (!placeholder) {
    return;
  }
  if (page_shown) {
    s->ActivateTabAt(s->GetIndexOfWebContents(placeholder));
  }
  // The page, as a dragged tab goes from window to window.
  std::unique_ptr<tabs::TabModel> tab =
      s->DetachTabAtForInsertion(s->GetIndexOfWebContents(page));
  ti = t->GetIndexOfWebContents(old_placeholder);
  if (ti < 0) {
    ti = t->count();
  }
  const bool here_shown = ti < t->count() && t->active_index() == ti;
  const bool pinned = ti < t->count() && t->IsTabPinned(ti);
  const std::optional<tab_groups::TabGroupId> group =
      ti < t->count() ? t->GetTabGroupForTab(ti) : std::nullopt;
  int add_types = here_shown ? AddTabTypes::ADD_ACTIVE : AddTabTypes::ADD_NONE;
  if (pinned) {
    add_types |= AddTabTypes::ADD_PINNED;
  }
  t->InsertDetachedTabAt(ti, std::move(tab), add_types, group);
  const int old_at = t->GetIndexOfWebContents(old_placeholder);
  if (old_at >= 0) {
    t->DetachAndDeleteWebContentsAt(old_at);
  }
}

void ArclaWindows::SwapSplit(BrowserWindowInterface* from,
                             int si,
                             BrowserWindowInterface* to,
                             int ti) {
  TabStripModel* s = from->GetTabStripModel();
  TabStripModel* t = to->GetTabStripModel();
  base::AutoReset<int> applying(&applying_, applying_ + 1);
  const split_tabs::SplitTabId there = *s->GetSplitForTab(si);
  const std::string key = SplitKey(s, there);
  const std::vector<tabs::TabInterface*> pages =
      s->GetSplitData(there)->ListTabs();
  const split_tabs::SplitTabVisualData visual =
      *s->GetSplitData(there)->visual_data();
  // Here: the same split, of placeholders only. Else it is made so first.
  std::optional<split_tabs::SplitTabId> here = t->GetSplitForTab(ti);
  bool whole = here && SplitKey(t, *here) == key;
  if (whole) {
    for (tabs::TabInterface* tab : t->GetSplitData(*here)->ListTabs()) {
      whole &= IsPlaceholder(tab->GetContents());
    }
  }
  for (tabs::TabInterface* tab : pages) {
    whole &= !IsPlaceholder(tab->GetContents());
  }
  if (!whole) {
    // Taken apart on both sides, each page brought over alone, then put
    // together again on both sides.
    std::vector<std::string> rows;
    for (tabs::TabInterface* tab : pages) {
      rows.push_back(RowOf(tab->GetContents()));
    }
    s->RemoveSplit(there);
    if (here) {
      t->RemoveSplit(*here);
    }
    for (const std::string& row : rows) {
      const int a = IndexOfRow(s, row);
      const int b = IndexOfRow(t, row);
      if (a >= 0 && b >= 0 && !IsPlaceholder(s->GetWebContentsAt(a)) &&
          IsPlaceholder(t->GetWebContentsAt(b))) {
        SwapOne(from, a, to, b);
      }
    }
    for (TabStripModel* model : {s, t}) {
      std::vector<int> indices;
      bool ok = true;
      for (const std::string& row : rows) {
        const int j = IndexOfRow(model, row);
        ok &= j >= 0 && (indices.empty() || j == indices.back() + 1);
        indices.push_back(j);
      }
      if (ok && indices.size() >= 2u) {
        model->AddToNewSplit(indices, visual,
                             split_tabs::SplitTabCreatedSource::kTabContextMenu);
      }
    }
    return;
  }
  // The split's place and state in each window.
  const int s_start = s->GetIndexOfTab(pages.front());
  const bool s_pinned = s->IsTabPinned(s_start);
  const std::optional<tab_groups::TabGroupId> s_group =
      s->GetTabGroupForTab(s_start);
  content::WebContents* s_shown = s->GetActiveWebContents();
  const std::string s_shown_row =
      s_shown && s->GetSplitForTab(s->active_index()) == there
          ? RowOf(s_shown)
          : std::string();
  // Placeholders for its pages right after it there, made a split.
  std::vector<content::WebContents*> made;
  int at = s->GetIndexOfTab(pages.back()) + 1;
  for (tabs::TabInterface* tab : pages) {
    content::WebContents* placeholder =
        AddPlaceholder(from, tab->GetContents(), at, s_pinned, s_group);
    if (!placeholder) {
      return;
    }
    made.push_back(placeholder);
    at = s->GetIndexOfWebContents(placeholder) + 1;
  }
  std::vector<int> indices;
  for (content::WebContents* contents : made) {
    indices.push_back(s->GetIndexOfWebContents(contents));
  }
  std::ranges::sort(indices);
  s->AddToNewSplit(indices, visual,
                   split_tabs::SplitTabCreatedSource::kTabContextMenu);
  for (content::WebContents* contents : made) {
    if (!s_shown_row.empty() && RowOf(contents) == s_shown_row) {
      s->ActivateTabAt(s->GetIndexOfWebContents(contents));
    }
  }
  // The split of pages goes over, before the split of placeholders here,
  // which goes.
  const std::vector<tabs::TabInterface*> olds =
      t->GetSplitData(*here)->ListTabs();
  std::vector<content::WebContents*> old_contents;
  for (tabs::TabInterface* tab : olds) {
    old_contents.push_back(tab->GetContents());
  }
  const int t_start = t->GetIndexOfTab(olds.front());
  const bool t_pinned = t->IsTabPinned(t_start);
  const std::optional<tab_groups::TabGroupId> t_group =
      t->GetTabGroupForTab(t_start);
  content::WebContents* t_shown = t->GetActiveWebContents();
  const std::string t_shown_row =
      t_shown && t->GetSplitForTab(t->active_index()) == *here
          ? RowOf(t_shown)
          : std::string();
  std::unique_ptr<DetachedTabCollection> moving =
      s->DetachSplitTabForInsertion(there);
  t->InsertDetachedSplitTabAt(std::move(moving), t_start, t_pinned, t_group);
  if (!t_shown_row.empty()) {
    // (By row: the placeholder of the same row is still there for now.)
    for (int i = 0; i < t->count(); ++i) {
      if (RowOf(t->GetWebContentsAt(i)) == t_shown_row &&
          !IsPlaceholder(t->GetWebContentsAt(i))) {
        t->ActivateTabAt(i);
        break;
      }
    }
  }
  if (t->ContainsSplit(*here)) {
    t->RemoveSplit(*here);
  }
  for (content::WebContents* contents : old_contents) {
    const int i = t->GetIndexOfWebContents(contents);
    if (i >= 0) {
      t->DetachAndDeleteWebContentsAt(i);
    }
  }
}

void ArclaWindows::Promote(BrowserWindowInterface* browser,
                           content::WebContents* contents) {
  {
    base::AutoReset<int> copying(&copying_, copying_ + 1);
    Save(contents, arcla::kPlaceholderKey, std::string());
  }
  contents->GetController().SetNeedsReload();
  if (browser->GetTabStripModel()->GetActiveWebContents() == contents) {
    contents->GetController().LoadIfNecessary();
  }
  UpdateOverlay(browser);
}

void ArclaWindows::UpdateOverlay(BrowserWindowInterface* browser) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser);
  MultiContentsView* pages = view ? view->multi_contents_view() : nullptr;
  ArclaPlaceholderView* overlay =
      pages ? pages->arcla_placeholder_view() : nullptr;
  if (!overlay) {
    return;
  }
  content::WebContents* shown =
      browser->GetTabStripModel()->GetActiveWebContents();
  if (!shown || !IsPlaceholder(shown) || leaving_.contains(browser)) {
    if (overlay->shown()) {
      overlay->Hide();
    }
    return;
  }
  ui::ImageModel icon;
  std::u16string title = shown->GetTitle();
  if (content::NavigationEntry* entry =
          shown->GetController().GetLastCommittedEntry()) {
    if (!entry->GetFavicon().image.IsEmpty()) {
      icon = ui::ImageModel::FromImage(entry->GetFavicon().image);
    }
    if (title.empty()) {
      title = base::UTF8ToUTF16(entry->GetVirtualURL().spec());
    }
  }
  overlay->Show(icon, title,
                base::BindRepeating(&ArclaWindows::OnBringHere,
                                    weak_factory_.GetWeakPtr(),
                                    browser->GetSessionID().id()));
}

void ArclaWindows::UpdateOverlays() {
  for (BrowserWindowInterface* browser : windows_) {
    UpdateOverlay(browser);
  }
}

void ArclaWindows::HandOver(BrowserWindowInterface* closing) {
  if (browser_shutdown::IsTryingToQuit() || leaving_.contains(closing) ||
      applying_) {
    return;
  }
  Flush();
  std::vector<BrowserWindowInterface*> others = ByActivation();
  std::erase(others, closing);
  if (others.empty()) {
    return;
  }
  BrowserWindowInterface* to = others.front();
  leaving_.insert(closing);
  std::erase(dirty_, closing);
  TabStripModel* s = closing->GetTabStripModel();
  TabStripModel* t = to->GetTabStripModel();
  // Its pages, by row (moving them moves the others).
  std::vector<std::string> rows;
  for (int i = 0; i < s->count(); ++i) {
    content::WebContents* contents = s->GetWebContentsAt(i);
    if (!IsPlaceholder(contents) && !RowOf(contents).empty()) {
      rows.push_back(RowOf(contents));
    }
  }
  for (const std::string& row : rows) {
    const int si = IndexOfRow(s, row);
    if (si < 0 || IsPlaceholder(s->GetWebContentsAt(si))) {
      continue;
    }
    const int ti = IndexOfRow(t, row);
    if (ti >= 0 && IsPlaceholder(t->GetWebContentsAt(ti))) {
      if (s->GetSplitForTab(si)) {
        SwapSplit(closing, si, to, ti);
      } else {
        if (std::optional<split_tabs::SplitTabId> split =
                t->GetSplitForTab(ti)) {
          base::AutoReset<int> applying(&applying_, applying_ + 1);
          t->RemoveSplit(*split);
        }
        SwapOne(closing, si, to, IndexOfRow(t, row));
      }
    } else if (ti < 0) {
      // Not there yet: it goes as it is, at the end.
      base::AutoReset<int> applying(&applying_, applying_ + 1);
      if (std::optional<split_tabs::SplitTabId> split = s->GetSplitForTab(si)) {
        s->RemoveSplit(*split);
      }
      const bool pinned = s->IsTabPinned(IndexOfRow(s, row));
      std::unique_ptr<tabs::TabModel> tab =
          s->DetachTabAtForInsertion(IndexOfRow(s, row));
      t->InsertDetachedTabAt(pinned ? t->IndexOfFirstNonPinnedTab() : t->count(),
                             std::move(tab),
                             pinned ? AddTabTypes::ADD_PINNED
                                    : AddTabTypes::ADD_NONE);
      MarkDirty(to);
    }
  }
  UpdateOverlay(to);
}

void ArclaWindows::Settle() {
  if (SessionRestore::IsRestoring(profile_)) {
    settle_timer_.Start(FROM_HERE, base::Seconds(1),
                        base::BindOnce(&ArclaWindows::Settle,
                                       base::Unretained(this)));
    return;
  }
  Flush();
  struct Tab {
    raw_ptr<BrowserWindowInterface> browser;
    raw_ptr<content::WebContents> contents;
  };
  std::map<std::string, std::vector<Tab>> by_row;
  std::vector<std::string> order;
  for (BrowserWindowInterface* browser : ByActivation()) {
    TabStripModel* model = browser->GetTabStripModel();
    for (int i = 0; i < model->count(); ++i) {
      content::WebContents* contents = model->GetWebContentsAt(i);
      const std::string row = RowOf(contents);
      if (row.empty()) {
        continue;
      }
      if (!by_row.contains(row)) {
        order.push_back(row);
      }
      by_row[row].push_back({browser, contents});
    }
  }
  for (const std::string& row : order) {
    std::vector<Tab>& tabs = by_row[row];
    std::vector<Tab> pages;
    for (const Tab& tab : tabs) {
      if (!IsPlaceholder(tab.contents)) {
        pages.push_back(tab);
      }
    }
    if (pages.empty()) {
      // No page anywhere: the first placeholder (in the window used last)
      // loads it, as a tab put back from the session does.
      Promote(tabs.front().browser, tabs.front().contents);
      pages.push_back(tabs.front());
    }
    // Two pages for one row: the one on screen (or the first) stays.
    if (pages.size() > 1u) {
      Tab keep = pages.front();
      for (const Tab& page : pages) {
        if (page.browser->GetTabStripModel()->GetActiveWebContents() ==
            page.contents) {
          keep = page;
          break;
        }
      }
      std::set<raw_ptr<const content::WebContents>> gone;
      for (const Tab& page : pages) {
        if (page.contents == keep.contents) {
          continue;
        }
        TabStripModel* model = page.browser->GetTabStripModel();
        const int i = model->GetIndexOfWebContents(page.contents);
        if (i < 0 || model->GetSplitForTab(i)) {
          continue;
        }
        base::AutoReset<int> applying(&applying_, applying_ + 1);
        content::WebContents* placeholder =
            AddPlaceholder(page.browser, keep.contents, i + 1,
                           model->IsTabPinned(i), model->GetTabGroupForTab(i));
        if (placeholder && model->active_index() == i) {
          model->ActivateTabAt(model->GetIndexOfWebContents(placeholder));
        }
        gone.insert(page.contents.get());
        model->CloseWebContentsAt(model->GetIndexOfWebContents(page.contents),
                                  TabCloseTypes::CLOSE_NONE);
      }
      pages = {keep};
      std::erase_if(tabs, [&](const Tab& tab) {
        return gone.contains(tab.contents.get());
      });
    }
    // Every placeholder has the page's values and looks.
    for (const Tab& tab : tabs) {
      if (tab.contents != pages.front().contents &&
          IsPlaceholder(tab.contents)) {
        CopyData(pages.front().contents, tab.contents);
        Refresh(tab.contents, pages.front().contents);
      }
    }
  }
  UpdateOverlays();
}
