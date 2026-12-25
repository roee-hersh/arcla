// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_WINDOWS_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_WINDOWS_H_

#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <vector>

#include "base/callback_list.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/timer/timer.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "components/split_tabs/split_tab_id.h"
#include "components/tab_groups/tab_group_id.h"

class BrowserWindowInterface;
class Profile;
class TabStripModel;

namespace content {
class WebContents;
}  // namespace content

// The same tabs in every window, as in Arc: every normal window of a profile
// shows the same rows (favorites, each space's pinned rows, folders, splits
// and the tabs below the line) in the same order. Each row has an id
// (arcla::kRowKey), the same in every window. Its page lives in one window;
// every other window holds a placeholder for it (arcla::kPlaceholderKey): a
// tab restored from the row's address and title that never loads (no
// renderer), with the row's values.
//
// - A change in one window (a tab opened, closed, moved, pinned, put in a
//   folder or a split, a folder renamed, a row's values) is made in the
//   others: the window that changed is the model, and each other window's
//   tabs are brought to its order, pinning, folders and splits. Closing a row
//   anywhere closes it everywhere.
// - Choosing a placeholder (a click, a key, the command bar) moves the row's
//   page into this window in its place, as Chromium moves a dragged tab
//   between windows (the same page, nothing reloaded), and leaves a new
//   placeholder in the window it left. A split moves whole.
// - A window whose tab on screen went to another window shows the
//   placeholder view over the page (ArclaPlaceholderView), with a button
//   that brings it back.
// - A new window gets a placeholder for every row. A window that closes
//   gives its pages to the window used last. After a start, a row with no
//   page anywhere gets one (its first placeholder loads), and a row with two
//   keeps one.
// - Private windows and Little Arcla are not shared, as in Arc.
class ArclaWindows : public TabStripModelObserver {
 public:
  ArclaWindows(const ArclaWindows&) = delete;
  ArclaWindows& operator=(const ArclaWindows&) = delete;

  // Whether the window shares its rows: a normal window, not private, not a
  // Little Arcla.
  static bool Shares(BrowserWindowInterface* browser);
  // The window's sidebar starts or ends: it shares its rows from now on, or
  // no longer. `marks_changed` draws the sidebar's marks again (pinned rows,
  // folders, spaces), after another window's values came to its tabs.
  // `owner` is the sidebar's handler: a sidebar that starts again makes its
  // new handler before the old one goes, and only the latest one counts.
  static void Add(BrowserWindowInterface* browser,
                  const void* owner,
                  base::RepeatingClosure marks_changed);
  static void Remove(BrowserWindowInterface* browser, const void* owner);
  // The row's page, wherever it is: `contents` itself unless it is a
  // placeholder; null when the row has no page in any window.
  static content::WebContents* PageOf(content::WebContents* contents);
  // Brings the pages of these tabs (placeholders) into their window, in
  // their places (before a split is made of them).
  static void BringHere(BrowserWindowInterface* browser,
                        const std::vector<content::WebContents*>& tabs);
  // The window that acts for all where only one should: the first shared
  // window (GitHub folders fill their rows there). True for a window that
  // shares nothing.
  static bool IsLead(BrowserWindowInterface* browser);

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;
  void OnTabChangedAt(tabs::TabInterface* tab,
                      TabChangeType change_type) override;
  void OnTabGroupChanged(const TabGroupChange& change) override;
  void OnSplitTabChanged(const SplitTabChange& change) override;

 private:
  // How a window's tabs stand, row by row.
  struct Shape;

  explicit ArclaWindows(Profile* profile);
  ~ArclaWindows() override;

  static ArclaWindows* For(Profile* profile, bool make);
  static void OnWindowClosing(int window_id);

  BrowserWindowInterface* WindowOf(TabStripModel* model) const;
  BrowserWindowInterface* WindowWithId(int window_id) const;
  bool Has(BrowserWindowInterface* browser) const;
  // The shared windows that are not closing, the one used last first.
  std::vector<BrowserWindowInterface*> ByActivation() const;

  void AddWindow(BrowserWindowInterface* browser,
                 const void* owner,
                 base::RepeatingClosure marks_changed);
  void RemoveWindow(BrowserWindowInterface* browser);
  // `structure`: its rows changed (opened, closed, moved, pinned, folders,
  // splits), not only their values.
  void MarkDirty(BrowserWindowInterface* browser, bool structure = true);
  void OnDataChanged(content::WebContents* contents);

  // Makes every other window like the windows that changed.
  void Flush();
  // Gives each tab a row id; a second tab with the same id in a window (a
  // duplicate) gets its own.
  void AssignRows(BrowserWindowInterface* browser);
  void Reconcile(BrowserWindowInterface* from,
                 BrowserWindowInterface* to,
                 const std::set<std::string>& data_rows,
                 bool structure);
  // One step towards `from`'s order, pinning, folders and splits; true when
  // there was nothing left to do.
  bool Arrange(TabStripModel* from, TabStripModel* to);
  void SyncVisuals(TabStripModel* from, TabStripModel* to);
  // Arcla's values of `from` on `to` (not the row id, the placeholder mark
  // or the logins), saved with the session.
  void CopyData(content::WebContents* from, content::WebContents* to);
  // A placeholder for `page` (a row's page or another placeholder) in
  // `browser` at `index`.
  content::WebContents* AddPlaceholder(
      BrowserWindowInterface* browser,
      content::WebContents* page,
      int index,
      bool pinned,
      std::optional<tab_groups::TabGroupId> group);
  // The placeholder shows the page's address, title and icon.
  void Refresh(content::WebContents* placeholder, content::WebContents* page);
  void RefreshQueued();

  // Moves the row's page into `to` in the place of its placeholder.
  void BringRowHere(BrowserWindowInterface* to, const std::string& row);
  void OnBringHere(int window_id);
  void PullOnScreen(int window_id, std::string row);
  // The page at `si` of `from` goes to `to` before the placeholder at `ti`,
  // which goes; a new placeholder takes the page's place in `from`. Each
  // keeps its window's pinning, folder and whether it was on screen.
  void SwapOne(BrowserWindowInterface* from,
               int si,
               BrowserWindowInterface* to,
               int ti);
  // The split with the page at `si` of `from` goes whole to `to`, in place
  // of the split of placeholders with the tab at `ti`.
  void SwapSplit(BrowserWindowInterface* from,
                 int si,
                 BrowserWindowInterface* to,
                 int ti);
  // A placeholder whose row has no page in any window becomes its page (it
  // loads when it is on screen, as a tab put back from the session).
  void Promote(BrowserWindowInterface* browser, content::WebContents* contents);
  void UpdateOverlay(BrowserWindowInterface* browser);
  void UpdateOverlays();

  // A window about to close gives its pages to the window used last.
  void HandOver(BrowserWindowInterface* closing);
  // After a start: every row has one page.
  void Settle();

  const raw_ptr<Profile> profile_;
  // In the order they came (the first is the lead).
  std::vector<raw_ptr<BrowserWindowInterface>> windows_;
  std::set<raw_ptr<BrowserWindowInterface>> leaving_;
  // The windows (session ids) that shared in this run, still open or not.
  std::set<int> joined_;
  std::map<raw_ptr<BrowserWindowInterface>, base::RepeatingClosure>
      marks_changed_;
  // Each window's sidebar handler (Add's `owner`).
  std::map<raw_ptr<BrowserWindowInterface>, const void*> owners_;
  // Changed since the last flush, in the order they changed, and in each the
  // rows whose values changed.
  std::vector<raw_ptr<BrowserWindowInterface>> dirty_;
  std::map<raw_ptr<BrowserWindowInterface>, std::set<std::string>> data_rows_;
  std::set<raw_ptr<BrowserWindowInterface>> structural_;
  // Rows closed in a window (by a person or the browser): closed in every
  // window. Forgotten once no window has them.
  std::set<std::string> closed_;
  // Of those, the ones closed through a placeholder in a way that leaves a
  // Recently Closed entry: the page leaves it.
  std::set<std::string> closed_with_history_;
  // Tabs that came into a window since the last flush (by address only: a
  // duplicate's own row id).
  std::set<raw_ptr<const content::WebContents>> fresh_;
  // Rows whose page's address, title or icon changed.
  std::set<std::string> refresh_rows_;
  // Changing windows' tabs ourselves: what that tells is not a change to
  // make in the others.
  int applying_ = 0;
  // Setting values ourselves.
  int copying_ = 0;
  bool flush_queued_ = false;
  base::CallbackListSubscription data_changed_;
  base::OneShotTimer refresh_timer_;
  base::OneShotTimer settle_timer_;
  base::WeakPtrFactory<ArclaWindows> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_WINDOWS_H_
