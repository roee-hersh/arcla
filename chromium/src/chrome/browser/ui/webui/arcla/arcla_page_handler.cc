// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"

#include <utility>

#include "base/strings/string_number_conversions.h"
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
#include "chrome/browser/ui/tabs/tab_strip_model.h"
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
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetWebContentsAt(index);
  arcla::TabData::Set(contents, arcla::kPinnedKey, pinned ? "1" : "");
  SessionService* session =
      SessionServiceFactory::GetForProfile(browser_->GetProfile());
  const SessionID window_id =
      sessions::SessionTabHelper::IdForWindowContainingTab(contents);
  const SessionID tab_id = sessions::SessionTabHelper::IdForTab(contents);
  if (session && window_id.is_valid() && tab_id.is_valid()) {
    session->AddTabExtraData(window_id, tab_id, arcla::kPinnedKey,
                             pinned ? "1" : "");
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
// The tab menu's commands, as the Firefox build's (arcla-ctx-*) and the few of
// the browser's own a tab's menu needs.
enum TabMenuCommand {
  kFavorite = 1,
  kPin,
  kReload,
  kClose,
};
}  // namespace

void ArclaPageHandler::ShowTabMenu(const std::string& tab_id,
                                   int32_t x,
                                   int32_t y) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = IndexOf(tab_id);
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  if (index < 0 || !view || !view->arcla_sidebar_region()) {
    return;
  }
  menu_tab_ = model->GetTabAtIndex(index)->GetHandle();
  const bool favorite = model->IsTabPinned(index);
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  menu_model_->AddItem(kFavorite, favorite ? u"Remove from Favorites"
                                           : u"Add to Favorites");
  if (!favorite && !model->GetTabGroupForTab(index).has_value()) {
    menu_model_->AddItem(
        kPin, arcla::TabData::IsPinnedRow(model->GetWebContentsAt(index))
                  ? u"Unpin"
                  : u"Pin");
  }
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kReload, u"Reload");
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kClose, u"Close Tab");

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
  const std::string id = base::NumberToString(menu_tab_.raw_value());
  switch (command_id) {
    case kFavorite:
      SetFavorite(id, !model->IsTabPinned(index));
      break;
    case kPin:
      SetPinnedRow(id, !arcla::TabData::IsPinnedRow(tab->GetContents()));
      break;
    case kReload:
      tab->GetContents()->GetController().Reload(content::ReloadType::NORMAL,
                                                 /*check_for_repost=*/true);
      break;
    case kClose:
      model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_USER_GESTURE);
      break;
  }
}

void ArclaPageHandler::SendPinnedRows() {
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<std::string> ids;
  for (int i = model->IndexOfFirstNonPinnedTab(); i < model->count(); ++i) {
    if (arcla::TabData::IsPinnedRow(model->GetWebContentsAt(i))) {
      ids.push_back(base::NumberToString(
          model->GetTabAtIndex(i)->GetHandle().raw_value()));
    }
  }
  page_->PinnedRowsChanged(std::move(ids));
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
