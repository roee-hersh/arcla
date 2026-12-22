// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_sidebar_view.h"

#include "build/build_config.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_web_contents_delegate/browser_web_contents_delegate.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/webui_url_constants.h"
#include "content/public/browser/web_contents.h"
#include "third_party/blink/public/mojom/page/draggable_region.mojom.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/gfx/draggable_region.h"
#include "ui/gfx/geometry/point.h"
#include "ui/views/controls/webview/web_contents_set_background_color.h"
#include "url/gurl.h"

ArclaSidebarView::ArclaSidebarView(BrowserWindowInterface* browser)
    : views::WebView(browser->GetProfile()), browser_(browser) {
  content::WebContents* contents = GetWebContents();
  // Before the page loads: ArclaUI asks which window it is in when the page
  // binds its interfaces.
  webui::SetBrowserWindowInterface(contents, browser);
  contents->SetDelegate(this);
  contents->SetSupportsDraggableRegions(true);
  // The page has no background of its own: the window's shows through it, so
  // the sidebar and the frame around the page are one picture.
  views::WebContentsSetBackgroundColor::CreateForWebContentsWithColor(
      contents, SK_ColorTRANSPARENT);
  LoadInitialURL(GURL(chrome::kChromeUIArclaURL));
}

ArclaSidebarView::~ArclaSidebarView() = default;

bool ArclaSidebarView::IsPositionInWindowCaption(
    const gfx::Point& point) const {
  return draggable_region_.contains(point.x(), point.y());
}

void ArclaSidebarView::DraggableRegionsChanged(
    const std::vector<blink::mojom::DraggableRegionPtr>& regions,
    content::WebContents* contents) {
  draggable_region_ = gfx::DraggableRegionsToSkRegion(regions);
}

bool ArclaSidebarView::HandleContextMenu(
    content::RenderFrameHost& render_frame_host,
    const content::ContextMenuParams& params) {
  // The page draws its own menus. No Back / Reload / Inspect menu over it.
  return true;
}

BEGIN_METADATA(ArclaSidebarView)
END_METADATA

#if BUILDFLAG(IS_MAC)
bool ArclaSidebarView::HandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  return BrowserWebContentsDelegate::From(browser_.get())
      ->HandleKeyboardEvent(source, event);
}
#endif
