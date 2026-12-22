// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_command_bar.h"

#include <algorithm>
#include <utility>

#include "base/functional/bind.h"
#include "base/strings/escape.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/sequenced_task_runner.h"
#include "build/build_config.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_web_contents_delegate/browser_web_contents_delegate.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_peek_view.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/multi_contents_view.h"
#include "chrome/browser/ui/views/frame/vertical_tab_strip_region_view.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/webui_url_constants.h"
#include "components/url_formatter/url_formatter.h"
#include "content/public/browser/web_contents.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/compositor/layer.h"
#include "ui/views/controls/webview/web_contents_set_background_color.h"
#include "url/gurl.h"
#include "url/url_constants.h"

namespace {

// Room round the box for its shadow (24 down, 72 blur).
constexpr int kMargin = 112;
// The centred box: 640 wide (less on a narrow page), 160 under the page's top.
constexpr int kCenteredWidth = 640;
constexpr int kCenteredTop = 160;
// Before the page says how tall the box is: the input row and its border.
constexpr int kInitialHeight = 56;
// The address pill in the sidebar: 8 in, 38 down, 36 high.
constexpr int kPillInset = 8;
constexpr int kPillTop = 38;
constexpr int kPillHeight = 36;

// A tab with no page in it yet.
bool IsBlank(const GURL& url) {
  return url.is_empty() || url == GURL(url::kAboutBlankURL) ||
         url == GURL(chrome::kChromeUINewTabURL) ||
         url == GURL(chrome::kChromeUIArclaBlankURL);
}

}  // namespace

ArclaCommandBar::ArclaCommandBar(BrowserView* browser_view)
    : views::WebView(browser_view->browser()->GetProfile()),
      browser_view_(browser_view) {
  content::WebContents* contents = GetWebContents();
  webui::SetBrowserWindowInterface(contents, browser_view->browser());
  contents->SetDelegate(this);
  // The page draws the box; round it, the window shows through.
  views::WebContentsSetBackgroundColor::CreateForWebContentsWithColor(
      contents, SK_ColorTRANSPARENT);
  SetPaintToLayer();
  layer()->SetFillsBoundsOpaquely(false);
  SetProperty(views::kViewIgnoredByLayoutKey, true);
  SetVisible(false);
  LoadInitialURL(GURL(chrome::kChromeUIArclaCommandURL));
  // Loaded, but not on screen until it is opened.
  contents->WasHidden();
  browser_view->browser()->GetTabStripModel()->AddObserver(this);
}

ArclaCommandBar::~ArclaCommandBar() {
  if (client_) {
    std::exchange(client_, nullptr)->BarDestroying();
  }
}

void ArclaCommandBar::ShowForActiveTab() {
  content::WebContents* page = browser_view_->GetActiveWebContents();
  // With a Peek open, its address.
  if (content::WebContents* peek = PeekPage()) {
    page = peek;
  }
  // Asked again while open for this tab (a blank tab asks once more when it
  // has loaded): what is typed stays.
  if (GetVisible() && page && page == opened_for_.get() && !new_tab_) {
    RequestFocus();
    return;
  }
  new_tab_ = false;
  opened_for_ = page ? page->GetWeakPtr() : nullptr;
  const GURL url = page ? page->GetVisibleURL() : GURL();
  VerticalTabStripRegionView* sidebar = browser_view_->arcla_sidebar_region();
  const bool sidebar_shown = sidebar && sidebar->GetVisible() &&
                             !sidebar->arcla_hidden();
  if (IsBlank(url) || !sidebar_shown) {
    Show(/*centered=*/true, IsBlank(url) ? std::string() :
                                           url.possibly_invalid_spec());
    return;
  }
  // The whole address, as a person would type it.
  const std::u16string text = url_formatter::FormatUrl(
      url, url_formatter::kFormatUrlOmitUsernamePassword,
      base::UnescapeRule::SPACES, nullptr, nullptr, nullptr);
  Show(/*centered=*/false, base::UTF16ToUTF8(text));
}

void ArclaCommandBar::ShowForNewTab() {
  content::WebContents* page = browser_view_->GetActiveWebContents();
  if (!page || IsBlank(page->GetVisibleURL())) {
    ShowForActiveTab();
    return;
  }
  if (GetVisible() && new_tab_) {
    RequestFocus();
    return;
  }
  opened_for_ = page->GetWeakPtr();
  new_tab_ = true;
  Show(/*centered=*/true, std::string());
}

void ArclaCommandBar::Show(bool centered, const std::string& text) {
  centered_ = centered;
  box_height_ = kInitialHeight;
  if (!observations_.IsObservingSource(parent())) {
    // The page and the sidebar move or resize with the window.
    observations_.AddObservation(parent());
    if (browser_view_->contents_container()) {
      observations_.AddObservation(browser_view_->contents_container());
    }
    if (browser_view_->arcla_sidebar_region()) {
      observations_.AddObservation(browser_view_->arcla_sidebar_region());
    }
  }
  // On top of everything else in the window (moved only when it is not:
  // moving it takes the keyboard from it).
  if (parent()->children().back() != this) {
    parent()->ReorderChildView(this, parent()->children().size());
  }
  SetVisible(true);
  GetWebContents()->WasShown();
  Reposition();
  RequestFocus();
  if (client_) {
    client_->Open(centered, text);
  } else {
    pending_ = std::make_pair(centered, text);
  }
}

void ArclaCommandBar::Hide(bool refocus_page) {
  if (!GetVisible()) {
    return;
  }
  const bool had_focus = HasFocus();
  opened_for_.reset();
  new_tab_ = false;
  // The page has the keyboard before this hides: hiding the view that has
  // it would move it on as Tab does, to the page's first link (a site's
  // "Skip to content" then shows).
  if (refocus_page || had_focus) {
    if (content::WebContents* page = browser_view_->GetActiveWebContents()) {
      page->Focus();
    }
  }
  SetVisible(false);
  GetWebContents()->WasHidden();
}

void ArclaCommandBar::SetBoxHeight(int height) {
  box_height_ = std::max(height, 0);
  Reposition();
}

void ArclaCommandBar::SetClient(Client* client) {
  client_ = client;
  if (client_ && pending_) {
    auto [centered, text] = *std::exchange(pending_, std::nullopt);
    client_->Open(centered, text);
    Reposition();
  }
}

void ArclaCommandBar::OnViewBoundsChanged(views::View* observed_view) {
  if (GetVisible()) {
    Reposition();
  }
}

void ArclaCommandBar::OnViewIsDeleting(views::View* observed_view) {
  observations_.RemoveObservation(observed_view);
}

void ArclaCommandBar::OnDidChangeFocus(views::View* focused_before,
                                       views::View* focused_now) {
  if (GetVisible() && focused_before == this && focused_now &&
      focused_now != this) {
    Hide(/*refocus_page=*/false);
  }
}

void ArclaCommandBar::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (selection.active_tab_changed() && GetVisible()) {
    // Once the window has the new tab in place.
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE, base::BindOnce(&ArclaCommandBar::HideIfTabLeft,
                                  weak_factory_.GetWeakPtr()));
  }
}

void ArclaCommandBar::HideIfTabLeft() {
  const content::WebContents* page = opened_for_.get();
  if (GetVisible() &&
      (!page || (page != browser_view_->GetActiveWebContents() &&
                 page != PeekPage()))) {
    Hide(/*refocus_page=*/false);
  }
}

content::WebContents* ArclaCommandBar::PeekPage() const {
  ArclaPeekView* peek =
      browser_view_->multi_contents_view()
          ? browser_view_->multi_contents_view()->arcla_peek_view()
          : nullptr;
  return peek && peek->IsOpen() ? peek->contents() : nullptr;
}

void ArclaCommandBar::AddedToWidget() {
  views::WebView::AddedToWidget();
  if (views::FocusManager* focus = GetFocusManager()) {
    focus->AddFocusChangeListener(this);
  }
}

void ArclaCommandBar::RemovedFromWidget() {
  if (views::FocusManager* focus = GetFocusManager()) {
    focus->RemoveFocusChangeListener(this);
  }
  views::WebView::RemovedFromWidget();
}

bool ArclaCommandBar::HandleContextMenu(
    content::RenderFrameHost& render_frame_host,
    const content::ContextMenuParams& params) {
  // No Back / Reload / Inspect menu; the text box keeps its own (cut, copy,
  // paste) only through the keyboard.
  return true;
}

gfx::Rect ArclaCommandBar::PageBounds() const {
  gfx::Rect page = parent()->GetLocalBounds();
  if (views::View* contents = browser_view_->contents_container()) {
    page = contents->bounds();
    if (contents->parent() != parent()) {
      page = views::View::ConvertRectToTarget(contents->parent(), parent(),
                                              page);
    }
  }
  return page;
}

gfx::Rect ArclaCommandBar::BoxBounds() const {
  if (centered_) {
    const gfx::Rect page = PageBounds();
    const int width = std::max(0, std::min(kCenteredWidth, page.width() - 48));
    return gfx::Rect(page.x() + (page.width() - width) / 2,
                     page.y() + kCenteredTop, width, box_height_);
  }
  views::View* sidebar = browser_view_->arcla_sidebar_region();
  const gfx::Rect region =
      views::View::ConvertRectToTarget(sidebar, parent(),
                                       sidebar->GetLocalBounds());
  return gfx::Rect(region.x() + kPillInset, region.y() + kPillTop,
                   std::max(0, region.width() - 2 * kPillInset),
                   std::max(box_height_, kPillHeight));
}

void ArclaCommandBar::Reposition() {
  const gfx::Rect box = BoxBounds();
  // The box with room round it for its shadow; as in Arc, nothing behind it
  // is dimmed.
  gfx::Rect bounds = box;
  bounds.Outset(kMargin);
  bounds.Intersect(parent()->GetLocalBounds());
  SetBoundsRect(bounds);
  if (client_) {
    client_->Place(box.x() - bounds.x(), box.y() - bounds.y(), box.width());
  }
}

BEGIN_METADATA(ArclaCommandBar)
END_METADATA

#if BUILDFLAG(IS_MAC)
bool ArclaCommandBar::HandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->HandleKeyboardEvent(source, event);
}
#endif
