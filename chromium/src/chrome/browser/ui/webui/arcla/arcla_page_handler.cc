// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"

#include <utility>

#include "base/strings/utf_string_conversions.h"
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
}

ArclaPageHandler::~ArclaPageHandler() {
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

void ArclaPageHandler::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (selection.active_tab_changed()) {
    Follow();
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
