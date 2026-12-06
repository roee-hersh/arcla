// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"

#include <utility>

#include <algorithm>
#include <cstdlib>
#include <optional>

#include "base/functional/bind.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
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
#include "chrome/browser/arcla/tab_data.h"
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
#include "chrome/browser/ui/toolbar/toolbar_actions_model.h"
#include "chrome/browser/ui/views/extensions/extensions_toolbar_button.h"
#include "chrome/browser/ui/views/toolbar/app_menu.h"
#include "chrome/browser/ui/views/toolbar/toolbar_view.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_command_bar.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/vertical_tab_strip_region_view.h"
#include "components/omnibox/browser/autocomplete_classifier.h"
#include "components/omnibox/browser/autocomplete_match.h"
#include "components/security_state/core/security_state.h"
#include "components/url_formatter/url_formatter.h"
#include "content/public/browser/navigation_controller.h"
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
  Follow();
  SendPinnedRows();
  // The command bar's page loads now, so it opens at once the first time.
  if (BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_)) {
    view->arcla_command_bar();
    // A window opens with its sidebar, whatever the last one ended on.
    if (view->arcla_sidebar_region() &&
        view->arcla_sidebar_region()->arcla_hidden()) {
      view->arcla_sidebar_region()->ArclaToggleHidden();
    }
  }
}

ArclaPageHandler::~ArclaPageHandler() {
  menu_runner_.reset();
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

void ArclaPageHandler::EditAddress() {
  if (BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_)) {
    if (ArclaCommandBar* bar = view->arcla_command_bar()) {
      bar->ShowForActiveTab();
    }
  }
}

void ArclaPageHandler::ResizeSidebar(int32_t amount, bool done) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (view && view->arcla_sidebar_region()) {
    view->arcla_sidebar_region()->OnResize(amount, done);
  }
}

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
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetWebContentsAt(index);
  arcla::TabData::Set(contents, key, on ? "1" : "");
  SessionService* session =
      SessionServiceFactory::GetForProfile(browser_->GetProfile());
  const SessionID window_id =
      sessions::SessionTabHelper::IdForWindowContainingTab(contents);
  const SessionID tab_id = sessions::SessionTabHelper::IdForTab(contents);
  if (session && window_id.is_valid() && tab_id.is_valid()) {
    session->AddTabExtraData(window_id, tab_id, key, on ? "1" : "");
  }
}

void ArclaPageHandler::SetPinnedRow(const std::string& tab_id, bool pinned) {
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
  menu_model_->AddItem(kFavorite, favorite ? u"Remove from Favorites"
                                           : u"Add to Favorites");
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

void ArclaPageHandler::ExecuteCommand(int command_id, int event_flags) {
  tabs::TabInterface* tab = menu_tab_.Get();
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = tab ? model->GetIndexOfTab(tab) : -1;
  if (index < 0) {
    return;
  }
  const std::string id = IdOf(tab);
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(index);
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
    case kReload:
      tab->GetContents()->GetController().Reload(content::ReloadType::NORMAL,
                                                 /*check_for_repost=*/true);
      break;
    case kClose:
      model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_USER_GESTURE);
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
      if (group) {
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
      // The folder and everything in it.
      if (group) {
        std::vector<tabs::TabInterface*> tabs;
        for (int i : FolderTabs(model, *group)) {
          tabs.push_back(model->GetTabAtIndex(i));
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

void ArclaPageHandler::MoveToNewFolder(const std::string& tab_id) {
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

void ArclaPageHandler::MoveTab(const std::string& tab_id,
                               const std::string& place,
                               const std::string& folder,
                               const std::string& before) {
  TabStripModel* model = browser_->GetTabStripModel();
  int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  if (arcla::TabData::IsHolder(model->GetWebContentsAt(index))) {
    // A folder (given by its holder) moves as a whole, above the divider.
    if (place == "pinned") {
      MoveFolder(index, before.empty() ? -1 : IndexOf(before));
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
      if (*other == *group) {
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
  SendPinnedRows();
}

void ArclaPageHandler::RemoveFromFolder(const std::string& tab_id) {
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
        IsBlankNewTab(contents) && !model->IsTabPinned(i) &&
        !model->GetTabGroupForTab(i).has_value() &&
        !arcla::TabData::IsPinnedRow(contents) &&
        !arcla::TabData::IsHolder(contents)) {
      model->CloseWebContentsAt(i, TabCloseTypes::CLOSE_NONE);
    }
  }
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

void ArclaPageHandler::SendPinnedRows() {
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<std::string> pinned;
  std::vector<std::string> holders;
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsPinnedRow(contents)) {
      pinned.push_back(IdOf(model->GetTabAtIndex(i)));
    }
    if (arcla::TabData::IsHolder(contents)) {
      holders.push_back(IdOf(model->GetTabAtIndex(i)));
    }
  }
  page_->TabMarksChanged(std::move(pinned), std::move(holders));
}

void ArclaPageHandler::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (selection.active_tab_changed()) {
    Follow();
  }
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
  }
}

void ArclaPageHandler::NavigationEntriesDeleted() {
  Send();
}

void ArclaPageHandler::DidChangeVisibleSecurityState() {
  Send();
}

void ArclaPageHandler::Follow() {
  Observe(browser_->GetTabStripModel()->GetActiveWebContents());
  Send();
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
}
