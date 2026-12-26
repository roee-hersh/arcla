// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_

#include <stdint.h>

#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <vector>

#include "base/files/file_path.h"
#include "base/memory/scoped_refptr.h"
#include "base/types/expected.h"
#include "chrome/browser/arcla/arc_import.h"
#include "chrome/browser/ui/webui/arcla/arcla_adblock.h"
#include "chrome/browser/ui/webui/arcla/arcla_arc_data.h"
#include "chrome/browser/ui/webui/arcla/arcla_github_live.h"
#include "chrome/browser/arcla/spaces_file.h"
#include "components/tab_groups/tab_group_id.h"
#include "ui/shell_dialogs/select_file_dialog.h"

#include "base/callback_list.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/task/cancelable_task_tracker.h"
#include "base/power_monitor/power_observer.h"
#include "base/timer/timer.h"
#include "components/split_tabs/split_tab_visual_data.h"
#include "chrome/browser/arcla/archive.h"
#include "chrome/browser/arcla/links.h"
#include "chrome/browser/arcla/spaces.h"
#include "base/scoped_observation.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "chrome/browser/ui/toolbar/toolbar_actions_model.h"
#include "components/prefs/pref_change_registrar.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "chrome/browser/ui/webui/arcla/arcla_downloads.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/web_contents_observer.h"
#include "services/network/public/cpp/simple_url_loader.h"
#include "ui/menus/simple_menu_model.h"
#include "url/gurl.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

class AppMenu;
class AppMenuModel;
class BrowserWindowInterface;

namespace views {
class MenuRunner;
}

// The browser's end of the sidebar page, for one window: follows the tab on
// screen and tells the page its address and state; carries out the buttons.
class ArclaMiniPlayer;
class ArclaSheet;
class ArclaZap;

class ArclaPageHandler : public arcla::mojom::PageHandler,
                         public TabStripModelObserver,
                         public content::WebContentsObserver,
                         public ui::SimpleMenuModel::Delegate,
                         public arcla::Archive::Observer,
                         public ui::SelectFileDialog::Listener,
                         public base::PowerSuspendObserver,
                         public ToolbarActionsModel::Observer {
 public:
  ArclaPageHandler(mojo::PendingReceiver<arcla::mojom::PageHandler> receiver,
                   mojo::PendingRemote<arcla::mojom::Page> page,
                   BrowserWindowInterface* browser);
  ArclaPageHandler(const ArclaPageHandler&) = delete;
  ArclaPageHandler& operator=(const ArclaPageHandler&) = delete;

  // The tab is a pinned row or a favorite on another page than its own (also
  // the command bar's Reset Tab to Original URL).
  static bool AwayFromHome(content::WebContents* contents);
  // A pinned row or a favorite left on a blank page (no address, nothing to
  // show) loads its own page again; it is brought on screen.
  static void LoadHomeIfBlank(content::WebContents* contents);
  ~ArclaPageHandler() override;

  // arcla::mojom::PageHandler:
  void GoBack() override;
  void GoForward() override;
  void ReloadOrStop() override;
  void Open(const std::string& text, bool in_new_tab) override;
  void ResizeSidebar(int32_t amount, bool done) override;
  void SetPinnedRow(const std::string& tab_id, bool pinned) override;
  void SetFavorite(const std::string& tab_id, bool favorite) override;
  void SetTabMuted(const std::string& tab_id, bool muted) override;
  void GoHome(const std::string& tab_id) override;
  void SetHomeTitle(const std::string& tab_id,
                    const std::string& title) override;
  void SetGithubHome(const std::string& tab_id,
                     const std::string& url,
                     const std::string& title) override;
  void MiniPlayerAct(const std::string& what) override;
  void AddLinkSite(const std::string& site,
                   AddLinkSiteCallback callback) override;
  void SaveBoost(const std::string& origin,
                 bool on,
                 const std::vector<std::string>& zaps,
                 const std::string& css,
                 const std::string& font,
                 const std::string& tint,
                 const std::string& sheet,
                 SaveBoostCallback callback) override;
  void RemoveBoost(const std::string& origin) override;
  void StartZap(StartZapCallback callback) override;
  void EndZap() override;
  void ShowShortcuts() override;
  void ExportSpaces(const std::string& path) override;
  void ImportSpaces(const std::string& path) override;
  void ImportFromArc() override;

  // ui::SelectFileDialog::Listener, for the Spaces file:
  void FileSelected(const ui::SelectedFileInfo& file, int index) override;
  void FileSelectionCanceled() override;
  void ShowAppMenu(int32_t x, int32_t y, int32_t width, int32_t height) override;
  void ShowExtensionsMenu(int32_t x,
                          int32_t y,
                          int32_t width,
                          int32_t height) override;
  void CopyLink() override;
  void HistoryIcon(const GURL& page, HistoryIconCallback callback) override;
  void RunExtension(const std::string& id,
                    int32_t x,
                    int32_t y,
                    int32_t width,
                    int32_t height) override;

  // ToolbarActionsModel::Observer, for the pill's extension buttons:
  void OnToolbarActionAdded(const ToolbarActionsModel::ActionId& id) override;
  void OnToolbarActionRemoved(const ToolbarActionsModel::ActionId& id) override;
  void OnToolbarActionUpdated(const ToolbarActionsModel::ActionId& id) override;
  void OnToolbarModelInitialized() override;
  void OnToolbarPinnedActionsChanged() override;
  void OnToolbarActionsModelShutdown() override;
  void EditAddress() override;
  void NewTabBar() override;
  void NewSplit() override;
  void ToggleSidebar() override;
  void ToggleAi() override;
  void ShowTabMenu(const std::string& tab_id, int32_t x, int32_t y) override;
  void NewFolder() override;
  void MoveToNewFolder(const std::string& tab_id) override;
  void MoveTab(const std::string& tab_id,
               const std::string& place,
               const std::string& folder,
               const std::string& before) override;
  void RemoveFromFolder(const std::string& tab_id) override;
  void RenameFolder(const std::string& tab_id,
                    const std::string& name) override;
  void SetFolderOpen(const std::string& tab_id, bool open) override;
  void ShowFolderMenu(const std::string& tab_id,
                      int32_t x,
                      int32_t y) override;
  void NestFolder(const std::string& holder_id,
                  const std::string& parent_id) override;
  void NewFolderIn(const std::string& holder_id) override;
  void SwitchSpace(const std::string& space_id) override;
  void AddSpace() override;
  void UpdateSpace(arcla::mojom::SpacePtr space) override;
  void DeleteSpace(const std::string& space_id) override;
  void SetSpaceProfile(const std::string& space_id,
                       const std::string& profile_id) override;
  void NewProfile(const std::string& name,
                  const std::string& space_id,
                  NewProfileCallback callback) override;
  void RenameProfile(const std::string& profile_id,
                     const std::string& name,
                     RenameProfileCallback callback) override;
  void DeleteProfile(const std::string& profile_id) override;
  void DeleteUnusedProfiles() override;
  void MoveTabToSpace(const std::string& tab_id,
                      const std::string& space_id) override;
  void MakeSplit(const std::string& onto, const std::string& other) override;
  void SeparateSplit(const std::string& tab_id) override;
  void DragOverPage(const std::string& tab_id,
                    int32_t screen_x,
                    int32_t screen_y,
                    DragOverPageCallback callback) override;
  void DropOnPage(const std::string& tab_id,
                  int32_t screen_x,
                  int32_t screen_y) override;
  void EndDragOverPage() override;
  void ClearTabs(const std::vector<std::string>& tab_ids) override;
  void OpenArchived(const std::string& id) override;
  void RemoveArchived(const std::string& id) override;
  void OpenDownload(uint32_t id) override;
  void DownloadsShown() override;
  void ShowDownload(uint32_t id) override;
  void DragDownload(uint32_t id) override;

  // arcla::Archive::Observer:
  void OnArchiveChanged() override;
  // base::PowerSuspendObserver: a check a minute after the computer wakes.
  void OnResume() override;

  // ui::SimpleMenuModel::Delegate, for the tab's menu:
  void ExecuteCommand(int command_id, int event_flags) override;
  bool IsCommandIdChecked(int command_id) const override;
  void MenuClosed(ui::SimpleMenuModel* source) override;

  // GitHub folders (arcla_page_handler_github.cc).
  void GithubInit(GithubInitCallback callback) override;
  void GithubSave(const std::string& key, const std::string& state) override;
  void UpdateState(UpdateStateCallback callback) override;
  void UpdateCheck(UpdateCheckCallback callback) override;
  void UpdateOffer(const std::string& offer) override;
  void UpdateOpen(const std::string& url) override;
  void UpdaterState(UpdaterStateCallback callback) override;
  void UpdateFetch(const std::string& version) override;
  void UpdateRelaunch() override;
  void GithubFetch(const std::string& key,
                   const std::string& url,
                   const std::string& accept,
                   GithubFetchCallback callback) override;
  void GithubSetRows(const std::string& key,
                     std::vector<arcla::mojom::GithubRowPtr> rows) override;
  void GithubSignIn(const std::string& key, const std::string& org) override;
  void NewGithubFolder(const std::string& kind) override;
  void GithubListen(const std::string& key,
                    const std::string& socket_url,
                    const std::vector<std::string>& channels) override;
  void ShowGithubMenu(const std::string& key,
                      int32_t x,
                      int32_t y,
                      arcla::mojom::GithubMenuPtr menu) override;
  void ShowSidebarMenu(int32_t x, int32_t y) override;

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;
  void OnTabGroupChanged(const TabGroupChange& change) override;

  // content::WebContentsObserver, for the tab on screen:
  void DidStartLoading() override;
  void DidStopLoading() override;
  void DidStartNavigation(content::NavigationHandle* handle) override;
  void DidFinishNavigation(content::NavigationHandle* handle) override;
  void NavigationEntriesDeleted() override;
  void DidChangeVisibleSecurityState() override;
  void OnWebContentsFocused(
      content::RenderWidgetHost* render_widget_host) override;

 private:
  // Starts following the tab on screen and tells the page about it.
  void Follow();
  // Peek: opened, closed or its page changed. Its page is followed while it
  // is open (the pill, Back and Forward act on it).
  void OnPeekChanged();
  void SendAi();
  // Boosts: the site of the page on screen, to the sidebar.
  void SendBoost();
  // The origin Boosts for the page on screen belong to; empty for none.
  std::string BoostOrigin();
  void OnZapped(const std::string& selector);
  void OnZapEnded(bool by_person);
  void SendMiniPlayer();
  // A kept Peek's page: a tab right under the one it was over (a favorite's:
  // the first below the line), or a split with it.
  void AdoptPeek(std::unique_ptr<content::WebContents> contents,
                 tabs::TabInterface* over,
                 bool split);
  void Send();
  // The pill's extension buttons for the page on screen.
  void SendExtensions();
  void SendPinnedRows();
  void RunMenu(int32_t x, int32_t y);
  // A new holder at `index`; returns its index (-1 if none was made).
  int MakeHolder(int index);
  // Puts the tabs at these (sorted, side by side) indices into a new folder
  // and has its name typed.
  void MakeFolder(const std::vector<int>& indices);
  // Keeps the window right around holders: one in every folder, never on
  // screen, never the only tabs left.
  void TidyHolders();
  bool tidy_queued_ = false;

  // History per space (arcla_space_history.h): every tab's pages, as they
  // are visited, by the tab's handle.
  class VisitWatcher;
  void WatchVisits();
  std::map<int32_t, std::unique_ptr<VisitWatcher>> visit_watchers_;

  void DeleteSpaceNow(const std::string& space_id);
  // Logins per space and Profiles (arcla_page_handler_logins.cc).
  std::string LoginsOfSpace(const std::string& space_id) const;
  // What is wrong with a Profile's name (empty: nothing); `except` is the
  // Profile being renamed.
  std::string ProfileNameError(const std::string& name,
                               const std::string& except) const;
  // The space goes to the Profile (saving opens its tabs again).
  void MoveSpaceToProfile(const std::string& space_id,
                          const std::string& profile_id);
  // The Profiles go: their spaces to Default, their storage and history
  // deleted.
  void DeleteProfilesNow(const std::vector<std::string>& ids);
  // The Profile named so (made when there is none), for an import; "" for
  // Default.
  std::string ProfileForImport(const std::string& name);
  // Keeps each tab's logins with it in the session.
  void MarkLogins();
  // Opens the tab again in its place with these logins: same address and
  // way back, same row, folder and split, on screen if it was. The new tab,
  // or null.
  tabs::TabInterface* Reopen(tabs::TabInterface* tab,
                             const std::string& logins);
  // Every tab below the favorites has its space's logins: one that does not
  // (its space's changed, it came to another space) is opened again. The
  // number of rows that were.
  int EnforceLogins();
  void QueueEnforceLogins();
  bool logins_queued_ = false;
  std::set<int32_t> logins_failed_;
  // The index of the window's tab with this tab service id, or -1.
  int IndexOf(const std::string& tab_id) const;
  // Marks a pinned row and saves the mark with the session.
  void MarkPinnedRow(int index, bool pinned);
  // Sets one of Arcla's marks on a tab and saves it with the session.
  void Mark(int index, const char* key, bool on);
  void MarkValue(int index, const char* key, const std::string& value);
  void MoveFolder(int holder, int before);

  // Folders inside folders.
  // The folder's holder, as an index; -1 if it has none.
  int HolderIndex(const tab_groups::TabGroupId& group) const;
  // The folder's key (kFolderIdKey), given it now if it has none.
  std::string FolderKey(const tab_groups::TabGroupId& group);
  // The folder this one is in, if it is in one (in this window and space).
  std::optional<tab_groups::TabGroupId> ParentFolder(
      const tab_groups::TabGroupId& group) const;
  // The folders right in this one, in the window's order.
  std::vector<tab_groups::TabGroupId> ChildFolders(
      const tab_groups::TabGroupId& group) const;
  // Whether `group` is `ancestor` or in it, at any depth.
  bool IsInFolder(const tab_groups::TabGroupId& group,
                  const tab_groups::TabGroupId& ancestor) const;
  // Where the folder and those in it end: one past their last tab.
  int FolderEnd(const tab_groups::TabGroupId& group) const;
  // Puts every folder that is in another right after it (and after the
  // folders before it in there), in the window's tabs.
  void ArrangeFolders();
  void ArrangeIn(const tab_groups::TabGroupId& group, int depth);

  // Spaces.
  int WindowId() const;
  std::vector<arcla::Space> Spaces() const;
  // The window's space on screen (set when the sidebar starts).
  std::string Active() const;
  // Puts the window on `id` (a space that exists) and tells and repaints.
  void SetActive(const std::string& id);
  // The space a tab belongs to (empty if none yet).
  static std::string SpaceOf(content::WebContents* contents);
  // Tabs with no space, or one that is gone, join the space on screen.
  void AdoptTabs();
  void SendSpaces();
  // The window's own colours (background, buttons, Chromium's menus).
  void Repaint();
  void OnSpacesPrefChanged();

  mojo::Receiver<arcla::mojom::PageHandler> receiver_;
  mojo::Remote<arcla::mojom::Page> page_;
  // The window outlives the sidebar's page, which is one of its views.
  const raw_ptr<BrowserWindowInterface> browser_;
  // The pill's extension buttons as last sent (not sent again unchanged).
  std::vector<arcla::mojom::ExtensionButtonPtr> extensions_sent_;
  base::ScopedObservation<ToolbarActionsModel, ToolbarActionsModel::Observer>
      extensions_observation_{this};

  // Arcla's keys for spaces and rows, from the browser's command table.
  void OnKey(arcla::Key key, int place);
  // One of the command bar's actions for this window (arcla::RunAction).
  void OnAction(const std::string& action);
  // What is sent to one of the window's spaces (arcla/links.h): an address
  // from another app, or the page of a Little Arcla.
  void OnLink(const GURL& url,
              content::WebContents* from,
              const std::string& space);
  // "Links from other apps", in the sidebar's menu.
  void AddLinksMenu();
  // The place a rule's submenu line stands for: Little Arcla, then each
  // space.
  std::string LinkMenuPlace(int line) const;

  // The Archive.
  // An entry for the tab, or none for a tab with no web page in it.
  std::optional<arcla::ArchiveEntry> EntryFor(content::WebContents* contents,
                                              const std::string& why);
  // Closes the tabs into the Archive.
  void ArchiveTabs(const std::vector<tabs::TabHandle>& tabs,
                   const std::string& why);
  // Auto-archive: tabs below the line unused for their space's time.
  void ArchiveDue();
  void SendArchive();
  // Where a tab goes to be the first below the line in `space`.
  int TopIndex(const std::string& space, int skip);

  // A tab dragged over the page: the tab it would make a split with (the
  // page on screen, or for the tab on screen itself the space's tab used
  // before it) and the half under the pointer (0 left, 1 right), or nothing.
  // Over a split of two or three (Arc's splits hold up to four), the split
  // it would join: `side` is then its place among the panes there would be,
  // along the split's way (left to right, or top to bottom).
  struct PageDrop {
    raw_ptr<tabs::TabInterface> dragged;
    raw_ptr<tabs::TabInterface> partner;
    int side;
    std::optional<split_tabs::SplitTabId> join;
  };
  std::optional<PageDrop> PageDropAt(const std::string& tab_id,
                                     int32_t screen_x,
                                     int32_t screen_y);
  // A split taken apart while one of its tabs moves (pinned, into a folder,
  // to another space...), then put back together where that tab went: the
  // others take its state and keep their places beside it.
  struct HeldSplit {
    HeldSplit();
    HeldSplit(const HeldSplit&);
    HeldSplit& operator=(const HeldSplit&);
    ~HeldSplit();
    tabs::TabHandle moved;
    // The split's tabs in order, `moved` among them (two to four).
    std::vector<tabs::TabHandle> tabs;
    split_tabs::SplitTabVisualData visual;
  };
  // A split's tabs take `from`'s state: favorite or not, pinned row or not,
  // its folder, its space.
  void TakeState(tabs::TabInterface* from, tabs::TabInterface* to);
  // Split view as in Arc: the page in use in a split is closed; the split
  // is turned to stacked (`stacked`) or side by side.
  void CloseSplitPane();
  void SetSplitStacked(bool stacked);
  std::optional<HeldSplit> HoldSplit(const std::string& tab_id);
  // The same rows in every window: a tab whose page is in another window
  // gets it here first (a split is made of pages). Its id now.
  std::string PageHere(const std::string& tab_id);
  void Rejoin(const HeldSplit& held);
  // The tab's own moves, one tab at a time (the mojom calls above hold its
  // split round them).
  void SetPinnedRowOne(const std::string& tab_id, bool pinned);
  // Gives each pinned row and favorite its own page (the one it is on) when
  // it has none, and takes it from a tab that is neither any more.
  void KeepHomes();
  void ForgetLooseHomes();
  void MoveToNewFolderOne(const std::string& tab_id);
  void MoveTabOne(const std::string& tab_id,
                  const std::string& place,
                  const std::string& folder,
                  const std::string& before);
  void RemoveFromFolderOne(const std::string& tab_id);
  void MoveTabToSpaceOne(const std::string& tab_id,
                         const std::string& space_id);

  // GitHub folders. The site they ask (an origin).
  GURL GithubBase() const;
  // The folder with this key in this window, and a folder's key (empty: not
  // a GitHub folder).
  std::optional<tab_groups::TabGroupId> GithubGroup(
      const std::string& key) const;
  std::string GithubKeyOf(const tab_groups::TabGroupId& group) const;
  bool IsGithubFolder(const tab_groups::TabGroupId& group) const;
  // A folder there is becomes a GitHub folder of `kind` ("pulls", "issues").
  void MakeGithubFolderOf(const tab_groups::TabGroupId& group,
                          const std::string& kind);
  void SendGithubMarks();
  void GithubForget(const std::string& key);
  void OnGithubAnswer(network::SimpleURLLoader* loader,
                      GithubFetchCallback callback,
                      std::optional<std::string> body);
  // Closes a row for the folder (not as the person would).
  void GithubCloseRow(tabs::TabInterface* tab);
  // Rows whose pull request left the list go once they are off screen.
  void GithubDropGone();
  void GithubTabsChanged(const TabStripModelChange& change,
                         const TabStripSelectionChange& selection);
  // A row out of its folder becomes an ordinary tab; a tab put into a
  // GitHub folder comes out right under it. True when anything changed.
  bool GithubTidy();
  void PutUnderFolder(tabs::TabInterface* tab,
                      const tab_groups::TabGroupId& group);
  bool IsGithubCommand(int command_id) const;
  bool GithubChecked(int command_id) const;
  void GithubCommand(int command_id);
  // For arcla_page_handler_github.cc: the folder's tabs (holder included),
  // and where a new folder goes.
  static std::vector<int> TabsOfFolder(TabStripModel* model,
                                       const tab_groups::TabGroupId& group);
  static int NewFolderIndex(TabStripModel* model);

  // Rows (tab handles) that stay only while they are on screen.
  std::set<int32_t> gh_gone_;
  // The GitHub folders made from a folder there was (MakeGithubFolderOf) that
  // have not had their first list: the pull requests' tabs in them wait for
  // it, to be its rows (GithubTidy, GithubSetRows).
  std::set<std::string> gh_adopting_;
  // Folders being deleted: their rows are not "closed by hand".
  std::set<std::string> gh_deleting_;
  std::vector<std::unique_ptr<network::SimpleURLLoader>> github_loaders_;
  // The folder's menu while it is open.
  std::string github_menu_key_;
  arcla::mojom::GithubMenuPtr github_menu_;
  bool github_menu_open_ = false;
  std::unique_ptr<ui::SimpleMenuModel> github_new_model_;
  std::unique_ptr<ui::SimpleMenuModel> github_repos_model_;
  std::unique_ptr<ui::SimpleMenuModel> github_every_model_;
  // Live GitHub folders (arcla_github_live.h): what each folder hears, and
  // one socket for each set of logins that hears something.
  struct GithubListening {
    std::string logins;
    GURL url;
    std::set<std::string> channels;
  };
  std::map<std::string, GithubListening> github_listening_;
  std::map<std::string, std::unique_ptr<ArclaGithubLive>> github_live_;
  void GithubLiveUpdate(const std::string& logins);
  // The logins of the space a folder is in.
  std::string GithubLogins(const std::string& key) const;

  // The tab's menu while it is open, and the tab it is for.
  std::unique_ptr<ui::SimpleMenuModel> menu_model_;
  // The tab menu's "Move to Space" and the spaces it lists, in its order.
  std::unique_ptr<ui::SimpleMenuModel> space_menu_model_;
  std::vector<std::string> menu_spaces_;
  std::unique_ptr<views::MenuRunner> menu_runner_;
  // The ad blocker that comes with Arcla: its line in the sidebar's menu.
  std::unique_ptr<ArclaAdblock> adblock_;
  // Chromium's app menu, opened from the bottom row (the menu after its
  // model: it holds a pointer to it).
  std::unique_ptr<AppMenuModel> app_menu_model_;
  std::unique_ptr<AppMenu> app_menu_;
  tabs::TabHandle menu_tab_;
  // Each space's tab used last in this window, to go back to.
  std::map<std::string, tabs::TabHandle> last_tab_;
  PrefChangeRegistrar prefs_;
  // The profile's Archive, and the checks for tabs to archive: a minute
  // after the window opens or the computer wakes, then every 5 minutes.
  raw_ptr<arcla::Archive> archive_;
  base::OneShotTimer archive_soon_;
  base::RepeatingTimer archive_every_;
  base::CallbackListSubscription peek_changed_;
  base::CallbackListSubscription ai_changed_;
  std::unique_ptr<ArclaMiniPlayer> mini_player_;
  // Export Spaces and Import Spaces (docs/firefox-design.md, "Spaces
  // file").
  ArclaSheet* Sheet();
  void PickSpacesFile(bool save);
  // Every space with its rows above the line, and the favorites: web pages
  // only.
  arcla::SpacesFile GatherSpacesFile();
  void WriteSpaces(const base::FilePath& path);
  void OnSpacesWritten(const base::FilePath& path,
                       arcla::FileCounts counts,
                       bool ok);
  void ReadSpaces(const base::FilePath& path);
  void OnSpacesRead(const base::FilePath& path,
                    base::expected<arcla::SpacesFile, std::string> file);
  void OnSpacesSheet(const std::string& button);
  // The Arcla Profile for an Arc profile folder: Default for Arc's first,
  // else the Profile of the same name (made when there is none).
  std::string ArcProfileLogins(const std::string& folder);
  // The Profile of an Arc profile's folder if there is one ("" for Arc's
  // Default), without making one.
  std::optional<std::string> ArcProfileFound(const std::string& folder) const;
  // One space of the file at a time, so the window is not held up.
  void ImportNextSpace();
  void FinishImport();
  // A new profile's starting space, when nothing is in it yet.
  bool StarterIsEmpty();
  // A tab from a file, not loaded until it is clicked: at `index`, a pinned
  // row, in a folder, or a favorite.
  content::WebContents* AddImportedTab(
      const arcla::FileItem& tab,
      const std::string& space,
      int index,
      bool pinned_row,
      std::optional<tab_groups::TabGroupId> group,
      bool favorite,
      const std::string* logins = nullptr);
  // A row (a tab or a split) at the end of the rows above the line, or of
  // the folder.
  void AddImportedRow(const arcla::FileItem& row,
                      const std::string& space,
                      std::optional<tab_groups::TabGroupId> group,
                      arcla::FileCounts& made,
                      bool loose = false);
  // The folder made, after the rows above the line.
  // A folder and what is in it, the folders in it too; inside `parent` when
  // given.
  std::optional<tab_groups::TabGroupId> AddImportedFolder(
      const arcla::FileItem& folder,
      const std::string& space,
      arcla::FileCounts& made,
      std::optional<tab_groups::TabGroupId> parent = std::nullopt,
      int depth = 0);
  // A new Arcla's own empty starting space goes, and the window goes to
  // `go_to`.
  void DropEmptyStarter(const std::string& go_to);
  void FinishSpacesImport();

  // Import from Arc (docs/firefox-design.md, "Import from Arc"); in
  // arcla_page_handler_arc.cc.
  // What Arc has, and what was imported from it before.
  struct ArcRead {
    ArcRead();
    ~ArcRead();
    std::optional<arcla::ArcFolders> found;
    arcla::ArcPlan plan;
    std::optional<arcla::ArcState> state;
    // The Arc profiles that hold browser data.
    std::vector<std::string> profiles;
    // The name Arc shows for each profile folder (Profiles, as in Arc).
    std::map<std::string, std::string> profile_names;
  };
  struct ArcImport {
    ArcImport();
    ~ArcImport();
    std::unique_ptr<ArcRead> read;
    // What was imported, with this import's added as it goes.
    arcla::ArcState state;
    // Chosen: the spaces, the favourites, and whether Today's tabs come.
    std::vector<arcla::ArcSpace> spaces;
    std::vector<arcla::ArcItem> favorites;
    bool unpinned = false;
    // And of Arc's browser data.
    bool history = false;
    bool autofill = false;
    bool passwords = false;
    bool cookies = false;
    // The steps, as the sheet shows them: "wait", "now", "ok", "warn",
    // "skip"; and which is which (-1: not one of them).
    struct Step {
      std::string kind;
      std::string text;
      std::string note;
    };
    std::vector<Step> steps;
    int tabs_step = -1;
    int history_step = -1;
    int autofill_step = -1;
    int passwords_step = -1;
    int cookies_step = -1;
    // Puts Arc's browser data into the profile.
    std::unique_ptr<ArclaArcData> data;
    // The addresses of the tabs brought over (their icons are Arc's).
    std::set<std::string> urls;
    // The addresses of the tabs in the space being imported into: one of
    // Arc's that is there already is not brought again.
    std::set<std::string> space_urls;
    size_t next = 0;
    bool running = false;
    bool stop = false;
    bool done = false;
    arcla::FileCounts made;
    std::string first_space;
  };
  // Looks for Arc (the menu's line is greyed without it); `offer`: a new
  // Arcla's first window offers the import when it is there.
  static std::unique_ptr<ArcRead> ReadArc(const base::FilePath& profile_dir);
  // `chrome_next`: then, when Arc was not offered, Chrome is (once).
  void FindArcSoon(bool offer, bool chrome_next = false);
  void OnArcFound(bool offer, bool chrome_next, bool found);
  void ShowArcOffer();
  void OnArcRead(std::unique_ptr<ArcRead> read);
  void ShowArcChooser();
  void OnArcSheet(const std::string& button);
  void RunArcImport();
  void ShowArcProgress();
  // A step begins, or ends with what it says then.
  void StartArcStep(int step);
  void FinishArcStep(int step,
                     bool ok,
                     std::string text,
                     std::string note = {});
  void OnArcIcons(int found);
  void ImportNextArcSpace();
  void FinishArcImport();
  void OnArcTabsSaved(bool saved);
  void ArcHistoryStep();
  void OnArcHistory(int pages, bool failed);
  void ArcAutofillStep();
  void ArcPasswordsStep();
  void OnArcPasswords(int added, bool failed);
  void ArcCookiesStep();
  void OnArcCookies(ArclaArcData::Cookies cookies);
  void ArcStepsDone();
  void ShowArcResult();

  // Import from Chrome (arcla_page_handler_chrome.cc): Chrome's browser data,
  // read as Arc's is. The steps are the Arc import's kind.
  struct ChromeImport {
    ChromeImport();
    ~ChromeImport();
    base::FilePath user_data;
    std::vector<arcla::ChromeProfile> profiles;
    std::vector<ArcImport::Step> steps;
    int autofill_step = -1;
    int passwords_step = -1;
    int history_step = -1;
    int cookies_step = -1;
    // Passwords Chrome locks to itself: the result offers its password file.
    int passwords_locked = 0;
    std::unique_ptr<ArclaArcData> data;
    bool running = false;
    bool stop = false;
    bool done = false;
  };
  void ImportFromChrome();
  // At a start: with Chrome on the computer, Arcla offers it once.
  void FindChromeSoon();
  void OnChromeFound(bool found);
  void ShowChromeOffer();
  void ShowChromeChooser(std::unique_ptr<ChromeImport> read);
  void OnChromeSheet(const std::string& button);
  void RunChromeImport(std::vector<std::string> folders);
  void StartChromeStep(int step);
  void FinishChromeStep(int step,
                        bool ok,
                        std::string text,
                        std::string note = std::string());
  void ShowChromeProgress();
  void ChromeAutofillStep();
  void ChromePasswordsStep();
  void ChromeHistoryStep();
  void ChromeCookiesStep();
  void ShowChromeResult();
  // Rows of Arc's, at the end of the space's rows above the line (or below
  // it, or in a folder). A folder inside `folder_name`'s folder becomes its
  // own, right after.
  void PlaceArcRows(const std::vector<arcla::ArcItem>& items,
                    const std::string& space,
                    bool pinned,
                    std::optional<tab_groups::TabGroupId> group,
                    const std::string& folder_name);
  void AddArcFolder(const arcla::ArcItem& folder,
                    const std::string& space,
                    const std::string& label,
                    std::optional<tab_groups::TabGroupId> parent);
  std::unique_ptr<ArcImport> arc_;
  std::unique_ptr<ChromeImport> chrome_;
  // Whether Arc is on the computer, once known.
  std::optional<bool> arc_found_;
  struct SpacesImport {
    arcla::SpacesFile file;
    size_t next = 0;
    bool running = false;
    arcla::FileCounts made;
    // The spaces made, in the file's order.
    std::vector<std::string> made_spaces;
  };
  std::unique_ptr<SpacesImport> import_;
  // The update card: the feed being read, and its answer.
  std::unique_ptr<network::SimpleURLLoader> update_loader_;
  void OnUpdateFeed(UpdateCheckCallback callback,
                    std::optional<std::string> body);
  void SendUpdateOffer();
  void SendUpdaterState();
  base::CallbackListSubscription updater_subscription_;
  // The first space the last import made ("Show my spaces").
  std::string imported_first_;
  scoped_refptr<ui::SelectFileDialog> file_dialog_;
  bool file_dialog_saves_ = false;

  // Zap, while it is on, and the site it is for.
  std::unique_ptr<ArclaZap> zap_;
  std::string zap_origin_;
  // The sidebar's menu and its "Links in pinned tabs and favorites".
  std::unique_ptr<ui::SimpleMenuModel> links_menu_model_;
  // "Links from other apps": its submenus, and what their lines stand for.
  std::vector<std::unique_ptr<ui::SimpleMenuModel>> link_menus_;
  std::vector<arcla::LinkRule> link_rules_;
  std::vector<std::string> link_spaces_;
  std::string link_here_;
  // HistoryIcon's requests, cancelled with the page.
  base::CancelableTaskTracker history_icons_;
  // The sidebar's Downloads (this window's profile's).
  std::unique_ptr<ArclaDownloads> downloads_;

  base::WeakPtrFactory<ArclaPageHandler> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_
