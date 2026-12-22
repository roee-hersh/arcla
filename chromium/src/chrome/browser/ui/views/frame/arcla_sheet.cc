// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_sheet.h"

#include <utility>

#include "build/build_config.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_web_contents_delegate/browser_web_contents_delegate.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/webui_url_constants.h"
#include "content/public/browser/web_contents.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/compositor/layer.h"
#include "ui/views/controls/webview/web_contents_set_background_color.h"
#include "url/gurl.h"

ArclaSheet::Content::Content() = default;
ArclaSheet::Content::Content(const Content&) = default;
ArclaSheet::Content::Content(Content&&) = default;
ArclaSheet::Content& ArclaSheet::Content::operator=(const Content&) = default;
ArclaSheet::Content& ArclaSheet::Content::operator=(Content&&) = default;
ArclaSheet::Content::~Content() = default;

ArclaSheet::ArclaSheet(BrowserView* browser_view)
    : views::WebView(browser_view->browser()->GetProfile()),
      browser_view_(browser_view) {
  content::WebContents* contents = GetWebContents();
  webui::SetBrowserWindowInterface(contents, browser_view->browser());
  contents->SetDelegate(this);
  // The page dims the window and draws the card; the window shows through.
  views::WebContentsSetBackgroundColor::CreateForWebContentsWithColor(
      contents, SK_ColorTRANSPARENT);
  SetPaintToLayer();
  layer()->SetFillsBoundsOpaquely(false);
  SetProperty(views::kViewIgnoredByLayoutKey, true);
  SetVisible(false);
  LoadInitialURL(GURL(chrome::kChromeUIArclaSheetURL));
  contents->WasHidden();
}

ArclaSheet::~ArclaSheet() {
  if (client_) {
    std::exchange(client_, nullptr)->SheetDestroying();
  }
}

void ArclaSheet::Show(Content content, Chosen chosen) {
  content_ = std::move(content);
  chosen_ = std::move(chosen);
  shortcuts_open_ = false;
  Reveal();
  if (client_) {
    client_->ShowSheet(*content_);
  }
}

void ArclaSheet::ShowShortcuts() {
  // (Not over a sheet that waits for an answer.)
  if (content_) {
    return;
  }
  shortcuts_open_ = true;
  Reveal();
  if (client_) {
    client_->ShowShortcuts();
  }
}

void ArclaSheet::Reveal() {
  if (!observation_.IsObserving()) {
    // The sheet covers the window, whatever its size becomes.
    observation_.Observe(parent());
  }
  if (parent()->children().back() != this) {
    parent()->ReorderChildView(this, parent()->children().size());
  }
  SetBoundsRect(parent()->GetLocalBounds());
  SetVisible(true);
  GetWebContents()->WasShown();
  RequestFocus();
}

void ArclaSheet::Close() {
  if (!GetVisible()) {
    return;
  }
  const bool had_focus = HasFocus();
  content_.reset();
  chosen_.Reset();
  shortcuts_open_ = false;
  if (client_) {
    // Nothing of this sheet is left in the page for the next one to open on.
    client_->ShowSheet(Content());
  }
  // The page has the keyboard before this hides: hiding the view that has
  // it would move it on as Tab does, to the page's first link (a site's
  // "Skip to content" then shows).
  if (had_focus) {
    if (content::WebContents* page = browser_view_->GetActiveWebContents()) {
      page->Focus();
    }
  }
  SetVisible(false);
  GetWebContents()->WasHidden();
}

void ArclaSheet::Choose(const std::string& id,
                        std::vector<std::string> picked) {
  if (!content_ || !GetVisible()) {
    return;
  }
  // Only the tick boxes this sheet has.
  std::erase_if(picked, [this](const std::string& pick) {
    return pick.empty() ||
           !std::ranges::contains(content_->items, pick, &Item::pick);
  });
  picked_ = std::move(picked);
  std::string chosen = id;
  if (chosen.empty()) {
    // Esc.
    if (content_->busy || content_->percent >= 0) {
      return;
    }
    chosen = content_->cancel;
    if (chosen.empty()) {
      Close();
      return;
    }
  } else if (!std::ranges::contains(content_->buttons, chosen, &Button::id)) {
    return;
  }
  if (chosen_) {
    // (The callback may show another sheet, or close this one.)
    Chosen run = chosen_;
    run.Run(chosen);
  }
}

void ArclaSheet::SetClient(Client* client) {
  client_ = client;
  if (client_ && content_ && GetVisible()) {
    client_->ShowSheet(*content_);
  } else if (client_ && shortcuts_open_ && GetVisible()) {
    client_->ShowShortcuts();
  }
}

void ArclaSheet::OnViewBoundsChanged(views::View* observed_view) {
  if (GetVisible()) {
    SetBoundsRect(parent()->GetLocalBounds());
  }
}

void ArclaSheet::OnViewIsDeleting(views::View* observed_view) {
  observation_.Reset();
}

bool ArclaSheet::HandleContextMenu(
    content::RenderFrameHost& render_frame_host,
    const content::ContextMenuParams& params) {
  return true;
}

BEGIN_METADATA(ArclaSheet)
END_METADATA

#if BUILDFLAG(IS_MAC)
bool ArclaSheet::HandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->HandleKeyboardEvent(source, event);
}
#endif
