// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_ai_selection.h"

#include <algorithm>
#include <utility>

#include "base/functional/bind.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "build/build_config.h"
#include "chrome/browser/arcla/ai.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_web_contents_delegate/browser_web_contents_delegate.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/chrome_isolated_world_ids.h"
#include "chrome/common/webui_url_constants.h"
#include "components/prefs/pref_service.h"
#include "content/public/browser/render_frame_host.h"
#include "content/public/browser/render_widget_host.h"
#include "content/public/browser/web_contents.h"
#include "content/public/browser/web_contents_observer.h"
#include "third_party/blink/public/common/input/web_input_event.h"
#include "third_party/blink/public/common/input/web_mouse_event.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/clipboard/scoped_clipboard_writer.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/compositor/layer.h"
#include "ui/views/controls/webview/web_contents_set_background_color.h"
#include "url/gurl.h"

namespace {

// Room round the box for its shadow (8 down, 24 blur).
constexpr int kMargin = 32;

// What is selected in the page, as text; nothing for text being edited.
constexpr char16_t kSelectionScript[] =
    u"(() => { const s = getSelection(); const n = s.anchorNode;"
    u" const e = n && (n.nodeType == 1 ? n : n.parentElement);"
    u" return e && e.isContentEditable ? '' : String(s); })()";

}  // namespace

// The mouse and the keys in the page of the tab on screen.
class ArclaAiSelection::PageWatch
    : public content::WebContentsObserver,
      public content::RenderWidgetHost::InputEventObserver {
 public:
  PageWatch(ArclaAiSelection* owner, content::WebContents* contents)
      : content::WebContentsObserver(contents), owner_(owner) {
    Attach(contents->GetPrimaryMainFrame()->GetRenderWidgetHost());
  }
  ~PageWatch() override { Attach(nullptr); }

  // content::WebContentsObserver:
  void RenderFrameHostChanged(content::RenderFrameHost* old_host,
                              content::RenderFrameHost* new_host) override {
    if (new_host->IsInPrimaryMainFrame()) {
      Attach(new_host->GetRenderWidgetHost());
    }
  }
  void RenderFrameDeleted(content::RenderFrameHost* host) override {
    if (host->GetRenderWidgetHost() == host_) {
      Attach(nullptr);
    }
  }
  void PrimaryPageChanged(content::Page& page) override { owner_->Hide(); }
  void WebContentsDestroyed() override { Attach(nullptr); }

  // content::RenderWidgetHost::InputEventObserver:
  void OnInputEvent(const content::RenderWidgetHost& host,
                    const blink::WebInputEvent& event,
                    InputEventSource source) override {
    owner_->PageInput(event);
  }

 private:
  void Attach(content::RenderWidgetHost* host) {
    if (host_) {
      host_->RemoveInputEventObserver(this);
    }
    host_ = host;
    if (host_) {
      host_->AddInputEventObserver(this);
    }
  }

  const raw_ptr<ArclaAiSelection> owner_;
  raw_ptr<content::RenderWidgetHost> host_ = nullptr;
};

ArclaAiSelection::ArclaAiSelection(BrowserView* browser_view)
    : views::WebView(browser_view->browser()->GetProfile()),
      browser_view_(browser_view) {
  SetProperty(views::kViewIgnoredByLayoutKey, true);
  SetVisible(false);
  browser_view_->browser()->GetTabStripModel()->AddObserver(this);
  WatchActiveTab();
}

ArclaAiSelection::~ArclaAiSelection() {
  watch_.reset();
  if (client_) {
    std::exchange(client_, nullptr)->SelectionDestroying();
  }
}

void ArclaAiSelection::SetClient(Client* client) {
  client_ = client;
  if (client_ && std::exchange(pending_, false) && GetVisible()) {
    Reposition();
    client_->Open();
  }
}

void ArclaAiSelection::WatchActiveTab() {
  watch_.reset();
  if (content::WebContents* page = browser_view_->GetActiveWebContents()) {
    watch_ = std::make_unique<PageWatch>(this, page);
  }
}

void ArclaAiSelection::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (selection.active_tab_changed()) {
    Hide();
    WatchActiveTab();
  }
}

void ArclaAiSelection::PageInput(const blink::WebInputEvent& event) {
  switch (event.GetType()) {
    case blink::WebInputEvent::Type::kMouseDown:
    case blink::WebInputEvent::Type::kRawKeyDown:
    case blink::WebInputEvent::Type::kKeyDown:
    case blink::WebInputEvent::Type::kMouseWheel:
    case blink::WebInputEvent::Type::kGestureScrollBegin:
    case blink::WebInputEvent::Type::kGestureTapDown:
      Hide();
      return;
    case blink::WebInputEvent::Type::kMouseUp:
      break;
    default:
      return;
  }
  const auto& mouse = static_cast<const blink::WebMouseEvent&>(event);
  if (mouse.button != blink::WebPointerProperties::Button::kLeft) {
    return;
  }
  content::WebContents* page = browser_view_->GetActiveWebContents();
  ArclaAiPanel* ai = browser_view_->arcla_ai_panel_if_made();
  if (!page || !ai || !ai->CanAskAbout(page) ||
      !browser_view_->browser()->GetProfile()->GetPrefs()->GetBoolean(
          arcla::kAiSelectionPopupPref)) {
    return;
  }
  const gfx::Point at(static_cast<int>(mouse.PositionInWidget().x()),
                      static_cast<int>(mouse.PositionInWidget().y()));
  page->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
      kSelectionScript,
      base::BindOnce(&ArclaAiSelection::GotSelection,
                     weak_factory_.GetWeakPtr(), page->GetWeakPtr(), at),
      ISOLATED_WORLD_ID_CHROME_INTERNAL);
}

void ArclaAiSelection::GotSelection(base::WeakPtr<content::WebContents> page,
                                    gfx::Point at,
                                    base::Value text) {
  const std::u16string selected =
      text.is_string() ? std::u16string(base::TrimWhitespace(
                             base::UTF8ToUTF16(text.GetString()),
                             base::TRIM_ALL))
                       : std::u16string();
  ArclaAiPanel* ai = browser_view_->arcla_ai_panel_if_made();
  if (selected.empty() || !page ||
      page.get() != browser_view_->GetActiveWebContents() || !ai ||
      !ai->CanAskAbout(page.get())) {
    Hide();
    return;
  }
  text_ = selected;
  at_ = at;
  Show();
}

void ArclaAiSelection::Show() {
  if (!loaded_) {
    loaded_ = true;
    content::WebContents* contents = GetWebContents();
    webui::SetBrowserWindowInterface(contents, browser_view_->browser());
    contents->SetDelegate(this);
    // The page draws the box; round it, the window shows through.
    views::WebContentsSetBackgroundColor::CreateForWebContentsWithColor(
        contents, SK_ColorTRANSPARENT);
    SetPaintToLayer();
    layer()->SetFillsBoundsOpaquely(false);
    LoadInitialURL(GURL(chrome::kChromeUIArclaSelURL));
  }
  // On top of everything else in the window.
  if (parent()->children().back() != this) {
    parent()->ReorderChildView(this, parent()->children().size());
  }
  SetVisible(true);
  GetWebContents()->WasShown();
  Reposition();
  if (client_) {
    client_->Open();
  } else {
    pending_ = true;
  }
}

void ArclaAiSelection::Hide() {
  pending_ = false;
  if (!GetVisible()) {
    return;
  }
  const bool had_focus = HasFocus();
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

void ArclaAiSelection::Act(const std::string& kind) {
  const std::u16string text = text_;
  Hide();
  ArclaAiPanel* ai = browser_view_->arcla_ai_panel_if_made();
  if (ai && !text.empty()) {
    ai->Ask(kind, std::u16string(), text);
  }
}

void ArclaAiSelection::Copy() {
  {
    ui::ScopedClipboardWriter writer(ui::ClipboardBuffer::kCopyPaste);
    writer.WriteText(text_);
  }
  Hide();
}

void ArclaAiSelection::DontShow() {
  browser_view_->browser()->GetProfile()->GetPrefs()->SetBoolean(
      arcla::kAiSelectionPopupPref, false);
  Hide();
}

void ArclaAiSelection::SetBoxSize(int width, int height) {
  box_ = gfx::Size(std::max(width, 0), std::max(height, 0));
  if (GetVisible()) {
    Reposition();
  }
}

bool ArclaAiSelection::HandleContextMenu(
    content::RenderFrameHost& render_frame_host,
    const content::ContextMenuParams& params) {
  return true;
}

void ArclaAiSelection::Reposition() {
  views::View* web = browser_view_->GetActiveContentsWebView();
  if (!web) {
    return;
  }
  const gfx::Rect page = views::View::ConvertRectToTarget(
      web, parent(), web->GetLocalBounds());
  const int x = page.x() + at_.x();
  const int y = page.y() + at_.y();
  const int w = box_.width();
  const int h = box_.height();
  // Above where the mouse was let go of, in the middle of it; kept inside
  // the page; under it when there is no room above.
  const int left =
      std::max(page.x() + 4, std::min(x - w / 2, page.right() - w - 4));
  const int top = y - h - 24 >= page.y() + 4
                      ? y - h - 24
                      : std::min(y + 18, page.bottom() - h - 4);
  const gfx::Rect box(left, top, w, h);
  gfx::Rect bounds = box;
  bounds.Outset(kMargin);
  bounds.Intersect(parent()->GetLocalBounds());
  SetBoundsRect(bounds);
  if (client_) {
    client_->Place(box.x() - bounds.x(), box.y() - bounds.y());
  }
}

BEGIN_METADATA(ArclaAiSelection)
END_METADATA

#if BUILDFLAG(IS_MAC)
bool ArclaAiSelection::HandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->HandleKeyboardEvent(source, event);
}
#endif
