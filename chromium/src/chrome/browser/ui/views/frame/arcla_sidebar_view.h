// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SIDEBAR_VIEW_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SIDEBAR_VIEW_H_

#include <vector>

#include "base/memory/raw_ptr.h"
#include "build/build_config.h"
#include "third_party/blink/public/mojom/page/draggable_region.mojom-forward.h"
#include "third_party/skia/include/core/SkRegion.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/views/controls/webview/webview.h"

class BrowserWindowInterface;

// Arcla's sidebar: chrome://arcla/ in a WebView, tied to its browser window so
// the page can reach that window's tabs. VerticalTabStripRegionView shows it
// over its own contents.
class ArclaSidebarView : public views::WebView {
  METADATA_HEADER(ArclaSidebarView, views::WebView)

 public:
  explicit ArclaSidebarView(BrowserWindowInterface* browser);
  ArclaSidebarView(const ArclaSidebarView&) = delete;
  ArclaSidebarView& operator=(const ArclaSidebarView&) = delete;
  ~ArclaSidebarView() override;

  // True where the page marked itself as moving the window
  // (-webkit-app-region: drag). `point` is in this view's coordinates.
  bool IsPositionInWindowCaption(const gfx::Point& point) const;

  // views::WebView:
  void DraggableRegionsChanged(
      const std::vector<blink::mojom::DraggableRegionPtr>& regions,
      content::WebContents* contents) override;
  bool HandleContextMenu(content::RenderFrameHost& render_frame_host,
                         const content::ContextMenuParams& params) override;


#if BUILDFLAG(IS_MAC)
  // A Mac's editing keys (Command+C, V, X, A, Z) are the menu bar's: one the
  // page did not use goes back to it, as from a tab.
  bool HandleKeyboardEvent(
      content::WebContents* source,
      const input::NativeWebKeyboardEvent& event) override;
#endif

 private:
  const raw_ptr<BrowserWindowInterface> browser_;
  SkRegion draggable_region_;
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SIDEBAR_VIEW_H_
