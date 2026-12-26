// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"

#include "chrome/browser/ui/webui/arcla/arcla_updater.h"

#include "chrome/browser/ui/webui/arcla/arcla_space_history.h"
#include "chrome/browser/ui/webui/arcla/arcla_windows.h"

#include "chrome/app/chrome_command_ids.h"
#include "chrome/browser/ui/browser_commands.h"

#include <utility>

#include <algorithm>
#include <cstdlib>
#include <functional>
#include <map>
#include <optional>
#include <set>

#include "base/functional/bind.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/uuid.h"
#include "base/task/sequenced_task_runner.h"
#include "chrome/browser/ui/navigator/browser_navigator.h"
#include "chrome/browser/ui/navigator/browser_navigator_params.h"
#include "chrome/browser/ui/tabs/tab_enums.h"
#include "chrome/browser/ui/tabs/tab_group_model.h"
#include "chrome/common/webui_url_constants.h"
#include "components/tab_groups/tab_group_color.h"
#include "components/tab_groups/tab_group_id.h"
#include "components/tab_groups/tab_group_visual_data.h"
#include "components/tabs/public/tab_group.h"
#include "url/url_constants.h"
#include "base/strings/utf_string_conversions.h"
#include "base/base64.h"
#include "base/pickle.h"
#include "base/power_monitor/power_monitor.h"
#include "chrome/browser/ui/browser_tabrestore.h"
#include "chrome/browser/ui/tabs/split_tab_metrics.h"
#include "components/tabs/public/split_tab_data.h"
#include "components/sessions/content/content_serialized_navigation_builder.h"
#include "components/sessions/core/serialized_navigation_entry.h"
#include "components/sessions/core/serialized_user_agent_override.h"
#include "content/public/browser/navigation_entry.h"
#include "chrome/browser/arcla/ai.h"
#include "chrome/browser/favicon/favicon_service_factory.h"
#include "components/favicon/core/favicon_service.h"
#include "components/favicon_base/favicon_types.h"
#include "components/keyed_service/core/service_access_type.h"
#include "base/command_line.h"
#include "base/files/file_util.h"
#include "base/path_service.h"
#include "base/task/thread_pool.h"
#include "chrome/browser/arcla/boosts.h"
#include "chrome/common/chrome_paths.h"
#include "ui/shell_dialogs/select_file_policy.h"
#include "ui/shell_dialogs/selected_file_info.h"
#include "chrome/browser/ui/webui/arcla/arcla_mini_player.h"
#include "base/strings/escape.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/arcla/version.h"
#include "components/prefs/pref_service.h"
#include "ui/color/color_provider_key.h"
#include "ui/views/widget/widget.h"
#include "ui/views/window/non_client_view.h"
#include "chrome/browser/sessions/session_service.h"
#include "chrome/browser/sessions/session_service_factory.h"
#include "components/sessions/content/session_tab_helper.h"
#include "components/tabs/public/tab_interface.h"
#include "chrome/browser/autocomplete/autocomplete_classifier_factory.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ssl/chrome_security_state_util.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "base/functional/callback_helpers.h"
#include "chrome/browser/ui/tabs/tab_muted_utils.h"
#include "chrome/browser/ui/toolbar/app_menu_model.h"
#include "chrome/browser/ui/toolbar/toolbar_action_view_model.h"
#include "chrome/browser/ui/toolbar/toolbar_actions_model.h"
#include "ui/base/webui/web_ui_util.h"
#include "ui/gfx/image/image_skia.h"
#include "ui/gfx/image/image_skia_rep.h"
#include "chrome/browser/ui/views/extensions/extensions_toolbar_button.h"
#include "chrome/browser/ui/views/extensions/extensions_toolbar_desktop.h"
#include "chrome/browser/ui/views/frame/arcla_keys.h"
#include "chrome/browser/ui/views/toolbar/toolbar_action_view.h"
#include "chrome/browser/ui/views/toolbar/app_menu.h"
#include "chrome/browser/ui/views/toolbar/toolbar_view.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/tabs/tab_strip_model_delegate.h"
#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"
#include "chrome/browser/ui/views/frame/arcla_boosts.h"
#include "chrome/browser/ui/views/frame/arcla_sheet.h"
#include "chrome/browser/ui/views/frame/arcla_command_bar.h"
#include "chrome/browser/ui/views/frame/arcla_peek_view.h"
#include "chrome/browser/sessions/session_service.h"
#include "chrome/browser/sessions/session_service_factory.h"
#include "third_party/abseil-cpp/absl/cleanup/cleanup.h"
#include "chrome/browser/ui/views/frame/arcla_recent_tabs.h"
#include "chrome/browser/ui/views/frame/arcla_split_drop_view.h"
#include "chrome/browser/ui/views/frame/arcla_window_background.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/multi_contents_view.h"
#include "chrome/browser/ui/views/frame/vertical_tab_strip_region_view.h"
#include "components/omnibox/browser/autocomplete_classifier.h"
#include "components/omnibox/browser/autocomplete_match.h"
#include "components/security_state/core/security_state.h"
#include "components/url_formatter/url_formatter.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/common/referrer.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/reload_type.h"
#include "content/public/browser/web_contents.h"
#include "third_party/metrics_proto/omnibox_event.pb.h"
#include "ui/base/mojom/window_open_disposition.mojom.h"
#include "ui/base/mojom/menu_source_type.mojom.h"
#include "ui/views/controls/menu/menu_runner.h"
#include "ui/views/view.h"
#include "url/gurl.h"
#include "url/origin.h"

ArclaPageHandler::ArclaPageHandler(
    mojo::PendingReceiver<arcla::mojom::PageHandler> receiver,
    mojo::PendingRemote<arcla::mojom::Page> page,
    BrowserWindowInterface* browser)
    : receiver_(this, std::move(receiver)),
      page_(std::move(page)),
      browser_(browser) {
  browser_->GetTabStripModel()->AddObserver(this);
  if (ToolbarActionsModel* actions =
          ToolbarActionsModel::Get(browser_->GetProfile())) {
    extensions_observation_.Observe(actions);
  }
  // Profiles (as in Arc): the sets of logins from before them become
  // Profiles, named after their spaces; nothing is deleted or reopened.
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    arcla::SyncProfiles(browser_->GetProfile()->GetPrefs());
  }
  prefs_.Init(browser_->GetProfile()->GetPrefs());
  prefs_.Add(arcla::kSpacesPref,
             base::BindRepeating(&ArclaPageHandler::OnSpacesPrefChanged,
                                 base::Unretained(this)));
  prefs_.Add(arcla::kProfilesPref,
             base::BindRepeating(&ArclaPageHandler::OnSpacesPrefChanged,
                                 base::Unretained(this)));
  prefs_.Add(arcla::kUpdateOfferPref,
             base::BindRepeating(&ArclaPageHandler::SendUpdateOffer,
                                 base::Unretained(this)));
  updater_subscription_ = ArclaUpdater::Get()->AddObserver(base::BindRepeating(
      &ArclaPageHandler::SendUpdaterState, base::Unretained(this)));
  prefs_.Add(arcla::kBoostsPref,
             base::BindRepeating(&ArclaPageHandler::SendBoost,
                                 base::Unretained(this)));
  // The window's space: the one of the tab on screen (a window put back
  // from the last session), or where the last window was, or the first.
  {
    const std::vector<arcla::Space> spaces = Spaces();
    auto exists = [&](const std::string& id) {
      return std::ranges::any_of(spaces,
                                 [&](const auto& sp) { return sp.id == id; });
    };
    TabStripModel* model = browser_->GetTabStripModel();
    std::string id = Active();
    if (!exists(id) && model->active_index() >= 0 &&
        !model->IsTabPinned(model->active_index())) {
      id = SpaceOf(model->GetWebContentsAt(model->active_index()));
    }
    if (!exists(id)) {
      id = browser_->GetProfile()->GetPrefs()->GetString(
          arcla::kActiveSpacePref);
    }
    if (!exists(id)) {
      id = spaces.front().id;
    }
    arcla::SetActiveSpace(WindowId(), id);
  }
  arcla::SetKeyHandler(WindowId(),
                       base::BindRepeating(&ArclaPageHandler::OnKey,
                                           base::Unretained(this)));
  arcla::SetActionHandler(WindowId(),
                          base::BindRepeating(&ArclaPageHandler::OnAction,
                                              base::Unretained(this)));
  AdoptTabs();
  MarkLogins();
  QueueEnforceLogins();
  // Links from other apps sent to a space of this window, and those that
  // came before this sidebar was there.
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    arcla::SetLinkHandler(WindowId(),
                          base::BindRepeating(&ArclaPageHandler::OnLink,
                                              base::Unretained(this)));
  }
  if (ArclaAiPanel* ai = ArclaAiPanel::For(browser_)) {
    ai_changed_ = ai->AddChangedCallback(base::BindRepeating(
        &ArclaPageHandler::SendAi, base::Unretained(this)));
  }
  SendAi();
  adblock_ = std::make_unique<ArclaAdblock>(browser_);
  mini_player_ = std::make_unique<ArclaMiniPlayer>(
      browser_, base::BindRepeating(&ArclaPageHandler::SendMiniPlayer,
                                    base::Unretained(this)));
  SendMiniPlayer();
  if (ArclaPeekView* peek = ArclaPeekView::For(browser_)) {
    peek_changed_ = peek->AddChangedCallback(base::BindRepeating(
        &ArclaPageHandler::OnPeekChanged, base::Unretained(this)));
    peek->SetKeeper(base::BindRepeating(&ArclaPageHandler::AdoptPeek,
                                        weak_factory_.GetWeakPtr()));
  }
  Follow();
  SendPinnedRows();
  SendSpaces();
  Repaint();
  // The tab on screen when the window is made (a restored window): no change
  // of tab brings it on screen, so a blank row loads its own page now.
  LoadHomeIfBlank(browser_->GetTabStripModel()->GetActiveWebContents());
  // Downloads (a private window's are its own).
  downloads_ = std::make_unique<ArclaDownloads>(
      browser_->GetProfile(),
      base::BindRepeating(
          [](ArclaPageHandler* handler,
             std::vector<arcla::mojom::DownloadRowPtr> rows) {
            handler->page_->DownloadsChanged(std::move(rows));
          },
          base::Unretained(this)));
  // The Archive (none for a private window: it archives nothing).
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    archive_ = arcla::Archive::For(browser_->GetProfile());
    archive_->AddObserver(this);
    SendArchive();
    archive_soon_.Start(
        FROM_HERE, arcla::ClockMoved() ? base::Seconds(2) : base::Minutes(1),
        base::BindOnce(&ArclaPageHandler::ArchiveDue, base::Unretained(this)));
    archive_every_.Start(
        FROM_HERE, base::Minutes(5),
        base::BindRepeating(&ArclaPageHandler::ArchiveDue,
                            base::Unretained(this)));
    base::PowerMonitor::GetInstance()->AddPowerSuspendObserver(this);
  }
  // Import from Arc: a new Arcla, on the computer of someone with Arc,
  // offers it once, before anything else.
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    PrefService* prefs = browser_->GetProfile()->GetPrefs();
    FindArcSoon(!arcla::StarterSpace(prefs).empty() &&
                prefs->GetBoolean(arcla::kArcOfferPref),
                /*chrome_next=*/true);
  }
  // The command bar's page loads now, so it opens at once the first time.
  if (BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_)) {
    view->arcla_command_bar();
    // A window opens with its sidebar, whatever the last one ended on.
    if (view->arcla_sidebar_region() &&
        view->arcla_sidebar_region()->arcla_hidden()) {
      view->arcla_sidebar_region()->ArclaToggleHidden();
    }
  }
  WatchVisits();
  // The same rows in every window, as in Arc.
  ArclaWindows::Add(browser_, this,
                    base::BindRepeating(&ArclaPageHandler::SendPinnedRows,
                                        weak_factory_.GetWeakPtr()));
}

// A tab's pages, kept with its space as they are visited (the whole chain of
// redirects), for history per space. Not in a private window.
class ArclaPageHandler::VisitWatcher : public content::WebContentsObserver {
 public:
  explicit VisitWatcher(content::WebContents* contents)
      : content::WebContentsObserver(contents) {}

  void Watch(content::WebContents* contents) {
    if (web_contents() != contents) {
      Observe(contents);
    }
  }

  // content::WebContentsObserver:
  void DidFinishNavigation(content::NavigationHandle* handle) override {
    if (!handle->IsInPrimaryMainFrame() || !handle->HasCommitted() ||
        handle->IsSameDocument() || handle->IsErrorPage()) {
      return;
    }
    arcla::SpaceHistory* history = arcla::SpaceHistory::For(
        Profile::FromBrowserContext(web_contents()->GetBrowserContext()));
    if (!history) {
      return;
    }
    const std::string space = ArclaPageHandler::SpaceOf(web_contents());
    const std::string logins = arcla::LoginsOf(web_contents());
    for (const GURL& url : handle->GetRedirectChain()) {
      history->Visited(space, logins, url);
    }
  }
};

void ArclaPageHandler::WatchVisits() {
  TabStripModel* model = browser_->GetTabStripModel();
  if (browser_->GetProfile()->IsOffTheRecord()) {
    return;
  }
  std::map<int32_t, std::unique_ptr<VisitWatcher>> watchers;
  for (int i = 0; i < model->count(); ++i) {
    tabs::TabInterface* tab = model->GetTabAtIndex(i);
    const int32_t handle = tab->GetHandle().raw_value();
    auto it = visit_watchers_.find(handle);
    std::unique_ptr<VisitWatcher> watcher =
        it == visit_watchers_.end()
            ? std::make_unique<VisitWatcher>(tab->GetContents())
            : std::move(it->second);
    watcher->Watch(tab->GetContents());
    watchers[handle] = std::move(watcher);
  }
  visit_watchers_ = std::move(watchers);
}

ArclaPageHandler::~ArclaPageHandler() {
  ArclaWindows::Remove(browser_, this);
  visit_watchers_.clear();
  menu_runner_.reset();
  adblock_.reset();
  if (file_dialog_) {
    file_dialog_->ListenerDestroyed();
  }
  if (archive_) {
    archive_->RemoveObserver(this);
    base::PowerMonitor::GetInstance()->RemovePowerSuspendObserver(this);
  }
  arcla::SetKeyHandler(WindowId(), arcla::KeyHandler());
  arcla::SetActionHandler(WindowId(), arcla::ActionHandler());
  arcla::SetLinkHandler(WindowId(), arcla::LinkHandler());
  arcla::ForgetWindow(WindowId());
  browser_->GetTabStripModel()->RemoveObserver(this);
}

void ArclaPageHandler::GoBack() {
  if (web_contents() && web_contents()->GetController().CanGoBack()) {
    web_contents()->GetController().GoBack();
  }
}

void ArclaPageHandler::GoForward() {
  if (web_contents() && web_contents()->GetController().CanGoForward()) {
    web_contents()->GetController().GoForward();
  }
}

void ArclaPageHandler::ReloadOrStop() {
  if (!web_contents()) {
    return;
  }
  if (web_contents()->IsLoading()) {
    web_contents()->Stop();
  } else {
    web_contents()->GetController().Reload(content::ReloadType::NORMAL,
                                           /*check_for_repost=*/true);
  }
}

void ArclaPageHandler::Open(const std::string& text, bool in_new_tab) {
  // What the address bar would do with the same text: an address is gone to,
  // anything else is searched for with the default search engine.
  AutocompleteMatch match;
  AutocompleteClassifierFactory::GetForProfile(browser_->GetProfile())
      ->Classify(base::UTF8ToUTF16(text), /*in_keyword_mode=*/false,
                 /*allow_exact_keyword_match=*/true,
                 metrics::OmniboxEventProto::INVALID_SPEC, &match,
                 /*alternate_nav_url=*/nullptr);
  if (!match.destination_url.is_valid()) {
    return;
  }
  // With a Peek open, its page goes there.
  ArclaPeekView* peek = ArclaPeekView::For(browser_);
  if (!in_new_tab && peek && peek->IsOpen()) {
    peek->contents()->GetController().LoadURL(
        match.destination_url, content::Referrer(), match.transition,
        std::string());
    return;
  }
  browser_->OpenGURL(match.destination_url,
                     in_new_tab ? ui::mojom::WindowOpenDisposition::kNewForegroundTab
                                : ui::mojom::WindowOpenDisposition::kCurrentTab);
}

void ArclaPageHandler::ToggleSidebar() {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (view && view->arcla_sidebar_region()) {
    view->arcla_sidebar_region()->ArclaToggleHidden();
  }
}

void ArclaPageHandler::ToggleAi() {
  if (ArclaAiPanel* panel = ArclaAiPanel::For(browser_)) {
    panel->Toggle();
  }
}

void ArclaPageHandler::SendAi() {
  ArclaAiPanel* panel = ArclaAiPanel::For(browser_);
  page_->AiChanged(!!panel, panel && panel->IsOpen(), panel && panel->IsOff());
}

void ArclaPageHandler::EditAddress() {
  if (BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_)) {
    if (ArclaCommandBar* bar = view->arcla_command_bar()) {
      bar->ShowForActiveTab();
    }
  }
}

void ArclaPageHandler::NewTabBar() {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (view && view->ArclaShowNewTabBar()) {
    return;
  }
  // No tab on screen: a blank one, with the bar over it.
  NavigateParams params(browser_, GURL(chrome::kChromeUIArclaBlankURL),
                        ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
  params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
  Navigate(&params);
  EditAddress();
}

void ArclaPageHandler::NewSplit() {
  TabStripModel* model = browser_->GetTabStripModel();
  const int active = model->active_index();
  if (active < 0 || model->IsTabPinned(active) ||
      arcla::TabData::IsHolder(model->GetWebContentsAt(active))) {
    return;
  }
  // In a split already: Arc's Add Split View, a new blank page as its last
  // pane, the bar over it, while it has fewer than four.
  if (const std::optional<split_tabs::SplitTabId> split =
          model->GetSplitForTab(active)) {
    const std::vector<tabs::TabInterface*> tabs =
        model->GetSplitData(*split)->ListTabs();
    if (tabs.size() >= split_tabs::kMaxTabsInSplit) {
      return;
    }
    tabs::TabInterface* last = tabs.back();
    const int after = model->GetIndexOfTab(last) + 1;
    std::set<tabs::TabInterface*> before;
    for (int i = 0; i < model->count(); ++i) {
      before.insert(model->GetTabAtIndex(i));
    }
    model->delegate()->AddTabAt(GURL(chrome::kChromeUIArclaBlankURL), after,
                                /*foreground=*/false,
                                model->GetTabGroupForTab(after - 1),
                                /*pinned=*/false);
    tabs::TabInterface* added = nullptr;
    for (int i = 0; i < model->count(); ++i) {
      if (!before.contains(model->GetTabAtIndex(i))) {
        added = model->GetTabAtIndex(i);
      }
    }
    if (!added || added->IsSplit() || !model->ContainsSplit(*split)) {
      return;
    }
    TakeState(last, added);
    model->AddTabToSplit(*split, model->GetIndexOfTab(added),
                         static_cast<int>(tabs.size()));
    model->ActivateTabAt(model->GetIndexOfTab(added));
    EditAddress();
    return;
  }
  // As Chromium's own NewSplitTab, with Arcla's blank tab for the new half
  // (it is a row once a page loads in it).
  model->delegate()->AddTabAt(GURL(chrome::kChromeUIArclaBlankURL), active + 1,
                              /*foreground=*/true,
                              model->GetTabGroupForTab(active),
                              /*pinned=*/false);
  model->AddToNewSplit(
      {active},
      split_tabs::SplitTabVisualData(split_tabs::SplitTabLayout::kSideBySide),
      split_tabs::SplitTabCreatedSource::kToolbarButton);
  model->ActivateTabAt(active + 1);
  EditAddress();
}

void ArclaPageHandler::ResizeSidebar(int32_t amount, bool done) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (view && view->arcla_sidebar_region()) {
    view->arcla_sidebar_region()->OnResize(amount, done);
  }
}

namespace {

// A tab above the divider, Arc's pinned tabs: a favorite, a pinned row or a
// row in a folder (not a folder's holder).
bool IsSaved(TabStripModel* model, int index) {
  content::WebContents* contents = model->GetWebContentsAt(index);
  return !arcla::TabData::IsHolder(contents) &&
         (model->IsTabPinned(index) || arcla::TabData::IsPinnedRow(contents) ||
          model->GetTabGroupForTab(index).has_value());
}

}  // namespace

namespace {

// Where the rows below the divider start: after the favorites, the pinned
// rows and the folders, which the window keeps ahead of the others so that
// its tab order is the order on screen (as the Firefox build's orderPinned).
// `skip` is left out of the count.
int FirstLooseIndex(TabStripModel* model, int skip = -1) {
  int index = model->IndexOfFirstNonPinnedTab();
  int above = 0;
  for (int i = index; i < model->count(); ++i) {
    if (i == skip) {
      continue;
    }
    if (arcla::TabData::IsPinnedRow(model->GetWebContentsAt(i)) ||
        model->GetTabGroupForTab(i).has_value()) {
      ++above;
    }
  }
  return index + above;
}

}  // namespace

namespace {

// A new tab with no page in it yet (the command bar is over it).
bool IsBlankNewTab(content::WebContents* contents) {
  if (contents->IsLoading()) {
    return false;
  }
  const GURL& url = contents->GetVisibleURL();
  return url == GURL(chrome::kChromeUINewTabURL) ||
         url == GURL(chrome::kChromeUIArclaBlankURL) ||
         url == GURL(chrome::kChromeUINewTabPageURL);
}

}  // namespace

int ArclaPageHandler::IndexOf(const std::string& tab_id) const {
  int raw = 0;
  if (!base::StringToInt(tab_id, &raw)) {
    return -1;
  }
  tabs::TabInterface* tab = tabs::TabHandle(raw).Get();
  if (!tab) {
    return -1;
  }
  return browser_->GetTabStripModel()->GetIndexOfTab(tab);
}

void ArclaPageHandler::MarkPinnedRow(int index, bool pinned) {
  Mark(index, arcla::kPinnedKey, pinned);
}

void ArclaPageHandler::Mark(int index, const char* key, bool on) {
  MarkValue(index, key, on ? "1" : "");
}

void ArclaPageHandler::MarkValue(int index,
                                 const char* key,
                                 const std::string& value) {
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetWebContentsAt(index);
  arcla::TabData::Set(contents, key, value);
  SessionService* session =
      SessionServiceFactory::GetForProfile(browser_->GetProfile());
  const SessionID window_id =
      sessions::SessionTabHelper::IdForWindowContainingTab(contents);
  const SessionID tab_id = sessions::SessionTabHelper::IdForTab(contents);
  if (session && window_id.is_valid() && tab_id.is_valid()) {
    session->AddTabExtraData(window_id, tab_id, key, value);
  }
  // A tab in another space has that space's logins.
  if (std::string_view(key) == arcla::kSpaceKey) {
    QueueEnforceLogins();
  }
}

void ArclaPageHandler::SetPinnedRowOne(const std::string& tab_id, bool pinned) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  if (index < 0 || model->IsTabPinned(index) ||
      model->GetTabGroupForTab(index).has_value()) {
    return;
  }
  MarkPinnedRow(index, pinned);
  // Pinned, it goes last among the pinned rows; unpinned, it is the first
  // row under the divider: the same place, the end of the rows above it.
  const int to = FirstLooseIndex(model, index);
  if (to != index) {
    model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
  }
  SendPinnedRows();
}

void ArclaPageHandler::SetTabMuted(const std::string& tab_id, bool muted) {
  const int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  TabStripModel* model = browser_->GetTabStripModel();
  SetTabAudioMuted(model->GetWebContentsAt(index), muted,
                   TabMutedReason::kAudioIndicator, std::string());
  // The tab list hears of sound starting and stopping, not of muting: tell it
  // the tab changed, so the row's speaker follows.
  model->NotifyTabChanged(model->GetTabAtIndex(index), TabChangeType::kAll);
  if (mini_player_) {
    mini_player_->MutedChanged();
  }
}

void ArclaPageHandler::ShowAppMenu(int32_t x,
                                   int32_t y,
                                   int32_t width,
                                   int32_t height) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (!view || !view->arcla_sidebar_region() || !view->toolbar()) {
    return;
  }
  if (app_menu_ && app_menu_->IsShowing()) {
    app_menu_->CloseMenu();
    return;
  }
  gfx::Rect anchor(x, y, width, height);
  views::View::ConvertRectToScreen(view->arcla_sidebar_region(), &anchor);
  // The old menu goes before its model (it points at it).
  app_menu_.reset();
  app_menu_model_ = std::make_unique<AppMenuModel>(view->toolbar(), browser_);
  app_menu_model_->Init();
  app_menu_ = std::make_unique<AppMenu>(browser_, app_menu_model_.get(),
                                        /*run_types=*/0, base::DoNothing());
  app_menu_->RunMenu(view->GetWidget(), anchor,
                     ui::mojom::MenuSourceType::kMouse);
}

void ArclaPageHandler::ShowExtensionsMenu(int32_t x,
                                          int32_t y,
                                          int32_t width,
                                          int32_t height) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (!view || !view->arcla_sidebar_region() || !view->toolbar()) {
    return;
  }
  ExtensionsToolbarButton* button = view->toolbar()->GetExtensionsButton();
  ToolbarActionsModel* actions =
      ToolbarActionsModel::Get(browser_->GetProfile());
  if (!button || !actions || actions->action_ids().empty()) {
    // Nothing to list (Chromium's menu cannot open empty): the Extensions
    // page, where they are added.
    NavigateParams params(browser_, GURL(chrome::kChromeUIExtensionsURL),
                          ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
    params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
    Navigate(&params);
    return;
  }
  if (ExtensionsToolbarDesktop* container =
          view->toolbar()->arcla_extensions_container()) {
    container->ArclaSetPopupAnchor(
        view->arcla_sidebar_region()->ArclaPopupAnchorAt(
            gfx::Rect(x, y, width, height)));
  }
  button->ArclaToggleExtensionsMenuAt(view->arcla_sidebar_region()->ArclaAnchorAt(
      gfx::Rect(x, y, width, height)));
}

void ArclaPageHandler::SetFavorite(const std::string& tab_id, bool favorite) {
  TabStripModel* model = browser_->GetTabStripModel();
  int index = IndexOf(tab_id);
  if (index < 0 || model->IsTabPinned(index) == favorite) {
    return;
  }
  index = model->SetTabPinned(index, favorite);
  if (!favorite && index >= 0) {
    // An ordinary tab again: the first row under the divider.
    MarkPinnedRow(index, false);
    const int to = FirstLooseIndex(model, index);
    if (to != index) {
      model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
    }
  }
  SendPinnedRows();
}

namespace {

// The menus' commands: the tab menu's, as the Firefox build's (arcla-ctx-*)
// and the few of the browser's own a tab's menu needs, and the folder menu's.
enum MenuCommand {
  kFavorite = 1,
  kPin,
  kMoveToNewFolder,
  kRemoveFromFolder,
  kReload,
  kClose,
  kRenameFolder,
  kUngroupFolder,
  kDeleteFolder,
  kAddSplit,
  kSeparateSplit,
  kNewFolderInside,
  kMoveOutOfFolder,
  kBackHome,
  kMakeGithubPulls,
  kMakeGithubIssues,
  kSplitStacked,
  kSplitSideBySide,
  // The sidebar's own menu.
  kSidebarNewTab = 2000,
  kSidebarNewFolder,
  kSidebarNewSpace,
  kSidebarArchive,
  kSidebarLinks,
  kSidebarBoost,
  kSidebarArc,
  kSidebarChrome,
  kSidebarExport,
  kSidebarImport,
  kSidebarShortcuts,
  kSidebarAdblock,
  kLinksInPeek,
  kLinksInTab,
  // Links from other apps.
  kSidebarAppLinks,
  kLinksDefaultLittle,
  kLinksDefaultSpace,
  kLinksNone,
  kLinksAdd,
  kLinkSendMenu,
  kSidebarGithub,
  kSidebarGithubPulls,
  kSidebarGithubIssues,
  kSidebarProfiles,
  // "Send <site> to": Little Arcla (+0), then each space (+1...).
  kLinkSend = 2800,
  // One per rule (+ its place in the list).
  kLinkRuleMenu = 2900,
  // A rule's lines: 100 ids for each rule; Little Arcla (+0), each space
  // (+1...), Remove (+99).
  kLinkRule = 3000,
  kLinkRuleEnd = 3000 + 100 * 60,
  // "Move to Space": one command per space listed, from here on.
  kMoveToSpace = 1000,
};

std::string IdOf(tabs::TabInterface* tab) {
  return base::NumberToString(tab->GetHandle().raw_value());
}

// Where a new folder goes: the top of the pinned section, as the Firefox
// build's newFolder: before the first pinned row that is not in a folder, or
// after the folders when there is none.
int FolderIndex(TabStripModel* model, int skip = -1) {
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    if (i != skip &&
        arcla::TabData::IsPinnedRow(model->GetWebContentsAt(i)) &&
        !model->GetTabGroupForTab(i).has_value()) {
      return i;
    }
  }
  return FirstLooseIndex(model, skip);
}

// The folder's tabs (holder included), as indices.
std::vector<int> FolderTabs(TabStripModel* model,
                            const tab_groups::TabGroupId& group) {
  const gfx::Range range =
      model->group_model()->GetTabGroup(group)->ListTabs();
  std::vector<int> indices;
  for (uint32_t i = range.start(); i < range.end(); ++i) {
    indices.push_back(static_cast<int>(i));
  }
  return indices;
}

}  // namespace

void ArclaPageHandler::ShowTabMenu(const std::string& tab_id,
                                   int32_t x,
                                   int32_t y) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  menu_tab_ = model->GetTabAtIndex(index)->GetHandle();
  const bool favorite = model->IsTabPinned(index);
  const bool in_folder = model->GetTabGroupForTab(index).has_value();
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  // Split view: not for a favorite; "Add Split View" on another tab puts the
  // tab on screen with it, in its place.
  const bool in_split = model->GetSplitForTab(index).has_value();
  const int active = model->active_index();
  // A GitHub folder's row is GitHub's: it is no half of a split and does
  // not move to another space.
  const auto github_row = [&](int i) {
    return !arcla::TabData::Get(model->GetWebContentsAt(i), arcla::kGithubKey)
                .empty();
  };
  const bool can_add_split =
      !favorite && !in_split && active >= 0 && active != index &&
      !github_row(index) && !github_row(active) &&
      !model->IsTabPinned(active) &&
      !model->GetSplitForTab(active).has_value() &&
      !arcla::TabData::IsHolder(model->GetWebContentsAt(active));
  // With the tab on screen in a split of fewer than four (as in Arc): the
  // tab joins it, as its last pane.
  const std::optional<split_tabs::SplitTabId> active_split =
      active >= 0 ? model->GetSplitForTab(active) : std::nullopt;
  const bool can_join_split =
      !favorite && !in_split && active_split.has_value() &&
      !github_row(index) &&
      !arcla::TabData::IsHolder(model->GetWebContentsAt(index)) &&
      model->GetSplitData(*active_split)->ListTabs().size() <
          split_tabs::kMaxTabsInSplit;
  const size_t split_size =
      in_split
          ? model->GetSplitData(*model->GetSplitForTab(index))->ListTabs().size()
          : 0;
  // On another page than its own: back to it, as Arc's "Back to Pinned URL".
  if (AwayFromHome(model->GetWebContentsAt(index))) {
    menu_model_->AddItem(kBackHome, u"Back to Pinned URL");
    menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  }
  if (!favorite && !in_split) {
    menu_model_->AddItem(kFavorite, u"Add to Favorites");
  } else if (favorite) {
    menu_model_->AddItem(kFavorite, u"Remove from Favorites");
  }
  if (!favorite && !in_folder) {
    menu_model_->AddItem(
        kPin, arcla::TabData::IsPinnedRow(model->GetWebContentsAt(index))
                  ? u"Unpin"
                  : u"Pin");
    menu_model_->AddItem(kMoveToNewFolder, u"Move to New Folder");
  }
  if (in_folder) {
    menu_model_->AddItem(kRemoveFromFolder, u"Remove from Folder");
  }
  // The other spaces; a favorite belongs to no space.
  menu_spaces_.clear();
  space_menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  const std::string from = SpaceOf(model->GetWebContentsAt(index));
  for (const arcla::Space& space : Spaces()) {
    if (space.id != from) {
      space_menu_model_->AddItem(
          kMoveToSpace + static_cast<int>(menu_spaces_.size()),
          base::UTF8ToUTF16(space.icon.empty() ? space.name
                                               : space.icon + " " + space.name));
      menu_spaces_.push_back(space.id);
    }
  }
  if (!favorite && !github_row(index) && !menu_spaces_.empty()) {
    menu_model_->AddSubMenu(kMoveToSpace - 1, u"Move to Space",
                            space_menu_model_.get());
  }
  if (can_add_split || can_join_split) {
    menu_model_->AddItem(kAddSplit, u"Add Split View");
  }
  if (in_split) {
    menu_model_->AddItem(kSeparateSplit, split_size > 2
                                             ? u"Separate Page from Split View"
                                             : u"Separate Split View");
    // Arc's names: horizontal is one above another.
    const bool stacked =
        model->GetSplitData(*model->GetSplitForTab(index))
            ->visual_data()
            ->split_layout() == split_tabs::SplitTabLayout::kStacked;
    menu_model_->AddItem(stacked ? kSplitSideBySide : kSplitStacked,
                         stacked ? u"Convert to Vertical Split View"
                                 : u"Convert to Horizontal Split View");
  }
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kReload, u"Reload");
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kClose, u"Close Tab");
  RunMenu(x, y);
}

void ArclaPageHandler::ShowFolderMenu(const std::string& tab_id,
                                      int32_t x,
                                      int32_t y) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  if (index < 0 || !model->GetTabGroupForTab(index).has_value()) {
    return;
  }
  menu_tab_ = model->GetTabAtIndex(index)->GetHandle();
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  menu_model_->AddItem(kRenameFolder, u"Rename Folder");
  // Folders inside folders, as in Arc.
  menu_model_->AddItem(kNewFolderInside, u"New Folder Inside");
  if (ParentFolder(*model->GetTabGroupForTab(index))) {
    menu_model_->AddItem(kMoveOutOfFolder, u"Move Out of Folder");
  }
  // A folder of your own becomes a GitHub folder: its tabs that are pull
  // requests (or issues) it lists stay, as its rows (as Arc's live folders).
  const tab_groups::TabGroupId group = *model->GetTabGroupForTab(index);
  if (!browser_->GetProfile()->IsOffTheRecord() && !IsGithubFolder(group) &&
      ChildFolders(group).empty()) {
    menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
    menu_model_->AddItem(kMakeGithubPulls, u"Make a GitHub Folder: Pull Requests");
    menu_model_->AddItem(kMakeGithubIssues, u"Make a GitHub Folder: Issues");
  }
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kUngroupFolder, u"Ungroup Tabs");
  menu_model_->AddItem(kDeleteFolder, u"Delete Folder");
  RunMenu(x, y);
}

void ArclaPageHandler::RunMenu(int32_t x, int32_t y) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (!view || !view->arcla_sidebar_region()) {
    return;
  }
  gfx::Point at(x, y);
  views::View::ConvertPointToScreen(view->arcla_sidebar_region(), &at);
  menu_runner_ = std::make_unique<views::MenuRunner>(
      menu_model_.get(), views::MenuRunner::CONTEXT_MENU);
  menu_runner_->RunMenuAt(view->GetWidget(), nullptr, gfx::Rect(at, gfx::Size()),
                          views::MenuAnchorPosition::kTopLeft,
                          ui::mojom::MenuSourceType::kMouse);
}

void ArclaPageHandler::ShowSidebarMenu(int32_t x, int32_t y) {
  menu_tab_ = tabs::TabHandle();
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  menu_model_->AddItem(kSidebarNewTab, u"New Tab");
  menu_model_->AddItem(kSidebarNewFolder, u"New Folder");
  github_new_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  github_new_model_->AddItem(kSidebarGithubPulls, u"Pull requests");
  github_new_model_->AddItem(kSidebarGithubIssues, u"Issues assigned to me");
  menu_model_->AddSubMenu(kSidebarGithub, u"New GitHub folder",
                          github_new_model_.get());
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kSidebarNewSpace, u"New Space");
  if (archive_) {
    menu_model_->AddItem(kSidebarArchive, u"Archived Tabs");
  }
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    // Off for a page that cannot have Boosts.
    menu_model_->AddItem(kSidebarBoost, u"Boost This Site\u2026");
    menu_model_->SetEnabledAt(menu_model_->GetItemCount() - 1,
                              !BoostOrigin().empty());
  }
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  links_menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  links_menu_model_->AddRadioItem(kLinksInPeek, u"Open in Peek", 1);
  links_menu_model_->AddRadioItem(kLinksInTab, u"Open in a new tab", 1);
  menu_model_->AddSubMenu(kSidebarLinks, u"Links in pinned tabs and favorites",
                          links_menu_model_.get());
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    AddLinksMenu();
    menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
    // Greyed until Arc is found, which takes a moment the first time.
    menu_model_->AddItem(kSidebarArc,
                         arc_found_.value_or(true)
                             ? u"Import from Arc\u2026"
                             : u"Import from Arc\u2026 (Arc not found)");
    menu_model_->SetEnabledAt(menu_model_->GetItemCount() - 1,
                              arc_found_.value_or(false));
    FindArcSoon(/*offer=*/false);
    menu_model_->AddItem(kSidebarChrome, u"Import from Chrome\u2026");
    menu_model_->AddItem(kSidebarExport, u"Export Spaces\u2026");
    menu_model_->AddItem(kSidebarImport, u"Import Spaces\u2026");
    // The Profiles list (as Arc's Preferences > Profiles).
    menu_model_->AddItem(kSidebarProfiles, u"Profiles\u2026");
  }
  // The ad blocker that comes with Arcla: ticked while it is on. Removed, the
  // line says so; Arcla does not install it again.
  if (const ArclaAdblock::Presence adblock = adblock_->presence();
      adblock != ArclaAdblock::Presence::kNone) {
    const bool removed = adblock == ArclaAdblock::Presence::kRemoved;
    menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
    menu_model_->AddCheckItem(
        kSidebarAdblock,
        removed ? u"Block Ads and Trackers (uBlock Origin Lite was removed)"
                : u"Block Ads and Trackers");
    menu_model_->SetEnabledAt(menu_model_->GetItemCount() - 1, !removed);
  }
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kSidebarShortcuts, u"Keyboard Shortcuts\u2026");
  RunMenu(x, y);
}

std::string ArclaPageHandler::LinkMenuPlace(int line) const {
  if (line == 0) {
    return arcla::kLinkToLittle;
  }
  return line - 1 < static_cast<int>(link_spaces_.size())
             ? link_spaces_[line - 1]
             : std::string();
}

void ArclaPageHandler::AddLinksMenu() {
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  const std::vector<arcla::Space> spaces = Spaces();
  link_menus_.clear();
  link_spaces_.clear();
  for (const arcla::Space& space : spaces) {
    if (link_spaces_.size() < 90) {
      link_spaces_.push_back(space.id);
    }
  }
  link_rules_ = arcla::LoadLinkRules(prefs);
  std::ranges::sort(link_rules_, {}, &arcla::LinkRule::site);
  if (link_rules_.size() > 60) {
    link_rules_.resize(60);
  }
  auto name_of = [&](const arcla::Space& space) {
    return base::UTF8ToUTF16(space.name.empty() ? "Space" : space.name);
  };
  // Little Arcla, then each space: the places a site can be sent to.
  auto places = [&](ui::SimpleMenuModel* menu, int base, int group) {
    menu->AddRadioItem(base, u"Little Arcla", group);
    for (size_t i = 0; i < link_spaces_.size(); ++i) {
      menu->AddRadioItem(base + 1 + static_cast<int>(i), name_of(spaces[i]),
                         group);
    }
  };
  auto apps = std::make_unique<ui::SimpleMenuModel>(this);
  apps->AddRadioItem(kLinksDefaultLittle, u"Open in Little Arcla", 2);
  apps->AddRadioItem(kLinksDefaultSpace, u"Open in the current space", 2);
  apps->AddSeparator(ui::NORMAL_SEPARATOR);
  if (link_rules_.empty()) {
    apps->AddItem(kLinksNone, u"No sites yet");
    apps->SetEnabledAt(apps->GetItemCount() - 1, false);
  }
  for (size_t i = 0; i < link_rules_.size(); ++i) {
    const arcla::LinkRule& rule = link_rules_[i];
    const int at = static_cast<int>(i);
    std::u16string place = u"(deleted space)";
    if (rule.to == arcla::kLinkToLittle) {
      place = u"Little Arcla";
    } else if (auto it = std::ranges::find(spaces, rule.to, &arcla::Space::id);
               it != spaces.end()) {
      place = name_of(*it);
    }
    auto lines = std::make_unique<ui::SimpleMenuModel>(this);
    places(lines.get(), kLinkRule + 100 * at, 10 + at);
    lines->AddSeparator(ui::NORMAL_SEPARATOR);
    lines->AddItem(kLinkRule + 100 * at + 99, u"Remove");
    apps->AddSubMenu(kLinkRuleMenu + at,
                     base::UTF8ToUTF16(rule.site) + u" \u2192 " + place,
                     lines.get());
    link_menus_.push_back(std::move(lines));
  }
  apps->AddSeparator(ui::NORMAL_SEPARATOR);
  // The site of the page on screen.
  link_here_.clear();
  if (web_contents()) {
    const GURL url = web_contents()->GetLastCommittedURL();
    if (url.SchemeIsHTTPOrHTTPS()) {
      link_here_ = arcla::SiteOf(url.host());
    }
  }
  if (!link_here_.empty()) {
    auto lines = std::make_unique<ui::SimpleMenuModel>(this);
    places(lines.get(), kLinkSend, 3);
    apps->AddSubMenu(kLinkSendMenu,
                     u"Send " + base::UTF8ToUTF16(link_here_) + u" to",
                     lines.get());
    link_menus_.push_back(std::move(lines));
  }
  apps->AddItem(kLinksAdd, u"Add a Site\u2026");
  menu_model_->AddSubMenu(kSidebarAppLinks, u"Links from other apps",
                          apps.get());
  link_menus_.push_back(std::move(apps));
}

void ArclaPageHandler::AddLinkSite(const std::string& site,
                                   AddLinkSiteCallback callback) {
  std::move(callback).Run(arcla::SetLinkRule(
      browser_->GetProfile()->GetPrefs(), site, Active()));
}

std::string ArclaPageHandler::BoostOrigin() {
  content::WebContents* contents = web_contents();
  return contents ? arcla::BoostOriginOf(contents->GetLastCommittedURL())
                  : std::string();
}

void ArclaPageHandler::SendBoost() {
  auto boost = arcla::mojom::Boost::New();
  boost->origin = BoostOrigin();
  // Not in a private window: a Boost would keep the site's name in the
  // profile. Those made in a normal window are applied (and shown as on).
  boost->can_open =
      !boost->origin.empty() && !browser_->GetProfile()->IsOffTheRecord();
  boost->on = true;
  if (const std::optional<arcla::BoostSite> site = arcla::GetBoost(
          browser_->GetProfile()->GetPrefs(), boost->origin)) {
    boost->exists = true;
    boost->on = site->on;
    boost->active = site->on && !site->IsEmpty();
    boost->zaps = site->zaps;
    boost->css = site->css;
    boost->font = site->font;
    boost->tint = site->tint;
  }
  page_->BoostChanged(std::move(boost));
}

void ArclaPageHandler::SaveBoost(const std::string& origin,
                                 bool on,
                                 const std::vector<std::string>& zaps,
                                 const std::string& css,
                                 const std::string& font,
                                 const std::string& tint,
                                 const std::string& sheet,
                                 SaveBoostCallback callback) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord()) {
    std::move(callback).Run(false);
    return;
  }
  arcla::BoostSite site;
  site.on = on;
  site.zaps = zaps;
  site.css = css;
  site.font = font;
  site.tint = tint;
  site.sheet = sheet;
  const bool ok = arcla::SetBoost(profile->GetPrefs(), origin, std::move(site));
  if (ok) {
    arcla_boosts::Refresh(profile);
  }
  std::move(callback).Run(ok);
}

void ArclaPageHandler::RemoveBoost(const std::string& origin) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord()) {
    return;
  }
  arcla::RemoveBoost(profile->GetPrefs(), origin);
  arcla_boosts::Refresh(profile);
}

void ArclaPageHandler::StartZap(StartZapCallback callback) {
  content::WebContents* contents = web_contents();
  const std::string origin = BoostOrigin();
  if (!contents || origin.empty() || browser_->GetProfile()->IsOffTheRecord() ||
      !contents->GetPrimaryMainFrame()->IsRenderFrameLive()) {
    std::move(callback).Run(false);
    return;
  }
  zap_.reset();
  zap_origin_ = origin;
  zap_ = std::make_unique<ArclaZap>(
      contents,
      base::BindRepeating(&ArclaPageHandler::OnZapped, base::Unretained(this)),
      base::BindOnce(&ArclaPageHandler::OnZapEnded, base::Unretained(this)));
  // So that the page's Esc reaches Zap.
  contents->Focus();
  std::move(callback).Run(true);
}

void ArclaPageHandler::EndZap() {
  zap_.reset();
}

void ArclaPageHandler::OnZapped(const std::string& selector) {
  // Only for the site Zap was started on.
  if (zap_ && zap_->contents() == web_contents() &&
      BoostOrigin() == zap_origin_ && selector.size() <= arcla::kBoostMaxSelector) {
    page_->Zapped(zap_origin_, selector);
  }
}

void ArclaPageHandler::OnZapEnded(bool by_person) {
  if (!zap_) {
    return;
  }
  zap_.reset();
  page_->ZapEnded(by_person);
}

// ---------- Export Spaces and Import Spaces ----------

namespace {

// A folder's colour in the file, and back.
struct FolderColor {
  const char* name;
  tab_groups::TabGroupColorId id;
};
constexpr FolderColor kFolderColors[] = {
    {"grey", tab_groups::TabGroupColorId::kGrey},
    {"blue", tab_groups::TabGroupColorId::kBlue},
    {"red", tab_groups::TabGroupColorId::kRed},
    {"yellow", tab_groups::TabGroupColorId::kYellow},
    {"green", tab_groups::TabGroupColorId::kGreen},
    {"pink", tab_groups::TabGroupColorId::kPink},
    {"purple", tab_groups::TabGroupColorId::kPurple},
    {"cyan", tab_groups::TabGroupColorId::kCyan},
    {"orange", tab_groups::TabGroupColorId::kOrange},
};

std::string FolderColorName(tab_groups::TabGroupColorId id) {
  for (const FolderColor& color : kFolderColors) {
    if (color.id == id) {
      return color.name;
    }
  }
  return "grey";
}

tab_groups::TabGroupColorId FolderColorOf(std::string_view name) {
  for (const FolderColor& color : kFolderColors) {
    if (name == color.name) {
      return color.id;
    }
  }
  return tab_groups::TabGroupColorId::kGrey;
}

// The file's text, read off the window's thread.
base::expected<arcla::SpacesFile, std::string> ReadSpacesFrom(
    const base::FilePath& path) {
  const std::optional<int64_t> size = base::GetFileSize(path);
  if (!size) {
    return base::unexpected("It could not be read.");
  }
  if (*size > static_cast<int64_t>(arcla::kSpacesFileMaxBytes)) {
    return base::unexpected(
        "This file is too large to be an Arcla Spaces file.");
  }
  std::string text;
  if (!base::ReadFileToStringWithMaxSize(path, &text,
                                         arcla::kSpacesFileMaxBytes)) {
    return base::unexpected("It could not be read.");
  }
  return arcla::ReadSpacesFile(text);
}

bool WriteSpacesTo(const base::FilePath& path, const std::string& text) {
  return base::WriteFile(path, text);
}

ArclaSheet::Button CloseButton() {
  return {.id = "close", .label = "Close", .primary = true};
}

}  // namespace

ArclaSheet* ArclaPageHandler::Sheet() {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  return view ? view->arcla_sheet() : nullptr;
}

void ArclaPageHandler::ShowShortcuts() {
  if (ArclaSheet* sheet = Sheet()) {
    sheet->ShowShortcuts();
  }
}

void ArclaPageHandler::ExportSpaces(const std::string& path) {
  if (browser_->GetProfile()->IsOffTheRecord() || file_dialog_ ||
      (import_ && import_->running)) {
    return;
  }
  if (!path.empty() && base::CommandLine::ForCurrentProcess()->HasSwitch(
                           arcla::kTestFilesSwitch)) {
    WriteSpaces(base::FilePath::FromUTF8Unsafe(path));
    return;
  }
  PickSpacesFile(/*save=*/true);
}

void ArclaPageHandler::ImportSpaces(const std::string& path) {
  // One import at a time.
  if (browser_->GetProfile()->IsOffTheRecord() || file_dialog_ ||
      (import_ && import_->running)) {
    return;
  }
  if (!path.empty() && base::CommandLine::ForCurrentProcess()->HasSwitch(
                           arcla::kTestFilesSwitch)) {
    ReadSpaces(base::FilePath::FromUTF8Unsafe(path));
    return;
  }
  PickSpacesFile(/*save=*/false);
}

void ArclaPageHandler::PickSpacesFile(bool save) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (!view) {
    return;
  }
  // In Documents, as "Arcla Spaces 2026-12-05.json".
  base::FilePath start;
  base::PathService::Get(chrome::DIR_USER_DOCUMENTS, &start);
  if (save) {
    start = start.AppendASCII(arcla::SpacesFileName(base::Time::Now()));
  }
  ui::SelectFileDialog::FileTypeInfo types;
  types.extensions = {{FILE_PATH_LITERAL("json")}};
  types.extension_description_overrides = {u"Arcla Spaces"};
  types.include_all_files = true;
  file_dialog_saves_ = save;
  file_dialog_ = ui::SelectFileDialog::Create(this, /*policy=*/nullptr);
  file_dialog_->SelectFile(
      save ? ui::SelectFileDialog::SELECT_SAVEAS_FILE
           : ui::SelectFileDialog::SELECT_OPEN_FILE,
      save ? u"Export Spaces" : u"Import Spaces", start, &types, 1,
      FILE_PATH_LITERAL("json"), view->GetNativeWindow());
}

void ArclaPageHandler::FileSelected(const ui::SelectedFileInfo& file,
                                    int index) {
  const bool save = file_dialog_saves_;
  file_dialog_.reset();
  if (save) {
    WriteSpaces(file.path());
  } else {
    ReadSpaces(file.path());
  }
}

void ArclaPageHandler::FileSelectionCanceled() {
  file_dialog_.reset();
}

arcla::SpacesFile ArclaPageHandler::GatherSpacesFile() {
  arcla::SpacesFile file;
  std::map<std::string, size_t> place;
  // The first space of the file with each set of logins.
  std::map<std::string, int> logins_place;
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(browser_->GetProfile()->GetPrefs());
  for (const arcla::Space& space : Spaces()) {
    place[space.id] = file.spaces.size();
    arcla::FileSpace out;
    out.name = space.name;
    out.icon = space.icon;
    out.color = space.color;
    out.mode = space.mode;
    out.archive_after = space.archive_after;
    out.ai = space.ai;
    // Its Profile, by name.
    const arcla::SpaceProfile* profile = arcla::ProfileOf(profiles, space.logins);
    out.profile = profile ? profile->name : arcla::kDefaultProfileName;
    // Its logins (as the Firefox build reads them): the browser's, an
    // earlier space's, or its own.
    if (!space.logins.empty()) {
      const auto first = logins_place.find(space.logins);
      if (first == logins_place.end()) {
        out.own_logins = true;
        logins_place[space.logins] = static_cast<int>(file.spaces.size());
      } else {
        out.share_with = first->second;
      }
    } else if (!logins_place.contains(space.logins)) {
      logins_place[space.logins] = static_cast<int>(file.spaces.size());
    }
    file.spaces.push_back(std::move(out));
  }
  TabStripModel* model = browser_->GetTabStripModel();
  // Only web pages. (A tab not loaded since a restart has the address its
  // session keeps.)
  auto tab_at = [&](int i) -> std::optional<arcla::FileItem> {
    content::WebContents* contents = model->GetWebContentsAt(i);
    // A pinned tab or a favorite is its own page (Arc's pinned URL), not the
    // one it was browsed to.
    const GURL home(arcla::TabData::Get(contents, arcla::kHomeKey));
    const bool at_home = home.is_valid() && IsSaved(model, i);
    const GURL url = at_home ? home : contents->GetVisibleURL();
    if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS() ||
        arcla::TabData::IsHolder(contents)) {
      return std::nullopt;
    }
    arcla::FileItem tab;
    tab.type = arcla::FileItem::Type::kTab;
    tab.url = url.spec();
    const std::string home_title =
        at_home ? arcla::TabData::Get(contents, arcla::kHomeTitleKey) : "";
    tab.title = !home_title.empty() ? home_title
                                    : base::UTF16ToUTF8(contents->GetTitle());
    return tab;
  };
  // The row that starts at `i` (a tab, or the two to four tabs of a split),
  // and `i` moved past it. A split's tabs that cannot be written are left
  // out; with one left it is a tab.
  auto row_at = [&](int& i) -> std::optional<arcla::FileItem> {
    const std::optional<split_tabs::SplitTabId> split = model->GetSplitForTab(i);
    if (split && i + 1 < model->count() &&
        model->GetSplitForTab(i + 1) == split) {
      arcla::FileItem row;
      row.type = arcla::FileItem::Type::kSplit;
      while (i < model->count() && model->GetSplitForTab(i) == split) {
        if (std::optional<arcla::FileItem> tab = tab_at(i)) {
          row.items.push_back(std::move(*tab));
        }
        ++i;
      }
      if (row.items.size() >= 2) {
        return row;
      }
      if (row.items.size() == 1) {
        return std::move(row.items[0]);
      }
      return std::nullopt;
    }
    return tab_at(i++);
  };
  auto rows_of = [&](const std::string& space) -> std::vector<arcla::FileItem>* {
    const auto it = place.find(space);
    return it == place.end() ? nullptr : &file.spaces[it->second].pinned;
  };
  const int first = model->IndexOfFirstNonPinnedTab();
  for (int i = 0; i < first; ++i) {
    if (std::optional<arcla::FileItem> tab = tab_at(i)) {
      const auto with =
          logins_place.find(arcla::LoginsOf(model->GetWebContentsAt(i)));
      file.favorites.push_back(
          {.url = std::move(tab->url),
           .title = std::move(tab->title),
           .space = with == logins_place.end() ? -1 : with->second});
    }
  }
  // A folder as it is written: its rows, then the folders in it.
  std::function<arcla::FileItem(const tab_groups::TabGroupId&, int)>
      folder_item = [&](const tab_groups::TabGroupId& group, int depth) {
        const tab_groups::TabGroupVisualData* visual =
            model->group_model()->GetTabGroup(group)->visual_data();
        arcla::FileItem folder;
        folder.type = arcla::FileItem::Type::kFolder;
        folder.name = base::UTF16ToUTF8(visual->title());
        folder.color = FolderColorName(visual->color());
        folder.collapsed = visual->is_collapsed();
        const gfx::Range range =
            model->group_model()->GetTabGroup(group)->ListTabs();
        for (int j = static_cast<int>(range.start());
             j < static_cast<int>(range.end());) {
          if (arcla::TabData::IsHolder(model->GetWebContentsAt(j))) {
            ++j;
            continue;
          }
          if (std::optional<arcla::FileItem> row = row_at(j)) {
            folder.items.push_back(std::move(*row));
          }
        }
        if (depth < 16) {
          for (const tab_groups::TabGroupId& child : ChildFolders(group)) {
            if (!IsGithubFolder(child) && !IsInFolder(group, child)) {
              folder.items.push_back(folder_item(child, depth + 1));
            }
          }
        }
        return folder;
      };
  // The rows above the line, in the window's order: pinned rows and folders.
  for (int i = first; i < model->count();) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    const std::optional<tab_groups::TabGroupId> group =
        model->GetTabGroupForTab(i);
    if (group) {
      const std::vector<int> indices = FolderTabs(model, *group);
      const int end = indices.empty() ? i + 1 : indices.back() + 1;
      const std::optional<tab_groups::TabGroupId> parent =
          ParentFolder(*group);
      // A GitHub folder holds what GitHub puts in it: it is not written. A
      // folder inside another is written in that one.
      if (IsGithubFolder(*group) ||
          (parent && !IsInFolder(*parent, *group))) {
        i = std::max(end, i + 1);
        continue;
      }
      // The folder is in its holder's space.
      const int holder = HolderIndex(*group);
      const std::string space =
          SpaceOf(model->GetWebContentsAt(holder >= 0 ? holder : i));
      if (std::vector<arcla::FileItem>* rows = rows_of(space)) {
        rows->push_back(folder_item(*group, 0));
      }
      i = std::max(end, i + 1);
      continue;
    }
    if (!arcla::TabData::IsPinnedRow(contents)) {
      ++i;
      continue;
    }
    std::vector<arcla::FileItem>* rows = rows_of(SpaceOf(contents));
    std::optional<arcla::FileItem> row = row_at(i);
    if (rows && row) {
      rows->push_back(std::move(*row));
    }
  }
  return file;
}

void ArclaPageHandler::WriteSpaces(const base::FilePath& path) {
  const arcla::SpacesFile file = GatherSpacesFile();
  std::string text = arcla::WriteSpacesFile(
      file,
      "Arcla (Chromium " + arcla::ChromiumVersion() + ")",
      base::Time::Now());
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_BLOCKING},
      base::BindOnce(&WriteSpacesTo, path, std::move(text)),
      base::BindOnce(&ArclaPageHandler::OnSpacesWritten,
                     weak_factory_.GetWeakPtr(), path,
                     arcla::CountFile(file)));
}

void ArclaPageHandler::OnSpacesWritten(const base::FilePath& path,
                                       arcla::FileCounts counts,
                                       bool ok) {
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  ArclaSheet::Content content;
  if (ok) {
    content.title = "Spaces exported";
    content.status_kind = "ok";
    content.status_text = arcla::CountsText(counts);
    content.file = path.BaseName().AsUTF8Unsafe();
    content.paragraphs = {
        "Addresses and names only: no cookies, passwords or history. Import "
        "Spaces\u2026 in Arcla's sidebar menu reads it back, here or on "
        "another computer."};
  } else {
    content.title = "Spaces could not be saved";
    content.paragraphs = {"The file could not be written: " +
                          path.BaseName().AsUTF8Unsafe()};
  }
  content.buttons = {CloseButton()};
  content.cancel = "close";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnSpacesSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ReadSpaces(const base::FilePath& path) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_BLOCKING},
      base::BindOnce(&ReadSpacesFrom, path),
      base::BindOnce(&ArclaPageHandler::OnSpacesRead,
                     weak_factory_.GetWeakPtr(), path));
}

bool ArclaPageHandler::StarterIsEmpty() {
  const std::string starter =
      arcla::StarterSpace(browser_->GetProfile()->GetPrefs());
  const std::vector<arcla::Space> spaces = Spaces();
  if (starter.empty() ||
      !std::ranges::contains(spaces, starter, &arcla::Space::id)) {
    return false;
  }
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (SpaceOf(contents) == starter &&
        (model->GetTabGroupForTab(i).has_value() ||
         arcla::TabData::IsPinnedRow(contents) || !IsBlankNewTab(contents))) {
      return false;
    }
  }
  return true;
}

void ArclaPageHandler::OnSpacesRead(
    const base::FilePath& path,
    base::expected<arcla::SpacesFile, std::string> file) {
  ArclaSheet* sheet = Sheet();
  if (!sheet || (import_ && import_->running)) {
    return;
  }
  const auto chosen = base::BindRepeating(&ArclaPageHandler::OnSpacesSheet,
                                          weak_factory_.GetWeakPtr());
  ArclaSheet::Content content;
  if (!file.has_value()) {
    content.title = "This file cannot be imported";
    content.paragraphs = {file.error(), "Nothing was changed."};
    content.buttons = {CloseButton()};
    content.cancel = "close";
    sheet->Show(std::move(content), chosen);
    return;
  }
  import_ = std::make_unique<SpacesImport>();
  import_->file = std::move(file.value());
  // Names as they will be: one already here gets a number.
  const std::string starter =
      StarterIsEmpty() ? arcla::StarterSpace(browser_->GetProfile()->GetPrefs())
                       : std::string();
  std::set<std::string> taken;
  for (const arcla::Space& space : Spaces()) {
    if (space.id != starter) {
      taken.insert(arcla::LowerName(space.name));
    }
  }
  content.title = "Import Spaces";
  content.file = path.BaseName().AsUTF8Unsafe();
  bool own_logins = false;
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(browser_->GetProfile()->GetPrefs());
  for (arcla::FileSpace& space : import_->file.spaces) {
    space.name = arcla::FreeSpaceName(space.name, taken);
    // (Signed out: a Profile that is new here.)
    own_logins |= space.profile.empty()
                      ? space.own_logins
                      : !arcla::ProfileNamed(profiles, space.profile);
    const arcla::FileCounts counts = arcla::CountRows(space.pinned);
    std::string count = base::NumberToString(counts.tabs) + " pinned";
    if (counts.folders) {
      count += " \u00B7 " + base::NumberToString(counts.folders) +
               (counts.folders == 1 ? " folder" : " folders");
    }
    if (counts.splits) {
      count += " \u00B7 " + base::NumberToString(counts.splits) +
               (counts.splits == 1 ? " split" : " splits");
    }
    content.items.push_back(
        {.swatch = space.color,
         .name = (space.icon.empty() ? "" : space.icon + " ") + space.name,
         .count = std::move(count)});
  }
  if (!import_->file.spaces.empty()) {
    content.section = "Spaces";
  }
  content.items.push_back(
      {.swatch = "",
       .name = "Favourites",
       .count = base::NumberToString(import_->file.favorites.size())});
  content.paragraphs = {"They are added beside your spaces; nothing here is "
                        "replaced or deleted."};
  if (own_logins) {
    content.notes.push_back(
        "Spaces with their own logins (a Profile new here) start signed out: "
        "the file has addresses and names, not cookies or passwords.");
  }
  if (const int skipped = import_->file.skipped) {
    content.notes.push_back(
        base::NumberToString(skipped) + (skipped == 1 ? " thing" : " things") +
        " in this file could not be read and will be left out.");
  }
  content.buttons = {{.id = "cancel", .label = "Cancel"},
                     {.id = "import", .label = "Import", .primary = true}};
  content.cancel = "cancel";
  sheet->Show(std::move(content), chosen);
}

void ArclaPageHandler::OnSpacesSheet(const std::string& button) {
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  if (button == "import" && import_ && !import_->running) {
    import_->running = true;
    ArclaSheet::Content content;
    content.title = "Importing Spaces\u2026";
    content.busy = true;
    sheet->Show(std::move(content),
                base::BindRepeating(&ArclaPageHandler::OnSpacesSheet,
                                    weak_factory_.GetWeakPtr()));
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE, base::BindOnce(&ArclaPageHandler::ImportNextSpace,
                                  weak_factory_.GetWeakPtr()));
    return;
  }
  if (import_ && import_->running) {
    return;
  }
  import_.reset();
  // (The space first: closing the sheet gives the focus to the page on
  // screen.)
  if (button == "show" && !imported_first_.empty()) {
    SwitchSpace(imported_first_);
  }
  sheet->Close();
}

content::WebContents* ArclaPageHandler::AddImportedTab(
    const arcla::FileItem& tab,
    const std::string& space,
    int index,
    bool pinned_row,
    std::optional<tab_groups::TabGroupId> group,
    bool favorite,
    const std::string* logins_of_favorite) {
  // Only what the file's reader let through: an http or https address. It
  // is one entry of history, loaded when the tab is first shown.
  const GURL url(tab.url);
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return nullptr;
  }
  std::vector<sessions::SerializedNavigationEntry> navs(1);
  navs[0].set_index(0);
  navs[0].set_virtual_url(url);
  navs[0].set_title(base::UTF8ToUTF16(tab.title));
  navs[0].set_transition_type(ui::PAGE_TRANSITION_AUTO_BOOKMARK);
  navs[0].set_timestamp(base::Time::Now());
  std::map<std::string, std::string> extra = {
      {arcla::kSpaceKey, space.empty() ? Active() : space}};
  if (favorite) {
    // A favorite has the logins it is given, or those of the space the file
    // names for it; with none named, the browser's own.
    const std::string logins =
        logins_of_favorite ? *logins_of_favorite
        : space.empty()    ? std::string()
                           : LoginsOfSpace(space);
    extra[arcla::kLoginsKey] = logins.empty() ? arcla::kOwnLoginsValue : logins;
  }
  if (pinned_row) {
    extra[arcla::kPinnedKey] = "1";
  }
  content::WebContents* contents = chrome::AddRestoredTab(
      browser_, navs, index, /*selected_navigation=*/0,
      /*extension_app_id=*/std::string(), group, /*select=*/false,
      /*pin=*/favorite, base::TimeTicks::Now(), base::Time::Now(),
      /*storage_namespace=*/nullptr, sessions::SerializedUserAgentOverride(),
      extra, /*from_session_restore=*/false,
      /*is_active_browser=*/std::nullopt);
  TabStripModel* model = browser_->GetTabStripModel();
  const int at = contents ? model->GetIndexOfWebContents(contents) : -1;
  if (at < 0) {
    return nullptr;
  }
  // Its marks, kept with the session.
  MarkValue(at, arcla::kSpaceKey, space);
  MarkPinnedRow(at, pinned_row);
  return contents;
}

void ArclaPageHandler::AddImportedRow(
    const arcla::FileItem& row,
    const std::string& space,
    std::optional<tab_groups::TabGroupId> group,
    arcla::FileCounts& made,
    bool loose) {
  TabStripModel* model = browser_->GetTabStripModel();
  // The end of the folder, or of the rows above the line; a loose row
  // (below the line) at the end of everything.
  auto end = [&] {
    if (loose) {
      return model->count();
    }
    if (group) {
      const std::vector<int> inside = FolderTabs(model, *group);
      return inside.empty() ? FirstLooseIndex(model) : inside.back() + 1;
    }
    return FirstLooseIndex(model);
  };
  const bool pinned_row = !group.has_value() && !loose;
  if (row.type == arcla::FileItem::Type::kTab) {
    if (AddImportedTab(row, space, end(), pinned_row, group, false)) {
      ++made.tabs;
    }
    return;
  }
  if (row.type != arcla::FileItem::Type::kSplit || row.items.size() < 2 ||
      row.items.size() > arcla::kMaxSplitTabs) {
    return;
  }
  // Two to four tabs, side by side; one that could not be made leaves the
  // others rows.
  std::vector<content::WebContents*> made_tabs;
  for (const arcla::FileItem& item : row.items) {
    if (content::WebContents* contents =
            AddImportedTab(item, space, end(), pinned_row, group, false)) {
      made_tabs.push_back(contents);
    }
  }
  made.tabs += static_cast<int>(made_tabs.size());
  if (made_tabs.size() != row.items.size()) {
    return;
  }
  std::vector<int> indices;
  for (content::WebContents* contents : made_tabs) {
    indices.push_back(model->GetIndexOfWebContents(contents));
  }
  for (size_t i = 0; i < indices.size(); ++i) {
    if (indices[i] < 0 || (i > 0 && indices[i] != indices[i - 1] + 1)) {
      return;
    }
  }
  model->AddToNewSplit(
      indices,
      split_tabs::SplitTabVisualData(split_tabs::SplitTabLayout::kSideBySide),
      split_tabs::SplitTabCreatedSource::kTabContextMenu);
  ++made.splits;
}

std::optional<tab_groups::TabGroupId> ArclaPageHandler::AddImportedFolder(
    const arcla::FileItem& folder,
    const std::string& space,
    arcla::FileCounts& made,
    std::optional<tab_groups::TabGroupId> parent,
    int depth) {
  TabStripModel* model = browser_->GetTabStripModel();
  if (parent && (!model->group_model() ||
                 !model->group_model()->ContainsTabGroup(*parent))) {
    parent.reset();
  }
  // After the rows above the line, or last in the folder it is in; its
  // holder first.
  const int holder =
      MakeHolder(parent ? FolderEnd(*parent) : FirstLooseIndex(model));
  if (holder < 0) {
    return std::nullopt;
  }
  MarkValue(holder, arcla::kSpaceKey, space);
  if (parent) {
    MarkValue(holder, arcla::kParentKey, FolderKey(*parent));
  }
  const tab_groups::TabGroupId group = model->AddToNewGroup({holder});
  const std::u16string name = base::UTF8ToUTF16(folder.name);
  const tab_groups::TabGroupColorId color = FolderColorOf(folder.color);
  model->ChangeTabGroupVisuals(
      group, tab_groups::TabGroupVisualData(name, color,
                                            /*is_collapsed=*/false));
  // Its rows, then the folders in it (as the sidebar shows them).
  for (const arcla::FileItem& row : folder.items) {
    if (row.type != arcla::FileItem::Type::kFolder) {
      AddImportedRow(row, space, group, made);
    }
  }
  for (const arcla::FileItem& row : folder.items) {
    if (row.type == arcla::FileItem::Type::kFolder && depth < 16) {
      AddImportedFolder(row, space, made, group, depth + 1);
    }
  }
  if (folder.collapsed) {
    model->ChangeTabGroupVisuals(
        group, tab_groups::TabGroupVisualData(name, color,
                                              /*is_collapsed=*/true));
  }
  ++made.folders;
  return group;
}

void ArclaPageHandler::ImportNextSpace() {
  if (!import_ || !import_->running) {
    return;
  }
  if (import_->next >= import_->file.spaces.size()) {
    FinishImport();
    return;
  }
  const arcla::FileSpace& from = import_->file.spaces[import_->next++];
  // A new space, after the ones there.
  std::vector<arcla::Space> spaces = Spaces();
  arcla::Space space{.id = arcla::NewSpaceId(),
                     .name = from.name,
                     .icon = from.icon,
                     .color = from.color,
                     .mode = from.mode,
                     .archive_after = from.archive_after,
                     .ai = from.ai};
  // Its Profile, by name (made when there is none of that name; Default
  // is the browser's own). A file without Profiles (the Firefox build's, or
  // an older Arcla's) says whose logins: an earlier space's of the file, new
  // ones of its own (signed out: a new Profile named after it), or the
  // browser's.
  if (!from.profile.empty()) {
    space.logins = ProfileForImport(from.profile);
  } else if (from.share_with >= 0 &&
             from.share_with < static_cast<int>(import_->made_spaces.size())) {
    space.logins =
        LoginsOfSpace(import_->made_spaces[from.share_with]);
  } else if (from.own_logins && !browser_->GetProfile()->IsOffTheRecord()) {
    space.logins = ProfileForImport(arcla::FreeProfileName(
        arcla::LoadProfiles(browser_->GetProfile()->GetPrefs()), from.name));
  }
  const std::string id = space.id;
  import_->made_spaces.push_back(id);
  spaces.push_back(std::move(space));
  arcla::SaveSpaces(browser_->GetProfile()->GetPrefs(), spaces);
  ++import_->made.spaces;
  if (import_->next == 1) {
    imported_first_ = id;
  }
  for (const arcla::FileItem& row : from.pinned) {
    if (row.type == arcla::FileItem::Type::kFolder) {
      AddImportedFolder(row, id, import_->made);
    } else {
      AddImportedRow(row, id, std::nullopt, import_->made);
    }
  }
  SendPinnedRows();
  base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE, base::BindOnce(&ArclaPageHandler::ImportNextSpace,
                                weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::FinishImport() {
  TabStripModel* model = browser_->GetTabStripModel();
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  if (import_->file.spaces.empty()) {
    imported_first_.clear();
  }
  // Favourites: one whose address is a favourite already is not added again.
  std::set<std::string> have;
  for (int i = 0; i < model->IndexOfFirstNonPinnedTab(); ++i) {
    have.insert(model->GetWebContentsAt(i)->GetVisibleURL().spec());
  }
  for (const arcla::FileFavorite& favorite : import_->file.favorites) {
    if (!have.insert(GURL(favorite.url).spec()).second) {
      continue;
    }
    arcla::FileItem tab;
    tab.url = favorite.url;
    tab.title = favorite.title;
    // With the logins of the space the file names for it (a favorite is in
    // every space with its logins); none named: the browser's own.
    const std::string of =
        favorite.space >= 0 &&
                favorite.space < static_cast<int>(import_->made_spaces.size())
            ? import_->made_spaces[favorite.space]
            : std::string();
    if (AddImportedTab(tab, of, model->IndexOfFirstNonPinnedTab(),
                       /*pinned_row=*/false, std::nullopt,
                       /*favorite=*/true)) {
      ++import_->made.favorites;
    }
  }
  if (import_->made.spaces) {
    DropEmptyStarter(imported_first_);
  }
  arcla::ForgetStarterSpace(prefs);
  SendPinnedRows();
  FinishSpacesImport();
}

void ArclaPageHandler::DropEmptyStarter(const std::string& go_to) {
  TabStripModel* model = browser_->GetTabStripModel();
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  // A new Arcla's own empty starting space is not wanted beside the ones
  // brought in: its blank tab goes with it.
  if (StarterIsEmpty()) {
    const std::string starter = arcla::StarterSpace(prefs);
    SwitchSpace(go_to);
    std::vector<tabs::TabHandle> blank;
    for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
      if (SpaceOf(model->GetWebContentsAt(i)) == starter) {
        blank.push_back(model->GetTabAtIndex(i)->GetHandle());
      }
    }
    for (const tabs::TabHandle& handle : blank) {
      tabs::TabInterface* tab = handle.Get();
      const int at = tab ? model->GetIndexOfTab(tab) : -1;
      if (at >= 0 && at != model->active_index()) {
        model->CloseWebContentsAt(at, TabCloseTypes::CLOSE_NONE);
      }
    }
    DeleteSpace(starter);
  }
}

void ArclaPageHandler::FinishSpacesImport() {
  const arcla::FileCounts made = import_->made;
  const int skipped = import_->file.skipped;
  import_.reset();
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  ArclaSheet::Content content;
  content.title = "Spaces imported";
  content.status_kind = "ok";
  content.status_text = arcla::CountsText(made);
  if (skipped) {
    content.notes.push_back(
        base::NumberToString(skipped) + (skipped == 1 ? " thing" : " things") +
        " in the file could not be read and " +
        (skipped == 1 ? "was" : "were") + " left out.");
  }
  if (imported_first_.empty()) {
    content.buttons = {CloseButton()};
  } else {
    content.buttons = {
        {.id = "show", .label = "Show my spaces", .primary = true}};
  }
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnSpacesSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnLink(const GURL& url,
                              content::WebContents* from,
                              const std::string& wanted) {
  // The space on screen when none is named, or the one named is gone.
  std::string space = wanted;
  const std::vector<arcla::Space> spaces = Spaces();
  if (!std::ranges::contains(spaces, space, &arcla::Space::id)) {
    space = Active();
  }
  TabStripModel* model = browser_->GetTabStripModel();
  // An ordinary tab there: the first row under New Tab. It is marked before
  // it is on screen, so the window goes to its space with it.
  const int index = TopIndex(space, -1);
  content::WebContents* contents = nullptr;
  if (from) {
    // The page of a Little Arcla, as it is (not loaded again). Its window
    // closes with its only tab gone.
    tabs::TabInterface* tab = tabs::TabInterface::MaybeGetFromContents(from);
    BrowserWindowInterface* other =
        tab ? tab->GetBrowserWindowInterface() : nullptr;
    if (!other || other == browser_) {
      return;
    }
    TabStripModel* theirs = other->GetTabStripModel();
    const int at = theirs->GetIndexOfWebContents(from);
    if (at == TabStripModel::kNoTab) {
      return;
    }
    std::unique_ptr<content::WebContents> page =
        theirs->DetachWebContentsAtForInsertion(at);
    contents = page.get();
    arcla::TabData::Set(contents, arcla::kSpaceKey, space);
    model->InsertWebContentsAt(index, std::move(page), AddTabTypes::ADD_NONE);
  } else {
    NavigateParams params(browser_, url, ui::PAGE_TRANSITION_LINK);
    params.arcla_logins = LoginsOfSpace(space);
    params.disposition = ui::mojom::WindowOpenDisposition::kNewBackgroundTab;
    params.tabstrip_index = index;
    params.tabstrip_add_types =
        AddTabTypes::ADD_NONE | AddTabTypes::ADD_FORCE_INDEX;
    Navigate(&params);
    contents = params.navigated_or_inserted_contents;
  }
  const int now = contents ? model->GetIndexOfWebContents(contents)
                           : TabStripModel::kNoTab;
  if (now == TabStripModel::kNoTab) {
    return;
  }
  MarkValue(now, arcla::kSpaceKey, space);
  model->ActivateTabAt(now);
  SendPinnedRows();
  browser_->GetWindow()->Activate();
}

bool ArclaPageHandler::IsCommandIdChecked(int command_id) const {
  if (IsGithubCommand(command_id)) {
    return GithubChecked(command_id);
  }
  PrefService* link_prefs = browser_->GetProfile()->GetPrefs();
  if (command_id == kLinksDefaultLittle || command_id == kLinksDefaultSpace) {
    const bool space =
        link_prefs->GetString(arcla::kLinkDefaultPref) == "space";
    return (command_id == kLinksDefaultSpace) == space;
  }
  if (command_id >= kLinkSend && command_id < kLinkSend + 100) {
    for (const arcla::LinkRule& rule : arcla::LoadLinkRules(link_prefs)) {
      if (rule.site == link_here_) {
        return rule.to == LinkMenuPlace(command_id - kLinkSend);
      }
    }
    return false;
  }
  if (command_id >= kLinkRule && command_id < kLinkRuleEnd) {
    const size_t rule = (command_id - kLinkRule) / 100;
    return rule < link_rules_.size() &&
           link_rules_[rule].to == LinkMenuPlace((command_id - kLinkRule) % 100);
  }
  if (command_id == kSidebarAdblock) {
    return adblock_->presence() == ArclaAdblock::Presence::kOn;
  }
  if (command_id != kLinksInPeek && command_id != kLinksInTab) {
    return false;
  }
  const bool peek = browser_->GetProfile()->GetPrefs()->GetBoolean(
      arcla::kPeekPinnedLinksPref);
  return (command_id == kLinksInPeek) == peek;
}

void ArclaPageHandler::ExecuteCommand(int command_id, int event_flags) {
  if (IsGithubCommand(command_id)) {
    GithubCommand(command_id);
    return;
  }
  switch (command_id) {
    case kSidebarNewTab:
      page_->SidebarMenuChose("newTab");
      return;
    case kSidebarNewFolder:
      NewFolder();
      return;
    case kSidebarGithubPulls:
      NewGithubFolder("pulls");
      return;
    case kSidebarGithubIssues:
      NewGithubFolder("issues");
      return;
    case kSidebarNewSpace:
      AddSpace();
      return;
    case kSidebarArchive:
      page_->SidebarMenuChose("archive");
      return;
    case kSidebarBoost:
      page_->SidebarMenuChose("boost");
      return;
    case kSidebarShortcuts:
      ShowShortcuts();
      return;
    case kSidebarProfiles:
      page_->SidebarMenuChose("profiles");
      return;
    case kSidebarAdblock:
      adblock_->SetOn(adblock_->presence() != ArclaAdblock::Presence::kOn);
      return;
    case kSidebarArc:
      ImportFromArc();
      return;
    case kSidebarChrome:
      ImportFromChrome();
      return;
    case kSidebarExport:
      ExportSpaces(std::string());
      return;
    case kSidebarImport:
      ImportSpaces(std::string());
      return;
    case kLinksInPeek:
    case kLinksInTab:
      browser_->GetProfile()->GetPrefs()->SetBoolean(
          arcla::kPeekPinnedLinksPref, command_id == kLinksInPeek);
      return;
    case kLinksDefaultLittle:
    case kLinksDefaultSpace:
      browser_->GetProfile()->GetPrefs()->SetString(
          arcla::kLinkDefaultPref,
          command_id == kLinksDefaultSpace ? "space" : "little");
      return;
    case kLinksAdd:
      page_->SidebarMenuChose("addSite");
      return;
    default:
      break;
  }
  if (command_id >= kLinkSend && command_id < kLinkSend + 100) {
    const std::string to = LinkMenuPlace(command_id - kLinkSend);
    if (!to.empty()) {
      arcla::SetLinkRule(browser_->GetProfile()->GetPrefs(), link_here_, to);
    }
    return;
  }
  if (command_id >= kLinkRule && command_id < kLinkRuleEnd) {
    const size_t rule = (command_id - kLinkRule) / 100;
    const int line = (command_id - kLinkRule) % 100;
    if (rule >= link_rules_.size()) {
      return;
    }
    PrefService* prefs = browser_->GetProfile()->GetPrefs();
    if (line == 99) {
      arcla::RemoveLinkRule(prefs, link_rules_[rule].site);
    } else if (const std::string to = LinkMenuPlace(line); !to.empty()) {
      arcla::SetLinkRule(prefs, link_rules_[rule].site, to);
    }
    return;
  }
  tabs::TabInterface* tab = menu_tab_.Get();
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = tab ? model->GetIndexOfTab(tab) : -1;
  if (index < 0) {
    return;
  }
  const std::string id = IdOf(tab);
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(index);
  if (command_id >= kMoveToSpace &&
      command_id - kMoveToSpace < static_cast<int>(menu_spaces_.size())) {
    MoveTabToSpace(id, menu_spaces_[command_id - kMoveToSpace]);
    return;
  }
  switch (command_id) {
    case kFavorite:
      SetFavorite(id, !model->IsTabPinned(index));
      break;
    case kPin:
      SetPinnedRow(id, !arcla::TabData::IsPinnedRow(tab->GetContents()));
      break;
    case kMoveToNewFolder:
      MoveToNewFolder(id);
      break;
    case kRemoveFromFolder:
      RemoveFromFolder(id);
      break;
    case kAddSplit:
      if (tabs::TabInterface* on_screen = model->GetActiveTab()) {
        const std::optional<split_tabs::SplitTabId> split =
            on_screen->GetSplit();
        if (!split) {
          MakeSplit(id, IdOf(on_screen));
        } else if (!tab->IsSplit() && tab != on_screen &&
                   model->GetSplitData(*split)->ListTabs().size() <
                       split_tabs::kMaxTabsInSplit) {
          // The last pane of the split on screen, with its state.
          const std::vector<tabs::TabInterface*> tabs =
              model->GetSplitData(*split)->ListTabs();
          TakeState(tabs.back(), tab);
          if (model->ContainsSplit(*split) && !tab->IsSplit()) {
            model->AddTabToSplit(*split, model->GetIndexOfTab(tab),
                                 static_cast<int>(tabs.size()));
          }
          SendPinnedRows();
        }
      }
      break;
    case kSplitStacked:
    case kSplitSideBySide:
      if (const std::optional<split_tabs::SplitTabId> split = tab->GetSplit()) {
        model->UpdateSplitLayout(*split,
                                 command_id == kSplitStacked
                                     ? split_tabs::SplitTabLayout::kStacked
                                     : split_tabs::SplitTabLayout::kSideBySide);
      }
      break;
    case kSeparateSplit:
      SeparateSplit(id);
      break;
    case kBackHome:
      GoHome(id);
      break;
    case kReload:
      tab->GetContents()->GetController().Reload(content::ReloadType::NORMAL,
                                                 /*check_for_repost=*/true);
      break;
    case kClose:
      model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_USER_GESTURE);
      break;
    case kNewFolderInside:
      NewFolderIn(id);
      break;
    case kMakeGithubPulls:
    case kMakeGithubIssues:
      if (group && !browser_->GetProfile()->IsOffTheRecord() &&
          !IsGithubFolder(*group) && ChildFolders(*group).empty()) {
        MakeGithubFolderOf(
            *group, command_id == kMakeGithubIssues ? "issues" : "pulls");
      }
      break;
    case kMoveOutOfFolder:
      NestFolder(id, std::string());
      break;
    case kRenameFolder:
      if (group) {
        SetFolderOpen(id, true);
        for (int i : FolderTabs(model, *group)) {
          if (arcla::TabData::IsHolder(model->GetWebContentsAt(i))) {
            page_->EditFolderName(IdOf(model->GetTabAtIndex(i)));
          }
        }
      }
      break;
    case kUngroupFolder:
      // Its tabs stay, as pinned rows where the folder was; the folder goes.
      // The folders in it are now in the folder it was in, if any.
      if (group) {
        const std::optional<tab_groups::TabGroupId> parent =
            ParentFolder(*group);
        const std::string parent_key =
            parent ? FolderKey(*parent) : std::string();
        for (const tab_groups::TabGroupId& child : ChildFolders(*group)) {
          if (const int at = HolderIndex(child); at >= 0) {
            MarkValue(at, arcla::kParentKey, parent_key);
          }
        }
        std::vector<tabs::TabInterface*> holders;
        std::vector<int> real;
        for (int i : FolderTabs(model, *group)) {
          if (arcla::TabData::IsHolder(model->GetWebContentsAt(i))) {
            holders.push_back(model->GetTabAtIndex(i));
          } else {
            real.push_back(i);
            MarkPinnedRow(i, true);
          }
        }
        model->RemoveFromGroup(FolderTabs(model, *group));
        for (tabs::TabInterface* holder : holders) {
          model->CloseWebContentsAt(model->GetIndexOfTab(holder),
                                    TabCloseTypes::CLOSE_NONE);
        }
      }
      break;
    case kDeleteFolder:
      // The folder and everything in it, the folders in it too.
      if (group) {
        std::vector<tab_groups::TabGroupId> folders = {*group};
        for (size_t f = 0; f < folders.size() && f < 256; ++f) {
          for (const tab_groups::TabGroupId& child :
               ChildFolders(folders[f])) {
            if (!std::ranges::contains(folders, child)) {
              folders.push_back(child);
            }
          }
        }
        std::vector<tabs::TabInterface*> tabs;
        for (const tab_groups::TabGroupId& each : folders) {
          for (int i : FolderTabs(model, each)) {
            tabs.push_back(model->GetTabAtIndex(i));
          }
        }
        for (tabs::TabInterface* each : tabs) {
          model->CloseWebContentsAt(model->GetIndexOfTab(each),
                                    TabCloseTypes::CLOSE_USER_GESTURE);
        }
      }
      break;
  }
  SendPinnedRows();
}

// static
std::vector<int> ArclaPageHandler::TabsOfFolder(
    TabStripModel* model,
    const tab_groups::TabGroupId& group) {
  return FolderTabs(model, group);
}

// static
int ArclaPageHandler::NewFolderIndex(TabStripModel* model) {
  return FolderIndex(model);
}

int ArclaPageHandler::MakeHolder(int index) {
  NavigateParams params(browser_, GURL(url::kAboutBlankURL),
                        ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
  params.disposition = ui::mojom::WindowOpenDisposition::kNewBackgroundTab;
  params.tabstrip_index = index;
  params.tabstrip_add_types = AddTabTypes::ADD_FORCE_INDEX;
  Navigate(&params);
  if (!params.navigated_or_inserted_contents) {
    return -1;
  }
  const int at = browser_->GetTabStripModel()->GetIndexOfWebContents(
      params.navigated_or_inserted_contents);
  if (at >= 0) {
    Mark(at, arcla::kHolderKey, true);
  }
  return at;
}

void ArclaPageHandler::MakeFolder(const std::vector<int>& indices) {
  TabStripModel* model = browser_->GetTabStripModel();
  const tab_groups::TabGroupId group = model->AddToNewGroup(indices);
  model->ChangeTabGroupVisuals(
      group, tab_groups::TabGroupVisualData(u"New Folder",
                                            tab_groups::TabGroupColorId::kGrey,
                                            /*is_collapsed=*/false));
  SendPinnedRows();
  for (int i : FolderTabs(model, group)) {
    if (arcla::TabData::IsHolder(model->GetWebContentsAt(i))) {
      page_->EditFolderName(IdOf(model->GetTabAtIndex(i)));
    }
  }
}

void ArclaPageHandler::NewFolder() {
  TabStripModel* model = browser_->GetTabStripModel();
  const int at = MakeHolder(FolderIndex(model));
  if (at >= 0) {
    MakeFolder({at});
  }
}

void ArclaPageHandler::MoveToNewFolderOne(const std::string& tab_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  int index = IndexOf(tab_id);
  if (index < 0 || model->IsTabPinned(index) ||
      model->GetTabGroupForTab(index).has_value()) {
    return;
  }
  tabs::TabInterface* tab = model->GetTabAtIndex(index);
  MarkPinnedRow(index, false);
  const int to = FolderIndex(model, index);
  index = model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
  const int holder = MakeHolder(index);
  if (holder < 0) {
    return;
  }
  index = model->GetIndexOfTab(tab);
  MakeFolder({std::min(holder, index), std::max(holder, index)});
}

void ArclaPageHandler::MoveTabOne(const std::string& tab_id,
                               const std::string& place,
                               const std::string& folder,
                               const std::string& before) {
  TabStripModel* model = browser_->GetTabStripModel();
  int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  if (arcla::TabData::IsHolder(model->GetWebContentsAt(index))) {
    // A folder (given by its holder) moves as a whole, above the divider:
    // into another folder, or out of the one it is in.
    if (place == "pinned") {
      if (model->GetTabGroupForTab(index).has_value()) {
        MarkValue(index, arcla::kParentKey, std::string());
      }
      MoveFolder(index, before.empty() ? -1 : IndexOf(before));
    } else if (place == "folder") {
      NestFolder(tab_id, folder);
    }
    return;
  }
  tabs::TabInterface* tab = model->GetTabAtIndex(index);
  const int before_index = before.empty() ? -1 : IndexOf(before);
  tabs::TabInterface* before_tab =
      before_index < 0 ? nullptr : model->GetTabAtIndex(before_index);
  if (before_tab == tab) {
    before_tab = nullptr;
  }
  // Where `before_tab` is now, as a place for the tab once it has left its
  // own (the tab is taken out first, so a later place is one less).
  const auto place_before = [&](int b) { return b > index ? b - 1 : b; };

  if (place == "favorite") {
    if (model->GetTabGroupForTab(index).has_value()) {
      model->RemoveFromGroup({index});
      index = model->GetIndexOfTab(tab);
    }
    MarkPinnedRow(index, false);
    if (!model->IsTabPinned(index)) {
      index = model->SetTabPinned(index, true);
    }
    int to = model->IndexOfFirstNonPinnedTab() - 1;
    if (before_tab) {
      const int b = model->GetIndexOfTab(before_tab);
      if (b >= 0 && model->IsTabPinned(b)) {
        to = place_before(b);
      }
    }
    if (to != index) {
      model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
    }
    SendPinnedRows();
    return;
  }

  // Everywhere else it is not a favorite.
  if (model->IsTabPinned(index)) {
    index = model->SetTabPinned(index, false);
  }

  if (place == "folder") {
    const int holder = IndexOf(folder);
    const std::optional<tab_groups::TabGroupId> group =
        holder < 0 ? std::nullopt : model->GetTabGroupForTab(holder);
    if (!group) {
      return;
    }
    // A GitHub folder holds only what GitHub puts in it: the tab lands
    // right under it, outside.
    if (IsGithubFolder(*group)) {
      if (model->GetTabGroupForTab(index) != group) {
        PutUnderFolder(tab, *group);
      }
      SendPinnedRows();
      return;
    }
    MarkPinnedRow(index, false);
    if (model->GetTabGroupForTab(index) != group) {
      model->AddToExistingGroup({index}, *group, /*add_to_end=*/true);
      index = model->GetIndexOfTab(tab);
    }
    const gfx::Range range =
        model->group_model()->GetTabGroup(*group)->ListTabs();
    int to = static_cast<int>(range.end()) - 1;
    if (before_tab) {
      const int b = model->GetIndexOfTab(before_tab);
      if (b >= 0 && model->GetTabGroupForTab(b) == group) {
        to = place_before(b);
      }
    }
    if (to != index) {
      model->MoveWebContentsAt(index, to, /*select_after_move=*/false, group);
    }
    // A closed folder opens for the tab dropped in it.
    const tab_groups::TabGroupVisualData* visuals =
        model->group_model()->GetTabGroup(*group)->visual_data();
    if (visuals->is_collapsed()) {
      model->ChangeTabGroupVisuals(
          *group, tab_groups::TabGroupVisualData(
                      visuals->title(), visuals->color(), /*is_collapsed=*/false));
    }
    SendPinnedRows();
    return;
  }

  if (place != "pinned" && place != "loose") {
    return;
  }
  if (model->GetTabGroupForTab(index).has_value()) {
    model->RemoveFromGroup({index});
    index = model->GetIndexOfTab(tab);
  }
  const bool pinned = place == "pinned";
  MarkPinnedRow(index, pinned);
  // The rows above the divider (pinned rows and folders) come first.
  const int first_loose = FirstLooseIndex(model, index);
  int to = pinned ? first_loose : model->count() - 1;
  if (before_tab) {
    int b = model->GetIndexOfTab(before_tab);
    // Before a folder: before its first tab.
    if (const std::optional<tab_groups::TabGroupId> group =
            b >= 0 ? model->GetTabGroupForTab(b) : std::nullopt) {
      b = static_cast<int>(
          model->group_model()->GetTabGroup(*group)->ListTabs().start());
    }
    if (b >= 0) {
      to = place_before(b);
    }
  }
  // Pinned rows stay above the loose ones, and loose ones below.
  to = pinned ? std::min(to, first_loose) : std::max(to, first_loose);
  to = std::clamp(to, model->IndexOfFirstNonPinnedTab(), model->count() - 1);
  if (to != index) {
    model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
  }
  SendPinnedRows();
}

// Moves the folder whose holder is at `holder` to right before the tab at
// `before` (a pinned row, or any tab of another folder: before that folder),
// or right above the divider when `before` is -1.
void ArclaPageHandler::MoveFolder(int holder, int before) {
  TabStripModel* model = browser_->GetTabStripModel();
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(holder);
  if (!group) {
    return;
  }
  const gfx::Range range = model->group_model()->GetTabGroup(*group)->ListTabs();
  const int start = static_cast<int>(range.start());
  const int length = static_cast<int>(range.length());
  int to = FirstLooseIndex(model);
  if (before >= 0 && !model->IsTabPinned(before)) {
    if (const std::optional<tab_groups::TabGroupId> other =
            model->GetTabGroupForTab(before)) {
      if (*other == *group || IsInFolder(*other, *group)) {
        return;
      }
      before = static_cast<int>(
          model->group_model()->GetTabGroup(*other)->ListTabs().start());
    }
    if (before <= FirstLooseIndex(model)) {
      to = before;
    }
  }
  // Where its first tab is once the folder has left its place.
  if (to > start) {
    to -= length;
  }
  if (to != start) {
    model->MoveGroupTo(*group, to);
  }
  // The folders in it follow it.
  ArrangeFolders();
  SendPinnedRows();
}

int ArclaPageHandler::HolderIndex(const tab_groups::TabGroupId& group) const {
  TabStripModel* model = browser_->GetTabStripModel();
  if (!model->group_model() ||
      !model->group_model()->ContainsTabGroup(group)) {
    return -1;
  }
  for (int i : FolderTabs(model, group)) {
    if (arcla::TabData::IsHolder(model->GetWebContentsAt(i))) {
      return i;
    }
  }
  return -1;
}

std::string ArclaPageHandler::FolderKey(const tab_groups::TabGroupId& group) {
  const int holder = HolderIndex(group);
  if (holder < 0) {
    return std::string();
  }
  std::string key = arcla::TabData::Get(
      browser_->GetTabStripModel()->GetWebContentsAt(holder),
      arcla::kFolderIdKey);
  if (key.empty()) {
    key = base::Uuid::GenerateRandomV4().AsLowercaseString();
    MarkValue(holder, arcla::kFolderIdKey, key);
  }
  return key;
}

std::optional<tab_groups::TabGroupId> ArclaPageHandler::ParentFolder(
    const tab_groups::TabGroupId& group) const {
  TabStripModel* model = browser_->GetTabStripModel();
  const int holder = HolderIndex(group);
  if (holder < 0) {
    return std::nullopt;
  }
  content::WebContents* contents = model->GetWebContentsAt(holder);
  const std::string key = arcla::TabData::Get(contents, arcla::kParentKey);
  if (key.empty()) {
    return std::nullopt;
  }
  const std::string space = SpaceOf(contents);
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    content::WebContents* other = model->GetWebContentsAt(i);
    if (!arcla::TabData::IsHolder(other) ||
        arcla::TabData::Get(other, arcla::kFolderIdKey) != key ||
        SpaceOf(other) != space) {
      continue;
    }
    const std::optional<tab_groups::TabGroupId> found =
        model->GetTabGroupForTab(i);
    if (found && *found != group && !IsGithubFolder(*found)) {
      return found;
    }
  }
  return std::nullopt;
}

std::vector<tab_groups::TabGroupId> ArclaPageHandler::ChildFolders(
    const tab_groups::TabGroupId& group) const {
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<tab_groups::TabGroupId> children;
  // In the window's order.
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    const std::optional<tab_groups::TabGroupId> each =
        model->GetTabGroupForTab(i);
    if (each && *each != group && !std::ranges::contains(children, *each) &&
        arcla::TabData::IsHolder(model->GetWebContentsAt(i)) &&
        ParentFolder(*each) == group) {
      children.push_back(*each);
    }
  }
  std::sort(children.begin(), children.end(),
            [model](const tab_groups::TabGroupId& a,
                    const tab_groups::TabGroupId& b) {
              return model->group_model()->GetTabGroup(a)->ListTabs().start() <
                     model->group_model()->GetTabGroup(b)->ListTabs().start();
            });
  return children;
}

bool ArclaPageHandler::IsInFolder(const tab_groups::TabGroupId& group,
                                  const tab_groups::TabGroupId& ancestor) const {
  std::optional<tab_groups::TabGroupId> at = group;
  // (Never more than this deep; a loop of marks ends too.)
  for (int depth = 0; at && depth < 32; ++depth) {
    if (*at == ancestor) {
      return true;
    }
    at = ParentFolder(*at);
  }
  return false;
}

int ArclaPageHandler::FolderEnd(const tab_groups::TabGroupId& group) const {
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<tab_groups::TabGroupId> folders = {group};
  int end = 0;
  for (size_t f = 0; f < folders.size() && f < 256; ++f) {
    end = std::max(end, static_cast<int>(model->group_model()
                                             ->GetTabGroup(folders[f])
                                             ->ListTabs()
                                             .end()));
    for (const tab_groups::TabGroupId& child : ChildFolders(folders[f])) {
      if (!std::ranges::contains(folders, child)) {
        folders.push_back(child);
      }
    }
  }
  return end;
}

void ArclaPageHandler::ArrangeFolders() {
  TabStripModel* model = browser_->GetTabStripModel();
  if (!model->group_model()) {
    return;
  }
  // The folders in no other one (or in a loop of marks), in the window's
  // order.
  std::vector<tab_groups::TabGroupId> top;
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    const std::optional<tab_groups::TabGroupId> group =
        model->GetTabGroupForTab(i);
    if (!group || std::ranges::contains(top, *group)) {
      continue;
    }
    const std::optional<tab_groups::TabGroupId> parent = ParentFolder(*group);
    if (!parent || IsInFolder(*parent, *group)) {
      top.push_back(*group);
    }
  }
  for (const tab_groups::TabGroupId& group : top) {
    if (model->group_model()->ContainsTabGroup(group)) {
      ArrangeIn(group, 0);
    }
  }
}

void ArclaPageHandler::ArrangeIn(const tab_groups::TabGroupId& group,
                                 int depth) {
  TabStripModel* model = browser_->GetTabStripModel();
  if (depth > 16) {
    return;
  }
  int at = static_cast<int>(
      model->group_model()->GetTabGroup(group)->ListTabs().end());
  for (const tab_groups::TabGroupId& child : ChildFolders(group)) {
    if (IsInFolder(group, child)) {
      continue;
    }
    const gfx::Range range =
        model->group_model()->GetTabGroup(child)->ListTabs();
    const int start = static_cast<int>(range.start());
    const int to = start < at ? at - static_cast<int>(range.length()) : at;
    if (to != start) {
      model->MoveGroupTo(child, to);
    }
    ArrangeIn(child, depth + 1);
    at = FolderEnd(child);
  }
}

void ArclaPageHandler::NestFolder(const std::string& holder_id,
                                  const std::string& parent_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(holder_id);
  const std::optional<tab_groups::TabGroupId> group =
      index < 0 ? std::nullopt : model->GetTabGroupForTab(index);
  const int holder = group ? HolderIndex(*group) : -1;
  if (holder < 0 || IsGithubFolder(*group)) {
    return;
  }
  if (parent_id.empty()) {
    // Out of the folder it is in: into the pinned section, right after that
    // folder (and the folders that one is in).
    std::optional<tab_groups::TabGroupId> top = ParentFolder(*group);
    if (!top) {
      return;
    }
    for (int depth = 0; depth < 32; ++depth) {
      const std::optional<tab_groups::TabGroupId> up = ParentFolder(*top);
      if (!up || *up == *group) {
        break;
      }
      top = up;
    }
    MarkValue(holder, arcla::kParentKey, std::string());
    const gfx::Range range =
        model->group_model()->GetTabGroup(*group)->ListTabs();
    const int end = FolderEnd(*top);
    const int start = static_cast<int>(range.start());
    const int to = start < end ? end - static_cast<int>(range.length()) : end;
    if (to != start) {
      model->MoveGroupTo(*group, to);
    }
    ArrangeFolders();
    SendPinnedRows();
    return;
  }
  const int parent_index = IndexOf(parent_id);
  const std::optional<tab_groups::TabGroupId> parent =
      parent_index < 0 ? std::nullopt
                       : model->GetTabGroupForTab(parent_index);
  const int parent_holder = parent ? HolderIndex(*parent) : -1;
  if (parent_holder < 0 || IsGithubFolder(*parent) ||
      IsInFolder(*parent, *group) ||
      SpaceOf(model->GetWebContentsAt(holder)) !=
          SpaceOf(model->GetWebContentsAt(parent_holder))) {
    return;
  }
  if (ParentFolder(*group) != parent) {
    // Last in it, after what is in it already.
    const int end = FolderEnd(*parent);
    const gfx::Range range =
        model->group_model()->GetTabGroup(*group)->ListTabs();
    const int start = static_cast<int>(range.start());
    MarkValue(holder, arcla::kParentKey, FolderKey(*parent));
    const int to = start < end ? end - static_cast<int>(range.length()) : end;
    if (to != start) {
      model->MoveGroupTo(*group, to);
    }
  }
  ArrangeFolders();
  // The folder it went into opens, to show it there.
  if (const int at = HolderIndex(*parent); at >= 0) {
    SetFolderOpen(IdOf(model->GetTabAtIndex(at)), true);
  }
  SendPinnedRows();
}

void ArclaPageHandler::NewFolderIn(const std::string& holder_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(holder_id);
  const std::optional<tab_groups::TabGroupId> parent =
      index < 0 ? std::nullopt : model->GetTabGroupForTab(index);
  const int parent_holder = parent ? HolderIndex(*parent) : -1;
  if (parent_holder < 0 || IsGithubFolder(*parent)) {
    return;
  }
  const std::string key = FolderKey(*parent);
  SetFolderOpen(IdOf(model->GetTabAtIndex(parent_holder)), true);
  // Last in it, after what is in it already.
  const int at = MakeHolder(FolderEnd(*parent));
  if (at < 0) {
    return;
  }
  MarkValue(at, arcla::kParentKey, key);
  MakeFolder({at});
}

void ArclaPageHandler::RemoveFromFolderOne(const std::string& tab_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  if (index < 0 || !model->GetTabGroupForTab(index).has_value() ||
      arcla::TabData::IsHolder(model->GetWebContentsAt(index))) {
    return;
  }
  // As the Firefox build: out of the folder, it is the first row under the
  // divider.
  tabs::TabInterface* tab = model->GetTabAtIndex(index);
  model->RemoveFromGroup({index});
  const int now = model->GetIndexOfTab(tab);
  const int to = FirstLooseIndex(model, now);
  if (to != now) {
    model->MoveWebContentsAt(now, to, /*select_after_move=*/false);
  }
  SendPinnedRows();
}

void ArclaPageHandler::RenameFolder(const std::string& tab_id,
                                    const std::string& name) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  const std::optional<tab_groups::TabGroupId> group =
      index < 0 ? std::nullopt : model->GetTabGroupForTab(index);
  const std::u16string title(base::TrimWhitespace(
      base::UTF8ToUTF16(name).substr(0, 60), base::TRIM_ALL));
  if (!group || title.empty()) {
    return;
  }
  const tab_groups::TabGroupVisualData* old =
      model->group_model()->GetTabGroup(*group)->visual_data();
  model->ChangeTabGroupVisuals(
      *group, tab_groups::TabGroupVisualData(title, old->color(),
                                             old->is_collapsed()));
}

void ArclaPageHandler::SetFolderOpen(const std::string& tab_id, bool open) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  const std::optional<tab_groups::TabGroupId> group =
      index < 0 ? std::nullopt : model->GetTabGroupForTab(index);
  if (!group) {
    return;
  }
  const tab_groups::TabGroupVisualData* old =
      model->group_model()->GetTabGroup(*group)->visual_data();
  if (old->is_collapsed() == !open) {
    return;
  }
  model->ChangeTabGroupVisuals(
      *group,
      tab_groups::TabGroupVisualData(old->title(), old->color(), !open));
}

void ArclaPageHandler::TidyHolders() {
  tidy_queued_ = false;
  TabStripModel* model = browser_->GetTabStripModel();
  if (!model->group_model()) {
    return;
  }
  if (GithubTidy()) {
    SendPinnedRows();
  }
  // Every folder keeps a holder (one made before folders had them, too).
  for (const tab_groups::TabGroupId& group :
       model->group_model()->ListTabGroups()) {
    bool has_holder = false;
    for (int i : FolderTabs(model, group)) {
      has_holder |= arcla::TabData::IsHolder(model->GetWebContentsAt(i));
    }
    if (!has_holder) {
      const int at = MakeHolder(FolderTabs(model, group).back() + 1);
      if (at >= 0) {
        model->AddToExistingGroup({at}, group);
      }
    }
  }
  // A holder out of its folder (the folder was ungrouped by other means) is
  // not needed.
  for (int i = model->count() - 1; i >= 0; --i) {
    if (arcla::TabData::IsHolder(model->GetWebContentsAt(i)) &&
        !model->GetTabGroupForTab(i).has_value() && model->count() > 1) {
      model->CloseWebContentsAt(i, TabCloseTypes::CLOSE_NONE);
    }
  }
  // A blank new tab that is not on screen is closed: it was left (or put
  // back from the last session and never shown), as in the Firefox build.
  // One that a page is loading in is not blank.
  for (int i = model->count() - 1; i >= 0; --i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (i != model->active_index() && model->count() > 1 &&
        !arcla::TabData::IsPlaceholder(contents) &&
        IsBlankNewTab(contents) && !model->IsTabPinned(i) &&
        !model->GetTabGroupForTab(i).has_value() &&
        !arcla::TabData::IsPinnedRow(contents) &&
        !arcla::TabData::IsHolder(contents)) {
      model->CloseWebContentsAt(i, TabCloseTypes::CLOSE_NONE);
    }
  }
  // A folder inside another comes right after it.
  ArrangeFolders();
  // A holder is never on screen: the tab next to it is, or a new tab when
  // only holders are left.
  const int active = model->active_index();
  if (active >= 0 &&
      arcla::TabData::IsHolder(model->GetWebContentsAt(active))) {
    int other = -1;
    for (int i = 0; i < model->count(); ++i) {
      if (!arcla::TabData::IsHolder(model->GetWebContentsAt(i)) &&
          (other < 0 || std::abs(i - active) < std::abs(other - active))) {
        other = i;
      }
    }
    if (other >= 0) {
      model->ActivateTabAt(other);
    } else {
      NavigateParams params(browser_, GURL(chrome::kChromeUINewTabURL),
                            ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
      params.disposition =
          ui::mojom::WindowOpenDisposition::kNewForegroundTab;
      Navigate(&params);
    }
  }
}

void ArclaPageHandler::KeepHomes() {
  TabStripModel* model = browser_->GetTabStripModel();
  bool loose = false;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    // (A placeholder takes its row's from the window with its page.)
    if (arcla::TabData::IsHolder(contents) ||
        arcla::TabData::IsPlaceholder(contents)) {
      continue;
    }
    const bool has = !arcla::TabData::Get(contents, arcla::kHomeKey).empty();
    if (!IsSaved(model, i)) {
      loose = loose || has;
      continue;
    }
    if (has) {
      continue;
    }
    // The page it is on, or the one it is going to (a tab not loaded yet).
    GURL url = contents->GetLastCommittedURL();
    if (url.is_empty() || url == GURL(url::kAboutBlankURL)) {
      url = contents->GetVisibleURL();
    }
    // (A blank or browser page is no page to go back to.)
    if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
      continue;
    }
    MarkValue(i, arcla::kHomeKey, url.spec());
    const std::string title = base::UTF16ToUTF8(contents->GetTitle());
    if (!title.empty() && title != url.spec() &&
        contents->GetLastCommittedURL() == url) {
      MarkValue(i, arcla::kHomeTitleKey, title.substr(0, 300));
    }
  }
  // A tab under the divider forgets its page, once it has stayed there (a row
  // moved from a folder to the favorites is neither for a moment).
  if (loose) {
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE, base::BindOnce(&ArclaPageHandler::ForgetLooseHomes,
                                  weak_factory_.GetWeakPtr()));
  }
}

void ArclaPageHandler::ForgetLooseHomes() {
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (!IsSaved(model, i) && !arcla::TabData::IsPlaceholder(contents) &&
        !arcla::TabData::Get(contents, arcla::kHomeKey).empty()) {
      MarkValue(i, arcla::kHomeKey, std::string());
      MarkValue(i, arcla::kHomeTitleKey, std::string());
    }
  }
}

// static
bool ArclaPageHandler::AwayFromHome(content::WebContents* contents) {
  const GURL home(arcla::TabData::Get(contents, arcla::kHomeKey));
  if (!home.is_valid()) {
    return false;
  }
  GURL now = contents->GetLastCommittedURL();
  if (now.is_empty()) {
    now = contents->GetVisibleURL();
  }
  if (!now.is_valid() || now == GURL(url::kAboutBlankURL)) {
    return false;
  }
  // A GitHub folder's row is on its pull request on any of its pages (its
  // files, its commits), as the folder has it.
  if (!arcla::TabData::Get(contents, arcla::kGithubKey).empty()) {
    const std::string& at = now.spec();
    const std::string& own = home.spec();
    return !(at.starts_with(own) &&
             (at.size() == own.size() ||
              std::string_view("/?#").find(at[own.size()]) !=
                  std::string_view::npos));
  }
  // Another page: another site or another path (not another part of the
  // same page, or the same page asked otherwise). A page under its own is
  // on it too (a pull request's commits under the pull request), unless its
  // own is the site's front page.
  const auto path = [](const GURL& url) {
    std::string_view p = url.path();
    while (p.size() > 1 && p.back() == '/') {
      p.remove_suffix(1);
    }
    return std::string(p);
  };
  if (now.DeprecatedGetOriginAsURL() != home.DeprecatedGetOriginAsURL()) {
    return true;
  }
  const std::string at = path(now);
  const std::string own = path(home);
  return at != own && !(own != "/" && at.starts_with(own + "/"));
}

// static
void ArclaPageHandler::LoadHomeIfBlank(content::WebContents* contents) {
  // (A placeholder's page is brought over, not loaded.)
  if (!contents || arcla::TabData::IsHolder(contents) ||
      arcla::TabData::IsPlaceholder(contents)) {
    return;
  }
  const GURL home(arcla::TabData::Get(contents, arcla::kHomeKey));
  if (!home.is_valid() || !home.SchemeIsHTTPOrHTTPS()) {
    return;
  }
  // (Where it is going counts: a row not loaded yet is on its way home.)
  const GURL now = contents->GetVisibleURL();
  if (!now.is_empty() && now != GURL(url::kAboutBlankURL)) {
    return;
  }
  contents->GetController().LoadURL(home, content::Referrer(),
                                    ui::PAGE_TRANSITION_AUTO_BOOKMARK,
                                    std::string());
}

void ArclaPageHandler::GoHome(const std::string& tab_id) {
  const int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetWebContentsAt(index);
  const GURL home(arcla::TabData::Get(contents, arcla::kHomeKey));
  if (!home.is_valid() || !home.SchemeIsHTTPOrHTTPS() ||
      !AwayFromHome(contents)) {
    return;
  }
  contents->GetController().LoadURL(home, content::Referrer(),
                                    ui::PAGE_TRANSITION_AUTO_BOOKMARK,
                                    std::string());
}

void ArclaPageHandler::SetHomeTitle(const std::string& tab_id,
                                    const std::string& title) {
  const int index = IndexOf(tab_id);
  if (index < 0 || title.empty()) {
    return;
  }
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetWebContentsAt(index);
  if (arcla::TabData::Get(contents, arcla::kHomeKey).empty() ||
      AwayFromHome(contents) ||
      base::UTF16ToUTF8(contents->GetTitle()) != title) {
    return;
  }
  const std::string kept = title.substr(0, 300);
  if (arcla::TabData::Get(contents, arcla::kHomeTitleKey) == kept) {
    return;
  }
  MarkValue(index, arcla::kHomeTitleKey, kept);
  SendPinnedRows();
}

void ArclaPageHandler::SendPinnedRows() {
  KeepHomes();
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<std::string> pinned;
  std::vector<std::string> holders;
  base::flat_map<std::string, std::string> spaces;
  for (int i = 0; i < model->count(); ++i) {
    spaces[IdOf(model->GetTabAtIndex(i))] = SpaceOf(model->GetWebContentsAt(i));
  }
  // Favorites follow the logins.
  std::vector<std::string> other_logins;
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    const std::string here = LoginsOfSpace(Active());
    for (int i = 0; i < model->IndexOfFirstNonPinnedTab(); ++i) {
      if (arcla::LoginsOf(model->GetWebContentsAt(i)) != here) {
        other_logins.push_back(IdOf(model->GetTabAtIndex(i)));
      }
    }
  }
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsPinnedRow(contents)) {
      pinned.push_back(IdOf(model->GetTabAtIndex(i)));
    }
    if (arcla::TabData::IsHolder(contents)) {
      holders.push_back(IdOf(model->GetTabAtIndex(i)));
    }
  }
  // Folders inside folders: each one's holder to its folder's holder.
  base::flat_map<std::string, std::string> parents;
  if (model->group_model()) {
    for (const tab_groups::TabGroupId& group :
         model->group_model()->ListTabGroups()) {
      const std::optional<tab_groups::TabGroupId> parent = ParentFolder(group);
      if (!parent || IsInFolder(*parent, group)) {
        continue;
      }
      const int child_at = HolderIndex(group);
      const int parent_at = HolderIndex(*parent);
      if (child_at >= 0 && parent_at >= 0) {
        parents[IdOf(model->GetTabAtIndex(child_at))] =
            IdOf(model->GetTabAtIndex(parent_at));
      }
    }
  }
  base::flat_map<std::string, arcla::mojom::TabHomePtr> homes;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    std::string url = arcla::TabData::Get(contents, arcla::kHomeKey);
    if (!url.empty() && IsSaved(model, i)) {
      homes[IdOf(model->GetTabAtIndex(i))] = arcla::mojom::TabHome::New(
          std::move(url), arcla::TabData::Get(contents, arcla::kHomeTitleKey));
    }
  }
  page_->TabMarksChanged(std::move(pinned), std::move(holders),
                         std::move(spaces), std::move(other_logins),
                         std::move(parents), std::move(homes));
  SendGithubMarks();
}

void ArclaPageHandler::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (change.type() == TabStripModelChange::kInserted) {
    AdoptTabs();
    MarkLogins();
    QueueEnforceLogins();
  }
  if (change.type() != TabStripModelChange::kMoved &&
      change.type() != TabStripModelChange::kSelectionOnly) {
    WatchVisits();
  }
  if (selection.active_tab_changed()) {
    Follow();
    LoadHomeIfBlank(selection.new_contents);
    // A favorite of other logins brought on screen (Ctrl+Tab) takes the
    // window to a space that has them.
    if (const int fav = tab_strip_model->active_index();
        fav >= 0 && tab_strip_model->IsTabPinned(fav) &&
        !browser_->GetProfile()->IsOffTheRecord()) {
      const std::string logins =
          arcla::LoginsOf(tab_strip_model->GetWebContentsAt(fav));
      if (logins != LoginsOfSpace(Active())) {
        for (const arcla::Space& space : Spaces()) {
          if (space.logins == logins) {
            SetActive(space.id);
            break;
          }
        }
      }
    }
    // A tab of another space brought on screen (a link, Ctrl+Tab, a tab
    // moved there) takes the window to its space; a favorite is in every
    // space.
    const int active = tab_strip_model->active_index();
    if (active >= 0 && !tab_strip_model->IsTabPinned(active)) {
      content::WebContents* contents =
          tab_strip_model->GetWebContentsAt(active);
      const std::string space = SpaceOf(contents);
      if (!arcla::TabData::IsHolder(contents)) {
        // (Not when the tab on screen was closed and the browser chose one
        // of another space to show next: closing a tab never leaves the
        // space. Its tab used last comes on screen, or a blank one.)
        const bool closed =
            change.type() == TabStripModelChange::kRemoved &&
            std::ranges::any_of(change.GetRemove()->contents,
                                [&](const auto& removed) {
                                  return removed.contents ==
                                         selection.old_contents;
                                });
        if (!space.empty() && space != Active() &&
            std::ranges::any_of(Spaces(), [&](const auto& sp) {
              return sp.id == space;
            })) {
          if (closed) {
            base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
                FROM_HERE, base::BindOnce(&ArclaPageHandler::SwitchSpace,
                                          weak_factory_.GetWeakPtr(), Active()));
          } else {
            SetActive(space);
          }
        }
        if (SpaceOf(contents) == Active()) {
          last_tab_[Active()] =
              tab_strip_model->GetTabAtIndex(active)->GetHandle();
        }
      }
    }
  }
  GithubTabsChanged(change, selection);
  if (change.type() != TabStripModelChange::kSelectionOnly) {
    SendPinnedRows();
  }
  // The model takes no changes while it tells of one.
  if (!tidy_queued_) {
    tidy_queued_ = true;
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE, base::BindOnce(&ArclaPageHandler::TidyHolders,
                                  weak_factory_.GetWeakPtr()));
  }
}

int ArclaPageHandler::WindowId() const {
  return browser_->GetSessionID().id();
}

std::vector<arcla::Space> ArclaPageHandler::Spaces() const {
  return arcla::LoadSpaces(browser_->GetProfile()->GetPrefs());
}

std::string ArclaPageHandler::Active() const {
  return arcla::ActiveSpace(WindowId());
}

// static
std::string ArclaPageHandler::SpaceOf(content::WebContents* contents) {
  return arcla::TabData::Get(contents, arcla::kSpaceKey);
}

void ArclaPageHandler::SetActive(const std::string& id) {
  arcla::SetActiveSpace(WindowId(), id);
  browser_->GetProfile()->GetPrefs()->SetString(arcla::kActiveSpacePref, id);
  SendSpaces();
  SendPinnedRows();
  Repaint();
}

void ArclaPageHandler::AdoptTabs() {
  const std::vector<arcla::Space> spaces = Spaces();
  const std::string active = Active();
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = 0; i < model->count(); ++i) {
    // (A placeholder's space is its row's, set in the window with its page.)
    if (arcla::TabData::IsPlaceholder(model->GetWebContentsAt(i))) {
      continue;
    }
    const std::string space = SpaceOf(model->GetWebContentsAt(i));
    if (space.empty() || !std::ranges::any_of(spaces, [&](const auto& sp) {
          return sp.id == space;
        })) {
      MarkValue(i, arcla::kSpaceKey, active);
    }
  }
}

void ArclaPageHandler::SendSpaces() {
  std::vector<arcla::mojom::SpacePtr> list;
  const std::vector<arcla::Space> spaces = Spaces();
  for (const arcla::Space& space : spaces) {
    list.push_back(arcla::mojom::Space::New(space.id, space.name, space.icon,
                                            space.color, space.mode,
                                            space.archive_after, space.ai,
                                            space.logins, space.history));
  }
  // The Profiles, with how many spaces use each (none in a private window).
  std::vector<arcla::mojom::SpaceProfilePtr> profiles;
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    for (const arcla::SpaceProfile& profile :
         arcla::LoadProfiles(browser_->GetProfile()->GetPrefs())) {
      profiles.push_back(arcla::mojom::SpaceProfile::New(
          profile.id, profile.name,
          static_cast<int32_t>(std::ranges::count(spaces, profile.id,
                                                  &arcla::Space::logins))));
    }
  }
  page_->SpacesChanged(std::move(list), Active(), std::move(profiles));
}

void ArclaPageHandler::Repaint() {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  views::Widget* widget = view ? view->GetWidget() : nullptr;
  if (!widget) {
    return;
  }
  // The space's Appearance decides light or dark for the whole window:
  // Arcla's pages, Chromium's menus, the pages in its tabs. Auto follows the
  // browser.
  std::string mode = "auto";
  for (const arcla::Space& space : Spaces()) {
    if (space.id == Active()) {
      mode = space.mode;
    }
  }
  std::optional<ui::ColorProviderKey::ColorMode> override;
  if (mode == "dark") {
    override = ui::ColorProviderKey::ColorMode::kDark;
  } else if (mode == "light") {
    override = ui::ColorProviderKey::ColorMode::kLight;
  }
  widget->SetColorModeOverride(override);
  // The colours may have changed with the same mode: the frame paints the
  // space's background, which no theme change asks it to do again.
  // Views painted on layers of their own (the sidebar's) are asked one by one.
  widget->ThemeChanged();
  std::vector<views::View*> todo = {widget->GetRootView()};
  while (!todo.empty()) {
    views::View* each = todo.back();
    todo.pop_back();
    each->SchedulePaint();
    for (views::View* child : each->children()) {
      todo.push_back(child);
    }
  }
}

void ArclaPageHandler::OnSpacesPrefChanged() {
  const std::vector<arcla::Space> spaces = Spaces();
  if (!std::ranges::any_of(spaces, [&](const auto& sp) {
        return sp.id == Active();
      })) {
    // The space on screen was deleted (in another window): the first one.
    arcla::SetActiveSpace(WindowId(), spaces.front().id);
    AdoptTabs();
    SwitchSpace(spaces.front().id);
  }
  AdoptTabs();
  // A space's Profile changed, or a Profile was deleted, here or in another
  // window: its tabs follow.
  EnforceLogins();
  SendSpaces();
  SendPinnedRows();
  Repaint();
}

void ArclaPageHandler::SwitchSpace(const std::string& space_id) {
  const std::vector<arcla::Space> spaces = Spaces();
  if (!std::ranges::any_of(spaces,
                           [&](const auto& sp) { return sp.id == space_id; })) {
    return;
  }
  TabStripModel* model = browser_->GetTabStripModel();
  auto usable = [&](int i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    return i >= 0 && !model->IsTabPinned(i) &&
           !arcla::TabData::IsHolder(contents) &&
           SpaceOf(contents) == space_id;
  };
  // Already there, with one of its tabs on screen.
  if (space_id == Active() && model->active_index() >= 0 &&
      usable(model->active_index())) {
    return;
  }
  SetActive(space_id);
  // Its tab used last, or its first one, or a blank one.
  int target = -1;
  if (const auto last = last_tab_.find(space_id); last != last_tab_.end()) {
    if (tabs::TabInterface* tab = last->second.Get()) {
      const int i = model->GetIndexOfTab(tab);
      if (i >= 0 && usable(i)) {
        target = i;
      }
    }
  }
  for (int i = 0; target < 0 && i < model->count(); ++i) {
    if (usable(i) && !IsBlankNewTab(model->GetWebContentsAt(i))) {
      target = i;
    }
  }
  for (int i = 0; target < 0 && i < model->count(); ++i) {
    if (usable(i)) {
      target = i;
    }
  }
  if (target >= 0) {
    model->ActivateTabAt(target);
    return;
  }
  NavigateParams params(browser_, GURL(chrome::kChromeUIArclaBlankURL),
                        ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
  params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
  Navigate(&params);
}

void ArclaPageHandler::OnKey(arcla::Key key, int place) {
  const std::vector<arcla::Space> spaces = Spaces();
  const auto here = std::ranges::find_if(
      spaces, [&](const auto& sp) { return sp.id == Active(); });
  const int at = here == spaces.end()
                     ? 0
                     : static_cast<int>(here - spaces.begin());
  const int count = static_cast<int>(spaces.size());
  switch (key) {
    case arcla::Key::kNextSpace:
    case arcla::Key::kPreviousSpace: {
      // The next space, round the end (the Firefox build's stepSpace).
      const int step = key == arcla::Key::kNextSpace ? 1 : -1;
      SwitchSpace(spaces[(at + step + count) % count].id);
      break;
    }
    case arcla::Key::kSpace:
      if (place >= 0 && place < count) {
        SwitchSpace(spaces[place].id);
      }
      break;
    case arcla::Key::kPin: {
      // The tab on screen: a pinned row is unpinned, a loose tab pinned; a
      // tab in a folder leaves it (it is pinned there). A favorite stays.
      TabStripModel* model = browser_->GetTabStripModel();
      const int index = model->active_index();
      if (index < 0 || model->IsTabPinned(index)) {
        break;
      }
      const std::string id = IdOf(model->GetTabAtIndex(index));
      if (model->GetTabGroupForTab(index).has_value()) {
        RemoveFromFolder(id);
      } else {
        SetPinnedRow(id, !arcla::TabData::IsPinnedRow(
                             model->GetWebContentsAt(index)));
      }
      break;
    }
  }
}

void ArclaPageHandler::OnAction(const std::string& action) {
  TabStripModel* model = browser_->GetTabStripModel();
  tabs::TabInterface* tab = model->GetActiveTab();
  const std::string id = tab ? IdOf(tab) : std::string();
  if (action == "newFolder") {
    NewFolder();
  } else if (action == "newSplit") {
    NewSplit();
  } else if (action == "separateSplit") {
    SeparateSplit(id);
  } else if (action == "closeSplitPane") {
    CloseSplitPane();
  } else if (action == "splitStacked" || action == "splitSideBySide") {
    SetSplitStacked(action == "splitStacked");
  } else if (action == "resetTab") {
    GoHome(id);
  } else if (action == "pin") {
    OnKey(arcla::Key::kPin, 0);
  } else if (action == "archiveTab") {
    // Arc's Archive Tab: to the Archive, as Clear sends tabs there.
    ClearTabs({id});
  } else if (action == "importArc") {
    ImportFromArc();
  } else {
    // The rest the sidebar does, as for its own menu: newSpace, editSpace,
    // archive, downloads, boost, clear, collapseFolders, expandFolders,
    // mode:<mode>. A list opened in the sidebar shows it, when hidden.
    if (action == "archive" || action == "downloads") {
      BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
      if (view && view->arcla_sidebar_region() &&
          view->arcla_sidebar_region()->arcla_hidden()) {
        view->arcla_sidebar_region()->ArclaToggleHidden();
      }
    }
    page_->SidebarMenuChose(action);
  }
}

void ArclaPageHandler::AddSpace() {
  std::vector<arcla::Space> spaces = Spaces();
  // The first colour no space has yet (or round again).
  std::string color =
      arcla::kColours[spaces.size() % std::size(arcla::kColours)].id;
  for (const arcla::Colour& c : arcla::kColours) {
    if (!std::ranges::any_of(spaces,
                             [&](const auto& sp) { return sp.color == c.id; })) {
      color = c.id;
      break;
    }
  }
  arcla::Space space{.id = arcla::NewSpaceId(),
                     .name = "Space " + base::NumberToString(spaces.size() + 1),
                     .icon = "",
                     .color = color,
                     .mode = "auto",
                     .archive_after = 12};
  // A new space has the Profile of the space on screen (its logins,
  // favorites and history); the space's menu moves it to another.
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    space.logins = LoginsOfSpace(Active());
  }
  const std::string id = space.id;
  spaces.push_back(std::move(space));
  arcla::SaveSpaces(browser_->GetProfile()->GetPrefs(), spaces);
  SwitchSpace(id);
}

void ArclaPageHandler::UpdateSpace(arcla::mojom::SpacePtr changed) {
  std::vector<arcla::Space> spaces = Spaces();
  for (arcla::Space& space : spaces) {
    if (space.id != changed->id) {
      continue;
    }
    std::string name(base::TrimWhitespaceASCII(changed->name, base::TRIM_ALL));
    space.name = name.empty() ? "Space" : name;
    space.icon = std::string(base::TrimWhitespaceASCII(changed->icon, base::TRIM_ALL));
    space.color = arcla::ColourOf(changed->color).id;
    space.mode = changed->mode == "light" || changed->mode == "dark"
                     ? changed->mode
                     : "auto";
    if (arcla::IsArchiveHours(changed->archive_after)) {
      space.archive_after = changed->archive_after;
    }
    if (changed->ai.empty() || changed->ai == "none" ||
        arcla::AiProviderOf(changed->ai)) {
      space.ai = changed->ai;
    }
    space.history = changed->history == "own" ? "own" : "";
  }
  // (Checked again, names and icons clipped, as they are read back.)
  arcla::SaveSpaces(browser_->GetProfile()->GetPrefs(), spaces);
}

void ArclaPageHandler::DeleteSpace(const std::string& space_id) {
  // (Its Profile stays, with its logins: Delete unused Profiles in the
  // Profiles list deletes them. Nothing to ask.)
  DeleteSpaceNow(space_id);
}

void ArclaPageHandler::DeleteSpaceNow(const std::string& space_id) {
  std::vector<arcla::Space> spaces = Spaces();
  const auto it = std::ranges::find_if(
      spaces, [&](const auto& sp) { return sp.id == space_id; });
  if (spaces.size() < 2 || it == spaces.end()) {
    return;
  }
  // Its tabs are kept: they go to the space before it (after it, for the
  // first).
  const std::string heir =
      it == spaces.begin() ? spaces[1].id : std::prev(it)->id;
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = 0; i < model->count(); ++i) {
    if (SpaceOf(model->GetWebContentsAt(i)) == space_id) {
      MarkValue(i, arcla::kSpaceKey, heir);
    }
  }
  last_tab_.erase(space_id);
  const bool on_screen = Active() == space_id;
  if (on_screen) {
    arcla::SetActiveSpace(WindowId(), heir);
    // (Where a new window starts, and whose logins its first tab has.)
    browser_->GetProfile()->GetPrefs()->SetString(arcla::kActiveSpacePref,
                                                  heir);
  }
  spaces.erase(it);
  // (Saving tells every window, which opens the tabs it had of that space
  // again with their new space's logins: OnSpacesPrefChanged.)
  arcla::SaveSpaces(browser_->GetProfile()->GetPrefs(), spaces);
  if (on_screen) {
    SwitchSpace(heir);
  }
  EnforceLogins();
}

void ArclaPageHandler::MoveTabToSpaceOne(const std::string& tab_id,
                                      const std::string& space_id) {
  // As the Firefox build's moveToSpace: the tab leaves its folder and the
  // pinned rows and is the first tab under the other space's divider; the
  // window stays in its space (a tab of it comes on screen if the moved one
  // was).
  TabStripModel* model = browser_->GetTabStripModel();
  int index = IndexOf(tab_id);
  if (index < 0 || model->IsTabPinned(index) ||
      arcla::TabData::IsHolder(model->GetWebContentsAt(index)) ||
      SpaceOf(model->GetWebContentsAt(index)) == space_id ||
      !std::ranges::any_of(Spaces(), [&](const auto& sp) {
        return sp.id == space_id;
      })) {
    return;
  }
  const bool on_screen = index == model->active_index();
  const std::string here = Active();
  if (model->GetTabGroupForTab(index).has_value()) {
    model->RemoveFromGroup({index});
    index = IndexOf(tab_id);
  }
  MarkPinnedRow(index, false);
  MarkValue(index, arcla::kSpaceKey, space_id);
  const int to = TopIndex(space_id, index);
  if (to != index) {
    model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
  }
  if (on_screen) {
    SwitchSpace(here);
  } else {
    SendPinnedRows();
  }
}

// The mojom calls that move a tab: a tab in a split takes the split with it.
void ArclaPageHandler::SetPinnedRow(const std::string& tab_id, bool pinned) {
  const std::optional<HeldSplit> held = HoldSplit(tab_id);
  SetPinnedRowOne(tab_id, pinned);
  if (held) {
    Rejoin(*held);
  }
}

void ArclaPageHandler::MoveToNewFolder(const std::string& tab_id) {
  const std::optional<HeldSplit> held = HoldSplit(tab_id);
  MoveToNewFolderOne(tab_id);
  if (held) {
    Rejoin(*held);
  }
}

void ArclaPageHandler::MoveTab(const std::string& tab_id,
                               const std::string& place,
                               const std::string& folder,
                               const std::string& before) {
  // A favorite is never in a split: a split dragged to the favorites stays.
  if (place == "favorite" && IndexOf(tab_id) >= 0 &&
      browser_->GetTabStripModel()->GetSplitForTab(IndexOf(tab_id))) {
    return;
  }
  const std::optional<HeldSplit> held = HoldSplit(tab_id);
  // "Before" one of the split's other tabs is before the split.
  std::string at = before;
  if (held) {
    for (const tabs::TabHandle& handle : held->tabs) {
      if (handle != held->moved && handle.Get() && at == IdOf(handle.Get())) {
        at.clear();
      }
    }
  }
  MoveTabOne(tab_id, place, folder, at);
  if (held) {
    Rejoin(*held);
  }
}

void ArclaPageHandler::RemoveFromFolder(const std::string& tab_id) {
  const std::optional<HeldSplit> held = HoldSplit(tab_id);
  RemoveFromFolderOne(tab_id);
  if (held) {
    Rejoin(*held);
  }
}

void ArclaPageHandler::MoveTabToSpace(const std::string& tab_id,
                                      const std::string& space_id) {
  const std::optional<HeldSplit> held = HoldSplit(tab_id);
  MoveTabToSpaceOne(tab_id, space_id);
  if (held) {
    Rejoin(*held);
  }
}

ArclaPageHandler::HeldSplit::HeldSplit() = default;
ArclaPageHandler::HeldSplit::HeldSplit(const HeldSplit&) = default;
ArclaPageHandler::HeldSplit& ArclaPageHandler::HeldSplit::operator=(
    const HeldSplit&) = default;
ArclaPageHandler::HeldSplit::~HeldSplit() = default;

std::optional<ArclaPageHandler::HeldSplit> ArclaPageHandler::HoldSplit(
    const std::string& tab_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  const std::optional<split_tabs::SplitTabId> split =
      index < 0 ? std::nullopt : model->GetSplitForTab(index);
  if (!split) {
    return std::nullopt;
  }
  split_tabs::SplitTabData* data = model->GetSplitData(*split);
  const std::vector<tabs::TabInterface*> tabs = data->ListTabs();
  if (tabs.size() < 2u || tabs.size() > split_tabs::kMaxTabsInSplit) {
    return std::nullopt;
  }
  HeldSplit held;
  held.moved = model->GetTabAtIndex(index)->GetHandle();
  for (tabs::TabInterface* tab : tabs) {
    held.tabs.push_back(tab->GetHandle());
  }
  held.visual = *data->visual_data();
  model->RemoveSplit(*split);
  return held;
}

void ArclaPageHandler::TakeState(tabs::TabInterface* from,
                                 tabs::TabInterface* to) {
  TabStripModel* model = browser_->GetTabStripModel();
  const auto index = [&](tabs::TabInterface* tab) {
    return model->GetIndexOfTab(tab);
  };
  if (model->IsTabPinned(index(from)) != model->IsTabPinned(index(to))) {
    model->SetTabPinned(index(to), model->IsTabPinned(index(from)));
  }
  content::WebContents* contents = from->GetContents();
  MarkPinnedRow(index(to), arcla::TabData::IsPinnedRow(contents));
  MarkValue(index(to), arcla::kSpaceKey, SpaceOf(contents));
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(index(from));
  if (model->GetTabGroupForTab(index(to)) != group) {
    if (model->GetTabGroupForTab(index(to)).has_value()) {
      model->RemoveFromGroup({index(to)});
    }
    if (group) {
      model->AddToExistingGroup({index(to)}, *group, /*add_to_end=*/true);
    }
  }
}

void ArclaPageHandler::Rejoin(const HeldSplit& held) {
  TabStripModel* model = browser_->GetTabStripModel();
  tabs::TabInterface* moved = held.moved.Get();
  std::vector<tabs::TabInterface*> tabs;
  for (const tabs::TabHandle& handle : held.tabs) {
    tabs::TabInterface* tab = handle.Get();
    if (!tab || model->GetIndexOfTab(tab) < 0) {
      return;
    }
    tabs.push_back(tab);
  }
  const auto place = std::ranges::find(tabs, moved);
  if (!moved || place == tabs.end() || tabs.size() < 2u ||
      tabs.size() > split_tabs::kMaxTabsInSplit) {
    return;
  }
  const auto index = [&](tabs::TabInterface* tab) {
    return model->GetIndexOfTab(tab);
  };
  // The others take the moved one's state: favorite or not, pinned row or
  // not, its folder, its space.
  for (tabs::TabInterface* tab : tabs) {
    if (tab != moved) {
      TakeState(moved, tab);
    }
  }
  // Then each its place beside it: the ones before it right before it, the
  // ones after right after, in their order.
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(index(moved));
  const auto put = [&](tabs::TabInterface* tab, tabs::TabInterface* next_to,
                       bool before) {
    const int o = index(tab);
    const int at = index(next_to);
    int to = before ? at : at + 1;
    if (o < at) {
      --to;
    }
    if (to != o) {
      model->MoveWebContentsAt(o, to, /*select_after_move=*/false, group);
    }
  };
  const size_t k = static_cast<size_t>(place - tabs.begin());
  for (size_t j = k; j-- > 0;) {
    put(tabs[j], tabs[j + 1], /*before=*/true);
  }
  for (size_t j = k + 1; j < tabs.size(); ++j) {
    put(tabs[j], tabs[j - 1], /*before=*/false);
  }
  const int a = index(tabs.front());
  std::vector<int> indices;
  for (size_t j = 0; j < tabs.size(); ++j) {
    if (index(tabs[j]) != a + static_cast<int>(j)) {
      return;
    }
    indices.push_back(a + static_cast<int>(j));
  }
  model->AddToNewSplit(indices, held.visual,
                       split_tabs::SplitTabCreatedSource::kTabContextMenu);
  SendPinnedRows();
}

std::string ArclaPageHandler::PageHere(const std::string& tab_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  if (index < 0 ||
      !arcla::TabData::IsPlaceholder(model->GetWebContentsAt(index))) {
    return tab_id;
  }
  const std::string row =
      arcla::TabData::Get(model->GetWebContentsAt(index), arcla::kRowKey);
  ArclaWindows::BringHere(browser_, {model->GetWebContentsAt(index)});
  for (int i = 0; i < model->count(); ++i) {
    if (arcla::TabData::Get(model->GetWebContentsAt(i), arcla::kRowKey) ==
        row) {
      return IdOf(model->GetTabAtIndex(i));
    }
  }
  return tab_id;
}

void ArclaPageHandler::MakeSplit(const std::string& onto_id,
                                 const std::string& other_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  // (Each half's page here.)
  const std::string onto = PageHere(onto_id);
  const std::string other = PageHere(other_id);
  const int a = IndexOf(onto);
  const int b = IndexOf(other);
  // Two tabs, neither a favorite, a folder's holder, or in a split already.
  for (int i : {a, b}) {
    if (i < 0 || model->IsTabPinned(i) ||
        arcla::TabData::IsHolder(model->GetWebContentsAt(i)) ||
        model->GetSplitForTab(i).has_value()) {
      return;
    }
  }
  if (a == b) {
    return;
  }
  HeldSplit held;
  held.moved = model->GetTabAtIndex(a)->GetHandle();
  held.tabs = {held.moved, model->GetTabAtIndex(b)->GetHandle()};
  held.visual =
      split_tabs::SplitTabVisualData(split_tabs::SplitTabLayout::kSideBySide);
  Rejoin(held);
  if (tabs::TabInterface* tab = held.tabs[1].Get()) {
    model->ActivateTabAt(model->GetIndexOfTab(tab));
  }
}

void ArclaPageHandler::SeparateSplit(const std::string& tab_id) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  if (const std::optional<split_tabs::SplitTabId> split =
          model->GetSplitForTab(index)) {
    // A split of two comes apart; from one of three or four only this tab
    // comes out (Arc's Separate Page from Split View), right after it.
    if (model->GetSplitData(*split)->ListTabs().size() > 2u) {
      model->RemoveTabFromSplit(index);
    } else {
      model->RemoveSplit(*split);
    }
  }
  SendPinnedRows();
}

void ArclaPageHandler::CloseSplitPane() {
  TabStripModel* model = browser_->GetTabStripModel();
  const int active = model->active_index();
  if (active < 0 || !model->GetSplitForTab(active).has_value()) {
    return;
  }
  // The others stay a split while there are two or more (TabStripModel).
  model->CloseWebContentsAt(active, TabCloseTypes::CLOSE_USER_GESTURE |
                                        TabCloseTypes::CLOSE_CREATE_HISTORICAL_TAB);
}

void ArclaPageHandler::SetSplitStacked(bool stacked) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int active = model->active_index();
  const std::optional<split_tabs::SplitTabId> split =
      active < 0 ? std::nullopt : model->GetSplitForTab(active);
  if (!split) {
    return;
  }
  model->UpdateSplitLayout(*split, stacked
                                       ? split_tabs::SplitTabLayout::kStacked
                                       : split_tabs::SplitTabLayout::kSideBySide);
}

std::optional<ArclaPageHandler::PageDrop> ArclaPageHandler::PageDropAt(
    const std::string& tab_id,
    int32_t screen_x,
    int32_t screen_y) {
  TabStripModel* model = browser_->GetTabStripModel();
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  const int index = IndexOf(tab_id);
  if (!view || !view->multi_contents_view() || index < 0) {
    return std::nullopt;
  }
  // Over the page (not in full screen).
  MultiContentsView* pages = view->multi_contents_view();
  gfx::Point point(screen_x, screen_y);
  views::View::ConvertPointFromScreen(pages, &point);
  if (view->IsFullscreen() || !pages->GetLocalBounds().Contains(point)) {
    return std::nullopt;
  }
  tabs::TabInterface* dragged = model->GetTabAtIndex(index);
  tabs::TabInterface* partner = model->GetActiveTab();
  const auto refused = [&](tabs::TabInterface* tab) {
    const int i = tab ? model->GetIndexOfTab(tab) : TabStripModel::kNoTab;
    return i == TabStripModel::kNoTab || model->IsTabPinned(i) ||
           arcla::TabData::IsHolder(tab->GetContents()) ||
           !arcla::TabData::Get(tab->GetContents(), arcla::kGithubKey)
                .empty();
  };
  // Over a split of fewer than four (as in Arc) that the tab is not in: it
  // joins it, at its place among the panes there would be, along the
  // split's way.
  if (partner && partner != dragged && !dragged->IsSplit() &&
      partner->IsSplit() && !refused(dragged)) {
    const split_tabs::SplitTabId split = partner->GetSplit().value();
    split_tabs::SplitTabData* data = model->GetSplitData(split);
    const int count = static_cast<int>(data->ListTabs().size());
    if (count >= static_cast<int>(split_tabs::kMaxTabsInSplit)) {
      return std::nullopt;
    }
    const bool stacked = data->visual_data()->split_layout() ==
                         split_tabs::SplitTabLayout::kStacked;
    const int along = stacked ? point.y() : point.x();
    const int length = std::max(1, stacked ? pages->height() : pages->width());
    const int slot = std::clamp(along * (count + 1) / length, 0, count);
    return PageDrop{dragged, partner, slot, split};
  }
  if (partner == dragged) {
    partner = view->arcla_recent_tabs()
                  ? view->arcla_recent_tabs()->UsedLast(dragged)
                  : nullptr;
  }
  // Nothing for a favorite, half of a split or a folder's holder, either way.
  for (tabs::TabInterface* tab : {dragged, partner}) {
    const int i = tab ? model->GetIndexOfTab(tab) : TabStripModel::kNoTab;
    if (i == TabStripModel::kNoTab || model->IsTabPinned(i) ||
        arcla::TabData::IsHolder(tab->GetContents()) ||
        model->GetSplitForTab(i).has_value()) {
      return std::nullopt;
    }
  }
  if (partner == dragged) {
    return std::nullopt;
  }
  return PageDrop{dragged, partner, point.x() < pages->width() / 2 ? 0 : 1,
                  std::nullopt};
}

void ArclaPageHandler::DragOverPage(const std::string& tab_id,
                                    int32_t screen_x,
                                    int32_t screen_y,
                                    DragOverPageCallback callback) {
  const std::optional<PageDrop> drop = PageDropAt(tab_id, screen_x, screen_y);
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  ArclaSplitDropView* shown =
      view && view->multi_contents_view()
          ? view->multi_contents_view()->arcla_split_drop_view()
          : nullptr;
  if (!drop || !shown) {
    EndDragOverPage();
    std::move(callback).Run(false);
    return;
  }
  const ArclaWindowLook look =
      ArclaWindowLook::For(browser_, view->GetWidget());
  // Each pane there would be, named; the dragged tab's lit.
  std::vector<std::u16string> names;
  bool stacked = false;
  if (drop->join) {
    split_tabs::SplitTabData* data =
        browser_->GetTabStripModel()->GetSplitData(*drop->join);
    stacked = data->visual_data()->split_layout() ==
              split_tabs::SplitTabLayout::kStacked;
    for (tabs::TabInterface* tab : data->ListTabs()) {
      names.push_back(tab->GetContents()->GetTitle());
    }
    names.insert(names.begin() + drop->side,
                 drop->dragged->GetContents()->GetTitle());
  } else {
    names = {drop->partner->GetContents()->GetTitle(),
             drop->partner->GetContents()->GetTitle()};
    names[drop->side] = drop->dragged->GetContents()->GetTitle();
  }
  shown->Show(drop->side, names, stacked, look.accent, look.fg);
  std::move(callback).Run(true);
}

void ArclaPageHandler::DropOnPage(const std::string& dropped_id,
                                  int32_t screen_x,
                                  int32_t screen_y) {
  // (The pages of the tab dropped and of the one on screen here first.)
  const std::string tab_id = PageHere(dropped_id);
  if (tabs::TabInterface* shown =
          browser_->GetTabStripModel()->GetActiveTab()) {
    PageHere(IdOf(shown));
  }
  const std::optional<PageDrop> drop = PageDropAt(tab_id, screen_x, screen_y);
  EndDragOverPage();
  if (!drop) {
    return;
  }
  TabStripModel* model = browser_->GetTabStripModel();
  if (drop->join) {
    // It takes the split's state (pinned row, folder, space) and its place
    // among the panes; it is the one on screen.
    tabs::TabInterface* dragged = drop->dragged;
    TakeState(drop->partner, dragged);
    const int index = model->GetIndexOfTab(dragged);
    if (index == TabStripModel::kNoTab || dragged->IsSplit() ||
        !model->ContainsSplit(*drop->join)) {
      return;
    }
    model->AddTabToSplit(*drop->join, index, drop->side);
    model->ActivateTabAt(model->GetIndexOfTab(dragged));
    SendPinnedRows();
    return;
  }
  // In the place of the other tab's row, as a drop on that row.
  HeldSplit held;
  held.moved = drop->partner->GetHandle();
  held.tabs = drop->side == 1
                  ? std::vector<tabs::TabHandle>{drop->partner->GetHandle(),
                                                 drop->dragged->GetHandle()}
                  : std::vector<tabs::TabHandle>{drop->dragged->GetHandle(),
                                                 drop->partner->GetHandle()};
  held.visual =
      split_tabs::SplitTabVisualData(split_tabs::SplitTabLayout::kSideBySide);
  Rejoin(held);
  if (tabs::TabInterface* tab = drop->dragged.get()) {
    if (model->GetIndexOfTab(tab) != TabStripModel::kNoTab) {
      model->ActivateTabAt(model->GetIndexOfTab(tab));
    }
  }
}

void ArclaPageHandler::EndDragOverPage() {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (view && view->multi_contents_view()) {
    view->multi_contents_view()->arcla_split_drop_view()->Hide();
  }
}

int ArclaPageHandler::TopIndex(const std::string& space, int skip) {
  // Before the space's first tab below the line; with none, the first place
  // below the line. `skip` (a tab being moved) is left out, and the index
  // is where it is to end up.
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (i != skip && SpaceOf(contents) == space &&
        !arcla::TabData::IsPinnedRow(contents) &&
        !arcla::TabData::IsHolder(contents) &&
        !model->GetTabGroupForTab(i).has_value()) {
      return skip >= 0 && skip < i ? i - 1 : i;
    }
  }
  return FirstLooseIndex(model, skip);
}

std::optional<arcla::ArchiveEntry> ArclaPageHandler::EntryFor(
    content::WebContents* contents,
    const std::string& why) {
  content::NavigationController& controller = contents->GetController();
  const int current = controller.GetLastCommittedEntryIndex();
  content::NavigationEntry* on_screen = controller.GetLastCommittedEntry();
  if (!on_screen || !on_screen->GetURL().SchemeIsHTTPOrHTTPS()) {
    return std::nullopt;
  }
  arcla::ArchiveEntry entry;
  // Its history of web pages, without form contents (the page state).
  for (int i = 0; i < controller.GetEntryCount(); ++i) {
    content::NavigationEntry* nav = controller.GetEntryAtIndex(i);
    if (!nav->GetURL().SchemeIsHTTPOrHTTPS()) {
      continue;
    }
    if (i == current) {
      entry.index = static_cast<int>(entry.history.size());
    }
    const sessions::SerializedNavigationEntry serialized =
        sessions::ContentSerializedNavigationBuilder::FromNavigationEntry(
            static_cast<int>(entry.history.size()), nav,
            sessions::ContentSerializedNavigationBuilder::EXCLUDE_PAGE_STATE);
    base::Pickle pickle;
    serialized.WriteToPickle(64 * 1024, &pickle);
    entry.history.push_back(base::Base64Encode(pickle));
  }
  // At most kMaxHistory, kept round the page on screen.
  while (entry.history.size() > arcla::Archive::kMaxHistory) {
    if (entry.index > 0) {
      entry.history.erase(entry.history.begin());
      --entry.index;
    } else {
      entry.history.pop_back();
    }
  }
  entry.id = arcla::Archive::NewId();
  entry.why = why;
  entry.at = arcla::Now();
  entry.url = on_screen->GetURL().spec();
  // The page's own title: a tab restored but not loaded yet has only that
  // (the tab's title would be its address).
  entry.title = base::UTF16ToUTF8(on_screen->GetTitle().empty()
                                      ? contents->GetTitle()
                                      : on_screen->GetTitle());
  entry.space = SpaceOf(contents);
  for (const arcla::Space& space : Spaces()) {
    if (space.id == entry.space) {
      entry.space_name = space.name;
    }
  }
  return entry;
}

void ArclaPageHandler::ArchiveTabs(const std::vector<tabs::TabHandle>& tabs,
                                   const std::string& why) {
  TabStripModel* model = browser_->GetTabStripModel();
  if (archive_) {
    std::vector<arcla::ArchiveEntry> entries;
    for (const tabs::TabHandle& handle : tabs) {
      if (tabs::TabInterface* tab = handle.Get()) {
        // (A placeholder's row is archived with its page's history.)
        content::WebContents* page = ArclaWindows::PageOf(tab->GetContents());
        if (std::optional<arcla::ArchiveEntry> entry =
                EntryFor(page ? page : tab->GetContents(), why)) {
          entries.push_back(std::move(*entry));
        }
      }
    }
    archive_->Add(std::move(entries));
  }
  // Closed as they are (they are in the Archive, not Recently Closed).
  for (const tabs::TabHandle& handle : tabs) {
    if (tabs::TabInterface* tab = handle.Get()) {
      const int index = model->GetIndexOfTab(tab);
      if (index != TabStripModel::kNoTab) {
        model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_NONE);
      }
    }
  }
}

void ArclaPageHandler::ArchiveDue() {
  if (!archive_ || !archive_->loaded()) {
    return;
  }
  const base::Time now = arcla::Now();
  const std::vector<arcla::Space> spaces = Spaces();
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<tabs::TabHandle> due;
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    // What always stays: favorites (above), pinned rows, folders, the tab on
    // screen, a tab playing sound, a page that asks before it is left, and
    // what is no web page (Settings, a new tab).
    // (A placeholder is not counted: the window with its page decides.)
    if (i == model->active_index() || arcla::TabData::IsPinnedRow(contents) ||
        arcla::TabData::IsHolder(contents) ||
        arcla::TabData::IsPlaceholder(contents) ||
        model->GetTabGroupForTab(i).has_value() ||
        contents->IsCurrentlyAudible() ||
        contents->NeedToFireBeforeUnloadOrUnloadEvents()) {
      continue;
    }
    content::NavigationEntry* entry =
        contents->GetController().GetLastCommittedEntry();
    const GURL url = entry ? entry->GetURL() : contents->GetVisibleURL();
    if (!url.SchemeIsHTTPOrHTTPS()) {
      continue;
    }
    int hours = 12;
    const std::string space = SpaceOf(contents);
    for (const arcla::Space& sp : spaces) {
      if (sp.id == space) {
        hours = sp.archive_after;
      }
    }
    // Counted from the last moment it was on screen (kept with the session,
    // so the clock runs while the browser is closed).
    const base::Time last = contents->GetLastActiveTime();
    if (!last.is_null() && now - last >= base::Hours(hours)) {
      due.push_back(model->GetTabAtIndex(i)->GetHandle());
    }
  }
  ArchiveTabs(due, "auto");
}

void ArclaPageHandler::SendArchive() {
  if (!archive_) {
    return;
  }
  std::vector<arcla::mojom::ArchivedTabPtr> list;
  for (const arcla::ArchiveEntry& e : archive_->entries()) {
    list.push_back(arcla::mojom::ArchivedTab::New(
        e.id, e.title, GURL(e.url), e.space, e.space_name,
        e.at.InMillisecondsFSinceUnixEpoch(), e.why));
  }
  page_->ArchiveChanged(std::move(list));
}

void ArclaPageHandler::OnArchiveChanged() {
  SendArchive();
}

void ArclaPageHandler::OnResume() {
  archive_soon_.Start(
      FROM_HERE, base::Minutes(1),
      base::BindOnce(&ArclaPageHandler::ArchiveDue, base::Unretained(this)));
}

void ArclaPageHandler::ClearTabs(const std::vector<std::string>& tab_ids) {
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<tabs::TabHandle> tabs;
  for (const std::string& id : tab_ids) {
    const int index = IndexOf(id);
    if (index >= 0 && !model->IsTabPinned(index)) {
      tabs.push_back(model->GetTabAtIndex(index)->GetHandle());
    }
  }
  ArchiveTabs(tabs, "clear");
}

void ArclaPageHandler::OpenArchived(const std::string& id) {
  if (!archive_) {
    return;
  }
  std::optional<arcla::ArchiveEntry> entry = archive_->Take(id);
  if (!entry) {
    return;
  }
  std::vector<sessions::SerializedNavigationEntry> navs;
  int selected = 0;
  for (size_t i = 0; i < entry->history.size(); ++i) {
    std::string bytes;
    if (!base::Base64Decode(entry->history[i], &bytes)) {
      continue;
    }
    base::Pickle pickle =
        base::Pickle::WithUnownedBuffer(base::as_byte_span(bytes));
    base::PickleIterator it(pickle);
    sessions::SerializedNavigationEntry nav;
    if (!nav.ReadFromPickle(&it)) {
      continue;
    }
    if (static_cast<int>(i) <= entry->index) {
      selected = static_cast<int>(navs.size());
    }
    nav.set_index(static_cast<int>(navs.size()));
    navs.push_back(std::move(nav));
  }
  const std::string space = Active();
  TabStripModel* model = browser_->GetTabStripModel();
  if (navs.empty()) {
    // Its history could not be read: the page alone.
    NavigateParams params(browser_, GURL(entry->url),
                          ui::PAGE_TRANSITION_AUTO_BOOKMARK);
    params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
    Navigate(&params);
    return;
  }
  content::WebContents* contents = chrome::AddRestoredTab(
      browser_, navs, TopIndex(space, -1), selected,
      /*extension_app_id=*/std::string(), /*group=*/std::nullopt,
      /*select=*/true, /*pin=*/false, base::TimeTicks::Now(),
      base::Time::Now(), /*storage_namespace=*/nullptr,
      sessions::SerializedUserAgentOverride(),
      // (Its space, so that it is made with that space's logins.)
      /*extra_data=*/{{arcla::kSpaceKey, space}},
      /*from_session_restore=*/false, /*is_active_browser=*/std::nullopt);
  const int index = contents ? model->GetIndexOfWebContents(contents) : -1;
  if (index >= 0) {
    MarkValue(index, arcla::kSpaceKey, space);
    SendPinnedRows();
  }
}

void ArclaPageHandler::RemoveArchived(const std::string& id) {
  if (archive_) {
    archive_->Remove(id);
  }
}

void ArclaPageHandler::OpenDownload(uint32_t id) {
  if (downloads_->Open(id)) {
    chrome::ExecuteCommand(browser_, IDC_SHOW_DOWNLOADS);
  }
}

void ArclaPageHandler::DownloadsShown() {
  downloads_->CheckFiles();
}

void ArclaPageHandler::ShowDownload(uint32_t id) {
  downloads_->Show(id);
}

void ArclaPageHandler::DragDownload(uint32_t id) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (view && view->GetWidget()) {
    downloads_->Drag(id, view->GetWidget()->GetNativeView());
  }
}

void ArclaPageHandler::OnTabGroupChanged(const TabGroupChange& change) {
  SendPinnedRows();
}

void ArclaPageHandler::DidStartLoading() {
  Send();
}

void ArclaPageHandler::DidStopLoading() {
  Send();
}

void ArclaPageHandler::DidStartNavigation(content::NavigationHandle* handle) {
  if (handle->IsInPrimaryMainFrame()) {
    Send();
  }
}

void ArclaPageHandler::DidFinishNavigation(content::NavigationHandle* handle) {
  if (handle->IsInPrimaryMainFrame()) {
    Send();
    if (handle->HasCommitted() && !handle->IsSameDocument()) {
      // Another page: Zap was for the one before. A page taken from the
      // back-forward cache gets its site's Boosts as they are now.
      OnZapEnded(false);
      arcla_boosts::Refresh(handle->GetWebContents());
      SendBoost();
    }
  }
}

void ArclaPageHandler::NavigationEntriesDeleted() {
  Send();
}

void ArclaPageHandler::DidChangeVisibleSecurityState() {
  Send();
}

void ArclaPageHandler::OnWebContentsFocused(
    content::RenderWidgetHost* render_widget_host) {
  page_->PageFocused();
}

void ArclaPageHandler::Follow() {
  ArclaPeekView* peek = ArclaPeekView::For(browser_);
  Observe(peek && peek->IsOpen()
              ? peek->contents()
              : browser_->GetTabStripModel()->GetActiveWebContents());
  // Zap was for the page that was on screen.
  if (zap_ && zap_->contents() != web_contents()) {
    OnZapEnded(false);
  }
  Send();
  SendBoost();
}

void ArclaPageHandler::OnPeekChanged() {
  Follow();
  ArclaPeekView* peek = ArclaPeekView::For(browser_);
  tabs::TabInterface* over = peek && peek->IsOpen() ? peek->over() : nullptr;
  page_->PeekChanged(over ? IdOf(over) : std::string());
}

void ArclaPageHandler::AdoptPeek(std::unique_ptr<content::WebContents> contents,
                                 tabs::TabInterface* over,
                                 bool split) {
  // The page was not a tab while its history was made: the session is given
  // all of it once it is one.
  content::WebContents* adopted = contents.get();
  absl::Cleanup saved = [this, adopted] {
    TabStripModel* strip = browser_->GetTabStripModel();
    const int at = strip->GetIndexOfWebContents(adopted);
    SessionService* session =
        SessionServiceFactory::GetForProfile(browser_->GetProfile());
    if (session && at != TabStripModel::kNoTab) {
      session->TabRestored(adopted, strip->IsTabPinned(at));
    }
  };
  TabStripModel* model = browser_->GetTabStripModel();
  const int at = over ? model->GetIndexOfTab(over) : TabStripModel::kNoTab;
  const std::string space = Active();
  // A favorite's (or with the tab gone): the first tab below the line.
  if (at == TabStripModel::kNoTab || model->IsTabPinned(at)) {
    const int index = TopIndex(space, -1);
    model->InsertWebContentsAt(index, std::move(contents),
                               AddTabTypes::ADD_ACTIVE);
    MarkValue(index, arcla::kSpaceKey, space);
    SendPinnedRows();
    return;
  }
  // Right under the tab it was over (after its split, if it is in one), in
  // its folder, pinned or not as it is.
  content::WebContents* over_contents = over->GetContents();
  const std::optional<split_tabs::SplitTabId> over_split = over->GetSplit();
  int index = at + 1;
  while (over_split && index < model->count() &&
         model->GetTabAtIndex(index)->GetSplit() == over_split) {
    ++index;
  }
  content::WebContents* raw = contents.get();
  model->InsertWebContentsAt(index, std::move(contents),
                             split ? AddTabTypes::ADD_NONE
                                   : AddTabTypes::ADD_ACTIVE,
                             model->GetTabGroupForTab(at));
  MarkPinnedRow(index, arcla::TabData::IsPinnedRow(over_contents));
  MarkValue(index, arcla::kSpaceKey, SpaceOf(over_contents));
  const int kept = model->GetIndexOfWebContents(raw);
  if (split && !over_split && kept != TabStripModel::kNoTab) {
    // The tab it was over on the left, the Peek's page on the right.
    HeldSplit held;
    held.moved = over->GetHandle();
    held.tabs = {held.moved, model->GetTabAtIndex(kept)->GetHandle()};
    Rejoin(held);
    const int now = model->GetIndexOfWebContents(raw);
    if (now != TabStripModel::kNoTab) {
      model->ActivateTabAt(now);
    }
    return;
  }
  if (split && kept != TabStripModel::kNoTab) {
    model->ActivateTabAt(kept);
  }
  SendPinnedRows();
}

void ArclaPageHandler::Send() {
  auto state = arcla::mojom::PageState::New();
  if (content::WebContents* contents = web_contents()) {
    state->url = contents->GetVisibleURL();
    state->site = base::UTF16ToUTF8(url_formatter::IDNToUnicode(
        url::Origin::Create(state->url).host()));
    state->can_go_back = contents->GetController().CanGoBack();
    state->can_go_forward = contents->GetController().CanGoForward();
    state->loading = contents->IsLoading();
    const security_state::SecurityLevel level =
        chrome_security_state::GetSecurityLevel(contents);
    state->not_secure = level == security_state::WARNING ||
                        level == security_state::DANGEROUS;
  }
  page_->PageStateChanged(std::move(state));
  // (A button's icon and badge can be the page's own.)
  SendExtensions();
}

void ArclaPageHandler::SendExtensions() {
  std::vector<arcla::mojom::ExtensionButtonPtr> buttons;
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  ToolbarActionsModel* actions =
      ToolbarActionsModel::Get(browser_->GetProfile());
  ExtensionsToolbarDesktop* container =
      view && view->toolbar() ? view->toolbar()->arcla_extensions_container()
                              : nullptr;
  content::WebContents* contents = web_contents();
  if (actions && container && view->GetColorProvider() &&
      actions->actions_initialized()) {
    for (const ToolbarActionsModel::ActionId& id :
         actions->pinned_action_ids()) {
      ToolbarActionView* action_view = container->GetViewForId(id);
      ToolbarActionViewModel* action =
          action_view ? action_view->view_model() : nullptr;
      if (!action) {
        continue;
      }
      // Drawn at twice the size, for a Retina screen.
      const gfx::ImageSkia image =
          action->GetIcon(contents, gfx::Size(16, 16))
              .Rasterize(view->GetColorProvider());
      if (image.isNull()) {
        continue;
      }
      auto button = arcla::mojom::ExtensionButton::New();
      button->id = id;
      button->name = base::UTF16ToUTF8(action->GetActionName());
      button->icon =
          webui::GetBitmapDataUrl(image.GetRepresentation(2.0f).GetBitmap());
      buttons.push_back(std::move(button));
    }
  }
  if (buttons == extensions_sent_) {
    return;
  }
  extensions_sent_.clear();
  for (const auto& button : buttons) {
    extensions_sent_.push_back(button.Clone());
  }
  page_->ExtensionsChanged(std::move(buttons));
}

void ArclaPageHandler::CopyLink() {
  if (BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_)) {
    arcla_keys::CopyLink(view);
  }
}

void ArclaPageHandler::HistoryIcon(const GURL& page,
                                   HistoryIconCallback callback) {
  favicon::FaviconService* const favicons =
      page.SchemeIsHTTPOrHTTPS() && !browser_->GetProfile()->IsOffTheRecord()
          ? FaviconServiceFactory::GetForProfile(
                browser_->GetProfile(), ServiceAccessType::EXPLICIT_ACCESS)
          : nullptr;
  if (!favicons) {
    std::move(callback).Run(std::string());
    return;
  }
  favicons->GetFaviconImageForPageURL(
      page,
      base::BindOnce(
          [](HistoryIconCallback callback,
             const favicon_base::FaviconImageResult& result) {
            const gfx::ImageSkia* const image =
                result.image.IsEmpty() ? nullptr : result.image.ToImageSkia();
            std::move(callback).Run(
                image ? webui::GetBitmapDataUrl(
                            image->GetRepresentation(2.0f).GetBitmap())
                      : std::string());
          },
          std::move(callback)),
      &history_icons_);
}

void ArclaPageHandler::RunExtension(const std::string& id,
                                    int32_t x,
                                    int32_t y,
                                    int32_t width,
                                    int32_t height) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (!view || !view->arcla_sidebar_region() || !view->toolbar()) {
    return;
  }
  ExtensionsToolbarDesktop* container =
      view->toolbar()->arcla_extensions_container();
  ToolbarActionsModel* actions =
      ToolbarActionsModel::Get(browser_->GetProfile());
  // Only a pinned one, as the pill shows.
  if (!container || !actions || !actions->IsActionPinned(id)) {
    return;
  }
  ToolbarActionView* action_view = container->GetViewForId(id);
  ToolbarActionViewModel* action =
      action_view ? action_view->view_model() : nullptr;
  if (!action) {
    return;
  }
  container->ArclaSetPopupAnchor(
      view->arcla_sidebar_region()->ArclaPopupAnchorAt(
          gfx::Rect(x, y, width, height)));
  action->ExecuteUserAction(
      ToolbarActionViewModel::InvocationSource::kToolbarButton);
}

void ArclaPageHandler::OnToolbarActionAdded(
    const ToolbarActionsModel::ActionId& id) {
  SendExtensions();
}

void ArclaPageHandler::OnToolbarActionRemoved(
    const ToolbarActionsModel::ActionId& id) {
  SendExtensions();
}

void ArclaPageHandler::OnToolbarActionUpdated(
    const ToolbarActionsModel::ActionId& id) {
  SendExtensions();
}

void ArclaPageHandler::OnToolbarModelInitialized() {
  SendExtensions();
}

void ArclaPageHandler::OnToolbarPinnedActionsChanged() {
  // (After the toolbar's own container, which makes the action's model.)
  base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE, base::BindOnce(&ArclaPageHandler::SendExtensions,
                                weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnToolbarActionsModelShutdown() {
  extensions_observation_.Reset();
}

void ArclaPageHandler::SendMiniPlayer() {
  const std::optional<ArclaMiniPlayer::State> state =
      mini_player_ ? mini_player_->GetState() : std::nullopt;
  TabStripModel* model = browser_->GetTabStripModel();
  const int index =
      state ? model->GetIndexOfWebContents(state->contents) : -1;
  if (index < 0) {
    page_->MiniPlayerChanged(nullptr);
    return;
  }
  content::WebContents* contents = state->contents;
  auto player = arcla::mojom::MiniPlayer::New();
  player->tab_id = IdOf(model->GetTabAtIndex(index));
  player->title = base::UTF16ToUTF8(
      state->title.empty() ? contents->GetTitle() : state->title);
  const GURL url = contents->GetVisibleURL();
  std::string site(url.host());
  if (site.starts_with("www.")) {
    site = site.substr(4);
  }
  player->sub = base::UTF16ToUTF8(state->artist);
  if (!site.empty()) {
    player->sub += (player->sub.empty() ? "" : " \u00B7 ") + site;
  }
  player->playing = state->playing;
  player->has_previous = state->has_previous;
  player->has_next = state->has_next;
  player->muted = contents->IsAudioMuted();
  player->art = state->art;
  // The tab's icon as the browser keeps it, without asking any server.
  player->icon =
      GURL("chrome://favicon2/?size=16&scaleFactor=2x&pageUrl=" +
           base::EscapeQueryParamValue(url.spec(), /*use_plus=*/false) +
           "&allowGoogleServerFallback=0");
  page_->MiniPlayerChanged(std::move(player));
}

void ArclaPageHandler::MiniPlayerAct(const std::string& what) {
  const std::optional<ArclaMiniPlayer::State> state =
      mini_player_ ? mini_player_->GetState() : std::nullopt;
  TabStripModel* model = browser_->GetTabStripModel();
  const int index =
      state ? model->GetIndexOfWebContents(state->contents) : -1;
  if (index < 0) {
    return;
  }
  if (what == "mute") {
    SetTabMuted(IdOf(model->GetTabAtIndex(index)),
                !state->contents->IsAudioMuted());
  } else if (what == "go") {
    model->ActivateTabAt(index);
  } else {
    mini_player_->Act(what);
  }
}
